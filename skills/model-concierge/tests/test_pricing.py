from datetime import datetime, timezone
from mc.transcripts import Call, Spawn
from mc.pricing import cost, opus_baseline, single_session_extra_tokens, single_session_extra_cost

# Hand-written prices for testing (not pricing.json)
TEST_PRICES = {
    "haiku": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01},
    "sonnet": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10},
    "opus": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}


def test_cost_math():
    """1M input + 1M output at sonnet should equal input + output from prices."""
    call = Call(
        session_id="sess1",
        agent_id=None,
        project="proj",
        ts=datetime.now(timezone.utc),
        model="claude-sonnet-5-5",
        family="sonnet",
        input=1_000_000,
        cache_write=0,
        cache_read=0,
        output=1_000_000,
    )

    result = cost(call, TEST_PRICES)
    expected = TEST_PRICES["sonnet"]["input"] + TEST_PRICES["sonnet"]["output"]
    assert result == expected


def test_opus_baseline_ge_actual_for_cheaper_models():
    """Opus baseline should be >= actual cost for cheaper models."""
    haiku_call = Call(
        session_id="sess1",
        agent_id=None,
        project="proj",
        ts=datetime.now(timezone.utc),
        model="claude-haiku-5-5",
        family="haiku",
        input=1_000_000,
        cache_write=0,
        cache_read=0,
        output=1_000_000,
    )

    actual = cost(haiku_call, TEST_PRICES)
    baseline = opus_baseline(haiku_call, TEST_PRICES)

    assert baseline >= actual


def test_unknown_model_excluded_from_cost():
    """A family='other' call should return None."""
    unknown_call = Call(
        session_id="sess1",
        agent_id=None,
        project="proj",
        ts=datetime.now(timezone.utc),
        model="claude-fable-5-2",
        family="other",
        input=1_000_000,
        cache_write=0,
        cache_read=0,
        output=1_000_000,
    )

    result = cost(unknown_call, TEST_PRICES)
    assert result is None


def test_single_session_extra():
    """Parent context 50k before spawn, 3 subagent calls → 150k extra tokens."""
    parent_call = Call(
        session_id="sess1",
        agent_id=None,
        project="proj",
        ts=datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc),
        model="claude-sonnet-5-5",
        family="sonnet",
        input=30_000,
        cache_write=10_000,
        cache_read=10_000,
        output=1_000,
    )

    spawn = Spawn(
        session_id="sess1",
        agent_id="abc",
        ts=datetime(2026, 11, 25, 10, 1, tzinfo=timezone.utc),
        requested_model="haiku",
        description="task",
    )

    subagent_calls = [
        Call(
            session_id="sess1",
            agent_id="abc",
            project="proj",
            ts=datetime(2026, 11, 25, 10, 2, tzinfo=timezone.utc),
            model="claude-haiku-5-5",
            family="haiku",
            input=5_000,
            cache_write=0,
            cache_read=0,
            output=500,
        ),
        Call(
            session_id="sess1",
            agent_id="abc",
            project="proj",
            ts=datetime(2026, 11, 25, 10, 3, tzinfo=timezone.utc),
            model="claude-haiku-5-5",
            family="haiku",
            input=5_000,
            cache_write=0,
            cache_read=0,
            output=500,
        ),
        Call(
            session_id="sess1",
            agent_id="abc",
            project="proj",
            ts=datetime(2026, 11, 25, 10, 4, tzinfo=timezone.utc),
            model="claude-haiku-5-5",
            family="haiku",
            input=5_000,
            cache_write=0,
            cache_read=0,
            output=500,
        ),
    ]

    all_calls = [parent_call] + subagent_calls
    spawns = [spawn]

    extra = single_session_extra_tokens(all_calls, spawns)

    # Parent context = 30k input + 10k cache_write + 10k cache_read = 50k
    # 3 subagent calls × 50k = 150k
    assert extra == 150_000

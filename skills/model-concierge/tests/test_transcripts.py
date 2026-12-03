from datetime import datetime, timezone
from pathlib import Path
from mc.transcripts import load, Call, Spawn

FIXTURES = Path(__file__).parent / "fixtures" / "projects"


def test_dedupes_by_message_id():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 25, tzinfo=timezone.utc), datetime(2026, 11, 26, tzinfo=timezone.utc))
    parent_calls = [c for c in calls if c.agent_id is None and c.project == "-proj"]
    assert len(parent_calls) == 2  # msg1 deduplicated, msg2 counted


def test_subagent_calls_have_agent_id():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 25, tzinfo=timezone.utc), datetime(2026, 11, 26, tzinfo=timezone.utc))
    subagent_calls = [c for c in calls if c.agent_id == "def"]
    assert len(subagent_calls) == 2
    assert all(c.family == "haiku" for c in subagent_calls)


def test_malformed_lines_skipped_and_counted():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 25, tzinfo=timezone.utc), datetime(2026, 11, 26, tzinfo=timezone.utc))
    assert skipped == 1


def test_date_filter():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 26, tzinfo=timezone.utc), datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert len(calls) == 0


def test_spawn_parsed():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 25, tzinfo=timezone.utc), datetime(2026, 11, 26, tzinfo=timezone.utc))
    spawns = [s for s in spawns if s.session_id == "abc"]
    assert len(spawns) == 1
    assert spawns[0].requested_model == "haiku"
    assert spawns[0].description == "quick task"
    assert spawns[0].agent_id == "def"


def test_spawn_from_meta_sidecar():
    """Current Claude Code writes agent-<id>.meta.json and nests the Agent tool_use in message content."""
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 25, tzinfo=timezone.utc), datetime(2026, 11, 26, tzinfo=timezone.utc))
    spawn = next(s for s in spawns if s.agent_id == "xyz")
    assert spawn.session_id == "s2"
    assert spawn.description == "implement API endpoint"
    assert spawn.requested_model == "sonnet"
    assert spawn.ts == datetime(2026, 11, 25, 10, 0, 5, tzinfo=timezone.utc)


def test_meta_spawn_outside_window_excluded():
    calls, spawns, skipped = load(FIXTURES, datetime(2026, 11, 26, tzinfo=timezone.utc), datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert not any(s.agent_id == "xyz" for s in spawns)

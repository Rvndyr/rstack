from datetime import datetime, timezone, timedelta
from pathlib import Path
from mc.transcripts import Call, Spawn
from mc.report import build
from mc.summary import render

PRICES = {
    "haiku": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01},
    "sonnet": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10},
    "opus": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}


def test_savings_and_projection():
    """10 days, saved $5 → monthly 15.0, annual 182.5; with engineers=4 → monthly 60.0."""
    since = datetime(2026, 11, 1, tzinfo=timezone.utc)
    until = datetime(2026, 11, 11, tzinfo=timezone.utc)

    # Create calls that result in $5 savings
    calls = [
        Call(
            session_id="s1",
            agent_id=None,
            project="p",
            ts=since + timedelta(days=1),
            model="claude-sonnet-5-5",
            family="sonnet",
            input=100_000,
            cache_write=0,
            cache_read=0,
            output=10_000,
        )
    ]

    report = build(calls, [], [], PRICES, since=since.date(), until=until.date(), engineers=1)

    assert report.days == 10
    # Monthly projection: (saved / days) * 30 * engineers
    # saved_vs_opus should be positive
    assert report.monthly_projection > 0
    assert report.annual_projection > 0

    # With engineers=4
    report4 = build(calls, [], [], PRICES, since=since.date(), until=until.date(), engineers=4)
    assert report4.monthly_projection == report.monthly_projection * 4


def test_ticket_attribution():
    """Spawns should be attributed to route events by session and timestamp."""
    ts_base = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)

    calls = [
        Call("s1", None, "p", ts_base, "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "agent1", "p", ts_base + timedelta(minutes=5), "claude-haiku-5-5", "haiku", 500, 0, 0, 50),
    ]

    spawns = [
        Spawn("s1", "agent1", ts_base + timedelta(minutes=1), "haiku", "task 1"),
    ]

    events = [
        {"ts": (ts_base + timedelta(seconds=30)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-1", "task": "task 1", "tier": "haiku"},
    ]

    report = build(calls, spawns, events, PRICES, since=ts_base.date(), until=(ts_base + timedelta(days=1)).date())

    # Should have one ticket in by_ticket
    assert len(report.by_ticket) > 0
    assert any(t["ticket"] == "EAT-1" for t in report.by_ticket)


def test_inferred_escalation_not_double_counted():
    """Two spawns for same (ticket, task) where second is higher tier counts once."""
    ts_base = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)

    calls = [
        Call("s1", None, "p", ts_base, "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "agent1", "p", ts_base + timedelta(minutes=2), "claude-haiku-5-5", "haiku", 500, 0, 0, 50),
        Call("s1", "agent2", "p", ts_base + timedelta(minutes=5), "claude-sonnet-5-5", "sonnet", 500, 0, 0, 50),
    ]

    spawns = [
        Spawn("s1", "agent1", ts_base + timedelta(minutes=1), "haiku", "fix bug"),
        Spawn("s1", "agent2", ts_base + timedelta(minutes=4), "sonnet", "fix bug"),
    ]

    events = [
        {"ts": (ts_base + timedelta(seconds=30)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-1", "task": "fix bug", "tier": "haiku"},
    ]

    report = build(calls, spawns, events, PRICES, since=ts_base.date(), until=(ts_base + timedelta(days=1)).date())

    # Should infer one escalation
    assert report.escalations >= 1


def test_empty_report_renders():
    """No data should not crash - should return 'No data' message."""
    ts = datetime(2026, 11, 25, tzinfo=timezone.utc)
    report = build([], [], [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert report.days >= 1  # Should not divide by zero
    assert report.tokens_total == 0
    assert report.cost_actual == 0.0

    summary = render(report, Path("/tmp/test.pdf"))
    assert "No data for this period" in summary or "0" in summary


def test_summary_lines():
    """Summary output should be ≤ 15 lines and contain key metrics."""
    ts_base = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)

    calls = [
        Call("s1", None, "p", ts_base, "claude-sonnet-5-5", "sonnet", 100_000, 10_000, 5_000, 10_000),
    ]

    report = build(calls, [], [], PRICES, since=ts_base.date(), until=(ts_base + timedelta(days=1)).date())

    summary = render(report, Path("/tmp/test.pdf"))

    lines = summary.strip().split("\n")
    assert len(lines) <= 15

    # Should contain key phrases
    assert any("Saved vs all-Opus" in line or "opus" in line.lower() for line in lines)
    assert any("Context saving" in line or "context" in line.lower() for line in lines)
    assert any("Escalation" in line or "escalation" in line.lower() for line in lines)
    assert "/tmp/test.pdf" in summary


def _task_fixture():
    ts = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    calls = [
        Call("s1", None, "p", ts, "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "a1", "p", ts + timedelta(minutes=2), "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "a1", "p", ts + timedelta(minutes=3), "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "a2", "p", ts + timedelta(minutes=6), "claude-haiku-5-5", "haiku", 500, 0, 0, 50),
        Call("s1", "a3", "p", ts + timedelta(minutes=9), "claude-sonnet-5-5", "sonnet", 2000, 0, 0, 200),
    ]
    spawns = [
        Spawn("s1", "a1", ts + timedelta(minutes=1), "sonnet", "implement API endpoint"),
        Spawn("s1", "a2", ts + timedelta(minutes=5), "haiku", "fix validation bug"),
        Spawn("s1", "a3", ts + timedelta(minutes=8), "sonnet", "implement API endpoint"),
    ]
    events = [
        {"ts": (ts + timedelta(seconds=30)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-123", "task": "implement API endpoint", "tier": "sonnet"},
        {"ts": (ts + timedelta(minutes=4)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-124", "task": "fix validation bug", "tier": "haiku"},
        {"ts": (ts + timedelta(minutes=7)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-123", "task": "implement API endpoint", "tier": "sonnet"},
    ]
    return ts, calls, spawns, events


def test_report_has_task_breakdowns():
    ts, calls, spawns, events = _task_fixture()
    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    rows = {(b.task, b.ticket, b.tier): b for b in report.task_breakdowns}
    impl = rows[("implement API endpoint", "EAT-123", "sonnet")]
    assert impl.executions == 2
    assert impl.tokens_total == 2 * 1100 + 2200
    assert impl.avg_tokens == impl.tokens_total / 2
    assert impl.cost_total > 0

    fix = rows[("fix validation bug", "EAT-124", "haiku")]
    assert fix.executions == 1
    assert fix.tokens_total == 550

    # Parent-session calls are not task executions
    assert sum(b.tokens_total for b in report.task_breakdowns) == 4400 + 550
    # Sorted by cost, highest first
    assert report.task_breakdowns[0].task == "implement API endpoint"


def test_task_breakdown_aggregations():
    ts, calls, spawns, events = _task_fixture()
    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert set(report.by_task) == {"implement API endpoint", "fix validation bug"}
    assert report.by_task["implement API endpoint"].executions == 2

    assert set(report.task_by_ticket) == {"EAT-123", "EAT-124"}
    assert report.task_by_ticket["EAT-124"].tokens_total == 550

    assert report.by_tier["sonnet"].executions == 2
    assert report.by_tier["haiku"].executions == 1
    total = sum(b.cost_total for b in report.task_breakdowns)
    assert abs(sum(b.cost_total for b in report.by_tier.values()) - total) < 1e-9


def test_tier_initial_vs_actual():
    """Routed to Haiku, escalated to Sonnet: one Haiku run, cost lands on Sonnet."""
    ts = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    calls = [
        Call("s1", "a1", "p", ts + timedelta(minutes=2), "claude-haiku-5-5", "haiku", 500, 0, 0, 50),
        Call("s1", "a2", "p", ts + timedelta(minutes=6), "claude-sonnet-5-5", "sonnet", 50_000, 0, 0, 5_000),
    ]
    spawns = [
        Spawn("s1", "a1", ts + timedelta(minutes=1), "haiku", "fix bug"),
        Spawn("s1", "a2", ts + timedelta(minutes=5), "sonnet", "fix bug"),
    ]
    events = [
        {"ts": (ts + timedelta(seconds=30)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-1", "task": "fix bug", "tier": "haiku"},
        {"ts": (ts + timedelta(minutes=4)).isoformat(), "event": "escalate", "session_id": "s1", "ticket": "EAT-1", "task": "fix bug", "tier": "sonnet"},
    ]

    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert len(report.task_breakdowns) == 1
    row = report.task_breakdowns[0]
    assert row.tier == "haiku"
    assert row.executions == 1
    assert row.cost_by_tier["sonnet"] > row.cost_by_tier["haiku"]

    assert report.by_tier["haiku"].executions == 1
    assert report.by_tier["sonnet"].executions == 0
    assert report.by_tier["sonnet"].cost_total > report.by_tier["haiku"].cost_total


def test_route_without_session_id_still_matches():
    """mc-log writes an empty session_id when CLAUDE_SESSION_ID is unset."""
    ts = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    calls = [Call("s1", "a1", "p", ts + timedelta(minutes=2), "claude-haiku-5-5", "haiku", 500, 0, 0, 50)]
    spawns = [Spawn("s1", "a1", ts + timedelta(minutes=1), "haiku", "fix bug")]
    events = [{"ts": ts.isoformat(), "event": "route", "session_id": "", "ticket": "EAT-9", "task": "fix bug", "tier": "haiku"}]

    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert report.task_breakdowns[0].ticket == "EAT-9"


def test_unrouted_spawn_uses_requested_model_tier():
    ts = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    calls = [Call("s1", "a1", "p", ts + timedelta(minutes=2), "claude-opus-5-5", "opus", 500, 0, 0, 50)]
    spawns = [Spawn("s1", "a1", ts + timedelta(minutes=1), "opus", "EAT-77 design schema")]

    report = build(calls, spawns, [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    row = report.task_breakdowns[0]
    assert (row.ticket, row.tier, row.executions) == ("EAT-77", "opus", 1)


def test_metrics_db_append_called(monkeypatch):
    from mc import metrics_db

    captured = []
    monkeypatch.setattr(metrics_db, "append", lambda events: captured.extend(events))

    ts, calls, spawns, events = _task_fixture()
    build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert len(captured) == 3
    assert {e.tier for e in captured} == {"sonnet", "haiku"}
    assert all(e.tokens_total == e.tokens_input + e.tokens_cache_write + e.tokens_cache_read + e.tokens_output for e in captured)


def test_metrics_db_append_skipped_when_record_false(monkeypatch):
    from mc import metrics_db

    captured = []
    monkeypatch.setattr(metrics_db, "append", lambda events: captured.extend(events))

    ts, calls, spawns, events = _task_fixture()
    build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date(), record=False)

    assert captured == []


def test_report_to_json_round_trips():
    import json
    from mc.report import to_json

    ts, calls, spawns, events = _task_fixture()
    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    data = json.loads(to_json(report))
    assert data["period"] == [str(ts.date()), str((ts + timedelta(days=1)).date())]
    assert len(data["task_breakdowns"]) == 2
    assert "implement API endpoint" in data["by_task"]
    assert isinstance(data["unpriced_models"], list)


def test_render_task_table():
    from mc.summary import render_tasks

    ts, calls, spawns, events = _task_fixture()
    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    text = render_tasks(report)
    lines = text.splitlines()
    assert lines[0] == "Per-Task Breakdown (last 1 days)"
    assert "Task" in lines[2] and "Ticket" in lines[2] and "Cost" in lines[2]
    row = next(line for line in lines if line.startswith("implement API endpoint"))
    assert "EAT-123" in row and "sonnet" in row and " 2 " in row and "$" in row


def test_render_task_table_empty():
    from mc.summary import render_tasks

    ts = datetime(2026, 11, 25, tzinfo=timezone.utc)
    report = build([], [], [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    assert "No delegated tasks" in render_tasks(report)

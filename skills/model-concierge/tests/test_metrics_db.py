import json
from datetime import datetime, timezone

from mc import metrics_db
from mc.metrics_db import MetricEvent


def _event(task="implement API endpoint", ticket="EAT-1", tier="sonnet", day=1, agent="a1", cost=1.0):
    return MetricEvent(
        ts=datetime(2026, 11, day, 10, 0, tzinfo=timezone.utc),
        ticket=ticket,
        task=task,
        tier=tier,
        session_id="s1",
        agent_id=agent,
        tokens_input=100,
        tokens_cache_write=10,
        tokens_cache_read=5,
        tokens_output=20,
        tokens_total=135,
        cost=cost,
        cost_by_tier={tier: cost},
    )


def test_append_single_event(_isolated_metrics_file):
    metrics_db.append([_event()])

    lines = _isolated_metrics_file.read_text().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["ticket"] == "EAT-1"
    assert row["tokens_total"] == 135
    assert row["ts"].startswith("2026-11-01T10:00")


def test_append_multiple_events(_isolated_metrics_file):
    metrics_db.append([_event(agent="a1")])
    metrics_db.append([_event(agent="a2"), _event(agent="a3")])

    assert len(_isolated_metrics_file.read_text().splitlines()) == 3


def test_append_empty_list_creates_nothing(_isolated_metrics_file):
    metrics_db.append([])
    assert not _isolated_metrics_file.exists()


def test_query_all():
    metrics_db.append([_event(agent="a1"), _event(agent="a2")])

    events = metrics_db.query()
    assert len(events) == 2
    assert all(isinstance(e, MetricEvent) for e in events)
    assert events[0].ts == datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    assert events[0].cost_by_tier == {"sonnet": 1.0}


def test_query_empty_when_no_file():
    assert metrics_db.query() == []


def test_query_by_task_pattern():
    metrics_db.append([
        _event(task="implement API endpoint", agent="a1"),
        _event(task="fix validation bug", agent="a2"),
    ])

    events = metrics_db.query(task_pattern="IMPLEMENT")
    assert [e.task for e in events] == ["implement API endpoint"]


def test_query_by_ticket():
    metrics_db.append([_event(ticket="EAT-1", agent="a1"), _event(ticket="EAT-2", agent="a2")])

    assert [e.ticket for e in metrics_db.query(ticket="EAT-2")] == ["EAT-2"]


def test_query_by_tier():
    metrics_db.append([_event(tier="haiku", agent="a1"), _event(tier="opus", agent="a2")])

    assert [e.tier for e in metrics_db.query(tier="haiku")] == ["haiku"]


def test_query_by_date_range():
    metrics_db.append([_event(day=1, agent="a1"), _event(day=10, agent="a2"), _event(day=20, agent="a3")])

    events = metrics_db.query(
        since=datetime(2026, 11, 5, tzinfo=timezone.utc),
        until=datetime(2026, 11, 15, tzinfo=timezone.utc),
    )
    assert [e.agent_id for e in events] == ["a2"]


def test_query_dedupes_repeat_report_runs_keeping_latest():
    metrics_db.append([_event(agent="a1", cost=1.0)])
    metrics_db.append([_event(agent="a1", cost=3.0)])

    events = metrics_db.query()
    assert len(events) == 1
    assert events[0].cost == 3.0


def test_query_skips_malformed_lines(_isolated_metrics_file):
    metrics_db.append([_event()])
    with _isolated_metrics_file.open("a") as f:
        f.write("not json\n")

    assert len(metrics_db.query()) == 1

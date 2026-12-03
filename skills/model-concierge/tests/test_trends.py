from datetime import datetime, timezone

from mc.metrics_db import MetricEvent
from mc.trends import analyze, render


def _event(day, task="implement API endpoint", tier="sonnet", tokens=1000, cost_by_tier=None, agent=None):
    cost_by_tier = cost_by_tier if cost_by_tier is not None else {tier: 1.0}
    return MetricEvent(
        ts=datetime(2026, 11, day, 10, 0, tzinfo=timezone.utc),
        ticket="EAT-1",
        task=task,
        tier=tier,
        session_id="s1",
        agent_id=agent or f"a{day}",
        tokens_input=tokens,
        tokens_cache_write=0,
        tokens_cache_read=0,
        tokens_output=0,
        tokens_total=tokens,
        cost=sum(cost_by_tier.values()),
        cost_by_tier=cost_by_tier,
    )


def test_analyze_single_task():
    events = [
        _event(2, tokens=1000),
        _event(3, tokens=3000),
        _event(4, task="fix validation bug", tokens=99_999),
    ]

    report = analyze(events, "implement")

    assert report.task == "implement"
    assert report.total_executions == 2
    assert report.total_tokens == 4000
    assert report.total_cost == 2.0
    assert report.avg_tokens_per_execution == 2000.0
    assert report.period_days == 2


def test_weekly_breakdown():
    # 2026-11-02 is a Monday (ISO week 45); 11-09 starts week 46.
    events = [_event(2), _event(3), _event(9), _event(16), _event(17), _event(18)]

    report = analyze(events, "")

    assert [w.week for w in report.weekly_breakdown] == ["2026-W45", "2026-W46", "2026-W47"]
    assert [w.executions for w in report.weekly_breakdown] == [2, 1, 3]


def test_week_over_week_delta():
    events = [
        _event(2, cost_by_tier={"sonnet": 2.0}, tokens=1000),
        _event(9, cost_by_tier={"sonnet": 3.0}, tokens=500),
    ]

    weeks = analyze(events, "").weekly_breakdown

    assert weeks[0].cost_delta_pct is None
    assert weeks[0].tokens_delta_pct is None
    assert weeks[1].cost_delta_pct == 50.0
    assert weeks[1].tokens_delta_pct == -50.0


def test_tier_distribution_runs_vs_cost():
    """Haiku is routed 3 of 15 runs (20%) but escalations put 97% of cost on Sonnet."""
    escalated = [_event(d, tier="haiku", cost_by_tier={"haiku": 1.0, "sonnet": 77.0}) for d in (2, 3, 4)]
    plain = [_event(d, tier="sonnet", cost_by_tier={"sonnet": 0.1}) for d in range(5, 17)]

    dist = analyze(escalated + plain, "").tier_distribution

    assert dist["haiku"].runs == 3
    assert dist["haiku"].runs_pct == 20.0
    assert dist["sonnet"].runs == 12
    assert round(dist["haiku"].cost, 2) == 3.0
    assert round(dist["sonnet"].cost, 2) == 232.2
    assert round(dist["sonnet"].cost_pct) == 99
    assert round(dist["haiku"].cost_pct + dist["sonnet"].cost_pct, 6) == 100.0


def test_empty_events():
    report = analyze([], "anything")

    assert report.total_executions == 0
    assert report.total_tokens == 0
    assert report.total_cost == 0.0
    assert report.avg_tokens_per_execution == 0.0
    assert report.weekly_breakdown == []
    assert report.tier_distribution == {}
    assert "No executions" in render(report)


def test_render_shows_weeks_and_tiers():
    events = [
        _event(2, tier="haiku", cost_by_tier={"haiku": 1.0, "sonnet": 9.0}),
        _event(9, tier="sonnet", cost_by_tier={"sonnet": 5.0}),
    ]

    text = render(analyze(events, "implement", period_days=30))

    assert "implement" in text
    assert "last 30 days" in text
    assert "2026-W45" in text and "2026-W46" in text
    assert "-50.0%" in text
    assert "haiku" in text and "sonnet" in text

from __future__ import annotations

from dataclasses import dataclass, field

from mc.metrics_db import MetricEvent
from mc.summary import _format_money, _format_tokens


@dataclass
class WeekMetrics:
    week: str
    executions: int
    tokens: int
    cost: float
    tokens_delta_pct: float | None
    cost_delta_pct: float | None


@dataclass
class TierStats:
    runs: int = 0
    runs_pct: float = 0.0
    cost: float = 0.0
    cost_pct: float = 0.0


@dataclass
class TrendReport:
    task: str
    period_days: int
    total_executions: int
    total_tokens: int
    total_cost: float
    avg_tokens_per_execution: float
    weekly_breakdown: list[WeekMetrics] = field(default_factory=list)
    tier_distribution: dict[str, TierStats] = field(default_factory=dict)


def _delta(current: float, previous: float | None) -> float | None:
    if previous is None or previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


def analyze(events: list[MetricEvent], task: str, period_days: int | None = None) -> TrendReport:
    if task:
        events = [e for e in events if task.lower() in e.task.lower()]

    if period_days is None:
        period_days = (max(e.ts for e in events).date() - min(e.ts for e in events).date()).days + 1 if events else 0

    weeks: dict[str, list[MetricEvent]] = {}
    for e in sorted(events, key=lambda e: e.ts):
        year, week, _ = e.ts.isocalendar()
        weeks.setdefault(f"{year}-W{week:02d}", []).append(e)

    weekly = []
    prev_tokens = prev_cost = None
    for label in sorted(weeks):
        group = weeks[label]
        tokens = sum(e.tokens_total for e in group)
        cost = sum(e.cost for e in group)
        weekly.append(WeekMetrics(label, len(group), tokens, cost, _delta(tokens, prev_tokens), _delta(cost, prev_cost)))
        prev_tokens, prev_cost = tokens, cost

    # Runs count on the initial routing tier; cost lands on the tier that actually executed.
    tiers: dict[str, TierStats] = {}
    for e in events:
        tiers.setdefault(e.tier, TierStats()).runs += 1
        for tier, cost in e.cost_by_tier.items():
            tiers.setdefault(tier, TierStats()).cost += cost
    total_runs = len(events)
    total_tier_cost = sum(t.cost for t in tiers.values())
    for stats in tiers.values():
        stats.runs_pct = round(stats.runs / total_runs * 100, 1) if total_runs else 0.0
        stats.cost_pct = stats.cost / total_tier_cost * 100 if total_tier_cost else 0.0

    total_tokens = sum(e.tokens_total for e in events)
    return TrendReport(
        task=task,
        period_days=period_days,
        total_executions=total_runs,
        total_tokens=total_tokens,
        total_cost=sum(e.cost for e in events),
        avg_tokens_per_execution=total_tokens / total_runs if total_runs else 0.0,
        weekly_breakdown=weekly,
        tier_distribution=tiers,
    )


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:+.1f}%"


def render(report: TrendReport, label: str | None = None) -> str:
    title = label or (f'task "{report.task}"' if report.task else "all tasks")
    lines = [f"Trends for {title} (last {report.period_days} days)", "━" * 60]

    if report.total_executions == 0:
        lines.append("No executions recorded for this filter.")
        return "\n".join(lines)

    lines += [
        f"Executions: {report.total_executions} | Tokens: {_format_tokens(report.total_tokens)} | "
        f"Cost: {_format_money(report.total_cost)}",
        f"Avg tokens / execution: {_format_tokens(round(report.avg_tokens_per_execution))}",
        "",
        "Week-over-week",
        f"{'Week':<10} {'Runs':>5} {'Tokens':>9} {'Δ':>8} {'Cost':>11} {'Δ':>8}",
        "─" * 60,
    ]
    for w in report.weekly_breakdown:
        lines.append(
            f"{w.week:<10} {w.executions:>5} {_format_tokens(w.tokens):>9} {_pct(w.tokens_delta_pct):>8} "
            f"{_format_money(w.cost):>11} {_pct(w.cost_delta_pct):>8}"
        )

    lines += [
        "",
        "Tier distribution (runs = initial routing, cost = actual execution)",
        f"{'Tier':<8} {'Runs':>5} {'Runs %':>7} {'Cost':>11} {'Cost %':>7}",
        "─" * 60,
    ]
    for tier, s in sorted(report.tier_distribution.items(), key=lambda kv: kv[1].cost, reverse=True):
        lines.append(f"{tier:<8} {s.runs:>5} {s.runs_pct:>6.1f}% {_format_money(s.cost):>11} {s.cost_pct:>6.1f}%")

    return "\n".join(lines)

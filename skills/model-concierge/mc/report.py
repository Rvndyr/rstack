from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from mc import metrics_db
from mc.metrics_db import MetricEvent
from mc.transcripts import Call, Spawn
from mc.pricing import cost, opus_baseline, single_session_extra_tokens, single_session_extra_cost
import json
import re

TASK_MAX = 60
TICKET_RE = re.compile(r'[A-Z]+-\d+')


@dataclass
class TaskBreakdown:
    task: str
    ticket: str
    tier: str
    executions: int
    tokens_total: int
    cost_total: float
    avg_tokens: float
    cost_by_tier: dict[str, float] = field(default_factory=dict)


@dataclass
class Report:
    period: tuple[date, date]
    days: int
    tokens_total: int
    cost_actual: float
    cost_opus: float
    cost_single_session: float
    saved_vs_opus: float
    saved_vs_opus_pct: float
    saved_context_tokens: int
    saved_context_cost: float
    monthly_projection: float
    annual_projection: float
    by_family: dict[str, dict] = field(default_factory=dict)
    by_ticket: list[dict] = field(default_factory=list)
    tier_share: dict[str, int] = field(default_factory=dict)
    delegated: int = 0
    inline: int = 0
    escalations: int = 0
    overrides: int = 0
    escalation_rate: float = 0.0
    tasks: list[dict] = field(default_factory=list)
    unpriced_models: set[str] = field(default_factory=set)
    skipped_lines: int = 0
    engineers: int = 1
    task_breakdowns: list[TaskBreakdown] = field(default_factory=list)
    by_task: dict[str, TaskBreakdown] = field(default_factory=dict)
    # Named task_by_ticket because by_ticket already holds the per-ticket cost list.
    task_by_ticket: dict[str, TaskBreakdown] = field(default_factory=dict)
    by_tier: dict[str, TaskBreakdown] = field(default_factory=dict)


def build(
    calls: list[Call],
    spawns: list[Spawn],
    events: list[dict],
    prices: dict,
    *,
    since: date,
    until: date,
    engineers: int = 1,
    skipped: int = 0,
    record: bool = True,
) -> Report:
    """Build a report from calls, spawns, events and prices."""

    # Calculate days (at least 1 to avoid division by zero)
    days = max((until - since).days, 1)

    # Calculate totals
    tokens_total = sum(
        c.input + c.cache_write + c.cache_read + c.output for c in calls
    )

    cost_actual = 0.0
    cost_opus_total = 0.0
    unpriced_models = set()
    by_family = {}

    for call in calls:
        call_cost = cost(call, prices)
        if call_cost is not None:
            cost_actual += call_cost

            # Track by family
            if call.family not in by_family:
                by_family[call.family] = {"tokens": 0, "cost": 0.0}
            by_family[call.family]["tokens"] += (
                call.input + call.cache_write + call.cache_read + call.output
            )
            by_family[call.family]["cost"] += call_cost
        else:
            unpriced_models.add(call.model)

        opus_cost = opus_baseline(call, prices)
        if opus_cost is not None:
            cost_opus_total += opus_cost

    # Calculate context savings
    saved_context_tokens_val = single_session_extra_tokens(calls, spawns)
    saved_context_cost_val = single_session_extra_cost(calls, spawns, prices)
    cost_single_session = cost_actual + saved_context_cost_val

    # Calculate savings
    saved_vs_opus = cost_opus_total - cost_actual
    saved_vs_opus_pct = (saved_vs_opus / cost_opus_total * 100) if cost_opus_total > 0 else 0.0

    # Calculate projections (total savings per day * 30 or 365 * engineers)
    total_saved_per_day = (saved_vs_opus + saved_context_cost_val) / days if days > 0 else 0
    monthly_projection = total_saved_per_day * 30 * engineers
    annual_projection = total_saved_per_day * 365 * engineers

    # Ticket attribution
    by_ticket_dict = {}
    spawn_to_ticket = {}

    # Build spawn -> ticket mapping from events
    for event in events:
        if event["event"] in ("route", "inline"):
            ticket = event.get("ticket", "-")
            task = event.get("task", "")
            session_id = event.get("session_id", "")

            # Find spawns that match this route
            for spawn in spawns:
                if spawn.session_id == session_id and spawn.description == task:
                    spawn_to_ticket[spawn.agent_id] = ticket

    # Also try regex matching on spawn description for ticket IDs
    ticket_regex = re.compile(r'[A-Z]+-\d+')
    for spawn in spawns:
        if spawn.agent_id not in spawn_to_ticket:
            match = ticket_regex.search(spawn.description)
            if match:
                spawn_to_ticket[spawn.agent_id] = match.group(0)

    # Attribute calls to tickets
    for call in calls:
        ticket = "(parent)"
        if call.agent_id:
            ticket = spawn_to_ticket.get(call.agent_id, "(unknown)")

        if ticket not in by_ticket_dict:
            by_ticket_dict[ticket] = {"ticket": ticket, "tokens": 0, "cost": 0.0, "opus_cost": 0.0}

        call_cost_val = cost(call, prices)
        opus_cost_val = opus_baseline(call, prices)

        by_ticket_dict[ticket]["tokens"] += (
            call.input + call.cache_write + call.cache_read + call.output
        )
        if call_cost_val is not None:
            by_ticket_dict[ticket]["cost"] += call_cost_val
        if opus_cost_val is not None:
            by_ticket_dict[ticket]["opus_cost"] += opus_cost_val

    by_ticket_list = sorted(by_ticket_dict.values(), key=lambda x: x["cost"], reverse=True)

    # Tier share
    tier_share = {}
    delegated = 0
    inline = 0

    for event in events:
        tier = event.get("tier", "sonnet")
        tier_share[tier] = tier_share.get(tier, 0) + 1

        if event["event"] == "route":
            delegated += 1
        elif event["event"] == "inline":
            inline += 1

    # Escalations
    escalations_count = sum(1 for e in events if e["event"] == "escalate")

    # Inferred escalations: two spawns for same (ticket, task) where second is higher tier
    tier_order = {"haiku": 0, "sonnet": 1, "opus": 2}
    seen_tasks = {}  # (ticket, task) -> tier

    # Check events for escalations
    for event in sorted(events, key=lambda e: e.get("ts", "")):
        if event["event"] not in ("route", "escalate"):
            continue

        ticket = event.get("ticket", "-")
        task = event.get("task", "")
        tier = event.get("tier", "sonnet")

        key = (ticket, task)
        if key in seen_tasks:
            prev_tier = seen_tasks[key]
            if tier_order.get(tier, 1) > tier_order.get(prev_tier, 1):
                escalations_count += 1

        seen_tasks[key] = tier

    # Also check spawns: multiple spawns with same description but increasing tiers
    seen_spawn_tasks = {}  # (session, description) -> tier
    for spawn in sorted(spawns, key=lambda s: s.ts):
        # Map spawn to tier from requested_model
        spawn_tier = "sonnet"
        if spawn.requested_model:
            if "haiku" in spawn.requested_model.lower():
                spawn_tier = "haiku"
            elif "opus" in spawn.requested_model.lower():
                spawn_tier = "opus"
            elif "sonnet" in spawn.requested_model.lower():
                spawn_tier = "sonnet"

        key = (spawn.session_id, spawn.description)
        if key in seen_spawn_tasks:
            prev_tier = seen_spawn_tasks[key]
            if tier_order.get(spawn_tier, 1) > tier_order.get(prev_tier, 1):
                escalations_count += 1

        seen_spawn_tasks[key] = spawn_tier

    overrides = sum(1 for e in events if e["event"] == "override")
    total_tasks = len(events) if events else 1
    escalation_rate = escalations_count / total_tasks if total_tasks > 0 else 0.0

    metric_events = _metric_events(calls, spawns, events, prices)
    task_breakdowns, by_task, task_by_ticket, by_tier = _task_views(metric_events)
    if record:
        metrics_db.append(metric_events)

    return Report(
        period=(since, until),
        days=days,
        tokens_total=tokens_total,
        cost_actual=cost_actual,
        cost_opus=cost_opus_total,
        cost_single_session=cost_single_session,
        saved_vs_opus=saved_vs_opus,
        saved_vs_opus_pct=saved_vs_opus_pct,
        saved_context_tokens=saved_context_tokens_val,
        saved_context_cost=saved_context_cost_val,
        monthly_projection=monthly_projection,
        annual_projection=annual_projection,
        by_family=by_family,
        by_ticket=by_ticket_list,
        tier_share=tier_share,
        delegated=delegated,
        inline=inline,
        escalations=escalations_count,
        overrides=overrides,
        escalation_rate=escalation_rate,
        tasks=[],  # Detailed per-task will be populated by report script if needed
        unpriced_models=unpriced_models,
        skipped_lines=skipped,
        engineers=engineers,
        task_breakdowns=task_breakdowns,
        by_task=by_task,
        task_by_ticket=task_by_ticket,
        by_tier=by_tier,
    )


def _spawn_tier(spawn: Spawn) -> str:
    model = (spawn.requested_model or "").lower()
    for tier in ("haiku", "opus", "sonnet"):
        if tier in model:
            return tier
    return "sonnet"


def _route_for(spawn: Spawn, routes: list[dict]) -> dict | None:
    task = spawn.description[:TASK_MAX]
    same_task = [r for r in routes if r.get("task", "") == task]
    candidates = [r for r in same_task if r.get("session_id") == spawn.session_id] or [
        r for r in same_task if not r.get("session_id")
    ]
    if not candidates:
        return None
    before = [r for r in candidates if r["_ts"] <= spawn.ts]
    return max(before, key=lambda r: r["_ts"]) if before else min(candidates, key=lambda r: r["_ts"])


def _metric_events(calls: list[Call], spawns: list[Spawn], events: list[dict], prices: dict) -> list[MetricEvent]:
    """One MetricEvent per routing decision; escalation retries fold into the run they escalate."""
    routes = []
    for e in events:
        if e.get("event") != "route":
            continue
        try:
            routes.append({**e, "_ts": datetime.fromisoformat(e["ts"])})
        except (KeyError, ValueError):
            continue

    calls_by_agent: dict[str, list[Call]] = {}
    for call in calls:
        if call.agent_id:
            calls_by_agent.setdefault(call.agent_id, []).append(call)

    runs: dict[tuple, dict] = {}
    for spawn in sorted(spawns, key=lambda s: s.ts):
        route = _route_for(spawn, routes)
        if route is not None:
            key = ("route", id(route))
            ticket, task, tier, ts = route.get("ticket", "-"), route["task"], route.get("tier", "sonnet"), route["_ts"]
        else:
            key = ("spawn", spawn.agent_id)
            match = TICKET_RE.search(spawn.description)
            ticket = match.group(0) if match else "-"
            task, tier, ts = spawn.description[:TASK_MAX], _spawn_tier(spawn), spawn.ts

        run = runs.setdefault(key, {
            "ts": ts, "ticket": ticket, "task": task, "tier": tier,
            "session_id": spawn.session_id, "agent_id": spawn.agent_id,
            "input": 0, "cache_write": 0, "cache_read": 0, "output": 0,
            "cost": 0.0, "cost_by_tier": {},
        })
        for call in calls_by_agent.get(spawn.agent_id, []):
            run["input"] += call.input
            run["cache_write"] += call.cache_write
            run["cache_read"] += call.cache_read
            run["output"] += call.output
            call_cost = cost(call, prices) or 0.0
            run["cost"] += call_cost
            run["cost_by_tier"][call.family] = run["cost_by_tier"].get(call.family, 0.0) + call_cost

    return [
        MetricEvent(
            ts=r["ts"], ticket=r["ticket"], task=r["task"], tier=r["tier"],
            session_id=r["session_id"], agent_id=r["agent_id"],
            tokens_input=r["input"], tokens_cache_write=r["cache_write"],
            tokens_cache_read=r["cache_read"], tokens_output=r["output"],
            tokens_total=r["input"] + r["cache_write"] + r["cache_read"] + r["output"],
            cost=r["cost"], cost_by_tier=r["cost_by_tier"],
        )
        for r in sorted(runs.values(), key=lambda r: r["ts"])
    ]


def _merge(rows: list[TaskBreakdown], task: str | None = None, ticket: str | None = None, tier: str | None = None) -> TaskBreakdown:
    def label(values: set[str], forced: str | None, plural: str) -> str:
        if forced is not None:
            return forced
        return values.pop() if len(values) == 1 else plural

    executions = sum(r.executions for r in rows)
    tokens = sum(r.tokens_total for r in rows)
    cost_by_tier: dict[str, float] = {}
    for r in rows:
        for t, c in r.cost_by_tier.items():
            cost_by_tier[t] = cost_by_tier.get(t, 0.0) + c
    return TaskBreakdown(
        task=label({r.task for r in rows}, task, "(multiple)"),
        ticket=label({r.ticket for r in rows}, ticket, "(multiple)"),
        tier=label({r.tier for r in rows}, tier, "(mixed)"),
        executions=executions,
        tokens_total=tokens,
        cost_total=sum(r.cost_total for r in rows),
        avg_tokens=tokens / executions if executions else 0.0,
        cost_by_tier=cost_by_tier,
    )


def _task_views(metric_events: list[MetricEvent]):
    grouped: dict[tuple, list[MetricEvent]] = {}
    for e in metric_events:
        grouped.setdefault((e.task, e.ticket, e.tier), []).append(e)

    breakdowns = []
    for (task, ticket, tier), group in grouped.items():
        cost_by_tier: dict[str, float] = {}
        for e in group:
            for t, c in e.cost_by_tier.items():
                cost_by_tier[t] = cost_by_tier.get(t, 0.0) + c
        tokens = sum(e.tokens_total for e in group)
        breakdowns.append(TaskBreakdown(
            task=task, ticket=ticket, tier=tier, executions=len(group),
            tokens_total=tokens, cost_total=sum(e.cost for e in group),
            avg_tokens=tokens / len(group), cost_by_tier=cost_by_tier,
        ))
    breakdowns.sort(key=lambda b: b.cost_total, reverse=True)

    def by(attr: str) -> dict[str, TaskBreakdown]:
        keys = dict.fromkeys(getattr(b, attr) for b in breakdowns)
        return {k: _merge([b for b in breakdowns if getattr(b, attr) == k], **{attr: k}) for k in keys}

    # Runs count on the initial tier; cost and tokens land on the tier that actually executed.
    tier_tokens: dict[str, int] = {}
    for e in metric_events:
        total_cost = sum(e.cost_by_tier.values())
        for t, c in e.cost_by_tier.items():
            share = c / total_cost if total_cost else 1 / len(e.cost_by_tier)
            tier_tokens[t] = tier_tokens.get(t, 0) + round(e.tokens_total * share)
    tiers = dict.fromkeys([b.tier for b in breakdowns] + list(tier_tokens))
    by_tier = {}
    for t in tiers:
        runs = sum(b.executions for b in breakdowns if b.tier == t)
        by_tier[t] = TaskBreakdown(
            task="(all)", ticket="(all)", tier=t, executions=runs,
            tokens_total=tier_tokens.get(t, 0),
            cost_total=sum(b.cost_by_tier.get(t, 0.0) for b in breakdowns),
            avg_tokens=tier_tokens.get(t, 0) / runs if runs else 0.0,
            cost_by_tier={t: sum(b.cost_by_tier.get(t, 0.0) for b in breakdowns)},
        )

    return breakdowns, by("task"), by("ticket"), by_tier


def to_json(report: Report) -> str:
    data = asdict(report)
    data["unpriced_models"] = sorted(report.unpriced_models)
    return json.dumps(data, default=str, indent=2)

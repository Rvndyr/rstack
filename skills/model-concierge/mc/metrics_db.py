from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime

from mc.paths import metrics_file


@dataclass
class MetricEvent:
    ts: datetime
    ticket: str
    task: str
    tier: str
    session_id: str
    agent_id: str | None
    tokens_input: int
    tokens_cache_write: int
    tokens_cache_read: int
    tokens_output: int
    tokens_total: int
    cost: float
    # Actual execution cost keyed by call.family; `tier` is the initial routing tier.
    cost_by_tier: dict[str, float] = field(default_factory=dict)

    def key(self) -> tuple:
        return (self.session_id, self.agent_id, self.ts.isoformat(), self.task)


def _to_row(event: MetricEvent) -> dict:
    row = asdict(event)
    row["ts"] = event.ts.isoformat()
    return row


def _from_row(row: dict) -> MetricEvent:
    row = dict(row)
    row["ts"] = datetime.fromisoformat(row["ts"])
    return MetricEvent(**row)


def append(events: list[MetricEvent]) -> None:
    if not events:
        return
    path = metrics_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for event in events:
            f.write(json.dumps(_to_row(event)) + "\n")


def query(
    task_pattern: str | None = None,
    ticket: str | None = None,
    tier: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[MetricEvent]:
    path = metrics_file()
    if not path.exists():
        return []

    # Overlapping report windows re-append the same execution; the latest row wins.
    latest: dict[tuple, MetricEvent] = {}
    for line in path.read_text().splitlines():
        try:
            event = _from_row(json.loads(line))
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            continue
        latest.pop(event.key(), None)
        latest[event.key()] = event

    pattern = task_pattern.lower() if task_pattern else None
    result = []
    for event in latest.values():
        if pattern and pattern not in event.task.lower():
            continue
        if ticket and event.ticket != ticket:
            continue
        if tier and event.tier != tier:
            continue
        if since and event.ts < since:
            continue
        if until and event.ts > until:
            continue
        result.append(event)

    return sorted(result, key=lambda e: e.ts)

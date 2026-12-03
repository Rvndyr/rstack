from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from mc.paths import log_file

VALID_EVENTS = {"route", "escalate", "override", "inline"}
VALID_TIERS = {"haiku", "sonnet", "opus"}


def append(event: str, *, ticket: str, task: str, tier: str, reason: str = "", session_id: str = "", cwd: str = "") -> dict:
    if event not in VALID_EVENTS:
        raise ValueError(f"Unknown event: {event}")
    if tier not in VALID_TIERS:
        raise ValueError(f"Unknown tier: {tier}")

    if not session_id:
        session_id = os.environ.get("CLAUDE_SESSION_ID", "")
    if not cwd:
        cwd = os.getcwd()

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "ticket": ticket,
        "task": task[:60],
        "tier": tier,
        "reason": reason[:60],
        "session_id": session_id,
        "cwd": cwd,
    }

    log = log_file()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(json.dumps(entry) + "\n")

    return entry


def read(since: datetime | None = None, until: datetime | None = None) -> list[dict]:
    log = log_file()
    if not log.exists():
        return []

    events = []
    for line in log.read_text().splitlines():
        try:
            event = json.loads(line)
            ts = datetime.fromisoformat(event["ts"])
            if since and ts < since:
                continue
            if until and ts > until:
                continue
            events.append(event)
        except (json.JSONDecodeError, KeyError, ValueError):
            continue

    return events


def main():
    if len(sys.argv) < 5:
        print("usage: mc-log <route|escalate|override|inline> <ticket> <task> <tier> [reason]", file=sys.stderr)
        sys.exit(1)

    event, ticket, task, tier = sys.argv[1:5]
    reason = sys.argv[5] if len(sys.argv) > 5 else ""

    try:
        append(event, ticket=ticket, task=task, tier=tier, reason=reason)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(2)

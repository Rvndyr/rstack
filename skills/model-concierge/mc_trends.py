#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///

import argparse
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from mc import metrics_db
from mc.trends import analyze, render


def _window(value: str) -> int:
    match = re.fullmatch(r"(\d+)([dw])", value)
    if not match:
        raise argparse.ArgumentTypeError("use Nd or Nw, e.g. 30d or 4w")
    n = int(match.group(1))
    return n * 7 if match.group(2) == "w" else n


def main():
    parser = argparse.ArgumentParser(description="Show per-task token and cost trends from metrics history")
    parser.add_argument("--task", help="Case-insensitive substring of the task description", default=None)
    parser.add_argument("--ticket", help="Ticket key, e.g. EAT-123", default=None)
    parser.add_argument("--tier", choices=["haiku", "sonnet", "opus"], help="Initial routing tier", default=None)
    parser.add_argument("--last", type=_window, metavar="Nd|Nw", help="Look-back window (default 30d)", default=30)
    args = parser.parse_args()

    since = datetime.now(timezone.utc) - timedelta(days=args.last)
    events = metrics_db.query(task_pattern=args.task, ticket=args.ticket, tier=args.tier, since=since)

    filters = [f'task "{args.task}"' if args.task else None, args.ticket, f"tier {args.tier}" if args.tier else None]
    label = ", ".join(f for f in filters if f) or "all tasks"

    print(render(analyze(events, args.task or "", period_days=args.last), label=label))


if __name__ == "__main__":
    main()

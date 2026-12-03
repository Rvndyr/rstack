#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["reportlab", "matplotlib"]
# ///

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add repo root to path so we can import mc.*
sys.path.insert(0, str(Path(__file__).parent))

from mc.paths import home, projects, root
from mc.config import load
from mc.log import read as read_log
from mc.transcripts import load as load_transcripts
from mc.report import build, to_json
from mc.summary import render as render_summary, render_tasks
from mc.pdf import output_path, render as render_pdf


def main():
    parser = argparse.ArgumentParser(description="Generate Model Concierge savings report")
    parser.add_argument("--since", help="Start date (YYYY-MM-DD)", default=None)
    parser.add_argument("--until", help="End date (YYYY-MM-DD)", default=None)
    parser.add_argument("--ticket", help="Filter by ticket key", default=None)
    parser.add_argument("--engineers", type=int, help="Engineer multiplier for projections", default=1)
    parser.add_argument("--by-task", action="store_true", help="Print the per-task breakdown table")
    parser.add_argument("--json", type=Path, metavar="PATH", help="Export the full report as JSON", default=None)

    args = parser.parse_args()

    # Default to last 30 days
    if args.until:
        until = datetime.strptime(args.until, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    else:
        until = datetime.now(timezone.utc)

    if args.since:
        since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    else:
        since = until - timedelta(days=30)

    # Load data
    calls, spawns, skipped = load_transcripts(projects(), since, until)

    # Load events
    events = read_log(since=since, until=until)

    # Filter by ticket if specified
    if args.ticket:
        events = [e for e in events if e.get("ticket") == args.ticket]
        # Also filter calls/spawns attributed to this ticket
        # (This is a simplified filter - a full implementation would do better)

    # Load pricing
    pricing_path = root() / "pricing.json"
    import json
    prices = json.loads(pricing_path.read_text())["per_mtok"]

    # Build report
    report = build(
        calls, spawns, events, prices,
        since=since.date(),
        until=until.date(),
        engineers=args.engineers,
        skipped=skipped,
    )

    # Generate PDF
    desktop = home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)

    pdf_path = output_path(desktop, datetime.now())
    render_pdf(report, pdf_path)

    # Print summary
    summary = render_summary(report, pdf_path)
    print(summary)

    if args.by_task:
        print()
        print(render_tasks(report))

    if args.json:
        args.json.write_text(to_json(report))
        print(f"JSON: {args.json}")


if __name__ == "__main__":
    main()

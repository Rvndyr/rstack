---
name: mc-report
description: Generate Model Concierge savings report showing tokens and cost saved vs baselines
---

# Model Concierge Report Skill

Generate a savings report showing tokens and cost saved by routing tasks to optimal models.

## Usage

```bash
cd ~/.claude/model-concierge && uv run mc_report.py [OPTIONS]
```

## Options

- `--since YYYY-MM-DD` - Start date (default: 30 days ago)
- `--until YYYY-MM-DD` - End date (default: today)
- `--ticket KEY` - Filter by ticket (e.g., `--ticket EAT-1234`)
- `--engineers N` - Multiply projections by N engineers (default: 1)

## Output

1. **CLI summary** (printed to stdout):
   - Period covered
   - Total tokens and actual cost
   - Savings vs all-Opus baseline
   - Context savings (estimated)
   - Monthly and annual projections
   - Top tickets by cost
   - Tier distribution
   - Escalation rate
   - PDF path

2. **Detailed PDF** saved to `~/Desktop/model-concierge-report-YYYY-MM-DD.pdf`:
   - Headline metrics
   - Per-ticket breakdown
   - Tier distribution and escalation rates
   - Method and caveats

## Examples

```bash
# Default: last 30 days
/mc-report

# Specific date range
/mc-report --since 2026-11-01 --until 2026-11-30

# Single ticket analysis
/mc-report --ticket EAT-4197

# Project cost for 10 engineers
/mc-report --engineers 10
```

## What It Shows

**Actual cost**: What Model Concierge actually spent (Haiku/Sonnet/Opus mix)

**All-Opus baseline**: What the same work would cost if everything ran on Opus

**Single-session baseline**: Estimated cost if all work stayed in one long Sonnet session (re-sending full context for each child step)

**Savings**: Actual cost vs both baselines

**Projections**: Multiply daily savings × 30 (monthly) or × 365 (annual) × engineers

## When to Run

- After completing a ticket with delegated tasks
- Weekly/monthly to track cumulative savings
- Before presenting to management (use `--engineers` for org-wide projection)

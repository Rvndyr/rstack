# Model Concierge

**Cost-optimized parent/child agent routing for Claude Code**

Model Concierge is a Sonnet parent session that delegates tasks to child agents on the most cost-effective Claude model tier (Haiku/Sonnet/Opus). It tracks token usage across sessions, generates savings reports, and provides per-task metrics with historical trend analysis.

## Features

### 🎯 Smart Routing
- **Automatic tier classification**: Opus for architecture, Haiku for mechanical tasks, Sonnet for implementation
- **Manual overrides**: Prefix with `!haiku`, `!sonnet`, or `!opus` to force a tier
- **Escalation handling**: Automatically retries on higher tier when blocked
- **Delegation threshold**: Only routes multi-step tasks; keeps simple operations inline

### 📊 Comprehensive Reporting
- **Token savings**: Compare against two baselines (all-Opus, single-session overhead)
- **Per-task metrics**: Track token usage by task, ticket, and tier
- **Historical trends**: Week-over-week analysis with cost/run distribution
- **Multiple formats**: CLI tables, PDF reports, JSON export

### 📈 Metrics & Analysis
- **Real-time tracking**: Logs every routing decision and escalation
- **Historical persistence**: Append-only metrics database (`metrics-history.jsonl`)
- **Trend analysis**: `mc_trends` tool for time-series queries
- **Tier distribution**: Shows initial routing (runs %) vs actual execution (cost %)

## How It Works

```
┌─────────────────────────────────────────────────────────────┐
│                     Sonnet Parent Session                    │
│  - Receives user request                                     │
│  - Classifies task complexity                                │
│  - Delegates to child agent on optimal tier                  │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
        ┌──────────┐    ┌──────────┐    ┌──────────┐
        │  Haiku   │    │  Sonnet  │    │   Opus   │
        │  Child   │    │  Child   │    │  Child   │
        │          │    │          │    │          │
        │ $0.10/M  │    │ $2.00/M  │    │ $4.00/M  │
        │  input   │    │  input   │    │  input   │
        └──────────┘    └──────────┘    └──────────┘
              │               │               │
              └───────────────┴───────────────┘
                              │
                    Reports back to parent
```

**Key Insight**: Routing reduces costs by using cheaper models for routine work, while keeping Opus available for complex architecture and analysis tasks. Prompt caching across child agents (via shared brief headers) further reduces token overhead.

## Installation

### 1. Clone or Copy

```bash
# Option A: Clone to your work directory
git clone <repo-url> ~/work/model-concierge
cd ~/work/model-concierge

# Option B: Copy from rstack
cp -r ~/rstack/skills/model-concierge ~/work/model-concierge
cd ~/work/model-concierge
```

### 2. Install to Claude Code

```bash
# Install skills and agents (symlinks to ~/.claude/)
bash install.sh

# Optional: Register UserPromptSubmit hook for automatic routing
bash install.sh --with-hook
```

This creates:
- `~/.claude/skills/model-concierge/` - routing skill
- `~/.claude/skills/mc-report/` - reporting skill
- `~/.claude/agents/mc-haiku.md` - Haiku child agent
- `~/.claude/agents/mc-sonnet.md` - Sonnet child agent
- `~/.claude/agents/mc-opus.md` - Opus child agent
- (Optional) UserPromptSubmit hook in `~/.claude/settings.json`

### 3. Configure

Edit `config.json` to customize routing rules:

```json
{
  "enabled": true,
  "prompt_hook": false,
  "parent_tier": "sonnet",
  "rules": [
    {"name": "opus", "tier": "opus", "patterns": ["architect", "evaluate", ...]},
    {"name": "haiku", "tier": "haiku", "patterns": ["git commit", "rename", ...]},
    {"name": "sonnet", "tier": "sonnet", "patterns": ["implement", "fix", ...]}
  ],
  "default_tier": "sonnet"
}
```

## Usage

### Basic Routing

From your Sonnet parent session:

```bash
# In Claude Code chat
/model-concierge implement user authentication with tests
```

Model Concierge will:
1. Classify the task (matches "implement" → Sonnet tier)
2. Create a brief for the child agent
3. Spawn mc-sonnet child with the brief
4. Log the routing decision
5. Handle the response (DONE/BLOCKED/ESCALATE)

### Manual Override

```bash
# Force Opus tier for complex analysis
/model-concierge !opus evaluate tradeoffs between microservices vs monolith

# Force Haiku for simple mechanical task
/model-concierge !haiku git commit all changes with message "fix typo"
```

### Generate Reports

```bash
# Basic report (last 30 days)
uv run python3 mc_report.py

# Custom date range
uv run python3 mc_report.py --since 2026-11-01 --until 2026-11-30

# Filter by ticket
uv run python3 mc_report.py --ticket EAT-123

# Show per-task breakdown
uv run python3 mc_report.py --by-task

# Export as JSON
uv run python3 mc_report.py --json report.json

# Team report (cost per engineer)
uv run python3 mc_report.py --engineers 5
```

**Output**: 
- CLI summary (≤15 lines)
- PDF report saved to `~/Desktop/model-concierge-YYYY-MM-DD-HHMM.pdf`

### Analyze Trends

```bash
# Task-specific trends
uv run python3 mc_trends.py --task "implement" --last 30d

# Ticket analysis
uv run python3 mc_trends.py --ticket EAT-123

# Tier analysis
uv run python3 mc_trends.py --tier sonnet --last 7d
```

**Output**: Week-over-week breakdown with:
- Total executions and tokens
- Cost trends
- Tier distribution (runs % vs cost %)
- Delta from previous periods

## Configuration

### Environment Variables

```bash
# Override default paths
export MC_ROOT=~/work/model-concierge        # Repo root
export MC_HOME=~                              # Home directory
export MC_PROJECTS=~/.claude/projects         # Claude Code projects
export MC_LOG_FILE=~/mc-log.jsonl            # Event log location
export MC_METRICS_FILE=~/metrics-history.jsonl  # Metrics database
```

### Config Options

**`config.json`**:
- `enabled`: Master switch (true/false)
- `prompt_hook`: Enable automatic classification on prompt submit
- `parent_tier`: Expected parent session model (sonnet)
- `rules`: Classification patterns for each tier
- `default_tier`: Fallback when no pattern matches
- `override_prefixes`: Map prefixes to tiers (!haiku → haiku)

### Routing Rules

Patterns are matched as **whole words** (case-insensitive):
- `"implement"` matches "implement API" but not "reimplementation"
- First matching rule wins
- Use `default_tier` as fallback

## Architecture

### Core Components

```
mc/
├── paths.py          # Path resolution (MC_ROOT, MC_HOME, MC_PROJECTS)
├── config.py         # Load config.json
├── classify.py       # Tier classification from task text
├── log.py            # Event logging (route/escalate/override/inline)
├── transcripts.py    # Parse Claude Code session transcripts
├── pricing.py        # Token cost calculation and baselines
├── report.py         # Aggregate metrics and build Report dataclass
├── summary.py        # CLI rendering (≤15 lines + task table)
├── pdf.py            # PDF report generation (reportlab + matplotlib)
├── metrics_db.py     # Historical metrics persistence (append/query)
└── trends.py         # Time-series analysis and week-over-week deltas
```

### Data Flow

```
1. User prompt → model-concierge skill
2. Classify task → tier (haiku/sonnet/opus)
3. Log event → mc-log.jsonl
4. Spawn child agent (mc-haiku.md / mc-sonnet.md / mc-opus.md)
5. Child executes → Claude API calls logged in transcript
6. Child returns → parent continues or escalates
7. Report generation:
   - Load transcripts (calls, spawns)
   - Load events (route, escalate, override)
   - Calculate costs and baselines
   - Build per-task breakdowns
   - Append to metrics-history.jsonl
   - Render CLI + PDF
8. Trends analysis:
   - Query metrics-history.jsonl
   - Group by week
   - Calculate deltas and distributions
```

### File Formats

**`mc-log.jsonl`** (event log):
```json
{"ts": "2026-12-03T07:52:00Z", "event": "route", "ticket": "EAT-123", 
 "task": "implement API endpoint", "tier": "sonnet", "reason": "matches implement pattern",
 "session_id": "abc123", "cwd": "/path/to/repo"}
```

**`metrics-history.jsonl`** (historical metrics):
```json
{"ts": "2026-12-03T08:30:00Z", "ticket": "EAT-123", "task": "implement API endpoint",
 "tier": "sonnet", "session_id": "abc123", "agent_id": "xyz789",
 "tokens_input": 50000, "tokens_cache_write": 5000, "tokens_cache_read": 20000,
 "tokens_output": 10000, "tokens_total": 85000, "cost": 1.75,
 "cost_by_tier": {"sonnet": 1.75}}
```

### Key Algorithms

**Tier Distribution** (runs % vs cost %):
1. **Runs**: Count initial routing decisions from `route` events
2. **Costs**: Accumulate from actual API calls by `call.family`
3. Example: Task routed to Haiku 3x (20% of runs) but escalated to Sonnet → cost is 97% on Sonnet

**Escalation Detection**:
1. Explicit: `ESCALATE` return from child + new spawn at higher tier
2. Inferred: Two spawns for same (ticket, task) where second is higher tier

**Ticket Attribution**:
1. Match spawn to latest `route` event in same session
2. Fallback: regex `[A-Z]+-\d+` from task description
3. Use `-` for unmatched

## Baselines

Reports compare actual costs against two baselines:

1. **All-Opus Baseline**: What if every task ran on Opus?
   - Shows raw tier-switching savings
   - Ignores parent/child overhead

2. **Single-Session Baseline**: What if no child agents (all in parent session)?
   - Estimates extra context from NOT forking
   - Each spawn costs (parent_context × cache_read_rate)
   - Shows multi-session overhead savings

**Net Savings** = `all_opus_cost - actual_cost - single_session_overhead`

## Testing

```bash
# Run all tests
uv run --with pytest --with reportlab --with matplotlib pytest

# Run specific test file
uv run --with pytest pytest tests/test_report.py -v

# Run with coverage
uv run --with pytest pytest --cov=mc --cov-report=term-missing
```

**Current**: 68 tests, 100% pass rate

## Pricing (as of 2026-11-25)

Based on `pricing.json` (Claude 5.5 models):

| Tier | Input | Output | Cache Write | Cache Read |
|------|-------|--------|-------------|------------|
| Haiku | $0.10/M | $0.50/M | $0.125/M | $0.01/M |
| Sonnet | $2.00/M | $10.00/M | $2.50/M | $0.10/M |
| Opus | $4.00/M | $20.00/M | $5.00/M | $0.20/M |

**Cache TTL**: 5 minutes (default). Shared brief headers across children maximize cache reuse.

## Removing Model Matchmaker

If you previously used Model Matchmaker, run the removal script:

```bash
bash scripts/remove_matchmaker.sh
```

This backs up to `matchmaker-backup/` and removes:
- `~/.claude/hooks/cc-*`
- PreToolUse hook from settings.json
- `mm-control.sh` source lines from ~/.bashrc
- `cc` alias from ~/.bashrc

## Project Structure

```
model-concierge/
├── README.md                 # This file
├── config.json               # Routing configuration
├── pricing.json              # Claude API pricing
├── install.sh                # Installer (symlinks to ~/.claude/)
├── mc/                       # Core library
│   ├── __init__.py
│   ├── paths.py
│   ├── config.py
│   ├── classify.py
│   ├── log.py
│   ├── transcripts.py
│   ├── pricing.py
│   ├── report.py
│   ├── summary.py
│   ├── pdf.py
│   ├── metrics_db.py
│   └── trends.py
├── bin/
│   └── mc-log               # CLI for manual event logging
├── mc_report.py             # Report generation (PEP 723 script)
├── mc_trends.py             # Trends analysis (PEP 723 script)
├── skills/
│   ├── model-concierge/
│   │   └── SKILL.md         # Routing skill
│   └── mc-report/
│       └── SKILL.md         # Reporting skill
├── agents/
│   ├── mc-haiku.md          # Haiku child agent
│   ├── mc-sonnet.md         # Sonnet child agent
│   └── mc-opus.md           # Opus child agent
├── hooks/
│   └── mc-route             # Optional UserPromptSubmit hook
├── scripts/
│   └── remove_matchmaker.sh # Model Matchmaker removal
├── tests/
│   ├── conftest.py
│   ├── test_*.py           # Test suite
│   └── fixtures/           # Test data
└── docs/
    ├── 2026-11-25-model-concierge-design.md
    └── 2026-11-25-model-concierge-plan.md
```

## FAQ

**Q: When should I use Model Concierge vs direct model selection?**  
A: Use Model Concierge for multi-step tasks where tier optimization matters. For single-turn requests, just use `/model opus` or `/model haiku` directly.

**Q: What if the classifier chooses wrong?**  
A: Use manual override (`!opus task description`) or update `config.json` patterns.

**Q: Does this work with other Claude frontends?**  
A: Currently Claude Code only. Requires access to session transcripts at `~/.claude/projects/`.

**Q: How often should I run reports?**  
A: Weekly or monthly to track trends. The metrics database persists across reports.

**Q: Can I use this in a team?**  
A: Yes! Each team member installs individually. Use `--engineers N` flag to get per-engineer cost estimates.

**Q: What's the cache TTL?**  
A: 5 minutes (Anthropic default). Shared brief headers across children maximize reuse within this window.

## Contributing

This is a personal efficiency tool, but contributions welcome:

1. Fork the repo
2. Create feature branch
3. Write tests (TDD workflow)
4. Submit PR with:
   - Test coverage for new code
   - Updated README if behavior changes
   - Example output for new features

## License

MIT License - see repo for details

## Credits

Built with Claude Code and routed through Model Concierge itself (dogfooding!).

**Cost to build Model Concierge**: ~$50 across 52 delegated tasks (mostly Sonnet, with Opus for architecture decisions).

---

**Version**: 1.0.0  
**Last Updated**: 2026-12-03

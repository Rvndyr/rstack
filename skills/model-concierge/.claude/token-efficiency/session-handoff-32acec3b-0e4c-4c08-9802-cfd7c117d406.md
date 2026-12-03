# Model Concierge - Session Handoff

**Session ID:** 32acec3b-0e4c-4c08-9802-cfd7c117d406  
**Date:** 2026-11-25  
**Status:** Tasks 1-4 complete, Task 5 in progress

## Goal

Build Model Concierge: a parent/child routing system where a Sonnet parent session delegates tasks to child agents on the optimal model (Haiku/Sonnet/Opus) based on task criteria. Includes an `/mc-report` command that shows token and cost savings vs baselines.

## Current State

**Repository:** `~/work/model-concierge` (local git repo, no remote)  
**Branch:** `main`  
**Latest commit:** `d49b90a` - "Add transcript loader"

### Completed (Tasks 1-4 of 8):
- ✅ Task 1: Repo scaffold, paths.py, Model Matchmaker removal script (tested and run on real system)
- ✅ Task 2: Config and classifier (tier rules: Opus → Haiku → Sonnet → default)
- ✅ Task 3: Event logger (`mc-log` CLI, append/read with 60-char caps)
- ✅ Task 4: Transcript loader (deduplicates by message.id, matches spawns to subagents)

### In Progress:
- **Task 5:** Pricing and baselines (need to fetch current Anthropic prices and implement cost/baseline calculations)

### Remaining:
- Task 6: Report aggregation and CLI summary
- Task 7: PDF renderer and `mc_report.py` entry point
- Task 8: Skills, child agents, optional hook, and install

## Decisions Made

1. **Repo location:** `~/work/model-concierge` instead of `~/.claude/model-concierge` (user: "add the files to the work folder")
2. **No worktree:** brand-new local repo, user authorized local commits on main
3. **Parent tier:** Sonnet (already set as default in `~/.claude/settings.json`)
4. **Routing criteria:** Matchmaker table (Opus → Haiku → Sonnet, first match wins)
5. **Delegation threshold:** Only tasks > a few steps go to children
6. **Model Matchmaker removed:** Backed up to `~/work/model-concierge/matchmaker-backup/`, removed from hooks/settings/bashrc

## Files Touched

### Created:
```
~/work/model-concierge/
├── .gitignore
├── config.json (tier rules, patterns, override prefixes)
├── pyproject.toml (pytest config)
├── mc/
│   ├── __init__.py
│   ├── paths.py (root/home/projects/log_file helpers)
│   ├── config.py (load config.json)
│   ├── classify.py (tier classifier with regex word boundaries)
│   ├── log.py (append/read events, CLI main)
│   └── transcripts.py (Call/Spawn dataclasses, load with deduplication)
├── bin/
│   └── mc-log (executable Python entry point)
├── scripts/
│   └── remove_matchmaker.sh (removes MM files, hooks, bashrc lines)
├── tests/
│   ├── test_remove_matchmaker.py
│   ├── test_classify.py
│   ├── test_log.py
│   ├── test_transcripts.py
│   └── fixtures/projects/-proj/ (test transcript JSONL files)
└── docs/
    ├── 2026-11-25-model-concierge-design.md
    └── 2026-11-25-model-concierge-plan.md
```

### Modified:
- `~/.claude/settings.json` - removed PreToolUse hook for cc-effort-advisor
- `~/.bashrc` - removed `alias cc=...` and `source mm-control.sh` lines
- `~/.claude/hooks/` - removed all MM files (backed up)

## Commands Run

```bash
# Repo setup
git init ~/work/model-concierge
git commit -m "Add Model Concierge design and plan"
git commit -m "Scaffold Model Concierge and remove Model Matchmaker"
git commit -m "Add tier config and classifier"
git commit -m "Add mc-log event logger"
git commit -m "Add transcript loader"

# Tests (all passing)
uv run --with pytest pytest tests/test_remove_matchmaker.py -q  # 1 passed
uv run --with pytest pytest tests/test_classify.py -q           # 7 passed
uv run --with pytest pytest tests/test_log.py -q                # 4 passed
uv run --with pytest pytest tests/test_transcripts.py -q        # 5 passed

# Real removal
bash ~/work/model-concierge/scripts/remove_matchmaker.sh
```

## Technical Context

### Test-Driven Flow (TDD):
- Write failing test first
- Watch it fail (verify correct failure reason)
- Implement minimal code to pass
- Watch it pass
- Commit

### Key Constraints:
- Paths via `MC_ROOT`/`MC_HOME`/`MC_PROJECTS` env vars (defaults to repo dir / $HOME / ~/.claude/projects)
- Classifier: whole-word regex with `\b`, case-insensitive, first match wins
- Log events: `route|escalate|override|inline`, capped at 60 chars
- Transcript deduplication: keep last occurrence of each `message.id`
- Spawn matching: find tool_use before subagent start time

## Open Questions

1. **Pricing source:** Need to fetch current Anthropic list prices for Haiku/Sonnet/Opus 5.5 (Claude API skill has them cached as of 2026-11-03)
2. **Copy to personal folder:** User wants a copy in `~/personal/model-concierge` (and mentioned rstack repo but hasn't decided)
3. **Single-session baseline model:** Which effort level to use for the "all in one session" estimate?

## Next Steps

1. **Complete Task 5** (pricing and baselines):
   - Create `pricing.json` with current Claude 5.5 prices
   - Implement `mc/pricing.py` with `cost()`, `opus_baseline()`, `single_session_extra_tokens()`, `single_session_extra_cost()`
   - Write tests in `tests/test_pricing.py`
   - Run tests, commit

2. **Task 6** (report aggregation):
   - Implement `mc/report.py` with `build()` returning Report dataclass
   - Implement `mc/summary.py` with `render()` for CLI output
   - Ticket attribution logic (spawn → latest route event)
   - Inferred escalation detection
   - Tests, commit

3. **Task 7** (PDF renderer):
   - Implement `mc/pdf.py` with `output_path()` and `render()`
   - Create `mc_report.py` as PEP 723 script with reportlab/matplotlib deps
   - Tests (including never-overwrites check)
   - Run against real data, commit

4. **Task 8** (skills and agents):
   - Write skills: `model-concierge/SKILL.md`, `mc-report/SKILL.md`
   - Write agents: `mc-haiku.md`, `mc-sonnet.md`, `mc-opus.md`
   - Write optional hook: `mc-route` (UserPromptSubmit)
   - Write `install.sh` (symlinks skills/agents, optionally registers hook)
   - Tests, manual verification, commit

5. **Copy to personal folder:**
   - `cp -r ~/work/model-concierge ~/personal/model-concierge`
   - Decide about rstack repo

## Ledger Location

Progress tracked in: `~/work/model-concierge/.superpowers/sdd/2026-11-25-model-concierge-plan/progress.md`

## Test Verification Commands

```bash
cd ~/work/model-concierge

# Task 5 (when complete)
uv run --with pytest pytest tests/test_pricing.py -q

# Task 6 (when complete)
uv run --with pytest pytest tests/test_report.py -q

# Task 7 (when complete)
uv run --with pytest pytest tests/test_pdf.py -q
uv run --with pytest --with reportlab --with matplotlib pytest -v

# Task 8 (when complete)
uv run --with pytest pytest tests/test_route_hook.py tests/test_install.py -q
bash install.sh
ls -l ~/.claude/skills/model-concierge ~/.claude/agents/mc-*.md
```

# Model Concierge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Model Concierge parent/child routing skill and the `/mc-report` savings report, and remove Model Matchmaker.

**Architecture:** The source lives in a small git repo at `~/.claude/model-concierge/`. A Python package `mc/` holds the classifier, logger, transcript loader, pricing/baselines, aggregation, and the summary and PDF renderers. Skills and agent definitions are kept in the repo and symlinked into `~/.claude/skills/` and `~/.claude/agents/` by `install.sh`. No shell aliases.

**Tech Stack:** Python 3.12+ standard library for everything except PDF rendering. PDF uses `reportlab` + `matplotlib`, declared as PEP 723 inline deps and run with `uv run`. Tests use `uv run --with pytest pytest`. Bash + `jq` for the install and removal scripts.

**Spec:** `~/.claude/model-concierge/docs/2026-11-25-model-concierge-design.md`

## Global Constraints

- All paths are relative to `MC_ROOT` (default `~/.claude/model-concierge`). Tests always point `MC_ROOT`, `MC_HOME` (stands in for `$HOME`) and `MC_PROJECTS` at temp dirs, and never touch the real home.
- Parent tier is `sonnet`. Tiers are exactly `haiku`, `sonnet`, `opus`.
- Classifier order: Opus patterns → Haiku patterns → Sonnet patterns → default `sonnet`. First match wins. Case-insensitive, whole-word/phrase matching.
- Patterns, verbatim: Opus `architect, evaluate, tradeoff, strategy, deep dive, redesign, across the codebase, multi-system, analyze, rethink`. Haiku `git commit, git push, rename, reorder, move file, delete file, add import, format, lint, prettier, eslint`. Sonnet `build, implement, create, fix, debug, add feature, write, component, service, page, deploy, test, refactor`.
- Logged text is capped at 60 characters. No network calls from the hook or the logger. The hook stays well under 1s.
- Token totals deduplicate transcript lines by `message.id` (keep the last line seen).
- The PDF goes to `$MC_HOME/Desktop/model-concierge-report-YYYY-MM-DD.pdf`. If that file exists, append `-HHMM` and never overwrite.
- `/mc-report` defaults: last 30 days, `--engineers 1`.
- No `~/.bashrc` entries. On/off is `enabled` in `config.json`. The optional prompt hook is off by default (`prompt_hook: false`).
- Code comments: minimal, one line max, only for non-obvious *why*.
- Commits are made in the `~/.claude/model-concierge` repo, end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **No data in range** (fresh install, empty log, no transcripts): `/mc-report` prints a "no data for this period" summary and still writes a one-page PDF. It doesn't crash. → Task 6 test `test_empty_report_renders`.
2. **Partial or malformed JSONL lines** (a session still being written): the line is skipped and counted, and the count shows in the summary and the PDF caveats. → Task 4 test `test_malformed_lines_skipped_and_counted`.
3. **Unknown model id** (e.g. `claude-fable-5-2` or a future version without a price): its calls show up in the token totals, but they're left out of dollar figures and listed in the caveats. Never a KeyError. → Task 5 test `test_unknown_model_excluded_from_cost`.
4. **Word-boundary false matches** ("latest" must not match `test`, "formatted" must not match `format`) → Task 2 test `test_no_substring_matches`.
5. **Desktop file collision** (two runs on the same day) → Task 7 test `test_pdf_path_never_overwrites`.

---

### Task 1: Repo scaffold and Model Matchmaker removal

**Files:**
- Create: `~/.claude/model-concierge/{.gitignore,README.md,pyproject.toml}`, `mc/__init__.py`, `mc/paths.py`, `scripts/remove_matchmaker.sh`
- Test: `tests/test_remove_matchmaker.py`

**Interfaces:**
- Produces: `mc.paths.root() -> Path` (`$MC_ROOT` or `~/.claude/model-concierge`), `mc.paths.home() -> Path` (`$MC_HOME` or `Path.home()`), `mc.paths.projects() -> Path` (`$MC_PROJECTS` or `home()/.claude/projects`), and `mc.paths.log_file() -> Path` (`root()/mc-log.jsonl`).
- `scripts/remove_matchmaker.sh` uses `${MC_HOME:-$HOME}` and backs up to `${MC_ROOT:-$HOME/.claude/model-concierge}/matchmaker-backup/`.

- [ ] **Step 1:** `git init ~/.claude/model-concierge`. The existing `docs/` stays. Use `.gitignore`: `mc-log.jsonl`, `matchmaker-backup/`, `__pycache__/`, `.pytest_cache/`. `pyproject.toml` only configures pytest (`testpaths = ["tests"]`, `pythonpath = ["."]`).
- [ ] **Step 2: Write the failing test** `test_remove_matchmaker.py::test_removes_and_backs_up`. Build a fake `MC_HOME` containing:
  - `.claude/hooks/{cc-config.json,cc-effort-advisor.sh,cc-launch.sh,mm-control.sh,.mm-kill}` and `.claude/hooks/sonar-secrets/x`
  - `.claude/settings.json` with two PreToolUse entries, one running `bash ~/.claude/hooks/cc-effort-advisor.sh` and one other hook
  - `.bashrc` containing `alias cc='~/.claude/hooks/cc-launch.sh'`, `source ~/.claude/hooks/mm-control.sh`, and an unrelated line

  Run the script, then assert:
  - all five matchmaker files are gone, and `sonar-secrets/x` still exists
  - the backup dir holds all five files plus `settings.json` and `.bashrc` copies
  - `settings.json` still has the other PreToolUse hook, no `cc-effort-advisor`, and `model` unchanged
  - `.bashrc` keeps the unrelated line and has neither matchmaker line
  - running it a second time exits 0 and changes nothing
- [ ] **Step 3:** Run `cd ~/.claude/model-concierge && uv run --with pytest pytest tests/test_remove_matchmaker.py -v`. Expected: FAIL (script missing).
- [ ] **Step 4:** Implement `scripts/remove_matchmaker.sh` (bash, `set -euo pipefail`). Filter PreToolUse with jq, dropping any entry whose `.hooks[].command` contains `cc-effort-advisor`, and drop `PreToolUse` if it ends up empty. Strip the `.bashrc` lines with a grep -v of the two fixed strings.
- [ ] **Step 5:** Re-run the test. Expected: PASS.
- [ ] **Step 6:** Run it for real: `bash scripts/remove_matchmaker.sh`. Then check:
  - `ls ~/.claude/hooks` shows only `sonar-secrets`
  - `jq '.hooks.PreToolUse' ~/.claude/settings.json` has no `cc-effort-advisor`
  - `grep -c "mm-control\|cc-launch" ~/.bashrc` prints `0`
- [ ] **Step 7:** Commit with the message `Scaffold Model Concierge and remove Model Matchmaker`.

### Task 2: Config and classifier

**Files:**
- Create: `config.json`, `mc/config.py`, `mc/classify.py`
- Test: `tests/test_classify.py`

**Interfaces:**
- Produces:
  - `mc.config.load(path: Path | None = None) -> dict` (default `root()/config.json`)
  - `mc.classify.classify(text: str, config: dict) -> tuple[str, str]` returns `(tier, rule)`, where rule is `"opus"|"haiku"|"sonnet"|"default"|"override"`
- `config.json` shape: `{"version":1,"enabled":true,"prompt_hook":false,"parent_tier":"sonnet","rules":[{"name":"opus","tier":"opus","patterns":[...]},{"name":"haiku",...},{"name":"sonnet",...}],"default_tier":"sonnet","override_prefixes":{"!haiku":"haiku","!sonnet":"sonnet","!opus":"opus"}}`, with the patterns verbatim from Global Constraints.

- [ ] **Step 1: Write failing tests:**
  - `test_opus_wins_over_sonnet`: "redesign the build pipeline" → `("opus","opus")`
  - `test_haiku_phrase`: "add import for Path" → `("haiku","haiku")`
  - `test_sonnet_phrase`: "add feature flags" → `("sonnet","sonnet")`
  - `test_default`: "hello there" → `("sonnet","default")`
  - `test_case_insensitive`: "GIT PUSH now" → haiku
  - `test_no_substring_matches`: "show the latest formatted output" → `("sonnet","default")`
  - `test_override_prefix`: "!opus rename x" → `("opus","override")`
- [ ] **Step 2:** Run `uv run --with pytest pytest tests/test_classify.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Compile each pattern as `\b` + `re.escape(p)` with internal spaces turned into `\s+`, then `\b`, with `re.I`. Check the override prefix first (the first token of the stripped text).
- [ ] **Step 4:** Re-run. Expected: PASS.
- [ ] **Step 5:** Commit: `Add tier config and classifier`.

### Task 3: Event logger (`bin/mc-log`)

**Files:**
- Create: `mc/log.py`, `bin/mc-log` (executable Python entry that calls `mc.log.main`)
- Test: `tests/test_log.py`

**Interfaces:**
- Produces:
  - `mc.log.append(event: str, *, ticket: str, task: str, tier: str, reason: str = "", session_id: str = "", cwd: str = "") -> dict`, which appends one JSON line `{ts (UTC ISO, Z), event, ticket, task, tier, reason, session_id, cwd}` to `log_file()`
  - `mc.log.read(since: datetime | None = None, until: datetime | None = None) -> list[dict]`, which skips bad lines
- CLI: `mc-log <route|escalate|override|inline> <ticket> <task> <tier> [reason]`, where `ticket` may be `-` for no ticket. `inline` means the parent did a task itself. `session_id` comes from `$CLAUDE_SESSION_ID` if set, else `""`; `cwd` comes from `os.getcwd()`.

- [ ] **Step 1: Write failing tests:**
  - `test_append_and_read_roundtrip`
  - `test_task_and_reason_capped_at_60`: 100-char input is stored as 60 chars
  - `test_rejects_unknown_event_and_tier`: raises `ValueError`, and the CLI exits 2
  - `test_read_skips_malformed_lines`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `Add mc-log event logger`.

### Task 4: Transcript loader

**Files:**
- Create: `mc/transcripts.py`, `tests/fixtures/projects/-proj/<sid>.jsonl`, `tests/fixtures/projects/-proj/<sid>/subagents/agent-abc.jsonl`
- Test: `tests/test_transcripts.py`

**Interfaces:**
- Produces:
  - `@dataclass Call(session_id: str, agent_id: str | None, project: str, ts: datetime, model: str, family: str, input: int, cache_write: int, cache_read: int, output: int)`. `family` is `"haiku"|"sonnet"|"opus"|"other"`, from a substring of `model`.
  - `Spawn(session_id: str, agent_id: str, ts: datetime, requested_model: str | None, description: str)`, parsed from the parent's Agent tool_use blocks plus the matching subagent file.
  - `load(projects_dir: Path, since: datetime, until: datetime) -> tuple[list[Call], list[Spawn], int]`, where the last value is the skipped-line count.
- The real format (verified 2026-11-25):
  - assistant lines have `type=="assistant"`, `timestamp`, `sessionId`, `message.id`, `message.model`, and `message.usage.{input_tokens, cache_creation_input_tokens, cache_read_input_tokens, output_tokens}`
  - the same `message.id` repeats across lines
  - subagents live in `<sid>/subagents/agent-<agentId>.jsonl`

- [ ] **Step 1:** Write the fixtures:
  - parent: 3 assistant lines, of which 2 share one `message.id`; one Agent tool_use with `input.model: "haiku"`; one truncated line
  - subagent: 2 haiku calls
- [ ] **Step 2: Write failing tests:**
  - `test_dedupes_by_message_id`: the parent yields 2 Calls
  - `test_subagent_calls_have_agent_id`: 2 Calls with `agent_id=="abc"` and `family=="haiku"`
  - `test_malformed_lines_skipped_and_counted`: skipped == 1
  - `test_date_filter`: a window excluding the fixture returns empty lists
  - `test_spawn_parsed`: one Spawn with `requested_model=="haiku"`
- [ ] **Step 3:** Run. Expected: FAIL.
- [ ] **Step 4:** Implement. Stream line by line; use `json.loads` in try/except; missing usage fields count as 0.
- [ ] **Step 5:** Run. Expected: PASS.
- [ ] **Step 6:** Smoke test against real data: `uv run python -c "from mc.transcripts import load; ..."` over the last day of `~/.claude/projects`, printing the call count and the skipped count. Expect a non-zero call count.
- [ ] **Step 7:** Commit: `Add transcript loader`.

### Task 5: Pricing and baselines

**Files:**
- Create: `pricing.json`, `mc/pricing.py`
- Test: `tests/test_pricing.py`

**Interfaces:**
- `pricing.json`: `{"as_of":"YYYY-MM-DD","source":"...","per_mtok":{"haiku":{"input":..,"output":..,"cache_write":..,"cache_read":..},"sonnet":{...},"opus":{...}}}`. Fill it with current Anthropic list prices for the Claude 5.5 models from the `claude-api` skill's pricing reference, and record `as_of`.
- Produces:
  - `cost(call: Call, prices: dict, family: str | None = None) -> float | None`, which prices at `family` (default `call.family`) and returns `None` if that family isn't in `prices`
  - `opus_baseline(call, prices) -> float | None`, which equals `cost(call, prices, "opus")`
  - `single_session_extra_tokens(calls: list[Call], spawns: list[Spawn]) -> int`, the estimate: for each subagent call, add the parent's context size (input + cache_read + cache_write of the last parent Call before that agent's Spawn)
  - `single_session_extra_cost(calls, spawns, prices) -> float`, which prices those tokens as `cache_read` at the parent's family

- [ ] **Step 1: Write failing tests** using a hand-written prices dict (not `pricing.json`):
  - `test_cost_math`: 1M input + 1M output at sonnet equals `input + output` from the dict
  - `test_opus_baseline_ge_actual_for_cheaper_models`
  - `test_unknown_model_excluded_from_cost`: a `family="other"` call returns `None`
  - `test_single_session_extra`: parent context 50,000 before the spawn, with 3 subagent calls → 150,000
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement and fill in `pricing.json`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `Add pricing and baselines`.

### Task 6: Report aggregation and CLI summary

**Files:**
- Create: `mc/report.py`, `mc/summary.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: Tasks 3–5.
- Produces: `build(calls, spawns, events, prices, *, since, until, engineers: int = 1, skipped: int = 0) -> Report`, a dataclass with these fields:
  - `period: tuple[date, date]`, `days: int`
  - `tokens_total: int`, `cost_actual: float`
  - `cost_opus: float`, `cost_single_session: float` (actual + single-session extra)
  - `saved_vs_opus: float`, `saved_vs_opus_pct: float`
  - `saved_context_tokens: int`, `saved_context_cost: float`
  - `monthly_projection: float`, `annual_projection: float`. Both are `(saved_vs_opus + saved_context_cost) / days * 30` (or `* 365`), times `engineers`
  - `by_family: dict[str, dict]` (tokens and cost)
  - `by_ticket: list[dict]` (ticket, tokens, cost, opus_cost; sorted by cost desc)
  - `tier_share: dict[str, int]` (from `route` + `inline` events)
  - `delegated: int`, `inline: int`
  - `escalations: int`, `overrides: int`, `escalation_rate: float`
  - `tasks: list[dict]` (per-task rows)
  - `unpriced_models: set[str]`, `skipped_lines: int`, `engineers: int`

  It also produces `mc.summary.render(report: Report, pdf_path: Path) -> str`.
- Ticket attribution: a Spawn belongs to the latest `route` event in the same session (or the same cwd when `session_id` is empty) at or before the spawn's ts. Parent calls go to `"(parent)"`. A ticket regex `[A-Z]+-\d+` matched against the spawn description is the fallback.
- Inferred escalation: two spawns for the same `(ticket, task)` where the second is a higher tier counts once, unless an `escalate` event already covers it.

- [ ] **Step 1: Write failing tests** (build Calls, Spawns and events in code):
  - `test_savings_and_projection`: 10 days, saved $5 → monthly 15.0, annual 182.5; with `engineers=4` → monthly 60.0
  - `test_ticket_attribution`
  - `test_inferred_escalation_not_double_counted`
  - `test_empty_report_renders`: no inputs; `render()` contains `No data for this period`, and `build` doesn't divide by zero (`days` is at least 1)
  - `test_summary_lines`: output is ≤ 15 lines and contains `Saved vs all-Opus`, `Context saving (est.)`, `Escalation rate`, and the PDF path
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The summary format is fixed text lines, with money formatted `$1,234.56` and tokens formatted `1.2M`/`34.5k`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `Add report aggregation and CLI summary`.

### Task 7: PDF renderer and `mc_report.py` entry point

**Files:**
- Create: `mc/pdf.py`, `mc_report.py` (PEP 723 header: `requires-python = ">=3.12"`, `dependencies = ["reportlab", "matplotlib"]`)
- Test: `tests/test_pdf.py`

**Interfaces:**
- Consumes: `Report`, and `summary.render`.
- Produces:
  - `mc.pdf.output_path(desktop: Path, now: datetime) -> Path`
  - `mc.pdf.render(report: Report, path: Path) -> None`
  - CLI: `uv run mc_report.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--ticket KEY] [--engineers N]`. It prints the summary to stdout and exits 0. `--ticket` filters `by_ticket`/`tasks` and the calls attributed to that ticket.
- PDF sections, in order:
  1. Headline: the big numbers, both baselines, projections, and the engineers multiplier
  2. Per ticket (table + bar chart)
  3. Breakdown (tier share, delegated vs inline, escalation/override)
  4. Per-task detail table
  5. Method & caveats: pricing `as_of`/`source`, the baseline definitions, that the context saving is an estimate, unpriced models, skipped lines, and that the transcript format is unofficial

- [ ] **Step 1: Write failing tests:**
  - `test_pdf_path_never_overwrites`: create today's file, and `output_path` returns the `-HHMM` variant
  - `test_render_writes_pdf`: a file exists and starts with `%PDF`, for both a populated and an empty Report
  - `test_cli_smoke`: run `mc_report.py` with `MC_PROJECTS` = fixtures and `MC_HOME` = tmp. Expect exit 0, stdout containing `Saved vs all-Opus`, and a PDF in `tmp/Desktop`
- [ ] **Step 2:** Run `uv run --with pytest --with reportlab --with matplotlib pytest tests/test_pdf.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Use the matplotlib Agg backend, with charts embedded as PNG via reportlab `Image`.
- [ ] **Step 4:** Run. Expected: PASS. Then run the full suite with `uv run --with pytest --with reportlab --with matplotlib pytest -v`. Expected: all PASS.
- [ ] **Step 5:** Run it against real data: `uv run mc_report.py`. The summary prints, and the PDF opens with `open` and looks right.
- [ ] **Step 6:** Commit: `Add PDF report and mc_report entry point`.

### Task 8: Skills, child agents, optional hook, and install

**Files:**
- Create:
  - `skills/model-concierge/SKILL.md`, `skills/mc-report/SKILL.md`
  - `agents/mc-haiku.md`, `agents/mc-sonnet.md`, `agents/mc-opus.md`
  - `mc/route_hook.py`, `hooks/mc-route` (executable entry)
  - `install.sh`
- Test: `tests/test_route_hook.py`, `tests/test_install.py`

**Interfaces:**
- Consumes: `classify`, `mc.log.append`, `config.load`.
- `agents/mc-<tier>.md` frontmatter: `name: mc-<tier>`, `description` (when the parent should use it), `model: <tier>`. The body is short and identical across tiers except for the tier name, so the prefix stays cacheable. It covers:
  - read files yourself
  - stay in the task's scope
  - if you need a decision, stop and return `BLOCKED: <question>`
  - if the task is beyond this tier, return `ESCALATE: <reason>`
  - otherwise return `DONE:` with ≤300 words covering what changed, the test result and follow-ups, with no raw logs
- `skills/model-concierge/SKILL.md` (description triggers on planning or executing multi-step work, Jira tickets, and plans) encodes the design's Workflow and Briefs sections:
  - if `config.json` has `enabled: false`, do nothing
  - plan tasks get a `tier:` line with a reason
  - the delegation threshold
  - Opus planning for architectural tickets
  - the brief template (fixed shared header first, task section last, ≤ ~2k tokens)
  - BLOCKED → ask Randy, then SendMessage to the same child
  - ESCALATE → re-run one tier up and `mc-log escalate`
  - every task logs `mc-log route|inline`, using `~/.claude/model-concierge/bin/mc-log`
  - honour `!haiku|!sonnet|!opus` and log `override`
- `skills/mc-report/SKILL.md`: `name: mc-report`, user-invocable. It runs `cd ~/.claude/model-concierge && uv run mc_report.py $ARGUMENTS`, shows stdout verbatim, and then states the PDF path.
- `hooks/mc-route`: reads hook JSON from stdin, and runs only if `enabled && prompt_hook`. It classifies `prompt`. If the tier ≠ `parent_tier`, it prints `{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"Model Concierge: <tier> tier (rule <rule>). Apply the model-concierge skill."}}` and logs `route` with ticket `-`. Otherwise it prints nothing.
- `install.sh`: symlinks `skills/*` → `~/.claude/skills/` and `agents/*` → `~/.claude/agents/`, and is idempotent. `install.sh --with-hook` also registers `hooks/mc-route` under `UserPromptSubmit` in `~/.claude/settings.json` via jq (idempotent), and sets `prompt_hook: true`.

- [ ] **Step 1: Write failing tests:**
  - `test_hook_silent_for_sonnet`, `test_hook_emits_for_haiku`, `test_hook_silent_when_disabled`: feed JSON via subprocess and check stdout
  - `test_install_idempotent`: `MC_HOME` = tmp, run twice; the symlinks exist and `settings.json` is unchanged without `--with-hook`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Write the agents, skills, hook and install script.
- [ ] **Step 4:** Run the full suite. Expected: all PASS.
- [ ] **Step 5:** Run `bash install.sh` for real, without the hook. `ls -l ~/.claude/skills/model-concierge ~/.claude/skills/mc-report ~/.claude/agents/mc-*.md` shows the symlinks.
- [ ] **Step 6:** Manual check for Randy, in a new session (the parent starts on Sonnet):
  - `/mc-report` prints the summary and a PDF appears on the Desktop
  - asking "plan a small change, then execute it" produces `tier:` labels and at least one `mc-haiku`/`mc-opus` spawn, which shows up in the next `/mc-report`
- [ ] **Step 7:** Commit: `Add Model Concierge skills, child agents, optional hook and installer`.

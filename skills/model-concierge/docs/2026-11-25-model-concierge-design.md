# Model Concierge — design

Date: 2026-11-25 · Owner: Randy Rodriguez · Status: draft v2 for approval

## Intent

Do each piece of work on the cheapest Claude model that can do it well, and spend fewer tokens doing it.
Show the savings, in tokens and dollars, in a PDF for Randy and upper management, including long-term
projections if the approach were rolled out more widely.

Model Matchmaker (installed in `~/.claude/hooks/`) picks one model per session at launch, and its subagent
hook only writes a log line. Model Concierge **replaces it** (Matchmaker gets uninstalled) with a
**parent/child** setup. The parent session stays on Sonnet for the whole session. Each real chunk of work
goes to a child agent on the best-fit model.

## Platform facts this design rests on

- No hook or setting can change a running session's model. Verified 2026-11-25: setting `"model"` in
  `.claude/settings.local.json` mid-session had no effect, and the following replies stayed on the original model.
  `/model` works, but only when the user types it.
- Claude can choose a model when it spawns a subagent (Agent tool `model` param, or subagent `model:` frontmatter).
- Prompt caching is per model and per prefix. A child starting fresh pays full price only for its own small brief.
- Most tokens are input re-sent on every call, not output. Measured on this design session (deduplicated by
  message id): 34 calls, ~2.24M input tokens (83% cache reads), ~28.5k output tokens.
- Transcripts repeat one API message across several lines (one per content block), with the same `message.id` and
  usage. Token totals must deduplicate by `message.id`. Subagent transcripts live in
  `<session-id>/subagents/agent-<agentId>.jsonl`.
- Transcripts at `~/.claude/projects/<project>/<session>.jsonl` (subagents in their own files) record the
  model and token usage per message. The format is internal and may change between releases.

## Goals

1. **Parent on Sonnet, always.** It reads the Jira ticket, plans, talks to Randy, coordinates the children, and does
   quick tasks itself.
2. **Children per task.** Each plan task gets a tier (Haiku / Sonnet / Opus). The parent runs it in a child agent
   on that tier, with a short brief instead of the full conversation.
3. **Saves tokens, not just dollars.** Children start small and the parent only reads short child reports, so
   context stays small on both sides.
4. **Questions flow up.** A child that needs a decision stops and returns the question. The parent asks Randy,
   then resumes the *same* child with the answer, so the child keeps its work.
5. **`/mc-report`** (slash command, which Randy can also ask for in plain words) prints a short summary in the
   session and saves a detailed PDF to the Desktop, covering real tokens and dollars vs baselines, per ticket, with projections.

## Non-goals

- Switching the parent's model mid-session (not possible, see above).
- Anything inside the ai-insights repo. This is personal tooling under `~/.claude/`.

## Anti-goals

- Savings that visibly hurt work quality. The report shows escalations and re-dos, not only savings.
- Numbers management can't trace back to transcript data and stated prices.
- Delegating tiny tasks, where the brief and the report cost more than doing the task in the parent.

## Decisions made

- **Parent model: Sonnet.** `"model": "sonnet"` is already set in `~/.claude/settings.json` (backup:
  `settings.json.bak-2026-11-25`).
- **Name:** Model Concierge. Delivered as Claude Code skills, with no shell aliases or `~/.bashrc` entries. The
  report is the `/mc-report` slash command.
- **Tier meanings:** Haiku is for mechanical tasks with an obvious right answer. Sonnet is for day-to-day
  building. Opus is for judgment calls that span the system.
- **Starting criteria** (Matchmaker's table), checked in this order, first match wins:
  1. Opus: architect, evaluate, tradeoff, strategy, deep dive, redesign, across the codebase, multi-system,
     analyze, rethink
  2. Haiku: git commit, git push, rename, reorder, move file, delete file, add import, format, lint, prettier, eslint
  3. Sonnet: build, implement, create, fix, debug, add feature, write, component, service, page, deploy, test, refactor
  4. No match → Sonnet.
- **Delegation threshold:** delegate a task only when it's more than a few steps (rough guide: it will
  read/edit several files or run a test loop). Quick tasks such as a single command, a commit, or a one-line edit
  run in the parent, even if they're Haiku-tier.
- **Hard planning goes up.** When a ticket looks architectural (Opus criteria match the ticket or the plan),
  the planning step itself runs in an Opus child. The parent stays on Sonnet.

## Approaches considered

- **Per-prompt routing with a hook** (draft v1): the hook classifies every prompt and delegates. Rejected as the
  primary flow because one-line prompts are a poor signal, and per-prompt handoffs add overhead to small asks.
  It's kept as an optional fallback for ad-hoc prompts outside a plan.
- **Switching the parent's model by script:** tested and found not to work. Typing `/model` from a script
  is too fragile.
- **Agent SDK launcher:** loses the Claude Code TUI and pays a full re-read on every switch. Rejected.
- **Parent/child by plan task (chosen, Randy's proposal):** routing happens on plan tasks, which are well
  described and are natural handoff units. It works in the normal TUI and fits the existing
  ticket → plan → execute flow.

## Workflow

1. Randy: "read EAT-1234 and plan the work." The parent (Sonnet) reads the ticket and writes the plan. If the ticket
   matches the Opus criteria, the parent sends the planning to an Opus child and reviews the result.
2. Each plan task carries a `tier:` label and a short reason. Randy can override any label before work starts.
3. Execution: for each task above the threshold, the parent spawns a child on that tier with the task brief.
   Independent tasks may run in parallel children.
4. A child returns one of two things. **Done:** a short report covering what changed, test result, and any
   follow-ups. **Blocked:** a question for Randy. For a blocked child, the parent asks Randy and resumes the same
   child (SendMessage) with the answer.
5. If a child says the task is beyond its tier, the parent re-runs it on the next tier up, and that gets logged
   as an escalation.
6. The parent gives Randy updates when a question comes up and when the ticket is done.

## Briefs, reports and cache

- **Brief:** the plan's shared header (ticket key, goal, constraints, repo rules pointer) comes first, and stays
  the same for every child on the ticket. The task section comes last: goal, files, decisions so far, and what
  "done" means. Target is ≤ ~2k tokens. The fixed prefix lets children on the same tier reuse the cache within
  the cache window.
- **Child report:** ≤ ~300 words, with no raw logs. The parent pays to read every report, so short reports
  keep the parent's context small.
- Children read files themselves rather than receiving them pasted in the brief.

## Components

| Piece | Location | Role |
|---|---|---|
| Skill | `~/.claude/skills/model-concierge/SKILL.md` | The rules above: tier criteria, threshold, brief/report formats, question flow, escalation, logging calls |
| Child agents | `~/.claude/agents/mc-haiku.md`, `mc-sonnet.md`, `mc-opus.md` | `model:` fixed per tier. A short, stable system prompt that sets the report format and the "return questions, don't guess" rule |
| Config | `~/.claude/model-concierge/config.json` | Tiers, ordered patterns, parent tier, threshold guidance, on/off |
| Pricing | `~/.claude/model-concierge/pricing.json` | Per-model $/MTok for input, output, cache write, cache read, with a "prices as of" date |
| Logger | `~/.claude/model-concierge/mc-log` | `mc-log route <ticket> <task> <tier> <reason>` · `mc-log escalate …` · `mc-log override …`. Appends a structured line to `mc-log.jsonl` (ts, session_id, ticket, task, tier, event) |
| Optional prompt hook | `~/.claude/model-concierge/mc-route.sh` (UserPromptSubmit) | Off by default. For ad-hoc prompts outside a plan, it adds a single short tier hint, and emits nothing for Sonnet-tier prompts |
| Report skill | `~/.claude/skills/mc-report/SKILL.md` (user-invocable as `/mc-report`) | Runs `mc_report.py`, then shows the CLI summary in the session and the PDF path |
| Report script | `~/.claude/model-concierge/mc_report.py` | Transcripts + log + pricing → CLI summary on stdout + detailed PDF saved to `~/Desktop/` |
| On/off | `enabled` flag in `config.json` | The skill and the optional hook check it, so there are no shell commands to manage it |

The hook input carries `session_id` and `transcript_path`. Parent and child transcripts are joined by session,
and log lines by session + timestamp. As a cross-check, the report also infers escalations from transcripts
(a child followed by a stronger-tier child for the same task).

## Report (`/mc-report`)

Audience: Randy (detail) and upper management (headline). It reports **both tokens and dollars**.

**In the session:** a short CLI summary of about 10–15 lines. It covers the period, total tokens and cost, both
baselines, $ and % saved, the top tickets by cost, the share of tasks per tier, the escalation rate, and the path
to the PDF.

**PDF** saved to `~/Desktop/model-concierge-report-YYYY-MM-DD.pdf` (a run on the same date adds a time suffix
rather than overwriting):

1. **Headline:** period, total tokens and cost. These are compared against two baselines:
   - *Same work on Opus*: the same tokens priced at Opus. This isolates the model-choice saving.
   - *Single-session estimate*: modelled by re-sending the parent context for each child step. This
     isolates the context saving, and it's clearly labelled as an estimate.

   The headline also shows $ and % saved, and projections per month and per year, with `--engineers N` (default 1).
2. **Per ticket:** tokens and cost for each ticket, split by parent and children and by tier.
3. **Breakdown:** the share of tasks per tier, the delegated vs in-parent count, and the escalation and override
   rates (the quality signal).
4. **Detail:** a per-task table: tier, model actually used, tokens, cost, baseline cost, saving.
5. **Method and caveats:** the pricing source and date, how each baseline is computed, and that the transcript
   format is unofficial.

Arguments: `/mc-report [--since DATE] [--until DATE] [--ticket KEY] [--engineers N]` (default last 30 days, N=1).
It can also be asked for in plain words ("run the mc report for EAT-4197").

## Removing Model Matchmaker

Part of the build, done first, with a backup of everything removed in `~/.claude/model-concierge/matchmaker-backup/`:
- Files: `~/.claude/hooks/cc-config.json`, `cc-effort-advisor.sh`, `cc-launch.sh`, `mm-control.sh`, and any
  `.mm-*` state files.
- `~/.claude/settings.json`: the PreToolUse hook entry that runs `cc-effort-advisor.sh`.
- `~/.bashrc` lines: `alias cc='~/.claude/hooks/cc-launch.sh'` and `source ~/.claude/hooks/mm-control.sh`.
- Keep `~/.claude/hooks/sonar-secrets/` (unrelated).

## Constraints

- No network calls from the hook or the logger. The hook must stay well under 1s.
- No secrets or PII in logs: task text is capped at 60 chars, and the logs stay local.
- Transcript parsing tolerates unknown or missing fields, and counts and reports what it skipped.

## Left to the builder

- PDF tooling (no PDF libraries are installed system-wide; a `uv run` script with inline deps such as
  reportlab + matplotlib is fine).
- The exact model behind the single-session baseline, file formats, chart choices, and layout.
- How the skill writes `tier:` labels into plans (so it works with the superpowers writing-plans format).
- Initial prices: current Anthropic list prices, with the date recorded in `pricing.json`.

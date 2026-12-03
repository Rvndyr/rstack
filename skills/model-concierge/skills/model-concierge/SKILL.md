---
name: model-concierge
description: Route tasks to child agents on the optimal model (Haiku/Sonnet/Opus) based on task complexity
---

# Model Concierge Skill

This skill guides you to delegate tasks to child agents on the most cost-effective model tier.

## When to Use

Use this skill when:
- Planning or executing multi-step work from a Jira ticket
- Building features that involve several files or test loops
- The parent session is on Sonnet (the default)

**Check config first**: If `config.json` has `enabled: false`, do nothing.

## Delegation Threshold

Only delegate tasks that are **more than a few steps**:
- ✅ Delegate: "implement user authentication with tests" (many files, test loop)
- ✅ Delegate: "refactor payment service with new provider" (several files)
- ❌ Don't delegate: "git commit these changes" (one command)
- ❌ Don't delegate: "rename this variable" (one-line edit)

## Tier Criteria

Classify each plan task by matching these patterns (first match wins):

**Opus** (architecture/analysis): architect, evaluate, tradeoff, strategy, deep dive, redesign, across the codebase, multi-system, analyze, rethink

**Haiku** (mechanical): git commit, git push, rename, reorder, move file, delete file, add import, format, lint, prettier, eslint

**Sonnet** (implementation): build, implement, create, fix, debug, add feature, write, component, service, page, deploy, test, refactor

**Default**: sonnet

## Planning

When planning from a Jira ticket:

1. If the ticket matches Opus criteria, send the planning step itself to an Opus child
2. Write the plan with each task labeled: `tier: haiku|sonnet|opus (reason)`
3. Randy can override labels before execution

## Execution

For each task above the threshold:

1. Write a **brief** (≤ 2k tokens):
   - Shared header first (ticket key, goal, constraints, CLAUDE.md pointer)
   - Task section: goal, files, decisions, what "done" means
2. **Spawn child agent**: use `Agent` tool with appropriate tier agent:
   - `mc-haiku` for haiku tier
   - `mc-sonnet` for sonnet tier
   - `mc-opus` for opus tier
3. **Log the event**: `mc-log route <ticket> <task> <tier> "<reason>"`
4. **Handle child result**:
   - `DONE: <report>` → continue to next task
   - `BLOCKED: <question>` → ask Randy, then SendMessage to same child with answer
   - `ESCALATE: <reason>` → re-run on next tier up, log `mc-log escalate ...`

## Overrides

If the prompt starts with `!haiku`, `!sonnet`, or `!opus`:
- Use that tier
- Log with `mc-log override ...`

## Quick Tasks

For tasks below the threshold (commits, one-line edits):
- Do them in the parent session
- Log with `mc-log inline <ticket> <task> sonnet`

## Child Agent Brief Template

```
# Ticket: EAT-1234
Goal: [overall ticket goal]
Constraints: [from CLAUDE.md]
Repo rules: See /Users/randyrodriguez/work/ai-insights/CLAUDE.md

---

## Task: [task name]
Goal: [specific task goal]
Files: [list of files to touch]
Decisions so far: [any prior decisions from earlier tasks]
Done means: [test passes, feature works, etc.]
```

Keep the shared header identical across all children for the same ticket (cache reuse).

## Independent Tasks

Tasks with no dependencies can run in parallel children.

## Notes

- Always pass thinking blocks back unchanged (even after model switch)
- Keep child reports ≤300 words
- Never delete earlier copies of system messages with `clear_at`

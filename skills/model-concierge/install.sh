#!/usr/bin/env bash
set -euo pipefail

# Model Concierge installer
# Symlinks skills and agents into ~/.claude/
# Optional: --with-hook to register UserPromptSubmit hook

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_HOME="${MC_HOME:-$HOME}/.claude"
WITH_HOOK=false

# Parse arguments
if [[ "${1:-}" == "--with-hook" ]]; then
    WITH_HOOK=true
fi

# Create directories
mkdir -p "$CLAUDE_HOME/skills"
mkdir -p "$CLAUDE_HOME/agents"

# Symlink skills
ln -sf "$REPO_ROOT/skills/model-concierge" "$CLAUDE_HOME/skills/model-concierge"
ln -sf "$REPO_ROOT/skills/mc-report" "$CLAUDE_HOME/skills/mc-report"

echo "✓ Skills symlinked"

# Symlink agents
ln -sf "$REPO_ROOT/agents/mc-haiku.md" "$CLAUDE_HOME/agents/mc-haiku.md"
ln -sf "$REPO_ROOT/agents/mc-sonnet.md" "$CLAUDE_HOME/agents/mc-sonnet.md"
ln -sf "$REPO_ROOT/agents/mc-opus.md" "$CLAUDE_HOME/agents/mc-opus.md"

echo "✓ Agents symlinked"

# Register hook if requested
if [[ "$WITH_HOOK" == "true" ]]; then
    SETTINGS="$CLAUDE_HOME/settings.json"

    if [[ ! -f "$SETTINGS" ]]; then
        echo '{"hooks":{}}' > "$SETTINGS"
    fi

    # Check if hook already registered
    HOOK_CMD="python3 $REPO_ROOT/hooks/mc-route"
    ALREADY_REGISTERED=$(jq -r '[.hooks.UserPromptSubmit // [] | .[] | .hooks[]?.command // "" | contains("mc-route")] | any' "$SETTINGS")

    if [[ "$ALREADY_REGISTERED" != "true" ]]; then
        # Add hook entry
        TMP=$(mktemp)
        jq --arg cmd "$HOOK_CMD" '
            .hooks.UserPromptSubmit = (.hooks.UserPromptSubmit // []) + [{
                "matcher": "*",
                "hooks": [{
                    "type": "command",
                    "command": $cmd,
                    "timeout": 5
                }]
            }]
        ' "$SETTINGS" > "$TMP"
        mv "$TMP" "$SETTINGS"

        echo "✓ UserPromptSubmit hook registered"

        # Set prompt_hook: true in config.json
        CONFIG="$REPO_ROOT/config.json"
        if [[ -f "$CONFIG" ]]; then
            TMP=$(mktemp)
            jq '.prompt_hook = true' "$CONFIG" > "$TMP"
            mv "$TMP" "$CONFIG"
            echo "✓ prompt_hook enabled in config.json"
        fi
    else
        echo "✓ Hook already registered (skipped)"
    fi
fi

echo ""
echo "Model Concierge installed!"
echo ""
echo "Skills:"
echo "  • model-concierge - routing tasks to child agents"
echo "  • mc-report - generate savings reports with /mc-report"
echo ""
echo "Agents:"
echo "  • mc-haiku - for mechanical tasks"
echo "  • mc-sonnet - for standard implementation"
echo "  • mc-opus - for architecture and analysis"
echo ""

if [[ "$WITH_HOOK" == "false" ]]; then
    echo "Hook: not registered (run with --with-hook to enable per-prompt routing)"
else
    echo "Hook: registered (mc-route will classify prompts and suggest routing)"
fi

echo ""
echo "Usage:"
echo "  1. Use the model-concierge skill when planning/executing tasks"
echo "  2. Run /mc-report to see token and cost savings"
echo "  3. Control via config.json: set enabled=false to turn off"

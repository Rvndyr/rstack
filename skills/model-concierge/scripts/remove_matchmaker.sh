#!/usr/bin/env bash
set -euo pipefail

HOME_DIR="${MC_HOME:-$HOME}"
ROOT="${MC_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
HOOKS="$HOME_DIR/.claude/hooks"
SETTINGS="$HOME_DIR/.claude/settings.json"
BASHRC="$HOME_DIR/.bashrc"
BACKUP="$ROOT/matchmaker-backup"
FILES=(cc-config.json cc-effort-advisor.sh cc-launch.sh mm-control.sh .mm-kill .mm-hook-backup.json mm-audit.log)

mkdir -p "$BACKUP"

for name in "${FILES[@]}"; do
  if [ -e "$HOOKS/$name" ]; then
    cp -p "$HOOKS/$name" "$BACKUP/$name"
    rm -f "$HOOKS/$name"
  fi
done

if [ -f "$SETTINGS" ] && jq -e '[.hooks.PreToolUse // [] | .[] | .hooks[]?.command // "" | test("cc-effort-advisor")] | any' "$SETTINGS" >/dev/null; then
  cp -p "$SETTINGS" "$BACKUP/settings.json"
  tmp=$(mktemp)
  jq '.hooks.PreToolUse |= map(select([.hooks[]?.command // "" | test("cc-effort-advisor")] | any | not))
      | if (.hooks.PreToolUse | length) == 0 then del(.hooks.PreToolUse) else . end' "$SETTINGS" > "$tmp"
  mv "$tmp" "$SETTINGS"
fi

if [ -f "$BASHRC" ] && grep -qE "hooks/cc-launch\.sh|hooks/mm-control\.sh" "$BASHRC"; then
  cp -p "$BASHRC" "$BACKUP/.bashrc"
  tmp=$(mktemp)
  grep -vE "hooks/cc-launch\.sh|hooks/mm-control\.sh" "$BASHRC" > "$tmp" || true
  cat "$tmp" > "$BASHRC"
  rm -f "$tmp"
fi

echo "Model Matchmaker removed. Backup: $BACKUP"

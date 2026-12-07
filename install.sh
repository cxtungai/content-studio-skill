#!/usr/bin/env bash
set -euo pipefail

SKILL_SRC="$(cd "$(dirname "$0")/skills/content-studio" && pwd)"
for TARGET in "$HOME/.claude/skills/content-studio" "$HOME/.agents/skills/content-studio"; do
  mkdir -p "$(dirname "$TARGET")"
  ln -sfn "$SKILL_SRC" "$TARGET"
  echo "Đã cài skill vào: $TARGET"
done

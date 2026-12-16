#!/usr/bin/env bash
set -euo pipefail

SKILLS_ROOT="$(cd "$(dirname "$0")/skills" && pwd)"
SKILLS=(social-writer whiteboard-video chart-replay social-publisher)

# Xóa symlink gộp cũ nếu còn tồn tại
for OLD in "$HOME/.claude/skills/content-studio" "$HOME/.agents/skills/content-studio"; do
  if [ -L "$OLD" ]; then
    rm -f "$OLD"
  fi
done

for BASE in "$HOME/.claude/skills" "$HOME/.agents/skills"; do
  mkdir -p "$BASE"
  for SKILL in "${SKILLS[@]}"; do
    ln -sfn "$SKILLS_ROOT/$SKILL" "$BASE/$SKILL"
    echo "Đã cài skill độc lập: $BASE/$SKILL"
  done
done

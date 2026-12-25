#!/usr/bin/env bash
set -euo pipefail

if git diff --cached --quiet; then
  echo "Nothing is staged." >&2
  exit 1
fi

message="$(git rev-parse --git-path KT_MESSAGE)"
git diff --cached |
  kt run "$(git rev-parse --show-toplevel)/.kt/writer" --no-session --task-timeout 120 \
    --task "Write the commit message of this change: what it does, in one line of at most 70 letters." \
    --task-file - > "$message"
git commit --edit --file "$message"

#!/usr/bin/env bash
set -euo pipefail

git diff "${1:-origin/main}...HEAD" > change.diff
if [ ! -s change.diff ]; then
  echo "Nothing to review."
  exit 0
fi

kt run .kt/reviewer --no-session --task-timeout 900 \
  --task "Review this change. The last line is VERDICT: pass or VERDICT: fail." \
  --task-file change.diff > review.md

cat review.md
grep -q '^VERDICT: pass' review.md

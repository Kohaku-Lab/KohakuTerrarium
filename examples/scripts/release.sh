#!/usr/bin/env bash
set -euo pipefail

kt run @kt-biome/creatures/general --no-session \
  --task "Write a release note about the last 20 commits." |
  kt run .kt/reviewer --no-session \
    --task "Make this shorter and clearer. Answer with the text only." --task-file - > release.md

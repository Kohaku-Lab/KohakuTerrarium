#!/bin/sh
PATH="$HOME/.local/bin:$PATH"
cd "$HOME/project" || exit 1
mkdir -p reports
report="reports/$(date +%F).md"

if kt run @kt-biome/creatures/general --no-session --task-timeout 1800 \
  --task "Write a report: what was committed since yesterday, and what is unfinished." \
  > "$report.part"
then
  mv "$report.part" "$report"
else
  code=$?
  rm -f "$report.part"
  exit "$code"
fi

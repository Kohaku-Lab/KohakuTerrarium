#!/usr/bin/env bash
mkdir -p de
failed=0

for note in notes/*.md; do
  out="de/$(basename "$note")"
  [ -s "$out" ] && continue
  if kt run .kt/writer --no-session --task-timeout 300 \
    --task "Translate this into German. Answer with the translation only." \
    --task-file "$note" > "$out.part"
  then
    mv "$out.part" "$out"
  else
    rm -f "$out.part"
    failed=1
  fi
done
exit "$failed"

#!/usr/bin/env bash
set -euo pipefail
session=diary.kohakutr

if [ -e "$session" ]; then
  kt resume "$session" --task "$1"
else
  kt run @kt-biome/creatures/general --session "$session" --task "$1"
fi

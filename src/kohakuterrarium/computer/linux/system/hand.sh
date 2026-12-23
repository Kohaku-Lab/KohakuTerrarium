#!/bin/sh
# Run the hand on the screen and say every 30 seconds that somebody uses it.
RUN=${KT_RUN:-/run/kt}
for _ in $(seq 150); do
    [ -e "$RUN/ready" ] && break
    sleep 0.1
done
[ -e "$RUN/ready" ] || { echo "the desktop did not start" >&2; exit 1; }
export "$(cat "$RUN/bus")"
( while kill -0 $$ && touch "$RUN/alive"; do sleep 30; done ) </dev/null >/dev/null 2>&1 &
BEAT=$!
trap 'kill $BEAT 2>/dev/null' EXIT
PYTHONPATH=${KT_CODE:-/opt/kt} "${KT_PYTHON:-python3}" -m kohakuterrarium.computer.linux.hand

#!/bin/sh
# Run the hand on the screen and say every 30 seconds that somebody uses it.
for _ in $(seq 150); do
    [ -e /run/kt/ready ] && break
    sleep 0.1
done
export "$(cat /run/kt/bus)"
( while kill -0 $$ && touch /run/kt/alive; do sleep 30; done ) 2>/dev/null &
BEAT=$!
trap 'kill $BEAT 2>/dev/null' EXIT
PYTHONPATH=/opt/kt python3 -m kohakuterrarium.computer.linux.hand

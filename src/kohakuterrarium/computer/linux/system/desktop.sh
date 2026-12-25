#!/bin/sh
# Start the virtual screen and keep it until nobody has used it for a while.
# As root it drops to the user kt, whose ids follow KT_UID and KT_GID. With KT_RUN,
# the folder of its state, it stays the user it is.
SIZE=${KT_SCREEN:-1280x800}
IDLE=${KT_IDLE_S:-600}
RUN=${KT_RUN:-/run/kt}
HERE=$(dirname "$0")
if [ "$(id -u)" = 0 ] && [ -z "$KT_RUN" ]; then
    [ -n "$KT_GID" ] && [ "$KT_GID" != 0 ] && groupmod -o -g "$KT_GID" kt
    if [ -n "$KT_UID" ] && [ "$KT_UID" != 0 ] && [ "$KT_UID" != "$(id -u kt)" ]; then
        usermod -o -u "$KT_UID" kt
        chown -R kt:kt /home/kt
    fi
    mkdir -p "$RUN" /tmp/.X11-unix
    chown kt:kt "$RUN"
    chmod 1777 /tmp/.X11-unix
    # what an earlier start left behind
    rm -f "/tmp/.X${DISPLAY#:}-lock" "/tmp/.X11-unix/X${DISPLAY#:}"
    exec setpriv --reuid kt --regid kt --init-groups env HOME=/home/kt USER=kt sh "$0"
fi
cd "$HOME" || exit 1
rm -f "$RUN/ready"
touch "$RUN/alive"
# an abstract socket is shared by all that share the network, so it is only for a
# computer where the folder of the others cannot be written, as with KT in WSL
OTHER=local
[ -d /tmp/.X11-unix ] && ! [ -w /tmp/.X11-unix ] && OTHER=unix
Xvfb "$DISPLAY" -screen 0 "${SIZE}x24" -noreset -nolisten tcp -nolisten $OTHER \
    +extension GLX +extension XTEST &
SCREEN=$!
for _ in $(seq 100); do
    timeout 1 xdpyinfo >/dev/null 2>&1 && break
    kill -0 $SCREEN 2>/dev/null || exit 1
    sleep 0.1
done
eval "$(dbus-launch --sh-syntax)"
printf 'DBUS_SESSION_BUS_ADDRESS=%s\n' "$DBUS_SESSION_BUS_ADDRESS" > "$RUN/bus"
silence() {
    [ "$KT_SOUND" = output ] || return
    pactl list short modules | grep "sink_name=$PULSE_SINK" | cut -f 1 |
        xargs -r -n 1 pactl unload-module
}
trap 'silence
    kill $DBUS_SESSION_BUS_PID $SCREEN 2>/dev/null' EXIT
trap 'exit 0' TERM INT
# Sound that nobody hears, without which some programs do not play; a recording of
# "default" has it. On the user's own computer KT_SOUND says how: with a sound server of
# this desk, or with one more output of the server of the user, named PULSE_SINK.
if [ "$KT_SOUND" = output ]; then
    silence
    pactl load-module module-null-sink "sink_name=$PULSE_SINK" \
        sink_properties=device.description=KohakuTerrarium
elif [ -z "$KT_RUN" ] || [ "$KT_SOUND" = server ]; then
    rm -f "$RUN/sound"
    pulseaudio -n --exit-idle-time=-1 --use-pid-file=no \
        -L "module-native-protocol-unix socket=$RUN/sound auth-anonymous=1" \
        -L "module-null-sink sink_name=desktop norewinds=1" \
        -L module-suspend-on-idle >/dev/null 2>&1 &
fi
xsetroot -solid '#2f343c'
# a key held in a list of steps is one press, never a row of them
xset r off
openbox &
tint2 -c "$HERE/tint2rc" >/dev/null 2>&1 &
# the task bar is there once a strip of the screen is kept free for it
for _ in $(seq 50); do
    xprop -root _NET_WORKAREA 2>/dev/null | grep -q '= ' &&
        ! xprop -root _NET_WORKAREA | grep -q ", ${SIZE#*x}\\b" && break
    sleep 0.1
done
sleep 0.2
touch "$RUN/ready"
while [ $(($(date +%s) - $(stat -c %Y "$RUN/alive"))) -lt "$IDLE" ]; do
    kill -0 $SCREEN 2>/dev/null || exit 1
    # waited for, so that a signal is answered at once
    sleep 5 &
    wait $!
done

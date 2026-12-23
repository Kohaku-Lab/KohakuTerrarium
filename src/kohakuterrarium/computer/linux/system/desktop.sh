#!/bin/sh
# Start the virtual screen and keep it until nobody has used it for a while.
# Runs as root and drops to the user kt, whose ids follow KT_UID and KT_GID.
SIZE=${KT_SCREEN:-1280x800}
IDLE=${KT_IDLE_S:-600}
ALIVE=/run/kt/alive
if [ "$(id -u)" = 0 ]; then
    [ -n "$KT_GID" ] && [ "$KT_GID" != 0 ] && groupmod -o -g "$KT_GID" kt
    if [ -n "$KT_UID" ] && [ "$KT_UID" != 0 ] && [ "$KT_UID" != "$(id -u kt)" ]; then
        usermod -o -u "$KT_UID" kt
        chown -R kt:kt /home/kt
    fi
    mkdir -p /run/kt /tmp/.X11-unix
    # WSL lays its own read-only folder here
    [ -w /tmp/.X11-unix ] || mount -t tmpfs tmpfs /tmp/.X11-unix
    chown kt:kt /run/kt
    chmod 1777 /tmp/.X11-unix
    exec setpriv --reuid kt --regid kt --init-groups env HOME=/home/kt USER=kt sh "$0"
fi
cd "$HOME" || exit 1
# what an earlier start left behind
rm -f /run/kt/ready "/tmp/.X${DISPLAY#:}-lock" "/tmp/.X11-unix/X${DISPLAY#:}"
touch "$ALIVE"
Xvfb "$DISPLAY" -screen 0 "${SIZE}x24" -noreset -nolisten tcp +extension GLX +extension XTEST &
for _ in $(seq 100); do
    timeout 1 xdpyinfo >/dev/null 2>&1 && break
    sleep 0.1
done
eval "$(dbus-launch --sh-syntax)"
printf 'DBUS_SESSION_BUS_ADDRESS=%s\n' "$DBUS_SESSION_BUS_ADDRESS" > /run/kt/bus
xsetroot -solid '#2f343c'
# a key held in a list of steps is one press, never a row of them
xset r off
openbox &
tint2 -c /opt/kt-system/tint2rc >/dev/null 2>&1 &
# the task bar is there once a strip of the screen is kept free for it
for _ in $(seq 50); do
    xprop -root _NET_WORKAREA 2>/dev/null | grep -q '= ' &&
        ! xprop -root _NET_WORKAREA | grep -q ", ${SIZE#*x}\\b" && break
    sleep 0.1
done
sleep 0.2
touch /run/kt/ready
while [ $(($(date +%s) - $(stat -c %Y "$ALIVE"))) -lt "$IDLE" ]; do
    sleep 5
done

#!/bin/sh
# Desks inside one WSL distribution; runs as root in it. Each desk is a layer over
# the distribution with its own processes, few devices and no rights over the rest.
#   start ID (NAME, DRIVE, FOLDER in it, NETWORK, WRITES and the paths HIDDEN in the
#   folder, with | between them, in the environment)   enter ID
#   stop ID   remove ID   list (one line each: id, running, bytes, created, name)
DESKS=/var/lib/kt-desks
CAPS=-all,+chown,+dac_override,+fowner,+fsetid,+kill,+setgid,+setuid,+setpcap
CAPS=$CAPS,+net_bind_service,+net_raw,+sys_chroot,+audit_write,+setfcap
DO=$1
DESK=$DESKS/$2
# the first process of the desk; gone with every start of the distribution
NUMBER=/run/kt-desks/$2

running() {
    [ -e "$DESK/lock" ] && ! flock -n "$DESK/lock" true
}

first() {
    PID=$(cat "$NUMBER" 2>/dev/null) && [ -n "$PID" ] && [ -e "/proc/$PID/ns/mnt" ]
}

cover() {
    set -f
    IFS='|'
    for name in $HIDDEN; do
        if [ -d "$1/$name" ]; then
            mount -t tmpfs -o ro,size=4k,mode=000 tmpfs "$1/$name"
        elif [ -e "$1/$name" ]; then
            mount --bind /dev/null "$1/$name"
        fi
    done
    unset IFS
    set +f
}

inside() {
    set -e
    # opened by the shell itself, so it is the number seen from the distribution
    read -r PID _ < /proc/self/stat
    ROOT=$DESK/root
    exec 3> "$NUMBER"
    mount --make-rprivate /
    mount -t overlay overlay -o "lowerdir=/,upperdir=$DESK/upper,workdir=$DESK/work" "$ROOT"
    mount -t tmpfs -o mode=755 tmpfs "$ROOT/dev"
    for name in null zero full random urandom tty; do
        : > "$ROOT/dev/$name"
        mount --bind "/dev/$name" "$ROOT/dev/$name"
    done
    mkdir "$ROOT/dev/pts" "$ROOT/dev/shm"
    mount -t devpts -o newinstance,ptmxmode=0666,mode=620,gid=5 devpts "$ROOT/dev/pts"
    mount -t tmpfs -o mode=1777,size=1g tmpfs "$ROOT/dev/shm"
    ln -s pts/ptmx "$ROOT/dev/ptmx"
    ln -s /proc/self/fd "$ROOT/dev/fd"
    ln -s /proc/self/fd/0 "$ROOT/dev/stdin"
    ln -s /proc/self/fd/1 "$ROOT/dev/stdout"
    ln -s /proc/self/fd/2 "$ROOT/dev/stderr"
    mount -t tmpfs -o mode=755 tmpfs "$ROOT/run"
    mount -t tmpfs -o mode=000,size=4k tmpfs "$ROOT$DESKS"
    # Windows writes this file outside the distribution's own disk
    cat /etc/resolv.conf > "$DESK/resolv" 2>/dev/null || :
    rm -f "$ROOT/etc/resolv.conf"
    cat "$DESK/resolv" > "$ROOT/etc/resolv.conf"
    echo desktop > "$ROOT/etc/hostname"
    printf '127.0.0.1 localhost desktop\n::1 localhost\n' > "$ROOT/etc/hosts"
    hostname desktop
    if [ -n "$DRIVE" ]; then
        mkdir -p "$ROOT/work"
        # a mount of the folder itself fails when its name has a comma or semicolon
        mount -t drvfs "$DRIVE" /mnt -o "uid=$(id -u kt),gid=$(id -g kt)"
        mount --bind "/mnt/$FOLDER" "$ROOT/work"
        umount /mnt
        cover "$ROOT/work"
        [ "$WRITES" != no ] || mount -o remount,bind,ro "$ROOT/work"
    fi
    [ "$NETWORK" = no ] && ip link set lo up
    mkdir -p "$ROOT/.old"
    cd "$ROOT"
    pivot_root . .old
    mount -t proc proc /proc
    mount --bind /proc/sys /proc/sys
    mount -o remount,bind,ro /proc/sys
    for name in kcore sysrq-trigger; do
        [ -e "/proc/$name" ] && mount --bind /dev/null "/proc/$name"
    done
    umount -l /.old
    rmdir /.old
    echo "$PID" >&3
    exec 3>&-
    unset DRIVE FOLDER NETWORK WRITES HIDDEN
    exec setpriv --bounding-set "$CAPS" --inh-caps=-all sh /opt/kt-system/desktop.sh
}

case $DO in
start)
    mkdir -p "$DESK/upper" "$DESK/work" "$DESK/root"
    [ -e "$DESK/name" ] || printf '%s' "$NAME" > "$DESK/name"
    exec 9> "$DESK/lock"
    # whoever asks if the desk runs holds the lock for a moment
    flock -w 2 9 || exit 0
    mkdir -p /run/kt-desks
    rm -f "$NUMBER"
    set -- --mount --pid --fork --kill-child --ipc --uts
    [ "$NETWORK" = no ] && set -- "$@" --net
    # it may use every processor and gives way to what else runs
    exec nice -n 10 unshare "$@" sh "$0" inside "${DESK##*/}"
    ;;
inside)
    inside
    ;;
enter)
    for _ in $(seq 100); do
        running && first && break
        sleep 0.1
    done
    first || { echo "the desk did not start" >&2; exit 1; }
    exec nice -n 10 nsenter --target "$PID" --mount --pid --ipc --uts --net --wdns=/home/kt \
        setpriv --bounding-set "$CAPS" --inh-caps=-all \
        --reuid kt --regid kt --init-groups \
        env HOME=/home/kt USER=kt sh /opt/kt-system/hand.sh
    ;;
stop | remove)
    if running; then
        first && kill -KILL "$PID"
        for _ in $(seq 50); do
            running || break
            sleep 0.1
        done
    fi
    [ "$DO" = stop ] || rm -rf -- "${DESK:?}"
    ;;
list)
    for DESK in "$DESKS"/*/; do
        DESK=${DESK%/}
        [ -e "$DESK/name" ] || continue
        running && now=yes || now=no
        size=
        [ -n "$SIZES" ] && size=$(du -sb "$DESK/upper" | cut -f1)
        made=$(TZ=UTC0 date -r "$DESK/name" +%Y-%m-%dT%H:%M:%SZ)
        printf '%s\t%s\t%s\t%s\t%s\n' "${DESK##*/}" "$now" "$size" "$made" \
            "$(cat "$DESK/name")"
    done
    ;;
esac

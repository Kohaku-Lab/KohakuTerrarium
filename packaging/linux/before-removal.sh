#!/bin/sh
# Before a package is removed, never on an update: ends the KT server and the workers in the
# background, which save their sessions, with what starts them again at a login. A KT that
# somebody has open in a terminal goes on; one line names it.
case "$1" in remove | 0) ;; *) exit 0 ;; esac
python=/usr/lib/@HOME@/python
seconds=30

# Whether process $1 runs on the Python of this package, and not on that of a container.
ours() {
    case "$(readlink "/proc/$1/exe" 2>/dev/null)" in "$python"/*) ;; *) return 1 ;; esac
    [ "/proc/$1/root" -ef / ]
}
all_ours() { for one in /proc/[0-9]*; do ours "${one#/proc/}" && echo "${one#/proc/}"; done; }
line_of() { tr '\0' ' ' 2>/dev/null <"/proc/$1/cmdline"; }
parent_of() { sed -n 's/^PPid:[[:space:]]*//p' "/proc/$1/status" 2>/dev/null; }
is_in() { case " $2 " in *" $1 "*) return 0 ;; esac; return 1; }

# a server whose creature removes the package cannot end before that is done
above='' one=$$
while [ "${one:-0}" -gt 1 ]; do
    above="$above $one"
    one=$(parent_of "$one")
done

keepers='' servers=''
for pid in $(all_ours); do
    is_in "$pid" "$above" && continue
    case "$(line_of "$pid")" in
    *at-login/keeper.py*) keepers="$keepers $pid" ;;
    *' -m kohakuterrarium __run-server '*) servers="$servers $pid" ;;
    esac
done
for pid in $(all_ours); do
    is_in "$(parent_of "$pid")" "$keepers" && ! is_in "$pid" "$servers $above" && servers="$servers $pid"
done

# what they started ends with them
background="$keepers $servers" before=''
while [ "$background" != "$before" ]; do
    before=$background
    for pid in $(all_ours); do
        is_in "$pid" "$background" || { is_in "$(parent_of "$pid")" "$background" && background="$background $pid"; }
    done
done

if [ -n "$keepers$servers" ]; then
    echo "Ending the KT server in the background (process$servers)."
    # first what would start it again
    for pid in $keepers $servers; do kill -TERM "$pid" 2>/dev/null; done
    while [ $seconds -gt 0 ]; do
        left=''
        for pid in $background; do ours "$pid" && left="$left $pid"; done
        [ -z "$left" ] && break
        sleep 1
        seconds=$((seconds - 1))
    done
    for pid in $left; do kill -KILL "$pid" 2>/dev/null; done
fi

open='' rest=$(all_ours)
for pid in $rest; do
    is_in "$(parent_of "$pid")" "$(echo $rest)" || open="$open $pid"
done
[ -n "$open" ] && echo "KT is still open (process$open). It goes on until it is closed."
exit 0

"""Linux and macOS: programs that must not go on once this process is gone.

A small shell beside this process knows the programs that run, by their process group and
their mark. It hears of any end of this process, also one by force, as its input closes
then, and ends them with all they started. What a finished command left goes on.
"""

import atexit
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.mark import MARK, end_marked, with_mark

logger = get_logger(__name__)

# One it holds is "group:mark"; the group 0 stands for a program without a known one.
_WATCH = f"said={MARK}=" + """
held=" "
while read -r what id; do
  case "$what$held" in
    +*) held="$held$id " ;;
    -*" $id "*) held="${held%% $id *} ${held#* $id }" ;;
  esac
done
left=""
for id in $held; do
  if [ "${id%%:*}" = 0 ] || kill -0 "${id%%:*}"; then left="$left $id"; fi
done 2>/dev/null
[ -n "$left" ] || exit 0
marked() {
  if [ -r /proc/self/environ ]; then
    grep -lsF -- "$said$1" /proc/[0-9]*/environ | cut -d/ -f3
  else
    ps -axEww -o pid=,command= | grep -F -- "$said$1" | while read -r pid _; do echo "$pid"; done
  fi
}
end() {
  for id in $left; do
    [ "${id%%:*}" = 0 ] || kill -s "$1" -- "-${id%%:*}"
    for pid in $(marked "${id#*:}"); do kill -s "$1" "$pid"; done
  done 2>/dev/null
}
end TERM
sleep 3
end KILL
"""

_lock = threading.Lock()
_held: set[str] = set()
_watch: subprocess.Popen | None = None


def end_with_us(group: int, mark: str) -> None:
    """Have a program end when this process does, however that ends."""
    with _lock:
        _held.add(one := f"{group}:{mark}")
        _tell(f"+ {one}\n")


def may_go_on(group: int, mark: str) -> None:
    """Let what is left of a program outlive this process: the program has ended."""
    with _lock:
        if (one := f"{group}:{mark}") in _held:
            _held.discard(one)
            _tell(f"- {one}\n")


@contextmanager
def leaving_nothing(env: Mapping[str, str]) -> Iterator[dict[str, str]]:
    """``env`` for a program that somebody else starts and ends within the block.

    What it started and did not end itself is ended after the block, or with this
    process. On Windows the job of its starter does that.
    """
    if sys.platform == "win32":
        yield dict(env)
        return
    own, mark = with_mark(env)
    end_with_us(0, mark)
    try:
        yield own
    finally:
        # Not a daemon: this process waits for it before it ends.
        threading.Thread(target=_end_rest, args=(mark,), name="kt-end-rest").start()


def _end_rest(mark: str) -> None:
    if end_marked(mark):
        may_go_on(0, mark)


def _tell(line: str) -> None:
    global _watch
    if _watch is not None and _write(_watch, line):
        return
    if not _held:
        return
    try:
        _watch = subprocess.Popen(
            [shutil.which("sh") or "/bin/sh", "-c", _WATCH, "kt-commands"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd="/",
            # Without the mark of a command that this KT itself runs in.
            env={key: value for key, value in os.environ.items() if key != MARK},
            start_new_session=True,
        )
    except OSError as exc:
        logger.warning("programs may outlive KT", error=str(exc))
        return
    _write(_watch, "".join(f"+ {one}\n" for one in sorted(_held)))


def _write(watch: subprocess.Popen, text: str) -> bool:
    try:
        watch.stdin.write(text.encode())
        watch.stdin.flush()
        return True
    except OSError:
        return False


@atexit.register
def _close() -> None:
    """An end in order leaves the commands to whoever started them."""
    with _lock:
        if _watch is None:
            return
        _write(_watch, "".join(f"- {one}\n" for one in _held))
        with suppress(OSError):
            _watch.stdin.close()
        with suppress(subprocess.TimeoutExpired):
            _watch.wait(1)


__all__ = ["end_with_us", "leaving_nothing", "may_go_on"]

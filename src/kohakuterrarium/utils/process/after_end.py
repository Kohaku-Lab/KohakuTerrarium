"""Linux and macOS: commands that must not go on once this process is gone.

A small shell beside this process knows the process groups of the commands that run. It
hears of any end of this process, also one by force, as its input closes then, and ends
the groups whose first process still runs. What a finished command left behind goes on.
"""

import atexit
import shutil
import subprocess
import threading
from contextlib import suppress

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_WATCH = """
held=" "
while read -r what id; do
  case "$what$held" in
    +*) held="$held$id " ;;
    -*" $id "*) held="${held%% $id *} ${held#* $id }" ;;
  esac
done
left=""
for id in $held; do
  if kill -0 "$id"; then left="$left $id"; kill -s TERM -- "-$id"; fi
done 2>/dev/null
[ -n "$left" ] || exit 0
sleep 3
for id in $left; do kill -s KILL -- "-$id"; done 2>/dev/null
"""

_lock = threading.Lock()
_held: set[int] = set()
_watch: subprocess.Popen | None = None


def end_with_us(group: int) -> None:
    """Have the process group ``group`` end when this process does, however that ends."""
    with _lock:
        _held.add(group)
        _tell(f"+ {group}\n")


def may_go_on(group: int) -> None:
    """Let what is left of ``group`` outlive this process: its command has ended."""
    with _lock:
        if group in _held:
            _held.discard(group)
            _tell(f"- {group}\n")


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
            start_new_session=True,
        )
    except OSError as exc:
        logger.warning("commands may outlive KT", error=str(exc))
        return
    _write(_watch, "".join(f"+ {group}\n" for group in sorted(_held)))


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
        _write(_watch, "".join(f"- {group}\n" for group in _held))
        with suppress(OSError):
            _watch.stdin.close()
        with suppress(subprocess.TimeoutExpired):
            _watch.wait(1)


__all__ = ["end_with_us", "may_go_on"]

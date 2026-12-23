"""Keeps the worker of one folder running from a login on.

``kt lab-client --at-login on`` copies this file into the folder, next to
``start.json``, and the system runs the copy at every login. It imports nothing of
KohakuTerrarium, so it stays the same when that is updated.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ORDER = "start.json"
LOG = "worker.log"
PID = "pid"

FIRST_PAUSE = 5.0
LONGEST_PAUSE = 600.0
LOG_LIMIT = 5_000_000


def pause_after(previous: float, ran_for: float) -> float:
    """How long to wait before the next start; twice as long after each early end."""
    if not previous or ran_for >= LONGEST_PAUSE:
        return FIRST_PAUSE
    return min(previous * 2, LONGEST_PAUSE)


def start_and_wait(order: dict, log_path: Path) -> int:
    """Run the worker without a window until it ends; returns its exit code."""
    if log_path.exists() and log_path.stat().st_size > LOG_LIMIT:
        log_path.replace(log_path.with_suffix(".old.log"))
    env = {k: v for k, v in os.environ.items() if k not in order["without"]}
    with log_path.open("ab") as log:
        return subprocess.call(
            order["command"],
            env={**env, **order["env"]},
            cwd=Path.home(),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def keep(folder: Path, *, sleep=time.sleep, clock=time.monotonic) -> None:
    """Start the worker again after every failure, until it ends well or is switched off."""
    (folder / PID).write_text(str(os.getpid()), encoding="utf-8")
    log_path, pause = folder / LOG, 0.0
    while (folder / ORDER).is_file():
        started = clock()
        try:
            order = json.loads((folder / ORDER).read_text(encoding="utf-8"))
            ended = start_and_wait(order, log_path)
        except (OSError, ValueError) as exc:
            ended = str(exc)
        if ended == 0:
            break
        pause = pause_after(pause, clock() - started)
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"worker ended ({ended}), next start in {pause:.0f} s\n")
        sleep(pause)
    (folder / PID).unlink(missing_ok=True)


if __name__ == "__main__":
    keep(Path(sys.argv[0]).resolve().parent)

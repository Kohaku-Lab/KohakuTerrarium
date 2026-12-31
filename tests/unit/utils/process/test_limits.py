"""What a process of KT asks of the system when it starts."""

import subprocess
import sys

import pytest

_KT = """
import os, signal, subprocess, sys
from kohakuterrarium.cli.stopped import StoppedRun
from kohakuterrarium.utils.process.limits import lift_process_limits

lift_process_limits()
os.kill(os.getpid(), signal.SIGINT)
ask = "import signal; print(signal.getsignal(signal.SIGINT) is not signal.SIG_IGN)"
subprocess.run([sys.executable, "-c", ask], check=True)
try:
    with StoppedRun(by_script=True).watched():
        os.kill(os.getpid(), signal.SIGTERM)
        print("went on", flush=True)
except KeyboardInterrupt:
    print("ended", flush=True)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="signals of POSIX")
def test_a_kt_that_a_script_started_beside_itself_runs_programs_that_can_be_interrupted():
    """Faults: a program that a creature runs and interrupts never ends, as it ignores
    that like the KT it was started by; or such a KT ignores the request to end too."""
    script = '"$0" -c "$1" & wait $!'
    told = subprocess.run(
        ["sh", "-c", script, sys.executable, _KT],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert told.stdout.split("\n")[:2] == ["True", "ended"], told.stderr

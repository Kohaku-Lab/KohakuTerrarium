"""Unit tests for :mod:`kohakuterrarium.utils.process_job`."""

import subprocess
import sys

import psutil
import pytest

from tests.helpers.waiting import wait_until_sync

# Starts a program that starts another one and leaves it behind, as a service does.
LEAVE_ONE = """
import subprocess, sys
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(60)"], creationflags=0x8
)
print(child.pid, flush=True)
"""
PARENT = """
import subprocess, sys, time
from kohakuterrarium.utils.process_job import join_own_job
if sys.argv[2] == "job":
    join_own_job()
subprocess.run([sys.executable, "-c", sys.argv[1]])
time.sleep(60)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are of Windows")
@pytest.mark.parametrize("job", ["job", "none"])
def test_what_the_process_left_behind_ends_when_it_is_killed(job):
    parent = subprocess.Popen(
        [sys.executable, "-c", PARENT, LEAVE_ONE, job],
        stdout=subprocess.PIPE,
        text=True,
    )
    left = psutil.Process(int(parent.stdout.readline()))
    try:
        parent.kill()
        parent.wait(10)
        if job == "none":
            assert left.is_running()
        else:
            wait_until_sync(lambda: not left.is_running(), timeout=10)
    finally:
        parent.stdout.close()
        if left.is_running():
            left.kill()

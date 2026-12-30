"""What runs at the server: whether a worker is alive, what a host takes away with it, and
why an install failed."""

import json
import os
import platform
import sys
import time

import pytest

from kohakuterrarium.laboratory.pairing.meeting import NOTE
from kohakuterrarium.utils.process.identity import identity

if sys.platform == "win32":
    pytest.skip("the other end is Linux or macOS", allow_module_level=True)

from kohakuterrarium.machines.by_ssh.there import install, look, worker
from kohakuterrarium.machines.by_ssh.there.place import FROM, WHOLE


@pytest.mark.parametrize(
    ("host", "is_me", "age", "state"),
    [
        (platform.node(), True, 0, "here"),
        # The number of a worker that is gone went to another program.
        (platform.node(), False, 0, "off"),
        # Several computers have one home: this one works at another of them.
        ("node-7", False, 10, "elsewhere"),
        ("node-7", False, 3600, "off"),
    ],
)
async def test_no_second_worker_is_started_beside_one(
    tmp_path, host, is_me, age, state
):
    home = tmp_path / "workers" / "one"
    home.mkdir(parents=True)
    note = {
        "host": host,
        "pid": os.getpid(),
        "process": identity(os.getpid()) if is_me else "another",
        "since": time.time(),
        "socket": "/tmp/s",
    }
    (home / NOTE).write_text(json.dumps(note))
    os.utime(home / NOTE, (time.time() - age,) * 2)
    assert look.worker_at(home)["state"] == state
    if state != "off":
        now = await worker.start(str(tmp_path), "one", "", "/no/such/kt")
        assert (now["state"], (home / worker.LOG).exists()) == (state, False)


async def test_a_host_takes_away_only_what_is_its_own(tmp_path):
    for name in ("mine", "theirs"):
        (tmp_path / "workers" / name).mkdir(parents=True)
        (tmp_path / "workers" / name / FROM).write_text(f"1-{name}")
        (tmp_path / "kt" / f"1-{name}").mkdir(parents=True)
        (tmp_path / "kt" / f"1-{name}" / WHOLE).touch()
    # Another host installs its KT just now.
    (tmp_path / "kt" / "2-coming").mkdir()
    done = await worker.remove(str(tmp_path), "mine")
    assert done == {"ended": True, "left": False}
    found = {str(one.relative_to(tmp_path)) for one in tmp_path.glob("*/*")}
    assert found == {"workers/theirs", "kt/1-theirs", "kt/2-coming"}


@pytest.mark.parametrize(
    ("said", "code"),
    [
        ("ERROR: Could not install packages due to an OSError: [Errno 28] "
         "No space left on device", "disk_full"),
        ("WARNING: Retrying after connection broken by 'NewConnectionError'\n"
         "ERROR: No matching distribution found for httpx>=0.27", "no_internet"),
        ("ERROR: No matching distribution found for lxml>=5", "no_build"),
        ("ERROR: something else", "not_installed"),
    ],
)  # fmt: skip
def test_the_words_of_pip_are_told_apart(said, code):
    assert install.reason_of(said).code == code

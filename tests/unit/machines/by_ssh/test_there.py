"""What runs at the server: whether a worker is alive, what a host takes away with it, and
why an install failed."""

import platform
import sys
import time

import pytest

from kohakuterrarium.laboratory.pairing.meeting import NOTE
from kohakuterrarium.utils.process.claim import (
    SILENT_SECONDS,
    Claim,
    Watch,
    read_claim,
)

if sys.platform == "win32":
    pytest.skip("the other end is Linux or macOS", allow_module_level=True)

from kohakuterrarium.machines.by_ssh.there import install, look, worker
from kohakuterrarium.machines.by_ssh.there.place import FROM, WHOLE


async def test_no_second_worker_is_started_beside_one(tmp_path, monkeypatch):
    home = tmp_path / "workers" / "one"
    home.mkdir(parents=True)
    mine, theirs = Claim(home / NOTE), Claim(home / NOTE)
    mine.take(socket="/tmp/s")
    assert look.worker_at(home)["state"] == "here"
    # A share seen from another of its computers.
    monkeypatch.setattr(platform, "node", lambda: "node-7")
    assert look.worker_at(home)["state"] == "elsewhere"
    now = await worker.start(str(tmp_path), "one", "", "/no/such/kt")
    assert (now["state"], (home / worker.LOG).exists()) == ("elsewhere", False)
    watch, counted = Watch(), read_claim(home / NOTE)
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    assert not watch.is_gone(counted)
    clock[0] = SILENT_SECONDS + 1
    assert watch.is_gone(counted)
    # The count went on meanwhile, so it is alive.
    mine.renew()
    assert not watch.is_gone(read_claim(home / NOTE))
    # It was taken for dead: the later one keeps it, and the former one hears so.
    theirs.take(socket="/tmp/t")
    assert (mine.renew(), theirs.renew()) == (False, True)
    mine.release()
    assert read_claim(home / NOTE)["socket"] == "/tmp/t"
    # A count that comes late does not bring back the note of a worker that ended.
    theirs.release()
    assert (theirs.renew(), (home / NOTE).exists()) == (False, False)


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

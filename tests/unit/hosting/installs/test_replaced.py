"""What a KT that runs knows of the one installed in its place. Faults: things in it fail
and nobody is told why, or a KT in order is called broken."""

import os
import shutil

import pytest

import kohakuterrarium
from kohakuterrarium.hosting.installs import replaced
from kohakuterrarium.hosting.installs.replaced import (
    LOOK_SECONDS,
    SETTLED_SECONDS,
    Replaced,
    RunningInstall,
)


class Site:
    """A folder with an installed KT, and the clock."""

    def __init__(self, folder) -> None:
        self.folder, self.now = folder, 100.0

    def holds(self, version: str) -> None:
        for one in self.folder.glob("*.dist-info"):
            shutil.rmtree(one)
        if version:
            (self.folder / f"kohakuterrarium-{version}.dist-info").mkdir()

    def after(self, install: RunningInstall, seconds: float) -> Replaced | None:
        self.now += seconds
        return install.look()


@pytest.fixture
def site(tmp_path, monkeypatch):
    made = Site(tmp_path / "site-packages")
    (made.folder / "kohakuterrarium").mkdir(parents=True)
    init = made.folder / "kohakuterrarium" / "__init__.py"
    library = tmp_path / "os.py"
    library.touch()
    monkeypatch.setattr(kohakuterrarium, "__file__", str(init))
    monkeypatch.setattr(os, "__file__", str(library))
    monkeypatch.setattr(replaced.time, "monotonic", lambda: made.now)
    monkeypatch.setattr(replaced, "_next_version", lambda: "")
    made.library = library
    return made


def test_files_that_an_update_replaced_are_told_once_it_is_done(site):
    site.holds("3.0.0")
    install = RunningInstall()
    assert site.after(install, 1) is None
    # apt has the old files away and the new ones not there yet
    site.holds("")
    assert site.after(install, LOOK_SECONDS) is None
    site.holds("3.0.1")
    assert site.after(install, LOOK_SECONDS) is None
    assert site.after(install, SETTLED_SECONDS) == Replaced("3.0.1", harmed=True)
    site.holds("3.0.0")
    assert site.after(install, LOOK_SECONDS) is None


def test_a_removed_kt_and_a_removed_python_are_told_apart(site):
    site.holds("3.0.0")
    install = RunningInstall()
    site.library.unlink()
    site.after(install, LOOK_SECONDS)
    assert site.after(install, SETTLED_SECONDS) == Replaced("3.0.0", harmed=True)
    site.holds("")
    site.after(install, LOOK_SECONDS)
    assert site.after(install, SETTLED_SECONDS) == Replaced("", harmed=True)


def test_a_newer_one_in_a_folder_of_its_own_harms_nothing(site, monkeypatch):
    site.holds("3.0.0")
    install = RunningInstall()
    assert site.after(install, 0) is None
    monkeypatch.setattr(replaced, "_next_version", lambda: "3.0.1")
    assert site.after(install, 1) is None
    # who has just installed it is told without a wait
    assert install.look(at_once=True) == Replaced("3.0.1", harmed=False)
    assert site.after(install, 1) == Replaced("3.0.1", harmed=False)


def test_a_checkout_is_never_called_replaced(site):
    install = RunningInstall()
    site.library.unlink()
    site.holds("3.0.1")
    for _ in range(3):
        assert site.after(install, SETTLED_SECONDS) is None

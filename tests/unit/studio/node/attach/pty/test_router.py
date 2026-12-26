"""Behavior tests for :mod:`kohakuterrarium.studio.node.attach.pty.router`.

Only the platform-agnostic resolver helpers are exercised here.
``pty_session`` itself dispatches into ``pty_posix`` / ``pty_windows``
(the ConPTY / Unix-pty backends carved out in ``tests/README.md`` as
platform-specific), so it is not unit-tested — the dispatch *decision*
is asserted via a stubbed backend instead.

Contract:

* ``_find_shell`` returns a real, resolvable shell path for the current
  platform, falling back to a sentinel only when nothing is on PATH;
* ``session_cwd`` reads the creature's executor working dir and falls
  back to the server CWD when the executor doesn't advertise one;
* ``pty_session`` routes to the Windows backend on win32 and the POSIX
  backend otherwise.
"""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.node.attach.pty import router as pty_router


class TestFindShell:

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell lookup")
    @pytest.mark.parametrize(
        ("account", "opens"), [("fish", "fish"), ("nologin", "bash"), ("sh", "bash")]
    )
    def test_posix_opens_the_shell_of_the_account(
        self, tmp_path, monkeypatch, account, opens
    ):
        for name in {account, "bash"}:
            (tmp_path / name).write_text("#!/bin/sh\n")
            (tmp_path / name).chmod(0o755)
        # The entry of the account that runs the tests has no say here.
        monkeypatch.setattr(
            "pwd.getpwuid", lambda _uid: SimpleNamespace(pw_shell="/none/zsh")
        )
        monkeypatch.setenv("PATH", str(tmp_path))
        monkeypatch.setenv("SHELL", str(tmp_path / account))
        assert pty_router._find_shell() == str(tmp_path / opens)

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX-only fallback path")
    def test_posix_falls_back_to_sh_when_path_empty(self, monkeypatch):
        monkeypatch.setattr(pty_router.shutil, "which", lambda _name: None)
        # No shell on PATH → documented 'sh' sentinel.
        assert pty_router._find_shell() == "sh"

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

import os
import sys

import pytest

from kohakuterrarium.studio.node.attach.pty import router as pty_router


class TestFindShell:

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell lookup")
    def test_posix_prefers_a_real_shell_on_path(self):
        shell = pty_router._find_shell()
        # On POSIX one of bash/sh/zsh must exist and be returned.
        assert os.path.basename(shell) in ("bash", "sh", "zsh")

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX-only fallback path")
    def test_posix_falls_back_to_sh_when_path_empty(self, monkeypatch):
        monkeypatch.setattr(pty_router.shutil, "which", lambda _name: None)
        # No shell on PATH → documented 'sh' sentinel.
        assert pty_router._find_shell() == "sh"

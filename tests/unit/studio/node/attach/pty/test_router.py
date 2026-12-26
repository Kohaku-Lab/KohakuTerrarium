"""Which shell a terminal opens."""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.node.attach.pty import router as pty_router


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell lookup")
@pytest.mark.parametrize(
    ("account", "opens"), [("fish", "fish"), ("nologin", "bash"), ("sh", "bash")]
)
def test_posix_opens_the_shell_of_the_account(tmp_path, monkeypatch, account, opens):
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

"""A page that KT opens in the browser of the person."""

import os
import subprocess
import sys

import pytest

from tests.helpers.waiting import wait_until_sync

OPEN = """
from kohakuterrarium.utils.browser_page import shown_in_browser
print(shown_in_browser("https://x.example/a"), flush=True)
"""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="xdg-open of Linux")
def test_what_the_browser_says_does_not_come_into_the_terminal(tmp_path):
    """A browser that starts writes dozens of lines over what KT said."""
    opener, given = tmp_path / "xdg-open", tmp_path / "given"
    # The address is there as a whole once everything else was said.
    says = f'echo noise; echo noise >&2; echo "$1" > {given}.new'
    opener.write_text(f"#!/bin/sh\n{says}; mv {given}.new {given}\n")
    opener.chmod(0o755)
    env = {**os.environ, "DISPLAY": ":0", "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    env.pop("BROWSER", None)
    done = subprocess.run(
        [sys.executable, "-c", OPEN],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    wait_until_sync(given.exists, what="the browser")
    assert (done.stdout, done.stderr) == ("True\n", "")
    assert given.read_text() == "https://x.example/a\n"

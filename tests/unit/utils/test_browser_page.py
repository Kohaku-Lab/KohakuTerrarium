"""A page that KT opens in the browser of the person."""

import os
import subprocess
import sys

import pytest

OPEN = """
from kohakuterrarium.utils.browser_page import shown_in_browser
print(shown_in_browser("https://x.example/a"), flush=True)
"""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="xdg-open of Linux")
def test_what_the_browser_says_does_not_come_into_the_terminal(tmp_path):
    """A browser that starts writes dozens of lines over what KT said."""
    opener, given = tmp_path / "xdg-open", tmp_path / "given"
    opener.write_text(f'#!/bin/sh\necho noise; echo noise >&2; echo "$1" > {given}\n')
    opener.chmod(0o755)
    env = {**os.environ, "DISPLAY": ":0", "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    env.pop("BROWSER", None)
    done = subprocess.run(
        [sys.executable, "-c", f"{OPEN}\nimport os; os.wait()"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (done.stdout, done.stderr) == ("True\n", "")
    assert given.read_text() == "https://x.example/a\n"

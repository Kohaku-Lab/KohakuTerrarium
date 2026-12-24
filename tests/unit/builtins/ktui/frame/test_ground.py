"""What ktui learns from the terminal before it takes it, against a terminal of our own."""

import json
import os
import subprocess
import sys
import threading

import pytest

pty = pytest.importorskip("pty", reason="Windows terminals are not asked")

CHILD = """
import json, sys
from kohakuterrarium.builtins.ktui.frame import ground
typed = ground.ask()
known = [typed, ground.resolved("auto"), ground.resolved("nord"), ground.draws_lines_wide()]
open(sys.argv[1], "w").write(json.dumps(known))
"""
NARROW, WIDE = b"\x1b[5;2R", b"\x1b[5;3R"
WHITE, BLACK = b"\x1b]11;rgb:ffff/ffff/ffff\x1b\\", b"\x1b]11;rgb:00/00/00\x07"
LAST = b"\x1b[?62;22c"


@pytest.mark.parametrize(
    ("answer", "env", "learned"),
    [
        (NARROW + WHITE + LAST, {}, ["", "kohaku-light", "nord", False]),
        (NARROW + BLACK + LAST, {}, ["", "kohaku-dark", "nord", False]),
        # typed while KT was starting
        (
            b"he" + WIDE + WHITE + b"llo" + LAST,
            {},
            ["hello", "kohaku-light", "nord", True],
        ),
        # a terminal that does not know the question about its background
        (LAST, {"COLORFGBG": "0;15"}, ["", "kohaku-light", "nord", False]),
        (LAST, {}, ["", "kohaku-dark", "nord", False]),
        # GNU screen: the answer of the terminal around it comes last
        (WIDE + LAST + WHITE, {"STY": "1.a"}, ["", "kohaku-light", "nord", True]),
    ],
)
def test_what_the_terminal_says_of_itself(tmp_path, answer, env, learned):
    ours, theirs = pty.openpty()
    out = tmp_path / "learned.json"
    kept = {k: v for k, v in os.environ.items() if k not in ("STY", "COLORFGBG")}
    child = subprocess.Popen(
        [sys.executable, "-c", CHILD, str(out)],
        stdin=theirs,
        stdout=theirs,
        env={**kept, "TERM": "xterm-256color", **env},
    )
    os.close(theirs)

    def terminal():
        asked = b""
        while not asked.endswith(b"\x1b[c"):
            asked += os.read(ours, 1024)
        os.write(ours, answer)

    threading.Thread(target=terminal, daemon=True).start()
    try:
        assert child.wait(30) == 0
    finally:
        child.kill()
        os.close(ours)
    assert json.loads(out.read_text()) == learned

"""What Python tells of a Windows computer in a process of KT."""

import json
import subprocess
import sys

import pytest

ASKS = """
import json, platform, sys
asked = []
sys.addaudithook(lambda event, _: asked.append(event))
{first}
told = [*platform.uname(), *platform.win32_ver(), platform.platform()]
ways = sorted({{"_wmi.exec_query", "subprocess.Popen"}} & set(asked))
print(json.dumps([told, ways]))
"""


def _told(first: str) -> list:
    done = subprocess.run(
        [sys.executable, "-c", ASKS.format(first=first)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(done.stdout)


@pytest.mark.skipif(
    sys.platform != "win32" or sys.version_info < (3, 12), reason="nobody asks WMI"
)
def test_the_computer_is_told_without_wmi():
    """Python's query to WMI ends a worker on a busy computer while it opens a session."""
    told, ways = _told("import kohakuterrarium")
    assert ways == []
    assert told == _told("")[0]

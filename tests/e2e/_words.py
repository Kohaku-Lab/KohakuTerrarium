"""What the KT processes of a failed test said last, and which requests were open then.

Whoever starts one takes ``telling(log)`` into its environment and calls ``started``. When
a test fails, ``conftest.py`` puts what ``last_words`` gives into its report.
"""

import os
import re
import subprocess
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from kohakuterrarium.utils.secrets import hide_logins, mask_keys

# So much of a log is shown, and so long the processes may take to say something.
_LETTERS = 6000
_SECONDS = 3.0
_FOLDER = str(Path(__file__).parents[1] / "helpers" / "system" / "telling")
# Codes and tokens that KT makes have no known shape but this: long, with a digit.
_CODE = re.compile(
    r"(?<![\w/\\.-])(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{24,}(?![\w/\\.])"
)
_WORDS = re.compile(r"(?i)\b(token|code|password|key)(\W{1,3})[^\s,;)]{6,}")


@dataclass
class _Process:
    process: subprocess.Popen
    name: str
    logs: tuple[Path, ...]
    asked: Path
    # What was open when its test failed, taken before it was ended.
    told: list[str] = field(default_factory=list)


_started: list[_Process] = []


def telling(log: Path, env: dict[str, str]) -> dict[str, str]:
    """``env`` for a process that prints into ``log``, with which it can be asked."""
    paths = [_FOLDER, *filter(None, [env.get("PYTHONPATH")])]
    asked = {"KT_TEST_TELL": str(_asked(log)), "PYTHONPATH": os.pathsep.join(paths)}
    return {**env, **asked}


def _asked(log: Path) -> Path:
    return log.with_name(f"{log.name}.tell")


def started(process: subprocess.Popen, name: str, *logs: Path) -> None:
    """Have it be in the report when the test fails; it was told of the first log."""
    _started.append(_Process(process, name, logs, _asked(logs[0])))


def ask(process: subprocess.Popen) -> None:
    """Keep what is open in it now; for whoever ends it because its test failed."""
    for one in _started:
        if one.process is process and process.poll() is None and not one.told:
            one.told = _ask(one)


def _ask(one: _Process) -> list[str]:
    folder, name = one.asked.parent, one.asked.name
    with suppress(OSError):
        one.asked.touch()
        until = time.monotonic() + _SECONDS
        found, before = [], -1
        # The process with the creatures answers beside the server.
        while time.monotonic() < until and (not found or len(found) != before):
            before = len(found)
            time.sleep(0.5)
            found = sorted(folder.glob(f"{name}.*[0-9]"))
        told = [file.read_text(encoding="utf-8") for file in found]
        for file in (one.asked, *found):
            file.unlink(missing_ok=True)
        return told or [f"it did not say within {_SECONDS:.0f} s: it stands still"]
    return ["its folder is gone"]


def without_codes(text: str) -> str:
    """``text`` without what may be a key, a token or a code."""
    text = _WORDS.sub(r"\1\2[masked]", mask_keys(hide_logins(text)))
    return _CODE.sub("[masked]", text)


def last_words() -> list[tuple[str, str]]:
    """A title and a text for each process of the test that runs now."""
    found = []
    for one in _started:
        ask(one.process)
    for one in _started:
        ended = one.process.poll()
        how = "runs" if ended is None else f"ended with {ended}"
        if one.told:
            found.append((f"open requests of {one.name}", "\n".join(one.told)))
        for log in one.logs:
            with suppress(OSError):
                said = log.read_text(encoding="utf-8", errors="replace")[-_LETTERS:]
                if said.strip():
                    title = f"end of {log.name} of {one.name}, which {how}"
                    found.append((title, without_codes(said)))
    return found


def forget_ended() -> None:
    """The next test has nothing to do with the processes that ended."""
    _started[:] = [one for one in _started if one.process.poll() is None]
    for one in _started:
        one.told = []

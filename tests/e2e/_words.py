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
from typing import Any
from urllib.parse import urlsplit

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
# The requests of the pages that wait for their answer: since when, and what.
_asked_by_pages: dict[Any, tuple[float, str]] = {}
_told_by_pages: list[str] = []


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
    if not _told_by_pages:
        now = time.monotonic()
        _told_by_pages.extend(
            f"{now - since:6.1f} s  {what}" for since, what in _asked_by_pages.values()
        )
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


def note_pages(browser: Any) -> None:
    """Know which requests wait in the pages of a Playwright browser."""
    new_context, new_page = browser.new_context, browser.new_page

    def noted(one: Any) -> Any:
        one.on("request", lambda r: _asked_by_pages.update({r: _asked_for(r)}))
        for end in ("requestfinished", "requestfailed"):
            one.on(end, lambda r: _asked_by_pages.pop(r, None))
        return one

    browser.new_context = lambda **how: noted(new_context(**how))
    browser.new_page = lambda **how: noted(new_page(**how))


def _asked_for(request: Any) -> tuple[float, str]:
    # An id or a code has a digit or is made of groups; a word of a route has neither.
    parts = [
        "*" if re.search(r"\d|%|(\w{4}-){2}|.{30}", part) else part
        for part in urlsplit(request.url).path.split("/")
    ]
    return time.monotonic(), f"{request.method} {'/'.join(parts)}"


def last_words() -> list[tuple[str, str]]:
    """A title and a text for each process of the test that runs now."""
    found = []
    for one in _started:
        ask(one.process)
    if _told_by_pages:
        found.append(("open requests of the pages", "\n".join(_told_by_pages)))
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
    _asked_by_pages.clear()
    _told_by_pages.clear()
    _started[:] = [one for one in _started if one.process.poll() is None]
    for one in _started:
        one.told = []

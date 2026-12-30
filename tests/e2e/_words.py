"""What the KT processes of a failed test said last, which requests were open then, and
what its pages showed.

Whoever starts one takes ``telling(log)`` into its environment and calls ``started``, and
who opens a browser calls ``watch``. When a test fails, ``conftest.py`` puts what
``last_words`` gives into its report.
"""

import os
import re
import subprocess
import time
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.utils.secrets import hide_logins, mask_keys

# So much of a log and of a page is shown, and so long either may take to say something.
_LETTERS, _SHOWN = 12_000, 3000
_SECONDS = 3.0
# Says nothing of what went wrong, and pushes the rest out of the end of the log.
_LOADED = re.compile(r'^INFO: .* "GET /assets/\S* HTTP/[\d.]+" (200|304)\b.*\n', re.M)
_PORT = re.compile(r"(?<=127\.0\.0\.1:)\d+")
# The folder that takes a picture of each page of a failed test.
PICTURES = "KT_TEST_PICTURES"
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
_browsers: list[Any] = []
# What the pages showed when the test failed, before a server of theirs was ended.
_seen: list[tuple[str, str]] = []


def telling(log: Path, env: dict[str, str]) -> dict[str, str]:
    """``env`` for a process that prints into ``log``, with which it can be asked."""
    paths = [_FOLDER, *filter(None, [env.get("PYTHONPATH")])]
    # One that a library ends in the middle of its work says where each thread was.
    asked = {
        "KT_TEST_TELL": str(_asked(log)),
        "PYTHONPATH": os.pathsep.join(paths),
        "PYTHONFAULTHANDLER": "1",
    }
    return {**env, **asked}


def _asked(log: Path) -> Path:
    return log.with_name(f"{log.name}.tell")


def started(process: subprocess.Popen, name: str, *logs: Path) -> None:
    """Have it be in the report when the test fails; it was told of the first log."""
    _started.append(_Process(process, name, logs, _asked(logs[0])))


def watch(browser: Any) -> None:
    """Have the pages of a Playwright browser in the report of the test that runs now.

    They are asked only once it failed: a listener on their requests could stop them.
    """
    _browsers.append(browser)


def _look_at_pages() -> None:
    if _seen:
        return
    pages = [page for one in _browsers for ctx in one.contexts for page in ctx.pages]
    for number, page in enumerate(pages, 1):
        at = urlsplit(page.url)
        title = f"page {number} of {len(pages)}, at {at.path}?{at.query}"
        most = _SECONDS * 1000
        try:
            text = page.locator("body").inner_text(timeout=most)
            lines = (line.strip() for line in text.splitlines())
            text = "\n".join(line for line in lines if line)[-_SHOWN:]
        except Exception as exc:  # noqa: BLE001 - the report has the rest
            text = f"it did not answer: {str(exc).splitlines()[0]}"
        _seen.append((without_codes(title), without_codes(text) or "it is empty"))
        if folder := os.environ.get(PICTURES):
            test = os.environ.get("PYTEST_CURRENT_TEST", "test").split(" ")[0]
            name = re.sub(r"[^\w-]+", "-", test.rpartition("::")[2])
            with suppress(Exception):
                page.screenshot(path=f"{folder}/{name}-{number}.png", timeout=most)


def ask(process: subprocess.Popen) -> None:
    """Keep what is open in it now, and what the pages show; for whoever ends it because
    its test failed."""
    _look_at_pages()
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


def _end_of(log: str) -> str:
    """The end of a log; what was asked again and again is there once, where it was last."""
    rows = _LOADED.sub("", log).splitlines()
    times = Counter(_PORT.sub("", row) for row in rows if '" 200' in row)
    kept: list[str] = []
    said: set[str] = set()
    for row in reversed(rows):
        same = _PORT.sub("", row)
        if same in said:
            continue
        if times[same] > 1:
            said.add(same)
            row = f"{row}  ({times[same]} times)"
        kept.append(row)
    return "\n".join(reversed(kept))[-_LETTERS:]


def last_words() -> list[tuple[str, str]]:
    """A title and a text for each process and each page of the test that runs now."""
    _look_at_pages()
    found = list(_seen)
    for one in _started:
        ask(one.process)
    for one in _started:
        ended = one.process.poll()
        how = "runs" if ended is None else f"ended with {ended}"
        if one.told:
            found.append((f"open requests of {one.name}", "\n".join(one.told)))
        for log in one.logs:
            with suppress(OSError):
                said = _end_of(log.read_text(encoding="utf-8", errors="replace"))
                if said.strip():
                    title = f"end of {log.name} of {one.name}, which {how}"
                    found.append((title, without_codes(said)))
    return found


def forget_ended() -> None:
    """The next test has nothing to do with the processes that ended, nor with the pages."""
    _browsers.clear()
    _seen.clear()
    _started[:] = [one for one in _started if one.process.poll() is None]
    for one in _started:
        one.told = []

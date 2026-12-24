"""``glob``, ``grep`` and ``tree``: what is found, how much of it, and in what order."""

import asyncio
import os
import re

import pytest
from aiofiles.threadpool.text import AsyncTextIOWrapper

from kohakuterrarium.builtins.tools.files.glob import GlobTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool, _search_single_file
from kohakuterrarium.builtins.tools.files.tree import TreeTool
from kohakuterrarium.utils.file.guard import PathBoundaryGuard


@pytest.mark.parametrize("pattern", ["src/**/*.py", r"src\**\*.py"])
async def test_glob_shows_the_newest_first(run, tmp_path, pattern):
    (tmp_path / "src" / "nested").mkdir(parents=True)
    (tmp_path / ".gitignore").write_text("drop.py\n", encoding="utf-8")
    names = ["src/old.py", "src/nested/new.py", "src/drop.py", "outside.py"]
    for index, name in enumerate(names):
        (tmp_path / name).write_text("x", encoding="utf-8")
        os.utime(tmp_path / name, (1000 + index, 1000 + index))
    found = (await run(GlobTool(), pattern=pattern)).output.splitlines()
    assert found[:2] == ["src/nested/new.py", "src/old.py"]
    one = (await run(GlobTool(), pattern=pattern, limit=1)).output
    assert one.startswith("src/nested/new.py") and "old.py" not in one
    assert "2 total, showing 1" in one
    every = await run(GlobTool(), pattern=pattern, limit=1, gitignore=False)
    assert every.output.startswith("src/drop.py")


async def test_grep_stops_at_the_limit_and_skips_what_is_no_text(run, tmp_path):
    (tmp_path / ".gitignore").write_text("*.log.txt\n!keep.log.txt\n", encoding="utf-8")
    for name in ("drop.log.txt", "other.py"):
        (tmp_path / name).write_text("MATCH\n", encoding="utf-8")
    (tmp_path / "binary.txt").write_bytes(b"\x00MATCH\n")
    (tmp_path / "sub").mkdir()
    for name in ("sub/a.txt", "sub/keep.log.txt"):
        (tmp_path / name).write_text("MATCH\n" * 3, encoding="utf-8")
    ask = {"pattern": "MATCH", "glob": "**/*.txt"}
    result = await run(GrepTool(), **ask, limit="5")
    lines = result.output.split("\n\n")[0].splitlines()
    assert len(lines) == 5
    assert all("sub" in line and line.endswith(": MATCH") for line in lines)
    assert "Showing 5 matches from 2 files; more may exist" in result.output
    every = (await run(GrepTool(), **ask, gitignore="false")).output
    assert "drop.log.txt:1: MATCH" in every
    assert every.endswith("(7 matches in 3 of 3 files)")
    named = await run(GrepTool(), pattern="MATCH", path="drop.log.txt")
    assert "MATCH" in named.output


async def test_grep_counts_lines_over_a_long_file(run, tmp_path):
    text = "skip\r\n" * 20000 + "你好 needle\r\n" + "x" * 150000 + "NEEDLE\r\nneedle"
    (tmp_path / "text.txt").write_bytes(text.encode())
    result = await run(
        GrepTool(), pattern="needle", path="text.txt", ignore_case=True, limit=10
    )
    assert result.output.startswith("20001: 你好 needle\n")
    shown = result.output.splitlines()[1]
    assert shown.startswith("20002: ... x") and "xNEEDLE ... " in shown
    assert len(shown) < 600
    assert "\n20003: needle" in result.output
    (tmp_path / "text.txt").write_bytes(b"first\n\xffMATCH")
    result = await run(GrepTool(), pattern="MATCH", path="text.txt")
    assert "2: \u00ffMATCH" in result.output


@pytest.mark.parametrize(("written", "count"), [("false", 1), ("true", 2)])
async def test_ignore_case_written_as_text(run, tmp_path, written, count):
    """A text format sends booleans as text; ``false`` keeps the search exact."""
    (tmp_path / "a.txt").write_text("needle\nNEEDLE\n", encoding="utf-8")
    result = await run(GrepTool(), pattern="needle", ignore_case=written)
    assert result.error is None
    assert result.output.count(": ") == count


@pytest.fixture
def batches(monkeypatch):
    """How many lines each reading of a file brought, and the files read."""
    read, original = [], AsyncTextIOWrapper.readlines

    async def observe(stream, hint=-1):
        lines = await original(stream, hint)
        read.append((stream, len(lines)))
        return lines

    monkeypatch.setattr(AsyncTextIOWrapper, "readlines", observe)
    return read


async def test_grep_reads_no_more_than_it_needs(tmp_path, batches):
    path = tmp_path / "many.txt"
    path.write_text("MATCH\n" * 20000, encoding="utf-8")
    assert await _search_single_file(path, re.compile("MATCH"), tmp_path, 0) == []
    assert batches == []
    assert len(await _search_single_file(path, re.compile("MATCH"), tmp_path, 5)) == 5
    assert len(batches) == 1 and batches[0][1] < 20000
    batches.clear()
    assert await _search_single_file(path, re.compile("absent"), tmp_path, 5) == []
    assert 1 < len(batches) < 100


async def test_a_cancelled_grep_closes_its_file(tmp_path, batches, monkeypatch):
    path = tmp_path / "many.txt"
    path.write_text("ordinary\n" * 20000, encoding="utf-8")
    entered, observed = asyncio.Event(), AsyncTextIOWrapper.readlines

    async def pause(stream, hint=-1):
        await observed(stream, hint)
        entered.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(AsyncTextIOWrapper, "readlines", pause)
    task = asyncio.create_task(_search_single_file(path, re.compile("x"), tmp_path, 5))
    await asyncio.wait_for(entered.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert [stream.closed for stream, _ in batches] == [True]


@pytest.mark.parametrize(
    ("args", "says"),
    [
        ({}, "No pattern provided"),
        ({"pattern": "x", "path": "missing"}, "Path not found: missing. There is no"),
        ({"pattern": "["}, "Invalid regex:"),
        ({"pattern": "x", "path": ".."}, "Access denied"),
        *[
            ({"pattern": "x", "limit": limit}, "limit must be a positive integer")
            for limit in (0, -1, "bad", None, 1.5, True, float("inf"))
        ],
    ],
)
async def test_a_grep_that_cannot_work_says_why(run, context, tmp_path, args, says):
    context.path_guard = PathBoundaryGuard(cwd=tmp_path, mode="block")
    assert says in (await run(GrepTool(), **args)).error


async def test_the_tree_of_a_folder(run, tmp_path):
    (tmp_path / ".gitignore").write_text("/temp/\n*.log\n!keep.log\n", encoding="utf-8")
    for folder in ("temp", "sub"):
        (tmp_path / folder).mkdir()
    for name in ("temp/bad.txt", "drop.log", "keep.log"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    note = "---\nsummary: hello\n---\nbody"
    (tmp_path / "sub/note.md").write_text(note, encoding="utf-8")
    tree = (await run(TreeTool())).output.split("\n(")[0]
    assert "keep.log" in tree and "drop.log" not in tree and "temp/" not in tree
    every = (await run(TreeTool(), gitignore=False)).output
    assert "bad.txt" in every and "drop.log" in every
    whole = str(tmp_path)
    for path, first in ((".", "."), ("sub", "sub/"), (whole, whole + "/")):
        shown = (await run(TreeTool(), path=path, limit=10)).output
        assert shown.splitlines()[0] == first and "note.md - hello" in shown

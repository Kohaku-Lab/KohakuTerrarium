"""``glob``, ``grep`` and ``tree``: what is found, how much of it, and in what order."""

import asyncio
import itertools
import os

import pytest

from kohakuterrarium.builtins.tools.files.glob import GlobTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.files.tree import TreeTool
from kohakuterrarium.utils.file import walk as file_walk
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from tests.helpers.system.links import link_folder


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


# A file of more than 4 MB is read in another way, in batches of lines.
@pytest.mark.parametrize("before", [20_000, 800_000])
async def test_grep_counts_lines_over_a_long_file(run, tmp_path, monkeypatch, before):
    text = (
        "skip\r\n\r" * (before // 2)
        + "你好 needle\r\n"
        + "x" * 150000
        + "NEEDLE\r\nneedle"
    )
    (tmp_path / "text.txt").write_bytes(text.encode())
    result = await run(
        GrepTool(), pattern="needle", path="text.txt", ignore_case=True, limit=10
    )
    assert result.output.startswith(f"{before + 1}: 你好 needle\n")
    shown = result.output.splitlines()[1]
    assert shown.startswith(f"{before + 2}: ... x") and "xNEEDLE ... " in shown
    assert len(shown) < 600
    assert f"\n{before + 3}: needle" in result.output
    (tmp_path / "text.txt").write_bytes(b"first\n\xffMATCH")
    # the second as over ssh, with the language of a computer that is not there
    for system in ("utf-8", "ANSI_X3.4-1968"):
        monkeypatch.setattr("locale.getencoding", lambda system=system: system)
        result = await run(GrepTool(), pattern="MATCH", path="text.txt")
        assert "2: \u00ffMATCH" in result.output


async def test_a_stopped_grep_ends_its_search(run, context, tmp_path):
    """The search runs in a thread, which nobody ends by cancelling what waits for it."""
    (tmp_path / "a.txt").write_text("nothing\n", encoding="utf-8")
    seen, many = [], 60_000

    class Long(PathBoundaryGuard):
        def finds(self, paths):
            for path in itertools.islice(itertools.cycle([*paths]), many):
                seen.append(path)
                yield path

    context.path_guard = Long(cwd=tmp_path, mode="off")
    task = asyncio.create_task(run(GrepTool(), pattern="needle"))
    async with asyncio.timeout(30):
        while not seen:
            await asyncio.sleep(0.001)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        before = -1
        while before != len(seen):
            before = len(seen)
            await asyncio.sleep(0.02)
    assert len(seen) < many


@pytest.fixture
def endless(tmp_path, monkeypatch):
    """A folder in which every folder holds another; the list of those opened."""
    (tmp_path / "below").mkdir()
    scandir, opened = file_walk.scandir, []
    monkeypatch.setattr(
        file_walk, "scandir", lambda path: opened.append(path) or scandir(tmp_path)
    )
    return opened


@pytest.mark.parametrize(
    "tool, pattern", [(GlobTool, "**/needle"), (GrepTool, "needle")]
)
async def test_a_search_without_a_match_ends_when_it_is_stopped_or_out_of_time(
    run, endless, tool, pattern
):
    cut = await run(tool(), pattern=pattern, timeout=0.05)
    assert "0 matches" in cut.output or "no matches" in cut.output
    assert "(Cut after 0.05 s, not searched to the end: below" in cut.output
    task = asyncio.create_task(run(tool(), pattern=pattern, timeout=0))
    async with asyncio.timeout(30):
        before = len(endless)
        while len(endless) == before:
            await asyncio.sleep(0.001)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        while before != len(endless):
            before = len(endless)
            await asyncio.sleep(0.02)


async def test_a_search_says_where_a_linked_folder_was_searched(run, tmp_path):
    for folder in ("libs/shared", "apps"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "libs/shared/x.py").write_text("word", encoding="utf-8")
    link_folder(tmp_path / "apps/shared", tmp_path / "libs/shared")
    link_folder(tmp_path / "apps/up", tmp_path)
    for tool, args in ((GlobTool(), {}), (GrepTool(), {"glob": "**/x.py"})):
        pattern = "word" if args else "**/x.py"
        found = (await run(tool, pattern=pattern, **args)).output
        assert found.count("libs/shared/x.py") == 1 and "apps/shared" not in found
        below = (await run(tool, pattern=pattern, path="apps", **args)).output
        assert "apps/shared/x.py" in below and "leads" not in below
    nothing = (await run(GlobTool(), pattern="**/apps/**/*.py")).output
    assert "(Linked folders were searched where they lead: " in nothing
    assert "apps/shared is libs/shared" in nothing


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
    link_folder(tmp_path / "sub/up", tmp_path)
    deep = (await run(TreeTool(), depth=20, limit=0)).output
    assert deep.count("up/") == 1 and "up/ (leads to a folder above it)" in deep
    whole = str(tmp_path)
    for path, first in ((".", "."), ("sub", "sub/"), (whole, whole + "/")):
        shown = (await run(TreeTool(), path=path, limit=10)).output
        assert shown.splitlines()[0] == first and "note.md - hello" in shown

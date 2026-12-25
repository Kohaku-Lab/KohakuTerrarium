"""What the model gets of a given file, by the kind of the file."""

import base64
from pathlib import Path

import pytest

from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.given.part import given_rules, not_given
from kohakuterrarium.llm.media.sounds import without_sounds
from kohakuterrarium.llm.message import FilePart
from kohakuterrarium.testing.agent import TestAgentBuilder
from kohakuterrarium.utils.file.guard import FileReadState, PathBoundaryGuard


def _env():
    return TestAgentBuilder().with_llm_script(["x"]).build()


def _said(parts) -> str:
    [message] = without_sounds([{"content": parts}], frozenset())
    texts = [part["text"] for part in message["content"] if part["type"] == "text"]
    return "\n".join(texts)


def _place(parts) -> Path:
    return Path(parts[0]["text"].split("\nPath: ", 1)[1])


def _pdf(path: Path, pages: int) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    made = pymupdf.open()
    for number in range(pages):
        made.new_page().insert_text((72, 72), f"page {number + 1}")
    made.save(path)


def _long(path: Path, size: int) -> None:
    with path.open("wb") as out:
        out.write(b"\0" if path.suffix == ".bin" else b"first line\n")
        out.truncate(size)


MAKERS = {
    "notes.txt": lambda path: path.write_text("all of it"),
    "long.log": lambda path: path.write_text("line of a log\n" * 20_000),
    "many.csv": lambda path: path.write_text("1,2\n" * 2500),
    "one-line.json": lambda path: path.write_text("7" * 3000),
    "table.csv": lambda path: _long(path, 200 * 1024 * 1024),
    "film.mp4": lambda path: path.write_bytes(b"\0" * 2048),
    "song.mp3": lambda path: path.write_bytes(b"\0" * 2048),
    "data.bin": lambda path: path.write_bytes(b"\0\1\2"),
    "book.pdf": lambda path: _pdf(path, 300),
    "photos": lambda path: [path.mkdir(), (path / "one.png").write_bytes(b"x")],
}


@pytest.mark.parametrize(
    ("name", "missing", "gets"),
    [
        ("notes.txt", "", ["all of it"]),
        ("long.log", "rest", ["line of a log"]),
        ("many.csv", "rest", ["1,2"]),
        ("one-line.json", "rest", ["777"]),
        ("table.csv", "content", ["200 MB"]),
        ("film.mp4", "sound", ["Video", "2 KB"]),
        ("song.mp3", "sound", ["Audio", "2 KB"]),
        ("data.bin", "content", ["Not shown here", "binary"]),
        ("book.pdf", "pages", ["Not shown here", "300"]),
        ("photos", "content", ["folder", "one.png"]),
    ],
)
async def test_the_model_gets_what_the_user_was_told(tmp_path, name, missing, gets):
    path = tmp_path / name
    MAKERS[name](path)
    env = _env()
    assert not_given(path, given_rules(env)) == missing
    parts = await env.controller.given.shown(FilePart(name=name, path=str(path)))
    assert _place(parts) == path
    said = _said(parts[1:])
    assert all(word.lower() in said.lower() for word in gets), said
    assert len(said) < 120_000


async def test_the_rules_a_client_gets_are_those_of_the_model(tmp_path):
    picture = tmp_path / "a.png"
    picture.write_bytes(b"\x89PNG")
    env = _env()
    assert not_given(picture, given_rules(env)) == ""
    assert not_given(picture, {**given_rules(env), "pictures": False}) == "picture"


async def test_what_was_read_stays_what_it_was(tmp_path):
    """A changed file must not rewrite the messages the provider has read."""
    path = tmp_path / "plan.md"
    path.write_text("FIRST")
    given = _env().controller.given
    part = FilePart(name="plan.md", path=str(path))
    before = await given.shown(part)
    path.write_text("SECOND")
    assert await given.shown(part) == before
    path.unlink()
    assert _said(await given.shown(part)) == _said(before)
    path.write_text("SECOND")
    again = await given.shown(FilePart(name="plan.md", path=str(path)))
    assert "SECOND" in _said(again)


@pytest.mark.parametrize(
    "part",
    [FilePart(name="x.txt"), FilePart(name="x.txt", path="/nowhere/file.xyz")],
    ids=["nothing", "gone"],
)
async def test_a_file_that_is_not_there_is_named(part):
    assert "x.txt" in _said(await _env().controller.given.shown(part))


async def test_a_file_without_a_session_goes_away_with_the_creature():
    given = _env().controller.given
    name = f"{'x' * 255}.txt"
    encoded = base64.b64encode("中文".encode("utf-16")).decode()
    texts = [FilePart(name=name, content="ONE"), FilePart(name=name, content="TWO")]
    places = [_place(await given.shown(one)) for one in texts]
    raw = _place(await given.shown(FilePart(name="u.txt", data_base64=encoded)))
    assert [one.read_text() for one in places] == ["ONE", "TWO"]
    assert raw.read_text(encoding="utf-16") == "中文"
    given.cleanup()
    assert not any(one.exists() for one in (*places, raw))


async def test_a_given_file_may_be_changed_and_others_stay_guarded(tmp_path):
    env = _env()
    env.executor._file_read_state = FileReadState()
    guard = PathBoundaryGuard(
        env.executor._build_tool_context().working_dir, mode="block"
    )
    env.executor._path_guard = guard
    given = env.controller.given
    part = FilePart(name="x.txt", content="hello world", is_inline=True)
    path = _place(await given.shown(part))
    written = await WriteTool().execute(
        {"path": str(path), "content": "changed"},
        context=env.executor._build_tool_context(),
    )
    assert written.success
    assert "hello world" in _said(await given.shown(part))
    fresh = FilePart(name="x.txt", content="hello world", is_inline=True)
    other = _place(await given.shown(fresh))
    assert (path.read_text(), other.read_text()) == ("changed", "hello world")

    unrelated = tmp_path / "outside.txt"
    unrelated.write_text("from elsewhere")
    refused = _said(await given.shown(FilePart(name="o", path=str(unrelated))))
    assert str(unrelated) in refused and "from elsewhere" not in refused
    given.cleanup()
    assert guard.check(str(path))

"""What the model gets of a given file, by the kind of the file."""

import base64
from pathlib import Path

import pytest

from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.given.part import given_rules, last_not_given, not_given
from kohakuterrarium.core.given.played.facts import recording_of
from kohakuterrarium.llm.media.played import PLAYED, as_taken
from kohakuterrarium.llm.message import FilePart, ImagePart, Message, TextPart
from kohakuterrarium.testing.agent import TestAgentBuilder
from kohakuterrarium.utils.file.guard import FileReadState, PathBoundaryGuard
from tests.helpers.system.converter import nothing_opens
from tests.helpers.models.recordings import film, sounding, tone


def _env():
    return TestAgentBuilder().with_llm_script(["x"]).build()


async def _shown(given, part) -> list:
    """What the model gets of a file."""
    return (await given.shown(part))[1]


def _said(parts) -> str:
    return "\n".join(part["text"] for part in parts if part["type"] == "text")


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
    "walk.mp4": lambda path: film(path, 3),
    "mute.mp4": lambda path: film(path, 3, sound=False),
    "tone.wav": lambda path: path.write_bytes(tone(3)),
    "quiet.wav": lambda path: path.write_bytes(tone(3, level=0)),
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
        ("film.mp4", "frames", ["Video", "2 KB"]),
        ("song.mp3", "sound", ["Audio", "2 KB"]),
        ("walk.mp4", "frames", ["3.00 s", "160x120", "LUFS", "16000 Hz"]),
        ("mute.mp4", "frames", ["3.00 s", "without sound"]),
        ("tone.wav", "sound", ["3.00 s", "mono", "LUFS", "true peak -12.0 dBFS"]),
        ("quiet.wav", "sound", ["3.00 s", "silent"]),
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
    parts = await _shown(env.controller.given, FilePart(name=name, path=str(path)))
    assert _place(parts) == path
    said = _said(parts[1:])
    assert all(word.lower() in said.lower() for word in gets), said
    assert len(said) < 120_000


@pytest.mark.parametrize(
    ("name", "takes", "missing", "gets"),
    [
        ("tone.wav", ("audio",), "", ["3.00 s, mono, 16000 Hz", "input_audio"]),
        ("tone.wav", (), "sound", ["3.00 s", "do not hear"]),
        ("talk.opus", ("audio",), "converter", ["3.00 s, mono", "has nothing that"]),
        ("walk.mp4", ("image", "audio"), "converter", ["160x120", "has nothing that"]),
        ("walk.mp4", ("audio", "video"), "", ["160x120", "video_url"]),
    ],
)
async def test_without_a_converter_too(
    tmp_path, monkeypatch, name, takes, missing, gets
):
    path = tmp_path / name
    if name == "talk.opus":
        sounding(path, "libopus")
    else:
        MAKERS[name](path)
    with nothing_opens(monkeypatch):
        env = _env()
        env.llm.takes = takes
        assert not_given(path, given_rules(env)) == missing
        shown = await _shown(env.controller.given, FilePart(name=name, path=str(path)))
        sent = as_taken([{"role": "user", "content": shown}], set(takes) & PLAYED)
        content = sent[0]["content"]
        said = [_said(content), *(part["type"] for part in content)]
        assert all(word in "\n".join(said) for word in gets), said


async def test_the_rules_a_client_gets_are_those_of_the_model(tmp_path):
    picture = tmp_path / "a.png"
    picture.write_bytes(b"\x89PNG")
    env = _env()
    assert not_given(picture, given_rules(env)) == ""
    blind = {**given_rules(env), "pictures": False}
    assert not_given(picture, blind) == "picture"
    # An agent with a program of its own opens it.
    (tmp_path / "a.txt").write_text("short")
    for opened in (picture, tmp_path / "a.txt", tmp_path):
        assert not_given(opened, {**blind, "opens": True}) == "opens"
    assert not_given(picture, {**given_rules(env), "opens": True}) == ""


@pytest.mark.parametrize(
    ("start", "seconds", "played"),
    [(None, None, 0), (4, None, 1), (1, 2, 1)],
    ids=["all of it", "from there on", "a part"],
)
async def test_the_part_that_was_asked_for_is_played(tmp_path, start, seconds, played):
    """What is said of the part and what the model hears have to be the same part."""
    path = tmp_path / "tone.wav"
    path.write_bytes(tone(6))
    env = _env()
    env.llm.takes = ("audio",)
    part = FilePart(name=path.name, path=str(path), start=start, seconds=seconds)
    parts = await _shown(env.controller.given, part)
    (sound,) = [one for one in parts if one["type"] == "input_audio"]
    raw = base64.b64decode(sound["input_audio"]["url"].partition(",")[2])
    kept = tmp_path / f"played.{sound['input_audio']['format']}"
    kept.write_bytes(raw)
    wanted = seconds or 6 - (start or 0)
    assert recording_of(kept).seconds == pytest.approx(wanted, abs=0.1)
    said = _said(
        as_taken([{"role": "user", "content": parts}], {"audio"})[0]["content"]
    )
    assert said.count("Played to you") == played


async def test_a_sound_that_changed_is_not_played_as_the_one_described(tmp_path):
    path = tmp_path / "tone.wav"
    path.write_bytes(tone(2))
    env = _env()
    part = FilePart(name=path.name, path=str(path))
    part, _ = await env.controller.given.shown(part)
    path.write_bytes(tone(5))
    env.llm.takes = ("audio",)
    parts = await _shown(env.controller.given, part)
    assert "2.00 s" in _said(parts)
    assert not [p for p in parts if p.get("input_audio", {}).get("url")]


async def test_what_was_read_stays_what_it_was(tmp_path):
    """A changed file must not rewrite the messages the provider has read."""
    path = tmp_path / "plan.md"
    path.write_text("FIRST")
    given = _env().controller.given
    part = FilePart(name="plan.md", path=str(path))
    part, before = await given.shown(part)
    path.write_text("SECOND")
    assert await _shown(given, part) == before
    path.unlink()
    assert _said(await _shown(given, part)) == _said(before)
    path.write_text("SECOND")
    again = await _shown(given, FilePart(name="plan.md", path=str(path)))
    assert "SECOND" in _said(again)


@pytest.mark.parametrize(
    "part",
    [FilePart(name="x.txt"), FilePart(name="x.txt", path="/nowhere/file.xyz")],
    ids=["nothing", "gone"],
)
async def test_a_file_that_is_not_there_is_named(part):
    assert "x.txt" in _said(await _shown(_env().controller.given, part))


async def test_a_file_without_a_session_goes_away_with_the_creature():
    given = _env().controller.given
    name = f"{'x' * 255}.txt"
    encoded = base64.b64encode("中文".encode("utf-16")).decode()
    texts = [FilePart(name=name, content="ONE"), FilePart(name=name, content="TWO")]
    places = [_place(await _shown(given, one)) for one in texts]
    raw = _place(await _shown(given, FilePart(name="u.txt", data_base64=encoded)))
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
    part, parts = await given.shown(part)
    path = _place(parts)
    written = await WriteTool().execute(
        {"path": str(path), "content": "changed"},
        context=env.executor._build_tool_context(),
    )
    assert written.success
    assert "hello world" in _said(await _shown(given, part))
    fresh = FilePart(name="x.txt", content="hello world", is_inline=True)
    other = _place(await _shown(given, fresh))
    assert (path.read_text(), other.read_text()) == ("changed", "hello world")

    unrelated = tmp_path / "outside.txt"
    unrelated.write_text("from elsewhere")
    refused = _said(await _shown(given, FilePart(name="o", path=str(unrelated))))
    assert str(unrelated) in refused and "from elsewhere" not in refused
    given.cleanup()
    assert guard.check(str(path))


async def _settled(given, content) -> tuple[Conversation, Message]:
    """A conversation of one message with ``content``, ready for a request."""
    conversation = Conversation()
    conversation.append("user", content)
    await given.settle(conversation)
    return conversation, conversation.get_last_message()


def _small(takes: tuple[str, ...]):
    env = _env()
    env.llm.takes, env.llm.told_window = takes, 8_192
    return env, env.controller.given


async def test_a_model_that_sees_nothing_is_not_told_of_missing_room(tmp_path):
    """It would call ``read`` for a picture that it cannot get."""
    path = tmp_path / "notes.txt"
    path.write_text("all of it")
    pictures = [ImagePart(url="data:image/png;base64,AA==") for _ in range(9)]
    content = [TextPart("Look."), FilePart(name=path.name, path=str(path)), *pictures]
    for takes, seen in (("image",), 1), ((), 9):
        env, given = _small(takes)
        _, message = await _settled(given, content)
        left = [one for one in message.as_sent().content if isinstance(one, ImagePart)]
        assert len(left) == seen


async def test_what_a_small_context_leaves_out_was_told_before(tmp_path):
    env, given = _small(("image", "audio"))
    rules = given_rules(env)
    talk = tmp_path / "talk.wav"
    talk.write_bytes(tone(300))
    missing, fit = last_not_given([talk], rules)
    part = FilePart(name=talk.name, path=str(talk))
    _, message = await _settled(given, [part, TextPart("Listen.")])
    [sound] = [one for one in message.content[0].shown["parts"] if "input_audio" in one]
    assert (missing, fit.heard) == ("heard", sound["meta"]["seconds"])

    pictures = [tmp_path / f"{n}.png" for n in range(9)]
    for path in pictures:
        path.write_bytes(b"\x89PNG")
    told = [last_not_given(pictures[: n + 1], rules)[0] for n in range(9)]
    crowd = [ImagePart(url="data:image/png;base64,AA==")] * 9
    _, message = await _settled(given, crowd)
    left = [one for one in message.as_sent().content if isinstance(one, ImagePart)]
    assert told.count("crowded") == 9 - len(left) > 0


async def test_what_was_played_stays_when_its_file_is_gone(tmp_path):
    """A model with more room asks for more of it, which nobody has any more."""
    path = tmp_path / "talk.wav"
    path.write_bytes(tone(300))
    env, given = _small(("audio",))
    talk = FilePart(name=path.name, path=str(path))
    conversation, message = await _settled(given, [talk])
    path.unlink()
    env.llm.told_window = 0
    before = message.content[0].shown["parts"]
    await given.settle(conversation)
    message = conversation.get_last_message()
    [sound] = [one for one in message.content[0].shown["parts"] if "input_audio" in one]
    assert sound["input_audio"]["url"] and sound in before

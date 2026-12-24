"""Unit tests for :mod:`kohakuterrarium.core.memory.kept.form`."""

from pathlib import Path

import pytest

from kohakuterrarium.core.memory.ids import new_id
from kohakuterrarium.core.memory.kept import form
from kohakuterrarium.core.memory.model import KEPT, OUTSIDE, NoteChange
from kohakuterrarium.utils.secrets import MASKED


def _note(name: str, text: str, **facts) -> NoteChange:
    facts = {"by": "creature:ada", "at": 1_700_000_000.25, **facts}
    return NoteChange(name=name, text=text, where=KEPT, id=new_id(KEPT, name), **facts)


def _read(data: bytes, name: str, label: str = "", at: float = 5.0) -> NoteChange:
    path = Path(name)
    return form.from_file(data, path, label or path.stem, at)


def test_the_file_is_the_text_under_a_short_head():
    note = _note("build", "Use uv.\n\n---\nnot a head", after_web=True, secret=MASKED)
    data = form.to_file(note, Path("build.md"))
    head, _, text = data.decode().partition("---\n")[2].partition("---\n")
    assert text == "Use uv.\n\n---\nnot a head\n"
    assert [line.split(":")[0] for line in head.splitlines()] == [
        "by", "changed", "after_web", "masked", "id", "sum",
    ]  # fmt: skip
    assert _read(data, "build.md") == note


@pytest.mark.parametrize("name", ["計畫", "a/b: c", "CON", "x" * 200, "end.", ".hid"])
def test_a_name_that_is_no_file_name_stands_in_the_head(name):
    assert form.plain_file(name) == ""
    file = form.hashed_file(name)
    assert file.isascii() and len(file) < 60 and "/" not in file
    note = _note(name, "x")
    assert _read(form.to_file(note, Path(file)), file) == note


def test_a_text_edited_by_hand_is_a_new_change_from_outside():
    note = _note("build", "Use uv.", secret=MASKED)
    data = form.to_file(note, Path("build.md")).replace(b"uv", b"pip")
    edited = _read(data, "build.md", at=9.0)
    assert (edited.text, edited.by, edited.at) == ("Use pip.", OUTSIDE, 9.0)
    assert edited.id != note.id and edited.secret == ""
    # Most of it is as old as it was, also after the creature saves it again.
    assert edited.written == note.at
    later = _read(data, "build.md", at=note.at + 9)
    assert _read(form.to_file(later, Path("build.md")), "build.md") == later
    assert _read(data, "build.md", at=9.0).id == edited.id
    assert _read(data, "build.md", at=10.0).id != edited.id


def test_any_markdown_file_is_a_note_with_its_own_head_kept():
    data = "\ufeff---\ntitle: x\n---\r\nhello\r\n".encode()
    note = _read(data, "readme.md", "docs/readme")
    assert note.name == "docs/readme"
    assert note.text == "---\ntitle: x\n---\nhello"
    broken = _read(b"---\n: [\n---\ntext", "a.md")
    assert broken.text.endswith("text")


def test_a_file_of_an_old_editor_is_read():
    data = "Größe 計畫\r\nzwei".encode("utf-16")
    assert _read(data, "a.md").text == "Größe 計畫\nzwei"


def test_a_copied_file_goes_by_its_new_name():
    data = form.to_file(_note("計畫", "x"), Path(form.hashed_file("計畫")))
    assert _read(data, "copy.md").name == "copy"


def test_a_file_that_is_no_text_is_refused():
    with pytest.raises(ValueError):
        _read(b"\xff\xfe\x00", "a.md")

"""A text and its files, cut into messages that a chat app takes."""

import re

import pytest

from kohakuterrarium.studio.chat.pieces import outgoing, split_text
from kohakuterrarium.testing.chat_app import FakeChatApp


def test_a_text_that_fits_is_left_alone():
    text = "One.\n\n```py\nx = 1\n```\n\nTwo."
    assert split_text(text, 200) == [text]
    assert split_text("  \n ", 200) == []


def test_it_is_cut_between_paragraphs():
    first, second, third = ("a " * 40).strip(), ("b " * 40).strip(), "end"
    parts = split_text(f"{first}\n\n{second}\n\n{third}", 100)
    assert parts == [first, f"{second}\n\n{third}"]


def test_a_code_block_moves_as_a_whole():
    code = "```py\n" + "x = 1\n\ny = 2\n" * 5 + "```"
    parts = split_text("w " * 30 + "\n" + code + "\nafter", 100)
    assert parts[0].strip() == ("w " * 30).strip()
    assert code in parts[1]


def test_a_long_code_block_is_closed_and_opened_again():
    lines = [f"line_{n} = {n}" for n in range(60)]
    parts = split_text("Look:\n```py\n" + "\n".join(lines) + "\n```\nDone.", 200)
    assert all(len(part) <= 200 for part in parts)
    assert all(part.count("```") % 2 == 0 for part in parts)
    inside = [line for part in parts for line in re.findall(r"line_\d+ = \d+", part)]
    assert inside == lines, "no line is lost, doubled or cut"
    assert parts[1].startswith("```py\nline_"), "it is opened as it was"


def test_text_without_any_place_to_cut():
    text = "x" * 450
    parts = split_text(text, 200)
    assert "".join(parts) == text and max(map(len, parts)) <= 200
    words = " ".join(f"w{n}" for n in range(200))
    parts = split_text(words, 150)
    assert " ".join(" ".join(parts).split()) == words
    assert max(map(len, parts)) <= 150


def test_messages_with_files(tmp_path):
    app = FakeChatApp("t")
    small, big = tmp_path / "a.txt", tmp_path / "b.bin"
    small.write_text("x")
    big.write_bytes(b"0" * 20)
    app.file_limit = 10
    files = [str(small), str(big), str(tmp_path / "gone.txt")]
    (message,) = outgoing(app, "Look", files=files, speaker="ann")
    assert message.files == (small,) and message.speaker == "ann"
    assert f"b.bin (> 0 MB): {big}" in message.text
    assert "gone.txt ✗" in message.text
    (message,) = outgoing(app, "", files=[str(small)])
    assert (message.text, message.files) == ("", (small,))
    assert outgoing(app, " ") == []


def test_only_the_last_part_rings():
    app = FakeChatApp("t")
    parts = outgoing(app, "\n\n".join(["p " * 60] * 3))
    assert [part.quiet for part in parts] == [True, True, False]
    assert all(p.quiet for p in outgoing(app, "\n\n".join(["p " * 60] * 3), quiet=True))


def test_a_very_long_text_becomes_a_file(tmp_path):
    app, whole = FakeChatApp("t"), tmp_path / "long" / "m.md"
    text = "\n\n".join(f"{n} " + "p " * 60 for n in range(12))
    (message,) = outgoing(app, text, whole=whole)
    assert message.text.startswith("0 p") and len(message.text) <= 200
    assert message.files == (whole,) and not message.quiet
    assert whole.read_text(encoding="utf-8") == text.strip()


def test_many_files_are_several_messages(tmp_path):
    app = FakeChatApp("t")
    app.files_limit, app.upload_limit = 2, 25
    paths = [tmp_path / f"{n}.txt" for n in range(5)]
    for path, size in zip(paths, (10, 10, 10, 20, 1), strict=True):
        path.write_bytes(b"0" * size)
    messages = outgoing(app, "Look", files=[str(path) for path in paths])
    assert [[f.name for f in m.files] for m in messages] == [
        ["0.txt", "1.txt"],
        ["2.txt"],
        ["3.txt", "4.txt"],
    ]
    assert [m.text for m in messages] == ["Look", "", ""]
    assert [m.quiet for m in messages] == [True, True, False]


def test_files_apart_from_a_long_text(tmp_path):
    app = FakeChatApp("t")
    app.files_limit, app.caption_limit = 1, 5
    paths = [tmp_path / "1.txt", tmp_path / "2.txt"]
    for path in paths:
        path.write_text("x")
    names = [str(path) for path in paths]
    long = outgoing(app, "Look here", files=names)
    assert [(m.text, len(m.files)) for m in long] == [
        ("Look here", 0),
        ("", 1),
        ("", 1),
    ]
    short = outgoing(app, "Look", files=names)
    assert [(m.text, len(m.files)) for m in short] == [("Look", 1), ("", 1)]


def test_a_link_into_the_page_is_its_words():
    text = "See [Models](/?open=settings/models/models) and [this](https://e.example)."
    (message,) = outgoing(FakeChatApp("t"), text)
    assert message.text == "See Models and [this](https://e.example)."


@pytest.mark.parametrize("shown", [30, 120, 150])
def test_the_first_message_holds_what_is_shown_already(shown):
    """It was seen being written, so it cannot be cut before that."""
    code = "```py\n" + "".join(f"    line_{n} = {n}\n" for n in range(30)) + "```"
    text = f"Look at this.\n\n{code}\n\nDone."
    first, *rest = split_text(text, 200, text[:shown])
    assert first.startswith(text[:shown].rstrip()) and len(first) <= 200
    parts = [first, *rest]
    assert all(part.count("```") % 2 == 0 for part in parts)
    lines = [line for part in parts for line in re.findall(r"    line_\d+ = \d+", part)]
    assert lines == [f"    line_{n} = {n}" for n in range(30)]

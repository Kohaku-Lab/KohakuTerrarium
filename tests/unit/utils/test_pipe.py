"""Text on standard input that a script gave and nobody read, on every system."""

import os

import pytest

from kohakuterrarium.utils.pipe import holds_unread_text


@pytest.mark.parametrize(("given", "unread"), [(b"diff", True), (b"", False)])
def test_a_pipe_is_looked_into_and_keeps_its_text(given, unread):
    out, into = os.pipe()
    with open(out, "rb") as reader:
        with open(into, "wb") as writer:
            writer.write(given)
            writer.flush()
            assert holds_unread_text(reader) is unread
        assert reader.read() == given


def test_a_file_that_a_loop_has_begun_is_not_unread(tmp_path):
    path = tmp_path / "list"
    path.write_bytes(b"one\ntwo\n")
    with open(path, "rb", buffering=0) as file:
        assert holds_unread_text(file)
        file.read(4)
        assert not holds_unread_text(file)


def test_an_input_without_a_file_holds_nothing():
    assert not holds_unread_text(None)

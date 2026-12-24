"""Unit tests for :mod:`kohakuterrarium.utils.command_output`."""

import sys

import pytest

from kohakuterrarium.utils.command_output import decode_output


def test_one_foreign_line_leaves_the_others_as_they_are():
    # The fault: one byte that is not UTF-8 spoils a whole output.
    data = "Größe 池\n".encode() + b"\xff\xfe bad\n" + "後\n".encode()
    text = decode_output(data)
    assert text.startswith("Größe 池\n") and text.endswith("後\n")
    assert " bad" in text


@pytest.mark.skipif(sys.platform != "win32", reason="code pages of Windows")
def test_what_a_windows_tool_writes_in_its_code_page_is_read():
    word = next(
        word
        for word in ("連線", "接続", "Größe", "Привет", "taille é", "plain")
        if word.encode("oem", "replace").decode("oem") == word
    )
    assert (
        decode_output(b"ok\r\n" + word.encode("oem") + b"\r\n") == f"ok\r\n{word}\r\n"
    )

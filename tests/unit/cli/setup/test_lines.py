"""Rows of a narrow terminal: whole words, no lone full stop, addresses in one piece."""

import pytest

from kohakuterrarium.cli.setup.lines import fold


@pytest.mark.parametrize(
    ("line", "width", "rows"),
    [
        ("  one two", 9, ["  one two"]),
        ("  one two three", 9, ["  one two", "  three"]),
        ("  먼저 설치하고 로그인하세요.", 20, ["  먼저 설치하고", "  로그인하세요."]),
        ("  工具、檔案都是真的。", 20, ["  工具、檔案都是真", "  的。"]),
        ("KT 會回答（真的）", 12, ["KT 會回答", "（真的）"]),
        ("see https://x.example/v1 now", 22, ["see", "https://x.example/v1", "now"]),
        ("  https://x.example/v1", 12, ["  https://x.", "  example/v1"]),
        ("", 10, [""]),
    ],
)
def test_a_line_is_folded_where_a_reader_expects_it(line, width, rows):
    assert fold(line, width) == rows

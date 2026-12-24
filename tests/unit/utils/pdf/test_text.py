"""The text of a PDF page: tables by rows, columns of a page one after the other."""

import pymupdf
import pytest

from kohakuterrarium.utils.pdf.text import page_text

PROSE = (
    "The fern in the jar grew well over the summer, and nobody had to water it more "
    "than once a month, since the lid keeps the air inside as wet as it likes. "
)
PLAIN = [
    ["Plant", "Height (cm)", "Water", "Light"],
    ["Fern", "12", "", "0.4"],
    ["Moss", "3", "7.5", "0.1"],
    ["Small orchid", "21", "2.25", ""],
    ["Ivy", "140", "11", "0.35"],
]


def _page(width=595, height=842):
    return pymupdf.open().new_page(width=width, height=height)


def _plain_table(page, x=72, y=200, step=16, columns=(0, 100, 190, 250)):
    for number, row in enumerate(PLAIN):
        for at, cell in zip(columns, row, strict=True):
            page.insert_text((x + at, y + number * step), cell, fontsize=10)


def _saved(page):
    """The page as it comes back from a file."""
    data = page.parent.tobytes()
    return pymupdf.open(stream=data, filetype="pdf")[0]


def _rows(text):
    lines = [line for line in text.split("\n") if line.startswith("| ")]
    return [[c.strip() for c in line.strip("|").split(" | ")] for line in lines]


@pytest.mark.parametrize("turned", [0, 90, 270])
def test_a_table_without_lines_keeps_its_columns_and_empty_cells(turned):
    page = _page()
    page.insert_textbox((72, 72, 520, 180), PROSE * 2, fontsize=11)
    _plain_table(page)
    page.insert_text((72, 320), "Table 1: what grows in the jar", fontsize=10)
    page.set_rotation(turned)
    text = page_text(_saved(page))
    assert _rows(text) == PLAIN
    assert text.index("The fern") < text.index("| Plant") < text.index("Table 1:")


def test_a_long_cell_in_a_frame_is_one_cell():
    page = _page()
    xs, ys = (72, 150, 330, 400), (100, 120, 166, 186)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]))
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y))
    page.insert_text((76, 114), "Plant", fontsize=10)
    page.insert_text((154, 114), "Remarks", fontsize=10)
    page.insert_text((334, 114), "Height", fontsize=10)
    page.insert_text((76, 146), "Fern", fontsize=10)
    for number, line in enumerate(
        (
            "likes the shade of the cork lid and",
            "wet air, and has to be cut when it",
            "grows",
        )
    ):
        page.insert_text((154, 133 + number * 13), line, fontsize=10)
    page.insert_text((334, 146), "12", fontsize=10)
    page.insert_text((76, 180), "Moss", fontsize=10)
    page.insert_text((334, 180), "3", fontsize=10)
    long = (
        "likes the shade of the cork lid and wet air, and has to be cut when it grows"
    )
    assert _rows(page_text(_saved(page))) == [
        ["Plant", "Remarks", "Height"],
        ["Fern", long, "12"],
        ["Moss", "", "3"],
    ]


def test_columns_of_running_text_are_no_table_and_read_one_after_the_other():
    page = _page()
    left, right = PROSE * 5, PROSE.replace("fern", "ivy") * 5
    page.insert_textbox((50, 72, 285, 400), left, fontsize=10, align=3)
    page.insert_textbox((310, 72, 545, 400), right, fontsize=10, align=3)
    text = page_text(_saved(page))
    assert _rows(text) == []
    assert text.count("fern") == text.count("ivy") == 5
    assert text.rindex("fern") < text.index("ivy")

"""What ``read`` brings of a long file, a picture and a PDF page."""

import base64
import io

import pymupdf
import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.files.pdf import encode_page
from kohakuterrarium.builtins.tools.files.read import MAX_DEFAULT_LINES, ReadTool
from kohakuterrarium.modules.tool.base import DEFAULT_MAX_OUTPUT, ToolConfig
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from tests.helpers.models.recordings import tone

TOP = MAX_DEFAULT_LINES


@pytest.mark.parametrize("suffix", [".txt", ".png", ".pdf"])
async def test_the_guard_comes_before_the_kind_of_file(run, context, tmp_path, suffix):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / f"secret{suffix}"
    outside.write_bytes(b"not real media")
    context.path_guard = PathBoundaryGuard(cwd=workspace, mode="block")
    assert "Access denied" in (await run(ReadTool(), path=str(outside))).error


async def test_a_picture_stays_as_it_was_read(run, tmp_path):
    path = tmp_path / "shot.png"
    Image.new("RGB", (2, 2), "red").save(path)
    original = path.read_bytes()
    result = await run(ReadTool(), path="shot.png")
    Image.new("RGB", (2, 2), "blue").save(path)
    (image,) = [p for p in result.output if p.type == "image_url"]
    assert image.url == "data:image/png;base64," + base64.b64encode(original).decode()
    assert (image.source_type, image.source_name) == ("file", "shot.png")


async def test_what_is_no_sound_is_a_file_like_any_other(run, tmp_path):
    (tmp_path / "zeros.mp3").write_bytes(b"\0" * 2048)
    assert "Binary" in (await run(ReadTool(), path="zeros.mp3")).error


async def test_a_second_after_the_end_is_refused_with_the_length(run, tmp_path):
    (tmp_path / "tone.wav").write_bytes(tone(3))
    assert "3.0 s" in (await run(ReadTool(), path="tone.wav", offset=3)).error


@pytest.fixture
def pdf(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=400)
    page.insert_text((40, 80), "Quarterly report: revenue grew")
    page.draw_rect(pymupdf.Rect(40, 120, 260, 360), width=2)
    doc.save(tmp_path / "doc.pdf")
    doc.close()
    return "doc.pdf"


async def test_a_page_is_sent_in_its_smaller_form(run, pdf):
    sizes = {}
    for form in ("png", "jpeg", "auto"):
        tool = ReadTool(config=ToolConfig(extra={"pdf_image_format": form}))
        result = await run(tool, path=pdf)
        (image,) = [p for p in result.output if p.type == "image_url"]
        data = base64.b64decode(image.url.split(",", 1)[1])
        with Image.open(io.BytesIO(data)) as page:
            assert page.mode == "L" and page.width in (416, 417)
            assert image.url.startswith(f"data:image/{page.format.lower()};")
        sizes[form] = len(data)
    assert sizes["auto"] == min(sizes["png"], sizes["jpeg"])
    tool = ReadTool(config=ToolConfig(extra={"pdf_image_format": "gif"}))
    assert "pdf_image_format" in (await run(tool, path=pdf)).error


@pytest.mark.parametrize(
    ("pixel", "mode"), [((90, 90, 90), "L"), ((200, 30, 30), "RGB")]
)
def test_only_a_grey_page_loses_its_colours(pixel, mode):
    data, _ = encode_page(4, 4, bytes(pixel) * 16, "png", 75)
    with Image.open(io.BytesIO(data)) as page:
        assert page.mode == mode


async def test_a_row_of_a_table_is_one_line(run, tmp_path):
    path = tmp_path / "table.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    rows = [("Plant", "Height"), ("Fern", "12"), ("Moss", "3")]
    for number, row in enumerate(rows):
        for column, cell in enumerate(row):
            page.insert_text((72 + 120 * column, 100 + 16 * number), cell)
    doc.save(path)
    doc.close()
    result = await run(ReadTool(), path=path)
    assert "| Plant | Height |\n| Fern | 12 |\n| Moss | 3 |" in result.output[0].text


@pytest.mark.parametrize(
    ("args", "first", "shown", "says"),
    [
        ({}, 0, TOP, f"1-{TOP} of {TOP + 500}; offset={TOP + 1} goes on"),
        ({"limit": 50}, 0, 50, f"1-50 of {TOP + 500}; offset=51 goes on"),
        (
            {"offset": TOP, "limit": 100},
            TOP - 1,
            100,
            f"{TOP}-{TOP + 99} of {TOP + 500}; offset={TOP + 100} goes on",
        ),
    ],
)
async def test_a_part_of_a_long_file_says_which(
    run, tmp_path, args, first, shown, says
):
    lines = "\n".join(f"line {i}" for i in range(TOP + 500))
    (tmp_path / "big.txt").write_text(lines, encoding="utf-8")
    result = (await run(ReadTool(), path="big.txt", **args)).output
    assert result.count("line ") == shown and f"line {first}\n" in result
    assert says in result.splitlines()[-1]


async def test_a_short_file_is_whole_and_a_wide_one_is_cut(run, tmp_path):
    (tmp_path / "small.txt").write_text("a\nb", encoding="utf-8")
    assert "offset=" not in (await run(ReadTool(), path="small.txt")).output
    wide = "\n".join(f"row {i} " + "x" * 400 for i in range(1000))
    (tmp_path / "wide.txt").write_text(wide, encoding="utf-8")
    cut = (await run(ReadTool(), path="wide.txt")).output
    assert len(cut.encode()) <= DEFAULT_MAX_OUTPUT and "of 1000; offset=" in cut

"""What a result shows of a page: the same things in fewer lines, and long pages."""

import pymupdf
import pytest

from kohakuterrarium.browser.page import snapshot as snap
from kohakuterrarium.browser.shown.long import long_view
from kohakuterrarium.browser.shown.pdf import local_pdf, page_query, pdf_nodes
from kohakuterrarium.browser.shown.tidy import Tidy, tidy


def shown(text: str, **how) -> str:
    return snap.to_text(tidy(snap.clean(snap.parse(text)), Tidy(**how)))


OPTIONS = "".join(f'\n  - option "City {n}"' for n in range(30))


@pytest.mark.parametrize(
    ("page", "want"),
    [
        (
            "- row [ref=e1]:\n  - cell: Anna\n  - cell\n  - cell: Tokyo",
            "- row [ref=e1]: Anna |  | Tokyo",
        ),
        (
            '- row [ref=e1]:\n  - cell: Anna\n  - cell:\n    - button "Ship" [ref=e2]',
            '- row [ref=e1]:\n  - cell: Anna\n  - cell:\n    - button "Ship" [ref=e2]',
        ),
        (
            '- paragraph [ref=e1]:\n  - text: See the\n  - link "list" [ref=e2]:\n'
            "    - /url: /a\n  - text: first.",
            '- paragraph: See the "list" [ref=e2] first.',
        ),
        (
            '- link "News" [ref=e1]:\n  - /url: "#"\n  - text: News',
            '- link "News" [ref=e1]',
        ),
        (
            '- link "Tokyo" [ref=e1]:\n  - /url: /wiki/%E6%9D%B1%E4%BA%AC?a=%26%20',
            '- link "Tokyo" [ref=e1]:\n  - /url: /wiki/東京?a=%26%20',
        ),
        (
            '- textbox "Name" [ref=e1]: Name',
            '- textbox "Name" [ref=e1]: Name',
        ),
        (
            '- button "Save" [ref=e1]:\n  - generic: \ue5cd',
            '- button "Save" [ref=e1]',
        ),
    ],
    ids=["row", "row with a button", "link in a sentence", "said twice", "address"]
    + ["value of a field", "icon"],
)
def test_the_same_is_told_in_fewer_lines(page, want):
    assert shown(page) == want


def test_a_long_select_is_cut_unless_all_of_it_is_asked_for():
    page = '- combobox "City" [ref=e1]:' + OPTIONS
    short, whole = shown(page), shown(page, whole=True)
    assert "City 0 |" in short and "City 29" not in short and "10 more" in short
    assert "City 29" in whole


def test_the_ref_of_a_link_in_a_sentence_may_be_used():
    page = '- paragraph:\n  - text: See\n  - link "list" [ref=e2]\n  - text: first.'
    rendered = snap.render(tidy(snap.clean(snap.parse(page))))
    assert rendered.fingerprints == {"e2": ("link", "list")}


def test_a_long_page_shows_dialogs_and_the_main_part_and_where_it_goes_on():
    menu = "".join(f'\n    - link "Menu {n}" [ref=e{n}]' for n in range(100, 200))
    body = "".join(f"\n  - paragraph: Paragraph {n} of the text" for n in range(300))
    page = tidy(
        snap.clean(
            snap.parse(
                f"- banner:\n  - navigation:{menu}\n- main:\n"
                f'  - heading "Story" [level=1]{body}\n  - heading "End" [level=2]\n'
                '- dialog "Cookies" [ref=e1]:\n  - button "Accept" [ref=e2]'
            )
        )
    )
    view = long_view(page, 3000)
    assert view.text.startswith('- dialog "Cookies" [ref=e1]:')
    assert "Paragraph 0 of" in view.text and '"End"' in view.text
    assert 'link "Menu 100"' in view.text and "Menu 150" not in view.text
    assert len(view.text) < 3600
    assert {"e2", "e100"} <= set(view.fingerprints) and "e150" not in view.fingerprints
    start = int(view.text.split("start=")[1].split(" ")[0])
    rest = snap.render(page, start=start).text.splitlines()
    first = next(n for n in range(300) if f"Paragraph {n} of" not in view.text)
    assert rest[0].endswith(f"Paragraph {first} of the text")


@pytest.mark.parametrize(
    ("url", "query"),
    [
        ("http://a.test/x.pdf", ""),
        ("http://a.test/x.pdf#page=8", "Page 8 of "),
        ("http://a.test/x.pdf#zoom=90&page=12", "Page 12 of "),
    ],
)
def test_the_page_a_pdf_address_names(url, query):
    assert page_query(url) == query


def test_a_pdf_of_this_computer_is_read_from_its_file(tmp_path):
    path = tmp_path / "my paper 紙.pdf"
    with pymupdf.open() as document:
        document.new_page().insert_text((50, 50), "Chapter one")
        document.save(path)
    pages = pdf_nodes(local_pdf(path.as_uri() + "#page=1"))
    assert "Chapter one" in snap.to_text(pages)
    assert local_pdf((tmp_path / "none.pdf").as_uri()) is None
    assert local_pdf("http://a.test/x.pdf") is None


@pytest.mark.parametrize("encoded", [None, "", "bm8gcGRm", "%%%"])
def test_what_is_no_pdf_has_no_pages(encoded):
    assert pdf_nodes(encoded) == []

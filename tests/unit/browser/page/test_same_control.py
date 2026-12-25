"""Which control of a page that loaded again is the one a former ref named."""

import pytest

from kohakuterrarium.browser.actions.stand import View, same_control
from kohakuterrarium.browser.page.snapshot import parse

ADDRESS = "http://shop.test/orders"


def rows(*names: str, first: int = 1, title: str = "Orders", state: str = "open"):
    """A table with one ``Edit`` button for each name; refs count from ``first``."""
    lines = [f'- heading "{title}" [level=1] [ref=e{first}]', "- table:"]
    for number, name in enumerate(names):
        ref = first + 1 + number
        lines.append(f'  - row "{name} {state} Edit":')
        lines.append(f'    - cell "{name}"')
        lines.append(f'    - cell "{state}"')
        lines.append(f'    - button "Edit" [ref=e{ref}]')
    return "\n".join(lines)


def view(text: str, url: str = ADDRESS, **more) -> View:
    return View(url, parse(text), **more)


def found(ref: str, then: View, now: View) -> str | None:
    node = same_control(ref, then, now).node
    return node.ref if node is not None else None


THREE = rows("Anna", "Ben", "Cleo")
ALONE = '- heading "Orders" [ref=e1]\n- button "Pay" [ref=e2]\n- text: 3 open'


@pytest.mark.parametrize(
    ("ref", "now", "is_now"),
    [
        pytest.param("e3", rows("Anna", "Ben", "Cleo", first=11), "e13", id="reload"),
        pytest.param("e3", rows("Cleo", "Ben", "Anna", first=11), "e13", id="moved"),
        pytest.param("e3", rows("Zoe", "Anna", "Ben", first=11), "e14", id="pushed"),
        pytest.param("e4", rows("Anna", "Cleo", first=11), "e13", id="one above gone"),
        pytest.param("e3", rows("Anna", "Cleo", first=11), None, id="its row deleted"),
        pytest.param("e4", rows("Anna", "Ben", first=11), None, id="the last deleted"),
        pytest.param("e3", rows("Anna", "Ben", "Ben", first=11), None, id="now twice"),
        pytest.param(
            "e3", rows("Anna", "Ben", first=11, state="paid"), None, id="row reads anew"
        ),
        pytest.param(
            "e3",
            rows("Anna", "Ben", "Cleo", first=11, title="Archive"),
            None,
            id="another list",
        ),
    ],
)
def test_a_control_of_a_row_is_told_by_the_whole_row(ref, now, is_now):
    assert found(ref, view(THREE), view(now)) == is_now


def test_two_rows_that_read_alike_are_never_told_apart():
    twins = rows("Anna", "Ben", "Ben")
    for now in (rows("Anna", "Ben", "Ben", first=11), rows("Anna", "Ben", first=11)):
        again = same_control("e3", view(twins), view(now))
        assert again.node is None and "more than one" in again.why
        assert again.called, "the answer names those that are called the same"


@pytest.mark.parametrize(
    ("now", "is_now"),
    [
        (ALONE.replace("=e", "=e1"), "e12"),
        ('- heading "Orders" [ref=e1]\n- button "Pay" [ref=e9]', "e9"),
        (ALONE.replace("=e", "=e1").replace("3 open", "4 open"), None),
        (ALONE.replace("=e", "=e1") + '\n- alert: "Pay twice?"', None),
        (ALONE.replace("=e", "=e1") + '\n- button "Pay" [ref=e19]', None),
        (ALONE.replace('"Pay"', '"Pay all"'), None),
    ],
)
def test_one_alone_counts_only_where_nothing_new_is_said(now, is_now):
    assert found("e2", view(ALONE), view(now)) == is_now


def test_several_alike_outside_of_rows_are_not_told_apart():
    text = '- button "Next" [ref=e1]\n- text: page\n- button "Next" [ref=e2]'
    assert found("e2", view(text), view(text.replace("=e", "=e1"))) is None


def test_another_address_or_a_page_cut_short_is_no_ground_to_go_on():
    now = rows("Anna", "Ben", "Cleo", first=11)
    assert found("e3", view(THREE), view(now, ADDRESS + "?page=2")) is None
    assert found("e3", view(THREE), view(now, cut=True)) is None
    assert found("e3", view(THREE, cut=True), view(now)) is None


def test_the_document_inside_a_frame_must_be_the_same():
    then = view(
        '- iframe [ref=e1]:\n  - button "Go" [ref=f1e2]', docs={"f1": "document 1"}
    )
    text = '- iframe [ref=e1]:\n  - button "Go" [ref=f1e7]'
    assert found("f1e2", then, view(text, docs={"f1": "document 1"})) == "f1e7"
    assert found("f1e2", then, view(text, docs={"f1": "document 2"})) is None
    assert found("f1e2", then, view(text)) is None
    assert found("f1e2", then, view('- button "Go" [ref=e7]')) is None

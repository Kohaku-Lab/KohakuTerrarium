"""kt.ui inline markup: the shared conformance file, run against the Python side."""

import json
import runpy
from pathlib import Path

import pytest

from kohakuterrarium.builtins.kt_ui.markup import read_block, split_message
from kohakuterrarium.builtins.kt_ui.spec import validate_spec

ROOT = Path(__file__).resolve().parents[4]
DATA = json.loads(
    (ROOT / "tests" / "fixtures" / "kt_ui_markup.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", DATA["split"], ids=[c["name"] for c in DATA["split"]])
def test_split(case):
    assert split_message(case["text"]) == case["segments"]


@pytest.mark.parametrize(
    "case", DATA["convert"], ids=[c["name"] for c in DATA["convert"]]
)
def test_convert(case):
    reading = read_block(case["source"])
    assert reading.spec == case["spec"]
    assert reading.lost == case.get("lost", [])
    validate_spec(reading.spec)


def test_the_page_has_the_table_of_the_backend():
    """A component or word added in Python only is unknown to the page."""
    script = runpy.run_path(str(ROOT / "scripts" / "kt_ui_table.py"))
    if not script["TARGET"].exists():
        pytest.skip("the frontend sources are not here")
    assert script["TARGET"].read_text(encoding="utf-8") == script["written"](
        script["table"]()
    )

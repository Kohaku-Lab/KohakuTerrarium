"""The options of a module are read from its code, which is found but not run."""

import pytest

from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.catalog import introspect

BESIDE = [{"name": "cost", "type_hint": "float", "default": 2}]


@pytest.mark.parametrize(
    "takes, options, warning",
    [
        ("config: dict, x: int", {"x": None}, ""),
        ("x=some_constant, y=3", {"x": None, "y": 3}, ""),
        ("x, *args, **kwargs", {"x": None}, "variadic_ignored"),
        # What is told beside the file stands for options without names only.
        ("options: dict", {"cost": 2}, ""),
        ("host: str, options: dict", {"host": None, "options": None}, ""),
        ("x:", {}, "syntax_error"),
    ],
)
def test_the_options_are_what_a_class_takes(takes, options, warning):
    source = f"class A:\n    def __init__(self, {takes}):\n        pass\n"
    form = introspect.custom_schema(source, class_name="A", sidecar_schema=BESIDE)
    assert {one["name"]: one["default"] for one in form["params"]} == options
    assert [one["code"] for one in form["warnings"]] == warning.split()


@pytest.mark.parametrize(
    "module, found",
    [
        ("modules/tools/mine.py", "# mine"),
        ("modules.tools.mine", "# mine"),
        ("@kit/kit_tools/theirs.py", "# theirs"),
        ("kit_tools.theirs", "# theirs"),
        ("@kit/kit_tools/none.py", None),
        ("kit_tools.none", None),
        ("", None),
    ],
)
def test_a_module_is_found_by_each_name_a_config_may_give_it(tmp_path, module, found):
    for file, text in (
        (tmp_path / "modules" / "tools" / "mine.py", "# mine"),
        (packages_dir() / "kit" / "kohaku.yaml", "name: kit\n"),
        (packages_dir() / "kit" / "kit_tools" / "theirs.py", "# theirs"),
    ):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    assert introspect.resolve_module_source(tmp_path, module) == found

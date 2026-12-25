"""Pin persisted module defaults, field isolation, and validation."""

import json
import subprocess
import sys

import pytest

from kohakuterrarium.studio.identity.module_defaults import (
    defaults_path,
    list_defaults,
    load_defaults,
    patch_defaults,
)
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy

pytestmark = pytest.mark.usefixtures("native_image_gen")


_FRESH_PROCESS_LISTING = """
import json
from kohakuterrarium.builtins import tool_catalog
from kohakuterrarium.builtins.tool_manifest import TOOL_MODULES
from kohakuterrarium.studio.identity.module_defaults import list_defaults

def names():
    return sorted([m["type"], m["name"]] for m in list_defaults())

first = names()
for name in TOOL_MODULES:
    tool_catalog.get_builtin_tool(name)
print(json.dumps([first, names()]))
"""


def test_a_fresh_process_lists_tools_nothing_has_loaded_yet():
    done = subprocess.run(
        [sys.executable, "-c", _FRESH_PROCESS_LISTING],
        capture_output=True,
        text=True,
        check=True,
    )
    first, loaded = json.loads(done.stdout.splitlines()[-1])
    assert first == loaded
    assert ["tool", "image_gen"] in first
    assert ["plugin", "budget"] in first


def test_catalog_and_partial_saves_preserve_other_defaults():
    assert load_defaults() == {}
    catalog = {(m["type"], m["name"]): m for m in list_defaults()}
    assert catalog["tool", "web_search"]["options"]["backend"] == "duckduckgo"
    assert "quality" in catalog["native_tool", "image_gen"]["schema"]
    patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
    patch_defaults("tool", "web_search", {"codex_model": "gpt-6.1-sol"})
    patch_defaults("native_tool", "image_gen", {"quality": "high"})
    patch_defaults(
        "plugin", "budget", {"turn_budget": {"soft": 20, "hard": 40}}, enabled=True
    )
    result = patch_defaults("plugin", "budget", {"walltime_budget": {"hard": 300}})
    assert result["enabled"] is True
    assert result["options"]["turn_budget"] == {"soft": 20, "hard": 40}
    assert result["options"]["walltime_budget"] == {"hard": 300}
    result = patch_defaults("tool", "web_search", {"codex_model": None})
    assert result["options"]["fallback"] == "duckduckgo"
    saved = load_defaults()
    assert "codex_model" not in saved["tool"]["web_search"]["options"]
    assert saved["native_tool"]["image_gen"]["options"] == {"quality": "high"}
    assert saved["plugin"]["budget"]["enabled"] is True


@pytest.mark.parametrize(
    "kind,name,values,enabled,error",
    [
        ("tool", "missing", {}, None, KeyError),
        ("other", "web_search", {}, None, KeyError),
        ("tool", "web_search", {"backend": "missing"}, None, ValueError),
        ("tool", "web_fetch", {}, True, ValueError),
        ("plugin", "budget", {"missing": 5}, None, ValueError),
        ("plugin", "budget", {"turn_budget": {"hard": "abc"}}, None, ValueError),
        (
            "plugin",
            "budget",
            {"walltime_budget": {"soft": "abc", "hard": 300}},
            None,
            ValueError,
        ),
        (
            "plugin",
            "budget",
            {"tool_call_budget": {"hard": float("inf")}},
            None,
            ValueError,
        ),
        ("native_tool", "image_gen", {"size": "1x1"}, None, ValueError),
    ],
)
def test_invalid_patch_leaves_file_unchanged(kind, name, values, enabled, error):
    patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
    before = defaults_path().read_bytes()
    with pytest.raises(error):
        patch_defaults(kind, name, values, enabled=enabled)
    assert defaults_path().read_bytes() == before


def test_what_a_guard_does_not_hold_follows_its_saved_options():
    def gaps(**options):
        patch_defaults("plugin", "sandbox", options, enabled=True)
        [sandbox] = [one for one in list_defaults() if one["name"] == "sandbox"]
        return {gap["what"] for gap in sandbox["gaps"]}

    assert {"reads", "hosts"} < gaps(os_enforce="off")
    closed = gaps(fs_read="workspace", network="deny", syscall="pure")
    assert not closed & {"reads", "hosts", "commands", "commands_free", "harness"}
    assert gaps(backend="audit") == {"audit"}


def test_an_option_that_does_not_fit_leaves_the_list_of_modules():
    entry = {"enabled": True, "options": {"profile": "OLD"}}
    defaults_path().parent.mkdir(parents=True, exist_ok=True)
    defaults_path().write_text(json.dumps({"plugin": {"sandbox": entry}}))
    [sandbox] = [one for one in list_defaults() if one["name"] == "sandbox"]
    assert sandbox["enabled"] and sandbox["gaps"]


def test_contending_writer_and_corrupt_file_are_reported():
    patch_defaults("tool", "web_fetch", {"fallback": "auto"})
    before = defaults_path().read_bytes()
    with FileLock(defaults_path().with_suffix(".lock")):
        with pytest.raises(FileLockBusy):
            patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
    assert defaults_path().read_bytes() == before
    defaults_path().write_text("[]")
    with pytest.raises(ValueError, match="must be an object"):
        load_defaults()
    defaults_path().write_text("{")
    with pytest.raises(json.JSONDecodeError):
        load_defaults()

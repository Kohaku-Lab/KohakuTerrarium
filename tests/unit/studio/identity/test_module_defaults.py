"""The defaults of tools and plugins: what is offered, and what a save may not lose."""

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


def test_an_option_taken_back_leaves_every_other_choice():
    patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
    patch_defaults("tool", "web_search", {"codex_model": "gpt-6.1-sol"})
    patch_defaults("native_tool", "image_gen", {"quality": "high"})
    patch_defaults("plugin", "budget", {"turn_budget": {"hard": 40}}, enabled=True)
    patch_defaults("plugin", "budget", {"walltime_budget": {"hard": 300}})
    patch_defaults("tool", "web_search", {"codex_model": None})
    saved = load_defaults()
    assert saved["tool"]["web_search"]["options"] == {"fallback": "duckduckgo"}
    assert saved["native_tool"]["image_gen"]["options"] == {"quality": "high"}
    budget = saved["plugin"]["budget"]
    assert budget["enabled"] and {"turn_budget", "walltime_budget"} <= set(
        budget["options"]
    )


@pytest.mark.parametrize(
    "kind, name, values",
    [
        ("plugin", "budget", {"missing": 5}),
        ("plugin", "budget", {"tool_call_budget": {"hard": float("inf")}}),
        ("native_tool", "image_gen", {"size": "1x1"}),
    ],
)
def test_a_value_that_does_not_fit_is_not_saved(kind, name, values):
    with pytest.raises(ValueError):
        patch_defaults(kind, name, values)
    assert not defaults_path().exists()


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


def test_neither_another_writer_nor_a_broken_file_is_written_over():
    patch_defaults("tool", "web_fetch", {"fallback": "auto"})
    before = defaults_path().read_bytes()
    with FileLock(defaults_path().with_suffix(".lock")):
        with pytest.raises(FileLockBusy):
            patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
    assert defaults_path().read_bytes() == before
    for broken in ("[]", "{"):
        defaults_path().write_text(broken)
        with pytest.raises(ValueError):
            patch_defaults("tool", "web_search", {"fallback": "duckduckgo"})
        assert defaults_path().read_text() == broken

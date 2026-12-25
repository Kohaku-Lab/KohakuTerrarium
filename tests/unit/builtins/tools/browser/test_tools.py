"""The six browser tools: what a call has to say, and what its result carries.

Each runs against a ``browser`` plugin whose session uses the scripted driver
(``tests.helpers.browser.plugin``); no real browser is started.
"""

import base64
import json

import pytest

from kohakuterrarium.browser.errors import DriverError
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.tools.browser.common import NO_PLUGIN, files_list
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.modules.tool.media_policy import resolve_media_policy
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from tests.helpers.browser.driver import ScriptedDialog, png_bytes
from tests.helpers.browser.plugin import (
    call,
    plugin_context,
    scripted_plugin,
    tool_context,
)

NAVIGATE, SNAPSHOT, ACT = "browser_navigate", "browser_snapshot", "browser_act"
SCREENSHOT, TABS, EVAL = "browser_screenshot", "browser_tabs", "browser_eval"
TOOLS = (NAVIGATE, SNAPSHOT, ACT, SCREENSHOT, TABS, EVAL)
CLICK = {"kind": "click", "ref": "e2"}
UPLOAD = {"actions": [{"kind": "upload", "ref": "e3", "files": [0]}]}


@pytest.fixture
async def env(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_T_SLOW_PW", "slow-secret-value")
    secret = {"env": "KT_T_SLOW_PW", "origins": ["http://shop.test"]}
    plugin, driver = scripted_plugin(secrets={"pw": secret})
    await plugin.on_load(plugin_context(tmp_path))

    async def run(name, args=None, **kwargs):
        context = tool_context(plugin, tmp_path, **kwargs)
        return await call(plugin, name, args or {}, context)

    yield plugin, driver, run
    await plugin.on_unload()
    assert driver.alive() == []


def meta_of(result) -> dict:
    return result.metadata["session_metadata"]["browser"]


def calls_of(driver, name) -> list[dict]:
    return [given for made, given in driver.browser.page.calls if made == name]


def test_each_call_returns_a_fresh_schema():
    tool = get_builtin_tool(ACT)
    tool.get_parameters_schema()["properties"]["actions"]["items"].clear()
    items = tool.get_parameters_schema()["properties"]["actions"]["items"]
    assert "kind" in items["properties"]


def test_the_sandbox_is_told_which_arguments_are_files_and_addresses():
    assert get_builtin_tool(ACT).path_arguments == {"files": "read"}
    assert get_builtin_tool(SCREENSHOT).path_arguments == {"path": "write"}
    assert set(get_builtin_tool(NAVIGATE).url_arguments) == {"url", "content"}
    assert get_builtin_tool(TABS).url_arguments == ("url",)
    assert all(get_builtin_tool(name).network_access for name in TOOLS)


@pytest.mark.parametrize("name", TOOLS)
async def test_without_the_plugin_every_tool_says_so(name, tmp_path):
    context = ToolContext(agent_name="a", session=None, working_dir=tmp_path)
    for given in (context, None):
        assert (await get_builtin_tool(name).execute({}, given)).error == NO_PLUGIN


SLOW_SECRET = {"kind": "type", "ref": "e3", "secret": "pw", "slowly": True}


@pytest.mark.parametrize(
    ("name", "args", "message"),
    [
        *[(name, {"tab_id": "t1"}, "unknown argument 'tab_id'") for name in TOOLS],
        (NAVIGATE, {}, "url is required for action goto; give a url, or set action"),
        (NAVIGATE, {"action": "sideways"}, "back, forward, reload; got 'sideways'"),
        (NAVIGATE, {"url": 5}, "url must be a string"),
        (NAVIGATE, {"url": "gopher://shop.test/"}, "only http and https"),
        (SNAPSHOT, {"boxes": "maybe"}, "boxes must be true or false"),
        (SNAPSHOT, {"depth": "-1"}, "depth must be a whole number"),
        (SNAPSHOT, {"depth": True}, "depth must be a whole number"),
        (ACT, {}, "actions is required"),
        (ACT, {"actions": "[]"}, "actions is empty"),
        (ACT, {"actions": [{"kind": "fly"}]}, "unknown kind 'fly'"),
        (ACT, {"actions": [SLOW_SECRET]}, "set slowly to false or remove it"),
        (TABS, {"action": "jump"}, "action must be one of"),
        (TABS, {"action": "select"}, "select needs tab, a tab id such as t2"),
        (TABS, {"url": "http://a.test/"}, 'url applies to action new; set url to ""'),
        (TABS, {"action": "list", "tab": "t1"}, "tab applies to action select or"),
        (EVAL, {}, "expression is required"),
    ],
)
async def test_a_wrong_call_starts_no_browser(env, name, args, message):
    _, driver, run = env
    assert message in (await run(name, args)).error
    assert driver.plans == []


async def test_an_unexpected_failure_shows_no_exception_text(env):
    plugin, _, run = env

    async def boom(*args, **kwargs):
        raise RuntimeError("SECRET-INTERNAL details")

    plugin.session.snapshot = boom
    result = await run(SNAPSHOT)
    assert "RuntimeError" in result.error and "SECRET-INTERNAL" not in result.error


@pytest.mark.parametrize(
    ("given", "files"),
    [
        (["a.txt", " b.txt "], ["a.txt", "b.txt"]),
        ('["a.txt"]', ["a.txt"]),
        ("a.txt\nb.txt\n", ["a.txt", "b.txt"]),
        (None, []),
        ("", []),
        ("[not json", None),
        ([1], None),
    ],
)
def test_the_shapes_of_a_list_of_files(given, files):
    if files is None:
        with pytest.raises(ValueError):
            files_list(given)
    else:
        assert files_list(given) == files


@pytest.mark.parametrize("argument", ["url", "content"])
async def test_opening_a_page(env, argument):
    _, _, run = env
    url = "http://shop.test/next"
    result = await run(NAVIGATE, {argument: url})
    assert result.output.startswith(f"[t1] {url}\n<page_content")
    said = {"tool": NAVIGATE, "ok": True, "tab": "t1", "url": url}
    assert said.items() <= meta_of(result).items()
    assert "no later page" in (await run(NAVIGATE, {"action": "forward"})).error


async def test_looking_at_a_page(env):
    _, driver, run = env
    args = {"interactive": "true", "depth": "2", "tab": "t1", "boxes": "true"}
    result = await run(SNAPSHOT, args)
    assert 'button "Buy" [ref=e2]' in result.output
    assert 'heading "Shop"' not in result.output
    assert calls_of(driver, "snapshot")[-1]["boxes"] is True
    gone = await run(SNAPSHOT, {"ref": "e99"})
    assert "ref e99 is not on the page now" in gone.error
    assert "t9" in (await run(SNAPSHOT, {"tab": "t9"})).error


@pytest.mark.parametrize("shape", ["list", "json", "body"])
async def test_a_list_of_actions_stops_at_the_first_that_fails(env, shape):
    _, driver, run = env
    await run(SNAPSHOT)
    actions = [CLICK, {"kind": "click", "ref": "e9"}, CLICK]
    args = {
        "list": {"actions": actions},
        "json": {"actions": json.dumps(actions)},
        "body": {"content": json.dumps(actions)},
    }[shape]
    result = await run(ACT, args)
    assert not result.success and "action" in result.error
    assert "1. click e2: done" in result.output
    assert "2. click e9: failed" in result.output
    done, failed, *_ = meta_of(result)["actions"]
    assert done == {"index": 0, "kind": "click", "ref": "e2", "status": "done"}
    assert failed["status"] == "failed" and meta_of(result)["ok"] is False
    assert len(calls_of(driver, "click")) == 1


async def test_files_to_upload_are_real_and_inside_the_folder(env, tmp_path):
    _, driver, run = env
    outside = tmp_path.parent / "outside_upload.txt"
    outside.write_text("x")
    guard = PathBoundaryGuard(tmp_path, mode="block")
    result = await run(ACT, {**UPLOAD, "files": [str(outside)]}, guard=guard)
    assert "outside the working directory" in result.error and driver.plans == []
    (tmp_path / "cv.pdf").write_bytes(b"%PDF")
    await run(SNAPSHOT)
    result = await run(ACT, {**UPLOAD, "files": "cv.pdf"})
    assert result.success, result.error
    (upload,) = calls_of(driver, "set_input_files")
    assert upload["files"] == [str((tmp_path / "cv.pdf").resolve())]
    result = await run(ACT, {**UPLOAD, "files": ["missing.pdf"]})
    assert "missing.pdf" in result.error and "not a file" in result.error


async def test_a_dialog_waits_for_its_answer(env):
    _, driver, run = env
    await run(SNAPSHOT)
    page = driver.browser.page

    async def click(**_):
        page.open_dialog(ScriptedDialog("confirm", "Sure?"))
        await page.browser.hung()

    page.handlers["click"] = click
    result = await run(ACT, {"actions": [CLICK]})
    assert "dialog pending" in result.output
    assert meta_of(result)["dialog"] == "confirm"
    answer = await run(ACT, {"actions": [{"kind": "dialog"}]})
    assert "1. dialog accept: done" in answer.output


async def test_a_screenshot_is_a_picture_with_words(env, tmp_path):
    _, driver, run = env
    result = await run(SCREENSHOT)
    text, image = result.output
    assert text.text.startswith("[t1] http://shop.test/")
    assert "1280x800 CSS px" in text.text and "pass a path to save it" in text.text
    assert base64.b64decode(image.url.split(",", 1)[1]) == png_bytes(1280, 800)
    policy = resolve_media_policy(get_builtin_tool(SCREENSHOT), result.metadata)
    assert policy.inline_fallback and policy.persist
    assert meta_of(result)["mime_type"] == "image/png"

    saved = tmp_path / "shots" / "page.png"
    result = await run(SCREENSHOT, {"path": "shots/page.png", "full_page": "true"})
    assert saved.read_bytes() == png_bytes(1280, 800)
    assert str(saved.resolve()) in result.output[0].text
    assert "pass a path" not in result.output[0].text
    assert meta_of(result)["saved_to"] == str(saved.resolve())
    guard = PathBoundaryGuard(tmp_path, mode="block")
    outside = {"path": str(tmp_path.parent / "x.png")}
    refused = await run(SCREENSHOT, outside, guard=guard)
    assert "outside the working directory" in refused.error
    assert not (tmp_path.parent / "x.png").exists()

    await run(SNAPSHOT)
    await run(SCREENSHOT, {"ref": "e2", "full_page": True})
    shots = [
        (s["ref"], bool(s["full_page"]), s["max_height"])
        for s in calls_of(driver, "screenshot")
    ]
    assert [shot[:2] for shot in shots[:2]] == [(None, False), (None, True)]
    assert shots[1][2] == 8000 and shots[-1][:2] == ("e2", False)

    page = driver.browser.page
    page.snapshot_text = page.snapshot_text.replace('"Buy"', '"Sell"')
    result = await run(SCREENSHOT, {"ref": "e2"})
    assert not result.success and "points at a different element" in result.output


async def test_the_tabs_of_a_browser(env):
    _, driver, run = env
    result = await run(TABS)
    assert "No browser is running" in result.output and driver.plans == []
    await run(SNAPSHOT)
    result = await run(TABS, {"action": "new", "url": "http://b.test/"})
    assert meta_of(result)["tab"] == "t2"
    result = await run(TABS, {"action": "select", "tab": "t1"})
    assert meta_of(result)["active"] == "t1"
    result = await run(TABS, {"action": "close", "tab": "t2"})
    assert [t["tab"] for t in meta_of(result)["tabs"]] == ["t1"]
    result = await run(TABS, {"content": "close_browser"})
    assert meta_of(result)["closed"] is True and driver.alive() == []


async def test_a_script_on_the_page(env):
    _, driver, run = env
    await run(SNAPSHOT)
    page = driver.browser.page
    page.eval_value = {"count": 3}
    result = await run(EVAL, {"content": "el => el.id", "ref": "e2"})
    assert '{"count": 3}' in result.output
    assert result.output.index("<page_content") < result.output.index("count")
    (evaluated,) = calls_of(driver, "evaluate")
    assert (evaluated["expression"], evaluated["ref"]) == ("el => el.id", "e2")
    page.raises["evaluate"] = DriverError("it threw", detail="ReferenceError: x")
    result = await run(EVAL, {"expression": "x"})
    assert not result.success and "ReferenceError: x" in result.output

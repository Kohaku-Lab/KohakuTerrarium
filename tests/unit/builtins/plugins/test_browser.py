"""When the ``browser`` plugin has a browser, and what a sandbox keeps from it.

The browser is the scripted driver; the plugin manager, the sandbox and the
proxy are the real ones. ``tests/integration/screen/test_browser.py`` browses a site
with a real Chromium.
"""

import asyncio
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

import kohakuterrarium as kt
from kohakuterrarium.browser.driver import profiles as profiles_module
from kohakuterrarium.browser.driver.launch import Candidate
from kohakuterrarium.browser.errors import BrowserClosedError, NavigationBlockedError
from kohakuterrarium.browser.network import proxy as proxy_module
from kohakuterrarium.builtins.plugins.browser.plugin import (
    DOWNLOADS_DIR,
    PROMPT,
    BrowserPlugin,
)
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.core.agent.tools.enablement import switch_tool
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.channels.channels import TERRARIUM_ENGINE_KEY
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.browser.driver import ScriptedDownload
from tests.helpers.browser.plugin import plugin_context, scripted_plugin

CALLS = {
    "browser_navigate": {"url": "http://shop.test/"},
    "browser_snapshot": {},
    "browser_act": {"actions": [{"kind": "click", "ref": "e2"}]},
    "browser_screenshot": {},
    "browser_tabs": {"action": "list"},
    "browser_eval": {"expression": "1"},
}
BUNDLED = (Candidate("bundled chromium"),)
REJUDGE_S = 0.1


class Room:
    """A browser plugin, beside a sandbox when one is given, in a real manager."""

    def __init__(self, tmp_path, sandbox=None, **options):
        self.work = tmp_path
        self.plugin, self.driver = scripted_plugin(**options)
        self.manager = PluginManager()
        self.sandbox = None if sandbox is None else SandboxPlugin(options=sandbox)
        if self.sandbox is not None:
            self.manager.register(self.sandbox)
        self.manager.register(self.plugin)
        self.loaded_with = plugin_context(tmp_path, self.manager)
        self.starts: list[int] = []
        launch = self.driver.launch

        async def counted(plan, sink):
            self.starts.append(len(self.driver.alive()))
            return await launch(plan, sink)

        self.driver.launch = counted

    async def use(self, name="browser_snapshot", args=None, *, fenced=False):
        """One tool call as the executor runs it, in a restricted engine if ``fenced``."""
        engine = SimpleNamespace(host_resources=not fenced)
        context = ToolContext(
            agent_name="browser_test",
            session=None,
            working_dir=self.work,
            environment={TERRARIUM_ENGINE_KEY: engine},
        )
        context.runtime_services.update(self.manager.collect_runtime_services(context))
        tools = {tool.tool_name: tool for tool in self.plugin.contribute_tools()}
        guarded = self.manager.wrap_method(
            "pre_tool_execute",
            "post_tool_execute",
            tools[name].execute,
            input_kwarg="args",
            extra_kwargs={
                "tool_name": name,
                "tool": tools[name],
                "job_id": "job",
                "context": context,
            },
        )
        return await guarded(dict(CALLS[name] if args is None else args), context)

    async def ready(self):
        assert (await self.use()).success
        return self.driver.browser

    async def reload(self):
        """Switch the plugin off and on again."""
        assert self.manager.disable("browser") and self.manager.enable("browser")
        await self.manager.load_pending()

    async def ask_proxy(self, request: str, host="127.0.0.1", port=None):
        """Send ``request`` for ``host`` through the browser's proxy; its streams."""
        streams = await asyncio.open_connection(
            "127.0.0.1", self.plugin.session._stack.proxy.port
        )
        target = f"{host}:{port}" if port else host
        streams[1].write(f"{request} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
        await streams[1].drain()
        return streams

    async def blocks(self, host) -> bool:
        """Whether the sandbox keeps a page from ``host``."""
        proxy = self.plugin.session._stack.proxy
        before = len(proxy.recent())
        reader, writer = await self.ask_proxy(f"GET http://{host}/", host)
        await asyncio.wait_for(reader.read(), 5)
        writer.close()
        return any(
            one.host == host and one.blocked and one.code == "external"
            for one in proxy.recent()[before:]
        )

    async def connect(self, port, host="127.0.0.1"):
        """The answer to a ``CONNECT`` and its open streams, if it was let through."""
        reader, writer = await self.ask_proxy(f"CONNECT {host}:{port}", host, port)
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        if head.startswith(b"HTTP/1.1 200"):
            return b"", (reader, writer)
        writer.write_eof()
        head += await asyncio.wait_for(reader.read(), 5)
        writer.close()
        assert head.startswith(b"HTTP/1.1 403"), head
        return head, None


@pytest.fixture
async def room(tmp_path):
    """``await room(sandbox=…, **options)``; every browser is gone at the end."""
    made: list[Room] = []

    async def make(**given):
        made.append(one := Room(tmp_path, **given))
        await one.manager.load_all(one.loaded_with)
        return one

    yield make
    for one in made:
        await one.manager.unload_all()
        assert one.driver.alive() == []


@pytest.fixture
async def echo():
    """The port of a server on this machine that sends back what it gets."""

    async def answer(reader, writer):
        while data := await reader.read(1024):
            writer.write(data)
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()


async def works(streams) -> bool:
    """Whether a tunnel still carries bytes; ``False`` once it is closed."""
    reader, writer = streams
    try:
        writer.write(b"ping")
        await writer.drain()
        return await asyncio.wait_for(reader.readexactly(4), 5) == b"ping"
    except (ConnectionError, asyncio.IncompleteReadError):
        return False


async def is_cut(streams) -> None:
    assert await asyncio.wait_for(streams[0].read(), 10) == b""
    streams[1].close()


def hang(browser, survives=False) -> None:
    """Let each stage of closing ``browser`` run into its timeout."""
    browser.hang_stages = {"context", "browser", "playwright"}
    browser.survives_kill = survives


def test_a_plugin_that_is_only_made_loads_no_playwright():
    script = (
        "import sys\n"
        "from kohakuterrarium.builtins.plugins.browser.plugin import BrowserPlugin\n"
        "BrowserPlugin()\n"
        "print([m for m in sys.modules if m.split('.')[0] == 'playwright'])\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "[]"


@pytest.mark.parametrize(
    ("options", "said"),
    [
        ({"headless": "yes"}, "headless"),
        ({"bogus": 1}, "unknown browser option"),
        ({"secrets": {"pw": "literal-password"}}, "origins"),
        ({"secrets": {"pw": {"env": "PW", "origins": []}}}, "origins"),
    ],
)
def test_options_that_make_no_sense_are_refused(options, said):
    with pytest.raises(ConfigError, match=said):
        BrowserPlugin(options=options)


def test_options_come_back_as_an_editor_can_send_them():
    given = {"pw": {"env": "SHOP_PW", "origins": ["https://Shop.example/"]}}
    plugin = BrowserPlugin(secrets=given, channel="")
    shown = json.loads(json.dumps(plugin.get_options()))
    assert shown["secrets"]["pw"]["origins"] == ["https://shop.example"]
    assert shown["channel"] is None and shown["viewport"] == "1280x800"
    assert set(shown) == set(plugin.option_schema())
    assert plugin.set_options(shown) == shown


async def test_a_change_of_options_gives_the_next_call_a_new_browser(room):
    one = await room()
    old, before = await one.ready(), one.plugin.get_options()
    session = one.plugin.session
    for bad in ({"viewport": "huge"}, {"nav_timeout_s": "slow"}, {"no_such": 1}):
        with pytest.raises((ConfigError, PluginOptionError)):
            one.plugin.set_options(bad)
    assert one.plugin.get_options() == before and one.plugin.session is session
    hang(old)
    one.plugin.set_options({"viewport": "800x600"})
    await one.ready()
    assert one.driver.plans[1].viewport == (800, 600)
    assert one.starts == [0, 0], "two browsers at one time"


@pytest.mark.parametrize("ends", [["agent_stop", "unload"], ["unload", "agent_stop"]])
async def test_it_starts_at_the_first_call_and_never_after_the_end(
    room, tmp_path, ends
):
    one = await room()
    plugin = one.plugin
    assert one.driver.plans == [] and not plugin.keeps_awake()
    assert plugin.get_prompt_content(one.loaded_with) == PROMPT
    await one.ready()
    assert plugin.keeps_awake()
    for end in ends:
        await getattr(plugin, f"on_{end}")()
        assert one.driver.alive() == []
        for name in CALLS:
            assert (await one.use(name)).error
        assert len(one.driver.plans) == 1
    assert plugin.get_prompt_content(one.loaded_with) is None
    await plugin.on_load(one.loaded_with)
    await one.ready()
    assert len(one.driver.plans) == 2


async def test_switched_off_it_has_no_browser_and_gives_none(room):
    one = await room()
    await one.ready()
    kept = one.plugin.runtime_services(None)["browser"]
    context = SimpleNamespace(environment={}, runtime_services={})
    assert one.manager.disable("browser")
    one.plugin.set_options({"viewport": "800x600"})
    assert one.plugin.session is None
    with pytest.raises(BrowserClosedError):
        await kept.prepare(context)
    assert one.driver.alive() == [] and len(one.driver.plans) == 1
    assert one.manager.enable("browser")
    await one.ready()
    assert await kept.prepare(context) is one.plugin.session
    assert one.driver.plans[1].viewport == (800, 600)


async def test_a_switch_that_failed_keeps_the_browser(room):
    one = await room()
    await one.ready()
    agent = one.loaded_with.host_agent

    def refuse():
        raise RuntimeError("inventory refresh failed")

    agent.refresh_plugin_tools = refuse
    with pytest.raises(RuntimeError, match="inventory refresh failed"):
        one.manager.disable("browser")
    agent.refresh_plugin_tools = lambda: None
    assert one.manager.is_enabled("browser")
    await one.ready()
    assert len(one.driver.plans) == 1


@pytest.mark.parametrize("change", ["options", "switch"])
async def test_a_profile_is_never_opened_twice(room, tmp_path, monkeypatch, change):
    monkeypatch.setattr(profiles_module, "RELEASE_WAIT_S", 0.05)
    one = await room(profile_dir=str(tmp_path / "profile"))
    old = await one.ready()
    hang(old, survives=True)
    if change == "options":
        one.plugin.set_options({"viewport": "800x600"})
    else:
        await one.reload()
    refused = await one.use()
    assert "could not be confirmed" in refused.error and old.killed
    assert len(one.driver.plans) == 1
    old.alive = False
    await one.ready()


async def test_a_throwaway_profile_does_not_wait_for_a_browser_that_will_not_die(room):
    one = await room()
    old = await one.ready()
    hang(old, survives=True)
    one.plugin.set_options({"viewport": "800x600"})
    await one.ready()
    assert old.killed and one.starts == [0, 1]
    old.alive = False


async def test_a_change_from_outside_the_loop_closes_the_old_browser_later(
    room, monkeypatch
):
    def no_loop():
        raise RuntimeError("no running event loop")

    one = await room()
    old = await one.ready()
    for change in (
        lambda: one.plugin.set_options({"viewport": "800x600"}),
        one.plugin.on_disable,
    ):
        with monkeypatch.context() as patch:
            patch.setattr(asyncio, "get_running_loop", no_loop)
            change()
        assert old.alive
        old = await one.ready()
        assert one.driver.alive() == [old]
    assert one.starts == [0, 0, 0]


async def test_a_restricted_engine_gets_a_plain_bundled_browser_only(
    room, tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_T_SERVER_TOKEN", "server-side-token")
    pw = {"env": "KT_T_SERVER_TOKEN", "origins": ["http://shop.test"]}
    asked = {"headless": False, "profile_dir": str(tmp_path / "p"), "channel": "chrome"}
    one = await room(**asked, secrets={"pw": pw})
    typing = {"actions": [{"kind": "type", "ref": "e3", "secret": "pw"}]}
    for name, args in (("browser_snapshot", {}), ("browser_act", typing)):
        error = (await one.use(name, args, fenced=True)).error
        for option in (*asked, "secrets"):
            assert option in error
        assert "allow_private" not in error and "server-side-token" not in error
    assert one.driver.plans == []
    await one.ready()
    assert one.driver.plans[0].headless is False


async def test_a_restriction_that_comes_later_holds_at_the_next_call(room):
    one = await room(allow_loopback=True)
    local = {"url": "http://127.0.0.1:5173/"}
    assert (await one.use("browser_navigate", local)).success
    first = one.driver.browser
    assert len(one.driver.plans[0].candidates) == 3, "those of the system too"
    refused = await one.use("browser_navigate", local, fenced=True)
    assert "loopback" in refused.error
    for _ in range(2):
        assert (await one.use(fenced=True)).success
    assert not first.alive and one.driver.plans[1].candidates == BUNDLED
    assert (await one.use("browser_navigate", local)).success
    assert len(one.driver.plans) == 2


async def test_no_network_no_browser(room):
    one = await room(sandbox={"network": "deny"})
    for name in CALLS:
        with pytest.raises(PluginBlockError, match="network"):
            await one.use(name)
    assert one.driver.plans == []


async def test_the_rules_for_hosts_reach_every_request_of_a_page(room):
    one = await room(sandbox={"network_allowlist": ["shop.test"]})
    await one.ready()
    assert await one.blocks("evil.test") and not await one.blocks("shop.test")
    one.sandbox.set_options({"network_allowlist": ["evil.test"]})
    assert await one.blocks("shop.test") and not await one.blocks("evil.test")
    one.manager.disable("sandbox")
    await one.ready()
    assert not await one.blocks("shop.test")
    one.manager.enable("sandbox")
    assert await one.blocks("shop.test"), "the next request, not the next call"


async def test_an_address_two_programs_read_differently_opens_nothing(room):
    url = "https://evil.test\\@ok.test/"
    one = await room(sandbox={"network_allowlist": ["ok.test"]})
    for name, args in (
        ("browser_navigate", {"url": url}),
        ("browser_tabs", {"action": "new", "url": url}),
    ):
        with pytest.raises(PluginBlockError, match="unparseable URL"):
            await one.use(name, args)
    assert one.driver.plans == []
    page = (await one.ready()).page
    with pytest.raises(NavigationBlockedError, match="embedded credentials"):
        await one.plugin.session.navigate(url)
    assert not [call for call in page.calls if call[0] == "goto"]


@pytest.mark.parametrize(
    ("start", "change", "said"),
    [
        ({}, {"network": "deny"}, b"external"),
        ({}, {"os_enforce": "require"}, b"os_enforce=require"),
        ({}, {"network_allowlist": ["shop.test"]}, b"not allowlisted"),
        ("off", {"network_allowlist": ["shop.test"]}, b"not allowlisted"),
    ],
)
async def test_a_stricter_rule_cuts_what_is_open(
    room, echo, monkeypatch, start, change, said
):
    monkeypatch.setattr(proxy_module, "REJUDGE_INTERVAL_S", REJUDGE_S)
    one = await room(sandbox=change if start == "off" else {}, allow_loopback=True)
    if start == "off":
        one.manager.disable("sandbox")
    await one.ready()
    _, tunnel = await one.connect(echo)
    assert await works(tunnel)
    if start == "off":
        one.manager.enable("sandbox")
    else:
        one.sandbox.set_options(change)
    head, _ = await one.connect(echo)
    assert said in head
    await is_cut(tunnel)
    assert one.plugin.session.state == "ready", "the browser itself stays"


async def test_a_call_judges_what_is_open_without_waiting(room, echo, monkeypatch):
    monkeypatch.setattr(proxy_module, "REJUDGE_INTERVAL_S", 60.0)
    one = await room(sandbox={}, allow_loopback=True)
    await one.ready()
    _, tunnel = await one.connect(echo)
    assert await works(tunnel)
    one.sandbox.set_options({"network_allowlist": ["shop.test"]})
    await one.ready()
    await is_cut(tunnel)


async def test_what_is_still_allowed_stays_open(room, echo, monkeypatch):
    monkeypatch.setattr(proxy_module, "REJUDGE_INTERVAL_S", 0.01)
    one = await room(
        sandbox={"network": "deny"}, allow_loopback=True, block_hosts=["blocked.test"]
    )
    one.manager.disable("sandbox")
    await one.ready()
    _, tunnel = await one.connect(echo)
    # Without a sandbox the browser keeps its own rules.
    head, _ = await one.connect(echo, host="blocked.test")
    assert b"blocked_host" in head
    one.sandbox.set_options({"network": "allow", "network_allowlist": ["127.0.0.1"]})
    one.manager.enable("sandbox")
    await asyncio.sleep(0.05)
    assert await works(tunnel)
    tunnel[1].close()


async def test_a_browser_that_must_be_confined_does_not_run(room):
    one = await room(sandbox={})
    await one.ready()
    one.sandbox.set_options({"os_enforce": "require"})
    assert "os_enforce" in (await one.use()).error
    assert one.driver.alive() == []
    assert "os_enforce" in (await one.use("browser_navigate")).error
    assert len(one.driver.plans) == 1


async def test_file_arguments_are_paths_for_the_sandbox(room, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    one = await room(sandbox={"fs_write": "deny"})
    one.work = work
    filled = {"ref": "", "full_page": False, "tab": ""}
    for path in ("", "  "):
        shot = await one.use("browser_screenshot", {**filled, "path": path})
        assert shot.error is None, "a blank field names no file"
    with pytest.raises(PluginBlockError, match="shot.png"):
        await one.use("browser_screenshot", {**filled, "path": "shot.png"})

    one.sandbox.set_options({"fs_read": "deny"})
    for files in ("", [], "[]"):
        assert await one.use("browser_act", {**CALLS["browser_act"], "files": files})
    one.sandbox.set_options({"fs_read": "workspace"})
    for files in ('["../outside.txt"]', ["../outside.txt"]):
        with pytest.raises(PluginBlockError, match="outside working directory"):
            await one.use("browser_act", {**CALLS["browser_act"], "files": files})


async def _download(one, name="report.csv"):
    """A click that starts a download; the answer of the call and the download."""
    browser, item = await one.ready(), ScriptedDownload(name, b"1")
    page = browser.page
    page.handlers["click"] = lambda **_: browser.sink.download_started(page, item)
    return (await one.use("browser_act")).output, item


@pytest.mark.parametrize(
    ("sandbox", "refusal"),
    [
        (None, None),
        ({"fs_write": "workspace"}, None),
        ({"fs_write": "deny"}, "fs_write=deny"),
        ({"fs_deny": [DOWNLOADS_DIR]}, "path is denied"),
    ],
)
async def test_a_download_is_a_written_file(room, tmp_path, sandbox, refusal):
    said, item = await _download(await room(sandbox=sandbox))
    saved = tmp_path / DOWNLOADS_DIR / "report.csv"
    if refusal is None:
        assert f"Downloaded: report.csv → {saved}" in said
        assert saved.read_bytes() == b"1"
        return
    assert f"report.csv (refused by the file-write policy: {refusal})" in said
    assert item.cancelled and not saved.parent.exists()


async def test_downloads_go_where_the_agent_works_now(room, tmp_path):
    one = await room()
    now = tmp_path / "first"
    one.loaded_with.host_agent.workspace = SimpleNamespace(get=lambda: str(now))
    await _download(one, "a.csv")
    assert (now / DOWNLOADS_DIR / "a.csv").exists()
    now = tmp_path / "second"
    await _download(one, "b.csv")
    await one.plugin.session.close_browser()
    await _download(one, "c.csv")
    saved = [path.name for path in (now / DOWNLOADS_DIR).iterdir()]
    assert sorted(saved) == ["b.csv", "c.csv"]


class NativeScript(ScriptedLLM):
    """Answers each request with the next native tool call, then with text."""

    def __init__(self, calls: list[tuple[str, dict]]):
        super().__init__(["done"])
        self.pending = list(calls)
        self._calls: list[NativeToolCall] = []

    @property
    def last_tool_calls(self) -> list[NativeToolCall]:
        return self._calls

    async def chat(self, messages, **kwargs):
        self._calls = []
        if self.pending:
            name, args = self.pending.pop(0)
            self.call_count += 1
            call_id = f"call-{self.call_count}"
            self._calls = [NativeToolCall(call_id, name, json.dumps(args))]
            yield ""
            return
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def _agent(tmp_path, llm, tool_format="native"):
    config = AgentConfig(
        name="browser_agent",
        system_prompt="You are a test agent.",
        tool_format=tool_format,
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
    )
    plugin, driver = scripted_plugin()
    agent = await kt.Agent.build(config, llm=llm, plugins=[plugin], pwd=str(tmp_path))
    await agent.start()
    return agent, driver


async def test_the_prompt_speaks_of_the_browser_while_the_model_has_a_tool(tmp_path):
    agent, _ = await _agent(tmp_path, ScriptedLLM(["x"]))

    def seen():
        tools = [name for name in CALLS if agent.is_tool_enabled(name)]
        return PROMPT in agent.get_system_prompt(), len(tools)

    try:
        assert seen() == (True, 6)
        for name in list(CALLS)[1:]:
            switch_tool(agent, name, False)
        assert seen() == (True, 1)
        switch_tool(agent, "browser_navigate", False)
        assert seen() == (False, 0)
        # Off and on again: what the user switched off stays off.
        agent.plugins.disable("browser")
        assert not set(CALLS) & set(agent.registry.list_tools())
        agent.plugins.enable("browser")
        await agent.plugins.load_pending()
        assert seen() == (False, 0)
        switch_tool(agent, "browser_snapshot", True)
        assert seen() == (True, 1)
    finally:
        await agent.stop()


@pytest.mark.parametrize("shape", ["list", "json", "text"])
async def test_actions_in_each_shape_a_model_writes_them(tmp_path, shape):
    actions = [{"kind": "type", "ref": "e3", "text": "Kohaku"}]
    body = json.dumps(actions)
    if shape == "text":
        opens = "[/browser_snapshot][browser_snapshot/]"
        acts = f"[/browser_act]\n{body}\n[browser_act/]"
        llm, tool_format = ScriptedLLM([opens, acts, "done"]), "bracket"
    else:
        value = {"actions": actions if shape == "list" else body}
        llm = NativeScript([("browser_snapshot", {}), ("browser_act", value)])
        tool_format = "native"
    agent, driver = await _agent(tmp_path, llm, tool_format)
    try:
        await agent.run("fill the name")
    finally:
        await agent.stop()
    fills = [call for name, call in driver.browser.page.calls if name == "fill"]
    assert [(one["ref"], one["text"]) for one in fills] == [("e3", "Kohaku")]
    assert "1. type e3: done" in json.dumps(llm.call_log[-1])

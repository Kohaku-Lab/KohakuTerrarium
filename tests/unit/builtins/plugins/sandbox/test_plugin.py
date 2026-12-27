"""What a sandbox refuses: files, hosts and ports, by a tool call and when asked.

A call goes through a real plugin manager, so a hook that fails counts as an
allowed call and never as a refusal.
"""

import json
import os
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace

import anyio
import httpx
import pytest

from kohakuterrarium.builtins.plugins.sandbox import plugin as plugin_mod
from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.builtins.tools.files.edit import EditTool
from kohakuterrarium.builtins.tools.files.glob import GlobTool
from kohakuterrarium.builtins.tools.files.grep import GrepTool
from kohakuterrarium.builtins.tools.files.multi_edit import MultiEditTool
from kohakuterrarium.builtins.tools.files.read import ReadTool
from kohakuterrarium.builtins.tools.files.tree import TreeTool
from kohakuterrarium.builtins.tools.files.write import WriteTool
from kohakuterrarium.builtins.tools.notebook.edit import NotebookEditTool
from kohakuterrarium.builtins.tools.notebook.read import NotebookReadTool
from kohakuterrarium.builtins.tools.web.fetch import WebFetchTool
from kohakuterrarium.builtins.tools.web.page import ways
from kohakuterrarium.builtins.tools.web.page.markdown import PageText
from kohakuterrarium.builtins.tools.web.search import WebSearchTool
from kohakuterrarium.core.agent.workspace import WorkspaceController
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import (
    PluginBlockError,
    PluginContext,
    PluginLockedError,
)
from kohakuterrarium.modules.plugin.manager import manager as manager_mod
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import BaseTool, ToolContext, ToolResult
from kohakuterrarium.modules.tool.function import tool as kt_tool
from kohakuterrarium.utils.policies import SWITCHES

OUTSIDE = "outside working directory"
DENIED = "path is denied"
NO_NETWORK = "network access denied"
NOT_LISTED = "not allowlisted"
UNREADABLE = "unparseable URL"
CONFIG = "~/.kohakuterrarium/credentials.json"
READS = {"fs_read": "workspace"}
LISTED = {"network_allowlist": ["ok.test"]}
CLOSED = {"network": "deny"}


class _Tool(BaseTool):
    """A tool of a package that only says what it touches."""

    description = "does nothing"

    def __init__(self, name="pkg", **declared):
        super().__init__()
        self._name = name
        vars(self).update(declared)

    @property
    def tool_name(self):
        return self._name

    async def _execute(self, args, **_kwargs):
        return ToolResult(output="ran")


UPLOAD = _Tool(path_arguments={"media": "read", "save_to": "write"})
URL = _Tool(url_arguments=("target",))
HOST = _Tool(network_hosts=("api.example.com",))
ELSEWHERE = _Tool(network_access=True)
PLAIN = _Tool()


@kt_tool(url_arguments=["url"])
def fetch_page(url: str) -> str:
    return "ran"


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A workspace, and beside it a folder, a temp root and a cache."""
    for name in ("work/nested", "work/denied[1]", "work/private", "outside", "temp"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "work" / "inside.txt").write_text("inside")
    (tmp_path / "work" / "nested" / "found.txt").write_text("found")
    monkeypatch.setattr(roots, "temp_roots", lambda: [str(tmp_path / "temp")])
    monkeypatch.setattr(roots, "CACHE_ROOTS", (str(tmp_path / "cache"),))
    monkeypatch.setattr(plugin_mod, "host_api_ports", lambda: ())
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    return tmp_path


@pytest.fixture
def logged(monkeypatch):
    """What an auditing sandbox writes into the log."""
    seen: list[str] = []
    monkeypatch.setattr(
        plugin_mod.logger, "warning", lambda msg, *_a, **_k: seen.append(msg)
    )
    return seen


@pytest.fixture
def decide(place, monkeypatch):
    """The refusal of a call, or nothing when it ran."""
    failures = []
    monkeypatch.setattr(
        manager_mod.logger, "warning", lambda msg, *_a, **_k: failures.append(msg)
    )
    context = ToolContext("test", None, place / "work")

    async def call(sandbox, tool, args, instance=True):
        manager = PluginManager()
        manager.register(sandbox)

        async def run(args, **_kwargs):
            return "ran"

        guarded = manager.wrap_method(
            "pre_tool_execute",
            "post_tool_execute",
            run,
            input_kwarg="args",
            extra_kwargs={
                "tool_name": tool.tool_name,
                "tool": tool if instance else None,
            },
        )
        try:
            assert await guarded(args, context=context) == "ran"
        except PluginBlockError as refusal:
            return str(refusal)
        finally:
            assert failures == []
        return ""

    return call


def _placed(value, place):
    """``value`` with ``{base}`` as the folder of the test, also as an address."""
    match value:
        case str():
            uri = place.as_uri()
            return value.replace("{uri}", uri).replace("{base}", str(place))
        case list():
            return [_placed(one, place) for one in value]
        case dict():
            return {key: _placed(one, place) for key, one in value.items()}
    return value


async def _loaded(place, **options):
    sandbox = SandboxPlugin(**_placed(options, place))
    await sandbox.on_load(PluginContext(working_dir=place / "work"))
    return sandbox


GLOBS = [
    (READS, {"path": "{base}/outside", "pattern": "*.txt"}, OUTSIDE),
    (READS, {"path": "{uri}/outside", "pattern": "*.txt"}, OUTSIDE),
    ({"fs_read": "deny"}, {"pattern": "*.txt"}, "fs_read=deny"),
    ({"fs_read": "deny"}, {"path": ".", "pattern": "*.txt"}, "fs_read=deny"),
    (READS, {"path": "{base}/work/nested", "pattern": "../*.txt"}, ""),
    (READS, {"pattern": "../outside/*.txt"}, OUTSIDE),
    (READS, {"pattern": "*/../../*.txt"}, "traversal"),
    (READS, {"pattern": "**/../*.txt"}, "traversal"),
    (READS, {"pattern": "{nested,../outside}/*.txt"}, OUTSIDE),
    (READS, {"pattern": "{nested,/tmp}/*.txt"}, "relative"),
    (READS, {"pattern": "/tmp/*.txt"}, OUTSIDE),
    # A drive is a place on Windows only.
    (
        READS,
        {"pattern": "C:/outside/*.txt"},
        OUTSIDE if os.name == "nt" else "relative",
    ),
    (READS, {"pattern": "C:*.txt"}, "relative"),
    (READS, {"pattern": "\\\\server/share/*.txt"}, OUTSIDE),
    # A bracket in the name of a folder is no wildcard.
    (
        {"fs_deny": ["{base}/work/denied[1]"]},
        {"path": "denied[1]", "pattern": "*"},
        DENIED,
    ),
]
SOCKETS = {"fs_deny": ["{base}/outside"], "fs_write_allow": ["{base}/outside/s"]}
READING = [
    ({}, UPLOAD, {"media": CONFIG}, DENIED),
    (READS, UPLOAD, {"media": "../outside/x.txt"}, OUTSIDE),
    (READS, UPLOAD, {"media": ["inside.txt", "{base}/outside/x"]}, OUTSIDE),
    (READS, UPLOAD, {"media": "inside.txt"}, ""),
    ({"fs_deny": ["private"]}, UPLOAD, {"media": "private/x.png"}, DENIED),
    ({"fs_read": "deny"}, PLAIN, {"media": "{base}/outside/x"}, ""),
    # Commands write their temporary files there; reading is another matter.
    (READS, ReadTool(), {"path": "{base}/temp/x"}, OUTSIDE),
]
WRITING = [
    ({"fs_write": "deny"}, "inside.txt", "fs_write=deny"),
    ({"fs_write": "deny"}, "{base}/outside/x", "fs_write=deny"),
    ({}, "{base}/outside/x", OUTSIDE),
    ({}, "../outside/x", OUTSIDE),
    ({}, "{base}/work/sub/new.txt", ""),
    ({}, "sub/new.txt", ""),
    ({}, "{base}/temp/x", ""),
    ({}, "{base}/cache/pip/wheel", ""),
    ({"fs_deny": ["{base}/cache/secret"]}, "{base}/cache/secret/token", DENIED),
    ({"fs_write": "broad", "fs_deny": ["{base}/outside"]}, "{base}/outside/x", DENIED),
    ({"fs_write": "broad", "fs_deny": ["{base}/outside"]}, "{base}/free.txt", ""),
    (SOCKETS, "{base}/outside/s/mux", ""),
    (SOCKETS, "{base}/outside/x", DENIED),
    ({"backend": "off", "fs_write": "deny"}, "inside.txt", ""),
]


@pytest.mark.parametrize(
    ("options", "tool", "args", "refusal"),
    [*[(options, GlobTool(), *rest) for options, *rest in GLOBS], *READING],
)
async def test_reading(place, decide, options, tool, args, refusal):
    sandbox = SandboxPlugin(**_placed(options, place))
    said = await decide(sandbox, tool, _placed(args, place))
    assert refusal in said and bool(said) is bool(refusal)


@pytest.mark.parametrize(("options", "path", "refusal"), WRITING)
async def test_writing_by_a_tool_and_by_whoever_asks(
    place, decide, options, path, refusal
):
    """A browser that saves a file asks the service; both hear the same."""
    sandbox, path = await _loaded(place, **options), _placed(path, place)
    policy = sandbox.runtime_services(None).get("write_policy")
    asked = policy.check(path) or "" if policy else ""
    for tool, name in ((WriteTool(), "path"), (UPLOAD, "save_to")):
        for said in (asked, await decide(sandbox, tool, {name: path})):
            assert refusal in said and bool(said) is bool(refusal)


@pytest.mark.parametrize("tool", [ReadTool, WriteTool])
async def test_a_path_is_judged_as_the_tool_opens_it(place, decide, tool):
    """A bracket is written as itself in a path and in other signs in an address."""
    secret = place / "outside" / "[a]" / "secret.txt"
    sandbox = await _loaded(place, fs_deny=["{base}/outside"])
    for path in (secret.as_uri(), "../outside/[a]/secret.txt"):
        assert DENIED in await decide(sandbox, tool(), {"path": path})


@pytest.mark.parametrize("form", ["nested", "a[1]", "$KT_UP", "{base}", "{uri}"])
async def test_an_allowed_search_looks_where_the_sandbox_looked(
    place, decide, monkeypatch, form
):
    monkeypatch.setenv("KT_UP", "..")
    folder = place / "work" / (form if "{" not in form else "nested")
    folder.mkdir(exist_ok=True)
    (folder / "found.txt").write_text("found")
    path = _placed(form + "/work/nested" * ("{" in form), place)
    args = {"path": path, "pattern": "*.txt", "gitignore": False}
    assert await decide(SandboxPlugin(**READS), GlobTool(), args) == ""
    context = ToolContext("test", None, place / "work")
    assert "found.txt" in (await GlobTool().execute(args, context=context)).output


async def test_a_link_out_of_the_workspace_is_followed(place, decide):
    link = place / "work" / "link"
    try:
        link.symlink_to(place / "outside", target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks unavailable on this host")
    sandbox = SandboxPlugin(**READS)
    for tool in (GlobTool(), ReadTool()):
        assert OUTSIDE in await decide(sandbox, tool, {"path": str(link)})


@pytest.mark.parametrize(
    "tool",
    [
        *(ReadTool, WriteTool, EditTool, MultiEditTool, GrepTool, TreeTool),
        *(NotebookReadTool, NotebookEditTool),
    ],
)
async def test_every_file_tool_is_held(place, decide, tool):
    sandbox = SandboxPlugin(fs_read="workspace")
    args = {"path": str(place / "outside" / "x.ipynb")}
    assert OUTSIDE in await decide(sandbox, tool(), args)


async def test_a_disabled_or_moved_workspace_is_seen_by_who_holds_the_service(place):
    work, outside = place / "work", place / "outside"
    agent = SimpleNamespace(executor=SimpleNamespace(_working_dir=work))
    agent.workspace = WorkspaceController(agent)
    sandbox = SandboxPlugin()
    await sandbox.on_load(PluginContext(working_dir=work, _host_agent=agent))
    policy = sandbox.runtime_services(None)["write_policy"]
    assert policy.check(outside / "x") and not policy.check(work / "x")
    agent.executor._working_dir = outside
    assert policy.check(work / "x") and not policy.check(outside / "x")
    sandbox.set_options({"fs_write": "deny"})
    assert policy.check(outside / "x") == "fs_write=deny"
    sandbox.set_options({"enabled": False})
    assert policy.check(outside / "x") is None


HTTPS = "https://ok.test/a"
NETWORK = [
    (CLOSED, URL, {"target": HTTPS}, f"{NO_NETWORK} ({HTTPS})"),
    (CLOSED, HOST, {}, f"{NO_NETWORK} (https://api.example.com/)"),
    (CLOSED, ELSEWHERE, {}, f"{NO_NETWORK} (pkg)"),
    # A tool that means yes and says 1.
    (CLOSED, _Tool(network_access=1), {}, NO_NETWORK),
    (CLOSED, fetch_page, {"url": "x.test"}, NO_NETWORK),
    (CLOSED, URL, {"target": ""}, ""),
    ({**CLOSED, **LISTED}, PLAIN, {"target": "https://evil.test"}, ""),
    (LISTED, HOST, {}, f"host 'api.example.com' {NOT_LISTED}"),
    ({"network_allowlist": ["api.example.com"]}, HOST, {}, ""),
    (LISTED, ELSEWHERE, {}, ""),
    (LISTED, _Tool(url_arguments="target"), {"target": "evil.test"}, NOT_LISTED),
    (LISTED, _Tool(network_hosts="ok.test"), {}, ""),
    (LISTED, _Tool(network_hosts=("[::1",)), {}, UNREADABLE),
    (CLOSED, WebFetchTool(), {"url": HTTPS}, f"web_fetch: {NO_NETWORK} ({HTTPS})"),
    # A login in an address is not repeated.
    (
        CLOSED,
        WebFetchTool(),
        {"url": HTTPS.replace("://", "://kim:tulip@")},
        f"web_fetch: {NO_NETWORK} ({HTTPS})",
    ),
    (CLOSED, WebFetchTool(), {}, ""),
    (CLOSED, WebSearchTool(), {"query": "q"}, f"web_search: {NO_NETWORK}"),
    ({"profile": "PURE"}, WebSearchTool(), {"query": "q"}, NO_NETWORK),
    (LISTED, WebSearchTool(), {"query": "q"}, f"host 'duckduckgo.com' {NOT_LISTED}"),
    ({"network_allowlist": ["duckduckgo.com"]}, WebSearchTool(), {"query": "q"}, ""),
    # Another tool under the name of a built-in one is held like it.
    (CLOSED, _Tool("web_fetch"), {"url": HTTPS}, NO_NETWORK),
    (CLOSED, _Tool("web_search"), {"query": "q"}, NO_NETWORK),
    ({}, URL, {"target": "http://[::1"}, ""),
    ({}, URL, {"target": "  "}, ""),
]
ADDRESSES = [
    ("https://OK.test/a", ""),
    ("HTTPS://ok.test/", ""),
    ("  https://ok.test/  ", ""),
    ("\x00https://ok.test/\n", ""),
    (" ok.test/a\t", ""),
    ("https://o\tk.test/", ""),
    (["ok.test/1", "https://ok.test/2"], ""),
    ("https://ok.test/a\\b?q=c\\d", ""),
    ("https://user@ok.test/", ""),
    ("https://münchen.de/", ""),
    ("https://MÜNCHEN.de/", ""),
    ("https://xn--mnchen-3ya.de/", NOT_LISTED),
    ("https://evil.test/a", f"host 'evil.test' {NOT_LISTED}"),
    (["https://ok.test", "evil.test/x"], f"host 'evil.test' {NOT_LISTED}"),
    (" Https://evil.test/", f"host 'evil.test' {NOT_LISTED}"),
    ("\tevil.test/x", f"host 'evil.test' {NOT_LISTED}"),
    ("https://ok.test@evil.test/", f"host 'evil.test' {NOT_LISTED}"),
    ("https://ok.test:443@evil.test/", f"host 'evil.test' {NOT_LISTED}"),
    ("https://ok.test./", NOT_LISTED),
    # Browsers end the host at a backslash.
    ("https://evil.test\\@ok.test/", UNREADABLE),
    ("evil.test\\@ok.test/x", UNREADABLE),
    ("http://[::1", f"{UNREADABLE} (http://[::1)"),
    ("https://[not-an-ip]/", UNREADABLE),
    (["https://ok.test/", "https://]/"], f"{UNREADABLE} (https://]/)"),
    ([["x"]], UNREADABLE),
]


@pytest.mark.parametrize(
    ("options", "tool", "args", "refusal"),
    [
        *NETWORK,
        *[
            ({"network_allowlist": ["ok.test", "münchen.de"]}, URL, {"target": a}, r)
            for a, r in ADDRESSES
        ],
    ],
)
async def test_reaching_a_host(decide, options, tool, args, refusal):
    said = await decide(SandboxPlugin(**options), tool, args)
    assert refusal in said and bool(said) is bool(refusal)
    assert not said or said.startswith("SandboxViolation[network]: ")


WEB = (WebFetchTool(), {"url": "https://evil.test/x"})


@pytest.mark.parametrize(
    ("options", "tool", "args", "option"),
    [
        ({"network": "deny"}, *WEB, "network"),
        ({"network_allowlist": ["ok.test"]}, *WEB, "network_allowlist"),
        ({"blocked_tools": ["pkg"]}, PLAIN, {}, "blocked_tools"),
        ({"fs_write": "deny"}, UPLOAD, {"save_to": "a.txt"}, "fs_write"),
        ({"fs_deny": ["private"]}, UPLOAD, {"media": "private/a"}, "fs_deny"),
        # What KT itself keeps shut has no switch, and a locked one none in the page.
        ({}, UPLOAD, {"media": CONFIG}, ""),
        ({"network": "deny", "locked": True}, *WEB, ""),
    ],
)
async def test_a_refusal_names_the_option_that_the_user_changes(
    decide, options, tool, args, option
):
    said = await decide(SandboxPlugin(**options), tool, args)
    assert "SandboxViolation" in said
    assert ("tab Settings" in said) is bool(option)
    assert f"(option {option})" in said or not option


def test_a_refusal_calls_an_option_as_the_page_does():
    folder = files("kohakuterrarium.builtins.module_words")
    words = json.loads(folder.joinpath("en.json").read_text("utf-8"))
    for option, called in SWITCHES.items():
        own = f"settings.moduleInfo.plugin.sandbox.{option}.label"
        assert called == (
            words.get(own) or words[f"settings.moduleField.{option}.label"]
        )


async def test_a_call_without_its_tool_is_judged_by_name_and_registry(place, decide):
    registry = Registry()
    registry.register_tool(URL)
    registry.register_tool(_Tool("upload", path_arguments={"media": "read"}))
    host = SimpleNamespace(registry=registry)
    sandbox = SandboxPlugin(**READS, **LISTED)
    calls = [
        (URL, {"target": "evil.test"}, NOT_LISTED),
        (_Tool("upload"), {"media": str(place / "outside" / "x")}, OUTSIDE),
        (_Tool("web_fetch"), {"url": "evil.test/x"}, NOT_LISTED),
        (_Tool("web_search"), {"query": "q"}, NOT_LISTED),
    ]
    await sandbox.on_load(PluginContext(working_dir=place / "work", _host_agent=host))
    for tool, args, refusal in calls:
        assert refusal in await decide(sandbox, tool, args, instance=False)


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("HTTPS://ok.test/", "ok.test"),
        ("Http://ok.test:8443/x", "ok.test"),
        ("ok.test/a", "ok.test"),
        ("https://OK.TEST/", "ok.test"),
        ("https://[::1]/", "::1"),
        ("https://[::1]:8080/", "::1"),
        ("[::1]:8080/x", "::1"),
    ],
)
async def test_web_fetch_connects_to_the_host_the_sandbox_judged(
    decide, monkeypatch, url, host
):
    fetched = []

    async def connect(remote_host, remote_port, **_):
        fetched.append(remote_host)
        raise OSError("nobody answers")

    async def by_browser(url, context):
        fetched.append(httpx.URL(url).host)
        return PageText("page")

    # The last call of KT's own before the system resolves the name and connects.
    monkeypatch.setattr(anyio, "connect_tcp", connect)
    monkeypatch.setattr(ways, "by_browser", by_browser)
    await WebFetchTool().execute({"url": url}, context=None)
    assert fetched == [host, host], "each way asks the same one"
    for listed, refusal in ((host, ""), ("other.test", f"host '{host}'")):
        sandbox = SandboxPlugin(network_allowlist=[listed])
        assert refusal in (said := await decide(sandbox, WebFetchTool(), {"url": url}))
        assert bool(said) is bool(refusal)


@pytest.mark.parametrize(
    ("tool", "args", "told"),
    [
        (
            WebFetchTool(),
            {"url": "https://evil.test/x"},
            [
                f"network]: web_fetch: {NO_NETWORK} (https://evil.test/x)",
                f"network]: web_fetch: host 'evil.test' {NOT_LISTED} (https://evil.test/x)",
            ],
        ),
        (
            # What is named twice is told once.
            _Tool(url_arguments=("url", "url"), network_hosts=("ok.test", "OK.test")),
            {"url": "ok.test"},
            [
                f"network]: pkg: {NO_NETWORK} (https://ok.test/)",
                f"network]: pkg: {NO_NETWORK} (https://ok.test)",
            ],
        ),
        (ELSEWHERE, {}, [f"network]: pkg: {NO_NETWORK} (pkg)"]),
        (
            UPLOAD,
            {"save_to": CONFIG},
            [
                "fs_write]: pkg: path is denied ({config})",
                "fs_write]: pkg: fs_write=deny ({config})",
            ],
        ),
    ],
)
async def test_an_audit_tells_each_violation_and_stops_nothing(
    decide, logged, tool, args, told
):
    sandbox = SandboxPlugin(backend="audit", fs_write="deny", **CLOSED, **LISTED)
    assert await decide(sandbox, tool, args) == ""
    config = str(Path(CONFIG).expanduser())
    told = [f"SandboxViolation[{line}".replace("{config}", config) for line in told]
    assert logged == told
    logged.clear()
    services = sandbox.runtime_services(None)
    assert services["network_policy"].check("evil.test", 80) is None
    assert services["write_policy"].check(CONFIG) is None
    axes = [line.split("]")[0].split("[")[1] for line in logged]
    assert axes == ["network", "fs_write", "fs_write"]


SERVED = "port 8001 is a KohakuTerrarium API server on this machine"


@pytest.mark.parametrize(
    ("options", "host", "port", "refusal"),
    [
        ({}, "anything.test", 443, None),
        (CLOSED, "anything.test", 443, NO_NETWORK),
        ({"profile": "PURE"}, "anything.test", 443, NO_NETWORK),
        (LISTED, "evil.test", 443, f"host 'evil.test' {NOT_LISTED}"),
        (LISTED, "OK.Test", 443, None),
        ({**CLOSED, **LISTED}, "ok.test", 443, NO_NETWORK),
        ({"network_allowlist": ["::1"]}, "[::1]", 443, None),
        ({"network_allowlist": ["::1"]}, "[::2]", 443, f"host '::2' {NOT_LISTED}"),
        ({}, "127.0.0.1", 8001, SERVED),
        ({}, "127.0.0.1", 8002, None),
        ({"host_api": "allow"}, "127.0.0.1", 8001, None),
    ],
)
async def test_whoever_opens_connections_can_ask(
    decide, monkeypatch, options, host, port, refusal
):
    monkeypatch.setattr(plugin_mod, "host_api_ports", lambda: (8001,))
    sandbox = SandboxPlugin(**options)
    policy = sandbox.runtime_services(None)["network_policy"]
    assert policy.check(host, port) == refusal
    said = await decide(sandbox, URL, {"target": f"http://{host}:{port}/x"})
    assert (refusal or "") in said and bool(said) is bool(refusal)


async def test_the_ports_of_local_servers_are_closed(decide, monkeypatch):
    monkeypatch.setattr(plugin_mod, "host_api_ports", lambda: (8001, 443))
    for url, port in (
        ("http://localhost:8001", 8001),
        ("http://192.168.1.20:8001/x", 8001),
        ("https://anything.test/", 443),
        ("http://example.test/", None),
        # An address nobody can read reaches no port.
        ("http://[::1", None),
    ):
        said = await decide(SandboxPlugin(), URL, {"target": url})
        assert (f"port {port} is" in said) is bool(said) is bool(port), url
        assert await decide(SandboxPlugin(backend="off"), URL, {"target": url}) == ""


def test_the_served_ports_reach_the_kernel_profile(place, monkeypatch):
    seen = {}

    def confine(argv, _backend, _profile, _workspace, **given):
        seen.update(given)
        return plugin_mod.ConfinedCommand(argv)

    monkeypatch.setattr(plugin_mod, "host_api_ports", lambda: (8001, 443))
    monkeypatch.setattr(plugin_mod, "confinement_backend", lambda: "seatbelt")
    monkeypatch.setattr(plugin_mod, "confine_command", confine)
    for options, closed in (({}, (8001, 443)), ({"host_api": "allow"}, ())):
        SandboxPlugin(**options)._confine(["/bin/true"], place)
        assert seen["closed_ports"] == closed


def test_who_holds_a_service_sees_each_change_of_the_options():
    sandbox = SandboxPlugin()
    services = sandbox.runtime_services(None)
    policy = services["network_policy"]
    assert services["subprocess_runner"] is sandbox
    assert (policy.mode, policy.requires_os_confinement) == ("allow", False)
    sandbox.set_options({**LISTED, "os_enforce": "require"})
    assert policy.requires_os_confinement
    assert policy.check("evil.test", 80) == f"host 'evil.test' {NOT_LISTED}"
    sandbox.set_options(CLOSED)
    assert (policy.mode, policy.check("ok.test", 80)) == ("deny", NO_NETWORK)
    sandbox.set_options({"enabled": False})
    assert (policy.mode, policy.requires_os_confinement) == ("allow", False)
    assert policy.check("evil.test", 80) is None
    assert sandbox.runtime_services(None) == {}
    sandbox.set_options({"enabled": True})
    assert sandbox.runtime_services(None) == services
    audit = SandboxPlugin(os_enforce="require", backend="audit")
    assert not audit.runtime_services(None)["network_policy"].requires_os_confinement
    assert SandboxPlugin(backend="off").runtime_services(None) == {}


def test_a_locked_sandbox_changes_only_after_a_restart_that_allows_it(monkeypatch):
    monkeypatch.delenv(plugin_mod.UNLOCK_ENV, raising=False)
    sandbox = SandboxPlugin(fs_write="workspace")
    assert not sandbox.refuses_disable() and not sandbox.pins_working_dir()
    sandbox.set_options({"locked": True})
    for change in ({"backend": "off"}, {"locked": False}):
        with pytest.raises(PluginLockedError, match="KT_SANDBOX_ALLOW_UNLOCK"):
            sandbox.set_options(change)
    assert sandbox.refuses_disable() and sandbox.pins_working_dir()
    assert sandbox.options["backend"] == "auto"
    # A resume applies the saved options once more.
    sandbox.set_options({"locked": True, "fs_write": "workspace"})
    assert not SandboxPlugin(locked=True, backend="off").pins_working_dir()
    monkeypatch.setenv(plugin_mod.UNLOCK_ENV, "1")
    assert not sandbox.refuses_disable()
    assert sandbox.set_options({"locked": False})["locked"] is False


def test_a_child_gets_the_options_and_may_only_tighten_them():
    parent = SandboxPlugin(
        fs_write_allow=["~/.ssh/sockets"], locked=True, fs_deny=["~/secret"]
    )
    assert parent.options_for_child({}, "/kid", active=True) == parent.options

    def child(**configured):
        got = SandboxPlugin(fs_write="workspace").options_for_child(
            configured, "/kid", active=True
        )
        return got["fs_write"], got["network"]

    assert child(fs_write="broad", network="deny") == ("workspace", "deny")
    assert child(profile="READ_ONLY")[0] == "deny"
    for off in ({"backend": "off"}, {"enabled": False}):
        assert SandboxPlugin(**off).options_for_child({}, "/kid", active=True) is None


async def test_a_child_may_write_only_where_its_parent_may(place):
    parent, kid = await _loaded(place), place / "work" / "kid"
    allowed = ["cache", str(place / "outside"), "../../outside"]
    got = parent.options_for_child({"fs_write_allow": allowed}, str(kid), active=True)
    assert got["fs_write_allow"] == [str(kid / "cache")]


@pytest.mark.parametrize(
    ("options", "path", "refused"),
    [
        ({}, "{base}/work", False),
        ({}, "{base}/work/sub", False),
        ({}, "{base}", True),
        ({"fs_read": "workspace", "fs_write": "broad"}, "sub", False),
        ({"fs_read": "workspace", "fs_write": "broad"}, "{base}/outside", True),
        ({"fs_write": "broad"}, "{base}", False),
        ({"fs_write": "deny", "fs_read": "broad"}, "{base}", False),
        ({"backend": "audit"}, "{base}", False),
    ],
)
async def test_where_a_child_may_work(place, options, path, refused):
    parent = await _loaded(place, **options)
    said = parent.refuses_child_workspace(_placed(path, place))
    assert (OUTSIDE in (said or "")) is bool(said) is refused


@pytest.mark.parametrize("called", ["search_history", "search_memory"])
@pytest.mark.parametrize("written", ["search_history", "search_memory"])
async def test_a_renamed_tool_is_blocked_under_either_name(decide, called, written):
    sandbox = SandboxPlugin(blocked_tools=[written])
    assert "is blocked" in await decide(sandbox, _Tool(called), {"query": "x"})
    assert await decide(sandbox, PLAIN, {}) == ""


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, (True, True, True, ("closed", "one/.env"))),
        ({"network": "deny"}, (False, True, True, ("closed", "one/.env"))),
        ({"profile": "READ_ONLY"}, (False, True, False, ("closed", "one/.env"))),
        ({"fs_read": "deny"}, (True, False, True, ("closed", "one/.env"))),
        ({"backend": "audit", "network": "deny"}, (True, True, True, ())),
    ],
)
def test_what_a_desk_with_the_folder_may_do(tmp_path, options, expected):
    work = tmp_path / "workspace"
    work.mkdir()
    (work / "closed").mkdir()
    (work / "one").mkdir()
    (work / "one" / ".env").touch()
    policy = SandboxPlugin(fs_deny=["closed", "one/.env", "not-there"], **options)
    policy._context = SimpleNamespace(working_dir=work, host_agent=None)
    limits = policy.limits_for(work)
    found = (limits.network, limits.reads, limits.writes, limits.hidden)
    assert found == expected


@pytest.mark.parametrize("program", ["python", "python.exe", "C:/tools/uv.EXE"])
def test_a_network_program_is_known_with_its_ending(program):
    policy = SandboxPlugin(network="deny")
    with pytest.raises(PluginBlockError, match="network command"):
        policy.confined([program, "server.py"], None)

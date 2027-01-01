"""Integration suite for ``kohakuterrarium.mcp`` — the MCP client layer.

Each test method here drives a *complete* MCP workflow end-to-end the
way the framework's real consumer (``core/agent/mcp.py``) does it:

* ``MCPClientManager`` connects to a **real in-process stdio MCP
  server** — a tiny ``FastMCP`` script written to ``tmp_path`` and
  spawned as a subprocess over the real ``mcp`` SDK stdio transport.
  Faking the transport would hide the ``anyio`` task-binding that the
  cross-task lifecycle (B-mcp-1) is all about, so nothing is faked
  here except the LLM.
* The cross-task reality: ``core/agent_mcp.init_mcp`` calls
  ``manager.connect`` on the agent-build task, while the four meta-tools
  (``mcp_list`` / ``mcp_call`` / ``mcp_connect`` / ``mcp_disconnect``)
  run inside the ``Executor``'s per-tool ``asyncio`` task — a different
  task. The manager's ``_MCPConnection`` owner-task design exists
  precisely so connect-on-one-task / call+disconnect-on-another stays
  clean. The workflow methods exercise that split directly.
* The agent-level path builds a real :class:`Agent` whose
  ``AgentConfig.mcp_servers`` declares the stdio server; ``Agent.start``
  runs ``init_mcp`` and the scripted LLM emits ``[/mcp_call]`` so the
  real server's result rides back into the conversation — exactly the
  production flow. The ONLY seam is the LLM: both ``create_llm_provider``
  import sites are monkeypatched to a :class:`ScriptedLLM`.

No shape asserts: every assertion pins an exact tool list, an exact
tool-call result string, or an observable side effect. The remote
OAuth workflow swaps only the browser launcher and OS keyring for local
stand-ins; discovery, PKCE, callbacks and token exchange stay real on
loopback HTTP.
"""

import asyncio
import base64
import hashlib
import json
import re
import socket
import sys
import tempfile
import types
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse

# Importing the builtins.tools package fires every ``@register_builtin``
# decorator — including the MCP meta-tools in ``mcp/tools.py`` —
# the same way ``bootstrap/tools.py`` populates the catalog at runtime.
import kohakuterrarium.builtins.tools  # noqa: F401
from kohakuterrarium.bootstrap import agent_init as _agent_init_mod
from kohakuterrarium.bootstrap import llm as _bootstrap_llm_mod
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.agent import Agent, mcp_start
from kohakuterrarium.core.agent.mcp import CALL_TOOLS, RESOURCE_TOOLS, init_mcp
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.core.session import Session
from kohakuterrarium.errors import (
    MCPConfigError,
    MCPConnectionError,
    MCPError,
    MCPToolError,
)
from kohakuterrarium.mcp import oauth
from kohakuterrarium.mcp.client import (
    MCPClientManager,
    MCPServerConfig,
    normalize_mcp_transport,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.process.identity import is_running
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.runtime_prompt import apply_managed_section
from kohakuterrarium.testing import mcp_http
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.mcp_http import bearer_mcp_server, refused_loopback_port
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.utils.logging import ColoredFormatter

from tests.helpers.network.mcp_agent import SMALL_SERVER_IMPORT
from tests.helpers.waiting import wait_until

# ---------------------------------------------------------------------------
# Real in-process stdio MCP servers — tiny FastMCP scripts spawned as
# subprocesses by the real mcp SDK stdio transport. Two distinct servers
# so the multi-server / selective-disconnect workflow has real targets.
# ---------------------------------------------------------------------------

_GREETER_SERVER = '''\
import os

FASTMCP
from mcp.types import ToolAnnotations

mcp = FastMCP(
    "kt-greeter",
    instructions="Greet people by their first name; files are greeter:<path>.",
)


last = {"name": "nobody"}


@mcp.tool()
def greet(name: str) -> str:
    """Greet someone by name."""
    last["name"] = name
    return f"Hello, {name}!"


@mcp.resource("greeter://last")
def last_greeted() -> str:
    """The person greeted most recently."""
    return f"last greeted: {last['name']}"


@mcp.resource("greeter://icon", mime_type="image/png")
def icon() -> bytes:
    """The greeter's icon."""
    return bytes(range(10))


@mcp.resource("greeter://voice", mime_type="audio/x-wav")
def voice() -> bytes:
    """How the greeter sounds."""
    return b"RIFF" + bytes(9)


@mcp.resource("greeter://cards/{name}")
def card(name: str) -> str:
    """A greeting card for one person."""
    return f"Dear {name}"


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def shout(text: str) -> str:
    """Return text uppercased."""
    if text == "crash":
        os._exit(3)
    return text.upper()


@mcp.tool()
def explode(reason: str) -> str:
    """Always raises — exercises the MCP error-result path."""
    raise ToolError(f"boom: {reason}")


if __name__ == "__main__":
    mcp.run()
'''

_MATH_SERVER = '''\
import subprocess
import sys

FASTMCP

mcp = FastMCP("kt-math")


@mcp.tool()
def open_window() -> int:
    """Start a program apart, as a server does with its browser."""
    quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    wait = [sys.executable, "-c", "import time; time.sleep(60)"]
    return subprocess.Popen(wait, start_new_session=True, **quiet).pid


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


if __name__ == "__main__":
    mcp.run()
'''


_GREETER_SERVER = _GREETER_SERVER.replace("FASTMCP", SMALL_SERVER_IMPORT)
_MATH_SERVER = _MATH_SERVER.replace("FASTMCP", SMALL_SERVER_IMPORT)

# Written without the SDK, which adds resources and prompts.
_TOOLS_ONLY_SERVER = """\
import json
import sys

PING = {"name": "ping", "description": "Reply.", "inputSchema": {"type": "object"}}

for line in sys.stdin:
    asked = json.loads(line)
    match asked["method"]:
        case "initialize":
            result = {
                "protocolVersion": asked["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "kt-tools-only", "version": "1"},
            }
        case "tools/list":
            result = {"tools": [PING]}
        case "tools/call":
            result = {"content": [{"type": "text", "text": "pong"}]}
        case _:
            continue
    print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": result}), flush=True)
"""


@pytest.fixture
def greeter_script(tmp_path):
    path = tmp_path / "kt_greeter_server.py"
    path.write_text(_GREETER_SERVER, encoding="utf-8")
    return path


@pytest.fixture
def math_script(tmp_path):
    path = tmp_path / "kt_math_server.py"
    path.write_text(_MATH_SERVER, encoding="utf-8")
    return path


@pytest.fixture
def tools_only_script(tmp_path):
    path = tmp_path / "kt_tools_only_server.py"
    path.write_text(_TOOLS_ONLY_SERVER, encoding="utf-8")
    return path


def _stdio_config(name: str, script, **kw) -> MCPServerConfig:
    """Build an ``MCPServerConfig`` for a real stdio server subprocess —
    the same dataclass ``core/agent_mcp.init_mcp`` constructs per
    ``mcp_servers`` entry."""
    return MCPServerConfig(
        name=name,
        transport="stdio",
        command=sys.executable,
        args=[str(script)],
        connect_timeout=kw.get("connect_timeout", 45),
    )


@pytest.fixture(autouse=True)
def _isolated_keyring(monkeypatch):
    """Keep MCP tests off the operator's system keyring unless they opt in."""
    monkeypatch.setattr(oauth, "keyring", None)


@pytest.fixture
def scripted_llm(monkeypatch):
    """Patch BOTH ``create_llm_provider`` import sites to a ScriptedLLM.

    ``bootstrap.agent_init`` imports the symbol directly and
    ``bootstrap.llm`` defines it — patching only one leaves a real
    provider on the other path. The closure lets a test set its script
    before it builds the agent.
    """

    holder: dict[str, list] = {"script": ["OK"]}

    def _fake_create(config, llm=None):
        return ScriptedLLM(holder["script"])

    monkeypatch.setattr(_bootstrap_llm_mod, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init_mod, "create_llm_provider", _fake_create)
    return holder


class _MemoryKeyring:
    """In-memory keyring backend for the loopback OAuth workflow."""

    priority = 1

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_keyring(self):
        return self

    def get_password(self, service: str, username: str) -> str | None:
        return self.items.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.items[service, username] = password

    def delete_password(self, service: str, username: str) -> None:
        self.items.pop((service, username), None)


class _OAuthServerState:
    """Loopback OAuth server state plus the fake browser that approves consent."""

    def __init__(self) -> None:
        self.code = "kt-it-oauth-code"
        self.client_id = "kt-it-oauth-client"
        self.protect_calls_only = False
        self.initial_expires_in = 3
        self.refresh_expires_in = 3
        self.registrations: list[dict] = []
        self.grants: list[str] = []
        self.access_tokens: list[str] = []
        self.refresh_tokens: list[str] = []
        self.used_tokens: list[str] = []
        self.browser_urls: list[str] = []
        self.authorization_params: dict[str, list[str]] = {}
        self.callback_response = b""
        self.browser_error: str | None = None
        self.code_challenge: str | None = None
        self.redirect_uri = ""
        self.current_access = ""
        self.current_refresh = ""
        self._issued = 0

    def issue(self, expires_in: int) -> dict:
        self._issued += 1
        access = f"kt-it-oauth-access-{self._issued}"
        refresh = f"kt-it-oauth-refresh-{self._issued}"
        self.access_tokens.append(access)
        self.refresh_tokens.append(refresh)
        self.current_access = access
        self.current_refresh = refresh
        return {
            "access_token": access,
            "token_type": "Bearer",
            "expires_in": expires_in,
            "refresh_token": refresh,
        }

    def browser(self, url: str) -> bool:
        self.browser_urls.append(url)
        self.callback_response = b""
        try:
            params = parse_qs(urlsplit(url).query)
            self.authorization_params = params
            self.code_challenge = params["code_challenge"][0]
            redirect = urlsplit(params["redirect_uri"][0])
            query = urlencode({"code": self.code, "state": params["state"][0]})
            target = f"{redirect.path or '/'}?{query}"
            with socket.create_connection(
                (redirect.hostname or "127.0.0.1", redirect.port or 80), timeout=5
            ) as sock:
                sock.sendall(
                    f"GET {target} HTTP/1.1\r\n"
                    f"Host: {redirect.netloc}\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    self.callback_response += chunk
        except Exception as exc:
            self.browser_error = repr(exc)
            raise
        return True


def _oauth_app(state: _OAuthServerState, fixed_token: str, inner):
    """Add OAuth discovery, registration and token endpoints beside a bearer MCP app."""

    async def app(scope, receive, send):
        if scope["type"] == "lifespan":
            return await inner(scope, receive, send)
        if scope["type"] != "http":
            return await inner(scope, receive, send)
        path = scope["path"]
        if path == "/mcp":
            headers = list(scope.get("headers") or [])
            auth = next(
                (
                    value.decode()
                    for key, value in headers
                    if key.lower() == b"authorization"
                ),
                "",
            )
            token = auth.removeprefix("Bearer ")
            requires_token = not state.protect_calls_only
            if state.protect_calls_only and scope["method"] == "POST":
                request = Request(scope, receive)
                body = await request.body()
                requires_token = json.loads(body).get("method") == "tools/call"
                original_receive = receive

                async def replay_body():
                    nonlocal body
                    if body is None:
                        return await original_receive()
                    data, body = body, None
                    return {"type": "http.request", "body": data}

                receive = replay_body
            if not requires_token or (token and token == state.current_access):
                if token:
                    state.used_tokens.append(token)
                rewritten = [
                    (key, value)
                    for key, value in headers
                    if key.lower() != b"authorization"
                ]
                rewritten.append((b"authorization", f"Bearer {fixed_token}".encode()))
                return await inner({**scope, "headers": rewritten}, receive, send)
            host = next(
                (value.decode() for key, value in headers if key.lower() == b"host"),
                "127.0.0.1",
            )
            root = f"http://{host}"
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"text/plain"),
                        (
                            b"www-authenticate",
                            f'Bearer resource_metadata="{root}/oauth-protected-resource"'.encode(),
                        ),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b"oauth required"})
            return
        request = Request(scope, receive)
        root = str(request.base_url)
        if "oauth-protected-resource" in path:
            data = {"resource": root, "authorization_servers": [root]}
        elif "oauth-authorization-server" in path or "openid-configuration" in path:
            data = {
                "issuer": root,
                "authorization_endpoint": root + "authorize",
                "registration_endpoint": root + "register",
                "token_endpoint": root + "token",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "token_endpoint_auth_methods_supported": ["none"],
                "code_challenge_methods_supported": ["S256"],
            }
        elif path == "/register":
            body = await request.json()
            state.registrations.append(body)
            state.redirect_uri = str(body["redirect_uris"][0])
            data = dict(body, client_id=state.client_id)
            return await JSONResponse(data, status_code=201)(scope, receive, send)
        elif path == "/token":
            form = await request.form()
            grant = str(form.get("grant_type") or "")
            if grant == "authorization_code":
                verifier = str(form.get("code_verifier") or "")
                challenge = (
                    base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                    .decode()
                    .rstrip("=")
                )
                if (
                    form.get("code") != state.code
                    or form.get("client_id") != state.client_id
                    or form.get("redirect_uri") != state.redirect_uri
                    or state.code_challenge is None
                    or challenge != state.code_challenge
                ):
                    return await JSONResponse(
                        {"error": "invalid_grant"}, status_code=400
                    )(scope, receive, send)
                state.grants.append(grant)
                data = state.issue(state.initial_expires_in)
            elif grant == "refresh_token":
                if (
                    form.get("resource") != root
                    or form.get("refresh_token") != state.current_refresh
                    or form.get("client_id") != state.client_id
                ):
                    return await JSONResponse(
                        {"error": "invalid_grant"}, status_code=400
                    )(scope, receive, send)
                state.grants.append(grant)
                data = state.issue(state.refresh_expires_in)
            else:
                return await JSONResponse(
                    {"error": "unsupported_grant_type"}, status_code=400
                )(scope, receive, send)
            return await JSONResponse(data)(scope, receive, send)
        else:
            return await JSONResponse({}, status_code=404)(scope, receive, send)
        await JSONResponse(data)(scope, receive, send)

    return app


# ---------------------------------------------------------------------------
# The integration suite.
# ---------------------------------------------------------------------------


class TestMcpIntegration:
    """Each method runs one complete ``mcp/`` workflow end-to-end."""

    @pytest.mark.timeout(60)
    async def test_manager_lifecycle_with_cross_task_disconnect(
        self, greeter_script, math_script
    ):
        """The full ``MCPClientManager`` lifecycle as ``core/agent/mcp.py``
        and the meta-tools drive it:

        connect a real stdio server (on THIS task — the agent-build task)
        -> ``list_servers`` returns the exact discovered tool list
        -> ``call_tool`` invokes a tool and returns its exact result
        -> connect a SECOND real server
        -> disconnect the first **from a different asyncio task** than the
           one that connected it (the executor's per-tool-task reality —
           the ``_MCPConnection`` owner task keeps the transport CM's
           enter+exit on one task so this does not raise ``CancelledError``)
        -> the second server is still callable after the first is gone
        -> ``shutdown`` tears down the rest.

        Mirrors: ``init_mcp`` connects on the build task; ``mcp_call`` /
        ``mcp_disconnect`` run in the ``Executor``'s tool task.
        """
        # --- transport-name normalization: the exact mapping
        # ``core/agent/mcp.py`` relies on before building a config.
        assert normalize_mcp_transport("stdio") == "stdio"
        assert normalize_mcp_transport("STDIO") == "stdio"
        assert normalize_mcp_transport("http") == "sse"
        assert normalize_mcp_transport("sse") == "sse"
        assert normalize_mcp_transport("streamable-http") == "streamable_http"
        assert normalize_mcp_transport("streamablehttp") == "streamable_http"
        assert normalize_mcp_transport("") == "stdio"  # empty defaults to stdio
        with pytest.raises(ValueError, match="Unknown transport"):
            normalize_mcp_transport("carrier-pigeon")

        manager = MCPClientManager()

        # --- input validation happens before any subprocess spawn ------
        # A non-positive connect_timeout is rejected up front.
        with pytest.raises(ValueError, match="connect_timeout must be greater"):
            await manager.connect(
                _stdio_config("bad", greeter_script, connect_timeout=0)
            )
        # A stdio transport with no command is rejected (server enters
        # the registry in "error" status, then the error is raised).
        with pytest.raises(ValueError, match="stdio transport requires 'command'"):
            await manager.connect(
                MCPServerConfig(name="nocommand", transport="stdio", command="")
            )
        assert manager.servers["nocommand"].status == "error"
        # A sse / streamable_http transport with no url is likewise rejected.
        with pytest.raises(ValueError, match="http transport requires 'url'"):
            await manager.connect(
                MCPServerConfig(name="nourl", transport="http", url="")
            )
        with pytest.raises(
            ValueError, match="streamable_http transport requires 'url'"
        ):
            await manager.connect(
                MCPServerConfig(name="nourl2", transport="streamable_http", url="")
            )

        # --- connect server #1 on this task (the "agent build" task) ----
        # Use connect_timeout=None to exercise the no-timeout connect path.
        greeter_cfg = MCPServerConfig(
            name="greeter",
            transport="stdio",
            command=sys.executable,
            args=[str(greeter_script)],
            connect_timeout=None,
        )
        greeter_info = await manager.connect(greeter_cfg)
        assert greeter_info.status == "connected"

        # The failed connects above each left an "error"-status entry in
        # the registry (the manager keeps them so the UI can show WHY a
        # connect failed) — but none is in a callable state.
        error_servers = {
            s["name"]: s["status"]
            for s in manager.list_servers()
            if s["status"] == "error"
        }
        assert error_servers == {
            "nocommand": "error",
            "nourl": "error",
            "nourl2": "error",
        }

        # list_servers reports the EXACT tools discovered on the one
        # server that actually connected.
        connected_servers = [
            s for s in manager.list_servers() if s["status"] == "connected"
        ]
        assert [s["name"] for s in connected_servers] == ["greeter"]
        greeter_tools = sorted(t["name"] for t in connected_servers[0]["tools"])
        assert greeter_tools == ["explode", "greet", "shout"]

        # get_server_tools returns the same discovered catalogue; an
        # unknown server name is a hard ValueError.
        assert sorted(t["name"] for t in manager.get_server_tools("greeter")) == [
            "explode",
            "greet",
            "shout",
        ]
        with pytest.raises(ValueError, match="MCP server not found: ghost"):
            manager.get_server_tools("ghost")

        # Re-connecting an already-connected server is a no-op that
        # returns the existing info (no second subprocess spawned).
        again = await manager.connect(_stdio_config("greeter", greeter_script))
        assert again is manager.servers["greeter"]

        # --- call a tool: exact result string round-trips back ----------
        greet_result = await manager.call_tool("greeter", "greet", {"name": "Kohaku"})
        assert greet_result == "Hello, Kohaku!"
        shout_result = await manager.call_tool("greeter", "shout", {"text": "hi"})
        assert shout_result == "HI"

        # A tool that raises server-side is an error with the server's text.
        with pytest.raises(MCPToolError, match="boom: kaboom"):
            await manager.call_tool("greeter", "explode", {"reason": "kaboom"})

        # A server that dies fails the call that was running, once; the next
        # one, also a read of a resource, is answered by a new process.
        for ask in (
            lambda: manager.call_tool("greeter", "shout", {"text": "back"}),
            lambda: manager.read_resource("greeter", "greeter://last"),
        ):
            with pytest.raises(MCPError, match="greeter ended during this call"):
                await manager.call_tool("greeter", "shout", {"text": "crash"})
            assert await ask() in ("BACK", "last greeted: nobody")
            assert manager.servers["greeter"].status == "connected"

        # An event loop that ends without a goodbye still ends, and the server with it.
        async def leave():
            left = MCPClientManager()
            await left.connect(_stdio_config("left", greeter_script))
            return await left.call_tool("left", "shout", {"text": "bye"})

        assert await asyncio.to_thread(asyncio.run, leave()) == "BYE"

        # Unknown tool on a connected server is rejected before any I/O.
        with pytest.raises(ValueError, match="not found on server 'greeter'"):
            await manager.call_tool("greeter", "nonexistent", {})

        # --- connect server #2 ------------------------------------------
        math_info = await manager.connect(_stdio_config("math", math_script))
        assert math_info.status == "connected"
        assert sorted(
            s["name"] for s in manager.list_servers() if s["status"] == "connected"
        ) == ["greeter", "math"]

        # --- disconnect server #1 from a DIFFERENT task -----------------
        # This is the load-bearing cross-task case: connect() ran on this
        # task, disconnect() runs inside a child task — the structural
        # equivalent of the Executor invoking ``mcp_disconnect`` on its
        # own per-tool task. anyio cancel scopes are task-bound; the
        # owner-task design is what keeps this from raising.
        disconnect_box: dict[str, object] = {}

        async def _disconnect_child() -> None:
            disconnect_box["result"] = await manager.disconnect("greeter")

        await asyncio.create_task(_disconnect_child())
        assert disconnect_box["result"] is True
        assert "greeter" not in manager.servers
        assert "greeter" not in manager._sessions
        # Disconnecting an already-gone server is a clean no-op False.
        assert await manager.disconnect("greeter") is False

        # --- server #2 still fully functional after #1 is torn down -----
        add_result = await manager.call_tool("math", "add", {"a": 2, "b": 40})
        assert add_result == "42"
        # Calling the now-disconnected server raises, not crashes.
        with pytest.raises(ValueError, match="not connected: greeter"):
            await manager.call_tool("greeter", "greet", {"name": "x"})

        # --- shutdown tears down everything that's left -----------------
        window = int(await manager.call_tool("math", "open_window", {}))
        assert is_running(window)
        await manager.shutdown()
        await wait_until(lambda: not is_running(window), what="its program to end")
        assert manager.servers == {}
        assert manager._sessions == {}
        assert manager._connections == {}

    @pytest.mark.timeout(60)
    async def test_runtime_connect_and_call_via_meta_tools(
        self, greeter_script, math_script, tools_only_script
    ):
        """The meta-tools driven through their real ``_execute``
        path with a real manager attached to a stand-in agent context —
        the way the ``Executor`` invokes them:

        ``mcp_list`` on an empty manager -> ``mcp_connect`` spawns the
        real stdio server -> ``mcp_list`` now renders the exact tool
        catalog -> ``mcp_call`` runs a tool and returns its exact output
        -> ``mcp_list_resources`` / ``mcp_read_resource`` observe that call's
        effect on the same server session
        -> ``mcp_disconnect`` removes it -> ``mcp_list`` is empty again.

        Mirrors: ``mcp/tools.py`` meta-tools reading ``context.agent.
        _mcp_manager`` — the agent never sees MCP tools natively, it
        reaches them only through these indirections.
        """
        manager = MCPClientManager()

        # The meta-tools read ``context.agent._mcp_manager`` — build the
        # real ToolContext the Executor's _build_tool_context produces,
        # carrying an agent stand-in that owns the manager.
        class _AgentStub:
            _mcp_manager = manager

        ctx = ToolContext(
            agent_name="mcp-test",
            session=Session(key="mcp-test"),
            working_dir=Path.cwd(),
            agent=_AgentStub(),
        )

        mcp_list = get_builtin_tool("mcp_list")
        mcp_connect = get_builtin_tool("mcp_connect")
        mcp_call = get_builtin_tool("mcp_call")
        mcp_disconnect = get_builtin_tool("mcp_disconnect")
        list_resources = get_builtin_tool("mcp_list_resources")
        read_resource = get_builtin_tool("mcp_read_resource")
        meta_tools = (
            mcp_list,
            mcp_connect,
            mcp_call,
            mcp_disconnect,
            list_resources,
            read_resource,
        )
        assert None not in meta_tools

        # --- no MCP manager on the agent -> every meta-tool returns a
        # clean tool error, never an exception. This is the path taken
        # when a creature config declared no ``mcp_servers``.
        class _BareAgent:
            pass

        bare_ctx = ToolContext(
            agent_name="bare",
            session=Session(key="bare"),
            working_dir=Path.cwd(),
            agent=_BareAgent(),
        )
        for tool in meta_tools:
            res = await tool._execute({"name": "x", "server": "x"}, context=bare_ctx)
            assert res.output == ""
            assert "MCP is not available" in res.error

        # --- mcp_connect argument validation (before any spawn) ---------
        no_name = await mcp_connect._execute({}, context=ctx)
        assert no_name.error == "Missing 'name' argument. Give this server a name."
        no_target = await mcp_connect._execute({"name": "x"}, context=ctx)
        assert "Provide either 'command'" in no_target.error
        bad_timeout = await mcp_connect._execute(
            {"name": "x", "command": "echo", "connect_timeout": "soon"},
            context=ctx,
        )
        assert bad_timeout.error == "'connect_timeout' must be a number if provided."

        # --- mcp_list before any connection -----------------------------
        empty = await mcp_list._execute({}, context=ctx)
        assert empty.error is None
        assert empty.output == "No MCP servers connected. Use mcp_connect to add one."

        # mcp_list on an unknown server name -> ValueError surfaced as a
        # tool error (manager has nothing connected yet).
        # (after a connection exists this is a "not found" error; here
        # the empty-servers branch wins, so connect first below.)

        # --- mcp_connect spawns the real stdio server -------------------
        connected = await mcp_connect._execute(
            {
                "name": "greeter",
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(greeter_script)],
                "connect_timeout": 45,
            },
            context=ctx,
        )
        assert connected.error is None
        # The summary names the real tools discovered from the server.
        assert connected.output == (
            "Connected to greeter, 3 tools: greet, shout, explode"
        )

        # --- approvals hear which tools the server calls read-only ------
        reads = {
            name: mcp_call.only_reads({"server": "greeter", "tool": name}, ctx)
            for name in ("greet", "shout", "ghost")
        }
        assert reads == {"greet": False, "shout": True, "ghost": False}
        assert not mcp_call.only_reads({"server": "ghost", "tool": "shout"}, ctx)

        # --- mcp_list overview is bounded: servers only, no tool dump ---
        overview = await mcp_list._execute({}, context=ctx)
        assert overview.error is None
        assert "Connected MCP servers:" in overview.output
        assert "greeter (stdio, connected, 3 tools)" in overview.output
        assert "Greet people by their first name" in overview.output
        assert "greet —" not in overview.output
        assert "Total: 1 servers, showing 1-1." in overview.output

        # --- mcp_list(server=) lists bounded tool summaries ------------
        listed = await mcp_list._execute({"server": "greeter"}, context=ctx)
        assert listed.error is None
        detail_lines = listed.output.splitlines()
        assert detail_lines[0] == "MCP server: greeter (stdio, connected, 3 tools)"
        assert "Total: 3 tools, showing 1-3." in listed.output
        assert any(
            ln.startswith("  - greet — Greet someone by name.") for ln in detail_lines
        )
        assert any(ln.startswith("  - shout —") for ln in detail_lines)
        assert any(ln.startswith("  - explode —") for ln in detail_lines)
        assert "Parameters:" not in listed.output

        # --- mcp_list(server=, tool=) shows parameters and instructions --
        tool_detail = await mcp_list._execute(
            {"server": "greeter", "tool": "greet"}, context=ctx
        )
        assert tool_detail.error is None
        assert "Tool: greet — Greet someone by name." in tool_detail.output
        assert "  - name: string (required)" in tool_detail.output
        assert "Server instructions:" in tool_detail.output
        assert (
            "Greet people by their first name; files are greeter:<path>."
            in tool_detail.output
        )
        missing_arg = await mcp_list._execute({"tool": "greet"}, context=ctx)
        assert "Missing 'server'" in missing_arg.error
        missing_tool = await mcp_list._execute(
            {"server": "greeter", "tool": "ghost"}, context=ctx
        )
        assert "Tool 'ghost' not found on server 'greeter'" in missing_tool.error

        # --- mcp_list(query=) searches server/name/description cases ----
        searched = await mcp_list._execute({"query": "GREET"}, context=ctx)
        assert searched.error is None
        assert "Total: 3 tools, showing 1-3." in searched.output
        result_lines = [
            ln for ln in searched.output.splitlines() if ln.startswith("  - ")
        ]
        assert result_lines[0].startswith("  - greeter / greet —")
        scoped = await mcp_list._execute(
            {"server": "greeter", "query": "upper"}, context=ctx
        )
        assert "greeter / shout — Return text uppercased." in scoped.output
        assert "greeter / greet" not in scoped.output
        paged = await mcp_list._execute({"query": "greeter", "limit": 1}, context=ctx)
        assert "Total: 3 tools, showing 1-1." in paged.output
        assert "Next page: offset=1 limit=1" in paged.output
        no_match = await mcp_list._execute(
            {"query": "definitely-not-a-tool"}, context=ctx
        )
        assert no_match.output.startswith(
            "No MCP tools matched 'definitely-not-a-tool'."
        )

        # --- mcp_call runs a tool: exact result is the tool output ------
        called = await mcp_call._execute(
            {"server": "greeter", "tool": "greet", "args": {"name": "Terrarium"}},
            context=ctx,
        )
        assert called.error is None
        assert called.output == "Hello, Terrarium!"

        # --- resources: list them, then read the state that call left ---
        resources = await list_resources._execute({"server": "greeter"}, context=ctx)
        assert resources.error is None
        assert resources.output.splitlines() == [
            "Resources on MCP server: greeter",
            "Total: 4 resources, showing 1-4.",
            "",
            "  - greeter://last — The person greeted most recently.",
            "  - greeter://icon — The greeter's icon.",
            "  - greeter://voice — How the greeter sounds.",
            "  - greeter://cards/{name} (template) — A greeting card for one person.",
        ]
        for uri, text in {
            "greeter://last": "last greeted: Terrarium",
            "greeter://cards/Kohaku": "Dear Kohaku",
            # What it calls a PNG is none.
            "greeter://icon": r"\[image/png, 10 bytes, saved to \S+\.png\]",
        }.items():
            read = await read_resource._execute(
                {"server": "greeter", "uri": uri}, context=ctx
            )
            assert read.error is None and re.fullmatch(text, read.output)
        # A sound comes as one, for a model that hears.
        (sound,) = (
            await read_resource._execute(
                {"server": "greeter", "uri": "greeter://voice"}, context=ctx
            )
        ).output
        assert (sound.name, sound.mime) == ("greeter://voice.wav", "audio/wav")
        assert base64.b64decode(sound.data_base64) == b"RIFF" + bytes(9)
        unknown = await read_resource._execute(
            {"server": "greeter", "uri": "greeter://nope"}, context=ctx
        )
        assert unknown.output == ""
        assert "MCP resource read failed: Unknown resource" in unknown.error

        # A server without the resources capability keeps its tools.
        bare_info = await manager.connect(_stdio_config("bare", tools_only_script))
        assert bare_info.status == "connected"
        refused = await list_resources._execute({"server": "bare"}, context=ctx)
        assert refused.error == "MCP server 'bare' does not provide resources"
        pong = await mcp_call._execute({"server": "bare", "tool": "ping"}, context=ctx)
        assert pong.output == "pong"
        await mcp_disconnect._execute({"server": "bare"}, context=ctx)

        # A tool that raises server-side is a failed call with the server's text.
        called_err = await mcp_call._execute(
            {"server": "greeter", "tool": "explode", "args": {"reason": "x"}},
            context=ctx,
        )
        assert "boom: x" in called_err.error

        # mcp_call also accepts a JSON-string ``args`` (LLM-emitted form).
        called_str_args = await mcp_call._execute(
            {"server": "greeter", "tool": "shout", "args": '{"text": "mcp"}'},
            context=ctx,
        )
        assert called_str_args.error is None
        assert called_str_args.output == "MCP"

        # A bad tool name surfaces as a tool error, not an exception.
        bad = await mcp_call._execute(
            {"server": "greeter", "tool": "ghost", "args": {}}, context=ctx
        )
        assert bad.output == ""
        assert "not found on server 'greeter'" in bad.error

        # mcp_call argument validation: missing server / tool, bad JSON.
        miss_server = await mcp_call._execute({"tool": "greet"}, context=ctx)
        assert "Missing 'server'" in miss_server.error
        miss_tool = await mcp_call._execute({"server": "greeter"}, context=ctx)
        assert "Missing 'tool'" in miss_tool.error
        bad_json = await mcp_call._execute(
            {"server": "greeter", "tool": "greet", "args": "{not json"},
            context=ctx,
        )
        assert "Invalid JSON in 'args'" in bad_json.error
        # Calling a tool on a server name that isn't connected -> tool error.
        no_server = await mcp_call._execute(
            {"server": "ghostsrv", "tool": "greet", "args": {}}, context=ctx
        )
        assert "not connected: ghostsrv" in no_server.error

        # mcp_list detailed view on a server that is NOT connected -> the
        # get_server_tools ValueError surfaces as a tool error.
        bad_detail = await mcp_list._execute({"server": "ghostsrv"}, context=ctx)
        assert bad_detail.output == ""
        assert "MCP server not found: ghostsrv" in bad_detail.error

        # --- connect a SECOND server, then mcp_list's OVERVIEW render ---
        # (the multi-server, no-``server``-arg branch the agent sees when
        # it asks "what's connected" before picking one.)
        await mcp_connect._execute(
            {
                "name": "math",
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(math_script)],
                "connect_timeout": 45,
            },
            context=ctx,
        )
        overview = await mcp_list._execute({}, context=ctx)
        assert overview.error is None
        ov_lines = overview.output.splitlines()
        assert ov_lines[0] == "Connected MCP servers:"
        # Both servers appear; their tools stay out of the bounded overview.
        assert any("greeter (stdio, connected, 3 tools)" in ln for ln in ov_lines)
        assert any("math (stdio, connected, 2 tools)" in ln for ln in ov_lines)
        assert not any("  - greet" in ln for ln in ov_lines)
        assert not any("  - add" in ln for ln in ov_lines)
        assert "Total: 2 servers, showing 1-2." in overview.output
        # Query finds a tool by its full description across servers.
        found = await mcp_list._execute({"query": "integers"}, context=ctx)
        assert any(
            "math / add — Add two integers." in ln for ln in found.output.splitlines()
        )
        # math is still callable alongside greeter.
        math_call = await mcp_call._execute(
            {"server": "math", "tool": "add", "args": {"a": 1, "b": 2}},
            context=ctx,
        )
        assert math_call.output == "3"
        await mcp_disconnect._execute({"server": "math"}, context=ctx)
        after_math = await mcp_list._execute({}, context=ctx)
        assert "math (" not in after_math.output
        assert "greeter (stdio, connected, 3 tools)" in after_math.output

        # --- a failed server stays visible with its error, but exposes
        # no tools to listing, search, or detail -----------------------
        broken = await mcp_connect._execute(
            {
                "name": "broken",
                "transport": "stdio",
                "command": "kt-mcp-command-that-does-not-exist",
                "connect_timeout": 5,
            },
            context=ctx,
        )
        assert broken.error is not None
        broken_overview = await mcp_list._execute({}, context=ctx)
        assert "broken (stdio, error, 0 tools)" in broken_overview.output
        assert "    Error:" in broken_overview.output
        broken_listing = await mcp_list._execute({"server": "broken"}, context=ctx)
        assert "No tools available: server is not connected." in broken_listing.output
        broken_search = await mcp_list._execute(
            {"server": "broken", "query": "anything"}, context=ctx
        )
        assert broken_search.output == (
            "No MCP tools matched 'anything' on server 'broken'."
        )
        broken_detail = await mcp_list._execute(
            {"server": "broken", "tool": "anything"}, context=ctx
        )
        assert "is not connected" in broken_detail.error
        await mcp_disconnect._execute({"server": "broken"}, context=ctx)

        # mcp_disconnect with neither 'server' nor 'name' -> tool error.
        no_arg = await mcp_disconnect._execute({}, context=ctx)
        assert no_arg.error == "Missing 'server' or 'name' argument."
        # The ``name`` alias works as a synonym for ``server``.
        alias_disc = await mcp_disconnect._execute({"name": "ghostsrv"}, context=ctx)
        assert alias_disc.error == "Server not found: ghostsrv"

        # --- mcp_disconnect removes the server --------------------------
        gone = await mcp_disconnect._execute({"server": "greeter"}, context=ctx)
        assert gone.error is None
        assert gone.output == "Disconnected from greeter"

        after = await mcp_list._execute({}, context=ctx)
        assert after.output == "No MCP servers connected. Use mcp_connect to add one."

        # mcp_disconnect on a missing server is a clean tool error.
        missing = await mcp_disconnect._execute({"server": "greeter"}, context=ctx)
        assert missing.output == ""
        assert missing.error == "Server not found: greeter"

        await manager.shutdown()

    @pytest.mark.timeout(60)
    async def test_agent_turn_calls_config_declared_mcp_server(self, scripted_llm):
        """The production agent-level path: an ``AgentConfig`` declares an
        ``mcp_servers`` entry; ``Agent.start`` runs ``core/agent_mcp.
        init_mcp`` which connects the real stdio server on the agent-build
        task; the scripted LLM emits ``[/mcp_call]`` so the ``Executor``
        invokes the ``mcp_call`` meta-tool on its own per-tool task; the
        real MCP server's result rides back into the conversation and the
        follow-up turn sees it.

        This is the whole cross-task lifecycle that ``mcp/`` exists for —
        connect on one task, call on another — exercised through a real
        :class:`Agent` hosted in a real :class:`Terrarium` engine, the
        way every ``kt run`` / HTTP / WS chat path runs it.
        """
        # The greeter script lives next to the agent; write it directly
        # (this test does not take the tmp_path-script fixtures because
        # it needs the path before the config is built).
        workdir = Path(tempfile.mkdtemp(prefix="kt-mcp-agent-"))
        server_path = workdir / "kt_greeter_server.py"
        server_path.write_text(_GREETER_SERVER, encoding="utf-8")

        # The LLM script: round 1 emits a real mcp_call block (bracket
        # format — ``@@key=value`` per line, ``args`` as a JSON string);
        # round 2 reads the resource that call changed; round 3 wraps up.
        scripted_llm["script"] = [
            ScriptEntry(
                "[/mcp_call]\n"
                "@@server=greeter\n"
                "@@tool=greet\n"
                '@@args={"name": "Kohaku"}\n'
                "[mcp_call/]",
                match="say hello",
            ),
            ScriptEntry(
                "[/mcp_read_resource]\n"
                "@@server=greeter\n"
                "@@uri=greeter://last\n"
                "[mcp_read_resource/]",
                match="Hello, Kohaku!",
            ),
            ScriptEntry("the server greeted us", match="last greeted: Kohaku"),
        ]

        cfg = AgentConfig(
            name="mcp-creature",
            llm_profile="openai/gpt-4-test",
            model="gpt-4",
            provider="openai",
            api_key_env="",
            system_prompt="You are a test agent with MCP access.",
            include_tools_in_prompt=True,
            include_hints_in_prompt=False,
            tool_format="bracket",
            agent_path=workdir,
            input=InputConfig(type="none"),
            output=OutputConfig(type="stdout"),
            # The other meta-tools come with the server; this entry stays as is.
            tools=[ToolConfigItem(name="mcp_call", type="builtin", doc_mode="full")],
            mcp_servers=[
                {
                    "name": "greeter",
                    "transport": "stdio",
                    "command": sys.executable,
                    "args": [str(server_path)],
                    "connect_timeout": 45,
                }
            ],
        )

        agent = Agent(cfg)
        recorder = OutputRecorder()
        agent.output_router.default_output = recorder
        creature = Creature(
            creature_id="mcp-creature", name="mcp-creature", agent=agent
        )

        async with Terrarium() as engine:
            await engine.add_creature(creature)

            # The configured server is connected beside the start.
            await wait_until(
                lambda: "- greeter —" in agent.get_system_prompt(),
                what="the configured MCP server",
                timeout=45,
            )
            servers = agent._mcp_manager.list_servers()
            assert [s["name"] for s in servers] == ["greeter"]
            assert sorted(agent.registry.list_tools()) == sorted(
                {*agent.registry.list_tools(), *CALL_TOOLS, *RESOURCE_TOOLS}
            )
            assert agent.registry.get_tool("mcp_call").config.doc_mode == "full"
            assert servers[0]["status"] == "connected"
            assert sorted(t["name"] for t in servers[0]["tools"]) == [
                "explode",
                "greet",
                "shout",
            ]
            # Default startup listing is compact: server name + first
            # instructions line + discovery guidance, without tool details.
            sys_prompt = agent.get_system_prompt()
            assert "## Available MCP Tools" in sys_prompt
            assert (
                "- greeter — Greet people by their first name; "
                "files are greeter:<path>." in sys_prompt
            )
            assert "**greet**" not in sys_prompt
            assert "`name`: string" not in sys_prompt
            assert "mcp_list(" in sys_prompt
            assert "mcp_call(" in sys_prompt
            assert "mcp_list_resources(server=" in sys_prompt
            assert "mcp_read_resource(server=" in sys_prompt
            agent.update_system_prompt("PUBLIC-RUNTIME-CONTEXT")
            apply_managed_section(agent, "CURRENT-GRAPH")
            agent._inject_mcp_tools_into_prompt()
            agent.refresh_system_prompt()
            refreshed = agent.get_system_prompt()
            assert refreshed.count("## Available MCP Tools") == 1
            assert refreshed.count("- greeter —") == 1
            assert "CURRENT-GRAPH" in refreshed
            assert "PUBLIC-RUNTIME-CONTEXT" in refreshed

            # --- drive a turn: LLM emits [/mcp_call] -> Executor runs it
            chunks: list[str] = []
            async for chunk in creature.chat("say hello to Kohaku"):
                chunks.append(chunk)
            final = "".join(chunks)

            # The follow-up turn fired off the real MCP result.
            assert "the server greeted us" in final
            # Three rounds: call, resource read, wrap-up.
            assert agent.llm.call_count == 3
            # The real MCP server's exact output landed in the conversation
            # as the tool-result message that drove round 2.
            convo_text = " ".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
            )
            assert "Hello, Kohaku!" in convo_text
            assert "last greeted: Kohaku" in convo_text
            await engine.add_channel(creature.graph_id, "news")
            await wait_until(
                lambda: "CURRENT-GRAPH" not in agent.get_system_prompt(),
                what="runtime-graph prompt refresh",
            )
            prompt = agent.get_system_prompt()
            assert prompt.count("## Available MCP Tools") == 1
            assert (
                "- greeter — Greet people by their first name; "
                "files are greeter:<path>." in prompt
            )
            assert "**greet**" not in prompt
            assert prompt.count("PUBLIC-RUNTIME-CONTEXT") == 1
            assert "CURRENT-GRAPH" not in prompt

            # Runtime meta-tool connect/disconnect keep the compact section
            # in sync without an explicit prompt injection.
            tool_ctx = ToolContext(
                agent_name="mcp-creature",
                session=Session(key="mcp-creature"),
                working_dir=workdir,
                agent=agent,
            )
            mcp_disconnect = get_builtin_tool("mcp_disconnect")
            mcp_connect = get_builtin_tool("mcp_connect")
            disconnected = await mcp_disconnect._execute(
                {"server": "greeter"}, context=tool_ctx
            )
            assert disconnected.error is None
            assert "## Available MCP Tools" not in agent.get_system_prompt()
            assert "greeter:<path>" not in agent.get_system_prompt()
            assert "PUBLIC-RUNTIME-CONTEXT" in agent.get_system_prompt()

            server_args = {
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(server_path)],
                "connect_timeout": 45,
            }
            reconnected = await mcp_connect._execute(
                {**server_args, "name": "greeter"}, context=tool_ctx
            )
            assert reconnected.error is None
            assert (
                "- greeter — Greet people by their first name; "
                "files are greeter:<path>." in agent.get_system_prompt()
            )
            assert "**greet**" not in agent.get_system_prompt()
            assert "Use mcp_list() to discover tools" in agent.get_system_prompt()

            # Turning a tool off at runtime refreshes the managed MCP
            # section's guidance without recursive refreshes.
            refresh_calls: list[int] = []
            original_refresh = agent.refresh_system_prompt

            def counting_refresh():
                refresh_calls.append(1)
                original_refresh()

            agent.refresh_system_prompt = counting_refresh
            agent.set_tool_enabled("mcp_list", False)
            assert len(refresh_calls) == 1
            agent.refresh_system_prompt = original_refresh
            agent._inject_mcp_tools_into_prompt()
            assert agent.is_tool_enabled("mcp_list") is False
            disabled_prompt = agent.get_system_prompt()
            assert "Use mcp_list() to discover tools" not in disabled_prompt
            assert "- greeter —" in disabled_prompt
            assert "Use mcp_call(server=<server>" in disabled_prompt
            agent.set_tool_enabled("mcp_list", True)
            enabled_prompt = agent.get_system_prompt()
            assert "Use mcp_list() to discover tools" in enabled_prompt

            # Full mode restores the legacy startup listing independently
            # of tool_doc_mode.
            agent.config.tool_doc_mode = "brief"
            agent.config.mcp_tool_listing = "full"
            agent._inject_mcp_tools_into_prompt()
            full_prompt = agent.get_system_prompt()
            assert full_prompt.count("## Available MCP Tools") == 1
            assert (
                "### Server: greeter\n"
                "Greet people by their first name; files are greeter:<path>.\n"
                "- **greet**" in full_prompt
            )
            assert "name: string (required)" in full_prompt
            assert "PUBLIC-RUNTIME-CONTEXT" in full_prompt

            agent.config.mcp_tool_listing = "compact"
            agent._inject_mcp_tools_into_prompt()
            assert "**greet**" not in agent.get_system_prompt()
            assert (
                "- greeter — Greet people by their first name; "
                "files are greeter:<path>." in agent.get_system_prompt()
            )
            original = agent.get_system_prompt()
            agent.update_system_prompt(original, replace=True)
            agent.refresh_system_prompt()
            assert agent.get_system_prompt() == original

            custom = "## Available MCP Tools\nUser notes"
            agent.update_system_prompt(custom, replace=True)
            apply_managed_section(agent, "NEW-GRAPH")
            graph_prompt = agent.get_system_prompt()
            assert graph_prompt.startswith(custom)
            assert "NEW-GRAPH" in graph_prompt
            assert "greeter:<path>" not in graph_prompt
            missing = await mcp_disconnect._execute(
                {"server": "missing"}, context=tool_ctx
            )
            assert missing.error
            assert agent.get_system_prompt() == graph_prompt

            added = await mcp_connect._execute(
                {**server_args, "name": "second"}, context=tool_ctx
            )
            assert not added.error
            assert "- second —" in agent.get_system_prompt()
            assert "- greeter —" in agent.get_system_prompt()
            agent.update_system_prompt(custom, replace=True)
            removed = await mcp_disconnect._execute(
                {"server": "second"}, context=tool_ctx
            )
            assert not removed.error
            assert "- second —" not in agent.get_system_prompt()
            assert "- greeter —" in agent.get_system_prompt()
            last = await mcp_disconnect._execute(
                {"server": "greeter"}, context=tool_ctx
            )
            assert not last.error
            assert agent.get_system_prompt() == custom

            # A creature without servers has no meta-tools until it is
            # connected to one; a config may leave one of them out.
            def meta_tools(creature):
                names = creature.agent.registry.list_tools()
                return sorted(name for name in names if name.startswith("mcp_"))

            scripted_llm["script"] = [scripted_llm["script"][0], "greeted again"]
            plain = await engine.add_creature(
                AgentConfig(name="plain", agent_path=workdir, tool_format="bracket"),
                io="headless",
            )
            assert meta_tools(plain) == []
            assert "MCP" not in plain.agent.get_system_prompt()
            tool_ctx.agent = plain.agent
            joined = await mcp_connect._execute(
                {**server_args, "name": "greeter"}, context=tool_ctx
            )
            assert joined.error is None
            assert meta_tools(plain) == sorted([*CALL_TOOLS, *RESOURCE_TOOLS])
            turn = await plain.run("say hello again", timeout=60)
            assert turn.text.endswith("greeted again")
            assert "Hello, Kohaku!" in str(plain.agent.llm.call_log[-1])

            partial = await engine.add_creature(
                AgentConfig(
                    name="partial",
                    agent_path=workdir,
                    mcp_servers=[{**server_args, "name": "greeter"}],
                    disable_provider_tools=["mcp_list", "mcp_read_resource"],
                ),
                io="headless",
            )
            await wait_until(
                lambda: meta_tools(partial) == ["mcp_call", "mcp_list_resources"],
                what="the tools of the configured server",
                timeout=45,
            )

        # Engine __aexit__ stopped the creature; the manager's servers
        # were connected for the whole run.
        assert creature.is_running is False

    @pytest.mark.timeout(90)
    async def test_first_turn_waits_for_servers_and_goes_on_without_a_late_one(
        self, monkeypatch, tmp_path
    ):
        """A creature is there before its servers are. Its first message waits
        for them; a server that takes too long is told as connecting, is offered
        when it answers, and none holds up the end of the creature."""
        script = tmp_path / "late_server.py"
        script.write_text(
            "import pathlib, sys, time\n"
            "while not pathlib.Path(sys.argv[1]).exists():\n"
            "    time.sleep(0.05)\n" + _GREETER_SERVER,
            encoding="utf-8",
        )

        def server(name):
            gate = tmp_path / f"{name}.open"
            entry = {"name": name, "command": sys.executable}
            return gate, {**entry, "args": [str(script), str(gate)]}

        async def add(engine, name, replies):
            gate, entry = server(name)
            creature = await engine.add_creature(
                AgentConfig(name=name, agent_path=tmp_path, mcp_servers=[entry]),
                llm=ScriptedLLM(replies),
                io="headless",
            )
            return creature, gate

        def told(creature, call=-1):
            return creature.agent.llm.call_log[call][0]["content"]

        async with Terrarium() as engine:
            waits, gate = await add(engine, "waits", ["with it"])
            turn = asyncio.create_task(waits.run("hello", timeout=60))
            status = waits.agent.output_router
            await wait_until(
                lambda: (status.model_recovery_status or {}).get("phase") == "mcp",
                what="a turn that waits for its server",
            )
            assert waits.agent.llm.call_count == 0
            gate.touch()
            assert (await turn).text == "with it"
            assert "- waits —" in told(waits)
            assert status.model_recovery_status["phase"] is None

            stopped, _ = await add(engine, "stopped", ["without it"])
            turn = asyncio.create_task(stopped.run("hello", timeout=60))
            status = stopped.agent.output_router
            await wait_until(
                lambda: (status.model_recovery_status or {}).get("phase") == "mcp",
                what="a turn to stop",
            )
            stopped.agent.interrupt()
            assert (await turn).text == ""
            assert (await stopped.run("go on", timeout=60)).text == "without it"

            monkeypatch.setattr(mcp_start, "FIRST_TURN_WAIT_S", 0.0)
            late, gate = await add(engine, "late", ["without it", "with it"])
            assert (await late.run("hello", timeout=60)).text == "without it"
            assert "- late —" not in told(late)
            assert "Still connecting" in told(late) and ": late" in told(late)
            context = ToolContext(
                agent_name="late",
                session=Session(key="late"),
                working_dir=tmp_path,
                agent=late.agent,
            )
            call = {"server": "late", "tool": "greet", "args": {"name": "Kohaku"}}
            mcp_call = get_builtin_tool("mcp_call")
            early = await mcp_call._execute(call, context=context)
            assert "still connecting" in early.error
            gate.touch()
            await wait_until(
                lambda: "- late —" in late.agent.get_system_prompt(),
                what="the late server",
                timeout=45,
            )
            assert (await mcp_call._execute(call, context=context)).output == (
                "Hello, Kohaku!"
            )
            assert (await late.run("again", timeout=60)).text == "with it"
            assert "Still connecting" not in told(late)

            # One that ended starts again behind the calls: they wait for it, and to
            # the creature it is no server that is still to come.
            manager = late.agent._mcp_manager

            async def crash():
                gate.unlink()
                with pytest.raises(MCPError, match="late ended during this call"):
                    await manager.call_tool("late", "shout", {"text": "crash"})

            async def starts_again(*asks):
                calls = [asyncio.create_task(ask) for ask in asks]
                await wait_until(
                    lambda: manager.servers["late"].status == "restarting",
                    what="the server to start again",
                )
                return calls

            await crash()
            first, *others = await starts_again(
                manager.call_tool("late", "shout", {"text": "one"}),
                manager.call_tool("late", "shout", {"text": "two"}),
                manager.read_resource("late", "greeter://last"),
            )
            others.append(
                asyncio.create_task(manager.call_tool("late", "shout", {"text": "3"}))
            )
            await engine.add_channel(late.graph_id, "news")
            await wait_until(
                lambda: "news" in late.agent.get_system_prompt(), what="a new prompt"
            )
            assert "- late —" in late.agent.get_system_prompt()
            assert "Still connecting" not in late.agent.get_system_prompt()
            gate.touch()
            assert await asyncio.gather(first, *others) == [
                "ONE",
                "TWO",
                "last greeted: nobody",
                "3",
            ]

            # Somebody connects it by hand meanwhile: the call is told, not cancelled.
            await crash()
            (call_one,) = await starts_again(
                manager.call_tool("late", "shout", {"text": "one"})
            )
            by_hand = asyncio.create_task(
                manager.connect(manager.servers["late"].config)
            )
            with pytest.raises(MCPError, match="took the place"):
                await call_one
            gate.touch()
            assert (await by_hand).status == "connected"
            assert await manager.call_tool("late", "shout", {"text": "on"}) == "ON"

            own, gate = await add(engine, "own", ["mine"])
            own.agent.update_system_prompt("MY WHOLE PROMPT", replace=True)
            gate.touch()
            await wait_until(
                lambda: "mcp_read_resource" in own.agent.registry.list_tools(),
                what="the server of a creature with a prompt of its own",
                timeout=45,
            )
            assert own.agent.get_system_prompt() == "MY WHOLE PROMPT"

    @pytest.mark.timeout(90)
    async def test_remote_streamable_http_server_with_bearer_token(
        self, caplog, monkeypatch, tmp_path
    ):
        """A token-protected streamable-HTTP server, as the Settings > MCP
        Test button and every agent connect reach it: the right token
        connects and calls a tool; every way of getting it wrong fails
        FAST with one readable sentence that never contains the token.
        A loopback OAuth server authorizes automatically without flags or
        env, reuses the stored grant in another manager, and refreshes an
        expired grant from two managers without reopening the browser."""
        token = "kt-it-s3cret-bearer"
        with (
            bearer_mcp_server(token) as base,
            refused_loopback_port() as closed_port,
        ):
            url = f"{base}/mcp"
            manager = MCPClientManager()

            info = await manager.connect(
                MCPServerConfig(
                    name="remote",
                    transport="streamable_http",
                    url=url,
                    headers={"Authorization": f"Bearer {token}"},
                    connect_timeout=20,
                )
            )
            assert [t["name"] for t in info.tools] == ["echo"]
            assert (
                await manager.call_tool("remote", "echo", {"text": "hi"}) == "echo: hi"
            )
            # As long as a picture; the SDK's own limit for an event is 1 MB.
            long = "x" * 3_000_000
            answer = await manager.call_tool("remote", "echo", {"text": long})
            assert answer == f"echo: {long}"
            await manager.disconnect("remote")

            # A server set up as the other of the two HTTP transports connects too.
            info = await manager.connect(
                MCPServerConfig(
                    name="remote",
                    transport="http",
                    url=url,
                    headers={"Authorization": f"Bearer {token}"},
                )
            )
            assert [t["name"] for t in info.tools] == ["echo"]
            await manager.disconnect("remote")

            loop = asyncio.get_running_loop()
            closed = f"http://127.0.0.1:{closed_port}/mcp"
            cases = [
                (
                    "streamable_http",
                    url,
                    {},
                    f"MCP server bad: HTTP 401 Unauthorized from {url}; "
                    "check the headers/token",
                ),
                (
                    "streamable_http",
                    url,
                    {"Authorization": "Bearer wrong"},
                    f"MCP server bad: HTTP 401 Unauthorized from {url}; "
                    "check the headers/token",
                ),
                (
                    "streamable_http",
                    f"{base}/nope",
                    {"Authorization": f"Bearer {token}"},
                    f"MCP server bad: HTTP 404 Not Found from {base}/nope; "
                    "check the URL path (for example /mcp)",
                ),
                (
                    "streamable_http",
                    closed,
                    {"Authorization": f"Bearer {token}"},
                    f"MCP server bad: cannot connect to {closed}: ",
                ),
            ]
            with caplog.at_level("DEBUG"):
                for transport, target, headers, expected in cases:
                    started = loop.time()
                    with pytest.raises(MCPConnectionError) as caught:
                        await manager.connect(
                            MCPServerConfig(
                                name="bad",
                                transport=transport,
                                url=target,
                                headers=headers,
                                connect_timeout=20,
                            )
                        )
                    assert loop.time() - started < 10, expected
                    message = str(caught.value)
                    if expected.endswith(": "):
                        assert message.startswith(expected), message
                    else:
                        assert message == expected
                    assert manager.servers["bad"].status == "error"
                    assert manager.servers["bad"].error == message
                    assert "bad" not in manager._sessions

            # The global registry keeps ``${VAR}``; every path that turns an
            # entry into a connection expands it from the environment.
            registry_dir = tmp_path / "kt-config"
            registry_dir.mkdir()
            monkeypatch.setenv("KT_CONFIG_DIR", str(registry_dir))
            (registry_dir / "mcp_servers.yaml").write_text(
                "- name: sandbox\n"
                "  transport: streamable_http\n"
                f"  url: {url}\n"
                "  connect_timeout: 20\n"
                "  headers:\n"
                "    Authorization: Bearer ${KT_IT_MCP_TOKEN}\n",
                encoding="utf-8",
            )
            monkeypatch.setenv("KT_IT_MCP_TOKEN", token)
            agent_config = build_agent_config({"name": "probe"}, tmp_path)
            assert agent_config.mcp_servers == [
                {
                    "name": "sandbox",
                    "transport": "streamable_http",
                    "url": url,
                    "connect_timeout": 20,
                    "headers": {"Authorization": "Bearer ${KT_IT_MCP_TOKEN}"},
                }
            ]
            agent = types.SimpleNamespace(config=agent_config, _mcp_manager=None)
            await init_mcp(agent)
            assert agent._mcp_manager.servers["sandbox"].status == "connected"
            assert (
                await agent._mcp_manager.call_tool("sandbox", "echo", {"text": "ok"})
                == "echo: ok"
            )
            ctx = ToolContext(
                agent_name="probe",
                session=Session(key="mcp-it-remote"),
                working_dir=tmp_path,
                agent=agent,
            )
            await agent._mcp_manager.disconnect("sandbox")
            connected = await get_builtin_tool("mcp_connect")._execute(
                {"name": "sandbox"}, context=ctx
            )
            assert connected.output == "Connected to sandbox, 1 tool: echo"
            await agent._mcp_manager.shutdown()

            monkeypatch.delenv("KT_IT_MCP_TOKEN")
            unset = (
                "environment variable KT_IT_MCP_TOKEN is not set "
                "(used in headers of server sandbox)"
            )
            with pytest.raises(MCPConfigError) as caught:
                MCPServerConfig.from_entry(load_global_mcp_servers()[0])
            assert str(caught.value) == unset
            refused = await get_builtin_tool("mcp_connect")._execute(
                {"name": "sandbox"}, context=ctx
            )
            assert refused.error == unset
            with caplog.at_level("DEBUG"):
                await init_mcp(agent)
            assert "sandbox" not in agent._mcp_manager.servers

            memory_keyring = _MemoryKeyring()
            oauth_state = _OAuthServerState()
            original_app = mcp_http._bearer_app
            monkeypatch.setattr(oauth, "keyring", memory_keyring)
            monkeypatch.setattr(
                mcp_http,
                "_bearer_app",
                lambda fixed: _oauth_app(oauth_state, fixed, original_app(fixed)),
            )
            monkeypatch.setattr(webbrowser, "open", oauth_state.browser)
            with caplog.at_level("DEBUG"):
                with bearer_mcp_server("kt-it-oauth-inner") as oauth_base:
                    oauth_config = MCPServerConfig(
                        name="oauth",
                        transport="streamable_http",
                        url=f"{oauth_base}/mcp",
                        connect_timeout=20,
                    )
                    first = MCPClientManager()
                    first_info = await first.connect(oauth_config)
                    assert first_info.status == "connected"
                    assert [t["name"] for t in first_info.tools] == ["echo"]
                    assert (
                        await first.call_tool("oauth", "echo", {"text": "hi"})
                        == "echo: hi"
                    )
                    assert oauth_state.browser_error is None
                    assert len(oauth_state.browser_urls) == 1
                    assert len(oauth_state.registrations) == 1
                    assert oauth_state.grants == ["authorization_code"]
                    params = oauth_state.authorization_params
                    assert params["response_type"] == ["code"]
                    assert params["code_challenge_method"] == ["S256"]
                    assert params["client_id"] == [oauth_state.client_id]
                    assert len(params["code_challenge"][0]) >= 43
                    assert b"200 OK" in oauth_state.callback_response
                    assert set(oauth_state.used_tokens) == {
                        oauth_state.access_tokens[0]
                    }
                    await first.disconnect("oauth")

                    second = MCPClientManager()
                    second_info = await second.connect(oauth_config)
                    assert second_info.status == "connected"
                    assert (
                        await second.call_tool("oauth", "echo", {"text": "reuse"})
                        == "echo: reuse"
                    )
                    assert len(oauth_state.browser_urls) == 1
                    assert len(oauth_state.registrations) == 1
                    assert oauth_state.grants == ["authorization_code"]
                    assert oauth_state.used_tokens[-1] == oauth_state.access_tokens[0]

                    await asyncio.sleep(oauth_state.initial_expires_in + 0.2)
                    assert (
                        await second.call_tool("oauth", "echo", {"text": "refresh"})
                        == "echo: refresh"
                    )
                    assert len(oauth_state.browser_urls) == 1
                    assert oauth_state.grants == [
                        "authorization_code",
                        "refresh_token",
                    ]
                    assert oauth_state.used_tokens[-1] == oauth_state.access_tokens[1]
                    await second.disconnect("oauth")

                    third = MCPClientManager()
                    third_info = await third.connect(oauth_config)
                    assert third_info.status == "connected"
                    assert (
                        await third.call_tool("oauth", "echo", {"text": "reused"})
                        == "echo: reused"
                    )
                    assert len(oauth_state.browser_urls) == 1
                    assert oauth_state.used_tokens[-1] == oauth_state.access_tokens[1]

                    await asyncio.sleep(oauth_state.refresh_expires_in + 0.2)
                    assert (
                        await third.call_tool("oauth", "echo", {"text": "again"})
                        == "echo: again"
                    )
                    assert len(oauth_state.browser_urls) == 1
                    assert len(oauth_state.registrations) == 1
                    assert oauth_state.grants == [
                        "authorization_code",
                        "refresh_token",
                        "refresh_token",
                    ]
                    assert oauth_state.used_tokens[-1] == oauth_state.access_tokens[2]
                    assert memory_keyring.items
                    await third.shutdown()
                    oauth_state.protect_calls_only = True
                    oauth_config.name = "late"
                    late = MCPClientManager()
                    await late.connect(oauth_config)
                    assert len(oauth_state.browser_urls) == 1
                    replies = await asyncio.gather(
                        late.call_tool("late", "echo", {"text": "late"}),
                        late.call_tool("late", "echo", {"text": "parallel"}),
                    )
                    assert replies == ["echo: late", "echo: parallel"]
                    assert len(oauth_state.browser_urls) == 2
                    await late.shutdown()
                    oauth_state.protect_calls_only = False
                    saved = tmp_path / "oauth.kohakutr"
                    oauth_state.initial_expires_in = 3600
                    cfg = AgentConfig(
                        name="resume-test",
                        mcp_servers=[
                            dict(
                                name="snapshot",
                                transport="streamable_http",
                                url=oauth_config.url,
                            )
                        ],
                    )
                    async with Terrarium() as engine:
                        worker = await engine.add_creature(
                            cfg, session=saved, io="headless", llm=ScriptedLLM(["ok"])
                        )
                        await wait_until(
                            lambda: (
                                info := worker.agent._mcp_manager.servers.get(
                                    "snapshot"
                                )
                            )
                            and info.status == "connected",
                            what="the server of the creature",
                        )
                        assert (
                            await worker.agent._mcp_manager.call_tool(
                                "snapshot", "echo", {"text": "create"}
                            )
                            == "echo: create"
                        )
                    count = len(oauth_state.browser_urls)
                    grants = len(oauth_state.grants)
                    for key, value in memory_keyring.items.items():
                        record = json.loads(value)
                        if (
                            record["token"]["access_token"]
                            == oauth_state.current_access
                        ):
                            record["expires"] = 1
                            memory_keyring.items[key] = json.dumps(record)
                    monkeypatch.setattr(oauth, "_live", {})
                    async with Terrarium() as engine:
                        await engine.adopt_session(str(saved), llm=ScriptedLLM(["ok"]))
                        (worker,) = engine.list_creatures()
                        await wait_until(
                            lambda: (
                                info := worker.agent._mcp_manager.servers.get(
                                    "snapshot"
                                )
                            )
                            and info.status == "connected",
                            what="the server of the creature",
                        )
                        assert (
                            await worker.agent._mcp_manager.call_tool(
                                "snapshot", "echo", {"text": "resume"}
                            )
                            == "echo: resume"
                        )
                    assert oauth_state.grants[grants:] == ["refresh_token"]
                    assert len(oauth_state.browser_urls) == count
                    monkeypatch.setattr(webbrowser, "open", lambda url: False)
                    oauth_config.name = "denied"
                    with pytest.raises(MCPConnectionError, match="401"):
                        await third.connect(oauth_config)
                    await second.shutdown()
                    await first.shutdown()

            rendered = "\n".join(
                ColoredFormatter(use_color=False).format(r) for r in caplog.records
            )
            assert token not in rendered
            assert "HTTP 401 Unauthorized" in rendered
            assert unset in rendered
            assert oauth_state.code not in rendered
            for secret in oauth_state.access_tokens + oauth_state.refresh_tokens:
                assert secret not in rendered
            await manager.shutdown()

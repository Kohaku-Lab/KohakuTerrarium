# mcp/

MCP (Model Context Protocol) client integration. Lets agents talk to
external MCP servers without injecting their tools directly into the
agent's tool list; agents reach MCP servers through six meta-tools
(`mcp_list`, `mcp_call`, `mcp_list_resources`, `mcp_read_resource`,
`mcp_connect`, `mcp_disconnect`).

## Responsibility

Owns the client-side connection manager for stdio + HTTP MCP servers,
and the meta-tool shims that route the agent's tool calls to the right
session. Does NOT try to mirror MCP tools as native framework tools; the
meta-tool indirection keeps the agent's tool list short and makes MCP
failures contained.

## Streamable HTTP authorization

Install `kohakuterrarium[keychain]` with a working keyring backend to use
browser OAuth. Configure the server as usual, without a login command or flag:

```yaml
mcp_servers:
  - name: example
    transport: streamable_http
    url: https://example.com/mcp
```

The SDK can request authorization at connection time or on a later tool call.
The browser and loopback callback run on the KT host, not on a remote viewer's
device. Only configure trusted servers. On a shared host, users who can run the
same configuration can use the host's saved grant. Tunnels do not forward the
callback automatically. Explicit `Authorization`, `Cookie`, `X-API-Key` or
`Host` headers bypass automatic authorization, as do URLs containing queries.
Use HTTPS except for loopback development servers.

Matching clients on one event loop share an SDK provider, not their MCP
sessions. Cross-process refresh is best effort. `kt mcp logout example --agent
./my-agent` forgets the local credentials; omit `--agent` for global entries.
Restart active sessions to disconnect. Logout does not revoke a grant remotely.

`oauth.py` restores the issuer metadata, the expiry and the issuer a kept token belongs
to, and preserves non-rotated refresh tokens ([SDK #2270](https://github.com/modelcontextprotocol/python-sdk/issues/2270)).
`callback.py` owns the browser interaction and loopback listener.

## Versions of the SDK

KT works with `mcp` 1.30 and later 1.x, and with 2.x from 2.3 on: the ones before lose
answers over 1 MB. A difference is named in `sdk.py` and nowhere else; the tests around
MCP run with either. As a client KT begins with `initialize` in both (protocol
2025-11-25). As a server on 2.x it also answers clients that speak 2026-07-28 without a
handshake.

## Files

| File          | Responsibility                                                                                                                                        |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py` | Package docstring                                                                                                                                     |
| `client.py`   | `MCPClientManager`: one connection per server, its tools, calls, pictures and long answers; `MCPServerInfo`; how long a first start may take |
| `entry/`      | What a user writes: `server` (`MCPServerConfig`, expands `${VAR}`), `pasted` (what a README gives), `checked` (a new one as it is kept); the shapes other programs write are read by `core/config/mcp_shapes.py` |
| `connect/`    | How a connection is made: `owner` (the task that holds it), `program` (environment, folder, last words of a stdio server), `ways` (the two transports over HTTP, one after the other) |
| `answers.py`  | A result as text, pictures and saved files |
| `parameters.py` | The parameters of a tool as lines for the model |
| `refused.py`  | A failure as one of KT's known reasons, for the chat |
| `diagnose.py` | `HandshakeObserver` (fail fast on an HTTP error or refused connection during the handshake), `explain_failure` / `explain_timeout`: one typed `MCPError` naming the root cause |
| `listing.py`  | Bounded text helpers, pagination bounds, server-instruction caps, and casefold keyword ranking for `mcp_list`                                                   |
| `sdk.py`      | What the library `mcp` spells differently in 1.x and 2.x: its HTTP library, the names of fields, errors, sign-in answers, the low-level server |
| `transports.py` | `MCP_TRANSPORT_NAMES` / `MCP_TRANSPORT_CHOICES` / `MCPTransportName`: the transport list the API, `kt config mcp`, rich CLI, ktui and web UI share; `normalize_mcp_transport`, `parse_transport`, `choice_for_transport` |
| `tools.py`    | Six builtin tools (`@register_builtin`): `mcp_list`, `mcp_call`, `mcp_list_resources`, `mcp_read_resource`, `mcp_connect`, `mcp_disconnect`                                                    |

## Dependency direction

Imported by: `core/agent/mcp.py` and `core/agent/mcp_start.py` (which follows, from turn
to turn, the servers that `core/config/creature_servers.py` finds for the creature), `studio/identity/mcp/`, `builtins/tool_catalog`
(via `tools.py` at import time).

Imports: `mcp` SDK (optional runtime dep), `builtins.tool_catalog`
(`register_builtin`), `modules/tool/base`, `utils/logging`.

`mcp` (the SDK package) imports are deferred inside `connect()` so the
framework starts without it installed; only agents that configure MCP
servers need the dep.

## Key entry points

- `MCPClientManager()`: owns connections, tools, sessions
- `MCPClientManager.connect(MCPServerConfig)`: open session, discover tools
- `MCPClientManager.call_tool(server, name, args)`: dispatch
- `MCPClientManager.list_resources(server)` / `read_resource(server, uri)`:
  fetched on demand on the same session, never at connect
- `MCPListTool` / `MCPCallTool` / `MCPListResourcesTool` /
  `MCPReadResourceTool` / `MCPConnectTool` / `MCPDisconnectTool`
  (in `tools.py`): the meta-tools the agent uses

## Notes

- Tool names exposed to the LLM stay short (`mcp_list`, `mcp_call`); the
  LLM first calls `mcp_list`, then `mcp_call` with the right
  `server`/`tool`/`args`. This keeps the system prompt small even with
  dozens of MCP tools available.
- `MCPClientManager._lock` serializes connect / disconnect; call_tool does
  not take the lock, so parallel tool calls work.
- Transport support: `stdio` (local process), `streamable_http` (modern HTTP MCP), and legacy `http`/`sse` SSE endpoints.
  The `transport` field on `MCPServerConfig` selects which; `http` is normalized to legacy SSE.
- The manager is attached to `Agent._mcp_manager`; `tools.py:_get_mcp_manager`
  reads it from the tool's `context.agent` at call time.

## See also

- `../core/agent/mcp.py`: makes and attaches the manager; `mcp_start.py` connects beside the start of the agent
- `../builtins/tools/`: meta-tools live alongside other builtins once
  `tools.py` is imported

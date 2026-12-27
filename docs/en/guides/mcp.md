---
title: MCP
summary: Connect Model Context Protocol servers (stdio / SSE / streamable HTTP) and surface their tools to your creatures.
tags:
  - guides
  - mcp
  - integration
---

# MCP

To expose KT's own tools and local delegation to external clients, see the [MCP server guide](mcp-server.md).

For readers connecting MCP (Model Context Protocol) servers to a creature.

MCP is a client-server protocol that exposes tools (and other primitives) over stdio or HTTP. KohakuTerrarium is the client: you register a server in config, the framework spawns the subprocess or opens the HTTP session, and the server's tools become callable from the agent through a small set of meta-tools.

Concept primer: [tool](../concepts/modules/tool.md). MCP tools are "just tools," surfaced dynamically.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Add a server for every creature | Settings → **MCP Servers** | `ctrl+k` → **MCP servers** | `kt config mcp add` |
| See whether it works | Settings → **MCP Servers** → **Test** | `ctrl+k` → **MCP servers** → the server → **test it** | `kt config mcp test <name>` |
| Change or remove it | Settings → **MCP Servers** → the server | `ctrl+k` → **MCP servers** | `kt config mcp edit <name>`, `kt config mcp delete <name>` |
| See which servers a creature has, and how they stand | The session's **Settings** → **Tools & Plugins** → **MCP servers** | **Settings** → **Its MCP servers** | `kt mcp list --agent <path>` |
| Leave one out for one running creature | The same list: its switch | The same list: space | `/module disable mcp/<name>` in the chat |
| Give a server to one running creature, its session or its project | The same list → **Add an MCP server** → **For whom?** | The same list → **+ add an MCP server** | |
| See and change the servers of a project | The project in the sidebar → **⋯** → **MCP servers** | | |
| Give a server to a creature for good, or leave one out | **Studio** → the creature → **What it is made of** → **+** at **Tools** → **Connect MCP**, or the server → **Use it** | | `mcp_servers:` in its config |

A running creature follows the servers of your settings: from its next message on it has
what you added and changed, and no longer what you removed. Those in its own config are
read when its session is opened.

## For whom a server is

The settings of a session have a list of the servers of each creature. Every server says
whence it is and has a switch. On a phone the list is under **Tools & Plugins** of the
session. **Add an MCP server** takes what you would paste in Settings and asks for whom
it is:

| For whom | Who has it |
|---|---|
| Only this creature, in this conversation | This creature, until you remove the server or the session ends for good |
| Every creature in this conversation | All that are in it, and those that join it or are started there later |
| Every conversation of this project | Every session that works in the folder of the project or in one below it, new ones too |
| Every creature | The same as **Settings** → **MCP Servers** |

- **One name, several places.** The first of these counts: the creature in this session,
  the session, the project, the config of the creature, every creature. The same holds
  when one of them turns the server off.
- **To change for whom it is,** click the grey words beside its name. For a server from
  the config of the creature they lead to Studio.
- **A switch** is for this creature only. Off, KT ends its connection and it can no
  longer call the tools of the server; its sub-agents cannot either. While the creature
  works, that happens with the next message.

Switches and the servers of a creature and of a session are kept with the session: after
a restart, in a fork, and when the creature is started anew. When a session takes
another one in, its creatures share the servers of both. Of two different servers with one
name its own stays, and the creatures of the other keep theirs for themselves. A key in such a server
is kept beside your other keys and not in the session file, so whoever gets the file does
not get the key.

The list of a project also has the servers for every creature, with a switch that is for
the whole project. It is kept in `projects.json` in the config folder of KT, never in the
folder of the project. [Which project](sessions.md#projects) a session belongs to is
decided as in the sidebar; one that moves to another project has the servers of that one
from its next message on. For a project on another machine the list is kept there, and the
servers start there. Removing a project from the sidebar removes its list as well, except
one that another machine keeps.

In a config, `enabled: false` says the same. An entry with only the name and `enabled`
is about the server of that name in your settings or in the config it builds on:

```yaml
mcp_servers:
  - {name: filesystem, enabled: false}   # this creature leaves it out
```

In `mcp_servers.yaml`, `enabled: false` turns a server off for every creature, and
`enabled: true` in the config of one turns it on there.

## Paste what the README gives

The README of nearly every server has a block to paste into another program. Paste it as
it is, in Settings, in ktui, at `kt config mcp add`, or in the MCP tab of `/settings` in
[the rich CLI](cli-multi-creature.md). KT reads:

- the JSON for Claude, Cursor, Windsurf, VS Code or Zed, also a part of it and with
  comments, and the TOML of Codex
- a command such as `npx -y @playwright/mcp@latest`, or `claude mcp add ...` and its like
- only an address, such as `https://mcp.deepwiki.com/mcp`

What the README leaves to you, such as `<your key>` or `/path/to/files`, is asked for
before the server is saved. Then KT starts it once and shows how many tools it has, or why it
does not start and what it wrote last.

In a command line the same goes behind the command; a name in front is optional:

```bash
kt config mcp add files npx -y @modelcontextprotocol/server-filesystem /home/me/projects
kt config mcp add https://mcp.deepwiki.com/mcp
```

## Two places to declare servers

### Per-agent

Inside `config.yaml`:

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    connect_timeout: 20
    headers:
      Authorization: "Bearer ${DOCS_API_KEY}"
```

`uvx` is a part of [uv](https://docs.astral.sh/uv/); it fetches the server when it is first started.

`headers` apply to the `sse` and `streamable_http` transports; `env` and `cwd` apply to `stdio`.
`mcp_servers:` also takes a mapping from names, as other programs write it:

```yaml
mcp_servers:
  playwright: {command: npx, args: ["@playwright/mcp@latest"]}
```

Only this creature connects to these servers. `enabled: false` leaves one
out, also [one of your settings](#for-whom-a-server-is).

### Global

In `~/.kohakuterrarium/mcp_servers.yaml`:

```yaml
- name: git
  transport: stdio
  command: uvx
  args: ["mcp-server-git"]

- name: filesystem
  transport: stdio
  command: npx
  args: ["-y", "@modelcontextprotocol/server-filesystem", "/home/me/projects"]
```

Managed interactively:

```bash
kt config mcp list
kt config mcp add              # paste what the README gives; Enter alone asks for each field
kt config mcp test git         # start it once and list its tools
kt config mcp edit git
kt config mcp delete git
```

Global servers reach every creature. A server of the same name in the creature's own config takes the place of the global one.
A creature on a connected machine has the global servers of that machine: choose the machine at the top of
Settings → **MCP Servers**. The file of a session does not hold global servers, so no key of theirs either.

### When they connect

A creature connects to all its servers at the same time, beside its own start: a
session opens, or comes back after a restart, without waiting for them. The first
message waits until they answered, at most 20 seconds or the `connect_timeout` of a
server that is still missing; **Stop** ends the wait. A server that takes longer is
named to the model as still connecting, and its tools join as soon as it answers. With
`npx` or `uvx` the first start downloads the server, which can take minutes.

### Which folder a server works in

A program starts in the working folder of the creature, or in its `cwd`. A server that asks its
client for folders, such as the filesystem server started without one, is given the
working folder too, also after it changed. One with a folder among its `args` keeps to that.
A program gets the environment of KT, for example the proxy, without KT's own variables and without
those that look like a key; name in `env` what it needs: `GITHUB_TOKEN: ${GITHUB_TOKEN}`.

### Under the sandbox

Where the [sandbox](../reference/builtin-plugins.md#sandbox) of the creature is on, its rules
hold for servers: whether the program may start and, on macOS and Linux, where it may write;
for a remote server its address with every redirect. What a server reads or connects to by
itself, no rule holds.

### Keys from the environment

An entry may use `${VAR}` and `${VAR:default}` in `command`, `args`, `env`,
`cwd`, `url` and `headers`, so a token does not have to live in the file:

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

The markers are expanded from the KT process environment each time the entry
is turned into a connection: when a creature starts, when `mcp_connect` names a
registered server, and when Settings → **MCP Servers** → **Test** runs. The file
and the `GET /api/settings/mcp` response keep the raw `${VAR}` text, never the
value. A variable that is not set and has no default stops that server with
`environment variable SANDBOX_TOKEN is not set (used in headers of server
sandbox)` instead of sending the literal `${SANDBOX_TOKEN}`; the creature still
starts without it. `${VAR:}` means "empty when unset". An inline
`mcp_connect` definition written by the model is used as given and is not
expanded.

## Transports

- **stdio**: launches a subprocess (`command` + `args` + `env`). Best for local servers, low latency, isolated-per-agent process lifetime.
- **streamable_http**: opens a modern streamable HTTP session to `url` (usually ending in `/mcp`). This is what current remote servers speak, including FastMCP's `streamable_http_app()`.
- **sse**: opens a legacy SSE session to `url` (usually ending in `/sse`). `http` is the old name of this transport and still works.

Pick stdio for local MCP servers (git, filesystem), `streamable_http` for remote servers, and `sse` only when the server only exposes legacy SSE.
When the server refuses one of the two ways over HTTP, KT tries the other, so a wrong choice between them still connects.

Every editor offers the same three choices: the web page (Settings → **MCP Servers**, both the
Add form and the Edit dialog: "stdio (subprocess)", "Streamable HTTP
(recommended for remote)", "SSE (legacy)"), `kt config mcp add`, and the rich
CLI and ktui settings screens. An existing `http` entry is shown as SSE. The
HTTP API accepts `stdio`, `streamable_http`, `sse` and `http`, and rejects
anything else with `422`.

### Servers with a sign-in

Some remote servers ask for a sign-in in the browser instead of a token. Enter only the address, with
`streamable_http` and without an `Authorization` header: when the server asks, KT opens its sign-in page in the
browser of the computer KT runs on. KT keeps the sign-in in the keychain of the system, so with `pip` this needs
`kohakuterrarium[keychain]`. `kt mcp logout <name>` forgets it.

## How MCP tools reach the LLM

Once a server is connected, KohakuTerrarium surfaces its tools through **meta-tools**:

- `mcp_list`: discover connected servers and tools, search tools, or inspect one tool's parameters and server instructions.
- `mcp_call`: call a specific MCP tool by name with args.
- `mcp_list_resources` / `mcp_read_resource`: find and read a server's resources.
- `mcp_connect` / `mcp_disconnect`: runtime connection management.

A creature that has MCP servers, from its own config or the global ones, gets
`mcp_list` and `mcp_call` by itself, and the two resource tools as soon as a
connected server has resources. A creature without servers gets none of them.
List `mcp_connect` and `mcp_disconnect` under `tools:` for a creature that
manages connections itself.

You may still list the others under `tools:`, for example to set `doc_mode`. To
leave one out, name it in `disable_provider_tools`:

```yaml
disable_provider_tools: [mcp_read_resource]
```

By default (`mcp_tool_listing: compact`), the system prompt gets a bounded
"Available MCP Tools" section: each connected server's name, the first
line of its instructions, how many tools it has and as many of their names as
fit in about 400 characters, and a short discovery guide. Descriptions and parameters stay
out of the prompt; the model discovers them on demand:

- `mcp_list()` returns a bounded overview of connected servers.
- `mcp_list(server="git")` lists that server's tool summaries.
- `mcp_list(query="query sql")` searches server names, tool names, and full
  descriptions across connected servers (or one with `server=`). Tools with every
  word come first; when there is none, those with the most of the words are given.
  `offset` (default 0) / `limit` (default 50, max 200) pages results with a
  total and next-page hint.
- `mcp_list(server="git", tool="git_log")` shows that tool's parameters and
  the server's instructions.

Runtime `mcp_connect` / `mcp_disconnect` refresh the prompt section as
connections change. Set `mcp_tool_listing: full` on the creature to list
every server, tool, and parameter in the prompt; it is
independent of `tool_doc_mode`.

The LLM calls `mcp_call` with `server`, `tool`, and `args`. In the
bracket format that reads:

```
[/mcp_call]
@@server=git
@@tool=git_status
@@args={"repo_path": "."}
[mcp_call/]
```

Swap to `xml` or `native` via [`tool_format`](creatures.md) if preferred. The semantics are the same: `mcp_call` still takes `server`, `tool`, and `args`, and the native function schema now reflects those fields directly.

You don't need to wire each MCP tool individually; the meta-tool approach keeps the controller's tool list compact.

Pictures in a result are shown to the model and in the chat. Sound and other files are saved, and the
model is told where. Text over 96 KB is cut for the model, and the whole of it is saved for it
to read on. A server that says its tools have changed is asked for them again.

Where creatures [ask before changes](asking-before-changes.md), a tool that its server marks with `readOnlyHint` runs
without a question. KT believes the server there; name `mcp_call` in `gated_tools` of `permgate` to be asked every
time.

## Reading resources

Some servers expose readable state and documents as MCP *resources* instead of
tools, for example an editor's current selection. The creature reads them with
two tools:

- `mcp_list_resources(server="unity")` lists resource URIs with their
  descriptions, paged with `offset` / `limit` like `mcp_list`. An entry marked
  `(template)` has `{placeholders}` in its URI to fill in before reading.
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")`
  returns the content as text or a picture; other content is saved to a file.

Both ask the server on every call and use the session that `mcp_call` uses, so a
tool call that selects an editor instance applies to later reads. For a server
that provides no resources they return an error, and its tools keep working.

## Listing connected servers

For a specific agent:

```bash
kt mcp list --agent path/to/creature
```

Prints name, transport, command, URL, args, env keys.

## Programmatic use

<!-- kt-docs: not run: loads an MCP server from the network -->
```python
from kohakuterrarium.mcp import MCPClientManager, MCPServerConfig

manager = MCPClientManager()
await manager.connect(MCPServerConfig(
    name="git",
    transport="stdio",
    command="uvx",
    args=["mcp-server-git"],
))

tools = manager.get_server_tools("git")
result = await manager.call_tool("git", "git_status", {"repo_path": "."})
await manager.disconnect("git")
```

The agent's runtime uses this under the hood.

`call_tool` returns text, or a list of text and image parts
(`kohakuterrarium.llm.message`) when the result has pictures; other binary data is saved, and the text
says where. When the server marks the result as an error it raises
`kohakuterrarium.errors.MCPToolError` with the server's text. `call_tool_result` takes the same
arguments and returns the raw `mcp.types.CallToolResult` (structured content,
images, the `isError` flag) for callers that want to render it themselves.
Both raise `ValueError` when the server is not connected or does not list the
tool. `list_resources(server)` returns a list of dicts (`uri`, `name`,
`description`, `mime_type`, `template`) and `read_resource(server, uri)` returns
the same as `call_tool`; they raise `ValueError` when the server is not connected or provides no
resources. After `connect`, `MCPServerInfo.instructions` holds the instructions the
server sent in its `initialize` result (an empty string when it sent none).
`list_servers()` reports them as `instructions`. In a creature, the "Available
MCP Tools" prompt section shows each server's instructions under its
`### Server: <name>` heading (capped at 4000 characters, with a truncation
marker); a server that sent none adds nothing.

## Troubleshooting

A creature starts without a server that cannot be connected, and a line in its chat names the
server, the reason and what helps.

A failed connect raises one typed error (`kohakuterrarium.errors.MCPConnectionError`,
`MCPTimeoutError` or `MCPCommandNotFoundError`, all `MCPError`) whose message
names the server, its URL (without query string or credentials) and the cause.
The **Test** button, `mcp_connect` and the agent log
show the same text. An HTTP error status or a refused connection ends the
attempt at once instead of waiting for `connect_timeout`. Header values never
appear in messages or logs.

| Message | What to do |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token` (or 403) | The `Authorization` header is missing or wrong. If it uses `${VAR}`, check the variable is set for the KT process. For a server with a sign-in, see [above](#servers-with-a-sign-in). |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | Wrong endpoint path. FastMCP serves streamable HTTP at `/mcp` and SSE at `/sse`. |
| `HTTP 5xx ...; server error: check the MCP server's logs` | The server failed while answering. |
| `cannot connect to <url>: <reason>` | Nothing listens at that host and port, or DNS failed. |
| `TLS handshake with <url> failed: <reason>` | Certificate or TLS problem. |
| `timed out after Ns; last HTTP response was ...` | The server answered but never finished the MCP handshake. |
| `command not found: <command>` | A stdio server whose `command` is not on `PATH`. |
| `the server process exited before the handshake finished` | A stdio server crashed on start. What it wrote last stands below. |
| `timed out after Ns ...; it wrote so far: ...` | A program that did not answer yet. Its first start may still be downloading: test again, or give it a longer `connect_timeout`. |

- **Server not connecting (stdio).** Run `kt config mcp list` to see the resolved command. Try it in a shell first (`uvx mcp-server-git`) and check the server prints its handshake.
- **Tool not found.** KT reads the list again before it says so, and names the tools that are near. `mcp_list(query=...)` searches them.
- **Env vars not substituted.** MCP config supports `${VAR}` and `${VAR:default}`, same as creature configs. The variable must be set in the environment of the process that runs KT (the `kt serve` / `kt app` process for the web UI), not only in your shell.
- **Server crashes mid-session.** The call that was running fails and is not repeated. The next one starts the server again. Check the server's own logs.

## See also

- [Configuration](configuration.md): `mcp_servers:` field.
- [Reference / CLI](../reference/cli.md): `kt config mcp`, `kt mcp list`.
- [Concepts / tool](../concepts/modules/tool.md): why MCP tools aren't treated specially.

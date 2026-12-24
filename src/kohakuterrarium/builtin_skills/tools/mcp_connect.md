---
name: mcp_connect
description: 'Connect to an MCP server by name or definition. Use it when a task needs a server''s tools. Not for calling its tools - use mcp_call.'
category: builtin
tags: [mcp]
---

# mcp_connect

Opens a session to an MCP server so its tools become callable.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| name | string | yes | Registry name, or a name for an inline definition |
| transport | string | no | `stdio`, `streamable_http` or `sse`; default `stdio` with `command`, `streamable_http` with `url` |
| command | string | no | Stdio server command |
| args | array | no | Arguments for the command |
| url | string | no | HTTP server URL |
| env | object | no | Extra environment variables for a stdio server |
| headers | object | no | HTTP headers for a server at `url` |
| connect_timeout | number | no | Seconds to wait for its answer (default 20 with `url`, 180 with `command`) |

## Behavior

- Give either a registry `name`, or `command`/`args` for stdio, or `url` for
  HTTP.
- A registry entry's `${VAR}` markers are filled from the environment; an
  inline definition is used as given.
- Connecting is idempotent; an already-connected server returns success.

## Limits

- Failures are contained to this call and do not affect other servers.

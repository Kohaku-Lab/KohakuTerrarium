---
name: mcp_list
description: 'List MCP servers and tools, search tools, or inspect one tool. Use it to discover what you can call. Not for calling one - use mcp_call.'
category: builtin
tags: [mcp]
---

# mcp_list

Discovers connected MCP servers, their tools, and one tool's parameters.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| server | string | no | Server to list; with `tool`, inspect that tool; with `query`, restrict search |
| tool | string | no | Tool to inspect (requires `server`) |
| query | string | no | Search terms across server, tool name, and full description |
| offset | integer | no | Pagination offset (default 0) |
| limit | integer | no | Page size (default 10, max 50) |

## Behavior

- Omit arguments for a bounded server overview (names, status, tool counts,
  and first-line instructions summaries).
- `server=<name>` lists tool summaries; `server=<name>, tool=<tool>` shows
  the tool's parameters and the server's instructions.
- `query=<words>` searches connected servers' server names, tool names, and
  full descriptions. Terms are casefolded and combined with AND; exact tool
  names rank first, ties keep manager order.
- Listings and searches are paginated and report the total plus the next
  offset.

## Limits

- Server overview, tool summaries, and search hit lines are bounded; long
  descriptions there are truncated.
- Explicit `server` + `tool` detail lists every parameter without pagination
  and keeps full tool and parameter descriptions.
- Error or disconnected servers expose no tools to search or listing.

## Reference

The `query` search reads the live manager metadata on every call; there is
no session index or embedding dependency. `offset` and `limit` apply to the
server overview, server tool listing, and query results (not tool detail);
`limit` clamps to 1..50. Tool details include required markers and
descriptions per parameter, followed by the server's `initialize`
instructions capped at 4000 characters.

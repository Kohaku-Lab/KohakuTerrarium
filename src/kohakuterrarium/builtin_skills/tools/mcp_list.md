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
| query | string | no | Words to look for in server names, tool names and descriptions |
| offset | integer | no | Pagination offset (default 0) |
| limit | integer | no | Page size (default 50, max 200) |

## Behavior

- Omit arguments for a server overview (names, status, tool counts, first
  line of the instructions).
- `server=<name>` lists tool summaries; `server=<name>, tool=<tool>` shows
  every parameter in full, with nested fields, choices and defaults, and the
  server's instructions.
- `query=<words>` searches the connected servers; tools with the most of the
  words come first, so a whole sentence works too.
- Listings and searches report the total and the next offset.

## Limits

- Long descriptions are cut in overviews, listings and searches.
- A server that failed or is disconnected has no tools to list or search. One
  that is still starting says what it wrote last.

## Reference

The `query` search reads the live manager metadata on every call; there is
no session index or embedding dependency. Tools with every word come first, a
tool name that matches before others; when none has every word, those with the
most of them are given. `offset` and `limit` apply to the
server overview, server tool listing, and query results (not tool detail);
`limit` clamps to 1..200. Tool details include required markers and
descriptions per parameter, followed by the server's `initialize`
instructions capped at 4000 characters.

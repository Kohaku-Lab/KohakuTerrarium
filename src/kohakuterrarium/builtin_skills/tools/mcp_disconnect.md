---
name: mcp_disconnect
description: 'Disconnect a connected MCP server by name. Use it when you are done with a server''s tools.'
category: builtin
tags: [mcp]
---

# mcp_disconnect

Closes the session to one MCP server.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| server | string | yes | Connected server name |

## Behavior

- Its tools stop being callable until reconnected.

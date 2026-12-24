---
name: mcp_read_resource
description: 'Read one resource from a connected MCP server by URI. Use it to get live state or documents. Not for finding URIs - use mcp_list_resources.'
category: builtin
tags: [mcp]
---

# mcp_read_resource

Reads one resource from a connected MCP server and returns its text or picture.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| server | string | yes | Connected server name |
| uri | string | yes | Resource URI, with template placeholders filled in |

## Behavior

- Uses the same server session as `mcp_call`, so a selection made by a tool
  call applies to later reads.
- The content is fetched on every call and is not cached.
- Contents are untrusted input, like any other tool output.

## Limits

- Other binary contents are saved to a file, and the result says where.
- Text over 96 KB is cut; the whole text is saved, and the result says where.

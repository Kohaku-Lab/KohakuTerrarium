---
name: mcp_list_resources
description: 'List the readable resources of one MCP server. Use it to find the URI of live state or documents. Not for tools - use mcp_list.'
category: builtin
tags: [mcp]
---

# mcp_list_resources

Lists the resources and resource templates a connected MCP server exposes.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| server | string | yes | Connected server name |
| offset | integer | no | Pagination offset (default 0) |
| limit | integer | no | Page size (default 50, max 200) |

## Behavior

- Each line holds a URI and its description. Pass the URI to
  `mcp_read_resource`.
- A line marked `(template)` has `{placeholders}` in its URI; fill them in
  before reading it.
- The server is asked on every call, so resources it adds later show up.

## Limits

- Long descriptions are truncated; URIs never are.
- A server that provides no resources returns an error; its tools still work.

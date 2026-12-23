---
name: scratchpad
description: 'Read or write session working memory as key-value pairs. Use it to keep plans, findings and progress notes across turns.'
category: builtin
tags: [memory]
---

# scratchpad

The `memory` tool under its former name: stores notes that survive across turns
within the session.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `get`, `set`, `delete`, `list` or `clear` |
| key | string | no | Required for get, set, and delete |
| value | string | no | Required for set |

## Behavior

- Contents persist for the session and are saved with it. After older messages
  are summarized they stand behind the summary word for word.
- For anything the user should see or keep, write a file instead.

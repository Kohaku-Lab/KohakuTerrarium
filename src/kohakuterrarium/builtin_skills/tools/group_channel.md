---
name: group_channel
description: 'Create, change, delete, join or leave channels. Use it to set up broadcast routes between creatures. Not for output wires - use group_wire.'
category: builtin
tags: [group]
---

# group_channel

Manages channels and which members listen or send on them.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `create`, `update`, `delete`, `wire` (join), `unwire` (leave) |
| channel | string | yes | Channel name |
| creature_id | string | no | Whom to wire or unwire (id or name); default you |
| creature_ids | array | no | Several members to wire or unwire in one call |
| direction | string | no | `listen`, `send` or `both`, for `wire` / `unwire` |
| description | string | no | Shown in every member's group section; for `create` / `update` |
| closed | boolean | no | `create` / `update`: only your side adds members |

## Behavior

- You and your team may join any open channel. Others join by themselves:
  tell them the name.
- You change or delete a channel your team made or that only your team uses,
  and may take others off one your team made. They are told.
- A creature's own inbox channel is closed.
- `wire` needs an existing channel; `create` it first. To reach one member
  use `group_send`.
- Refused when it would cut the group in two, unless you are privileged.
- With several members or `both`, the result lists each edge under `edges`.
  A failure stops the call and names the edges already applied.

## Reference

A channel reaches members on every machine. While one of its machines is away the
channel is not changed; the answer says since when.

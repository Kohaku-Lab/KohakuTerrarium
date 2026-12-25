---
name: group_channel
description: 'Create, change, delete, join, leave or read channels. Use it to set up broadcast routes or read earlier messages. Not for output wires - use group_wire.'
category: builtin
tags: [group]
---

# group_channel

Manages channels, who listens or sends on them, and reads what was said.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `create`, `update`, `delete`, `wire` (join), `unwire` (leave), `read` |
| channel | string | yes | Channel name |
| creature_id | string | no | Whom to wire or unwire (id or name); default you |
| creature_ids | array | no | Several members in one call |
| direction | string | no | `listen`, `send` or `both` (default), for `wire` / `unwire` |
| description | string | no | Shown to every member; for `create` / `update` |
| closed | boolean | no | `create` / `update`: only your side adds members |
| limit | integer | no | `read`: default 20 |
| before | string | no | `read` the ones before this message id |
| around | string | no | `read` the ones beside this message id |

## Behavior

- You and your team may join any open channel. Others join by themselves:
  tell them the name.
- You change or delete a channel your team made or that only your team uses,
  and may take others off one your team made. They are told.
- A creature's own inbox channel is closed.
- `create` puts you on it too. `wire` needs an existing channel. For one
  member use `group_send`.
- A new listener gets messages from then on; `read` shows earlier ones. It need not read
  each at once: see `send_channel`.
- Cutting the group in two is refused, unless you are privileged.

## Reference

`read` works on the channels you are on. Without an id it gives the last messages;
with the id of an answered message it shows the original. Ids may be short.
A message that settled something has `decision` in its tag.
Pictures and files are given by name, with the path to open them with `read` when
the group is on one machine.

A channel reaches members on every machine. While one of its machines is away,
`delete` is done there when it is back (`later`); other changes are not made, and the
answer says since when. `read` takes the messages of all
its machines, from before a restart too, and names a machine it could not ask.

With several members or `both`, the result lists each edge under `edges`. A failure
stops the call and names the edges already applied.

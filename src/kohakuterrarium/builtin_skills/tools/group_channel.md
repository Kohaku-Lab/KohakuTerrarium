---
name: group_channel
description: 'Create, change, delete, join, leave or read channels. Use it to open a room where several talk, or to read what was said. Not for output wires - use group_wire.'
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

- `create` puts you on it too. Once it exists, `channels` of `group_add_node` or `wire`
  add the others.
- Creatures outside your team join by themselves: tell them the name. You may take
  them off a channel your team made; they are told.
- You change or delete a channel your team made or that only your team uses.
- A new listener gets what is unanswered too; `read` shows all.
- Cutting the group in two is refused, unless you are privileged.

## Reference

A creature's own inbox channel is closed.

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

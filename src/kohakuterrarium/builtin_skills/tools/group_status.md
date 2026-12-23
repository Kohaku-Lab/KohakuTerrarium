---
name: group_status
description: 'List your group: members, whose they are, channels, wires, room to grow. Use it before you dispatch work or change the group.'
category: builtin
tags: [group]
---

# group_status

Reports the current graph as the engine sees it.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| include_history | boolean | no | Recent messages of the channels you are on |
| history_limit | integer | no | Messages per channel, default 10 |
| include_spawnable | boolean | no | List the creatures `group_add_node` can spawn, default true |

## Behavior

- Text in sections: Members, Channels, Output wiring, Recent messages,
  Outside the group, Spawnable. A section that does not apply is absent.
- `idle` waits for work, `busy` is in a turn, `stopped` and `not_started` do
  not run, `error` failed.
- `child of <name>` names the creature that spawned a member.
- A channel line reads `senders → listeners`, with who made it and whether it
  is closed. An output wire ends with the `[edge_id]` that `group_wire` takes
  to remove it.
- It sees this machine only. When the group has more creatures on others, the
  report starts with `INCOMPLETE` and names those machines and the channels
  to them.
- A snapshot, not a subscription. Do not poll it.

---
name: group_kill_node
description: 'Stop a stuck member of your team and mark it killed. Use it when it hangs.'
category: builtin
tags: [group]
---

# group_kill_node

Stops a creature and shows it as killed.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- It stays in the graph; `group_start_node` starts it again.

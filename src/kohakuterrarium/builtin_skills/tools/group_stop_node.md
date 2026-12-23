---
name: group_stop_node
description: 'Stop a member of your team and keep it. Use it to end its work for now; group_start_node brings it back.'
category: builtin
tags: [group]
---

# group_stop_node

Stops a creature, leaving it in the graph.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- Its wiring survives; it does nothing until started again.
- In-flight work is cancelled.

---
name: group_stop_node
description: 'Stop a running member without removing it. Use it to halt a member you may restart later. Not for permanent removal - use group_remove_node.'
category: builtin
tags: [group]
---

# group_stop_node

Stops a member, leaving it in the graph.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- Its wiring survives; it simply stops acting until restarted.
- In-flight work is cancelled.

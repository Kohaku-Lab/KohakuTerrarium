---
name: group_start_node
description: 'Start a stopped member of your team. Use it to put it back to work.'
category: builtin
tags: [group]
---

# group_start_node

Starts a creature that is in the graph but not running.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- An already running member is refused.

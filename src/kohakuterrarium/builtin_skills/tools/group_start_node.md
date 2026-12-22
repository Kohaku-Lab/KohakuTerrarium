---
name: group_start_node
description: 'Start a stopped member of your group. Use it to bring a stopped member back to work. Not for adding a new one - use group_spawn_child.'
category: builtin
tags: [group]
---

# group_start_node

Starts a member that is registered but not running.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- Starting an already-running member is a no-op.

---
name: group_resume_node
description: 'Resume a paused member of your team. Use it to let it take turns again, queued messages first.'
category: builtin
tags: [group]
---

# group_resume_node

Lets a paused creature take turns again.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- What arrived while it was paused is handled first.

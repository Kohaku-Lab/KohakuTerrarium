---
name: group_pause_node
description: 'Hold a member of your team: messages queue, no new turns. Use it for a short wait.'
category: builtin
tags: [group]
---

# group_pause_node

Keeps a creature running without letting it take turns.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |

## Behavior

- A turn already under way finishes.
- `group_resume_node` lets it go on.

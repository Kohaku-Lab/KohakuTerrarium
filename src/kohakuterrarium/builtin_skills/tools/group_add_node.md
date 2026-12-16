---
name: group_add_node
description: 'Spawn without a task or implicit parent wire. Use it with group_wire before group_send for automatic turn-end replies.'
category: builtin
tags: [group]
---

# group_add_node

Adds a new creature to your graph and links it to you as its parent.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| config_path | string | yes | Creature folder or `@pkg/...` reference |
| name | string | no | Runtime name; defaults to the config's |
| llm | string | no | Model selector; defaults to the config's model, else yours |
| pwd | string | no | Working directory; defaults to yours |

## Behavior

- Neither spawn tool adds an implicit parent wire. Check `group_status`
  for existing edges from the child's `output_wiring`. `group_send` works
  directly by name. For an immediate task use `group_spawn_child` and ask
  the child to reply via `group_send`.
- Spawning is refused once the graph reaches its population cap; remove a
  member first.
- Spawned creatures are never privileged.

---
name: group_remove_node
description: 'Remove a member of your team for good. Use it when nobody needs it any more. Not for stopping one for now - use group_control_node.'
category: builtin
tags: [group]
---

# group_remove_node

Removes a creature and its edges from the graph.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |
| subtree | boolean | no | Also remove every creature below it; default false |

## Behavior

- A member that has finished waits at no cost, with all it knows. A removed one is gone.
- The creatures it spawned and the channels it made go to the creature that
  spawned it; the result names them under `handed_over`.
- You remove your own team. A privileged creature removes any member that is
  not privileged.
- Refused when it would cut the group in two, unless you are privileged. Each
  side then gets its own session.

## Reference

The copy of the Git project that a bud worked in goes with it, unless it holds
changes that are nowhere else: then `copies_that_stay` names its folder and branch.

A member on another machine is removed the same way. While that machine is away it is
gone for your team at once, and `later` says that it stops when the machine is back.
Children on such a machine are handed over then, too.

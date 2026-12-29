---
name: group_control_node
description: 'Start, stop, pause, resume or kill a member of your team. Use it to hold one back for now, to end its work and keep it, or to bring it back.'
category: builtin
tags: [group]
---

# group_control_node

Changes whether a creature works, leaving it and its wiring in the graph.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| creature_id | string | yes | Creature id or name |
| action | string | yes | `pause`, `resume`, `stop`, `start` or `kill` |

## Behavior

| Action | Effect |
| --- | --- |
| pause | A turn under way finishes, then messages queue and no new turn begins |
| resume | A paused one takes turns again, what arrived meanwhile first |
| stop | Its work is cancelled; it does nothing until started |
| start | A stopped or killed one runs again |
| kill | Stops one that hangs and shows it as killed |

- An action that changes nothing is refused: starting a running member, for one.
- You control your own team. A privileged creature controls any member that is
  not privileged.

## Reference

A member on another machine is changed the same way. While that machine is away, `pause`,
`stop` and `kill` count at once and are done there when it is back; `later` in the answer
says so. `start` takes back a stop or kill that waits like this, `resume` a pause; with
nothing to take back they are refused until then.

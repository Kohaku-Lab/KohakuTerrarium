---
name: group_wire
description: 'Add or remove an output wire: a creature''s turn-end text goes to another by itself. Use it for steps in a fixed order. Not for talk - use group_channel.'
category: builtin
tags: [group]
---

# group_wire

Manages output wiring: an edge that delivers one creature's turn-end output to
another automatically.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `add` or `remove` |
| from | string | no | Source creature name or id; defaults to you |
| to | string | on add | Recipient creature name or id |
| edge_id | string | on remove | Edge returned by `add` |
| with_content | boolean | no | Default true; false sends a lifecycle ping only |
| prompt | string | no | Template the receiver sees around the content |
| prompt_format | string | no | `simple` (default) or `jinja` |
| allow_self_trigger | boolean | no | Let a creature wire to itself; default false |

## Behavior

- From you or your team, to your team, your creator or a privileged one. A
  privileged creature wires any.
- For steps in a row, spawn each without a task, wire each to the next, then send the
  first piece to the first; wire the last to yourself to read what comes out. The text of
  every later turn goes on; what depends on a choice goes on a channel. Pieces that
  arrive while one works are read together and go on as one text.

## Reference

`action="remove"` takes `from` and the `edge_id` that `add` returned or `group_status`
shows. Without `from` it searches your own outgoing wires. A wire that ends at your team
can be removed, too.

A member on another machine is wired the same way. While that machine is away
nothing changes; the answer says since when.

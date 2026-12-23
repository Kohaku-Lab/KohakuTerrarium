---
name: group_wire
description: 'Add or remove an output wire: a creature''s turn-end text goes to another. Use it to build pipelines. Not for channels - use group_channel.'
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
  wire that ends at your team can be removed. A privileged creature wires any.
- To receive the first reply, spawn without a task, add a wire `from` the
  child `to` yourself, then dispatch with `group_send`. A wire delivers
  future turn-end text, not a live stdout stream.
- To remove that wire, supply `action="remove"`, `from=child` and the
  returned `edge_id`. Omitting `from` searches your own outgoing wires.
- Wiring suits an unconditional hand-off. A conditional one belongs on a
  channel, because a wire cannot branch.
- Arrivals are tagged `[output-wire from <source>]`.

## Reference

A member on another machine is wired the same way. While that machine is away
nothing changes; the answer says since when.

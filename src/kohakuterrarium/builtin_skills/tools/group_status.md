---
name: group_status
description: 'List your group: members, whose they are, channels, wires, room to grow. Use it before you dispatch work or change the group.'
category: builtin
tags: [group]
---

# group_status

Reports the current graph as the engine sees it.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| include_history | boolean | no | Recent messages of the channels you are on; `group_channel` reads earlier ones |
| history_limit | integer | no | Per channel, default 10 |
| include_spawnable | boolean | no | List the creatures `group_add_node` can spawn, default true |
| models | string | no | What `llm` of `group_add_node` takes: `all`, or words of a name |

## Behavior

- Text in sections: Members, Channels, Output wiring, Recent messages,
  Outside the group, Spawnable, Machines, Models. One that does not apply is absent.
- `idle` waits for work, with all it knows, and says for how long after some minutes.
  `busy` is in a turn, `stopped` and `not_started` do not run, `error` failed.
- `child of <name>` names the creature that spawned a member.
- A channel line reads `senders → listeners`, with who made it, whether it is
  closed, and when somebody last wrote there since the server started. A privileged
  creature sends on it without being named there.
- An output wire ends with the `[edge_id]` that `group_wire` takes to remove it.
- A snapshot: news of your team comes to you by itself.

## Reference

A group on several machines is listed whole: `on <machine>` marks a member that runs
elsewhere. Of a machine that is away you see since when, and what was known last.
`INCOMPLETE` at the top names machines whose members could not be listed.

A model is listed as `provider/model [@speed=slow|fast,reasoning=low|high]`. What is in
brackets is optional, one value for each: `provider/model@reasoning=high`. Every model
also takes `context=`, the most tokens of its conversation, such as `context=200k`.
Listed are those whose provider has its key or sign-in. `all` leaves out older ones and
counts them; the name of a provider, or any part of a model's name, shows them too. The
models of each connected machine have a section of their own.

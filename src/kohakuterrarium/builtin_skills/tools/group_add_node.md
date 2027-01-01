---
name: group_add_node
description: 'Spawn a creature that stays and works beside you. Use it for work that goes on or splits up, or views that should meet. Not for one answer - use a sub-agent.'
category: builtin
tags: [group]
---

# group_add_node

Adds a creature to your graph; it and what it spawns are your team.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| config_path | string | this or `bud_of` | Such as `@kt-biome/creatures/general`; `group_status` lists them |
| bud_of | string | this or `config_path` | Begin as a copy of this one of your team, or of you |
| name | string | no | Runtime name; defaults to the config's |
| task | string | no | First message, once it is on its channels |
| channels | array | no | Existing channels it shares with those whose work touches its own |
| spawn_limit | integer | no | Creatures it may have below it, 0 for none |
| llm | string | no | Default: the config's, else yours; see `models` of `group_status` |
| pwd | string | no | Working directory; defaults to yours |
| machine | string | no | Run it on this one; `group_status` lists them |

## Behavior

- It works while you go on or end your turn. How `task` ended you hear once,
  whoever gets the result; also when it fails or is cut by a restart. Say in `task` who
  gets the result, if not you.
- It takes your plugin policies, such as approval, and is never privileged.
- Without `task` it waits; your first message says its part, on a channel for all at
  once: `@ann speaks for the users, @bo ...`.
- With `bud_of` it knows the whole conversation, so `task` says only what is new.

## Reference

`llm` is written `provider/model@option=value,other=value`, the options as you like. One
that cannot be used starts nothing, and the answer names the closest ones.

When a team is full, nothing is started: remove a member that nobody needs, or ask
your creator or the user for more.

A recipe may say how many creatures it plans for. A group can have more; `group_size`
in the result then tells both numbers.

The result says how many live below you (`team_size`) and how many may live below
the new one (`spawn_limit`). A limit counts every living creature below one: children
and theirs. A privileged creature has none. The creatures it spawns may have 16 each,
theirs 8, then 4, 2, 1 and 0: `first` (16) times `ratio` (0.5) once for each further
generation. `spawn:` in the config of the topmost creature sets `first`, a number or
`unlimited`, and `ratio`, from 0 to 1, for its whole line; the user sets them for
every line in Settings. `limit` there is the number for one creature. The config
of a spawned creature and `spawn_limit` only lower it; the user can raise it.

A creature made with `bud_of` has the model, tools, settings, notes and conversation
of the first one; running jobs, timers and Drives stay with that. It works in a copy
of the Git project on a branch of its own; the result has its `pwd` and `branch`, and
`git merge` brings its commits to you. Outside a Git project, or when `pwd` is the
folder of the first one, both work in the same folder: the choice for one that changes
no files, since a copy is the whole project once more. The copy goes when the creature is
removed, unless it holds changes that are nowhere else. It listens and sends on the
same channels and has none of the output wires. `llm` does not go with it, and
`machine` only when it is the one that creature runs on. A creature run by another
program, such as Claude Code, cannot be copied.

`machine` exists only where KohakuTerrarium connects several. There:

- The creature's folder and the ones it builds on are sent along.
  A `@pkg/...` config must be installed on that machine. Files outside the folder,
  your working directory included, are not sent.
- When `pwd` does not exist here, the creature starts and `folder` in the result says so:
  make the folder before it works there.
- `pwd` is an absolute path on that machine. Without one it works in the machine's
  own default folder, not in yours.
- Your model choice and plugin policies go along; the machine uses its own keys and
  those the host lends it. `group_status` with `models` lists what works on each.
- It is a full member of your team, and counts in every limit.
- While the machine is away or the host cannot be asked, nothing is started, and
  it is not started later either. Call again when `group_status` lists it.

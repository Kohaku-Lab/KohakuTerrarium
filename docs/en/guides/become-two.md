---
title: One creature becomes two
summary: "Make a second creature that knows everything the first one knows, let both go their own way, and take the second one back."
tags:
  - guides
  - terrarium
  - sessions
---

# One creature becomes two

A creature that has read a project for an hour knows it. When there is a second thing to do with that
knowledge, let the creature become two. The new one, its **bud**, has the same conversation, the same
settings and the same notes, stands in the same team, and goes its own way from there. The first one is not
interrupted, not even in the middle of a turn.

## Make a bud

| Where | How |
| --- | --- |
| Page and phone | The menu of the creature → **Become two…** |
| Page, from an earlier answer | The button under that answer. The bud knows everything up to it and nothing after. |
| ktui | `d` on the Graph page, or `/bud` in the conversation. |
| `kt run`, any chat | `/bud [--same] [--name NAME] [what the new one shall do]` |
| Another creature | `group_add_node` with `bud_of`, for itself or a creature of its team. |
| Python | [`engine.bud(...)`](../reference/python.md#terrarium-engine) |
| HTTP | [`POST /api/sessions/{session_id}/creatures/{creature_id}/bud`](../reference/http.md#one-creature-becomes-two) |

The dialog asks for a name, where the new one works, and one line for each of the two. All of it may stay as it
is. Each reads what the other was asked, so when you want one thing in two ways, tell each its way: each makes one.

A bud made while the first one works begins behind its last finished step.

## Where it works

In a Git project the bud gets **a copy of its own**: a worktree on a branch `kt/<its name>`, below
`~/.kohakuterrarium/buds/`. Files that are not committed come along as they are. New files that Git does not know yet
come along up to 200 MB together; the answer says how many stayed behind. What Git ignores, such as installed
packages, is not in the copy.

The bud commits its work and hands it in with a question to you. **Yes** merges the branch into the first folder.
When a creature made the bud, that creature is told the branch instead. The first one hears of your **Yes** or
**No, or not now** with its next message; it is not woken for it.

**The same folder** is the other choice, and the only one outside a Git project, before the first commit, when a
sandbox keeps the creature in its folder, or when its account starts no programs. Both then change the same files.

## What comes along and what does not

| The bud has | It stays with the first one |
| --- | --- |
| The conversation, with its pictures | Jobs and sub-agents that run |
| Model, tools, plugins and their options, prompt sections, approvals, as changed in the session | Messages that wait, timers, wake-ups |
| The notes of `memory`, as they are now | Open questions, Drives |
| The channels it listens to and sends on | Output wires: no result arrives twice |

A money limit of the `budget` plugin holds for the bud too, for it alone: it begins at zero with the limit that was set,
without what you allowed beyond it, and what it costs does not count for the first one. The budget panel of both says
so. A bud that you make of a privileged creature is privileged. One that a creature makes is that creature's child and counts for the
[spawn limits](../concepts/multi-agent/privileged-node.md#how-far-a-team-may-grow).

The model of the bud gets the same system prompt, tools and messages, byte for byte, so that the provider reads
them from its cache. In a small trial with Claude Haiku 5.5 its first request had 15,984 tokens, of which 14,740
came from the cache. Who it is now, and what stayed behind, it is told in a note at the end.

## In the session

Both are in one session file, which stays with the project the first one works in. The shared past is stored once and shown in both conversations; a line in the
conversation of the bud marks where it begins. Search finds a shared message once, and Usage counts its tokens
once, for the first one. Resuming the session brings back both.

The graph shows a dotted line from the first one to its bud. The layer **Who came out of whom** hides it.

- Branching the session from an answer of the shared past gives a session with the first one, without the bud.
- Files changed in the shared past are undone in the conversation of the first one.
- When the first one is removed, the bud keeps its whole past.

## Give back

**Give back to …** in the menu of the bud, `g` on the Graph page of ktui, or `/give-back`: the bud uses one last
turn to write what the first one should know. The first one gets that text as a message, and the bud leaves. Its
conversation stays in the session.

Its copy and its branch go with it when nothing would be lost: everything it changed is merged, or it changed
nothing. Otherwise they stay, and the message says where. A bud you remove yourself always leaves them; `git worktree list`
shows the copies, `git worktree remove <folder>` removes one.

## When it is not possible

- A creature that [another program runs](external-creatures.md), such as Claude Code: the program keeps the
  conversation, and KT would copy only half of it. The same goes for an agent from outside KT.
- A creature without a session has no past to share.
- A machine whose KohakuTerrarium is older has to be updated first.

The bud is always on the machine of the first one.

## See also

- [Terrariums](terrariums.md): teams, channels and output wires.
- [Sessions](sessions.md#going-on-from-the-middle): go on from an answer in a session of its own.
- [Sub-agents](sub-agents.md): `fork`, a helper that knows the conversation and answers once.

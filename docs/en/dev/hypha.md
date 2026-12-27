---
title: Creatures that work elsewhere
summary: How the tools of a creature run at another place while the creature stays here, and what to keep in mind when you add a tool or read its working folder.
tags:
  - dev
  - tools
---

# Creatures that work elsewhere

A creature with `works_at` lives in this process and [works on another
computer](../guides/work-elsewhere.md). Inside the code this is `hypha/`, after the thin threads a fungus
sends far from its body. Users never read that word.

## The idea

KT's own tools are plain Python. So the same classes run at the other place: KT opens one line to a Python
there, sends the source of what is needed into its memory, and each call is one message there and one back.
There is no second copy of any tool, and nothing to install or to update: every line brings the code of the KT
that opens it.

```
executor ── hands.run_of(tool) ──► here │ here with files │ there │ refused
                                                              │
                          pool: one Lead for each place ── Link ── Line ══ ssh │ docker exec │ WebSocket
                                                                              │
                                             there/boot.py ► there/hand.py ► there/calls.py ► the tool
```

## What runs where

`works` of a tool class decides (`hypha/works.py`); the words are in
[Custom modules](../guides/custom-modules.md#where-a-tool-works). A class of KT always says one. A tool from
outside that says none is off, unless `package_tools_here` is set. A class of a package that is built on one of
KT's own does not get the word by that.

`JobExecutor` asks its `hands` after all plugin hooks, sub-agents included. Without a place `hands` is `None`,
which is the whole cost for every other creature. It is a field and no plugin because a hook that fails is
passed over, and the command would then run on this computer.

**An account without commands** gets the tools that run code only where they run there, at a place the
administrator opened. When such a creature comes back, `Agent.work_at` takes them away again, and the executor
refuses whoever still holds one.

**No line, no run.** A call connects once, for up to 20 seconds, or fails. A call that was under way when the
line went fails with "how far it came is not known". Nothing falls back to this computer.

## The working folder

`executor._working_dir` stands for an empty folder of KT's own below `<config>/hypha/places`. Code that nobody
thought of finds nothing in it, in place of a file of the same name here. The folder there is text:
`hands.folder`. So:

- What shows a folder to somebody reads `hands.folder` when there are `hands`.
- What opens a file of the creature asks `hands`: `brought`, `fetch`, `put`, `ask`.
- What the page needs goes through `studio/node/at_place/`: `files_node` of a creature is a text such as
  `at:_host/dev@vps.example`, the page sends it as `place` and `node`, and the operation runs where the
  creature lives.

`hands.project` holds copies of what KT reads of the project for the prompt (context files, skills, sub-agents
of the project). All creatures at one place share that folder, so nobody empties it: a visit removes only what is
gone over there, and copies in `.brought/` that nobody used for a week.

## What comes back

**What comes back is data, not a result of KT.** The other computer may be one that somebody else holds, so
nothing it sends is used as it came. `received.py` has a shape for each question KT asks; `Link.ask` builds a
new answer out of the fields it names, up to their limits, and everything else falls away. A question
without a shape is not asked. Of a tool result that is: text, the exit code, the error, pictures that carry
their bytes, a change of a file, facts about a cut. `hands._result` makes a new `ToolResult` of it.

- **A path of there stays a word.** No such path is opened, written or deleted here. A change carries the place
  it was made at (`change["at"]`), and Undo acts on it only while the creature works there.
- **Whoever opens a path asks where it lives.** `agent.hands` says it of a running creature, `context.resolve_path`
  refuses a path of there in a tool that runs here, and `studio/persistence/resume/folders.require_here` raises for
  a saved session. Without an answer the path is refused, never tried here.
- **What a creature named before stays where it was.** The session keeps in `worked_elsewhere` who ever worked at
  another place. When such a creature works here again, only files in its folder count as files of here; of one
  that left the session none do.
- **Of the project only texts come here** that the model reads: the names in `hypha/there/project.py`, and `.md` files
  of skills and sub-agents (`project.is_readable`). Nothing that KT imports or runs.
- **Nobody looks above the folder that stands for a place.** `config_dir.stands_for_place` says which it is; what
  walks up from a working folder (`project_root`, `project_folders`, the rule files of kt-biome) stops there.
- **No word of a server gets into a command that a user pastes.** `hypha/lines/ssh.py` builds it from the place and what
  `ssh -G` says here. A key is compared before it is kept (`known_host.py`).
- **Names and types are given here:** a copy gets a name made by `safe_name` in a folder made of a hash, and the
  type of a file that the page shows comes from its name, not from there.

A new question needs its shape in `ANSWERS`, `FRAMES` or `TOLD`; `KeyError` says so at the first try.

## The line

A `Line` is two streams of bytes. `hypha/lines/ssh.py` starts the user's own `ssh`, without questions, agent, port or
X forwarding; `hypha/lines/docker.py` starts `docker exec`; `hypha/lines/called.py` takes the WebSocket of a machine that
called. `hypha/lines/python.py` finds a Python from 3.10 on, or brings one, checked by its hash, to
`~/.cache/kohakuterrarium` there.

Frames are a JSON head and bytes behind it (`frames.py`). KT may ask the hand anything, the hand may ask KT only
for source of modules that may travel (`code.py`). Nothing it sends is a request, a path to write to here, or
unlimited in size.

All creatures that work at one place share a line. It stays open for a minute after the last of them. Either side
gives up after the other was silent: KT after 45 seconds, the hand after 60, which ends what still ran for a call.
`pool.Lead` then opens it again by itself (`WAITS_S`) as long as a creature works there, except for a reason in
`FOR_THE_USER`, which no waiting changes. Its state is `again` meanwhile, and `lost` when it stopped trying.
A program that a finished command left behind is not touched.

Stop returns at once here; the other side is told behind it and ends the programs. What writes to files over there
goes through `hypha/there/state.alone`, one at a time for each file: tools, what was sent, the page and Undo.

## What a creature may not get this way

- **A sandbox without network** keeps a creature from starting a child that works at a place it does not work at
  itself (`terrarium/tools/spawn/at_place.py`); the sandbox's list of hosts counts too.
- **A place that is closed to an account**: a creature that worked there comes back without tools of there, has none
  of here instead, and says why (`Hands.closed`, reason `not_open`). Choosing that place is refused.
- **An MCP server that is a program** is left out, however its entry is written.

## A machine that calls

`/hand/<code>` gives a shell script with `hypha/calling/caller.py` in it; the script opens a WebSocket at the same door
(`api/places/door.py`), which lies before the login. The code works once, within five minutes; a caller that was
cut off comes back with a token that only the memory of both sides holds and that travels in a header, not in an
address. A machine lends itself to the account that made its line and to no other. It tells a hash of its
machine id, so that a second computer of the same name gets another name (`callers.json`). The entrance for use from outside passes
these paths and no others of KT to it.

## What to look at when you change something

| You add | Then |
|---|---|
| A built-in tool | Say `works`. A test fails for a list with a tool that says nothing |
| An import at the top of a file tool, `bash` or `python` | It travels, so it must run on Python 3.10 with the standard library, and it makes each new line slower |
| Something that reads `_working_dir` | Look at `hands` first |
| A question before a call | It names the place: `at` in the card of `permgate` and in `ask` |

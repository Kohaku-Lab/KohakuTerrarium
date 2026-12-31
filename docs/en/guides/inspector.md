---
title: Inspector and saved sessions
summary: "Look into a session: every turn on a timeline, what it cost, search in it, compare two, the History page with all saved sessions, and the pages Status and Debug."
tags:
  - guides
  - interface
  - session
  - history
  - debug
  - cost
---

# Inspector and saved sessions

KT keeps everything a session said, did and spent. Four places show it:

| Place | For |
|---|---|
| [**Inspector**](#the-record-of-a-session) | The whole record of a running session, beside its chat |
| [**History**](#history) | All saved sessions, and the same record of each without starting it |
| [**Status**](#status) | How the open session stands: context, tokens, money, jobs |
| [**Debug**](#debug) | Events, logs, the system prompt and tool calls as they happen |

## The record of a session

**Of a running one:** right-click it in the list at the left → **Open inspector**, or press the round button on its row under **Running**. Its tab
says *watch* behind the name and reads on while the session works. **Of a saved one:** **History** → **View**.

Its pages:

### Overview

Name and summary (change both here), the latest exchange, when it began and was last active, turns, tool calls, errors, compactions, tokens
and money, and the largest turns. The column at the left is the **session tree**: what it was forked from, its forks, sessions
joined into it, and agents that plugins ran.

### Trace

<img class="when-light" src="../pictures/trace-light.webp#gh-light-mode-only" alt="The page Trace: four lanes for input, model, tools and sub-agents, and below them a turn with its time, tokens, cost and events" width="800">
<img class="when-dark" src="../pictures/trace-dark.webp#gh-dark-mode-only" alt="The page Trace: four lanes for input, model, tools and sub-agents, and below them a turn with its time, tokens, cost and events" width="800">

A timeline with four lanes: input, model, tools, sub-agents. Choose the scale:

- **seq**: every event is a block of the same width, in order. Shows what happened after what.
- **duration**: real lengths without the pauses. Shows what was slow.
- **time**: when things happened, without the pauses.
- **actual**: the clock, pauses and all. Shows where the session waited.

Drag over a stretch to keep to it, turn the wheel to zoom, double-click to go back. Below stands each turn with its time, tokens, money and number of tools; one opens
to its events, and an event to its input, output, tokens and raw JSON. **Creature**, **Event types**, **Errors only** and the search narrow it down.

### Conversation

All of it to read, each creature and channel, drawn as in the chat with its files and pearls. Under an answer, **Go on from here in a new session**.

### Cost

<img class="when-light" src="../pictures/cost-light.webp#gh-light-mode-only" alt="The page Cost: totals, a bar for each turn, and a table of the turns with tokens and money" width="800">
<img class="when-dark" src="../pictures/cost-dark.webp#gh-dark-mode-only" alt="The page Cost: totals, a bar for each turn, and a table of the turns with tokens and money" width="800">

Money or tokens of each turn as bars, a table of them, and the most expensive ones. For one creature, or **All creatures combined**.
How to spend less: [Cost](cost.md).

### Find

Searches everything in this session by words, by meaning or both. A result leads to its place in the conversation; the small button on it to the turn in
**Trace**. Searching by meaning needs an index, which **Build embeddings** makes. See [History search](history-search.md).

### Drives

The [Drives](goal.md) of the session: each with its goal, who has it, its steps and how it stands.

### Diff

Another session beside this one: the beginning both have, then what was changed and what only one of them has. Made for two forks of one session.

**Export**, at the top, saves the session as Markdown, HTML, JSONL, or as one file [to open in another KT](sessions.md#copying-or-backing-up-sessions). **Resume** goes on with it.

## History

All sessions, the last used first.

<img class="when-light" src="../pictures/history-light.webp#gh-light-mode-only" alt="The page History: six sessions with title, last words, creature, number of turns and folder, and View and Resume on each" width="800">
<img class="when-dark" src="../pictures/history-dark.webp#gh-dark-mode-only" alt="The page History: six sessions with title, last words, creature, number of turns and folder, and View and Resume on each" width="800">

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="A search in History for 3 a.m.: the session found by what was said, with View and Resume" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="A search in History for 3 a.m.: the session found by what was said, with View and Resume" width="536">

- **Search** in titles, summaries and what you and the creatures said. A row found that way shows the place.
- Keep to a project, a month or a creature. **Group by project** puts headings between them.
- The arrow on a row opens its latest exchange.
- **View** reads it without starting it. **Resume** goes on with it, on this or another machine; **Open** leads to one that runs.
- The menu (`···`): **Pin**, **Archive**, rename, the summary, export, a [copy for another account](give-a-copy.md), delete.
- **Select several** to pin, archive or delete them at once.
- **Open a session file** takes one that somebody gave you.

What comes back with a resumed session, and where the files are: [Sessions](sessions.md).

## Status

The third page of a session (`Ctrl+3`).

<img class="when-light" src="../pictures/status-light.webp#gh-light-mode-only" alt="The page Status: the session, tokens and money, the context of each creature with a mark where it compacts, and a table of the creatures" width="800">
<img class="when-dark" src="../pictures/status-dark.webp#gh-dark-mode-only" alt="The page Status: the session, tokens and money, the context of each creature with a mark where it compacts, and a table of the creatures" width="800">

- **Session**: how long it runs, machine, model, provider, id.
- **Usage**: tokens in, cached and out, money, and the context of each creature. The mark on a bar is where it will be compacted.
- **Creatures**: switch the model, its effort and its context length, start, stop, open the chat, make it two, remove it. Those that left stay listed with what they used, and their conversation can be read.
- **Channels**, **Drives**, **Running jobs**.
- **Compactions**: each with what it replaced and the whole summary.

## Debug

The fifth page (`Ctrl+5`), for when a creature does something you did not expect.

<img class="when-light" src="../pictures/debug-light.webp#gh-light-mode-only" alt="The page Debug with the events of a conversation; a row opens to its JSON at the right" width="800">
<img class="when-dark" src="../pictures/debug-dark.webp#gh-dark-mode-only" alt="The page Debug with the events of a conversation; a row opens to its JSON at the right" width="800">

- **Events**: every message of every conversation, filtered by words and kind. A row opens to its JSON.
- **Logs**: what KT and the process of the creatures write, live. Pause it, or download it.
- **Prompt**: the system prompt exactly as the model gets it. **Diff with previous** shows what changed since you last looked.
- **Trace**: the tool and sub-agent calls of a creature, and runs of agents that a plugin started beside it.

**Whole record** opens the inspector.

## See also

- [Cost](cost.md): what all sessions spent.
- [Sessions](sessions.md): files, resume, forks.
- [Reading a session from Python](session-files.md#reading-sessionreader)

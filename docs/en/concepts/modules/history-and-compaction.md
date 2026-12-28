---
title: History & compaction
summary: How the session store doubles as a searchable history, and how non-blocking compaction keeps context in budget.
tags:
  - concepts
  - history
  - compaction
---

# History and compaction

## What it is

Two related systems:

- **History.** The `.kohakutr` session file is simultaneously runtime
  persistence and a searchable knowledge base. Every event gets
  indexed for full-text (FTS5) and, optionally, vector search.
  Agents can query this from inside themselves with the
  `search_history` tool.
- **Compaction.** Long-running creatures blow the context window.
  Auto-compaction summarises old turns in the background without
  pausing the controller, so the agent keeps working while its past
  gets squeezed.

These are two sides of one question: *what do we do with a creature's
accumulated history?*

## Why it exists

### History

Most agent frameworks treat history as transient: it exists for the
current LLM call, maybe gets persisted for "resume," and otherwise
disappears. That throws away a lot of signal. The *same* logged events
can power:

- `kt resume` (rebuild the agent mid-work),
- `kt history search` (a human looks at what happened),
- an agent-side RAG over its own history (`search_history`).

A single store, three consumers.

### Compaction

Context windows grow but never fast enough. Without compaction, a
creature that runs for hours eventually hits the wall. Naive
compaction pauses the agent while it summarises, which in an agent
framework means "the controller is frozen while 50k tokens get turned
into 2k." That is unacceptable for ambient agents.

Non-blocking compaction summarises in a background task and synchronously
splices the result after validating the captured prefix. The splice can
occur during a controller turn and retains pending tool-call announcements
in the live tail; summarisation does not pause the controller.

## How we define it

### Session store shape

`.kohakutr` is a SQLite file (via KohakuVault) with tables for:

- `meta`: session metadata, snapshots, config
- `events`: append-only event log
- `state`: memory notes, counters, per-agent state
- `channels`: message history
- `messages`: what the model had, one row for each change
- `subagents`: conversation snapshots for sub-agents
- `jobs`: tool/subagent execution records

The search index over events is a file of its own in `.kt-search` beside the session:
the words, built by the first search, and vectors when embeddings are built.

### Compaction contract

A creature has a `compact` config block with: `enabled`, `max_tokens`
(or auto-derived), `threshold` (start compaction at N% of budget),
`target` (compact down to N%), `keep_recent_turns` (live zone that is
never summarised), optional `compact_model` (who summarises; without it
the model for compaction in Settings, else the creature's own).

At the end of every turn, if `prompt_tokens >= threshold * max_tokens`,
the compact manager kicks off a background task. `at_most`, a number of tokens,
lets it start earlier than this share of the window. When a compaction leaves
more than two thirds of `at_most`, the context first grows by half again before
the next one.

`when_idle`, a number of tokens and off by default, compacts a conversation once
while its creature is idle, shortly before the provider's cache of it runs out.
The summary is asked for as a next message of the same conversation, so the provider
reads nearly all of the request from its cache, and it only begins when it costs less than
coming back to the whole. Every other compaction goes this way too where it is cheaper than
sending the older part as text. See
[Compact while idle](../../guides/sessions.md#compact-while-idle).

Before each request the manager also checks that the context fits
`max_tokens`. A history rebuilt by an edit, a rerun, a branch switch, a
resume or a switch to a smaller model can be larger than the last measured
prompt; it is then compacted first, and the request waits for the summary.
If the system prompt, the pins and the newest user message alone exceed the
window, the request is sent as it is and the provider's overflow recovery
applies. `enabled: false` turns this check off too.

With an output router configured, each dispatched attempt has one terminal
event, including cancellation before its task starts. `compact_complete`
reports the in-memory splice; the session records the conversation after it, which may
still be pending. See the
[cancellation and terminal-event contract](../impl-notes/non-blocking-compaction.md#cancellation-and-terminal-events)
for cancellation, retry, and round-number semantics.

### The creature's memory

A summary loses detail, so a creature writes down what must stay exact:
the `memory` tool keeps short named notes, and after each compaction they
stand behind the summary word for word. About 2,000 tokens of notes
return whole, the newest first; a longer one returns by its beginning and
the rest by name and first line, which `read` completes. Each says how many
turns ago it was written and edited, and the creature is told that a later
change, in the summary or the messages, holds over a note.

You read, change and delete the same notes in the Memory panel of the web
page, on the Work page of `ktui`, or with `/memory`. The creature is told
what you changed with its next request, and shown a note that changed
under it before its own edit of that note is accepted.

Every change is an event of the log, stamped with its turn and branch:
going back to an earlier branch goes back to its notes. `memory: false` in
a creature's config leaves the tool out.

A note goes wrong when one is corrected and another is not. After every change
the notes that still say what it replaced (a name, a number with its word, a
path) are named: to the creature when it made the change, to you when you did.
A note that the creature reads says how old it is.

A plan goes wrong when nobody ticks it. A step such as `- [ ] parser in src/parser.py`
counts as left behind when the creature, or a sub-agent of it, changed that file and the
work then went on in other files for three turns; a step that names no file, three turns
after a later step was ticked. The creature is reminded of it once, beside the newest
message. You are not told.

What a note said before stays within reach. The Memory panel shows it under
"earlier", with the lines that are gone marked, and lists the notes that were
deleted; `ktui` has it in the note's menu, and `/memory before <name>` and
`/memory back <name>` do the same. Texts of the session and of the team come
from the event log. A kept note has its last 20 texts in the hidden folder
`.earlier` beside the files, except one that may contain a key; delete that
folder to forget them.

A note belongs to its session unless it is **kept**: then later sessions
have it too, for what stays true once the work at hand is done. The
creature keeps one with `where: kept`, you with the
bookmark in the Memory panel, in the note's menu in `ktui`, or with
`/memory keep <name>`. Kept notes are Markdown files in the KT folder, by
default one folder per project the creatures work in
(`~/.kohakuterrarium/memory/projects/`), and with accounts one per account.
`memory: {folder: creature}` makes them follow the creature through all
projects instead, and a path names a folder of your own. The Memory panel
shows where the folder is. You may open, edit, copy or delete the files by hand.
A kept note goes back into one session alone with the speech bubble in the panel, the
note's menu in `ktui`, or `/memory here <name>`; a team note as well. The others are told
that it is gone, and its texts stay within reach.

- Kept notes come at the start of a session and after a summary, behind the
  session's own, and take half of the space at most. What you wrote comes
  first, then the newest; a long note gives way to short ones. The others are
  listed with their first line and the day of their last change, and
  `read` with `find` looks for words in all of them.
- After the creature writes a kept note, it is told which others speak of the
  same, and corrects or deletes what is out of date.
- When a project's folder is renamed, its notes stay under the former name. While
  the new one has none, the Memory panel and `/memory` offer them, and
  `/memory from <project>` takes them over.
- A file that is larger than 1 MB, or no text, is left out; the panel names it.
- When another session, or you, change a kept note, a running creature is
  told with its next request.
- Nobody writes over words they have not seen: of two sessions that change
  the same note, the second is shown what the first wrote and decides anew.
- Kept notes follow no branch. When an answer is run again, a note it kept
  stays, and the new answer is told.

While others are in its graph, a creature can also share a note with its
**team**: `where: team`, the button in the Memory panel, the note's menu in
`ktui`, or `/memory share <name>`. Every creature of the graph reads and may
change it, no matter who is privileged; the notes that are not shared stay
with their creature. A creature alone in its graph is not offered this.

- A team note is saved in the session of the graph and follows no branch.
- When one changes, the others read one line with their next request: who
  changed which note, without the text. Nobody is woken; to have something
  done at once, send a message on a channel.
- Of two that change the same note, the second is shown the new text first.
- When two graphs become one, all notes stay. Of two different notes of one
  name the later is renamed, `api` to `api-2`, and the creatures that knew it
  are told. When a graph splits, each part goes on with a copy.
- A graph on several machines has the same notes on each. A machine that was
  away gets and gives what changed when it is back.

## How we implement it

- `session/store/`: KohakuVault-backed persistent store.
- `session/output/output.py`: the output consumer that writes events.
- `session/resume/resume.py`: replay into a freshly built agent.
- `session/search/index.py`: FTS5 queries and vector search.
- `session/search/models/embedding.py`: model2vec / sentence-transformer / API
  providers for embeddings.
- `core/memory/`: the memory's notes, how they return and what the model is
  told about changes; `core/slips/` and `core/conversation/slips.py` place
  text that only the model reads.
- `core/compact/manager.py`: `CompactManager` with the atomic-splice trick.
  See [impl-notes/non-blocking-compaction](../impl-notes/non-blocking-compaction.md).

Embedding providers (`kt history index`):

- **model2vec** (default, no torch needed; presets include `@tiny`,
  `@best`, `@multilingual-best`, …)
- **sentence-transformer** (requires torch)
- **api** (external embedding endpoints, e.g. jina-v5-nano)

## What you can therefore do

- **Resume anywhere.** `kt resume` / `kt resume --last` picks up a
  session that was interrupted hours ago.
- **Search sessions.** `kt history search <session> <query>` with FTS, semantic,
  hybrid, or auto-detect mode.
- **Agent-side RAG.** An agent calls `search_history` during a turn,
  gets relevant prior events, and continues with context.
- **Ambient long runs.** A creature running for days never hits the
  context wall: compaction keeps the rolling summary on top of the
  latest N turns.
- **Cross-session history.** A sophisticated setup can pull the session
  store path from config and share it across related creatures.

## Don't be bounded

Session persistence is opt-out (`--no-session`). Embeddings are opt-in.
Compaction is opt-out per-creature. A creature can run with none of
these; the history search is a convenience, not a requirement.

## See also

- [impl-notes/session-persistence](../impl-notes/session-persistence.md): dual-store details.
- [impl-notes/non-blocking-compaction](../impl-notes/non-blocking-compaction.md): atomic-splice algorithm.
- [kt history and kt resume in reference/cli.md](../../reference/cli.md): command surfaces.
- [guides/history-search.md](../../guides/history-search.md): how-to guide.

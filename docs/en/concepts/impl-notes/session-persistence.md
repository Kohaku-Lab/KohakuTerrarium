---
title: Session persistence
summary: The .kohakutr file format, what's stored per creature, and how resume rebuilds conversation state.
tags:
  - concepts
  - impl-notes
  - persistence
---

# Session persistence

## The problem this solves

A creature's history has three consumers with different needs:

1. **Resume.** After a crash (or `kt resume --last`), we need to
   reconstruct the agent's state fast. We want the minimum we can
   serialise.
2. **Human search.** A user runs `kt history search <session> <query>` and
   expects keyword + semantic search over every detail.
3. **Agent-side RAG.** A running agent calls `search_history` during
   a turn and expects the same.

A single store has to serve all three. Pick the wrong shape and one
of them becomes expensive or impossible.

## Options considered

- **Conversation-only logs.** Cheap to resume; terrible for search
  (no tool activity, no trigger fires, no sub-agent outputs).
- **Full event log, no snapshot.** Great for search; slow to resume
  (must replay every event).
- **Snapshot only.** Fast resume; no search history.
- **Dual store: append-only event log + a row for each change of the
  conversation.** What we do.

## What we actually do

A `.kohakutr` file is a SQLite database (managed through KohakuVault)
with tables:

- `events`: append-only log of every event (text chunk, tool call,
  tool result, trigger fire, channel message, token usage). Never
  rewritten.
- `messages`: what the model of each agent and of each sub-agent had, one row for
  each change (via msgpack, preserves tool-call structures). A `/btw` conversation
  begins with the rows of its agent, which are there once.
- `state`: the notes of the memory, for a quick start, and per-agent
  counters. The log of `memory_changed` events is what counts. Kept notes are
  files outside the session; it only records which of them the creature read.
  Team notes are one `team_note:<name>` row each, with the ids of the changes
  each came after, so that two graphs can be joined in either order.
- `channels`: channel message history.
- `subagents`: what is known of each sub-agent: its task, state, cost and title.
- `jobs`: tool/subagent execution records (status, args, result).
- `meta`: session metadata, config path, run identifiers.
- `.kt-search/<session>.kohakutr.search`, a file of its own beside the session: the
  search index, for a running session and a saved one, and the same one after a
  session goes on in a newer format. The session file is only read for it.
  - `history_blocks`: SQLite FTS5 index over events (keyword search).
  - `history_vectors`: vectors of the same blocks (optional), and the model that
    made them.
  - `memory_state`: how far both have been built.
- `*.artifacts/` sibling directory: binary outputs such as generated
  images, stored next to the `.kohakutr` file rather than inside SQLite.

### Resume path

1. Load `meta` → session id, config path, creature list.
2. Load the saved conversation of the agent → rebuild the agent's
   `Conversation` object.
3. Load `state[agent]:*` → restore the memory.
4. Load `state[agent:triggers]` → re-create triggers via
   `from_resume_dict`.
5. Replay events to the output module's `on_resume` → paints
   scrollback for TTY users.
6. Load `subagents[parent:name:run]` → reattach sub-agent convos.
7. Close the questions and approvals that the last process left open: a
   `widget_close` with the reason `cancelled`. It belongs to no turn, so it
   counts in every branch that shows the card.

### What a creature is told after KT ended

Each creature comes back as it was: stopped, paused, or running. What it lost is told
to it once, in one note that its model reads with the next message, however often KT
ends before that:

- the jobs it had started and that were ended with KT;
- messages of other creatures and channels, and triggers, that waited for its turn and
  that it had not read (`state["mail:<agent>"]` holds them until then).

What the user typed and no turn had taken waits as it was typed. After a server start a
creature in the middle of a turn goes on by itself, with the text it had begun in its
conversation, if the process that ran it was told to end and closed the session (`stop_reason:
shutdown` in `meta["lifecycle"]`). After a crash that turn waits for the user, who may have
ended KT by force to stop just that work. So it does when only the server was ended by force: the
process of the creatures then sees its pipe close without the word that it is to end, closes
the sessions all the same and notes `left_alone` beside the `stop_reason`. A creature that worked on a Drive gets the Drive again instead. A session
that you open yourself leaves the cut-off turns to you, and `kt resume` also ends
pauses and starts stopped creatures.

A server that is started again while that process still closes a session waits for it: the list
says so, and the session comes back once its file is free. One that is not let go within 45
seconds is shown as not brought back, with **Retry**. A session that another program has opened
since then is left to it.

### A turn that is answered again

A retry opens a new branch of the turn, and a branch is read by itself. So the
new one repeats in the log what the conversation keeps: the question, earlier
answers with their tools, widgets and pearls, and messages that joined the turn.
The repeated rows carry `carried: true` and no token counts. Token and tool
counts, the timeline, linked chat apps and unfinished jobs pass over them.

### Branch paths on disk

Every event belongs to a lineage: the `(turn, branch)` pairs it descends from.
Each distinct lineage step is stored once, as a node in the `event_paths` table,
and an event carries only its node's id. A node's id is derived from what it
stands for, so two writers that record the same lineage name it alike. Reads give
events back with `parent_branch_path`; nothing above the store sees the
difference.

### Conversations on disk

Each change of what the model has is one row in the `messages` table: the row it goes on
from, which of its messages stay, and the new ones as they were given. An answer adds a
short row, an edit names what stays by its place, and a compaction writes its summary.
A message is stored once, however many branches have it, and a row is never changed.
What the event log has behind the newest row, after a kill for example, is put behind
its messages.

A branch, an edited question, a fork and a resume all read these rows, so the model gets
what it had, byte for byte. The event log remains the second source: when a row cannot be
read, the conversation is made again from the events. Sessions of an earlier KT have no
rows; they get them once, when the session is converted or first opened to go on.

### When something reaches the disk

SQLite writes every page a commit touches as a whole, so what a session writes
depends on the number of commits and the size of a page. Session files have
pages of 1 KB, and what comes close together shares one commit:

- A message from the user or another creature, an answer to a question, a
  version of a pearl, the result of a tool or a sub-agent, the end of a turn and the
  stop of a creature are on disk when they are recorded, together with everything recorded before them.
- Any other event follows within 0.1 seconds.
- Text that is still streaming is kept every 0.8 seconds or 512 characters. A
  long text is kept in pieces, so only its end is written again.

A crash therefore loses at most the last moment of an answer that was cut off
anyway.

A commit outlives the end of KT, however it ends. The system writes it to the drive a
little later, so a power cut may take the last seconds. What a user typed is the
exception: a message, its edit or withdrawal, and a message in a room are shown as
sent only once the drive has them, together with everything recorded before them.
That costs about a millisecond for each on an SSD and one turn of the disk on a hard
drive. The host does the same with what waits for a machine that is away. A message
from another creature waits in the session file of its receiver until a turn reads
it, and its sender is told that it was delivered after that. On macOS a drive may
still hold it in its own cache.

### Session formats

New sessions are written in format 4. Formats 2 (branch paths in full in every
event) and 3 (branch paths as nodes) store every conversation whole. A session in
an older format is never rewritten in place. Opening it to continue writes a
`.kohakutr-v4` file beside it, with its Drives and artifacts, and continues
there. The new file is built out of sight and gets its name only when it is
complete. The conversations are read back and compared; the session opens in any
case, and a line in the chat says what could not be read and where the untouched
source is. Damaged rows are left out the same way.

A session file that is damaged is found when the session is opened to be continued.
It is put aside as `<name>.damaged-<n>` and a new one is made from everything that
can still be read. A file that is only locked or cannot be reached is left as it is.

While the file cannot be written, because the disk is full or another program has
it locked, the conversation goes on in memory: messages are shown and answered, and
one line in the chat says what is wrong. KT tries again every second and then writes
everything. Only what was said since is lost if the session or KT is closed before that. A locked file
holds up the first message for about five seconds, the ones after it not at all.

SQLite reads a database with a write-ahead log through a small file of shared memory,
which a full disk does not take. A database that nobody has open is then read without it,
as one that does not change (`immutable=1`). The accounts are read the same way; where
they lack a migration, a copy in memory gets it. The index of the sessions and the list of
the open ones go on in memory, and return to their files once there is room.

The same holds for a session folder on a drive that is pulled out or drops off the
network: the conversation goes on, and everything is written once the drive is back.
When KT starts while the drive is not there, the sessions that ran wait with the
reason and come back by themselves once it is connected.

The source stays for KohakuTerrarium 2.x. That is why the name ends in `-v4` and
not in `.v4`: 2.2 refuses a session with a `.vN` file it does not know. The new
file notes the state of every older one; what 2.x adds to one of them later becomes
a session of its own.

A session that is running, in this process or another one, keeps its format and
is converted the next time it is opened.

The web page and the terminal show the steps while a session is opened; the
terminal shows them in one line, and only when it takes longer than a second.

Before a file is opened for writing, its format is read. A file of a newer format
than this installation knows, or with an unreadable one, is refused and stays as it
is; one without a mark counts as format 1. Reading alone (`read_only=True`) is not
refused.

### Search path

The index is append-only and holds every branch. A block carries the number of
the branch point it was recorded on, so switching a branch changes which numbers
a query accepts and touches no row. Text is stored once, in `history_blocks`.

- FTS mode: BM25 over the blocks. Blocks with every word come first, then
  blocks with any of them. Runs of Chinese, Japanese and Korean are split into
  characters, so a part of a sentence matches.
- Semantic mode: vectors are kept as one byte per dimension in packs of up to
  512 blocks, and compared exactly. Filters apply before ranking. Each embedding
  model has its own set.
- Hybrid mode: reciprocal-rank fusion of both.
- Auto mode: hybrid if vectors can be used, else FTS.

Indexing runs in short steps. Each step commits its rows and its progress together,
so after an interruption it goes on where it stopped. Vectors have their own progress, so keywords never wait for a model.

A session file with an index in it (`memory_fts`, `memory_vec_<n>d`) opens as usual.
The first search builds the index beside it from the events. The vectors in the file
are used again when the same model made them, and nothing in the file is removed. A
file converted to a newer format takes over the vectors, without the texts. A smaller session file comes only with
`kt history rebuild`.

### Agent-side RAG

The `search_history` builtin tool calls the same search layer the CLI
does. It adds the events around each hit and an anchor from which the agent
can read on, and shows tool events as one line unless asked for all of them.

## Invariants preserved

- **Events are immutable.** They are only appended.
- **What the model had is never computed again.** A resume and a branch read
  its rows, not the history, and a row is never changed.
- **Non-serialisable state is rebuilt from config.** Sockets, pywebview
  handles, LLM provider sessions are recreated, not restored.
- **One logical bundle per session.** The SQLite file is the primary
  unit, but binary artifacts may live in a sibling `<session>.artifacts/`
  directory.
- **Resume is opt-out.** `--no-session` disables the store entirely.

## How an edit, a rerun or a branch switch changes the history

Each of them works on a copy first (`PreparedHistorySource`): the messages, the
turn, the branch and its parents, the point from which the context begins, and
the state of compaction. On the copy the framework finds the message, puts in
the tool results that have arrived since, and rebuilds the summaries that the
change touches. Only then does the agent take over the copy, all of it at once.

- **A failed preparation changes nothing.** If the message does not exist or
  cannot be edited, the conversation and the selected branch stay as they are.
- **History that moves meanwhile is prepared again.** The copy is made beside
  the event loop. If the agent's history is different by then, the preparation
  is repeated; the third attempt runs on the event loop, where nothing can move.
- **It is not a transaction.** If writing the events fails after the takeover,
  the conversation in memory already has the change.

## The listing sidecar

`.kohakutr` files are the source of truth, but they are the wrong
shape for *listing*: `GET /api/sessions` on a 1000-session install
must not open 1000 SQLite files just to render a sidebar. We layer
a write-through cache on top:

```
<session_dir>/.kt-index.kvault   ← one SQLite file, three tables:
    entries  (KVault)   filename → packed SessionIndexEntry
    search   (TextVault) FTS5 over name / preview / config_path /
                        agents / pwd  (BM25 ranked)
    meta     (KVault)   schema_version, bootstrap_completed, …
```

A `SessionIndexEntry` is a flat dict of the listing-shape fields
(`name`, `last_active`, `status`, `config_type`, `node_id`,
`terrarium_name`, `preview`, `agents`, `parent_session_id`,
`forked_children`, …) plus a `(mtime, size)` fingerprint pulled
from `stat()`. One row per session file. Cold listing is now one
file open + one table scan regardless of how many sessions exist;
search is a single FTS5 query.

### How the index stays honest

Three independent paths keep entries in sync with the files on
disk; none of them is load-bearing on its own:

1. **Push hook** (`studio/persistence/session_index/hooks.py`). When the API server
   itself owns a `SessionStore`, a `SessionIndexHook` subscribes to
   its event stream and re-upserts the entry on a debounce
   (every 20 events or 5 seconds, whichever first). The same store
   instance both writes events and updates the index, so there is no lag.

2. **Pull reconcile** (`studio/persistence/session_index/reconcile.py`). Walks the
   session directory, fingerprints every file, opens only the ones
   whose `(mtime, size)` differs from the stored entry (or that have
   no entry yet), and re-reads their meta + preview. Files that
   have been deleted are dropped from the index. This is the fallback
   the API surfaces as `?refresh=true`. `?full_rescan=true` forces
   re-read of every file; use it after manually editing a
   `.kohakutr` on disk.

   A session that runs changes its file all the time. A look at it costs
   what was added since the last one: its row knows who is in the session
   and how far its log was looked through. Where that takes more than a
   quarter of a second of the processor all the same (a conversation of
   many megabytes, creatures that left), the file is read again only after
   20 times as long, or once nobody writes it any more. The hook keeps the
   same measure. What a session used is counted in the same way
   (`studio/usage/recorded.py`): the index keeps the count of each creature
   and the last event that is in it, and only later events are read.

   The copy of a session that runs on another machine has no finished
   conversation, so what was said last in it is worked out from its whole
   record. A list does not wait for that: its row has the new title and state
   at once and keeps the last words it knew. One thread
   (`studio/persistence/session_index/late_talk.py`) reads the copies one after the other, and
   each again only after 20 times as long as its last reading took, or when a
   turn has ended or somebody opens the session.

3. **Startup reconcile**. The `get_session_index_default` singleton
   runs reconcile on first open of a process. First-ever open does
   a full reconcile (bootstrap) and sets the `bootstrap_completed`
   flag; subsequent opens (server restart) run the incremental
   path so sessions produced by sibling processes (`kt run` in
   another terminal while the server was down) get picked up
   automatically. A failure here logs loudly but never blocks
   server startup; stale data is preferable to no service.
   After an update of KT that keeps another index, the new sidecar
   takes over the rows of the old one (`sidecar.py`), so lists are
   there at once, and the files are read behind them, newest first.

   An older KT that still runs may hold the old sidecar open, and
   Windows deletes no open file. Then the new one is made beside it
   (`.kt-index.<version>.kvault`), and the first start that finds the
   place free moves it there. Whether a sidecar can be used is asked of
   its tables and not only of the version it names.

### Why a sidecar (not in-memory)

- **Survives restarts.** A long-running server that crashed mid-list
  rebuilds in ms via the fingerprint diff, not minutes via N file
  opens.
- **Survives moves.** `mv ~/.kohakuterrarium/sessions /backup` carries
  the sidecar along; the next listing on `/backup` is instant.
- **One open, one query.** Listing 1000 sessions is one SQLite open
  + one `ORDER BY last_active LIMIT 20` (or one FTS5 match). The
  pre-sidecar path opened 1000 files even to render the first page.

The sidecar is safe to delete; the next `get_session_index_default`
call rebuilds it. Rows are never migrated: every file is read again,
because the source of truth (the `.kohakutr` files themselves) holds
all that is in it.

## Where it lives in the code

- `src/kohakuterrarium/session/store/`: `SessionStore` API.
- `src/kohakuterrarium/session/output/output.py`: `SessionOutput` records
  events via the `OutputModule` protocol, so nothing special is
  needed at the controller layer.
- `src/kohakuterrarium/llm/media/stored.py`: artifact path resolution
  and safe binary writes.
- `src/kohakuterrarium/session/resume/resume.py`: the rebuild path.
- `src/kohakuterrarium/session/search/index.py`: FTS and vector queries.
- `src/kohakuterrarium/session/search/models/embedding.py`: embedding providers.
- `src/kohakuterrarium/studio/persistence/session_index/`: listing
  sidecar: `entry.py` (row schema), `store.py` (KVault + TextVault
  wrapper), `reconcile.py` (fingerprint diff + parallel re-read),
  `hooks.py` (live push from a running SessionStore), `__init__.py`
  (process-wide singleton + startup reconcile).
- `src/kohakuterrarium/api/routes/persistence/saved.py`: the
  HTTP surface (`GET /api/sessions`, `DELETE /api/sessions/{name}`).

## See also

- [History and compaction](../modules/history-and-compaction.md): the
  conceptual picture.
- [Graph and sessions](graph-and-sessions.md): how a session store
  is rebuilt across terrarium merges and splits, and why the saved manifest,
  not the recipe, is the source of truth on resume.
- [kt resume and kt history in reference/cli.md](../../reference/cli.md): user surfaces.

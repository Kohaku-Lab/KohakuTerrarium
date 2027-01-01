# session/store

`SessionStore`: one `.kohakutr` file holding metadata, per-agent state, the
append-only event log, channel history, sub-agent runs, jobs and turn rollups.

`from kohakuterrarium.session.store import SessionStore` is the only import
path callers need. The class is assembled in `assembly.py` from the parts
below; `__init__.py` is a lazy facade so the leaf modules can be imported by
modules that `assembly` itself depends on.

## Layout

```
store/
├── __init__.py          lazy facade: SessionStore
├── assembly.py          class SessionStore(<mixins>) + __init__ ordering
├── meta.py              StoreMetaMixin          meta table: identity, status
├── derived.py           StoreDerivedMixin       token usage, fork entry points
├── cut.py               Cut                     what a fork takes of the tables, and the time of its cut
├── fork.py              perform_fork            fork implementation; the file has its name once it is complete
├── protocol.py          SessionStoreLike        structural type for helpers
├── identity.py          stable identities for persisted conversations
├── token_views.py       token usage for agents and session trees
├── lifecycle/           file handle, ownership, close
│   ├── handle.py        StoreHandleMixin        path, tables, artifacts, flush, close
│   ├── affinity.py      StoreAffinityMixin      one worker thread per store
│   ├── resources.py     StoreResourceMixin      occupancy + writer-lock enrollment
│   ├── lock.py          writer lock, closing of the file
│   ├── removal.py       remove_session          the end of a file that whoever made it does not want after all
│   ├── open.py          open_owned_store        cancellation-safe off-loop open
│   │                    copied_beside           an open store as it is now, read from a copy: a fork of a running session
│   ├── brief.py         opened_briefly          a saved session written to for a moment, which an opening waits for
│   ├── alone.py         write_alone             one write of the host's copy, whose file others may open between two of them
│   ├── tables.py        open_store_tables       the file, opened once, and its tables
│   ├── marker.py        the format a file says it has
│   └── version.py       format detection and fail-closed writable admission
├── events/              the event log
│   ├── append.py        EventAppendMixin        ids, watermark, buffering, subscribers
│   ├── left.py          LeftEventsMixin         events of others who may not append them, for the holder of the lock
│   ├── read.py          EventReadMixin          reads, resume normalization, discovery
│   ├── branch_index.py  BranchIndexMixin        rebuildable per-store branch maxima
│   ├── key_index.py     rebuildable event-id locators
│   ├── seq_index.py     rebuildable sequence-ordered key lists (range and reverse reads)
│   ├── digest.py        EventDigest             payload-free lineage, job, summary and pearl index
│   ├── digests/
│   │   ├── store.py     EventDigestMixin        digest load, persistence, sequence reads
│   │   └── shared.py                            digests of read-only files, shared by their readers
│   ├── paths.py         sharing of equal branch paths across one read
│   ├── former_names.py  current_type            event types under their present names
│   ├── path_codec.py    BranchPathCodec         branch paths stored once as lineage nodes
│   ├── counters.py      counter restore + persistence helpers
│   ├── flush.py         EventFlushPipeline      batched commit of events
│   ├── values.py        value iteration over key ranges
│   └── discovery.py     agent names from event keys
├── joined/              one history read from several record names
│   ├── store.py         JoinedNamesMixin        find, record and apply on open
│   ├── chains.py        which names continue one another
│   ├── names.py         JoinedNames             key, name and manifest views
│   └── state.py         newest per-creature state under the first name
├── inherited/           a bud's history begins with rows of its original, stored once
│   ├── begin.py         begin_bud               the first rows of a bud, and the settings it takes along
│   ├── begun.py         Beginning               which rows are shared, and the views that show them
│   └── store.py         InheritedHistoryMixin   where a bud's own rows start; applied on open and by `budded`
├── team/                the team as it was at an earlier moment, for a fork
│   ├── steps.py         note_step               a row for each change of the team: how it was before
│   ├── then.py          team_then               the graph record of then; who cannot be told
│   └── latecomers.py    meta_without            creatures that joined after a fork's cut are not in it
└── records/             keyed record tables
    ├── conversation/    what the model of a creature had, step by step
    │   ├── conversation.py ConversationRecordsMixin  the newest one, state, rollups
    │   ├── lines.py     Lines                   the rows of conversations: write, read, copy
    │   ├── runs.py      RunLines                the same of sub-agents; a forked one begins with a row of its creature
    │   ├── place.py     told, placed            the branch of a row, told by what differs from the one before
    │   ├── rows.py      ConversationRowsMixin   the same row by row, for a copy on another machine
    │   ├── key_order.py                         the order of keys in messages and events
    │   ├── snapshot.py                          reads what an earlier KT saved in one piece
    │   ├── segments.py  Segments                the same of a file of format 4: conversations in shared pieces
    │   └── storage.py   ConversationTable       the newest one of each creature, however the file has it
    ├── channels.py      ChannelRecordsMixin
    ├── rooms.py         RoomRecordsMixin        what is new, decided or said in a channel
    ├── channel_activity.py                      in which turns a creature last wrote in each channel; a fork forgets it
    ├── limit_told.py                            the limit a creature last told the user of; a fork forgets it
    ├── subagents.py     SubagentRecordsMixin    what is known of each sub-agent
    ├── run_facts.py     RunKey, line_of         how a run is named, and where its rows are
    ├── jobs.py          JobRecordsMixin
    ├── questions.py     QuestionRecordsMixin    what each creature asks the user, for lists of sessions
    ├── pearls.py        PearlChangesMixin       whether the log records that others changed a pearl
    ├── plugin_state.py                          what plugins keep: keys, and what a fork takes along
    ├── state_rows.py    StateRowsMixin          tells of written rows; which go to a host's copy
    ├── artifacts.py     session-local binary artifacts
    ├── mentions.py                              words found in any record of the file
    └── rollup.py        denormalized per-turn summaries
```

## Pseudo-class rules

A class too large for one file is a package. Its public name is defined in
the assembly module, which lists the parts as bases and contains nothing else
beyond assembly (constructor ordering, cross-part glue).

1. **One part, one concern.** A part is a mixin named `<Concern>Mixin` in a
   file named for the concern. Helpers that do not touch `self` are plain
   functions in their own module.
2. **A part owns its state.** Attributes are created in the part's own
   `_init_<concern>()`; `__init__` calls the hooks in dependency order.
3. **Cross-part attributes are declared, not assumed.** A part that reads an
   attribute owned by another part lists it as a class-level annotation under a
   comment naming the owner. The annotations are the part's contract.
4. **Parts never import the assembled class at run time.** Type-only
   references go under `TYPE_CHECKING`.
5. **A part may itself be a package** when it outgrows a file; its
   `__init__.py` assembles the sub-parts the same way.
6. **The package `__init__` stays light** when leaves are imported by modules
   the assembly depends on: a lazy facade, with the class built in `assembly.py`.
7. **Tests mirror the tree**: `tests/unit/session/store/<same path>/test_<file>.py`.
   Monkeypatch the module that *uses* a name (`events.append` for
   `scan_max_event_id`), not the assembled package.

## `__init__` order

`_init_affinity` → `_init_handle` (path, enrolment) → `_init_events` →
`_init_channels` → `_init_subagents` → `_init_state_rows` → `_init_joined` →
`_init_inherited` → open tables → restore counters → join record names (restores the event
counters again if it joined any) → show the beginnings that buds share.
Enrolment precedes any native open; a failed open discards partial handles.

The next event id is known from the last clean close without reading the events. The
last event of each name is read all the same: events are committed before the counters
that cover them, so after a kill the counters can be those of an earlier close, and
then all events are read for their ids.

## One file, one writer

A session file has one writable store at a time. A store that writes keeps in
memory the number of the last row of each conversation, the next event id and what is
not committed yet; a second writable store on the same file knows none of that, and the saved
conversation can be lost between the two. Whoever continues a session opens it with
`writer_lock=True`, which refuses a second writer in any process. Everything else
that writes to a file it does not run goes through `session/occupancy/`, and what
only reads uses `SessionStore.open_readonly`. A view of a saved session uses
`SessionStore.open_to_read`: read-only for a file of an older format, and writable for one of
the present format, which keeps the digest.

## Damaged files

A session opens with everything that can be read. The tables with rows of their own
(`vault/lenient.py`) read a damaged row as absent and remember it; branch paths
and conversations are made again from the events where that is possible.
`session/repair/` deals with a file that is damaged as a whole: `check.py` finds it,
`mend.py` puts it aside as `<name>.damaged-<n>`, never deletes it, and makes a new
one from its readable rows and the file of the older format. `older.py` keeps what
an older KT wrote into the old file of a converted session as a session of its own.
Each of these leaves a `file_note` event (`note.py`, texts in
`core/conversation/file_note.py`), one line in every
view of the history.

Only SQLite's own words for damage count (`is_corruption`): a file that is locked,
busy, not permitted or on a full disk is never repaired. A session opened to be
continued is looked through as a whole (`PRAGMA quick_check`, about 0.2 seconds for
200 MB); a file that is only read is not. Values that are cut short inside a text cannot be told from
whole ones.

## A file that cannot be written

After a write that fails for its file (full disk, locked by another program) the rows
stay in memory (`vault/held/`), so nothing else waits for SQLite's five seconds.
Reads through the store see these rows; a second handle on the file does not.
`HeldWrites` tries again every second. One commit takes the rows of all tables, or none:
a conversation is never ahead of its events.
A table that cannot be written because of a damaged page is left out of it, and with
branch paths, events or conversations also every table that may refer to them, so that
events are saved as long as their own table takes them. One table keeps at most 256 MB; what goes beyond it is lost. `store.flush()` makes an attempt of its own
and raises when it fails; `store.flush_or_hold()` and every read leave the rows waiting. The chat shows one line
(`session/output/saving.py`). A store that is closed before that writes what waits to a
file of its own (`vault/aside.py`), in `unsaved/` of KT's folder or in the user's folder
for temporary files. The next store that opens the session to write puts these rows into
it before it reads its counters; a server does so for every session when it starts. They
stay aside when another event took the place of one of them. Only a process that is
killed, or a computer where no folder takes a file, loses them.

Whoever closes the store of a session that ran awaits `store.end_work()` first: what
works beside the session (`register_work_ender`), such as a summary that a model writes,
is given up and still writes down what it used. A closed store takes no row any more.

Whoever opens a store to write owns it until somebody else keeps it, and closes it however
the work ends, also when it is cancelled at an `await`: a store that nobody knows keeps the
writer lock until KT ends.

A file that is not there (its drive was pulled out, its folder renamed) is held in the
same way, and reads of what is not in memory fail at once with the sentence of
`utils/file/computer.py`. Open handles on a drive that went away stay dead when it is
back: SQLite takes such a file for a busy one, waits ten seconds at every read and write,
and then says "disk I/O error" or "locking protocol" for ever. So the store keeps a plain
handle of its own on the file (`FileHold.reaches`, about 2 µs) and asks that first. When it
is dead, or an attempt fails, at a file that is there again, `HeldWrites` takes the rows
that wait out of the old opening, lets it go and opens the file anew (`_open_anew`), with the
writer lock and what `register_companion_closer(..., in_file=True)` named. Meanwhile
`vault/unopened.py` stands for each table. All that is open on the file must go first:
connections of one process share SQLite's shared memory, and a dead one keeps the new
ones out. The file is looked for again right before it is opened: one that is gone would
be made as an empty session.
Before and after each commit `HeldWrites` looks which file is at the path (device and
number, `OpenedAnew.found`): a drive that is mounted anew, or a copy in the place of the
file, is another one, and what is written through the old opening nobody finds. Then
everything the old opening has is copied to `unsaved/` (`keep_whole`), and
`vault/states.py` compares. A file that is an earlier state of the same session is
opened and gets, in one commit, all that it lacks and what waits; the copy goes. Another
session, or one with an event that this process does not know, is left as it is: the
rows wait, the chat says so, and at the closing they stay in `unsaved/`, for the case
that the session's own file comes back. When the old opening cannot be read any more
(its drive was pulled out), the commits of the last minute and the last event before them
(`Recent`) take the place of the copy; a file without that event is not taken for the
session. The two looks and the kept rows cost about 5 microseconds of a commit's 45. A
file that is overwritten in place keeps its number and is not noticed, nor is an exchange
after the last commit of a process that is killed.

The databases beside a session (Drives, session index, waiting messages) let go of a
dead connection themselves, or of one whose file was exchanged (`FileHold.is_current`),
and open the file that is there at the next use.

## What a commit costs

All tables share one opening of the file (`Vault` of KohakuVault) with one connection
that writes, and a commit writes each page it touches as a whole into the write-ahead
log. Session files are created with pages of
1 KB (`session/vault/pages.py`): nearly every commit adds a few hundred bytes, and
reading a long session takes as long as with larger pages.

Every write goes to memory first, into the cache of KohakuVault, where the store's own
reads see it. That cache stays locked, so the library never commits these rows by itself:
`HeldWrites` does, in a batch, and knows which of them belong to a block that has not
ended. A write is committed at once. A thread that says so has it wait (`vault/held/`):

- `store.soon()`: up to 0.1 seconds, for the rows that follow. `SessionOutput` writes
  everything but running text this way; `events/flush.py` keeps the time. The kinds in `WRITTEN_AT_ONCE`
  (`events/append.py`) are committed when they are appended, with everything that waits.
- `store.as_one()`: until the block ends, for rows that belong together. No commit of
  another thread takes a part of them, and nobody waits for the block.
  A row of others that such a block writes again is committed first.
- `store.at_once()`: not at all, inside one of the others.

`flush_or_hold()` does nothing inside either, and a read never commits. Running text
(`session/output/text_buffer.py`) is kept in rows of about 800 characters, of which only
the last is written again as the text grows.

## Record names

A creature's rows are keyed by its record name (`agent.config.name`), fixed when
it joins a graph. The name people see is `display_name` in the graph manifest and
is not a key.

Some files hold one creature's history under several names, one after the other.
`joined/` reads those as a single history under the first name: event keys of the
later names appear after the first name's, and the stored rows stay where they
are. A later name is joined only when the file identifies its beginning
unambiguously; otherwise both histories remain separate. A writable open records
the result in `meta["joined_names"]` and copies the newest state to the first
name; a read-only open computes the same view and writes nothing.

## Conversations

What the model of a creature has at a moment is a line of messages. Each change of it is
one row `l:<creature>:<number>` in the table `messages` (`records/conversation/lines.py`),
written by `session/output/line.py` in the commit of the events that led to it. A row is
never changed, only emptied when the session forgets the creature or its writing was cut
off; its number is not used again.

| Field | What it says |
| ----- | ------------ |
| `of` | the row it goes on from, 0 for none |
| `pieces` | the messages: `[from, to]` for some of the row it goes on from, else a message as it was given |
| `path` | the branch it stands on, as runs `[first turn, last turn, branch]`, in the first row of 256 and in one that needs no other |
| `turns` | in the others, where the branch is not that of the row it goes on from: how many of its turns stay, and the runs behind them |
| `after` | the last event whose content is in it; what the log has behind that on the branch belongs behind the messages. In a row that is written while a turn takes something in, as by a compaction, that is the last event from before. Only a result marked `owed` can lie before it and be in no message: it ended while the model wrote |
| `upto` | the newest event that was known when it was written, where that is a later one; a fork takes the rows along that know nothing after its cut |
| `compact`, `cutoff` | how often and when it was compacted (left out as `path` is), and the event at which it was emptied |
| `sent`, `sent_at` | the prompt that the provider has, when that changed, and when it was sent last |

An answer adds one short row, an edit names what stays by its place, a compaction writes
its summary. A message is written once here, however many branches have it, and a row is no
longer in a session with many edits (`records/conversation/place.py`).

The rows are the one truth of what the model had. `session/conversation/line.py`
(`SavedLines`) reads them, with the end of the log behind them:

| Asked for | Answered with |
| --------- | ------------- |
| `newest` | the conversation to go on with, on the branch that is chosen |
| `on` | the conversation at the end of a branch |
| `up_to_question` | the conversation up to a question that is edited or asked again |

A row counts once the log has an event of the version of the turn it stands in. A
compaction, a rewind and `/clear` stand in the log in front of their row. Where such an
event has no row behind it, an earlier KT went on with the session or the row is damaged,
and the conversation is read from the log. So is one that is made of a damaged row; the
others stay.
`read_log_end` finds how much of the log is needed, so a long session does not read its
whole log to go on.

What was said in a sub-agent is kept in the same way, as rows `s:<job>:<number>`
(`runs.py`), without a branch and an event; its metadata says `line` where the rows have
another name than its job. The first row of a `/btw` and of any forked sub-agent has `from`
in place of `of`: the creature, the number of a row of it and how many messages that has.
They are read from there, so what is emptied in the creature is gone from the fork too.

A copy of a run (`carry`: merge, fork, a run that is brought back) adds the rows that are
missing; one that went on in another way gets rows of its own under a new name. In a file
that does not have the creature, the first row holds the messages themselves.

### Files without rows

A session of an earlier KT has none, and neither has a creature whose rows are damaged.
`session/conversation/older/` makes rows from its log and from what was saved beside it,
as if they had been written at the time: at the conversion of a file of format 2 or 3, at
the first opening for writing of one of format 4, and in memory for whoever only reads.
Rows are written of what the model still has word for word on the branch that goes on: one
for the beginning of each turn since the last summary or `/clear`, and one for its end. What
was said before that is read from the log when somebody edits a question there or forks the
session. Of each other branch what was saved of it becomes one row, and one that was not
saved is read from the log too.

The size of a session does not count for this:

- `session/conversation/older/light.py` reads the log without its long texts, but for the part that the
  conversation has. Whoever reads a text that was left out raises `WholeLogNeededError`
  (`events/light.py`), and then the whole log is read. About 2 KB of memory stay for each
  event.
- The rows go into the file with a commit for each eighth of what a table keeps in memory. The
  row `l:<creature>:00000000` with `until` stands in front of them (`Lines.begin`) and is
  emptied behind the last one (`Lines.finish`). While it is there no row behind `until`
  counts, for no reader, and the next opening takes these rows away and begins anew.
- 3.0.0rc wrote all rows with one commit, which a long session did not get through; each attempt left
  about 250 MB of them. The rows of the first attempt stay, those of the others are taken
  away, and their space in the file is used for what is written next. Such rows, and those
  from before an older KT went on, are older than the conversation that is saved in one
  piece; that one counts then (`is_behind`).

It is the only place that knows the rules of that time. Such a file keeps conversations as
a whole: in the state `<agent>:branch_snapshots` and the table `conversation` (formats 2
and 3), or in the rows `r:<agent>:<slot>` made of segments `c:<hash>` (format 4,
`records/conversation/segments.py`). A converted file has none of these; in one of format 4
they stay as they are and nothing reads them once there are rows.

### The order of keys

KohakuVault returns the keys of a dict in alphabetical order. The parts, tool calls and
provider fields of a message go back to the provider, whose prompt cache applies
only to the same bytes, so `records/conversation/key_order.py` saves their order beside them:
the field `_kt_key_order` holds, for each dict in sorted traversal, its keys as
places in the sorted keys, 0 when they are sorted. Conversations and events are
written with it and read without it, and `session/sync/` sends it to a mirror.
A reader that does not know the field finds the values unchanged.

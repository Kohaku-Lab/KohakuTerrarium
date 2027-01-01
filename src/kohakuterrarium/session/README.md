# session/

Session persistence backed by KohakuVault. Stores everything needed to
resume an agent or terrarium in a single `.kohakutr` file (SQLite): what the model
had at each step, append-only event logs, channel message history, sub-agent
conversations, memory notes, token usage, and full-text search indexes.
`SessionOutput` (in `output/`) is an output module that captures all agent
events without modifying the processing loop. `resume/` rebuilds agents from
saved state; engine-level terrarium resume lives in `terrarium/resume/resume.py`.

## Layout

| Path                | Description                                                                                                                  |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`       | Lazy facade: `SessionStore`                                                                                                  |
| `store/`            | `SessionStore` (8 table groups via KohakuVault), assembled from parts, plus its internals: key index, branch index, table policy, format version, artifacts, rollups, conversations, identity, token views; see `store/README.md` |
| `vault/`            | `handles` (release a file or a table), `io` (batched reads/copies), `read` (read-only table opens), `pages` (page size of the files, and files on a network share), `lenient` (damaged rows read as absent), `watched` (tells of every row written or deleted), `held` (one commit for all tables: when it is made, and what happens while the file cannot be written), `aside` (what the file did not take before the closing, or a whole session whose file was exchanged, kept in a file elsewhere), `states` (what an earlier state of a session lacks), `apart/` (Python's own SQLite on these files, see below) |
| `occupancy/`        | Process-local admission and occupancy: `gate` (resource gate), `registry` (open stores, those that are about to close, and files that are being replaced), `family` (sidecar identities), `mutation` (cancellation-safe mutation workers) |
| `readonly/`         | `metadata` (strict metadata reads), `view` (selective queries), `reader` (`SessionReader`), `candidate` (admission-controlled reads), `live` (whole-log reads of an open store), `logged` (whether the log holds a message that is still listed as waiting, read from its end) |
| `history/`          | `replay` (normalize, branch-select, replay events), `paging`, `page_paths`, `files` (a channel message too large for a page gets addresses for the bytes it carries), `records`, `selection`, `raw`, `assistant`, `branch_paths`      |
| `resume/`           | `resume` (rebuild and restore stages), `looking` (what a session would go without), `async_flow` (`resume_agent_async` and its blocking form `resume_agent`), `images` (pictures that are gone), `open`, `target` (retired-file resolution), `unfinished` (a merge or split that was stopped in the middle) |
| `search/`           | `index` (`HistoryIndex`: FTS5 + vector search), `async_search`, `blocks`, `resources`, `legacy`; `tables/` (the native tables of the index); `models/` (the models for search by meaning: `embedding` makes the vectors, `presets` names the models KT offers, `loaded` shares one of each in a process and lets it go, `torch_openmp`) |
| `memory/`           | Former import paths of `search/`                                                                                             |
| `output/`           | `output` (`SessionOutput`), `line` (a row for every change of the conversation), `beside` (`BesideOutput`: an agent that a plugin runs beside a creature), `activity`, `assistant`, `widgets`, `text_buffer`                                                 |
| `attach/`           | `agent` (methods bound onto `Agent`), `service` (host-scoped attach/detach; `attach_beside` for the agents of plugins), `compat` (legacy re-exports)                      |
| `files.py`          | Which session a file path stands for: the one name KT keeps it under (`kept_path`), whatever its folder is called by whoever opens it, and how paths are compared |
| `path_list.py`      | A small list on disk of which file belongs to which session                                                                  |
| `session.py`        | Async wrapper around a running agent + `SessionStore`                                                                        |
| `put_aside/`        | Files moved as one entry into a folder and back, those of sessions beside them and what Studio deletes on a shelf of the account: a cut move is finished, a held file undoes it, a taken name gets a number. It knows nothing of why |
| `drives/`           | The Drives beside a session file as rows: `schema`, `rows` (read, write, delete), `changes` (tells who listens which rows were written) |
| `sync/`             | The machine's end of a mirrored session: `send` (`SessionEventTee`: what a store records goes to the host, in order), `ask` (what the machine asks and tells the host about the copy), `complete` (bring the copy of a session that no longer runs up to date from its file), `wire` (names and marks that both ends use) |
| `mirror/`           | The host's end: `writer` (`SessionMirrorWriter`: takes the messages of the machines), assembled from `files` (which copies are open, where they lie, and how something is written there), `owners` (which machine has a session and may write its copy), `metadata` (joins the metadata a machine sends with what only the host knows) and `parts` (what a machine recorded after another one had the session) |
| `mirror/left_open.py`     | Closes the host's copy of a session that nobody used for a minute; the next event opens it again                              |
| `mirror/waiting.py`       | The events for one open copy until they are written. A copy is written under the writer lock of its file, held for each batch only, so that `kt resume --here` can open it at any time (`store/lifecycle/alone.py`) |
| `mirror/late.py`          | What comes for the host's copy of a session while that cannot be written: on a full disk, or while somebody else has it open. Written once it can, if the machine still has the session; else that machine sends it as a part |
| `mirror/channel_sync.py`  | The channel messages of a mirrored session                                                                                    |
| `following.py`      | What follows the records of a mirrored session on its own: `artifact_sync/` (pictures and other files), `state_sync/` (behind the records, row by row: the `state` table with what creatures and plugins keep, the Drives, and the conversation as the model reads it; `shelves.py` names them) and `run_sync/` (conversations of sub-agents, last in line) |
| `own/`              | Which programs, modules, addresses and folders of a session this KT knows: `seals` (the key of the KT home, whose a seal is, the files that were there before the key, and those that a log names as made here), `parts` (what a session says of its parts), `resuming` (what a resume may use), `allowed` (tools that a session never asks about), `copies` (what a worker knows, sealed in the copy of its host) |
| `machines/`         | A session that several machines went on with: `holder` (which one has it now), `told` (what its machine last told of the metadata, settings and shown branches: after a crash the copy takes what was not changed in it since), `unanswered`, `words`, `taken_in` (which messages of other machines came in last, so that one sent again to the next process counts once), `parts`. A part is what a machine recorded of a session after another one went on with it: its id, its folder, its marks. The conversations of its sub-agents are a part of their own, sent after it |
| `run_state.py`      | Crash-tolerant run records per process boot                                                                                  |
| `given_answers.py`  | Answers of the user to questions that no turn has taken yet                                                                  |
| `unread_mail.py`    | What other creatures and channels sent and no turn has taken yet                                                             |
| `job_reaper.py`     | Finds jobs a server restart killed                                                                                           |
| `building.py`       | A session file on its way: made under a hidden name, then put in its place                                                    |
| `occupancy/open_elsewhere.py` | Whether another KT has a saved session open, for the lists of sessions                                                       |
| `occupancy/open_words.py`     | What is said of a session that somebody has open, in the languages of the user; to a page without process and file         |
| `reasons.py`                  | Why a session or a config could not be used, in every language of the page                                                   |
| `command_answers.py` | What a command answered a person: a row every view of the conversation shows and the model never reads                         |
| `given.py`          | The mark of a copy that another person gave: by whom, and up to which turn somebody else was the user                     |
| `conversation/`     | The conversation of a creature as its session has it: `line` (`SavedLines`: to go on with, on a branch, up to a question), `chosen` (which branch the user looks at), `older/` (the same for files without rows; `store/README.md`, "Conversations"), `continuation` and `message_history` (installs one in a running agent), `replayed`, `settled_refresh` (the ends of calls that came later), `media` |
| `conversation/written_by.py`     | Puts the name of the giver on what the user of a copied session said and did                                                 |
| `errors.py`         | Session-level exceptions                                                                                                     |
| `migrations/`       | Format migrations: a new file beside the untouched source; `v4/` (from formats 2 and 3), `v1_to_v2`, `converting` (how far a conversion is, one share for all its steps) |

## The life of a row

Each step of a session keeps one promise: a kill between any two of its lines leaves
the session in one place, whole, with at most the rows lost that were in memory only.

| Step | Order | After a kill in the middle |
| ---- | ----- | -------------------------- |
| written | one commit for all tables, which has no row without those written before it; what belongs together (a bud, a move of the workspace, the two rows of a message that opens a turn: `user_input`, which the user sees, and `user_message`, which the model reads) is in one commit (`store.as_one()`). A message of the user or of another creature, an answer to a question, a version of a pearl, the result of a tool or a sub-agent, the end of a turn and the stop of a creature at once, the rest within 0.1 seconds; what a user typed or another creature sent also outlasts a power cut before it is told as sent (`secure`) | every table is as it was at one moment. In a file with a damaged page the table with that page is left out, and with branch paths, events or conversations all that follow, so a conversation or counter may be older than the events, never ahead: what is missing is read from the events. Streamed text is in `<creature>:open_text`, which is emptied after its event is written |
| copied ahead (`terrarium/session/precopy.py`) | into a hidden file, while the source goes on | nothing refers to the hidden file; the next engine that makes a session in the folder deletes it |
| merged, split (`terrarium/session/coord.py`) | the target with all its rows, the mark `resume_successor` in the source (`pending`), the graph in the target, the mark (`ready`) | with the graph saved, the session goes on in the target; without it, in the source, which is whole until then (`repair/unfinished.py`) |
| forked, imported, converted (`building.py`) | everything under a hidden name, pictures and Drives, the session file last | no session of that name; what is hidden goes at the next conversion of the same file, else after six hours |
| budded (`store/inherited/begin.py`) | the settings of the original under the new name, the mark `buds` in the metadata with the event `budded`, the conversation, all committed together; the creature is in the graph record only after that | rows of a creature that is not in the team, or a bud that has everything |
| a conversation of an older KT gets its rows (`conversation/older/rows.py`) | the mark that no row behind a number counts, the rows with several commits, then the mark is emptied | the rows do not count; the next opening takes them away and writes them again |
| mended (`repair/mend.py`) | the new file under a hidden name, the damaged one gets a second name, then the new one takes the place; no store of the process opens the file meanwhile, and what a machine sends for its copy waits | a file lies at the path at every moment |
| read into tables of KT (`repair/mend.py`, `import_session_file`) | the same for a whole file whose tables KT did not make (`made_by` in `vault/apart/program.py`), and for the Drives beside it; further tables that KT does not use are no reason | KT works on tables that it made itself, and every row is there |
| resumed | writer lock, damage, conversion, then the retirement is looked at again under the lock | nothing was changed but the format, in a new file |
| mirrored to the host (`sync/`, `mirror/`) | what the machine sends that has the session now; a part recorded elsewhere is brought in before its file is deleted | sent again from where the host's copy ends |
| deleted (`studio/persistence/`) | moved aside as one entry, whose `about.json` is written first and names every file (`put_aside/`) | the rest goes where the file in use is |
| brought back | the same files in the opposite order | the same rule |
| deleted for good | noted for the other machines first, then the files here | the machines that were away delete theirs when they are back |

What goes from one place to another is in the second before it leaves the first, so a kill
can leave it in both, never in neither; the next start reads it once:

| What | First | Then | Read once because |
| ---- | ----- | ---- | ----------------- |
| a message in a channel | the unread mail of each listener | the row of the channel; then the sender is told | the log holds the id of a mail that was read |
| a message straight to a creature, here or on another machine | the unread mail of the receiver (`until_kept`) | the sender is told; what waited for the machine is taken off its shelf | as above |
| the output of a turn for another creature | the mail of the receiver, or the shelf of messages for other machines | the `processing_end` of the sender | as above |
| the user's answer to a question | `widget_close` | the result of the call that waits, a message or a slip (`given_answers.py`) | one of these three is in the log |
| how a job ended, which its creature reads in a later message | the result of the job, marked `owed` | the message, with a `job_told` event that names the job | the log holds that event, or a message the name |
| what a restart cost a creature, and its mail | the waiting slip, which names them | the marks that they were told | the log holds the id of a slip that was read |

The number of an event is counted in the memory of the one who holds the writer lock, so only
that one appends. A program without the lock, such as a search that tells what it cost, leaves
its event as a row `left_event:...` in `state` (`store/events/left.py`); the holder makes an
event of it when it opens the session or ends its work, in one commit with the end of that row.
Of a session that a machine has, the host's copy leaves it too. Who needs the lock of a saved
session only for some rows takes it with `opened_briefly` (`store/lifecycle/brief.py`): whoever
opens the session meanwhile waits for the end of that instead of being told that it is open. In
the same way it waits for a session of this process that has ended until its file is closed: a
store says so with `note_leaving` (`end_work` and `close` do), up to ten seconds. "Stop it first" is
the answer for one that runs. Rows with a name of their own,
such as the mark that a conversation has ended, may be written without the lock.

The last row of a turn is `processing_end`, or `processing_error`. A stop runs the hook
`on_agent_stop` after it, so a `plugin_hook_timing` can follow; that row is no part of the
conversation, and nothing that asks how a session ended counts it.

A start reads the log of each creature from its end (`studio/sessions/live/run_classes.py`,
`read_left_open`), and of calls and their results only those that matter: the digest of the
log names the place of every one of them, so that a job that was started long ago and has no
result is found without what lies between.

| What was left open | Read of the log |
| ------------------ | --------------- |
| jobs | the calls without a result, and the results from the last one back to the shutdown |
| an input that is listed | messages of the user, back to 64 that are older than it |
| a message that is listed | all but calls and results, back to 64 turns before the process began that listed it; to the start of the log when an earlier process did |
| an answer to a question | all but calls and results, back to when the session began to run, 64 turns at most |

Each stops at once when it has found what it looks for. The list of messages can name some
that were read, as a kill leaves it so; the next process that brings the creature back takes
them out (`forget_read`), so that no later start looks for them.

A row about one file (event counters, digests, text without
an event, the former search index) goes into no copy; `is_of_one_file` in
`store/records/state_rows.py` names them for merge, split, fork and mirror alike. A fork
also leaves out what is true of the run of its parent: its run records, waiting
messages, questions, the calls that a yes still lets run once, and team. `<name>:used_before`
says what each creature had used at the fork: the tokens of the session go on from there, and
a money limit counts from zero. What the user
allowed (`store/records/allowed.py`) is in no copy that somebody else gets, and not in an
imported session. Such a copy, and an export as JSONL, also has none of the fields that the
provider of a package keeps on a message for itself: every `_kt_...` that is none of KT's own
(`store/records/private_fields.py`). KT's own copies of a session, and those on machines of the
same user, keep them: with them the provider sends the same request again, which the prompt
cache needs.

A bud (`terrarium/budding/`) has a history that begins with rows of its original. They are
stored once, under the original's name; the first event of the bud, `budded`, says below which
sequence number, and the store shows them under the bud's name with the field `inherited_from`
(`store/inherited/`). Whoever asks what the bud did itself skips them (`is_carried`): usage,
questions, jobs, pearls, messages for a chat app. A walk over the whole table gives each row
once. A copy of the session copies the rows once and the event; where the original's rows are
not the same there (a merge into a file that has others under its name), the bud gets rows of
its own. The search indexes a shared row for the original and finds it for the bud.

The graph record in the metadata is the team as it is now. Each change of it leaves a row
`team_step:<time>:<graph>` in the `state` table with what it takes to undo that change, and
the config of a creature that left in `team_config:<digest>`; `team_steps_since` says since
when these rows tell everything, 0 for a session that has them from its start. A fork undoes
the steps after its cut (`store/team/then.py`), so it has the team of that moment, also one
that was merged or split since. A step names the last event before it (`event`), which decides
where both have the same time, as on a clock that moves in steps of 16 ms. In a file that was merged or split the ids of events rise
within each creature only, so there the others are cut by time. Who left before
`team_steps_since` is not guessed: a `file_note` of the fork names them. The parts of a team
on several machines are kept with their times in `cluster_was` (`machines/holder.py`). A part
whose last creature was removed has `removed_at` and goes on naming that team in
`cluster_members`: it is listed inside the team and starts no more with it.

Whether a store made its file (`made_file`) is decided under the writer lock, so of several
openings at once only one can say it. `discard` deletes the file of such a store and no
other, before the lock is given back, and not while another store writes to it.

Locks are taken in this order: the occupancy of the file, its writer lock, the lock of its
Drives; inside a running store the thread of the store, the flush lock, the lock of the
rows that wait, the opening of the file in KohakuVault. An engine takes its topology
lock before any of them.

## Opening a file that somebody may have open

Python's `sqlite3` and KohakuVault each carry a SQLite of their own. On Linux and
macOS a file lock belongs to the process, so inside one process the two do not see
each other: opening the file with the second cuts the shared memory the first is
using (the process dies with SIGBUS), and a copy taken during a write is damaged.
Closing any plain handle on the file drops the locks of the process too. Between
processes, and on Windows, the locks hold.

One rule for session files, the session index and every other KohakuVault file:

| What is needed                                   | Goes through                                                      |
| ------------------------------------------------ | ----------------------------------------------------------------- |
| a query, check, copy or repair by `sqlite3`      | `vault/apart/process.py`: a small process of its own (about 25 ms); inside the app of a phone, which has no Python program, a copy of KT's process (`branched.py`). `starting.py` starts it: on macOS without a fork, which can hang in a process with threads, and everywhere with an end to the wait |
| `sqlite3` on a file nobody else can have open    | `connect_private` in the same module                              |
| plain bytes of the file                          | `utils/file/beside.py`: `read_start`, `read_beside`, `open_beside`, `close_beside` |
| opening it with KohakuVault                      | under an occupancy lease, a `FileHold` or `beside.using`          |

A copy of KT's process (`branched.py`) reads a file that KohakuVault has open here. One
that Python's own `sqlite3` has open here in write-ahead mode it cannot: the copy
inherits what that library remembers of the file, waits, and ends with "locking
protocol". Nothing in KT asks it to.

`tests/unit/test_database_files.py` fails on any other place that opens one. On
Linux `utils/file/hold.py` also locks an open file by handle, so a tool or plugin
that opens a running session by itself does no harm; macOS has no such second line.
Where no process can be started (Android) the work is done in the same process.

A file on a share has no write-ahead log. A kill in the middle of a commit leaves a
`<file>-journal` there, and SQLite reads the file only after an opening that may write
has undone that commit: `vault/read.py` (`undid_cut_off`) does so before it reads. A
file with a journal is never read as one that nobody changes.

A copy is whole or an error. SQLite looks through every copy it made, a file copied
byte by byte is compared, and rows that a file does not take raise. A copy whose rows
are partly in its `-wal` still (`vault/whole.py`) replaces nothing and is not sent as
bytes. When one part of a team copy fails the team goes on, the chat says so, and the
older file stays. Rows that are already damaged in the source are left out and told.

Pages of a session file or search index are read through memory that maps the file only
on the drive KT itself runs from (`vault/library.py`, `mapped_bytes`). Reading a mapped
page of a drive that is gone ends the process, an ordinary read is an error of that one
session. Without the mapping a whole history takes about 1.4 ms longer for each MB.

## When the file takes nothing

While a file cannot be written (a full disk, a drive that is away, another program that
holds it) every row waits in memory (`vault/held/`), and all that waits goes in with one
commit once it can be. A table keeps 256 MB. Where more is written, as by
a fork, what waits is committed on the way. Only what belongs together (`store.as_one()`) has
to fit in, so nothing that grows with the length of a session is written so. More than 256 MB of one table go into a file that is opened anew
with several commits. Where another file took the place of the open one, the whole
session lies in `unsaved/` until the last of them, so a kill between them loses nothing.

What still waits when the session is closed goes into `unsaved/` in KT's folder
(`vault/aside.py`), and into the file when a store opens it again:

| At the path of the session | In `unsaved/` |
| -------------------------- | ------------- |
| its file | what waits |
| another file, which is not an earlier state of it | the whole session |
| nothing, and the deleted file can still be read, as on Linux and macOS while it is open | the whole session: a copy of it at the old path opens as before |
| nothing, and nothing can be read, as when a drive was pulled out | what waits, without the beginning |

A session that is deleted in KT is closed first. Its files are in the folder `Recently deleted` for the days that are
set, and nothing of it is kept after that.

## What the host's copy of a worker's session holds

A session that is opened again, on any machine, is opened from the host's copy: what is
not in the copy does not come back.

| Table | In the copy |
|-------|-------------|
| `meta`, `events`, `channels`, `subagents` | sent |
| `state` | sent, except the rows named in `store/records/state_rows.py` |
| `event_paths` | made by the copy when it stores an event |
| `messages` | sent, a row for every change of a conversation |
| `conversation`, `turn_rollup` | read out of the events when needed |
| `jobs` | nothing writes it |

Beside the session file, pictures and other files are sent (`artifact_sync/`), and the
Drives (`<file>.drives`) are sent row by row. The copy only keeps them: a Drive wakes a
creature on the machine that runs the session and nowhere else. Files that are true of one
machine only (locks, a division under way) stay. A new kind of file needs a line in
`tests/helpers/machines/session_files.py`, which two journeys compare with what is there.

A machine that is alive but cut off goes on with its sessions, their Drives too. When the
user resumes one elsewhere meanwhile, it runs at both until the machine is back; then its
Drives are detached there first.

## Known limits

- **A converted session whose metadata is destroyed, and that an older KT went on
  with.** `repair/mend.py` tells by the metadata of the `-v4` file how much of the
  older file it has already. Without it the mended session mixes both: where both
  wrote at the same place only the newer KT's turn is there, some event ids are there
  twice, and the older KT's part does not become a session of its own. The older file
  still holds all of its turns.
- **A session whose metadata is destroyed, with no older file beside it.** Its history
  can be read. It cannot be continued, because its creature and working directory
  are recorded nowhere else.
- **macOS: KT reads the file of a running session as an ordinary file.** This drops the
  locks of the session, and `utils/file/hold.py` holds nothing there. If another program
  then opens the file for writing and closes it, and KT is killed later, what was said
  after that is lost. The file view, a download, and hashing or sending the file to
  another machine can do it; the file tools of a creature leave such files closed.
- **A deleted session of which another machine recorded a part alone.** The part becomes
  a saved session of its own if the last machine with a copy deletes that and the host
  restarts within about 30 seconds after it, before it looked at the waiting part again.

## Dependencies

- `kohakuterrarium.builtins.inputs` (create_builtin_input, for resume IO)
- `kohakuterrarium.builtins.outputs` (create_builtin_output, for resume IO)
- `kohakuterrarium.core.agent` (Agent)
- `kohakuterrarium.core.config.serde` (unpack_agent_config)
- `kohakuterrarium.core.conversation.conversation` (Conversation)
- `kohakuterrarium.laboratory.protocols` (LabNotifier / LabRegistrar, for sync)
- `kohakuterrarium.modules.input.base` / `modules.output.base`
- `kohakuterrarium.packages.resolve` (resolve_any_path)
- `kohakuterrarium.utils.logging`
- Third-party: `kohakuvault` (KVault, TextVault)

# session/

Session persistence backed by KohakuVault. Stores everything needed to
resume an agent or terrarium in a single `.kohakutr` file (SQLite): conversation
snapshots, append-only event logs, channel message history, sub-agent
conversations, memory notes, token usage, and full-text search indexes.
`SessionOutput` (in `output/`) is an output module that captures all agent
events without modifying the processing loop. `resume/` rebuilds agents from
saved state; engine-level terrarium resume lives in `terrarium/resume/resume.py`.

## Layout

| Path                | Description                                                                                                                  |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`       | Lazy facade: `SessionStore`                                                                                                  |
| `store/`            | `SessionStore` (8 table groups via KohakuVault), assembled from parts, plus its internals: key index, branch index, table policy, format version, artifacts, rollups, snapshots, identity, token views; see `store/README.md` |
| `vault/`            | `handles` (release native table handles), `io` (batched reads/copies), `read` (read-only table opens), `pages` (page size of the files), `lenient` (damaged rows read as absent), `watched` (tells of every row written or deleted), `held` (rows wait in memory while the file cannot be written), `apart/` (Python's own SQLite on these files, see below) |
| `occupancy/`        | Process-local admission and occupancy: `gate` (resource gate), `registry` (open stores), `family` (sidecar identities), `mutation` (cancellation-safe mutation workers) |
| `readonly/`         | `metadata` (strict metadata reads), `view` (selective queries), `reader` (`SessionReader`), `candidate` (admission-controlled reads), `live` (whole-log reads of an open store) |
| `history/`          | `replay` (normalize, branch-select, replay events), `paging`, `page_paths`, `records`, `selection`, `raw`, `assistant`, `branch_paths`      |
| `resume/`           | `resume` (rebuild and restore stages), `async_flow` (`resume_agent_async` and its blocking form `resume_agent`), `branch`, `build`, `open`, `target` (retired-file resolution) |
| `search/`           | `index` (`HistoryIndex`: FTS5 + vector search), `embedding`, `async_search`, `blocks`, `resources`, `legacy`                  |
| `memory/`           | Former import paths of `search/`                                                                                             |
| `output/`           | `output` (`SessionOutput`), `activity`, `assistant`, `widgets`, `text_buffer`                                                 |
| `attach/`           | `agent` (methods bound onto `Agent`), `service` (host-scoped attach/detach), `compat` (legacy re-exports)                      |
| `session.py`        | Async wrapper around a running agent + `SessionStore`                                                                        |
| `drives/`           | The Drives beside a session file as rows: `schema`, `rows` (read, write, delete), `changes` (tells who listens which rows were written) |
| `sync.py`           | Session event mirroring across the Laboratory layer                                                                          |
| `channel_sync.py`  | The channel messages of a mirrored session                                                                                    |
| `following.py`      | What follows the records of a mirrored session on its own: `artifact_sync/` (pictures and other files), `state_sync/` (behind the records, row by row: the `state` table with what creatures and plugins keep, and the Drives; `shelves.py` names both) and `run_sync/` (conversations of sub-agents, last in line) |
| `parts.py`          | What a machine recorded of a session after another one went on with it: its id, its folder, its marks. The conversations of its sub-agents are a part of their own, sent after it |
| `run_state.py`      | Crash-tolerant run records per process boot                                                                                  |
| `job_reaper.py`     | Finds jobs a server restart killed                                                                                           |
| `errors.py`         | Session-level exceptions                                                                                                     |
| `migrations/`       | Format migrations: a new file beside the untouched source; `v4/` (from formats 2 and 3), `v1_to_v2`, `artifacts`             |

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
| a query, check, copy or repair by `sqlite3`      | `vault/apart/process.py`: a small process of its own (about 25 ms) |
| `sqlite3` on a file nobody else can have open    | `connect_private` in the same module                              |
| plain bytes of the file                          | `utils/file/beside.py`: `read_start`, `read_beside`, `open_beside`, `close_beside` |
| opening it with KohakuVault                      | under an occupancy lease, a `FileHold` or `beside.using`          |

`tests/unit/test_database_files.py` fails on any other place that opens one. On
Linux `utils/file/hold.py` also locks an open file by handle, so a tool or plugin
that opens a running session by itself does no harm; macOS has no such second line.
Where no process can be started (Android) the work is done in the same process.

A copy is whole or an error. SQLite looks through every copy it made, a file copied
byte by byte is compared, and rows that a file does not take raise. A copy whose rows
are partly in its `-wal` still (`vault/whole.py`) replaces nothing and is not sent as
bytes. When one part of a team copy fails the team goes on, the chat says so, and the
older file stays. Rows that are already damaged in the source are left out and told.

## What the host's copy of a worker's session holds

A session that is opened again, on any machine, is opened from the host's copy: what is
not in the copy does not come back.

| Table | In the copy |
|-------|-------------|
| `meta`, `events`, `channels`, `subagents` | sent |
| `state` | sent, except the rows named in `store/records/state_rows.py` |
| `event_paths` | made by the copy when it stores an event |
| `conversation`, `messages`, `turn_rollup` | read out of the events when needed |
| `jobs` | nothing writes it |

Beside the session file, pictures and other files are sent (`artifact_sync/`), and the
Drives (`<file>.drives`) are sent row by row. The copy only keeps them: a Drive wakes a
creature on the machine that runs the session and nowhere else. Files that are true of one
machine only (locks, a division under way) stay. A new kind of file needs a line in
`tests/helpers/session_files.py`, which two journeys compare with what is there.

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

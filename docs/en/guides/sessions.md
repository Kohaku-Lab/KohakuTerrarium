---
title: Sessions and resume
summary: Why a creature stops and what to do then, how .kohakutr session files work, how to resume a creature, and how to replay conversation history.
tags:
  - guides
  - session
  - persistence
---

# Sessions

For readers persisting, resuming, or archiving agent runs.

A session records a run's conversation, events, sub-agent conversations, channel history, memory, job records, resumable triggers, and config metadata in a `.kohakutr` file. Resume reconstructs a creature from these records; it does not snapshot a running process or roll back external resources.

Concept primer: [history and compaction](../concepts/modules/history-and-compaction.md), [session and environment](../concepts/modules/session-and-environment.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Go on with an old session | **History** → the session → **Resume** | `/resume`, or the launcher (`kt`) | `kt resume`, `kt resume --last` |
| Find a session by what was said | **History**: a word in the search, a month, a creature, a project; or Ctrl+K | `/resume` | |
| Search inside one | **History** → **View** → **Find** | | `kt search <session> <words>` |
| Keep one on top, or out of the way | The session's menu (`···` in **History**, a right click in the sidebar, a long press on a phone) → **Pin**, **Hide** | The launcher, or `/sessions` | |
| Go on from the middle in a new one | The branch button under an answer, in the chat or in **History** → **View** | `/fork` | |
| Compare two | **History** → **View** → **Diff** | | |
| Give it to somebody, or keep it as a file | **History** → the session's menu (`···`) → **Export as a session file**, **a web page** or **Markdown** | `/export` | |
| Give a copy to another account of the same server | **History** → the session's menu (`···`) → **Give a copy to…**; see [Give somebody a copy](give-a-copy.md) | `/give` | `kt admin users give` |
| Open one that somebody gave you | **History** → **Open a session file** | | `kt resume <file>` |
| Delete it | **History** → the session's menu (`···`) → **Delete**; tick the box there to delete its pictures and videos too | The launcher, or `/sessions` | |
| Delete several | **History** → **Select several**; on a phone it is in the sheet beside the search | | |
| Keep sessions in another folder | | | `KT_SESSION_DIR`, or `--session <file>` for one run |
| Do not save this one | | | `--no-session` |
| Choose who writes the one-line summaries | Settings → **Behaviour** → **Advanced** → **Session summaries** | | |

A branch is the team as it was at that moment. A creature you removed later is in it, with
its conversation, channels and wiring; one that joined later is not. Without an event,
`/fork` copies the team as it is now. It copies the whole team also when that is on several
machines, wherever you type it, and saves the new session on the computer that runs KT for
all of them. A session from an older KT may not know enough of
somebody who left: then the branch says who is missing.
A creature that [another program runs](external-creatures.md) goes on in a copy of that
program's conversation. Where the program cannot make one, the creature is given what was
said before as text, and the chat says so.

## When a creature stops

The end of its chat says which of these it is:

| What you see | Why | What to do |
|---|---|---|
| It finished its answer | The turn is over; a creature works on only while it has a task | Write to it, or give it a [Drive](goal.md) to stay at |
| A question with buttons | It [asks before a change](asking-before-changes.md), or has a question for you | Answer |
| "Trying again at ..." | The service of its model does not answer | [Nothing: it goes on by itself](models-and-keys.md#when-the-model-does-not-answer) |
| A red error | The model refused: a wrong key, no credit, a model that is not there | Repair it or choose another model, then send the message again |
| **Stopped** and a reason | A [limit](cost.md#stop-at-a-limit) was reached, or it repeated one call without getting further | Write to it: say what to do instead, or change the limit |
| **Continue** above the message box | KT ended while it worked | **Continue**, or write to it |
| The session is only in **History** | It was ended, or KT was closed | **Resume** |

A Gems or an outside agent that manages KT sees the same reasons when you ask it.

## When you close the window

A creature works in KT, not in the window. It goes on as long as the KT it runs in does:

| You close | What your creatures do |
|---|---|
| A tab in KT, the browser, the page on the phone | They go on. Open KT again, and you see what they did |
| The window of the installed desktop app | They stop with it and are saved. With Settings → **Desktop** → **Keep running in the tray** they go on, and also while a [Gems](gems.md) lives there |
| The window of `kt app` | They stop with it and are saved, unless a Gems lives there |
| The terminal with `kt web` | They stop and are saved |
| The terminal after `kt serve start` | They go on until `kt serve stop` |
| ktui or `kt run` | They stop and are saved. Those that run in a KT server go on there |
| VS Code | They go on |
| The lid: the computer sleeps | They stand still and go on when it wakes. **Keep the computer awake** in Settings → **Desktop** prevents that |

Sessions that ran come back when the same KT starts again, and a creature that was in the
middle of a turn goes on with it. When KT did not end in order (a crash, a power cut, its processes
ended by force), that turn is marked as cut off and goes on only when you press **Continue** or send a
message; it is in **For you to decide** until then. Whoever ends KT by force may have done it to stop
just that work, so KT asks first. An orderly stop or restart needs no question. Gems, goals
and timers go on by their own clock. One that you had paused or stopped stays so. Each is told once which of
its jobs ended with KT, and what others wrote to it that it had not read. Anything else you open from **History** → **Resume**.

## When you deleted a session

A deleted session cannot be recovered or undeleted: KT keeps no copy, there is no trash to restore it from, and the copies
on other machines go too. If it was joined from several sessions, those go with it: the question before it names them.
What is still there:

- **What it changed in your folders.** Deleting a session touches none of it.
- **Its pictures, videos and other files**, unless you ticked the box that deletes them too:
  Settings → **Files** lists them.
- **What you took out before**: a session you continued in a new one from the middle, an
  exported session file or page, or a [backup](back-up-and-move.md) of the KT folder.
- **What a plugin wrote down of it** in files of its own, until that plugin runs again. KT then
  tells a plugin that asks that you deleted the session, and it can
  [forget it](../reference/plugin-hooks.md#sessions-that-a-plugin-remembers). For that a file in the
  session folder keeps a fingerprint of the session's id, and nothing else of it.

A session that you only closed is not deleted. It is in **History**.

## The `.kohakutr` file

`.kohakutr` is a SQLite database (via KohakuVault). Its main tables:

| Table | Purpose |
|---|---|
| `meta` | session metadata, config snapshot, terrarium topology |
| `state` | per-agent memory notes, turn count, cumulative token usage, resumable triggers |
| `events` | append-only log of every text chunk, tool call, trigger, token usage event |
| `channels` | channel message history keyed by channel name |
| `subagents` | sub-agent conversation snapshots keyed by parent + name + run |
| `jobs` | tool and sub-agent job records |
| `messages` | saved conversations per agent and branch, in shared segments (for fast resume) |
| `conversation` | which messages the newest saved conversation of each agent consists of |
| `event_paths` | the branch each event is on |
| `turn_rollup` | tokens and cost of each turn |

The format is append-only for event data and versioned through KohakuVault's auto-pack. Binary artifacts can also live in a sibling `<session>.artifacts/` directory, so when a run generated images or other binary outputs, archive the `.kohakutr` file and its artifacts directory together.

### Edit and regenerate after compaction

Compaction changes the live prompt and writes a fast-resume snapshot, but it does not erase the append-only event log. Studio identifies editable user messages with the persisted `event_id`, `turn_index`, and `branch_id`. Save & Rerun and Regenerate build a new branch from the target history, reusing only summaries and snapshots whose source history remains compatible. Representations that depend on modified content are not reused. The previous branch and every later event remain available for branch navigation and resume. If the locator is missing, ambiguous, points to injected mid-turn input, or conflicts with the selected branch, the operation fails without changing history.

### Multimodal edit, regenerate, and branch

When history is stable, editing and regenerating a user turn rebuild its original text, image, and file parts from the event log. Regenerating reuses those parts; an edit supplies the new part list and opens a sibling branch. Continuing an older branch uses that branch's history and compatible snapshots, including after resume. In Studio, editing only the text retains attachments; deleting or replacing one affects only the new branch.

Saved assistant messages and settled tool results retain their structured content and call/result pairing. A failed tool may return diagnostic media or partial files; its saved output remains structured, with error and exit status recorded separately. Replaying a settled result does not execute the tool again. Different generated image bytes use different artifact paths, so a new sibling does not overwrite the earlier generated image. A settled background result is available to compatible branches that retain its call, but not to a branch that excludes that call; saving a result does not itself continue an unselected branch.

Inline bytes are immutable copies: data URLs and inline file contents, including binary `FilePart.data_base64`, are retained in saved history, so mutating a derived workspace copy of an extracted file does not change later replay. The bytes of a sound or a video that a tool returns become a file beside the session instead. Binary files are not reduced to display placeholders before storage. Request preparation still uses the existing file reader and provider capabilities; saving bytes does not imply that every MIME type is readable by the model, and display previews continue to omit base64 payloads. Live workspace paths (`file://` and similar) remain dynamic and are reread from disk when a request is prepared.

Generated artifacts live beside the session file in `<session>.artifacts/` (`generated_images/`, `generated_videos/`, `tool_outputs/`). An explicit `--session` path, programmatic `session=`, or `Terrarium(session_dir=...)` owns those artifacts even when `KT_SESSION_DIR` points at a different default directory. Outgoing provider requests resolve stored artifact URLs to data URLs at the provider boundary; the conversation snapshot keeps the compact session-relative reference. Local images are resolved only for the content the provider selects: images removed by an existing request budget, or from roles the provider does not send as images, do not need to be readable for that request.

New `read` image results capture the validated bytes at read time. They use
session artifacts when storage is available and retain inline bytes otherwise.
Deleting or overwriting the source image does not alter an earlier result;
reading the path again captures the new contents. Saved `file://`
references are live references.

Limits:

- Studio rejects inline edit of user messages that contain part types other than text, image, and file.
- A user message with more than one text part can still be rerun, but Studio does not rewrite those texts as a single merged field.
- Actual history switching, edit/regenerate, and rewind are rejected while a turn or compaction is active, or background work has not settled. Ordinary same-branch input is queued; it is not a history switch.
- `/branch <turn> <branch_id>` and `/branch latest` are history switches too. The selected branch is saved with the session: the next message continues it, and reopening the session shows and restores it. Context removed by `/clear` stays removed.
- Snapshots restore stored messages and references, not missing artifact files, processes, or external side effects. Archive the session file together with its artifacts directory. Required missing local images fail request preparation instead of silently disappearing; remote URL availability is not guaranteed.
- These guarantees cover the framework's text/image/file representations and the selected provider's capabilities. They do not promise lossless visual summaries or cross-provider history migration.

### Stable multimodal history with compaction and checkpoints

An edit to an uncompressed tail can reuse a summary whose source inputs are unchanged. Editing a turn consumed by that summary instead rebuilds the target prefix without the dependent summary. Returning to an earlier branch or resuming its compatible checkpoint uses that branch's effective context, including retained media and call/result relationships. Restoration alone does not rerun the original tools or summarization.

Compaction sends a textual projection to the summarizer, not the original images for visual analysis. Media already replaced by the selected summary need not reappear in a later provider request, although the original events and available artifact files remain in the saved history. A later tool result that the summary did not consume is not covered merely because its call came from an ancestor turn; existing provenance and context-elision rules still apply.

A checkpoint can contain already-elided tool output, while raw reconstruction may rehydrate that output before the current elision policy is reapplied. These representations need not be identical dictionaries. Compare effective context under the same summary, retained-user, and elision policy; legitimate rehydration is different from restoring media that the selected summary already consumed. Local-media availability is checked only for the final effective provider input, so excluded media do not block continuation and required missing media still fail explicitly. These rules apply to stable history, not history operations during active compaction or background work.

### Clean text checkpoint continuation

A normally completed, cleanly closed single-creature session can resume directly
from its current checkpoint when the restored default output is `NoneOutput`,
no named or secondary sinks are attached, and no configured output wiring needs
historical events. This path preserves the
saved text conversation and settled synchronous tool output, then continues
through the ordinary request and event-writing APIs. It does not execute saved
tools again.

Sessions with compaction or context cutoffs, pending work, multimodal messages,
configured or default plugins, configured or resumable triggers, a startup
trigger, MCP servers, or a terrarium, files of
older writers, and checkpoints with unsupported or inconsistent metadata use the
general restoration path.

The writer stages a small continuation record alongside the existing checkpoint
and publishes it only after clean event-counter persistence on close. The record
contains no second message copy. It distinguishes the applied conversation
watermark from the final event position: same-turn plugin-hook timing records
may follow a checkpoint without changing its conversation. Semantic appends,
historical snapshot replacement, and event-index invalidation prevent reuse.
Every writable open consumes the disk record before subsequent mutations;
read-only inspection preserves it. A writable inspection that does not produce a
new supported checkpoint therefore makes the next resume use the general path.

This optimization skips historical event **payload** reads through the first
ordinary continuation. Store opening may still scan event keys, and the current
inline checkpoint directory may still decode other checkpoint records. It is
not a general constant-time resume guarantee or a history-display optimization.
Old writers do not maintain this new continuation contract; cross-version
writable workflows are outside the fast-path guarantee. Bulk/raw history edits
must restore store counters and invalidate derived event indexes before reuse.

### A damaged session file

A session whose file is damaged stays in every list with its name, and says so. When
something of it can still be read, resuming it recovers that; the damaged file is kept
beside the new one. When nothing can, it cannot be opened. In **History** either one can
be downloaded as it is (**Download the file**) and deleted. When its newest changes are
still in a `-wal` file beside it, the download is a zip archive of both; keep the two
together. KohakuTerrarium removes no damaged session by itself.

### When this computer says no

A full disk, a file held by an antivirus or a sync program such as OneDrive, a read-only folder or a drive that is not there: KT names the file and the reason, on the page, in ktui and in the terminal. While the disk is full the page says so at the top, also when KT was started then: sessions, their history and Pearls can be read, and what has to be saved, such as a new session, says why it does not work. Saving goes on by itself as soon as there is room.

- **While a session runs**: a line in the chat says that it could not be saved. KT keeps what is said in memory, tries again by itself, and takes the line away once everything is in the file. When the session or KT is closed before that, the latest messages are written to KT's own folder, or to the one for temporary files, and go into the session when KT starts or opens it again. The terminal and `kt serve stop` name the session and the file. Only when neither folder has room are they lost.
- **A setting**: the old file stays as it is. Save again once the file can be written.
- **A new session**: it does not start when its file cannot be made. Free the folder, or choose another one with `KT_SESSION_DIR`.
- **The working folder is gone**: a line in the chat says so before the answer. The creature goes on; its commands fail until the folder is back or you choose another.
- **The computer slept**: the turn goes on after it wakes. A command whose time limit ran out meanwhile tells the creature that the computer slept.
- **`kt run --task`** prints these lines on stderr, beside the answer.

### Older session formats

Opening a session of an older format to continue it writes a new file beside it,
`<name>.kohakutr-v4`, and continues there. The old file stays as it was, so the
two together need more disk space. A very long session takes some seconds for this,
once. Looking at an older session in **History**, searching in it and forking it change
nothing in its file. The search index of a session is a file of its own in
`.kt-search` beside the sessions. It can be deleted: the next search builds the part
for words again, and `kt embedding` the vectors, with what the model costs. KohakuTerrarium 2.x
goes on in the old file, which holds the session as it was before; what is written there becomes a session
of its own once a newer version opens or lists it. 2.2 refuses a session that also
has a `.kohakutr.v3` file; move that file away first. Sessions made with the new
version are only for the new version.

Settings > Files shows what sessions take on the disk, and of it old files, search
indexes and media. It lists the old files and what they take, and deletes them when you
ask for it. 2.x can then no longer open these sessions, and KohakuTerrarium can no
longer repair a damaged session from its old file. Sessions whose old file was written
to since are not in the list.

Some older writers recorded canonical messages with event, turn, and branch IDs
without updating the session format marker. Migration preserves those event logs,
snapshots, and compaction references rather than translating them again.

If a session mixes canonical history with legacy history, snapshot-only agents,
or agents with only observability events, migration refuses before creating a
destination. Duplicate or invalid event IDs also require explicit repair. The
original session remains intact; migration does not guess new identities or
automatically repair a previously migrated file.

## Where sessions live

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` is made by KT, such as `graph_1a2b3c4d5e6f_7a8b9c0d`, and says nothing about the content:
sessions are found by their title. `kt run` and `kt resume` print the name when they end.
`KT_SESSION_DIR` changes the root for CLI, Studio, and the web API; an explicit
`--session <path>` wins for that run. Generated media is stored beside the
session file that owns the run — including a custom `session=` path or a
`Terrarium(session_dir=...)` run — not under a global `KT_SESSION_DIR` when
those differ. Predictable sibling paths: `generated_images/` for
provider-generated images and `generated_videos/` for videos. Generic binary
tool output remains under `tool_outputs/`. Deleting a session
does not delete its artifacts unless you choose that: the question has a box for
its pictures, videos and other files, not ticked at first, with their number and
size. Even then they stay when another saved session may show them: a fork, a
merged or split session, or one of the same team. The pearls of a session are
deleted with it; a fork keeps its own. What stayed on the
computer KT runs on is listed under Settings → **Files** with its size, and can be
deleted there: of one session at once, all of it after a question. Use `--no-session` to opt out of session persistence.

A `kt run` in which nothing happened leaves no session file. The file stays as soon
as there was a turn, a message in a channel, a Drive, a name, a change
to the graph, or a message that still waits. A file named with `--session <path>`
always stays, and so does one that cannot be read.

A message that was sent but never reached a turn stands above the input after a resume
as **not sent**. In the web page and ktui it is sent or taken back there. `--mode cli`
and `--mode tui` name it in one line at the start: `/unsent` lists such messages,
`/unsent send` sends them and `/unsent drop` discards them.

### Runtime storage boundaries

Keep session storage directories and their ancestor directories in place while the
process is running. Deleting, renaming, or moving them at runtime is undefined
behavior and the caller's responsibility, including through Web file management,
Lab, editors, shell commands, or external programs. The framework does not add a
filesystem monitor or permission gate to enforce this requirement.

Likewise, directly editing, replacing, deleting, or renaming `.kohakutr` databases
or related SQLite files (such as `-wal` and `-shm`) through generic file APIs,
write/edit tools, or raw database access is not a supported runtime maintenance
operation. Use the session APIs for normal recording, Memory updates, migration,
forking, and session deletion. Ordinary unrelated project-file editing is unaffected.

The metadata-read coordination described below covers supported framework operations
in one process on one machine. It does not coordinate external processes or arbitrary
custom code that bypasses those operations, and it does not redesign concurrency
between legacy readers and writers.

### Inspecting an offline session from a checkout

From a checkout with its dependencies available, run:

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

The inspector owns a `SessionStore.open_readonly()` handle and closes only that
handle, including when output fails or is interrupted. It does not change session
status or recency and does not persist reconstructed event counters on close.
It uses the Store resource enrollment: an in-process fast reader delays
opening, and source-release uncertainty prevents opening.

This is **business-read-only**, not SQLite `mode=ro`: native table initialization
and SQLite coordination can still modify schema or filesystem bytes. Use it on an
offline session, not alongside another process writing that file. It neither borrows
nor finalizes a running owner's Store, and adds no cross-process coordination.

Summary counts enumerate keys rather than decoding event/channel/subagent payloads;
explicit detail and search options still read their contents. Opening an old session
without a persisted event counter can still scan event values during Store construction.
The key-only summary optimization does not remove that separate legacy startup cost.

### Saved Conversation statistics on demand

Opening or refreshing a saved Session Viewer's **Conversation** tab loads the
history index, tree and history page without computing the statistics summary.
The index's `viewer_agents` lists main and attached agents in the same default
order as an unfiltered summary **of the same store**, not a cluster-wide merged
summary. History indexes still address one store; `targets` remains the unchanged
set of legal Conversation targets, including channels. Attached discovery does not make an
attached namespace a new Conversation target.

Switching to Trace, Overview or Cost requests the current summary if needed;
successful or pending summaries are reused within that data refresh. Trace still
waits for the unfiltered summary's default choice unless the user selects an
agent explicitly. Live Inspector summaries and header totals keep refreshing,
even on Conversation. Key-only agent enumeration does not remove old Store
initialization scans when persisted counters are missing.

## What persists

On each turn KohakuTerrarium records:

- **Conversation snapshots**: raw message dicts via msgpack, in segments that branches share. Preserves `tool_calls`, multimodal content, and metadata.
- **Event log**: one entry per chunk, tool call, sub-agent output, trigger fire, channel message, compact, interrupt, or error. This is the canonical history.
- **Sub-agent conversations**: saved while the sub-agent works and when it ends, so you can inspect what it did after the fact.
- **Memory and channel messages**: per-agent and per-channel.
- **Job records**: outputs of long-running tools and sub-agents.
- **Resumable triggers**: any `BaseTrigger` subclass with `resumable: True` serializes to `state` and restores on resume.
- **Config snapshot**: the fully-resolved config at run time, so resume can rebuild the agent even if the on-disk config changed.
- **Binary artifacts**: generated images and similar binary outputs written under `<session>.artifacts/` beside the session file.

## Resuming

### Web resume preflight metadata reads

`POST /api/sessions/{name}/resume/preflight` automatically attempts a selective,
read-only metadata query for its **local metadata-reading suffix**. No configuration
flag or request parameter is required. The query observes committed SQLite WAL data,
materializes metadata rows, and releases source resources before decoding those rows
in a private in-memory decoder. It does not migrate, checkpoint, or update business
state on the source.

Best effort means **admission-controlled optimization**, not silent error recovery:

- If related enrolled legacy resources (for example, a live Store or Memory index)
  occupy the source, or another fast reader wins admission, the local read uses the
  copy-based path. The earlier path-resolution phase can itself wait for an
  active fast reader before reaching this decision.
- Once candidate source SQL has started, a read or decode failure is reported, not
  retried through a copy. Local candidate SQL/decode failures return HTTP 500 with
  `detail.code = session_metadata_read_failed`.
- If source release cannot be established, related enrolled access remains blocked
  for that file identity in the process. The preflight resource-error mapping returns
  HTTP 503 with `detail.code = session_metadata_resource_unavailable`, including when
  a subsequent request encounters that state during path resolution. This is not a
  normal busy response to retry blindly. Stop related work, let workers finish, and
  shut down/restart the process cleanly; restarting is not database repair. Do not
  manually clear occupancy while a source handle or worker may still be alive.
- A private decoder failure after proven source release does not quarantine the source.

This optimization does not extend to shared classification or version-probe reads,
remote/cluster preflight branches, history browsing, other metadata consumers, or the
actual resume operation. It introduces no cross-process safety guarantee. The
[runtime storage boundaries](#runtime-storage-boundaries) above are part of its
supported operating conditions.

### CLI resume

```bash
kt resume --last            # most recent session
kt resume                   # the 10 most recent; Enter takes the newest
kt resume "Shopping list"  # by title, or a part of it
kt resume graph_1a2b        # by file name, or a part of it
kt resume "retry timeout"   # by words that were said in it, when no name fits
kt resume ~/backup/run.kohakutr
```

A session that a [worker](laboratory.md) has goes on on that worker, through the KT that runs on
this computer; the list names its machine. `--here` goes on with it on this computer.

A session that a KT on this computer runs already is shown from there, as `kt attach` does.
With `--task`, or with lines on standard input, that KT does the work and the answers come back here.

A session comes back with all its creatures, channels and wiring. It opens in ktui unless `--mode` says otherwise.

Flags the same as `kt run`: `--mode` (`cli`, `plain`, `tui`, `ktui`), `--llm`, `--log-level`, `--log-stderr`. `--pwd <dir>` works in another folder; when the old one is gone and there is no `--pwd`, `kt resume` asks for one. `--missing-images` says what happens with [pictures that are gone](#troubleshooting), and `--all-parts` uses all that [a session from elsewhere](#a-session-from-elsewhere) names.

After graphs merge, resuming a retired source file follows its recorded successor
to the current graph and its latest conversation. If that graph is already
running in the same engine, resume returns it without rebuilding its creatures.
A session that runs already is always the answer as it is: other folders or another
model in the request change nothing; change them on the running session.
History viewing and explicit forks still use the file you selected. A missing
successor, unfinished merge checkpoint, or ambiguous later split stops resume
with an error; select the current session explicitly instead of reopening stale
history. Retain referenced successor files when archiving a merged run.

Programmatic resume mirrors this (see [Sessions from Python](#sessions-from-python)):

<!-- kt-docs: not run: needs two saved sessions -->
```python
from kohakuterrarium import Terrarium

# Fresh engine from a saved session...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...or adopt into an engine that's already running other graphs.
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

Both accept a path or a `SessionStore`; `llm=` is an optional override, a
selector string or a model object, and comes before a model picked with
`/model` earlier in the session. Modern graph sessions persist one working directory per
creature. Resume performs a read-only workspace preflight before acquiring a
writer store, constructing a runtime, registering lifecycle state, or adopting
a creature. If a saved directory is unavailable, callers must either provide a
replacement, open the read-only history, or cancel; there is no silent fallback
to the KohakuTerrarium process directory.

Use `workspace_overrides={"creature-id": "/new/path"}` for targeted
replacement. A grouped missing path may also be addressed by the preflight
`gap_id`, replacing only the members in that group. The scalar `pwd=` argument
is retained as an explicit compatibility override and broadcasts one directory
to every member. It is mutually exclusive with `workspace_overrides`.

After successful adoption, confirmed replacements are written back to the
authoritative graph manifest and legacy metadata projection, so later resumes
keep them. If the persistence checkpoint fails, resume restores the old
workspace metadata; an incomplete restoration is recorded as
`partial_dirty` instead of being reported as clean; later preflight and resume
fail closed until that session is repaired. Remote and clustered
sessions validate paths on the worker that will execute each member, and all
cluster members are preflighted before the first adoption. Cluster API callers
can scope replacements by member session ID, so identical creature or path-group
targets on different workers may resolve to different directories.

A file that exists but cannot be resumed (unknown saved-session type, missing
config path or unresolved workspace in the metadata) raises a typed session
resume error.

What resume does:

1. Reads the graph of the session: its creatures with the config each one ran on, channels and wiring.
2. Rebuilds the creatures from it and attaches the same `SessionStore`.
3. Puts the conversation, memory, channel and trigger state back.
4. Starts the controllers; what was said before is in context.

A session goes on with the config it has. When you edit the `config.yaml` or the prompt of a creature, or a `terrarium.yaml`, sessions you start afterwards use it, saved ones do not. What you switch inside a session (model, plugins, tools) is kept with it.

### Ids after resuming

Every creature id is unique in an engine; names are not. Two teams started from
one recipe both have a creature named `coder`, with the ids `coder` and
`coder_2`. A resumed creature gets:

1. the id it was saved with, when no live creature has it;
2. otherwise an id it had in an earlier run, when one of those is free;
3. otherwise a new one, numbered after its name (`coder_3`).

The session is saved with the ids it has now, so closing and resuming it again
keeps them, also when the plain id has become free. Drives, output wiring,
parents, and channel connections follow the creature to its new id, and its
history stays under its name.

Inside its session a creature is still found by its name and by the ids it had
before. Outside, an id only means the live creature that has it. The graph id
follows the same idea: it is kept when free and replaced otherwise, which lets a
fork or a copy open beside its source.

## Open sessions in the web UI

**Running**, at the left of the page, lists the sessions whose runtime is
attached. The persisted session lifecycle remains a separate concern:

- **Live and open:** a runtime is attached, so the session appears in the rail.
- **Dormant and open:** no runtime is attached. The saved session remains
  available from **History** but is not in that list.
- **Ended:** the user explicitly ended the session. Its saved history remains
  available from **History**.

Closing a Chat or Inspector tab only detaches that view. It never stops or ends
the session, so a still-live runtime remains in the rail. After the backend
reports a stopped or disconnected creature as inactive, the row disappears on
the next refresh. **View** on the **History** page only reads; **Resume** starts the session again.

You do not have to wait for a session, a creature or a Gems that is still starting,
being resumed or coming back after a restart, here or on another machine: stop, end,
rename or delete it at once. Nothing stays of a first start that you stop; a saved
session stays as it was, and does not come back by itself.

Every newly persisted session has a stable `conversation_id`. Runtime graph
IDs may change after restart or resume, and filenames may be moved or renamed,
but those changes do not create duplicate records. `GET /api/sessions/open`
merges live runtimes with saved open markers using this identity and lets the
live row win; the rail renders only rows with `is_live: true`. Session indexes
and lookups are scoped to the authenticated session directory, so one user's
index cannot supply another user's rows.

The saved lifecycle marker is explicit. Sessions without one are available in
history. A normal runtime stop preserves the
open marker and records a paused/dormant state. Explicit **End** clears the
marker and records a terminal state. Local, remote, and clustered operations
synchronize this marker with the saved store before the rail refreshes.

Resume is singleflight per saved session: concurrent browser requests share
one server operation, while cancellation of one waiter does not cancel the
shared resume. A failed operation can be retried. In a team over several
machines, members whose machine is away do not hold up the others and
[join later](laboratory.md#resume). For the others the resume is all-or-error:
if one of them cannot resume or any saved link cannot be restored, the server
compensates already resumed members, removes partial runtime metadata, preserves
the original saved lifecycle, and returns a non-success response rather than a
degraded partial cluster.

## Finding saved sessions in Studio

A row of the **History** page says the title or the name of the session first, below it the
summary and where that comes from (such as **from the first prompt**), then its creature,
its turns and its working folder. The small arrow on the row opens the latest exchange.

A session that another KT has open, such as `kt run` in a terminal, says so in its row.

Search, choose a project, a month or a creature, and sort by **Recently active**,
**Newest** or, for a search, **Best match** on that page. The search covers all saved
sessions, not only the ones on the screen: their titles, summaries, folders and creatures,
who gave you a copy, and what you and the creatures said in them. What tools returned is found by the search
inside a session. A row found by what was said shows that place, and **View** opens the
**Find** tab with the same words searched. There a click on a result opens the place in the conversation, and the
small button on it the turn in **Trace**.

The words are read once for each session. After an update KT does that by itself in the
background, slower while a creature works. A search that comes first shows what it has and
how many sessions are left.

**Pin** and **Hide** are in the menu of a session, and for several at once under **Select
several**. Pinned sessions stand first in their project and in **History**, the last used one
on top. Hidden ones are gone from the sidebar and from the first page on a phone; in
**History** the eye beside the search shows them, and a search finds them and says so. While a
hidden session runs or asks you something it is in its place again. Both are kept on the
server for each user, so every browser, the phone and the terminal UI show the same.
The list of `kt resume` follows them too, and so does what a Gems sees. When a pinned session
is merged into another one, that one is pinned.

The conversations in which Studio [raises a creature](raising-creatures.md) are in none of these lists and
in no search; the same eye in **History** shows them too.

## Going on from the middle

The branch button under an answer copies the session up to that answer into a new one and
opens it. The first session stays as it is. The new one has the files, turns and token
counts up to there. **View** → **Diff** compares the two, and **Session tree** beside it
shows what came from what. The new one starts on the machine of
the first. A team spread over several machines is copied as a whole: each part stays on its machine
and ends at the same moment. A creature that joined after that answer is not in the new session.
There is no button while one of its machines is away, or for the
session a Gems lives in.

To go on from an answer in the same session, with both creatures in one team, let the creature
[become two](become-two.md).

## Projects

A project is a working folder. The sidebar lists them under **Projects**, each with its
running and saved sessions, so the history of one repository is in one place. **History**
lists all sessions, the last used first; **Group by project** sorts them by project, and
its filter shows one project only.

- Every distinct session folder (`pwd`) is a project. Nothing is
  stored for it. A session in a subfolder of a known project folder belongs
  to that project; with nested projects the deepest one wins. The folder of an installed
  package is no project.
- **New session** offers the folder you worked in last on that machine.
- The `+` beside **Projects** (**Add folder**), rename, pin, or hide keeps it
  in `projects.json` in the config folder (per user,
  `users/<id>/projects.json`, when multi-user auth is on).
- **Forget** removes only that record. The sessions stay, and a folder
  that still has sessions is still listed.
- Projects of one name show the folder above as well, such as **src** with *shop* or *blog* beside it.
- **Order:** pinned projects first, then those used last. Drag a project to put it where
  you want it; a new one then comes first. The sessions of a project are dragged the same way.
- **Move a session to another project** by dragging it there: its creatures work in that
  folder from then on. A running one moves when its turn has ended. A
  session on another machine moves between the projects of that machine while it is connected. Not
  possible for a team spread over several machines, with [external creatures](external-creatures.md),
  with creatures in different folders, or with a sandbox that locks the folder.
- Sessions with no folder (older sessions, terrariums whose creatures use
  different folders) are listed under **No project**.

A folder on a remote worker node is a different project from the same path
on this host. See [HTTP API: Projects](../reference/http.md#projects) for the
endpoints and the `project` filter of `GET /api/sessions`.

## HTTP history pagination

History target endpoints return one bounded page, with a default and maximum
`limit` of 400 records. Keep `history_page` alongside the records; a response is
not the complete log.
Pages leave out `plugin_hook_timing` records; the trace viewer's
`GET /api/sessions/{session_name}/events` returns them. One record holds the
calls of a whole turn: `hooks` lists each plugin and hook with `count`,
`total_ms` and `longest_ms`. A call that blocked is a record of its own.

- Live creature: `GET /api/sessions/{session_id}/creatures/{creature_id}/history`.
- Saved target: `GET /api/sessions/{session_name}/history/{target}`.
- Use `stream=events` (the default) for physical event rows in `events`.
  Use `stream=snapshot` for conversation message rows in `messages`. Channels
  return `stream=channel` and place channel records in `messages`.

Saved-session metadata and the available target list come from
`GET /api/sessions/{session_name}/history`; target pages omit the legacy `meta`
field.

Start without a cursor. To load older records, send `before` from the oldest
loaded page; to catch up, send `after` from the newest loaded page. Include the
returned `history_id` and `stream` on continuations. Cursors are opaque and must
be URL-encoded, not parsed or replaced with numeric event IDs. Never send both
`before` and `after`. Continue in each direction while `has_older` or
`has_newer` is true. If `reset_required` is true, discard that stream's cached
range and restart without a cursor or history ID.

`paged=false` and non-positive limits, including `limit=0`, return HTTP 400.
The live endpoint also rejects `since_event_id`; send the opaque `after` cursor. A snapshot-only session may return `stream=snapshot` even when
an initial events page was requested; always inspect the response stream.

Every event names the branch of each earlier turn in `parent_branch_path`, so
in a long session the paths outweigh the events. With `shared_paths=true` a page
sends each path once, in `history_page.branch_paths`, and an event names its path
by position in `parent_branch_path_ref`. An entry is `[kept, added]`: the first
`kept` pairs of the entry before it, followed by `added`. Such a page also holds
more events when the byte limit is what ends it.

Keep previously loaded pages when refreshing the head of the same history.
Treat token totals computed from an incomplete loaded range as partial. Large
records may be previews with `_history_truncated` and `_history_detail`; fetch
`history/detail` on the live creature endpoint or `{target}/detail` on the saved
history endpoint with `stream`, `history_id`, and `ref=_history_detail` to expand
one record. For full offline inspection, use `SessionReader` below.

## Interrupt and resume workflow

```bash
kt ui @kt-biome/creatures/swe
# work... then /exit, or Ctrl+C twice when nothing runs
# later:
kt resume --last
```

In [ktui](ktui.md), Esc twice stops the running turn, and so does Ctrl+C once. Leaving saves the session and prints the command that resumes it. A forced kill (SIGKILL) skips the last save, but nearly everything is on disk by then, since events are written as they happen.

## Copying or archiving sessions

The whole of KT with its projects, Gems and settings: [Back up and move](back-up-and-move.md).

**Export as a session file** in the menu of a session gives one file named after its title:
the `.kohakutr`, or a zip archive of it with its pictures and other files. It holds all of
the session, also what tools returned. Whoever gets it opens it with **Open a session
file** and can read it, search it and go on with it; what only the file brings is
[used once they say so](#a-session-from-elsewhere). A web page is only to be read, in any
browser. On a server with accounts, [**Give a copy to…**](give-a-copy.md)
does the same without a file.

```bash
# Backup
cp ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr* ~/backups/   # with its Drives (.drives)
cp -r ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.artifacts ~/backups/   # if present

# Resume from a moved location
kt resume ~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr
```

Inspect without resuming via `SessionReader` (below); it opens the
file read-only, so inspection never touches `status` or `last_active`.

### Keys and passwords in a session

KT takes the secrets in the **settings** of the creatures out of a session file, and nothing
else. Before you give a file away, or attach it to a bug report, read through the conversation:

| Taken out | Still in the file |
|---|---|
| A key or password in the settings of a creature, a login in an address there, and the values of `env` and `headers` of an MCP server | Everything in the conversation: a key you pasted, what a command printed or a tool read from a file, messages, pictures and Pearls |

In the place of what is taken out the file has the words `[kept out of this file]`. When the
session is opened again:

- a value that the config file of the creature gives is read from there, as it is now;
- any other value, such as one that a program or the page gave, is taken from the
  [key store](models-and-keys.md) of the computer it was saved on.

On a computer that has neither, the session opens all the same. The creature then works
without the value, and a line in the chat names it and says where to give it: the config
file, `kt config key set` with the name in that line, or the options of the plugin.

Deleting a session also takes its values out of the key store, unless another session
in a folder that KT lists still needs them. A copy that you keep elsewhere, such as a
backup, then lacks them and asks as described above.

A file saved by an earlier KT may still hold such values. Every view and every export of
KT leaves them out. The file itself is cleaned when KT opens the session to go on with
it; the untouched file of an older format, and a file you copy by hand before that, still
have them. What you or a creature wrote in the conversation is never changed.

### A session from elsewhere

A session file also says how its creatures are built: which programs to start, which code
to load, which addresses to connect to, and in which folder to work. In a session that
came from another computer or another person, KT uses of that only what is here already:

- everything that KT brings and that installed packages bring;
- MCP servers with the same command or address, and model providers with the same address
  and key, that your settings have, whatever they are called there;
- the models for a search by meaning that KT offers itself.

The rest is left out, also extra settings that a model would be asked with, and a search
model that only the file names. The session opens all the same, and a bar above the conversation
lists what is missing with its exact command, module or address. **Use all of it** loads
the session again with everything. That holds for this session from then on, also when it
is copied or backed up here. The creature knows what it goes without and tells you when a
task needs it. Until then the session works in a folder of its own, `work/` in the KT
folder, unless you choose one when you open it.

A session of an older KT may name its recipe only by path. When that is on another
computer of the network, KT does not read it there by itself, because Windows would sign
in with your name. The creatures open with their conversation, their last instructions
and the tools of a new creature; with **Use all of it** they are what the recipe says.

The same holds for what guards the creature, such as the sandbox and
[asking before changes](asking-before-changes.md). A file that switches one of them off,
gives it looser options or says that a tool is never asked about does not do so by itself:
until you press the button, they stand as for a new creature with that config on your
computer. The list says it in words, as **Switches the sandbox off**. Stricter options are
used at once, and what you change yourself in such a session is yours.

- ktui says it above the input: `/parts` shows the list and asks once.
- `kt resume` lists it and asks once. Without a terminal, or with `--task`, it goes on
  without those parts and says so; `--all-parts` uses them.
- In Python `Terrarium.resume(...)` warns with `LeftOutWarning`; `use_all_parts=True`
  uses them. `guard_defaults={"permgate": {"enabled": True}}` has the plugins that guard
  a creature start as you say; without it they are as in the config.

Your own sessions never ask. KT writes a seal for each such part that it ran, and for each guard that
you switched off or loosened, made with a
key in the KT folder (`own_sessions.json`), so a file cannot say of itself that it is
yours. The seals are good in a backup, and on a new computer when the whole KT folder
[moved there](back-up-and-move.md). On a server with accounts a seal is for one account: a
[copy that somebody gives you](give-a-copy.md) is a session from elsewhere for you.
What an earlier KT left in the session folder counts as yours too. If you take
only session files to a new computer, each asks once, also when you put them there before
KT ran for the first time. A session of a
[worker](laboratory.md) is yours too: the copy that the host keeps has a seal for all that the
worker knows, so it goes on elsewhere without a question, also while that worker is away.

## Sessions from Python

### Creating sessions: engine-owned persistence

Persistence is a keyword on the engine; the framework writes and
validates the session metadata itself:

```python
from kohakuterrarium import Terrarium

# Autosession: every graph gets a file in session_dir. A creature added alone
# names it after its id, a recipe, a merge and a split after the graph.
engine = Terrarium(session_dir="runs/")

# Per-creature control via session=:
c = await engine.add_creature(
    "@kt-biome/creatures/general",
    session="runs/student-42.kohakutr",   # mint the store at this exact path
)
# session=True   -> mint in the default session dir
# session=False  -> no persistence, even under autosession
# session=<SessionStore> -> attach an existing store as-is
# session=None (default) -> follow the engine (autosession / graph store / off)

# Recipes: one terrarium-typed store for the whole graph.
await engine.apply_recipe("@kt-biome/terrariums/swe_team", session="runs/team.kohakutr")
```

`await engine.shutdown()` (or leaving the `async with` block) closes
every store the engine minted; until then a file says
`status: "running"`.

### Resuming

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`:
  build a fresh engine and adopt the saved session.
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`:
  resume into a running engine; returns the new `graph_id`.

Both also take `workspace_overrides` and `missing_images`; see the [Python API](../reference/python.md#terrarium-engine).

Resume rebuilds the graph the session holds and runs each creature in
its own working directory; it does not `os.chdir` your process.

A file cannot hold Python objects. A creature that was given a model, tools
or plugins as objects (`llm=provider`, `tools=[...]`) opens with its
configured model and without those tools and plugins, and a
`NotRestoredWarning` names what is missing. Pass `llm=` to `resume` to give
all creatures a model again; `creature.agent.add_tool(...)` and
`await creature.agent.add_plugin(...)` give the rest back.

A creature that was given a model object uses it for everything that has no
model of its own in the settings: its turns, compaction, session titles,
sub-agents and the creatures it starts on the same machine. The object cannot
go to another machine; a creature started there uses the default model of that
machine, and the result of `group_add_node` says so.

A team built in Python and saved by an earlier version may hold the settings
of its first creature only. The others then keep their conversation and last
system prompt, and get the default model and tools.

### Reading: `SessionReader`

`SessionReader` is the read-only inspection surface over a
`.kohakutr` file. It opens via `SessionStore.open_readonly`, so
reading never bumps `last_active` or flips `status`:

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # live-branch turns, reassembled
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # the raw append-only log
    convo = r.conversation()             # final snapshot (message dicts)
    chan = r.channel_messages("tasks")   # one channel's history

    r.index()                            # ad-hoc FTS index, then:
    hits = r.search("score.json", k=5)
```

`turns()` skips regenerated / edited siblings, so you see the same live
branch every viewer shows. `search()` returns hits only for indexed
sessions (`kt embedding`, or `reader.index()` for FTS ad hoc).

If you need raw read-write access, `SessionStore(path)` is still
there, but for any listing / preview / viewer purpose use
`SessionStore.open_readonly(path)` (or just `SessionReader`): a plain
open + close marks the session paused and bumps `last_active`,
corrupting recency ordering.

## Compaction

Compaction shrinks the conversation when context fills up. Configure per creature:

```yaml
compact:
  enabled: true
  threshold: 0.8              # compact when context hits 80% of window
  target: 0.5                 # aim for 50% after compaction
  keep_recent_turns: 5        # always preserve the last N turns verbatim
  compact_model: openai/gpt-6-luna  # cheaper model for the summarization pass
```

Compaction runs in the background (see [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md)): the controller keeps running; when the new summary is ready, the conversation is swapped. Each compaction is logged as an event.

The creature's own model writes the summary in the cheaper of two ways, which KT works out each time:

- **In the conversation itself.** It is asked with one more message. The provider then reads nearly all of the request from its cache, for a tenth of the price of input or less, and the model has every tool result in full.
- **From the text.** The older part goes out as a new request at the full price, with tool results of more than 500 characters shortened. That costs less where long tool results make up most of a conversation, and it is the only way when the cache has run out. It also follows when the answer in the conversation is no summary; both requests are counted then.

In a small trial with Claude Haiku 5.5 on two conversations of 63,000 and 67,000 tokens the summaries of both ways served the later work equally well. The first way cost 0.0022 USD each. The second cost 0.0041 USD for the one with many short messages, and 0.0015 USD for the one that had mostly read long files.

A cheaper model can also be chosen for every creature; it always reads the text: Settings → **Models** → **Model for compaction**, or the same entry on ktui's Settings page. One example that was tried is DeepSeek V4.1 Flash (the preset `openrouter/deepseek-v4.1-flash-1214`, not the dearer `openrouter/deepseek-v4.1-flash`): in a small trial with three long conversations its summaries served the later work as well as those of Claude Sonnet 5.6, for 0.003 to 0.014 USD and one to three minutes each. It counts from the next compaction on, in running creatures and on worker machines too. A creature's own `compact_model` comes first; `inherit` there means the creature's own model. When the chosen model fails, the creature's own model writes the summary, and the line in the chat names both. A window smaller than the creature's is no obstacle: the text is summarized in parts.

### Compact while idle

A provider keeps a conversation in its cache only for a while: Claude for five minutes, or for an hour where KT asks for it; GPT-5.6 and later for 30 minutes, or for 12 hours with `prompt_cache_options: {ttl: 12h}` in the `extra_body` of the model, where writing costs twice as much (2.5 instead of 1.25 times the price of input). Whoever comes back later pays for all of it anew. **Compact while idle** summarizes a long conversation once, about a minute before that, while the summary can still be read from the cache. It is off at first: a summary loses detail, and it costs money while nobody is there.

- **Where:** Settings → **Models** → **Compact while idle** on the page and the phone, the same entry on ktui's Settings page, `kt config compaction set when_idle <tokens|on|off>`, or `when_idle: 150000` under `compact:` of one creature (`0` = never for this one). You choose from how many tokens on; `on` is 100,000.
- **What it saves:** a conversation of 200,000 tokens with Claude Opus 5.6 (4 USD per million tokens of input, 5 when written to the cache, 0.20 read from it, 20 for output). Coming back to all of it costs 1.00 USD. The summary costs about 0.30 USD, of which 0.04 are for reading the conversation, and coming back to the 50,000 tokens that are left costs 0.25: 0.55 USD together. If you do not come back at all, the 0.30 USD are spent for nothing.
- **When it does nothing:** KT works out both ways with the prices it knows. It leaves the conversation alone when the summary would save less than a tenth, when it does not know a price, while anything runs or waits (a turn, a background job, a question to you, a model service that is away), when something is about to wake the creature before the cache is gone (a timer or schedule, a Drive that pauses or waits for a time, a wake planned in `/persistent` mode, a Gems), and when the computer slept until the cache was gone. It happens once in each idle time.
- **With which models:** only where the provider says how long its cache lasts: Claude at Anthropic (API key) and through OpenRouter, and GPT-5.6 and later with an API key at OpenAI or through OpenRouter. Claude Code too, with a `kt-claude-code` newer than 0.4.10: its answers say how long the cache lasts, an hour within the usage of a subscription and five minutes beyond it. What is saved there is usage of the plan. Anthropic does not publish how it weighs cached tokens, so KT compares list prices there as well. Not with a ChatGPT login, Gemini, DeepSeek or Grok, and not with older Claude models while they think, because these lose their cache with the next message anyway.
- **Who writes it:** the creature's own model, asked in the conversation itself, so that nearly all of it comes from the cache. A **Model for compaction** that you chose writes it instead. It has none of the conversation in its cache; KT counts it at its full price.

The line in the chat says that it happened while you were away, and opens to the summary. The session keeps every message, and editing or rerunning an older one goes back behind the summary as after every compaction.

Manual compaction:

```
/compact
```

from the CLI/TUI prompt. Useful before handing off a long session or shipping it as context into another run.

## Listing and searching sessions

The `kt serve` web UI and `GET /api/sessions` are backed by a
sidecar index: one SQLite file at
`<session_dir>/.kt-index.kvault` that caches listing-shape metadata
(name, status, last-active timestamp, agents, preview, …) per
session and exposes BM25 search over the text columns. You never
interact with it directly; it stays consistent across server
restarts and `kt run` sessions started while the server was down.

Query parameters on `GET /api/sessions`:

| Param | Default | Notes |
|---|---|---|
| `limit` | `20` | page size, at most `500` |
| `offset` | `0` | page offset |
| `search` | `""` | Words of the title, summary, paths, creatures and of what was said; every word has to be there, its beginning is enough |
| `read` | `false` | with `search`: spend about a second on reading what was said in sessions that no search has seen yet; `unread` in the answer counts those left over |
| `after`, `before` | (none) | ISO times: last active from `after` on and before `before` |
| `creature` | (none) | only sessions with a creature of this name |
| `gems` | `true` | `false` leaves out the sessions that Gems live in |
| `sort` | `last_active` | `last_active` \| `created_at` \| `name` \| `status` \| `relevance` |
| `order` | `desc` | `desc` \| `asc` |
| `status` | (none) | exact match (`running`, `paused`, …) |
| `config_type` | (none) | exact match (`agent`, `terrarium`) |
| `node_id` | (none) | exact match; filter by which lab node ran the session |
| `project` | (none) | the id of a [project](#projects), or `none` for sessions without one |
| `refresh` | `false` | incremental reconcile before listing; re-reads only files whose `(mtime, size)` changed |
| `full_rescan` | `false` | force re-read of every file (use after manually editing a `.kohakutr` on disk) |

`sort=relevance` is only meaningful when `search` is set; with any
other sort, the FTS hit-set is collected first and then ordered by
the requested field.

How the index stays in sync without manual refresh:

- **Push.** While the API server is running, each `SessionStore` it
  owns pushes updates into the index on a debounce (every 20 events
  or 5 seconds, whichever first), so the index never falls behind
  during normal use.
- **Startup reconcile.** On every server start, the index does a
  fingerprint-diff pass over the session directory and re-reads only
  the files that changed. First-ever startup does a full read of
  every file (the *bootstrap* step) and remembers it succeeded.
- **`?refresh=true`.** Trigger the same incremental reconcile on
  demand; useful right after copying a backup `.kohakutr` into the
  session directory. Refreshes are single-flighted: a request that
  arrives while a scan is already running queues behind it and skips
  its own pass only once a scan started *after* the request arrived,
  so a burst of refreshes costs at most two scans and every refresh
  still reflects the changes that made the client ask.
  `?full_rescan=true` keeps its force-reread intent and never skips.

The sidecar is safe to delete: the next listing rebuilds it from
the `.kohakutr` files. Nothing inside the index is unique state.

Programmatic listing without the HTTP layer:

```python
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)

index = get_session_index_default()
page = index.list(search="auth bug", sort="relevance", limit=10)
for row in page.rows:
    print(row["name"], row["last_active"], row["preview"])
```

## History search

Sessions are also a searchable knowledge base. After building an index:

```bash
kt embedding "fix the login"            # a part of its title
kt search "fix the login" "auth bug"
```

The agent itself can search with the `search_history` tool. Full walk-through: [History search](history-search.md).

## Disabling persistence

Sometimes you want a throwaway run:

```bash
kt run @kt-biome/creatures/swe --no-session
```

No `.kohakutr` is created. This also disables compaction's ability to recover previous rounds from disk (it still compacts in memory).

## Troubleshooting

- **The chat says that the file was damaged.** Nothing is left to do: KT put the damaged file aside as
  `<name>.damaged-<n>` and goes on in a new one with everything that could still be read.
- **Resume reports unavailable historical images.** The app and terminal check
  local `file://` references and session artifact references before opening the
  conversation. Restore the files and retry to keep the images, or confirm
  replacement with text notes when all reported references can safely be replaced.
  Lab workers inspect their own filesystem. Terminal scripts can select
  `--missing-images=ignore|warn|error`; Python callers can pass the equivalent
  `missing_images=` to `Terrarium.resume`, `adopt_session`, or `Studio.resume`.
  Python defaults to `warn`: it leaves history unchanged and may still fail at
  the next model request if that request needs an unavailable image. `ignore`
  skips inspection; `error` raises `MissingResumeImagesError` before adopting the
  session. The exception carries a `report` with counts and individual references.
  `inspect_resume_images(path)` can also return the report without starting an agent.
  Both are available in `kohakuterrarium.session.resume.images`.
- **An image disappears after resume.** Run `/repair-images` on an idle creature
  with a persisted session, then confirm the preview with
  `/repair-images --apply <confirmation>` (or the web confirmation). This only
  replaces missing originals or session artifacts in identifiable, completed older
  turns. A changed context or file set requires a fresh preview. Repair saves the
  active branch's context; recorded events and sibling branches remain intact.
  Restore or reattach images from interrupted, unfinished, or unidentified turns
  rather than replacing them automatically.
- **Compaction runs forever / OOMs.** The summary is written by the creature's own heavy model. Choose a cheap **Model for compaction** in Settings → **Models**.
- **I edited a creature, and a resumed session does not show it.** A session goes on with the config it was started with. Start a new session to use the edited one.
- **`kt resume` can't find a session I just saw.** Sessions are found by their title or file name in `~/.kohakuterrarium/sessions/`. If you moved the file, pass the full path.
- **Generated images are missing after copying a session.** Copy the sibling `<session>.artifacts/` directory too, not just the `.kohakutr` file.
- **Large `.kohakutr` files.** The event log is append-only; long sessions grow. Archive old ones or split work across sessions. Compaction shrinks the live conversation but keeps the full event history for search.
- **Sub-agent output missing from resume.** A sub-agent is saved when it starts, at most every 15 seconds while it works, and when it ends. If KT was killed meanwhile, you find what it had done until the last of these.

## See also

- [History search](history-search.md): FTS, semantic, and hybrid search over session history.
- [Configuration](configuration.md): compaction recipes and session flags.
- [Programmatic Usage](programmatic-usage.md): driving agents and engines from Python.
- [Reference / Python API](../reference/python.md#sessions): `SessionReader` / `SessionStore` signatures.
- [Concepts / history and compaction](../concepts/modules/history-and-compaction.md): how compaction works.

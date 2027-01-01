---
title: Session files for programs
summary: What a .kohakutr file holds, how a resume reads it, sessions from Python with SessionReader, and the HTTP pages of a history.
tags:
  - guides
  - session
  - python
  - http
---

# Session files for programs

For people who write programs around sessions, look after a server, or want to know what is in the file. How to use sessions in KT: [Sessions](sessions.md).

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
| `messages` | what the model of each agent had, one row for each change |
| `conversation` | conversations of sessions in an older format |
| `event_paths` | the branch each event is on |
| `turn_rollup` | tokens and cost of each turn |

The format is append-only for event data and versioned through KohakuVault's auto-pack. Binary artifacts can also live in a sibling `<session>.artifacts/` directory, so when a run generated images or other binary outputs, archive the `.kohakutr` file and its artifacts directory together.

## What persists

On each turn KohakuTerrarium records:

- **Conversations**: each change of what the model has, as raw message dicts via msgpack. Preserves `tool_calls`, multimodal content, and metadata.
- **Event log**: one entry per chunk, tool call, sub-agent output, trigger fire, channel message, compact, interrupt, or error. This is the canonical history.
- **Sub-agent conversations**: saved while the sub-agent works and when it ends, so you can inspect what it did after the fact.
- **Memory and channel messages**: per-agent and per-channel.
- **Job records**: outputs of long-running tools and sub-agents.
- **Resumable triggers**: any `BaseTrigger` subclass with `resumable: True` serializes to `state` and restores on resume.
- **Config snapshot**: the fully-resolved config at run time, so resume can rebuild the agent even if the on-disk config changed.
- **Binary artifacts**: generated images and similar binary outputs written under `<session>.artifacts/` beside the session file.

## What a resume reads

A session that goes on reads the newest state of each conversation and the end of the log
behind it, so a long history opens nearly as fast as a short one. The whole log is read
when that is not enough: for a session of an older KT, a damaged row, or a turn that a
kill cut off on another branch. Saved tools are never executed again.

## Ids after resuming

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

After graphs merge, resuming a retired source file follows its recorded successor
to the current graph and its latest conversation. If that graph is already
running in the same engine, resume returns it without rebuilding its creatures.
A session that runs already is always the answer as it is: other folders or another
model in the request change nothing; change them on the running session.
History viewing and explicit forks still use the file you selected. A missing
successor, unfinished merge checkpoint, or ambiguous later split stops resume
with an error; select the current session explicitly instead of reopening stale
history. Retain referenced successor files when archiving a merged run.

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
sessions (`kt history index`, or `reader.index()` for FTS ad hoc).

If you need raw read-write access, `SessionStore(path)` is still
there, but for any listing / preview / viewer purpose use
`SessionStore.open_readonly(path)` (or just `SessionReader`): a plain
open + close marks the session paused and bumps `last_active`,
corrupting recency ordering.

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
| `project` | (none) | the id of a [project](sessions.md#projects), or `none` for sessions without one |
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
range and restart without a cursor or history ID. The history ID belongs to the
session: it is the same while the session runs, when it is read from its file, and
after it was opened again.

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

## Edit and regenerate after compaction

Compaction changes the live prompt, but it does not erase the append-only event log. Studio identifies editable user messages with the persisted `event_id`, `turn_index`, and `branch_id`. Save & Rerun and Regenerate build a new branch from the target history, reusing only summaries whose source history remains compatible. Representations that depend on modified content are not reused. The previous branch and every later event remain available for branch navigation and resume. If the locator is missing, ambiguous, points to injected mid-turn input, or conflicts with the selected branch, the operation fails without changing history.

## Multimodal edit, regenerate, and branch

When history is stable, editing and regenerating a user turn rebuild its original text, image, and file parts from the event log. Regenerating reuses those parts; an edit supplies the new part list and opens a sibling branch. Continuing an older branch gives the model what it had on that branch, including after resume. In Studio, editing only the text retains attachments; deleting or replacing one affects only the new branch.

Saved assistant messages and settled tool results retain their structured content and call/result pairing. A failed tool may return diagnostic media or partial files; its saved output remains structured, with error and exit status recorded separately. Replaying a settled result does not execute the tool again. Different generated image bytes use different artifact paths, so a new sibling does not overwrite the earlier generated image. A settled background result is available to compatible branches that retain its call, but not to a branch that excludes that call; saving a result does not itself continue an unselected branch.

Inline bytes are immutable copies: data URLs and inline file contents, including binary `FilePart.data_base64`, are retained in saved history, so mutating a derived workspace copy of an extracted file does not change later replay. The bytes of a sound or a video that a tool returns become a file beside the session instead. Binary files are not reduced to display placeholders before storage. Request preparation still uses the existing file reader and provider capabilities; saving bytes does not imply that every MIME type is readable by the model, and display previews continue to omit base64 payloads. Live workspace paths (`file://` and similar) remain dynamic and are reread from disk when a request is prepared.

Generated artifacts live beside the session file in `<session>.artifacts/` (`generated_images/`, `generated_videos/`, `tool_outputs/`). An explicit `--session` path, programmatic `session=`, or `Terrarium(session_dir=...)` owns those artifacts even when `KT_SESSION_DIR` points at a different default directory. Outgoing provider requests resolve stored artifact URLs to data URLs at the provider boundary; the saved conversation keeps the compact session-relative reference. Local images are resolved only for the content the provider selects: images removed by an existing request budget, or from roles the provider does not send as images, do not need to be readable for that request.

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
- A resume restores stored messages and references, not missing artifact files, processes, or external side effects. Archive the session file together with its artifacts directory. A local image that is missing fails the request while the model has not answered it yet, instead of silently disappearing. Once the model has answered, a note with the name of the file takes its place in the request; the stored conversation keeps the reference, so the image is back when its file is. Remote URL availability is not guaranteed.
- These guarantees cover the framework's text/image/file representations and the selected provider's capabilities. They do not promise lossless visual summaries or cross-provider history migration.

## Stable multimodal history with compaction

An edit to an uncompressed tail can reuse a summary whose source inputs are unchanged. Editing a turn consumed by that summary instead rebuilds the target prefix without the dependent summary. Returning to an earlier branch, also after a resume, uses that branch's effective context, including retained media and call/result relationships. Restoration alone does not rerun the original tools or summarization.

Compaction sends a textual projection to the summarizer, not the original images for visual analysis. Media already replaced by the selected summary need not reappear in a later provider request, although the original events and available artifact files remain in the saved history. A later tool result that the summary did not consume is not covered merely because its call came from an ancestor turn; existing provenance and context-elision rules still apply.

Tool output that had been shortened for the model stays shortened when a session is resumed or a branch is opened again. Local-media availability is checked only for the final effective provider input, so excluded media do not block continuation and required missing media still fail explicitly. These rules apply to stable history, not history operations during active compaction or background work.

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

## Converting older formats

Some older writers recorded canonical messages with event, turn, and branch IDs
without updating the session format marker. Migration preserves those event logs,
snapshots, and compaction references rather than translating them again.

If a session mixes canonical history with legacy history, snapshot-only agents,
or agents with only observability events, migration refuses before creating a
destination. Duplicate or invalid event IDs also require explicit repair. The
original session remains intact; migration does not guess new identities or
automatically repair a previously migrated file.

## Runtime storage boundaries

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

## Inspecting an offline session from a checkout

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

## Web resume preflight metadata reads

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

## Saved Conversation statistics on demand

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

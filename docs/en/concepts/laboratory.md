---
title: Laboratory layer
summary: How KohakuTerrarium spans multiple machines. Covers the WebSocket-based transport, custom packet system, and the transparency tricks that let Studio and Terrarium treat a remote node as if it were local.
tags:
  - concepts
  - laboratory
  - multi-node
---

# Laboratory layer

The **Laboratory** (in the codebase: `kohakuterrarium.laboratory`,
informally "Lab") is the network layer that lets one KohakuTerrarium
host coordinate creatures running on remote machines. It sits between
the management tier (Studio) and the runtime engine (Terrarium), and
its entire job is to make the rest of the framework *not notice* that
the network is there.

This document covers the design end-to-end. For day-to-day operator
tasks (running `kt serve start --mode lab-host`, adding workers, picking
node-targeted credentials) see the [Laboratory guide](../guides/laboratory.md).

## Two hierarchies, one mental model

Every server is the host of a laboratory. Whether it has workers makes no
difference to the layering, except for the network hop.

### One computer

```
user-facing UI (web / CLI / TUI / desktop)
      │
      ▼
    Studio              ← management framework
   (catalog · identity · sessions · persistence · editors · attach)
      │
      ▼
    MultiNodeTerrariumService   ← knows the nodes; here only `_host`
      │
      ▼
    Terrarium           ← runtime engine: graph, channels, hot-plug
      │
      ▼
    Creatures           ← the actual agents (LLM + tools + …)
```

One process and no network: nothing listens for workers, and what a
creature of this computer does waits for no other machine. This is what
`kt serve` boots by default. `kt run` uses the engine directly.

### With workers (Settings → Machines or `--mode lab-host`, + lab-clients)

```
        ┌────────────────── HOST PROCESS ──────────────────┐
        │  user-facing UI                                  │
        │       │                                          │
        │       ▼                                          │
        │     Studio                                       │
        │       │                                          │
        │       ▼                                          │
        │  MultiNodeTerrariumService                       │
        │       │                     │                    │
        │       ▼                     ▼                    │
        │  node `_host`:        HostEngine (Lab L1–L4),    │
        │  Terrarium,           one node per worker        │
        │  Creatures                  │                    │
        └───────┬───────────────────────────────┬──────────┘
                │ ws://host:8100                │
                │                               │
        ┌───────▼─────── WORKER 1 ──────┐   ┌───▼────── WORKER N ──────┐
        │  ClientConnector              │   │  ClientConnector         │
        │     ├ TerrariumRuntimeAdapter │   │     ├ …adapters…         │
        │     ├ TerrariumEventsAdapter  │   │     │                    │
        │     ├ TerrariumNodeAdapter    │   │     ▼                    │
        │     ├ TerrariumFilesAdapter   │   │  Terrarium               │
        │     ├ TerrariumSessionAdapter │   │     │                    │
        │     ├ StudioDeployAdapter     │   │     ▼                    │
        │     ├ StudioCatalogAdapter    │   │  Creatures               │
        │     ├ StudioIdentityAdapter   │   └──────────────────────────┘
        │     └ IdentityCache           │
        │        │                      │
        │        ▼                      │
        │  Terrarium                    │
        │        │                      │
        │        ▼                      │
        │  Creatures                    │
        └───────────────────────────────┘
```

Studio still calls one `TerrariumService` Protocol. Behind the
Protocol, `MultiNodeTerrariumService` fans out and routes per-creature
operations to the right node. Studio never imports the Lab.

This computer is a node like the others, with the id `_host`: creatures
run on it, and a team can span it and its workers. The service asks it
directly instead of over the network. Workers run the same `Terrarium`
class with the same session store layout; they connect outward instead of
accepting connections.

`machines/node/host.py:HostNode` holds what belongs to one host: the
engine, the service, the connected workers and the copies of their
sessions. A server without accounts has one. With
[user accounts](../guides/authentication.md#layer-4-user-accounts) each
account has its own, and two of them share nothing. The switch in Settings → **Machines** and `--mode lab-host` open
one address for the workers of all of them; the token a worker shows decides
which host it joins.

### Two ways to be let in

A worker shows one of two things when it connects:

- **The pass code**, one for all workers of an account. Whoever knows it can join, so it is accepted at the port
  of the laboratory only, in the user's own network.
- **A key of its own**, from [pairing](../guides/laboratory.md#let-a-computer-of-another-network-join). The worker makes an Ed25519
  key pair and keeps the private half in `joined.json` of its folder; the host keeps the public half with the
  account in `remote-access/machines.json`. A copy of that file lets nobody in.

Pairing happens over HTTPS: the worker sends the code, its name and its public key, both sides show a number, and
after somebody at the host allowed it the worker gets the id of the pairing and the public key of the host.

Neither key is ever sent. At each connection both sides sign a letter with the address in it and two fresh random
numbers, one of each side:

```
worker                                      host
  HELLO  pairing id, number of the worker  ->
  <-  prove: number and signature of the host
  (is it the host this worker was paired with?)
  proof: signature of the worker           ->
                                            (is the pairing known, does the key fit?)
  <-  WELCOME, or REJECT "removed"
```

The host signs first. A worker with a new address thus knows that the same host answers before it signs anything,
and a stranger who gets the old address of a tunnel learns nothing it could use. Passing the letters on to the real host does not help
that stranger: the host signs its own address, which is not the one the worker went to. A worker
that a proven host calls removed stops asking and waits for a new pairing.

Paired workers come in at the entrance of `api/remote_access`, on the path `/pair-machine/line`. That entrance answers
three paths for them, and everything else there is refused.

### Over the SSH of the user

A [server added over SSH](../guides/laboratory.md#add-a-server-you-reach-with-ssh) is a paired worker too, but the host
comes to it. One process of the user's own `ssh` runs a Python there and carries everything: looking around, installing,
and then the bytes of the laboratory.

- **Pairing** needs no number: whoever may log in vouches for the server. The host makes the key pair and
  sends the private half through the SSH line into `joined.json`, which only that user can read.
- **The worker listens at no port.** It waits at a socket file in a new folder that only its user can enter, never in the
  home, which may be a share that takes no sockets: in the temporary folder, else in the one of the login
  (`XDG_RUNTIME_DIR`), which goes away with the last login. When the file is gone it makes another. It writes the
  path into `meeting.json` of its own folder. What `ssh` started carries the bytes between that file and the host, never
  more than 8 MB ahead of the other side. Both then prove their keys as above.
- **The line may end at any time.** The worker goes on and waits for the next one, which takes the place of the former.
- **Several computers with one home folder:** `meeting.json` names the computer the worker runs on, and the worker counts up
  in it every 20 seconds. As long as it counts, no second worker is started; the host goes on to that computer through
  the login. Neither locks nor clocks of the share decide: whoever wants to know watches the count for 70 seconds by its
  own clock. A worker that was cut off and finds another one in the file when it comes back ends. The KT here
  says in the same way, in `ssh-machines-kept.json`, that it keeps the lines (`utils/process/claim.py`).

Only that last step forwards a port (`ssh -W`). A server that is one computer may forbid forwarding, and Windows as the
host needs nothing beyond the `ssh` it has. The code is `machines/by_ssh/`, on top of `hypha/`.

## Why WebSocket

The Lab transport is plain WebSocket (`wss://` in production), not
gRPC, raw TCP, or QUIC. Three reasons:

1. **It traverses Cloudflare / nginx / corporate proxies** unchanged.
   A single TCP/443 hop carries the entire protocol. No firewall
   rules, no separate signalling channel.
2. **The browser can speak it.** Studio's web UI and the worker
   client use the same wire format and the same envelope codec.
3. **It's bidirectional and message-framed.** The L2 envelope sits
   one-to-one inside a WebSocket binary frame; we never have to
   reinvent message boundaries on top of a byte stream.

WebSocket is not load-bearing on the design: the
[transport layer](#four-layers) is a small Protocol that
`InProcTransport` also implements (used by every test). Swapping in
QUIC or a Unix socket would mean writing a new `laboratory/_internal/transport_*.py`.

## The packet system

Every byte between two Lab nodes is framed as an **envelope**. The
envelope is custom (not protobuf, not gRPC) for one concrete reason:
we need to ride raw binary payloads (file bundles, session-event
blobs, tokenizer state) without paying the base64 inflation a flat
msgpack design would force.

### Wire format (L2)

```
+------------------ envelope on the wire ------------------+
| 4 bytes  big-endian uint32        header_len             |
+----------------------------------------------------------+
| header_len bytes                  msgpack-encoded header |
|   { from, to, kind, stream_id, seq, flags,               |
|     payload_len, sig_len }                               |
+----------------------------------------------------------+
| header.payload_len bytes          raw payload            |
+----------------------------------------------------------+
| header.sig_len bytes              raw signature          |
+----------------------------------------------------------+
```

The header is msgpack (small, schema-flexible, fast). The payload is
arbitrary bytes; the L4 codec decides how to interpret them.

See `src/kohakuterrarium/laboratory/_internal/envelope.py` for the
implementation.

### Four layers

| Layer | Concern | Key files |
|-------|---------|-----------|
| **L1** Transport | byte stream between nodes (WebSocket or in-proc) | `laboratory/_internal/transport/ws.py`, `laboratory/_internal/transport/inproc.py` |
| **L2** Envelope | framing, routing metadata, signatures | `laboratory/_internal/envelope.py` |
| **L3** Connection | handshake, heartbeat, addressing, membership | `laboratory/_internal/host.py`, `laboratory/_internal/client.py`, `laboratory/_internal/protocol.py` |
| **L4** Verbs | user-visible delivery primitives + APP namespacing | `laboratory/verbs.py` (`Channel`, `Topic`), `laboratory/_internal/app/` (`AppMessage`) |

### Envelope kinds

| Kind | Purpose |
|------|---------|
| `SEND` | point-to-point delivery (L4 `Channel.send`), load-balanced across subscribers |
| `BROADCAST` | pub-sub fan-out (L4 `Topic.publish`); every subscriber receives a copy |
| `APP` | structured application message: `{namespace, type, body}` with optional request/response correlation |
| `ACK` | acknowledgement for ack-required `SEND` |
| `HELLO` / `WELCOME` / `HEARTBEAT` | connection lifecycle |
| `CONTROL` | framework-internal (subscribe, register_creature, …) |

Almost everything Studio and Terrarium do over the wire is an
**APP** envelope. APP carries the namespace (e.g. `terrarium.runtime`,
`studio.identity`, `terrarium.session.sync`), a type (the verb within
the namespace), and a msgpack body. Both ends register *extension
handlers* per namespace; the dispatch table is the only thing they
need to agree on.

A request for a namespace or type the receiver does not have is answered at
once, and the caller gets `ServiceNotAvailableError` (HTTP 502). The answer is
not remembered: a handler registered a moment later serves the next request.
Messages without a request id are never answered.

Other requests that get no result also end before their timeout, each with a
subclass of `RequestEndedError` (HTTP 502): `RequestFailedError` when the handler
raised, which names the operation and leaves the traceback in the log of the
node where it happened; `RequestAbortedError` when the other node is not
connected or leaves; `RequestRefusedError` when a worker asks another worker for
something only the host may ask for.

`GET /api/nodes` gives the
reason next to a worker's `unreachable` status, and the response header
`X-KT-Unanswered-Nodes` of `GET /api/sessions/active` names the workers whose
sessions are listed as last known.

## Transparency goal 1: Studio sees one system

Studio never knows whether a creature lives in-process or on a remote
machine. The `TerrariumService` Protocol
(`src/kohakuterrarium/terrarium/service/service.py`) has methods like
`add_creature`, `list_creatures`, `chat`, `connect`. Three
implementations satisfy it:

- `LocalTerrariumService`: calls the in-process Terrarium directly.
- `RemoteTerrariumService`: packs the arguments into an APP request
  on `terrarium.runtime`, sends it, unpacks the response. One
  instance per connected worker.
- `MultiNodeTerrariumService`: owns a `LocalTerrariumService` for this
  computer plus one `RemoteTerrariumService` per worker, routes
  per-creature ops by a `creature_id → home_node` registry, fans out
  global ops.

On a server Studio always holds the composite. Every Studio method that
once called `engine.add_creature(...)` now calls
`service.add_creature(..., on_node="worker-1")`. The hop disappears.

## Transparency goal 2: Terrarium sees one engine

Channels and graph topology are also single-namespace. A creature
calling `send_channel("ch1", "hello")` on worker-1 should deliver to
every listener (including listeners on worker-2) exactly as if both
creatures lived in the same process. The Lab achieves this with two
mechanisms:

- **Cross-node connect** (`terrarium/multi_node/channels/replication.py`).
  When the user calls `service.connect(creatureA, creatureB)` and the
  two creatures live on different workers, the host:
  1. Adds the channel object on both workers' graphs.
  2. Wires sender's send-side on sender's worker.
  3. Wires receiver's listen-side on receiver's worker.
  4. Cross-subscribes via `terrarium.broadcast` so a local send on
     sender's worker fans out to receiver's worker, where the inject
     path replays into the local channel registry.
  5. Records the link in `service._cluster_links` (a `set[frozenset]`
     of `(node_id, graph_id)` pairs).
- **Output-wiring forwarder** (`TerrariumOutputWireAdapter`).
  Output-wire targets that point at creatures on other workers are
  resolved through the broadcast adapter the same way.

After cross-node connect, the two workers' graphs form a *cluster*:
a logical multi-creature graph spread across machines. The host's
`MultiNodeTerrariumService` uses the cluster set to fold listings
(`list_creatures` shows the union; `list_channels` deduplicates by
name), so the frontend sees one connected component even though
each worker keeps its own engine graph.

Hot-plug works the same way: the service sends the new creature to the
node it names. A creature spawned with `group_add_node` runs on the node of
the creature that spawned it, or on the connected worker its `machine` names.

For a child elsewhere the host checks the rules and the limits of the whole
graph, holds a place for it, and has the other node start it. The creature's
folder, its model choice and the plugin policies of its creator go along; a
package must be installed there. The child gets an engine graph of its own,
which the host links to its creator's, so both are one team without a channel.
A limited account can name only workers where a folder is open to it.

The other group tools and the Drive tools cover the whole graph. A node knows
only its own part, so it asks the host (`terrarium.group`). The host gathers the
parts of the other nodes, applies the same rules as on one node, and has each
node carry out its part. It answers a node only for the creatures that node runs.
A graph on one node asks the host only before it starts a creature, because one
may be starting on another node.

`/fork` asks the host too (`studio.fork`), wherever it was typed. The host has a copy
of every part, so it copies the whole team, and the new session is on its computer. A
session that is all on the host is copied where it runs.

The host also tells a plugin on any node what became of a session it remembers
(`studio.sessions`), such as that the user deleted it, for the host has the list.

- While a node that a change needs is away, nothing changes and the answer says
  since when. It is not carried out later either. A `group_send` message waits.
- When a creature is removed while the node of one of its children is away, that
  child goes to the creator above when its node is back. The host keeps a note of
  it in its session folder, so it may be restarted in between. If that creator is
  removed as well after such a restart, before the node is back, the child may be left
  without a creator.
- A channel that you delete yourself is deleted on the nodes that are there. One
  that is away deletes it when it is back, unless the graph has a new channel of
  that name by then. A note in the host's session folder waits for that, also over
  a restart of the host.
- Without the host a creature still changes the part of its team on its own node.
- When a node's part of a graph falls apart but creatures elsewhere still connect
  the pieces, they stay one graph.
- A Drive stays on the node of the creature it is assigned to. When the
  user resumes the session on another node, it goes there with it.

## Sessions: mirrored by syncing events

### Authoritative writer + read-side mirror

Every running creature has exactly one **authoritative** `SessionStore`
(a SQLite file via KohakuVault) on the worker that hosts it. There
is exactly one writer per session file. All events the creature
generates land in that file first.

At the moment the worker attaches the store, it also installs a
**`SessionEventTee`** (`session/sync/send.py`). The tee:

1. Synchronously snapshots the store's `meta` and enqueues it as the
   first wire message.
2. Subscribes to the store's append callback.
3. Pumps every event over an APP message on namespace
   `terrarium.session.sync` (type `meta` for the snapshot, type
   `event` for each append), addressed to the host.
4. Sends the `meta` keys that changed after each graph checkpoint, so
   members and channels added later come back on resume. What is chosen
   for a creature (its model, plugins, tools, their options, prompt
   edits, the branch it shows) is sent as soon as it is saved.
5. Sends every channel message (type `channel`) under the number it
   has in the worker's file. It first asks what the mirror has.
6. Sends what the creatures and their plugins keep (types `state` and
   `state_piece`): timers and other triggers, pinned messages, known
   files, counts, the scratchpad, inputs that wait for their turn,
   which creatures the user stopped, the conversation of an outside
   program, and what a plugin saves with `set_state` and
   `set_session_state`. Every row of the `state` table goes, except
   those named in `session/store/records/state_rows.py`, and a row
   that was deleted is deleted in the mirror too. This happens when no
   record waits: writes that follow quickly go together, and only rows
   that the mirror does not have. At the end of a session this goes
   before the session counts as sent, because a resume reads it from
   the mirror. A value over 8 MiB, or one that is no plain data, stays
   on the worker, and its log says so.
   The conversation as the model reads it goes the same way (types
   `conversation` and `conversation_piece`; a row up to 48 MiB). A
   session that goes on elsewhere sends the same system prompt and
   messages again, so the provider's cache of them still applies.
   The Drives beside the session file go the same way, row by row
   (types `drives` and `drives_piece`). So the Drives can be read while
   the machine is away, and they are there wherever the session is
   resumed. The mirror wakes nobody for them: only the machine that
   runs the session does.
7. Sends the conversation of each sub-agent that has ended (types
   `runs` and `run_piece`), one small piece at a time and only while
   nothing else waits. A broken transfer goes on where it stopped.

The host runs a **`SessionMirrorWriter`** that receives those
messages and writes them into a **mirror store** under its own session
directory (`<KT_CONFIG_DIR>/sessions/mirror/<graph_id>.kohakutr`). The
mirror is a real `SessionStore`, identical to the worker's, just
opened in append-only fashion against the wire-driven stream.

Studio's read APIs (history, viewer, search, fork) read from the
mirror, never from the worker. The mirror is local SQLite, so paging
through ten thousand events doesn't round-trip per page.

### Ordering and durability

- The tee uses a per-session outbound asyncio queue. Events are
  delivered in append order to the host. If the link drops, the
  pump retries with bounded backoff; events are buffered, not
  lost. Events the queue has no room for are read from the worker's
  file and sent before newer ones.
- When graphs on a worker merge or split, the tee first sends what the
  new session file holds and the mirror does not, so the mirror of
  every resulting graph has the whole history.
- The mirror writer applies meta keys first (so `config_path` /
  `config_snapshot` land before any event), then appends events as
  they arrive. Per-key writes are isolated: a single failing key
  doesn't abort the rest.
- A session resumed from a saved file outside the mirror folder is
  mirrored into that same file. `mirror/continued.json` lists these
  files, so this also holds after the host restarts.
- When a start fails and the worker deletes the new session file, it
  asks the host to delete the mirror too.
- When a session ends, the tee still sends what is waiting. A worker
  that shuts down waits up to three seconds for this. What is left is
  sent at its next start: `mirrored-<worker>.json` in the worker's
  session folder lists the sessions to check, and the host answers
  what its mirror holds. A mirror that was deleted is left alone.
- Mirrors that were made without channel messages get them once, when
  a worker that can send them starts: it looks through its session
  folder and the files left from resumes, and writes
  `.kt-channels-<worker>` when it is done.
- The finished conversation is saved in the worker's file only. The
  history list and the overview replay it from the events.
- When another machine has the session by then, the host names a
  part instead. The worker sends its whole file under that id into
  `mirror/parts/`, which no list shows. The host appends the rows
  after the last common one to the session as a branch, where the
  session runs or into its file, and deletes the part. It waits,
  also over a restart, while the machine that has the session is
  away.
- When a merge absorbs a session, its mirror is closed and leads to
  the mirror of the merged session on resume, as on a single host.
- When a session is deleted, the host deletes its mirror and has the
  worker delete its own file, and the artifacts only when the user
  chose that. For a worker that is away, a note in the host's session
  folder waits, also over a restart, and is carried out when the worker
  joins, before the host asks what it runs. Until then the host takes
  no events of that session.
- The host's mirror file is best-effort. The worker's local file is
  always the source of truth for resume.

### Why this design

Two reasons it's mirror-by-event rather than mirror-by-snapshot:

1. **Live reads.** Studio's history viewer can show events the
   moment they arrive; no polling, no eventual-consistency
   surprises on the order of seconds.
2. **Disconnection survival.** If a worker drops mid-conversation,
   the host still has every event up to the disconnect (Studio
   keeps responding to history queries). When the worker reconnects,
   the tee asks what the mirror holds, sends what is missing from
   the worker's file, and goes on with the next event.

The trade-off is that a session lives in two places. We always treat
the worker's file as authoritative; the mirror exists for read
convenience and as the disk image we push BACK to the worker on
resume (see below).

### Why we don't shard the session

Each creature/graph has exactly one file. We considered per-event
fan-out to multiple mirrors and rejected it because:

- KohakuVault's SQLite append is already fast (~50 µs per event).
- One file simplifies fork / search / viewer code paths.
- The mirror is a faithful replica; you can `cp` it off and resume
  on any node.

## Resume: pushing the disk image back

Resume runs the same `engine.adopt_session(path)` it always has,
but in multi-node mode, the path lives on the host and the engine
lives on a worker. The host bridges that gap:

1. On the History page the user picks worker-1 under **Resume on** and resumes a
   saved session. The frontend sends
   `POST /api/sessions/{sid}/resume {"on_node": "worker-1"}`.
2. The route opens the mirror file, checkpoints any in-memory writes
   (`mirror.checkpoint(sid)` flushes the SQLite WAL), reads the raw
   bytes, and streams them to worker-1's `terrarium.files` adapter
   under the `config://resume/` scope.
3. Once the bytes are on the worker's disk, the route calls
   worker-1's `terrarium.session.resume` adapter with the absolute
   path of the just-pushed file.
4. The worker's adapter calls `engine.adopt_session(local_path)`
   which reads meta, dispatches to either single-creature
   (`_resume_agent_into_engine`) or multi-creature
   (`_resume_terrarium_into_engine`) rebuild, attaches the store,
   and starts every adopted creature.
5. The worker's `WorkerSessionAttacher` installs a new
   `SessionEventTee`; subsequent events from the resumed creature(s)
   flow back to the host mirror as if they had been spawned there
   in the first place.

### Why a config snapshot lives in the meta

For a recipe-defined creature, the worker can `Agent.from_path(...)`
because the recipe folder exists on the worker's filesystem. But
inline-spawned creatures (the SDK case, and recipes where the user
typed `--home-dir` to isolate worker disks) often have no folder to
load from on this machine. To make those resumable on any node, the
worker's `_ensure_store_meta`
(`src/kohakuterrarium/machines/answers/_worker_session.py`)
captures the full `AgentConfig` via `pack_agent_config` and stores it
under `meta["config_snapshot"]`. The graph manifest of the session holds
the same for every creature, and resume rebuilds from it. Both have marks where
a key was ([Keys and passwords](../guides/sessions.md#keys-and-passwords-in-a-session)):
another machine needs the config file or its own copy of the key. Only a session
without a manifest uses `config_path` when the folder exists, and the
snapshot otherwise (`session/resume/resume.py::_rebuild_agent`).

### Single-creature resume

For one creature on one worker:

```
host: read mirror bytes
host: terrarium.files.write_stream → worker (config://resume/<sid>.kohakutr)
host: terrarium.session.resume(path) → worker
worker: engine.adopt_session(path)
        → resume_into_engine → _resume_agent_into_engine
        → resume_agent_async (reads meta, rebuilds Agent, injects saved
          conversation + memory + triggers, attaches store)
        → add_creature(rebuilt_creature)
        → attach_session(graph_id, store)
worker: WorkerSessionAttacher.attach(creature_id)
        → installs SessionEventTee for future events
host: register session in _meta; respond with the synthesized Session handle
```

### Multi-creature graph resume

For a cluster spanning multiple workers (each worker hosts part of
the cluster's connected component), the user passes a `members`
list:

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

The route:

1. Validates every named worker is connected (so we don't push to
   some and fail on others, leaving a half-resumed cluster).
2. For each member: runs the single-creature resume flow against the
   member's `(sid, on_node)`.
3. After every member is back up, **re-issues `service.connect`** for
   each cross-node link encoded in the cluster meta, so
   `_cluster_links` is repopulated and channel sends fan out the same
   way they did before close.
4. Returns the combined `Session` handle with `cluster_members`.

The cluster member list is persisted at `stop_session` time into
each member's mirror meta, so a cluster can be auto-discovered from
any member's saved file (the route does this when `members` is
omitted).

A session whose last creature was removed is no member any more: its
file gets `removed_at`, on its worker and in the mirror, and keeps the
`cluster_members` it had. The session index lists it as the team it
names, no resume starts it, and the key goes once the session has a
creature again. A file without the key, whose last recorded change of
the team took its last creature, gets it at the first look of the index.

`tests/e2e/machines/test_journey.py` drives this from end to end.

### Runtime topology changes

What the user or a privileged tool adds or removes after a recipe has been
applied is written, with the rest of the graph, into the graph manifest of the
session after every change, and a resume rebuilds from it. See
[the live graph manifest](impl-notes/graph-and-sessions.md).

### What a resume does in each case

| Case | What happens |
|----------|--------|
| One creature on one worker | The flow above |
| A recipe on one node, with any number of creatures | That node rebuilds its graph with `_resume_terrarium_into_engine` |
| A team over several workers | Each worker rebuilds its own graph; the host connects them |
| A team, one machine of which is away | The others resume, its creatures join once it is back |
| A worker that the request names and that is offline | 404 with the name of the worker; reconnect it or name another one |

A recipe file has no field for the node of a single creature: it runs whole on the node one picks. A team over
several nodes is made with `add_creature(on_node=…)` and `service.connect`, or on the page.

## While a node is away

A worker that loses its connection keeps running its creatures and joins
again by itself. Until then the host remembers what it runs. The
[guide](../guides/laboratory.md#when-a-worker-is-away) says what a user sees; this is what the nodes do:

- Its creatures, their ids and its sessions stay its own. Another worker
  that names one of them is ignored, and new creatures get other ids.
- A team that spans it is a team again as soon as it is back. When its process
  was started again, or the host too, the host resumes there what the running team misses.
- What was recorded meanwhile is sent to the host's mirror.
- `group_status` still lists its creatures, as they were known last and with
  the time it left. The other group tools change nothing that needs it, and say
  so, except for the next point.
- Its creatures and channels can be removed, and its creatures stopped, by you or by a
  creature, which can also pause and kill them. For the team that counts at once; the
  worker does it when it is back, also after a restart of the host. A creature that
  you made privileged meanwhile is left alone when another creature had asked for it,
  and one whose session was resumed since is not stopped. Starting takes back a stop
  that waits for the machine, and resuming a pause; otherwise both need the machine.
- Its sessions can be stopped or ended as a whole. What a session has on other machines
  stops at once; the part on this one does when it is back, also after a restart of the
  host. Until then the session shows `stops once it is back` or `ends once it is back`;
  **Keep it running**, starting one of its creatures or resuming it on another machine
  takes that back.
- In a team that goes on without it, and in the graph, its creatures stay visible in
  grey with `away since` and what waits for them. Stop, start and remove are there as
  for any other creature. The graph does not show which outputs they are wired to.
- That team keeps its id, its name and its place in the lists, also when the machine of
  its first part is the one that is away. Its chat, its channels and the graph show the
  rest of it, and it can be renamed and stopped as before. `going_on` in
  `GET /api/lab/status` has the ids of such teams. A new name, notes and what you mark as
  a decision in a channel meanwhile reach the machine when it is back.
- The channels of the team go on, also when the team was started on the machine that is
  away: the others read and write there, and you can add, change and remove channels.
- Creatures that you parted from each other stay parted when their machine or the host is
  back.
- The chat of such a creature, in the browser and in ktui, shows what the host's mirror
  has of it, with the time up to which that reaches. What the mirror does not have
  shows once the worker is back.
- Its [pearls](../guides/canvas.md) and the memory notes of the session can be read from the mirror
  too, also after a reload. A text you change is kept in your browser and saved once the
  worker is back. Notes can be changed only then; drives, plugins and notes for later
  sessions are on the worker alone.
- The conversation of a sub-agent can be read from the mirror as well. It is sent once,
  when the sub-agent has ended, after everything else, so over a slow line it can take
  a while; what had not arrived shows once the worker is back. A worker with an older
  KohakuTerrarium sends none.
- Channel messages, `group_send` messages and wired outputs for its creatures
  wait on the sender's machine and arrive in order, each once, when it is back.
  They wait as long as it takes, on disk, so that they also outlive a restart of
  the sender's machine; a direct message or a wired output then goes on once the
  sender's session is resumed. What a creature says on a channel right after a
  restart, before the other machines listen again, waits in the same way. The
  sender is told when the receiver was removed or no longer listens. `group_status` shows a creature how many of its messages
  wait, and for whom.
- The list of saved sessions marks what ran there as `machine away`. Once the
  worker is back they are running again, also when its process was started again
  meanwhile. Until each one runs, the page says that it is being resumed, and `returning`
  in `GET /api/lab/status` names it. A creature whose turn was cut off then waits for
  **Continue**, with what it had answered so far. If the
  host was started again too, such a creature goes on by itself like those of the
  host, unless the worker had crashed or lost its power: then it waits for
  **Continue** all the same. One you had stopped stays stopped. `kt serve start --no-resume` turns both off.
- A session that does not come back says why: on the first page, in History, and for a
  creature of a team also on the graph and in its chat (`did not come back`). After a
  failure that may pass, such as a lost connection or a file that is still open, it is
  tried again after 5 and 15 seconds and 1, 3 and 10 minutes, and the page says when. A
  missing folder or a damaged file waits for you, as does what failed every time. `Retry`
  brings it back at once; a turn that was cut off goes on or waits for **Continue** as
  above. `Dismiss` leaves it as
  it is; you can still resume it from History. What you write to such a creature
  meanwhile waits for it.

A worker can also hang, or its network can go silent without closing the
connection. After about one and a half heartbeats without a sign of life
(7.5 seconds), reading its creatures ends with "machine 'worker-1' does not
answer". Anything the worker sends counts as a sign of life, so a large answer
over a slow line is waited for.

A worker that only answers late holds up nobody else. The lists, the graph, the channels
and the chat of a team open at once with what it said last, and what is new follows when
its answer is there. When it has said nothing for 20 seconds, `last known` stands at its
name. Only what needs that very worker waits for it.

What you send to a creature or channel on a worker that hangs or is away is not
lost. A note says that the message waits, and it arrives once, in order, when the
worker answers again or is back, also when you have closed the page. While the
worker is away the chat shows its creatures as `away`, and your message above
the text box, where you can take it back. An answer you gave to a question before the
worker was known to be away waits in the same way and counts before what you wrote after it. A question
that is still open can be answered at once, in the browser and in a terminal: the host keeps the answer, the
question says that it waits, and you can take it back until the worker is there. Such a question also stays in
**For you to decide** and in every number and notification, with the name of the machine that is away. When the session goes on on another
worker, the message arrives there. It waits at the host for as long as it takes,
also over a restart of the host, and the chat shows since when. It is sent with
the rights your account has when it goes out, and it is gone when you delete the session. On a worker with an older
KohakuTerrarium, what had not arrived when it hung is lost.

You need not wait for it: resume its session on another connected worker.
The session belongs to that worker, or to the host, from then on. When the first one
comes back, it stops its copy and says so in its log. What it did alone becomes a branch
of the same conversation, also when its process was ended meanwhile, and also when the
session is stopped by then:

- If the worker was in the middle of an answer, a line under your question says so (`bay was
  answering this when it went out of reach.`) until an answer is there or something else is
  said. **Answer again here** in the browser, or `/regen` in a terminal, does not wait for it.
- When the conversation went on elsewhere, that branch stays the shown one. A line at the
  place where the two parted says what happened (`bay went on by itself from 14:02 to
  14:40: 6 messages.`) and leads to the other branch and back: **Show them** and **Back**
  in the browser, the `/branch` command it names in a terminal.
- `kt resume` in a terminal of the host lists the sessions of the workers too, each with its
  machine, and resumes one on its worker. While that worker is away it says so. `kt resume
  NAME --here` goes on with it on the host instead, and a line says on which worker it was
  running.
- When nothing was said since, the conversation simply goes on with what the worker did,
  with the same line before it.
- Every absence gets its own line and branch, each creature its own. A worker that has a
  part of a team brings back the conversations of its creatures only.
- Pictures and pearls come along, and the conversations its sub-agents had follow a little
  later. The files the creature changed stay in the folder on that worker, and a note at
  the end of the branch tells the creature so. Its drives and its memory from that time
  stay in the file on that worker.

If the session was joined with another or divided meanwhile, there is no one conversation
to add a branch to. Then it becomes a saved session with the name of the worker
(`Meeting notes (worker-1)`), as it does from a worker with an older KohakuTerrarium. For
a session that you deleted, nothing is kept.

A restart of the host changes little. It keeps in its session folder which sessions
ran on which machine and when each machine was last there, so a worker that is away
then is shown as before: its creatures in their teams, away since the same time. After
a host that ended without warning, that time is up to five minutes early. Each worker
that connects is asked which sessions it runs and which channels they share with other
machines. A session of the host itself joins its team again when it is resumed. The
saved session still says which worker it belongs to, so of two running copies the
other one stops, and what it did alone becomes a branch in the same way.

## Identity: local-first

LLM credentials are per-process, not per-cluster. The default
is **local-first**:

1. The worker's `IdentityCache.sync_api_key(provider)` first reads
   the worker's own `<KT_CONFIG_DIR>/api_keys.yaml` and provider
   env vars.
2. Only on miss does it ask the host over `studio.identity`. The host
   lends the login of a model while it starts a creature, applies a
   recipe or switches a model on that worker.
3. Codex OAuth tokens (`<KT_CONFIG_DIR>/codex-auth.json`) are the
   same: local first, host second. The host lends only an access
   token and keeps the refresh token, so it alone renews the login.

The `--home-dir` flag (`kt serve`, `kt lab-client`) sets
`KT_CONFIG_DIR`, so each worker can carry its own independent
credential store on disk.

In Settings → Providers, the user picks **Manage on:** to choose
which node's credential store they're editing. Saving a key with a
worker selected sends the write via Lab APP to that worker's
`StudioIdentityAdapter`, which persists into the worker's local
file. Codex login is the same: clicking **Log in** for Codex while a
worker is selected runs the OAuth flow *on that worker*, so the
browser opens on the worker's machine and the resulting token lives
on the worker's disk.

## Node-targeted settings

Some runtime configuration is per **execution node**, not per cluster.
The [Drive runtime](./multi-agent/drive.md) is the current example, and
it follows the same "resolve on the node that runs it" rule as identity.

Each worker owns its own `drive-settings.yaml` under its own
`KT_CONFIG_DIR`. A worker constructs its `Terrarium` from *its local*
Studio settings resolver at boot; the host's settings hold for the
creatures of the host only. A
settings read/write carries a **target node**:

```text
user -> host Studio / API Settings (target node selected)
     -> Laboratory studio.settings request
     -> worker-side settings adapter reads/writes that worker's config home
```

Because package installation is per-node, the set of *available*
registrations is node-specific: the Settings UI must fetch the target
worker's catalog, never assume the host's. Applying a change routes to
that worker and then either reconfigures its live Terrarium or returns
`restart_required` — the host never edits a worker's file directly and
never pretends host-installed registration code exists remotely.

Two invariants carry over from the rest of the Lab design:

- **`DriveRuntimeSpec` is in-process only.** It holds live registration
  instances, so it is never sent over the wire. Laboratory transports
  serializable registration **names + options + runtime config**, and
  the worker resolves those into its own spec — the same pattern as
  identity's local-first credential resolution.
- **`TerrariumService` stays the only runtime-control surface.** Drive
  record operations route to the worker that owns the graph, exactly
  like `chat` and `connect`; the host's mirror event replicas are
  read-only and are never a writable Drive authority.

## Files, deployment, and sandboxing

- **`terrarium.files`**: scope-bounded file IO over Lab APP. Five
  scopes: `workspace://<creature>`, `memory://<creature>`,
  `package://<name>`, `recipe://<id>`, `config://`. Streamed
  read/write for >512 KB payloads; idempotent atomic commit (target
  files held open by an adopted SessionStore aren't rewritten; see
  `_op_write_commit`).
- **`studio.deploy`**: `push_creature_bundle`: walks a creature
  folder, computes per-file SHA, pushes via `terrarium.files`,
  atomic rename into `recipe://<name>/...`. Re-pushes are
  idempotent via the hash check, so a worker that already has a
  recipe doesn't redownload it. Files that changed since, or another
  recipe of the same name, go into a folder of their own beside it.
- **`terrarium.node`**: node operations. Studio asks them by name and
  they run on the node that hosts the creature, with the same code for
  the local engine and for a worker: chat, terminal, reading and watching
  files, sub-agent conversations, and the pages of plugins, tools and
  triggers. When a node is lost, the WebSockets of its creatures close
  with code 1012, a chat answer it was giving over HTTP ends with 503,
  and the shells it ran for the host end.
- Path-form `add_creature("./my-creature/")` is REJECTED if the
  worker's filesystem can't see the path. Use `studio.deploy` to
  push the bundle first, then spawn with the worker-side
  `recipe://` path.

## Cluster-wide fold

A user opens a session in the dashboard and sees **one** chat with
**one** creature list, even if the cluster spans three workers. The
fold happens in two places:

- **Listings** (`studio.sessions.cluster_fold`). Saved-sessions list,
  active-sessions list, runtime-graph snapshot all union members of
  the same cluster under the primary sid (lex-smallest member sid =
  primary), also while the worker of that member is away. The frontend
  never sees N separate sessions for one cluster.
- **Operational** (chat WebSocket, channels, memory, group tools).
  Per-creature targeting is resolved through the `_home` registry,
  so `chat` and `inject_input` reach the right worker even when the
  caller addresses the creature by name.

## Glossary at a glance

| Term | Meaning |
|------|---------|
| **Lab / Laboratory** | the `kohakuterrarium.laboratory` package; the network layer. |
| **Host** | the server that others join. Owns Studio + `HostEngine`, and runs creatures itself as node `_host`. |
| **Worker** | a process running `kt lab-client`. Hosts creatures, exposes them over Lab adapters. |
| **Node** | a host or a worker; anyone speaking the Lab protocol. Addressed by `node_id` (`_host` or the client's `--name`). |
| **Adapter** | a class implementing one or more APP namespaces (e.g. `TerrariumRuntimeAdapter` serves the `terrarium.runtime` namespace). |
| **`TerrariumService`** | the Protocol Studio calls. Three impls: `Local`, `Remote`, `MultiNode`. |
| **Cluster** | a set of cross-node-connected graphs. Tracked in `MultiNodeTerrariumService._cluster_links`. One logical session from the user's perspective. |
| **Mirror** | the host-side replica of a worker's session file, populated by `SessionEventTee` → `SessionMirrorWriter`. Source of all read APIs. |
| **Cluster fold** | union-find over `_cluster_links` and the links kept for workers that are away, to map every member sid to the cluster's primary sid; used everywhere the frontend lists or addresses a cluster. |

## Further reading

- [Laboratory guide](../guides/laboratory.md): how to actually run
  it.
- [Sessions](../guides/sessions.md): persistence basics
  (single-node).
- [Terrarium](./multi-agent/terrarium.md): the engine the Lab wraps.

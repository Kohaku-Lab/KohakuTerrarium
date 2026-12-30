# terrarium/drive

The Drive runtime resource: durable, per-graph work records delivered to
creatures. Domain vocabulary sits at the top of the package; each family of
implementation files is a sub-package with the family prefix dropped.

```
drive/
├── __init__.py          stable public vocabulary (errors, models, requests, wire)
├── errors.py  models.py  requests.py  config.py  policy.py  acl.py
├── status_change.py     who changed the status and when, in words
├── standing.py          whether a Drive goes on by itself, and if not, why it stopped
├── wire.py              primitive-dict (de)serialization of records and DTOs
├── goal.py  injection.py  prompt.py  sink.py  runtime.py  words.py
├── topology.py  split_intent.py  partition.py  migration.py
├── manager/             DriveManager facade
│   ├── manager.py       DriveManager (mixes in the parts below)
│   ├── admit.py  lifecycle.py  ops.py  readiness.py  reconcile.py  standing.py
├── repository/          storage contract and orchestration
│   ├── repository.py    contract, row types, pure builders
│   ├── base.py  memory.py  ops.py  rows.py
├── store/               SQLite-backed durable repository
│   ├── store.py
│   ├── migration.py
├── service/             local Drive service surface
│   ├── service.py  protocol.py  reads.py  wire.py
│   ├── calls.py  serde.py     the calls of Studio and of `/drives`, and their data
├── multi_node/          multi-node routing
│   ├── fencing.py  homes.py  ops.py  remote_ops.py
├── tools/               tools exposed to creatures
│   ├── self_service.py  group.py  common.py
├── registration/        registration protocol and option resolution
│   ├── registration.py  options.py
├── delivery/            outbox dispatcher
│   ├── delivery.py  failure.py
│   ├── rest.py          when the next round is due
│   ├── held.py          creatures that a limit lets make no request
├── goal_plugin/         the plugin `goal`: /goal and what the creature is told
└── snapshot/            enabled-registry and saved-session snapshots
    ├── snapshot.py  saved.py  stopped.py
```

## When a graph's drives are looked at

One round scans the drives and gives out what is due. Between two rounds the
dispatcher rests, and reads nothing from the storage. The rest ends:

| What | When |
|---|---|
| new work, a settled turn, a creature that started, changed registrations | at once |
| any other write to the storage by this process, whoever makes it | 5 seconds after it |
| a time: `not_before`, a retry, a cooldown, a lease, `next_check_at` of a refusal | when the clock shows it |
| work that the creature of a drive gave away and waits for | when a creature of this process comes to rest, else 20 seconds |
| a creature that takes nothing now (paused, stopped, restoring) | once it takes deliveries again |
| a limit, such as one on money, that lets the creature make no request | when the user allows more, else 20 seconds |
| a registration that refuses without `next_check_at` and is not marked `drive_only` | 5 seconds, as only it knows what it reads |
| a storage of the embedder without `watch_changes` | 5 seconds |

A graph with none of these has no timer at all. With a time or a refusing
creature the clock and the creature are asked in memory every 5 seconds, so a
computer that slept, or a clock that was set, delays nothing further. No other
process writes to a running session: its lock file admits one writer, and the
first round after a start sees what changed while it was closed.

A round also leaves behind by which time each creature gets its next turn, as far as a time
is known (`Rest.expected`, `DriveRuntime.next_turn_at`). A creature is not compacted while
idle when that is before its provider's cache runs out.

## When a graph is joined or split

`topology.drain` moves the rows to the graph their creature is in now. Work is given once:

- The dispatchers of the graphs that change give nothing meanwhile (`give_up_turns`), and
  take back what is on its way to a creature. The graph that gets the row gives it.
- A turn that runs is handed over (`take_over`) before the dispatcher of its new graph
  begins. Its row goes over as `admitted`, whatever the storage says by then.
- `reconcile` leaves alone what the dispatcher has claimed and is about to give.

Unit tests mirror the tree under `tests/unit/terrarium/drive/`.

---
title: Recovering Drive identity after a session stop
summary: What Drives keep when a session is stopped, and how to give an orphaned Drive back to its creature.
tags:
  - guides
  - drive
  - sessions
---

# Recovering Drive identity after a session stop

This page is for whoever runs a KT with [Drives](goal.md) and finds one that no creature works on: what a stop keeps, and
how such a Drive is given back to its creature.

Stopping a session unloads its complete graph. It preserves the saved
creature IDs, graph ID, channels, Drive owner, scope, assignment, and lifecycle
state. Explicitly removing a creature means deletion and follows the
normal orphan/unassignment rules. Studio and laboratory worker session attachment
also bind Drive storage before returning, including rows created in memory before
the session store was attached.

Worker session unload is retryable with the same graph ID and saved session path.
A timeout does not prove that a worker is still running: the dormant marker is
retained until the retry confirms unloading. Controller and worker both need the
unload operation; a worker without it returns an error rather than falling
back to destructive per-creature removal.

If local unload fails before membership is removed, the engine restores Drive
management and restarts creatures that were running before the attempt. Creatures
that were explicitly stopped remain stopped. A failed recovery or concurrent
topology change is reported explicitly; retry stopping or explicitly restart the
session after addressing that failure. Interrupted turns are not rolled back, and
Drive recovery retains its at-least-once delivery semantics.

## Orphaned Drives

Resume does not guess which creature owns an orphaned Drive. A displayed owner-to-assignee arrow is not an identity migration log.
Matching names alone is insufficient, especially when several creatures share
a configuration. Establish the old and current IDs from the saved session and
its live-graph manifest before repairing anything.

The repository includes an offline, single-Drive repair utility. Run it from a
checkout installed in the current Python environment. First stop the session
and confirm no process holds its writer lock. Preview:

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID
```

The preview is read-only. Check the owner, scope, assignment, status, and revision.
Owner transfer is separate: add `--transfer-owner` to both preview and apply only
when the old creature really owned this commitment. Apply the exact previewed
revision:

```sh
python scripts/repair_drive_identity.py --session /path/run.kohakutr \
  --drive-id DRIVE_ID --old-creature-id OLD_ID --creature-id CURRENT_ID \
  --transfer-owner --expected-revision REVISION --apply
```

Apply acquires the session writer lock and backs up both SQLite databases,
including committed WAL data, under `drive-repair-backups/`. It changes identity
fields in one transaction, fences obsolete deliveries with a new lifecycle epoch,
and records an audit entry. It preserves status and status reason, creator, and
origin scope. Repeating a completed repair makes no further record changes.

Blocked and paused Drives remain blocked and paused. Review their prior attempts
before explicitly resuming them through the normal Drive controls: delivery is
at least once, and an admitted attempt may already have performed side effects.
The utility does not start an engine or execute a Drive.

Terminal Drives, missing targets, conflicting scopes/assignments, and mappings
whose old creature still exists are rejected. A legacy session without a manifest
must first be restored **as a copy**, with Drive delivery disabled; stop it to
persist its current manifest. Then verify the mapping again.
If evidence is insufficient or graph scope and assignment disagree, leave the
record untouched for manual investigation. Do not clear the blocked reason or
activate an orphan based only on its name.

For rollback, keep the session stopped and restore both files from the same
backup directory. Do not replace either database while a runtime has it open.

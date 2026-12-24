"""The tables of the database that a session's Drives have beside its file."""

DRIVE_SCHEMA_VERSION = 1

# Additive tables let existing sessions initialize Drive storage on first use.
DRIVE_SCHEMA = """
CREATE TABLE IF NOT EXISTS drive_meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS drives (drive_id TEXT PRIMARY KEY, blob TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drive_assignments (
    drive_id TEXT PRIMARY KEY, blob TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drive_deliveries (
    delivery_id TEXT PRIMARY KEY, drive_id TEXT NOT NULL, blob TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_deliveries_drive ON drive_deliveries(drive_id);
CREATE TABLE IF NOT EXISTS drive_audit (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, drive_id TEXT NOT NULL,
    blob TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_audit_drive ON drive_audit(drive_id);
CREATE TABLE IF NOT EXISTS drive_progress (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, drive_id TEXT NOT NULL,
    blob TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_progress_drive ON drive_progress(drive_id);
CREATE TABLE IF NOT EXISTS drive_idempotency (
    actor TEXT NOT NULL, key TEXT NOT NULL, operation_hash TEXT NOT NULL,
    result_blob TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (actor, key));
CREATE TABLE IF NOT EXISTS drive_outbox (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, outbox_id TEXT NOT NULL UNIQUE,
    drive_id TEXT NOT NULL, dispatched INTEGER NOT NULL DEFAULT 0,
    blob TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drive_dead_letters (
    delivery_id TEXT PRIMARY KEY, drive_id TEXT NOT NULL, blob TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS drive_proposals (
    proposal_id TEXT PRIMARY KEY, drive_id TEXT NOT NULL, blob TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_proposals_drive ON drive_proposals(drive_id);
"""

__all__ = ["DRIVE_SCHEMA", "DRIVE_SCHEMA_VERSION"]

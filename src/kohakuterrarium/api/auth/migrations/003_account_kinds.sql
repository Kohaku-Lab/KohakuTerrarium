-- Migration 003 — what an account may do on the host.
--
-- ``kind`` is ``trusted`` (everything) or ``limited`` (the account's own work
-- folder and ``folders``, no commands). ``folders`` is a JSON list; an entry
-- ``<machine>: <path>`` lies on a connected machine. Accounts and invitations
-- that exist already are trusted.
BEGIN;
ALTER TABLE users ADD COLUMN kind TEXT NOT NULL DEFAULT 'trusted';
ALTER TABLE users ADD COLUMN folders TEXT NOT NULL DEFAULT '[]';
ALTER TABLE invitations ADD COLUMN kind TEXT NOT NULL DEFAULT 'trusted';
ALTER TABLE invitations ADD COLUMN folders TEXT NOT NULL DEFAULT '[]';
INSERT INTO schema_version(version, applied_at)
VALUES (3, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
COMMIT;

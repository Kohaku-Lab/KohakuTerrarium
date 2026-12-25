-- Migration 004 — where an account is logged in.
--
-- ``api_tokens.user_agent`` names the program that got the token by logging in.
-- ``sessions.token_id`` is the token that the same login gave.
BEGIN;
ALTER TABLE api_tokens ADD COLUMN user_agent TEXT;
ALTER TABLE sessions ADD COLUMN token_id INTEGER;
INSERT INTO schema_version(version, applied_at)
VALUES (4, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
COMMIT;

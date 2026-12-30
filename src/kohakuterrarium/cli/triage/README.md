# cli/triage/

`kt triage`: collects local KohakuTerrarium facts and paths into a timestamped folder under `<config_dir>/triage/`, writes the triage playbook prompt, and hands the terminal to an installed coding-agent CLI (`claude`, `codex`, or `agy`) to investigate the problem and help file a structured issue.

## Files

| File | Responsibility |
| --- | --- |
| `playbook.py` | Bundled `TRIAGE_PLAYBOOK` (kept byte-identical to `.github/triage/PLAYBOOK.md`) and builders for `context.md`, `triage-playbook.md`, and the single-line launch prompt |
| `session.py` | Local server liveness probe (`web.pid`, `web.json`, `host_api.ports()`) and `write_triage_session()` |
| `agents.py` | Supported external agent CLIs (`claude`, `codex`, `agy`), discovery on `PATH`, interactive picker, cross-platform spawn and interrupt cleanup |
| `triage.py` | `triage_cli()` / `dispatch_triage()` orchestration and fallback guidance |

## Dependency direction

Stays inside the `cli/` layer and imports only lightweight helpers (`utils/`, `hosting/installs/version.py`, `errors.py`) so `kt triage` works even when heavy framework, server, or model dependencies are broken.

# api/routes/

REST endpoint handlers, grouped by Studio namespace. Each module (or
subpackage) exports a `router: Router` that `api/app.py` mounts under the
appropriate prefix.

## Files

| File / dir         | Responsibility                                                                          |
| ------------------ | ---------------------------------------------------------------------------------------- |
| `__init__.py`      | Package marker                                                                          |
| `catalog/`         | Package / registry / marketplace / config discovery, module + creature CRUD, workspace, templates, validation, server info |
| `identity/`        | LLM backends + profiles, API keys, Codex OAuth, MCP server registry, UI prefs, config files |
| `sessions_v2/`     | Engine-backed active sessions: `creatures/` (per-creature chat / command / ctl / model / modules / plugins / state / sub-agents), topology, wiring, history search |
| `persistence/`     | Saved `.kohakutr` sessions: list / delete, `recently_deleted.py` (bring back, delete for good, for how many days), `lists/` (what the lists of conversations show), `resume/` (single, cluster, remote, coordinator, request / response, compensation), fork, history, viewer, artifacts, search index, `projects/` (`/api/projects`: the list, and the MCP servers of a project) |
| `attach/`          | Workspace files + attach policy hints                                                   |
| `app_*.py` | This KT as a program: updates, start at login, files to open, where keys are kept, the `kt` command |
| `gems/gems.py`, `gems/chat.py`, `symbionts.py` | Gems and their chat apps; agents outside KT that manage it |
| `gems/looks.py`, `stickers.py` | Looks an account has made; sticker packs |
| `happenings.py` | What a device of the account says has happened, and the last ones |
| `jobs.py` | Long work by its number: how far, what came out, stop |
| `own_node.py` | The process that runs the caller's creatures |
| `health.py`        | Liveness + readiness endpoints                                                          |
| `metrics.py`       | Process-wide metrics REST snapshot                                                      |
| `setup.py`         | Connecting a model and starting (`studio/setup`), with who may do it                     |
| `programs.py`      | Claude Code, Codex and Antigravity as creatures: their state, and what one needs         |
| `runtime_graph.py` | Runtime graph snapshot for the graph editor                                             |
| `machines/nodes.py`, `machines/clients.py`, `machines/status.py` | Lab cluster: node discovery, per-client management, status snapshot; whether other machines may join is `api/machines/` |
| `unknown.py`       | Answers `/api` and `/ws` paths of no route with 404 and `X-KT-Unknown-Route: <version>`, so that a page of another version knows what is missing |

## Dependency direction

Imported by `api/app.py` only. Imports: `fastapi`, `pydantic`; `studio/`
namespaces and the `TerrariumService` of the caller (via `api/deps.get_service`),
`session/` (resume, store, memory, embedding), `llm/` (profiles +
`codex/auth`), `packages/`, `core/config`, `terrarium/config`.

## Notes

- Every handler runs inside the FastAPI event loop; long-running work
  (agent turns, terrarium lifecycle) is delegated to the Studio
  namespaces and the engine; there is no separate service manager.
- `files`-style routes resolve paths against each agent's working
  directory and refuse requests that escape the root.
- Identity routes write to `~/.kohakuterrarium/` files using the same
  helpers `cli/config/config.py` uses, so CLI and web UI stay in sync.

## See also

- `../README.md`: api layer overview
- `../ws/README.md`: WebSocket counterparts (streaming chat, logs, file watcher)
- `../../studio/`: the management facade the routes delegate to

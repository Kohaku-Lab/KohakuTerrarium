# api/

FastAPI HTTP + WebSocket server for KohakuTerrarium.

## Responsibility

Exposes the :class:`Terrarium` engine and the studio sessions modules
over HTTP / WebSocket so web frontends, desktop apps, and automation
tools can drive creatures without importing the Python package. Thin
translation only; all state lives in the `HostNode` of the caller's
account, or in the one node of a server without accounts.

## Files

| File          | Responsibility                                                                                                                |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py` | Package marker                                                                                                                |
| `app.py`      | `create_app(creatures_dirs, terrariums_dirs, static_dir)`: FastAPI factory + CORS + router registration + optional SPA mount |
| `main.py`     | Uvicorn entrypoint (`python -m kohakuterrarium.api.main`), default port 8001                                                  |
| `deps.py`     | `get_service()`: the `MultiNodeTerrariumService` of the account a request comes from                                          |
| `node.py`     | `make_node()`: a `HostNode` (engine, service, workers) for one account, or for a server without accounts                      |
| `node_watch.py` | Tells the terminal and the log of a server that the process of its creatures hangs, starts again or is stopped |
| `lifespan.py` | What a server starts and stops, in one order: nodes, the address for workers, restored sessions, Gems, remote access          |
| `routing.py` | `Router` and `Api`: every module of `routes/` declares a `Router`, whose routes FastAPI analyses at their first request, not at the start |
| `whole_names.py` | Matches a request part by part when a name in its address holds a slash (`%2F`); a name that leads out of a folder stays split |
| `account_mode.py` | What depends on accounts, and turning them on or off while the server runs |
| `upkeep/` | What a server does for its data by itself: `old_deleted.py` has the deleted sessions, and what Studio deleted, whose days are over deleted for good, at a quiet moment |
| `new_code.py` | Finds nodes that run the former code of updated packages, and starts their creatures again once nothing would be lost |
| `auth/` | Host token, admin token, accounts and their nodes; see `auth/README.md` |
| `push/` | Notifications for devices on which no page is open (Web Push); see `push/README.md` |
| `places/` | The places creatures work at, and the door for machines that call; see `places/README.md` |
| `remote_access/` | Use from other devices: entrance, pairing, ways to it; see `remote_access/README.md` |
| `given/` | A copy of a session or a Pearl for another account: who there is, their folders, and what each account was given (`users/<id>/given.json`); the copy itself is made by `studio/persistence/giving/` and `studio/sessions/pearls/giving.py`, which know folders and no users |
| `machines/` | Letting other machines join |
| `ext/` | What a package needs for routes of its own |
| `schemas.py`  | Pydantic request/response models (`TerrariumCreate`, `AgentChat`, `ChannelSend`, `FileWrite`, ...)                            |
| `routes/`     | REST endpoints (one file per resource); see `routes/README.md`                                                                |
| `ws/`         | WebSocket handlers for streaming events; see `ws/README.md`                                                                   |
| `link/`       | The door of agents outside KT: invitations and keys (`keys.py`), seating and requests (`door.py`), `/api/link` (`routes.py`)  |
| `managers/`  | `Keeper`: one host of managers (Gems, Symbionts) per account engine; `gems/` and `symbionts/` each have their own            |

## Dependency direction

Imported by: `cli/serve/serve.py` (to launch the server), `serving/web.py`
(to embed alongside the SPA), `api/main.py` (uvicorn entrypoint).

Imports: `fastapi`, `pydantic`, `uvicorn`; `terrarium/` (engine),
`studio/` (sessions, identity, persistence, attach, catalog),
`llm/` (profiles + codex auth for `settings` routes), `packages/`,
`core/config`, `utils/logging`.

Nothing inside `core/`, `bootstrap/`, `builtins/`, or `terrarium/`
imports from `api/`.

## Key entry points

- `create_app(...)`: build and configure a FastAPI instance
- `get_service()`: the service of the caller; routes ask everything through it
- `shared_node()`: the node of a server without accounts

## Notes

- All REST routes are mounted under `/api/*`. WebSocket routes live at
  `/ws/*` so they don't collide with the SPA catch-all.
- When `static_dir` is supplied to `create_app`, a catch-all `GET
/{full_path:page}` serves the Vue SPA's `index.html` (real files under
  `static_dir/assets/` are served first, so hashed bundles win).
- The node of a server without accounts is made at the first call that needs
  it; with accounts `auth/nodes/scopes.py` makes one for each. `lifespan.py` stops
  them all; `main.py` uses uvicorn's default lifespan integration, so that
  also happens on SIGTERM.
- `deps.py` reads `KT_SESSION_DIR` (default `~/.kohakuterrarium/sessions`)
  to choose where the engine stores `.kohakutr` files.

## See also

- `../terrarium/README.md`: the runtime engine this API wraps
- `routes/README.md`: REST endpoint map
- `ws/README.md`: WebSocket event stream protocol

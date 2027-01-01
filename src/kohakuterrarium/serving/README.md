# serving

The web server and the desktop app as programs. What KT needs from the computer
it runs on (installs, start at login, tunnels, process metrics) is in `hosting/`.

The runtime path is:

- `Terrarium` (`kohakuterrarium.terrarium`) owns the live creature graph.
- `Studio` (`kohakuterrarium.studio`) owns catalog, identity, active sessions,
  saved-session persistence, attach policy, and editor workflows.
- `api/`, `cli/`, the web dashboard, and the desktop app delegate those concerns
  to Studio/Terrarium; there is no separate service manager.

`serving/` remains for launch glue only.

## Files

| File                 | Description                                                                                        |
| -------------------- | -------------------------------------------------------------------------------------------------- |
| `web.py`             | Static frontend / FastAPI launcher used by `kt web`, `kt serve`, and `kt app`.                     |
| `running_page.py`    | The address that opens the page of a KT that runs already, for `kt web` and a window of `kt app`.   |
| `desktop/`           | The pywebview desktop app: `desktop.py` (`launch_desktop_app`), `chrome`, `frame`, `palette`, `titlebar`, `attention`, `callers` (only KT's own page may call its window), `server` (the server process), `shell_process` (is the window's process alive), `stay/` (a server that goes on for a Gems after its window closed, and the next window that joins it). |
| `hosting/page_socket.py`     | The WebSocket connections of every server: one whose page stands still is cut off at the ping's time limit. |
| `hosting/quiet_server.py`    | The uvicorn server of every KT server: it wakes once a second, and at once when it is to end.     |
| `events.py`          | Legacy serving event dataclasses for older transport-facing code.                                  |
| `__init__.py`        | Empty public export surface; new code should import `Studio` / `Terrarium` from `kohakuterrarium`. |

## Dependency notes

- `serving.web` may import the API app and frontend path helpers to launch local
  web/desktop surfaces.
- New session-management code belongs in `studio/`; new graph-runtime code
  belongs in `terrarium/`.

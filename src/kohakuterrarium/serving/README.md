# serving

Web/desktop launch helpers plus the process-metrics aggregator.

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
| `desktop/`           | The pywebview desktop app: `desktop.py` (`launch_desktop_app`), `chrome`, `frame`, `palette`, `titlebar`, `attention`, `server` (the server process), `shell_process` (is the window's process alive), `stay/` (a server that goes on for a Gems after its window closed, and the next window that joins it). |
| `hosting/page_socket.py`     | The WebSocket connections of every server: one whose page stands still is cut off at the ping's time limit. |
| `hosting/quiet_server.py`    | The uvicorn server of every KT server: it wakes once a second, and at once when it is to end.     |
| `hosting/ending.py`          | How long the end of a server may take: open requests, then the sessions; the desktop shells wait as long; and the end of a `kt run --task` whose threads still wait. |
| `hosting/interpreter.py`     | GIL switch interval and garbage-collection thresholds of the server processes.                    |
| `hosting/process_metrics.py` | Process-wide metrics aggregator: the canonical subscriber to the metrics hook.                    |
| `hosting/at_login/`          | Workers and the KT server that start when their user logs in: what Windows and macOS start (`entries.py`), one worker's start (`worker.py`), the server's (`server.py`), the worker of this process (`here.py`), and the program that keeps it running, copied into the worker's folder (`keeper.py`). |
| `mcp.py` | The process of `kt mcp-serve` and its supervision. |
| `node/` | The process that runs the creatures of this computer beside the web server. |
| `hosting/tunnel/` | Tunnel programs that lead a public address to the guarded entrance of `api/remote_access/`. |
| `hosting/running_server.py`  | How this server was started, and with that the switch of its start at login on the web page.       |
| `hosting/loop_watchdog.py`   | Logs where the event loop thread is when the loop stops responding.                               |
| `hosting/loop_ending.py`     | Ends code of a package that never gives the event loop back.                                      |
| `events.py`          | Legacy serving event dataclasses for older transport-facing code.                                  |
| `__init__.py`        | Empty public export surface; new code should import `Studio` / `Terrarium` from `kohakuterrarium`. |

## Dependency notes

- `serving.web` may import the API app and frontend path helpers to launch local
  web/desktop surfaces.
- New session-management code belongs in `studio/`; new graph-runtime code
  belongs in `terrarium/`.

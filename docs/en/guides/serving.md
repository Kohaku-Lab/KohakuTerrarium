---
title: Serving
summary: kt serve for the HTTP API + WebSocket + web dashboard, plus native desktop via kt app.
tags:
  - guides
  - serving
  - http
---

# Serving

For readers running KohakuTerrarium's web UI, the desktop app, or a long-lived daemon.

Three commands: `kt web` (foreground web server), `kt app` (desktop window via pywebview), `kt serve` (detached daemon). They share the same FastAPI backend and Vue frontend; they differ in lifecycle and transport.

Concept primer: [agent as a Python object](../concepts/python-native/agent-as-python-object.md). The serving layer is just another consumer of the core runtime.

## Where to set it

| To do | Web page, desktop app | Command line |
|---|---|---|
| Start, stop, see the server | | `kt serve start`, `stop`, `restart`, `status` |
| Choose address and port | | `--host`, `--port` of `kt serve start` and `kt web` |
| Read its log | A session's **Debug** page | `kt serve logs` |
| Start it whenever you log in | Settings → **Startup** → **Start at login**, also from a phone | `kt serve at-login on` |
| Start it with the machine (Linux) | | `kt service install` |
| Use it from other devices | Settings → **Phone and remote** | `kt serve tunnel` |
| [Run creatures in the server instead of a process of their own](#creatures-in-a-process-of-their-own) | Settings → **Behaviour** → **Advanced** → **Where creatures run** | `kt config node set process same` |
| Restart the creatures, not the page | Settings → **Behaviour** → **Restart the creatures** (it names what that ends) | |

## Which one do I want?

| Surface | Lifecycle | When |
|---|---|---|
| `kt web` | Foreground; exits when you Ctrl+C | You want to open `http://127.0.0.1:8001` in a browser on this machine. |
| `kt app` | A window of its own; ends when you close it, unless a [Gems](gems.md) lives in it | You want KT as an app instead of a browser tab. |
| `kt serve` | Detached daemon; outlives the terminal | Long-running agents, SSH sessions, remote boxes, persistent workflows. |

All three use the same API and frontend. Pick based on lifecycle.

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- Default host `127.0.0.1`, port `8001` (the next free one if it is taken).
- When a KT of yours runs on this computer already, `kt web` says where and opens its page
  instead of starting a second one. `kt web --port 8002` starts another one beside it, and so
  do `--host` and `--dev`. Without a terminal, as a service, it always starts a server.
- `--dev` starts without a built page; run `npm run dev --prefix src/kohakuterrarium-frontend` separately for HMR. [Other devices](use-from-outside.md) get the last built page, so build once before you open KT to them.
- In a terminal it says where the page is, who can reach it and where its log is.
  `--log-level` shows the log there instead.
- Runs until Ctrl+C, which saves the sessions first.

From source, `kt web` starts only once the page is built:

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

PyPI installs ship the built assets.

## `kt app`

```bash
kt app
kt app --port 8002
```

Opens a desktop window with a server of its own and gives the terminal back. It draws the window with `pywebview`, which a pip or source install gets from the extra `desktop`: `pip install "kohakuterrarium[desktop]"`.

When you close the window, the server stops. While a Gems lives in it, KT goes on without a window; see [Desktop app](desktop-app.md#kt-app-and-a-gems).

## `kt serve`

```bash
kt serve start                  # detached daemon
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # whether it runs, address, process id
kt serve logs --follow          # tail the daemon log
kt serve logs --lines 200
kt serve stop                   # ends in order, and is ended after 30 s
kt serve stop --timeout 60       # give it longer
kt serve restart                # stop, then start with the same options
kt serve at-login on            # start it whenever you log in; off by default
```

`stop` and `restart` have the server save its sessions and end what they run. While creatures are at work, the command names them. After `--timeout` seconds the server is ended whatever it does. The sessions that ran come back with the next start, and a creature that was in the middle of a turn goes on with it. After an end without such an order, such as a crash or a power cut, that turn [waits for you](sessions.md) instead.

State files, under `KT_CONFIG_DIR` when it is set (`--home-dir` moves the server's data, not these):

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # process identity, url, host, port, started_at, git commit, version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

`kt serve status` says that the last server ended without notice when these files are left over, for example after a crash or a reboot. `kt serve start`, `stop` and `restart` remove them.

The system may have given the old process id to another program by then. `kt serve` compares when the process was created and never ends a program that is not its server. When it cannot tell, `status` reports `unknown`, and `stop`, `start` and `restart` leave the process alone and print its id with the command that ends it.

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

Frontend HMR hits the daemon API, daemon outlives the terminal, you get both.

## When to prefer the daemon

- SSH session keeps disconnecting: work in `kt serve start` + reconnect with `ssh -L 8001:localhost:8001`.
- Remote machine you don't always want to keep a terminal open on.
- Long-lived monitoring agent that should never be killed by a lost terminal.
- Multiple users connecting to the same instance (turn a login on first, see [Authentication](authentication.md), then bind `--host 0.0.0.0`).

## The API itself

All three surfaces expose the same FastAPI app:

- REST endpoints under `/api/sessions`, `/api/catalog`, `/api/projects`, `/api/files`, `/api/settings`
- WebSocket endpoints for streaming chat, channel observation, log tailing

Full endpoint list: [Reference / HTTP API](../reference/http.md).

## When the server stops responding

Every session in a server shares one event loop, so code that never yields holds up all of them. Server processes (`kt web`, `kt serve`, `kt app`, lab workers) watch their own loop. If it has not responded for 500 ms, they write a warning to the process's own file in `~/.kohakuterrarium/logs/` and to the server's stderr (`kt serve logs`):

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack` is where the loop is stuck; the last entry is the running code.
- `held_by` names the tool, plugin, trigger, input or output of a package that is running; `unknown` when none is.
- `busy_threads` lists other threads that are running. They slow the loop down when they use a lot of CPU.
- `gc_pause_ms` is the longest garbage collection during the stall.
- `stalls_not_logged` counts stalls left out since the previous record.

A stall that goes on is logged again every 10 seconds, and `Event loop responds again` gives its full length. `Event loop did not respond for a while` means the watching thread was stopped too: a garbage collection, a call into C code that keeps the interpreter lock, or a machine that was asleep. The code responsible may have moved on by then.

Records contain file names, line numbers, function names, thread names and durations. They never contain messages, arguments or keys. Include them when you report a frozen server.

Code of a package that never gives the loop back is ended, so that the other sessions go on: after 60 seconds while it runs, after 10 minutes while it stands in one call such as `time.sleep`. Its call fails with an error that names the line; the creature keeps working. A call into the system that never returns cannot be ended, only named here. `KT_LOOP_END_SECONDS` sets the 60 seconds (a waiting call gets ten times as long), `0` ends nothing. `kt run` and `kt resume` do the same.

`KT_LOOP_STALL_MS` sets the threshold (`0` turns the watch off) and `KT_LOOP_STALL_LOG_SECONDS` the shortest time between records. The watch uses about 0.1% of one CPU core.

## Creatures in a process of their own

The server only answers pages, and the creatures of each account run in a process beside it, unless [`node.process: same`](../reference/configuration.md#node-process-nodejson) puts everything into the server:

- **It is busy.** A creature that blocks its process for more than 3 seconds shows as busy. Lists show what was known last, and messages are read after the step. After 70 seconds (10 more than `KT_LOOP_END_SECONDS`) a bar over every page says since when and offers **Restart the creatures**: that ends the step, and its turn waits for you. The terminal UI says it over the input, where `alt+n` restarts them, and so does the terminal of `kt web`; `kt serve logs` has a line of it. KT never does it by itself, as the step may still be at work.
- **It ends.** KT starts it again and opens its sessions. A turn that was cut off is marked, and goes on only when you press **Continue** (or send a message). It is in **For you to decide** until then, a team as one row, and **Continue** there has all of its creatures go on; you get one notification, however many sessions it was. A message that was queued behind it is sent. The commands its creatures ran end with it; a program that a finished command had left running goes on. The same holds when the whole server ends by force, once it is started again. A session that was still starting comes back with the settings it was started with; if the start had not yet reached its creatures, nothing of it is left.
- **It ends three times in a row while the same session works, starts or is opened.** That session stays closed until you open it, and then shows messages that were still queued as **not sent**; the others come back.
- **It ends three times within ten minutes without such a session.** It is stopped, and KT starts it again after 10 minutes, then after an hour, then every hour, until it runs for ten minutes. The page says when it tries next; **Start again** does it at once. Saved sessions stay listed, and the server's log says what the process was doing each time, such as the session or the Gems it brought back.
- **You restart it** in Settings (Behaviour → Restart the creatures). The page stays, and creatures at work go on by themselves, as after a restart of the server.
- **A package was updated** whose former code it has loaded: it restarts by itself once [nothing would be lost by it](packages.md#when-a-running-kt-uses-the-new-version).

With [accounts](authentication.md), the process of an account ends after 15 minutes in which nobody needed it ([`idle_minutes`](../reference/configuration.md#node-process-nodejson)), which frees its memory. The next page or request of the account starts it again, with its sessions as they were. It does not end while something in it goes on or may wake up by itself:

- a page, a terminal or a connected machine of the account
- a creature at work, a job, a message that waits, or context compaction
- a Gems, also a resting one, or an invited agent from outside KT
- a Drive that is active, waiting or blocked
- a trigger, such as a timer (a channel alone does not count), or an input of a package, such as a chat app
- an open browser, a connected MCP server, or a task that a package started
- a session that is not saved
- a plugin that says so with `keeps_awake()`

The server and this process each write a log file in `~/.kohakuterrarium/logs/`; the one of the server has the exit code of a process that ended. The Logs view (Debug tab of a session) shows both in order of time and can filter by one. Old log files are [deleted after 30 days](../reference/configuration.md#log-files-logsjson).

## Troubleshooting

- **`kt web` says that `web_dist` was not found.** See the build step above, or use `kt web --dev` and run `npm run dev --prefix src/kohakuterrarium-frontend` separately.
- **`kt serve status` says the last server ended without notice.** It could not clean up (a crash, `kill -9`, a reboot). Run `kt serve start` again; it removes the old files.
- **`kt serve status` says it is not clear whether the server is running.** The recorded process id is in use, but `kt serve` cannot tell whether that is its server. Follow the printed message: end the process by hand if it is the server, or delete `~/.kohakuterrarium/run/web.json` if it is not.
- **Port 8001 is taken.** `kt web` and `kt serve` use the next free port and print the address. Choose another one with `--port`.
- **Browser doesn't open for `kt web`.** It only prints the URL. Open manually.
- **The page says that the browser is too old.** It needs Chrome or Edge 97, Firefox 104, or Safari 16.4 (iPhone and iPad: iOS 16.4) or newer. **Try it anyway** is there where the page still opens; parts of it do not work then.
- **Can't reach daemon from another host.** You bound to `127.0.0.1`. Set up a login ([Authentication](authentication.md)), then re-start with `--host 0.0.0.0`. The start message names the address for other devices, and warns while no login is set: anyone who reaches the server can run commands on this computer.
- **`kt app` opens no window.** When `pywebview` is missing, the terminal names the command that installs it. For anything else `~/.kohakuterrarium/app.log` says why. `kt web` works without a window.

## See also

- [Frontend Layout](frontend-layout.md): the pages of a session and what opens beside the chat.
- [Reference / HTTP API](../reference/http.md): REST + WebSocket endpoints.
- [Reference / CLI](../reference/cli.md): `kt web`, `kt app`, `kt serve` flags.
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md): planned daemon-backed workflows.

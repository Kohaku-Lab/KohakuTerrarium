# hosting

What KohakuTerrarium needs from the computer it is installed on. `terrarium/`,
`studio/`, `api/`, `serving/` and `cli/` use it; it imports none of them.

| Path | Description |
| --- | --- |
| `installs/` | Which KTs are installed and which one `kt` starts (`installs.py`), the commands on PATH (`shims.py`), the PATH of a terminal that is opened now (`new_terminal.py`), the version and where it came from (`version.py`), what follows KT to its next version (`follow.py`), and whether another one was installed under the KT that runs (`replaced.py`). Facts only: the sentences are in `cli/install/`. |
| `at_login/` | Workers and the KT server that start when their user logs in: what Windows and macOS start (`entries.py`), one worker's start (`worker.py`), the server's (`server.py`), the worker of this process (`here.py`), that its host disconnected it (`parted.py`), the starts that go over to a KT installed in another folder (`moved.py`), and the program that keeps it running, copied into the worker's folder (`keeper.py`). |
| `tunnel/` | The tunnel programs of `api/remote_access`: fingerprints, start, end with KT. |
| `on_phone/` | Claude Code and Antigravity in the app on a phone: where they lie and how the loader of the app starts them (`place.py`), the newest release of each maker (`makers.py`), one program's download, first start, update and removal (`installed.py`; an installation that waits for the network goes on by itself), what the app hears of it for its notification (`told.py`), and the skill `android` that every creature has there (`skills/`). |
| `triage/` | `kt triage`: the facts of this KT for a coding agent of the user, and starting it. See its README. |
| `again.py` | Ends the background server and starts the KT that is installed now: the button of the page after an update. |
| `ending.py` | How long the end of a server may take: open requests, then the sessions; the desktop shells wait as long. |
| `interpreter.py` | GIL switch interval and garbage-collection thresholds of the server processes. |
| `loop_watchdog.py` | Logs where the event loop thread is when the loop stops responding. |
| `process_metrics.py` | Process-wide metrics aggregator: the canonical subscriber to the metrics hook. |
| `running_server.py` | How this server was started, and with that the switch of its start at login on the web page. |
| `records.py` | JSON records on disk, and starting or stopping what they name one at a time. |
| `desktop_launch.py` | Names and addresses that a desktop shell shares with the server it starts. |

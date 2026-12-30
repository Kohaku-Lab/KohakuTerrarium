# cli/

`kt` command dispatcher. One handler file per subcommand; `commands.py` lists
every command with the function that defines its options (`parser/`) and the one
that runs it. The code of a command is imported when that command runs, so
`kt --help`, `kt list` or `kt --version` never load the engine, the web server
or a terminal UI (`tests/unit/cli/test_import_contract.py`).

To add a command: its options in `parser/`, which imports nothing but light
constants, its handler in a module here, and one line in `COMMANDS`.

## Files

| File            | Subcommand(s)                                                                                                           |
| --------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`    | `main()`: `kt` alone, `--version`, the terminal front doors, and every command of the table                               |
| `commands.py`    | `COMMANDS` (name, options, handler) and `build_parser()`                                                                 |
| `parser/`        | The options and help texts of all commands, by topic; `numbers.py` has the kinds of numbers they take                     |
| `words/`         | What the commands say in the six languages: `say`, `reason` for the errors of others, `help/` for the help texts, `serving/` for the commands that run or reach a server, `layout.py` for tables |
| `editor.py`      | Opens a file for a command in the editor of the user                                                                     |
| `run/run.py`         | `kt run`: launch a creature or recipe through the Terrarium engine (rich CLI / TUI modes)                               |
| `run/piped_input.py` | `kt run` / `kt resume` without a terminal: lines of standard input in, answers out, exit code                             |
| `run/questions.py` | Approvals and other questions on a plain terminal, answered by the next typed line |
| `asking.py`      | Questions of a command on standard error, so that standard output has only its report; `NobodyToAsk` ends a command without a terminal with exit code 2 |
| `task/`          | `--task` of `kt run` / `kt resume`: what is given (`given.py`), the run around the work (`work.py`; the work itself is `terrarium/task/`), work for a session that a running KT has (`there.py`), what is told meanwhile (`news.py`), the answer as text or JSON (`answer.py`) |
| `first_use.py`   | Before the first command with a new KT home: tells own sessions from brought ones |
| `stopped.py`     | A run stopped by Ctrl+C, `SIGTERM` or a closing terminal: an orderly end and its exit code |
| `resume/resume.py`      | `kt resume`: resume an agent or terrarium from a `.kohakutr` session file                                               |
| `resume/there.py` | `kt resume` of a session that another machine or a running KT has: it goes on there, shown in ktui or given its work |
| `session_file.py` | Which session file `kt resume`, `kt history` and `kt drive` mean: by path, name, part of a name, or picked from a list |
| `entry/command.py` | `kt run` / `resume` / `attach` / `web` / `app` as called from the table; `kt attach`: ktui on a session running in a KT server (`terminal/launch/ktui_remote.py`)                       |
| `entry/beside.py` | `kt web` beside a KT that runs: opens the page of that one |
| `doctor/doctor.py`      | `kt doctor`: pre-flight environment + config validation (wraps `kohakuterrarium.validate`)                              |
| `doctor/left_libraries.py` | The part of `kt doctor` about libraries that an earlier KT left                                                     |
| `doctor/left_programs.py` | The part of `kt doctor` about programs that commands left running and whose KT has ended |
| `doctor/way_out.py`     | The part of `kt doctor` about the way to the internet: proxy, certificates, what is out of reach |
| `doctor/speeds.py`      | The part of `kt doctor` that measures the places KT downloads from |
| `doctor/triage.py`      | `kt triage`; the work is in `hosting/triage/` |
| `auth.py`        | `kt login`: API key / Codex OAuth flow for a backend                                                                    |
| `setup/`         | `kt setup`: connect a model by questions (`dialog.py`) or flags (`headless.py`), then start (`command.py`)             |
| `packages/packages.py`    | `kt list` / `kt info` / `kt install` / `kt uninstall` / `kt update` / `kt edit`                                          |
| `packages/marketplace.py` | `kt marketplace`: list / add / remove / refresh / search / info over marketplace sources                                |
| `model.py`       | `kt model list/default/show`: compatibility wrapper that delegates to `config_cli`                                      |
| `history.py`     | `kt history` with its short forms `kt search` / `kt embedding`: search, index, rebuild                                        |
| `gem/`           | `kt gems`: the Gems of the running KT server over HTTP: set up, wake, rest, diary, list, settings (`gem.py`), chat apps (`chat.py`) |
| `serve/unrecorded.py` | Finds the address of a server that could not be recorded on a full disk: it asks the ports the server may have taken which of them is its process |
| `serve/serve.py`       | `kt serve start/stop/status`: manage a detached web server process (PID + state files under `~/.kohakuterrarium/run/`)  |
| `serve/on_demand.py` | The same server started in the background when none runs (`kt ui --daemon`); it stops itself once unused |
| `config/`        | `kt config` command group (`config.py`): unified LLM profile / backend / API-key / MCP management (+ interactive `prompts.py`) |
| `identity/`      | Settings backends behind `kt config`: `llm`, `keys`, `mcp`, `codex`, `backend`, `drive`, `pictures`, `settings`        |
| `extension/`     | `kt extension list` / `info` / `new` (`extension.py`): inspect installed package extension modules; `scaffold.py` generates packages |
| `admin/`         | Auth-layer administration (`admin.py`: admin token, users) (+ `qr.py`)                                                   |
| `terminal/select/`        | Shared selection logic for interactive commands, with CLI and TUI front ends (`cli.py`, `tui.py`, `args.py`)             |
| `entry/`         | `kt ui` (ktui: launcher, start, resume, attach, `--daemon`), `kt cli` / `kt tui` (ktui inline / full screen; the old front ends as `legacy-cli` / `legacy-tui` and without kohakutui) |
| `mcp/`           | `kt mcp serve` / `setup`                                                                                                 |
| `link.py`        | `kt link`: which of the three ways; `add` (`connect/as_creature.py`), `invite` / `list` / `remove`, for a session or the whole KT; every other word goes to the `kt-link` client (`link/client/`)                   |
| `worker/service.py`     | Multi-node service runner (+ `worker/lab_client.py`)                                                                            |
| `worker/join.py` | `kt join`: pairs this computer with a KT in another network, takes its new address, leaves it |
| `machine/` | `kt machine`: servers that become machines over SSH (`command.py`), asked of the running KT with its control key (`asking.py`); `own_key.py` puts a key at one that wants a password |
| `worker/standing.py` | how the connection of a paired worker stands, for `kt join` and `kt service status` |
| `worker/phone.py` | The worker of the Android app, started by its service in a process of its own (`MemberService.java`) |
| `worker/service_page.py` | who can open the page of a systemd service, and which addresses a new install keeps |
| `worker/login_service.py` | `kt service --client` on Windows and macOS: workers that start at login (`hosting/at_login/`) |
| `install/self_update.py` | Launcher-managed self-update                                                                                             |
| `uninstall/`     | `kt self-uninstall` (`command.py`): what of this computer belongs to this KT (`own.py`), its commands, downloads, window files, system services and keychain logins, the copies of projects that buds worked in (`buds.py`), and what removes the program itself |
| `hosting/installs/version.py`     | `kt --version` report (Python, git, platform, install source)                                                            |

The top-level `kt run` entry point invokes `cli/__init__.py:main()` via the
`pyproject.toml` console script.

## Dependency direction

Imported only as the process entry point. Imports nearly everything it
drives: `terrarium/engine`, `terminal/launch/`,
`serving/web`, `serving/desktop`, `session/resume`, `session/store`, `llm/*`,
`packages/`, `terminal/rich`, `utils/logging`.

Nothing inside the framework imports `cli/`; it is the top of the graph.

## Key entry points

- `cli/__init__.py:main()`: argparse + dispatch
- `cli/commands.py:COMMANDS`: every command
- `cli/run/run.py:run_agent_cli()`: creature / recipe launcher via the engine
- `cli/resume/resume.py:resume_cli()`: session resume
- `cli/serve/serve.py:serve_cli()`: detached web server control
- `cli/config/config.py:config_cli()`: unified profile / backend / key config

## Notes

- `web` delegates to `serving/web.py:run_web_server`; `app` and no-argument
  startup delegate to `serving/desktop/desktop.py:launch_desktop_app`, which displays a
  lightweight pywebview loading shell before the server graph is imported.
- `__run-server` is a hidden internal subcommand used by `kt serve start`
  to spawn the detached worker process with the right environment.
- `Command.takes` in `commands.py` names the arguments a handler gets; without
  it the handler gets the parsed `Namespace`.
- A handler module that needs something heavy on one path only names it with
  `utils/deferred.py:deferred("package.module:function")` at its top, or a whole
  module with `deferred_module("httpx")`.
- `@package/path` syntax (e.g. `@kt-biome/creatures/swe`) passes through
  the dispatchers verbatim; resolution happens once, inside the config
  loaders (`core/config/load.py:load_agent_config` /
  `terrarium/config.py:load_terrarium_config`), for every entry point.

## See also

- `../api/README.md`: the HTTP server `kt serve` / `kt web` launches
- `../serving/README.md`: static frontend / desktop app launcher
- `run/run.py`: agent / terrarium execution implementation

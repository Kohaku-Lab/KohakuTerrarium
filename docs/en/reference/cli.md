---
title: CLI
summary: Every kt subcommand and flag. Run, resume, attach, packages, models, search, Drive records, the web server, several machines, administration, extensions and MCP.
tags:
  - reference
  - cli
---

# CLI Reference

Every `kt` command, subcommand, and flag. The CLI is the operator-facing
surface over the framework: starting creatures and terrariums,
managing packages, configuring LLMs, serving the web UI, and searching
saved sessions.

For the mental model of creatures, terrariums, and privileged nodes, read
[concepts/boundaries](../concepts/boundaries.md). For task-oriented
paths, see [guides/getting-started](../guides/getting-started.md) and
[guides/creatures](../guides/creatures.md).

## Entry points

- `kt`: installed console script.
- `python -m kohakuterrarium`: equivalent.
- `kt` with no subcommand opens the terminal UI ([`kt ui`](#kt-ui-kt-cli-kt-tui)).
  On a new install it adds a provider first.
  Without a terminal (a script, a pipe) it prints the help. `kt app` opens the desktop window; so
  does the packaged app when it is opened by its icon.

## Global flags

| Flag | Purpose |
|---|---|
| `--version` | Print version, install source, package path, Python version, executable, and git commit (in a checkout with its branch). |
| `--verbose` | With `--version`, also print the full commit, the system, the processor, the current folder, and `$VIRTUAL_ENV`. |

## Language

`kt`, its help and its questions speak the language of the computer: English, Traditional or
Simplified Chinese, Japanese, Korean or German, [found as for the slash commands](builtins.md#user-commands).
For one command in another language set `LC_ALL`:

```bash
LC_ALL=en_US.UTF-8 kt serve status
```

In PowerShell that is `$env:LC_ALL = "en_US.UTF-8"`, for all commands that follow. Exit codes, the
fields of `--json` and the log are the same in every language.

---

## Core commands

### `kt run`

Run a creature, or a terrarium recipe.

```
kt run <agent_path> [flags]
```

Positional:

- `agent_path`: a creature folder (with `config.yaml`), a terrarium recipe
  (a folder with `terrarium.yaml`, or the file itself), or a package
  reference like `@kt-biome/creatures/swe`.

Flags:

| Flag | Type | Default | Description |
|---|---|---|---|
| `--log-level` | `DEBUG\|INFO\|WARNING\|ERROR` | `INFO` | Root logger level. |
| `--log-stderr` | `auto\|on\|off` | `auto` | Show the log in the terminal (stderr) too; it always goes to its file in `~/.kohakuterrarium/logs/`. `auto` = when `--log-level` is given and `--mode` is not `cli`, `tui` or `ktui`; without `--log-level` only errors, and for a task or typed or piped lines not those either, since the run prints them itself. `on` = always; `off` = never. A service that wants the whole log on stderr starts with `--log-stderr on`. |
| `--session` | path | auto | Session file to write; a relative path starts at the current folder. Without a path, a new file in the session folder. |
| `--no-session` | flag | (none) | Disable session persistence entirely. |
| `--llm` | str | (none) | Override LLM profile, for every creature of a recipe (e.g. `codex/gpt-6.2-sol`, `anthropic/claude-opus-5.6`). Accepts a variation selector; see [configuration reference](configuration.md#variation-selector). It is also the way to set anything else of the model for one run, such as [the longest answer](configuration.md#the-output-limit-of-a-codex-backend). |
| `--mode` | `cli\|plain\|tui\|ktui\|none` | the configured I/O | `cli`: rich CLI in the scrollback. `tui`: full-screen TUI, with a tab per creature and per channel of a recipe. `ktui`: the front end of `kt ui`. `plain`: typed lines in and text out, whatever input and output the config names, and a question before a tool call, or one that a teammate asks, is answered by the next line; of a recipe, the root (or first creature) talks. Without the flag, or with `none`, no interface is mounted: the creature's own configured input and output drive the run, as bots and listeners need. The creatures of a recipe use their configured input too, unless it reads the terminal. Without the flag, in a terminal, and when no member has a trigger, a startup prompt or such an input, the root (or first creature) takes typed lines, unless its own `input` is not a terminal one; a mode shows the whole team. `none` never reads the terminal. In a terminal, `/exit` or the end of input ends the run; without one, see below. |
| `--add` | path or package ref | (none) | Add one more creature to the same graph, privileged like any creature the user adds. Repeatable. |
| `--at` | place | (none) | Let the creature work [on a server or in a container](../guides/work-elsewhere.md): `user@host:/folder`, a name of your SSH config, `container:NAME:/folder`, or a place you saved. In a recipe it holds for each member that names none itself. |
| `--package-tools` | flag | (none) | With `--at`: also use the tools of packages that do not say where they work. They run on this computer. |
| `--channel` | str | (none) | Create a shared channel that every creature in the graph listens to and can send to. Repeatable. |
| `--task` | str | (none) | Give the creature, or the root of a recipe, this input and exit when the work is done. See below and [KT in scripts](../guides/scripts.md). |
| `--task-file` | path | (none) | Like `--task`, reading the input from a file (`-` = stdin). UTF-8, else the encoding of the system. With `--task` too, the text follows its words. |
| `--task-foreground` | flag | (none) | With `--task`: run every tool and sub-agent call in the foreground; the model is not offered background execution. Same as `background_jobs: false` in the creature config. |
| `--task-timeout` | seconds | (none) | Give up on the task after this long, background jobs and their follow-up turns included. A question nobody can answer counts too. `inf` is no limit. |
| `--task-background-wait` | seconds | see below | Give up when only background jobs have been running for this long. `0` exits after the first turn, `inf` waits for every job however long. |
| `--json` | flag | (none) | With a task: print [the answer as JSON](../guides/scripts.md#the-answer-as-json), with exit code, error, session, model, questions, tools, tokens (without and with sub-agents) and seconds. |

Behaviour:

- `@package/...` paths resolve to `~/.kohakuterrarium/packages/<pkg>/...`,
  following `.link` pointers for editable installs.
- A session is auto-created under `~/.kohakuterrarium/sessions/` with
  extension `.kohakutr` unless `--no-session` is set.
- On exit, prints the command that resumes the session, by its title where it has one. A
  session in which nothing happened is not kept, so there is no hint.
- In Rich CLI mode, Ctrl+C interrupts the current turn; when idle, press Ctrl+C twice (or Ctrl+D / `/exit`) to shut down cleanly.

Without a terminal (a script, a scheduled job, a pipe):

```bash
printf 'What changed?\nWrite it down.\n' | kt run @kt-biome/creatures/general > answers.txt
```

- When a person's typed lines would be the input, the lines of standard input are: each
  is a turn of its own, blank ones are skipped, and `/` commands work.
- At their end the running turn and background jobs finish, as with `--task`, servers
  that only wait for requests excepted, and the
  command exits: `0`, or `1` when a turn failed or the input could not be read. `/exit`
  ends it at once after its turn.
- A creature that a trigger still wakes, or a team with another input of its own, goes on
  until you stop it, unless `/exit` was among the lines.
- When the model's service does not answer, the turn fails, unless a setting says to
  [wait](configuration.md#while-a-service-does-not-answer).
- The answers go to stdout; errors and the session hint go to stderr. A question from
  `ask` is told that nobody is here; one from `permgate` waits, and stderr names it.

One task, then exit (`--task` / `--task-file`):

```bash
kt run @kt-biome/creatures/swe --llm anthropic/claude-sonnet-5.6 \
  --no-session --task-file task.md > result.md
```

- The creature runs the input as one turn, tools and sub-agents included.
  A background job that is still running keeps the process alive: its
  result starts a further turn, and the process exits when no such job is
  left. While only background jobs are running, their names are printed to
  stderr, again every hour.
- A server that the creature started, such as a development server, does not keep the
  process: when nothing else is left, and for a minute it has listened on a port with
  nobody connected and written nothing, stderr names it and the run ends with `0`, and
  the server with it.
  With `--task-background-wait inf` it is waited for too, until you stop it. Another
  command that never ends, such as one that watches files, is always waited for, and so
  is one in which something else runs beside the server, such as a test with a server of
  its own.
- A `--task` that begins with `/` is a command or skill, as in a chat:
  `--task "/release 1.2"`. What a command says goes to stdout. In Git Bash, set
  `MSYS_NO_PATHCONV=1`, or it turns `/release` into a path. The text of `--task-file` is
  never a command.
- The last reply that says anything is the only thing written to stdout.
  Errors, questions nobody can answer and the session hint go to stderr. The creature's
  configured input and default output are not mounted.
- A recipe runs too: its root gets the task, the run ends when no member works any more, and
  the root's last reply is the answer. Limits count for the root and `--task-timeout` for all.
- Exit code: `0` the run completed, `1` it failed (or the creature could
  not start, including a model with no credentials), `124` `--task-timeout`
  or `--task-background-wait` expired, `130` interrupted, `143` or `129` ended by `SIGTERM` or
  `SIGHUP`, `2` unusable arguments.
- When the model's service does not answer, the run fails with `1`. To have it
  [wait](configuration.md#while-a-service-does-not-answer) instead, run
  `kt config provider outage NAME on`, or write `outage: true` under `controller:` in the
  creature's config.
- Not combinable with `--mode cli|tui|ktui`.
- Background jobs still running when a limit expires, or when the run
  ends with `--task-background-wait 0`, are stopped with the process.

### `kt resume`

Resume a prior session. Agent vs terrarium is auto-detected from the
session file.

```
kt resume [session] [flags]
```

Positional:

- `session`: title (or what the lists show for a session without one), file name, a
  part of either, or full path. Omit for an
  interactive picker of the 10 most-recent sessions. In a folder of a
  [project](../guides/sessions.md#projects) up to 10 of that project come first, then at least 3
  others.

Flags:

| Flag | Type | Default | Description |
|---|---|---|---|
| `--pwd` | path | session's stored cwd | Override working directory. When the stored folder is gone, a terminal asks for another one; without a terminal, give this flag. |
| `--last` | flag | (none) | Resume the most-recent session without prompting. |
| `--log-level` | as `kt run` | | |
| `--log-stderr` | as `kt run` | `auto` | `on` shows the log in the terminal too. |
| `--mode` | `cli\|plain\|tui\|ktui` | `ktui` | `ktui` opens the front end of `kt ui`, `cli` and `plain` the rich CLI, `tui` the full-screen TUI. Without a terminal, `plain` or no flag reads the lines of standard input, as `kt run` does. |
| `--here` | flag | (none) | Go on on this computer with a session that a worker has. Without it the session goes on on that worker. |
| `--task`, `--task-file`, `--task-timeout`, `--task-background-wait`, `--json` | as `kt run` | | Give the creature one task in this session and exit when its work is done. |
| `--missing-images` | `ignore\|warn\|error` | ask | What to do when images of the saved conversation are gone. Without the flag, a terminal asks. |
| `--all-parts` | flag | (none) | Also use what only the file of [a session from elsewhere](../guides/sessions.md#a-session-from-elsewhere) names: programs, code, addresses and folders. It is remembered with the session. Without the flag, a terminal asks once. |
| `--llm` | str | | Override LLM profile for the resumed session. Supports the variation-selector shorthand. |

Behaviour:

- `.kohakutr` and legacy `.kt` extensions are accepted and stripped.
- Several sessions that fit, two of the same title for example, are listed to choose from. The
  list and the question are on stderr, so that `--json` stays alone on stdout. Without a
  terminal nothing is asked and standard input is not read: the command lists what fits on
  stderr and ends with exit code `2`. The same holds for every command that takes a session.
- A Pearl that somebody gave you has no conversation, so it is not among the sessions.
- A session that a worker has is in the list with its machine (`on bay`). It is resumed on
  that worker by the KT that runs on this computer, `kt serve` or the app, and ktui shows it
  as `kt attach` does: leaving ktui leaves it running. `cli` and `plain` open ktui inline, `tui`
  in full screen. A task and lines of standard input are done there too. `--pwd` is a folder of the worker.
  When the worker is away or no KT runs, a sentence says so with exit code 1.
- A session that a KT on this computer has open gets its `--task` or the lines of standard input
  there, with the output and the exit codes of `kt run`. The session stays open; Ctrl+C stops the work.

### `kt list`

List installed packages and local creatures. A package that is behind has a line with the newer
version and the command that brings it ([when something newer is there](../guides/packages.md#when-something-newer-is-there)).

```
kt list [--path agents]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--path` | str | `agents` | Local folder to scan in addition to installed packages. Mainly useful when the cwd is a project with its own `agents/` folder; installed packages always appear regardless of `--path`. |

### `kt info`

Print name, description, model, tools, sub-agents, plugins, and files for a
creature config.

```
kt info <agent_path>
```

---

### `kt ui`, `kt cli`, `kt tui`

Work with agents in ktui, the terminal front end: `kt ui` opens in the
remembered layout, `kt cli` inline or hybrid, `kt tui` full screen. The
commands `kt-ui`, `kt-cli` and `kt-tui` are the same three in one word. See
[Terminal commands](../guides/terminal-commands.md).

```
kt ui [creature or recipe] [flags]
kt ui resume [session] [flags]
kt ui attach [session] [flags]
```

Without a creature, the launcher opens.

| Flag | Applies to | Description |
|---|---|---|
| `--llm`, `--log-level`, `--log-stderr` | start, `resume` | As `kt run`. |
| `--session`, `--no-session`, `--add`, `--channel`, `--at`, `--package-tools` | start | As `kt run`. |
| `--daemon` | start | Run the session in the background KT server of this computer. `/exit` detaches and the session goes on; `kt ui attach` comes back to it. Needs a creature or recipe, takes no `--add` or `--channel`, and ignores `--session` and `--no-session`. With `--url` the session runs in that server; one that asks who you are is signed in to first. A server that was started for it stops by itself two minutes after nobody uses it any more. |
| `--url` | start, `attach` | The KT server whose sessions the launcher lists too, or that `attach` connects to. Default: `KT_SERVER_URL`, else the servers of this computer. |
| `--pwd`, `--last`, `--here`, `--missing-images`, `--all-parts` | `resume` | As `kt resume`. |
| `--creature` | `attach` | Creature to focus first. Without it: root, else the privileged creature, else the first. |
| `--inline`, `--hybrid`, `--fullscreen` | all | Layout for this run. |

### `kt attach`

Open a session that runs in a KT server (`kt serve`, `kt web`, the app) in ktui.
Leaving detaches; the session goes on. `session` is its title or id.

```
kt attach [session] [--url URL] [--creature NAME] [--mode inline|hybrid|fullscreen]
kt attach --forget [--url URL]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--url` | str | `KT_SERVER_URL`, else the servers of this machine | KT server to connect to. |
| `--creature` | str | (none) | Creature to focus first. Without it: root, else the privileged creature, else the first. |
| `--mode` | `inline\|hybrid\|fullscreen` | the remembered one | Layout for this run. |
| `--forget` | flag | off | Forget the sign-in kept for the server at `--url`; without it, for the only server that has one. |

A server that asks who comes gets its answer in the terminal: the host token, then the
account and its password. The sign-in is kept on this computer with the API keys, by the address
of the server, until you forget it or the server does not take it any more. `KT_HOST_TOKEN` gives
the token without a question. What happens when the line to the server breaks:
[A server somewhere else](../guides/terminal-commands.md#a-server-somewhere-else).

### `kt setup`

Add a provider, the source of KT's models. In a terminal it asks, and offers `kt-biome` below the
ways to one. What else was asked for and is not finished, such as a program without its sign-in, it
names after that. With `--source` it asks nothing and suits scripts.

```
kt setup
kt setup --source key --key-env OPENAI_API_KEY [--provider openai] [--model NAME]
kt setup --source env --provider openai
kt setup --source server --url http://127.0.0.1:11434/v1 --model qwen3:8b
kt setup --source server --url https://api.example.com/v1 --key-env EXAMPLE_KEY [--api anthropic]
kt setup --source codex-cli
kt setup --approvals free
kt setup --tutorial
kt setup --check [--json]
```

- `--source`: `key`, `env`, `server`, `codex`, `openrouter`, a login of another
  program (`codex-cli`, `grok-cli`, `opencode`) or a program of its own
  (`claude-code`, `agy`). Naming a login allows KT to read it, and with
  `codex-cli` also to write a renewed login back to the CLI's file; naming a
  program installs its package.
- `--provider`: the company of the key.
- `--key-env NAME`: the variable that holds the key. `key` copies it into KT;
  `env` uses the variable each time and copies nothing.
- `--url`: address of a model server or of a provider that is not in the list; its
  key comes from `--key-env`.
- `--api`: the kind of API behind `--url`: `openai` (chat completions), `responses`
  or `anthropic`. Without it the address decides, `openai` for most.
- `--model`: the model that is asked. Needed when a server offers several. It becomes the default
  model when there is none that works; otherwise the default stays, and
  [`kt model default`](#kt-model) changes it.
- `--start`: `ready` begins with the creatures of kt-biome, `own` creates a
  plain creature of yours.
- `--approvals`: `ask` or `free`: whether creatures ask before they change something;
  see [Asking before changes](../guides/asking-before-changes.md).
- `--tutorial`: five short lessons in a practice folder (`practice` in the config
  folder): a creature, a question before a change, a channel, background work, and a
  session that is closed and resumed. Without a model it is a demo whose answers were
  written beforehand; tools, files and questions are real.
- `--check`: only say whether KT has a model to use. Exit code `0` when it is.
- `--if-needed`: do nothing when KT was set up or used before.
- `--json`: print the result as JSON.
- `--forget NAME`: stop using the login of another program, until you choose it again.
- `--home-dir`: folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`).
- `--lang`: `en`, `zh-TW`, `zh-CN`, `ja`, `ko` or `de`. Default: the language of the system.

Before anything is saved, KT sends one short request to the model. When no answer
comes back, nothing is changed. Exit codes: `0` connected, `1` failed or left,
`2` something is missing.

### `kt doctor`

Check the setup: config folder, installed packages, the libraries of KT itself, terminal
commands, desktop window support, and the default model. Exit code `0` only when no check
failed: what is only not set up yet, such as the model of a new installation, is marked with `–` and
fails nothing. After the checks it lists what is open: the same list as **Settings →
Security check**, read from the servers that run on this computer, or from the computer
itself when none runs. The list never changes the exit code.

A library of KT that is missing, does not fit or lacks files is named, with the one command
that repairs this install. When more than one KT is on `PATH`, all are listed with the
command that removes each; `kt --version` lists them too. Installed packages that are behind are listed
with `!`.

```
kt doctor [target] [--llm NAME] [--ping] [--home-dir PATH]
```

- `target`: a creature folder, a recipe, a package or a package reference to build with strict checks. A
  key that KT does not know but that looks like one it knows, a sub-agent setting
  that means nothing, or a built-in sub-agent that KT does not have, is listed with `!` and fails nothing. So is
  a channel or a creature that a recipe names and its team does not have.
- `--llm`: check this model instead of the default one.
- `--ping`: also make one real, billed model call.
- `--home-dir`: folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`).

### `kt triage`

Hand a problem with KT to Claude Code, Codex or Antigravity on this computer. The agent asks what
went wrong, looks at the logs, the install and the source of your version, tells you what it found,
and asks before it repairs something or files an issue.

```
kt triage [--agent claude|codex|agy] [--model NAME] [--home-dir PATH]
```

- `--agent`: which agent; `agy` may also be written `antigravity`. Without it the one that is installed starts; of several, KT asks.
- `--model`: the model the agent uses.
- `--home-dir`: another config folder than `~/.kohakuterrarium`.

It works when KT itself does not start because a library is missing or a file is damaged; the agent is told why.

KT writes a folder below `~/.kohakuterrarium/triage/` and starts the agent in it: `context.md` with the
versions, how KT is installed, whether a server runs, where logs and settings lie, and which files the
agent must not read because they hold keys, tokens or logins; and `triage-playbook.md`, which says how to
go about it. Without one of the three agents, `kt triage` prints the message to give to any other one.
What the agent reads goes to its maker, as in every conversation with it.

### `kt validate`

Check a package, a creature or a recipe before you share it, without a model.

```
kt validate [target]
```

- `target`: the folder of a package (default: the current one), of a creature or of a recipe, or a
  reference such as `@package` or `@package/creatures/name`. It need not be installed.

Each fault is one line, `file:line: what is wrong`. A line with `note:` is no fault. The exit
code is `0` without faults, else `1`. The code of the package is imported. `kt doctor PACKAGE`
does the same check beside those of this computer. See
[Checking a package](../guides/packages.md#checking-a-package).

### `kt open`

Open folders or `.kohakutr` session files in the desktop app. The app must have
been started once on this machine.

```
kt open <path>...
```

### `kt link`

Connect Claude Code, Codex, agy and others to the running server: have KT start one in a team, let one
come into a session from its own window, or let it manage the whole KT. `kt link` alone asks which. See
[Connect Claude Code, Codex, agy and others](../guides/connect-agents.md).

```
kt link add [PROGRAM] [--model MODEL] [--name NAME] [--session NAME] [--url URL] [--home-dir PATH]
kt link invite [--privileged] [--at URL] [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link list [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link remove NAME [--session NAME | --kt] [--url URL] [--home-dir PATH]
```

- `add`: KT starts Claude Code (`claude-code`), a creature with the models of your ChatGPT subscription (`codex`) or Antigravity (`agy`) in the session; without an open session in a new one, in the current folder. Without `PROGRAM` it asks. A missing package is installed.
- `invite`: print the line to give to the agent. The code works once, for 10 minutes.
- `list`: who was invited, into which session or to manage the whole KT, and whether each listens now or since when not.
- `remove`: take an agent out; its key stops working.
- `--privileged`: the agent may change the whole graph, like a creature you add.
- `--at`: the address the agent reaches this server at, when it is on another machine.
- `--session`: id or name of the session; `invite` needs it when several are open.
- `--kt`: the whole KT instead of a session: the agent manages it, as a Gems does.
- `--url`: the KT server to ask; default: the one `kt serve` started here.
- `--home-dir`: folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`).

The agent itself uses `kt-link` (`kt link` followed by `join`, `who`, `send`, `ask`, `wait`,
`read`, ... is the same program); `kt-link --help` lists its commands.

### `kt shims`

Put `kt`, `kt-ui`, `kt-cli`, `kt-tui` and `kt-link` on PATH for installs that did not.

```
kt shims {install | status | check | uninstall}
```

- `install`: create the commands in a folder on PATH. `--add-to-path` also puts that
  folder on the PATH of this user when it is not there.
- `status`: where they are, and whether that folder is on PATH.
- `check`: whether a new terminal starts another `kt` than this one; it then names that one and the command that
  removes it, and ends with 3. `--shell` is the shell of that terminal, by default yours.
- `uninstall`: remove the ones it created.

For a pip install on Windows it creates nothing and names the command to use instead:
`pipx install kohakuterrarium`.

---

## Packages

### `kt install`

Install a package from the marketplace, a git address, a folder or a zip file, and the packages it needs.

```
kt install <source> [-e|--editable] [--name <name>] [--no-deps]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `-e`, `--editable` | flag | (none) | Write a `<name>.link` pointing at the source instead of copying. |
| `--name` | str | derived from URL/path | Override installed package name. |
| `--no-deps` | flag | (none) | Do not install the Python dependencies the package declares. |

`<source>` may be:

- A marketplace name: `@name`, `@name@version` or `@source/name`.
- A git address, with `@version` behind it for a tag, branch or commit (cloned into
  `~/.kohakuterrarium/packages/<name>`).
- A folder (copied, or linked with `-e`).
- A zip file, by path or web address.

Ends with code 1 when the package could not be installed, or is installed but a Python
library it needs is not.

### `kt uninstall`

Remove an installed package. Files you changed in it are kept below
`~/.kohakuterrarium/package-changes/`. Of a package installed with `-e` only the link goes: its folder stays,
and the command says where it is. Without a name it lists the installed ones and says how to
remove KohakuTerrarium itself: [`kt self-uninstall`](#kt-self-uninstall).

```
kt uninstall [<name>]
```

### `kt update`

Update one package from git or the marketplace, or all with `--all`. Skips linked and
copied ones, except for Python libraries they lack. Your own changes in it
[stay or are kept](../guides/packages.md#files-you-changed).

```
kt update [target] [--all]
```

| Flag | Type | Description |
|---|---|---|
| `--all` | flag | Update every git-backed package. |

### `kt edit`

Open a creature or terrarium config in `$EDITOR` (falls back to
`$VISUAL`, then `nano`; Notepad on Windows).

```
kt edit <target>
```

`target` is a package ref (`@pkg/creatures/name`); the `@` may be left out.

### `kt marketplace`

Browse packages and manage the sources that `kt install @<name>` looks in. See
[Packages](../guides/packages.md).

```
kt marketplace {list | add | remove | reset | refresh | search | info}
```

| Subcommand | Form | Notes |
|---|---|---|
| `list` | `list` | Configured sources. |
| `add` | `add <url> [--alias NAME]` | `url` is an https URL to a `registry.yaml`. `--alias` gives the source a short name. |
| `remove` | `remove <url or alias>` | |
| `reset` | `reset` | Back to the built-in source list. |
| `refresh` | `refresh` | Drop the cache and fetch every source again. |
| `search` | `search [query] [--tag T] [--author A] [--json]` | `query` matches name and description. |
| `info` | `info <spec>` | `@name`, `@name@version` or `@source/name`. |

---

## Configuration: `kt config`

Every command takes `--home-dir PATH`: the folder of the server, when it was started with one of its own
(`--home-dir` or `KT_CONFIG_DIR`).

### `kt config show`

Print every config file path used by the CLI.

### `kt config path`

Print the path for one of: `home`, `llm_profiles`, `api_keys`,
`mcp_servers`, `ui_prefs`.

```
kt config path [name]
```

### `kt config edit`

Open a config file in the editor of `kt edit`. Defaults to `llm_profiles`
when no name is given.

```
kt config edit [name]
```

### `kt config provider` (alias: `kt config backend`)

Manage LLM providers (backends).

#### `kt config provider list`

Show Name, Backend Type, Provider identity, Native tools, and Base URL for each provider.

#### `kt config provider models`

`kt config provider models <provider>` fetches the current catalog and prints
its inference IDs. Where a program on this computer makes the list, as with Claude Code, its
version follows on stderr. Add `--save <model-id>` to create a local preset with the
reported limits. If a preset for that model already exists under the provider,
the command prints its name. Providers with catalog support also appear in
the model browser in Settings.

#### `kt config provider add`

Interactive. Prompts for backend type, base URL, `api_key_env`, a
provider identity (`provider_name`), and a checkbox-style list of
provider-native tools to expose. The prompt offers `openai`, `anthropic`,
`codex`, `grok-subscription`, and the types that installed packages bring.

```
kt config provider add [name]
```

`kt config provider add` and `kt config provider edit` call the same
interactive path; the only difference is that `edit` requires a
positional name and pre-fills the existing values.

#### `kt config provider edit`

Same fields as `add`, pre-filled from the current entry.

```
kt config provider edit <name>
```

#### `kt config provider outage`

```
kt config provider outage [name] [on | off | default] [--tries N] [--first-wait SECONDS]
```

What a creature does [while the service of a provider does not
answer](configuration.md#while-a-service-does-not-answer). Without a name it lists the
providers you can use, with a name alone that provider. `--tries 0` has no end, `default` brings
the defaults back. `on` also has `kt run --task` and piped input wait, which they do only for a
provider or creature with a setting. A change holds from the next fault on, for running creatures too.

#### `kt config provider delete`

```
kt config provider delete <name> [--presets | --no-presets]
```

`--presets` deletes the provider's presets too; `--no-presets` keeps them. Without
either, a terminal shows their names and asks, and a script keeps them. Kept
presets work again when a provider of that name is added. The command says which
settings, for example the default model or a Gems, have no working model now.

### `kt config llm` (aliases: `kt config model`, `kt config preset`)

Manage models: your own and changed ones, and those KT ships.

#### `kt config llm list`

One line for each model: `provider/name`, the provider's own name for it, the
variations it takes (after `@`), and which one is the default. Lists your own
presets and the built-in ones of every provider that has a key or a sign-in.

| Flag | Type | Default | Description |
|---|---|---|---|
| `--all` | flag | (none) | Every built-in preset too. `✓` marks a model that can be used, `·` one whose provider has no key yet. |

#### `kt config llm show`

Print the full preset: name, provider, backend type, model,
`max_context` / `max_output`, base URL, `api_key_env`, temperature,
reasoning effort, service tier, current variation selections (if any),
the preset's declared variation groups with selector examples (e.g.
`anthropic/claude-opus-5.6@reasoning=xhigh`), and `extra_body`.

```
kt config llm show <name>
```

#### `kt config llm add`

Interactive. Prompts whether to mark the new preset as the default
(defaults to No).

```
kt config llm add [name]
```

#### `kt config llm edit`

```
kt config llm edit <name>
```

#### `kt config llm delete`

```
kt config llm delete <name>
```

#### `kt config llm default`

Without argument, print the current default. With `name`, set it.

```
kt config llm default [name]
```

### `kt config key`

Manage stored API keys.

#### `kt config key list`

Columns: provider, api_key_env, source (`stored`/`env`/`missing`),
masked value, and whether the key rests, has nothing left or is not accepted. A provider
with [several keys](../guides/models-and-keys.md#several-keys-for-one-provider) has a line for each, by
its name and in the order of use.

#### `kt config key set`

Save an API key to `~/.kohakuterrarium/api_keys.yaml`. Prompts
(masked) if `value` is omitted. A KT that runs on this computer takes it at
its next turn. `<provider>` may also be a name such as `session-key:…` that a
line in the chat gives for a [key a session lacks](../guides/sessions.md#keys-and-passwords-in-a-session).

```
kt config key set <provider> [value] [--name NAME]
```

Without `--name` it is the first key, in place of the one before. With `--name` it changes the key of
that name, or adds one behind the others.

A provider that you sign in to, such as `codex` or `grok-subscription`, takes no key: the command says how to
sign in, keeps nothing and ends with `1`.

#### `kt config key delete`

Clear the stored key (the provider entry itself stays intact).

```
kt config key delete <provider> [--name NAME]
```

With several keys, `--name` says which one; without it, `kt` lists their names and deletes nothing.

#### `kt config key first`, `kt config key rotate`

`first` uses one of several keys before the others. `rotate off` has KT stay with the first key
when it is refused; `on` is the default.

```
kt config key first <provider> <name>
kt config key rotate <provider> {on | off}
```

### `kt config login`

Alias of `kt login`, `--device-auth` included. See [Auth](#auth).

### `kt config mcp`

Manage the global MCP server catalog
(`~/.kohakuterrarium/mcp_servers.yaml`).

- `list`: show file path and server inventory.
- `add [name] [command | URL | JSON]`: what the README of a server gives, such as
  `kt config mcp add npx -y @playwright/mcp@latest` ([what it reads](../guides/mcp.md#paste-what-the-readme-gives)).
  Without it, `kt` asks you to paste it. Enter alone asks for each field: transport (`stdio`, `streamable_http`
  or `sse`; `http` is accepted as the old name of `sse`), command, args JSON,
  env JSON, URL, headers JSON, connect timeout. An unknown transport is rejected with the list
  of choices.
- `test <name>`: start the server once and list its tools, or say why it does not work.
- `edit <name>`: interactive edit.
- `delete <name>`: remove entry.

### `kt config spawn`

Show or set how many creatures may live below one that another creature made,
for the whole KT ([Spawn limits](configuration.md#spawn-limits)). A running KT
follows a change from its next spawn on.

```
kt config spawn {show | set first <number|unlimited|default> | set ratio <0-1|default>}
```

### `kt config attention`

Show or set when creatures read the messages of a channel, for the whole KT
([When a channel message is read](configuration.md#when-a-channel-message-is-read)).
A running KT follows a change with the next message.

```
kt config attention {show | set <field> <value|default>}
```

`<field>` is `mode` (`addressed`, `everyone`, `named`), `quiet_seconds`, `messages`,
`pause_seconds` or `active_turns`.

### `kt config node`

Show or choose where the creatures of a server run
([Node process](configuration.md#node-process-nodejson)). A server reads it when it
starts. `idle_minutes 0` never ends the process.

```
kt config node {show | set process <same|separate|default> | set idle_minutes <minutes|default>}
```

### `kt config compaction`

Show or set who summarizes long conversations, and from how many tokens on an idle one is summarized before
the provider's cache runs out ([Compaction](../guides/sessions.md#compaction)). `on` is 100,000 tokens.

```
kt config compaction {show | set model <provider/name|default> | set when_idle <tokens|on|off>}
```

### `kt config pictures`

Show or set [the model that draws](../guides/models-and-keys.md#the-model-that-draws) for every creature, and how
many of the last pictures go along with each request. `list` shows the models you can use (`✓`), your own ones and
the chosen one (`*`), `--all` every one. `add` puts a model that is not in the list at one of your providers.

```
kt config pictures list [--all]
kt config pictures {show | set model <provider/model|default> | set last_pictures <0-16|default>}
kt config pictures add <provider> <model> [--format openai|gemini|codex]
kt config pictures delete <provider> <model>
```

### `kt config voice`

Show or choose [the model that writes down what you say](../guides/voice.md) in the message boxes of the page and
the app, and the names you say often. `list` shows the models you can use (`✓`), your own ones and the chosen one
(`*`), `--all` every one. `words` adds to your list, or takes out with `--remove`. `download` gets a model for this
computer; stopped with `Ctrl+C` it goes on the next time.

```
kt config voice list [--all]
kt config voice {show | set <provider/model|default>}
kt config voice add <provider> <model>
kt config voice words [--remove] [<word> …]
kt config voice {download | delete} <name>
```

### `kt config downloads`

Where KT gets files from ([Downloads that do not arrive](../guides/downloads.md)). `show` also names what comes from
another place on this network now.

```
kt config downloads {show | set kind <automatic|official|china|default> | set own <https://START/=https://MIRROR/ ...|default>}
```

### `kt config logs`

Show or set after how many days KT deletes its own log files
([Log files](configuration.md#log-files-logsjson)); `0` keeps all.

```
kt config logs {show | set keep_days <days|default>}
```

### `kt config moved`

Tell KT where a folder is that was moved, so that sessions, projects, kept memory, linked packages and MCP
servers that name the old one find it ([Back up and move](../guides/back-up-and-move.md)). The old place may
be a path of another system. Without arguments it lists what was told; the old place given twice forgets it.
A running KT follows at once.

```
kt config moved [<old folder> <new folder>]
```

### `kt config drive`

Manage the [Drive runtime settings](configuration.md#drive-settings-drive-settingsyaml)
(`~/.kohakuterrarium/drive-settings.yaml`) through the Studio settings
façade. Save and apply are distinct — the plain CLI owns no running
engine, so `apply` reports validity, not a live swap.

```
kt config drive {show | registrations | set <field> <value> | apply}
```

- `show`: runtime enabled state + tuning + per-registration enabled state.
- `registrations`: list installed Drive registrations and their
  enabled / load status.
- `set <field> <value>`: set a runtime field or toggle a registration,
  then save (CAS-checked). Field forms: a runtime field (`enabled true`,
  `max_active_per_creature 8`, `retry.max_attempts 3`) or
  `registration:<name> on|off` (e.g. `registration:generic on`). A name that
  does not exist is an error that lists the names that do.
- `apply`: validate that the saved settings resolve; reports
  `restart_required` / `rejected` (a running server picks up a valid file
  on restart, or with **Apply** in Settings).

---

## Auth

### `kt login`

Authenticate with a provider.

```
kt login [<provider>] [--device-auth] [--home-dir PATH]
```

- For `codex` backend with no `base_url`: signs in with ChatGPT in the
  browser of this computer, which comes back to `127.0.0.1` port 1455 or
  1457. Over SSH, without a desktop, or when both ports are taken, it prints
  an address and a code to enter on any device; `--device-auth` asks for the
  code directly. Tokens are stored at `~/.kohakuterrarium/codex-auth.json`.
  With a `base_url` set (custom OpenAI-Responses endpoint), it prompts for an
  API key instead.
- `kt login grok-subscription` prints instructions and exits with `1`. Sign in with
  `grok login`. When `grok models` shows grok.com, run `kt setup --source grok-cli`
  to let KT use that login. A cursor.com session cannot authenticate this backend.
  If you use xAI through OpenCode, run `kt setup --source opencode`.
- For API-key backends: prompts (masked) and saves to
  `~/.kohakuterrarium/api_keys.yaml`.
- A provider that signs in through its own package is named with that package; KT keeps no
  key for it.
- Without a provider it lists their names and exits with `2`.
- `--home-dir`: folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`).

---

## Models

### `kt model`

Short forms of `kt config llm list`, `default` and `show`.

```
kt model list [--all]
kt model default <name>
kt model show <name>
```

---

## Use and cost: `kt usage`

```bash
kt usage [days]
```

What the sessions of this computer used in the last days (default 7, today included), in tokens and
money: in total, and by day, model, purpose, creature and session. Below it stands what is left of the subscriptions
KT is signed in to. See [Cost](../guides/cost.md).

---

## History search: `kt history`

`kt search` and `kt embedding` are short forms of `kt history search` and
`kt history index`.

### `kt history index`, `kt embedding`

Build FTS and vector indices for a saved session. `<session>` accepts a
name prefix, full filename, or path; the legacy `.kt` extension is also
recognized in addition to `.kohakutr`.

```
kt embedding <session> [--provider ...] [--model ...] [--dimensions N]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--provider` | `auto\|model2vec\|sentence-transformer\|api` | `auto` | `auto` is `model2vec`, or `sentence-transformer` where that is missing. |
| `--model` | str | provider-dependent | Provider-specific model, including aliases like `@tiny`, `@best`, `@multilingual-best`. |
| `--dimensions` | int | (none) | Matryoshka truncation (shorter vectors). |

### `kt history rebuild`, `kt memory rebuild`

Build the search index of an offline Session again, in `.kt-search` beside it, and
compact its file, without an index that an older version wrote into it. A file of an older
format stays as it is: the session goes on in a new file beside it, and the command names it.
The former name `kt memory rebuild` still works.

```bash
kt history rebuild <session> [--dry-run] [--vectors auto|drop|rebuild]
                          [--provider auto|model2vec|sentence-transformer|api]
                          [--model ...] [--dimensions N]
```

`--vectors` is `auto` without the flag: a terminal asks what to do with existing vectors, and a
script has to say `drop` or `rebuild`. Provider, model and dimensions apply to vector
rebuilding; without them it uses the ones the session was indexed with. If maintenance
fails after updates start, keep the Session offline until a rebuild succeeds
or the backup is restored. See the [history search guide](../guides/history-search.md) for
backup, compatibility and recovery.

### `kt history search`, `kt search`

Search a session's history. `<session>` accepts the same forms as
`kt history index` (legacy `.kt` also recognized). New events are indexed first,
also while the session is running.

```
kt search <session> <query> [flags]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--mode` | `fts\|semantic\|hybrid\|auto` | `auto` | Search mode. Auto uses hybrid when embeddings are available, otherwise FTS. |
| `--agent` | str | (none) | Restrict to events from one agent. |
| `--type` | `user\|text\|tool_call\|tool_result\|trigger\|channel\|subagent` | (all) | Only events of this type. Repeatable. |
| `--tool` | str | (none) | Only calls and results of this tool or sub-agent. |
| `-k` | int | `10` | Max results. |

---

## Drive records: `kt drive`

`kt drive` administers [Drive](../concepts/multi-agent/drive.md) records
in a saved session non-interactively — it resumes the session through
Studio (which resolves that node's Drive settings), runs one operation,
prints a stable table or `--json`, and shuts down.

```
kt drive --session <id> [--json] {list | show | create | assign | transition | deliveries | replay}
```

- `--session <id>` (required): session name/prefix or `.kohakutr` path.
- `--json`: emit the service DTO shape instead of a table.

| Subcommand | Form | Notes |
|---|---|---|
| `list` | `list [--status active,blocked] [--kind K] [--mine] [--graph ID]` | Redacted rows. |
| `show` | `show <drive_id>` | Full record (use it to read the current revision). |
| `create` | `create --kind K --title T [--scope graph\|creature] [--creature ID] [--graph ID] [--priority N] [--spec-json JSON]` | Operator-owned Drive. `--scope creature` needs `--creature`; `--graph` is needed when the session has several graphs. |
| `assign` | `assign <drive_id> <creature> --revision N` | Assign to a graph member. |
| `transition` | `transition <drive_id> <status> --revision N [--reason R]` | Pause/resume/cancel/…; `active` also starts a cancelled one again. |
| `deliveries` | `deliveries <drive_id>` | Delivery history. |
| `replay` | `replay <delivery_id>` | Replay a dead-letter delivery. |

Mutations (`assign`, `transition`) require `--revision N`; omitting it
fails with a refetch instruction rather than silently overwriting. Exit
codes are meaningful for scripting (see [Exit codes](#exit-codes)).
Terminal `propose`/`approve`, `unassign`, and owner transfer are exposed
through the HTTP API and the interactive `/drives` command rather than
this top-level automation CLI.

---

## Gems: `kt gems`

A [Gems](../guides/gems.md) is a creature that looks after your whole KT and
wakes by itself. Gems live in the KT server: every command talks to the running
one and starts one in the background when there is none. The former name `kt gem`
still works.

```
kt gems [--json] {list | new | show | open | wake | rest | diary | work | connect | chat | set | remove}
```

- `--json`: print what the server answers. `<name>` is a name or an id.

| Subcommand | Form | Notes |
|---|---|---|
| `list` | `list` | All Gems and when each wakes next. The default. |
| `new` | `new [name] [--for TEXT] [--folder PATH] [--model M] [--creature C] [--rhythm day\|patrol\|steady] [--remember]` | Set one up; it wakes at once. Without a name it gets that of a gem. It sees the whole KT; `--folder` names a folder to pay special attention to and can be given several times. `--remember` has it remember earlier things: KT installs kt-biome for that, and it uses tokens of its own whenever something new reaches it. |
| `show` | `show <name>` | Its state and every setting. |
| `open` | `open <name>` | Talk to it in the terminal UI. |
| `wake` | `wake <name>` | Wake it now, also out of a rest. |
| `rest` | `rest <name> [--end]` | Rest until the next morning; `--end` ends the rest. |
| `diary` | `diary <name> [-n N]` | What it did, newest first (default 10 entries). |
| `work` | `work <name> [words ...] [--wake WHEN]` | Its open list; with words, a new entry. |
| `connect` | `connect <name> [--app APP]` | Connect a bot of a chat app such as Discord, step by step. In a terminal it asks which app; `--app` names it. See [the guide](../guides/gems.md#in-discord). |
| `chat` | `chat <name> [--place NAME [--kind mine\|group] [--everybody on\|off] [--collect SECONDS] [--typing on\|off] [--hear NAME] [--ignore NAME] [--forget]] [--check] [--disconnect BOT]` | Where it is connected and who is heard there; with flags, change it. |
| `set` | `set <name> <key=value ...>` | Change settings, see [the guide](../guides/gems.md#settings). |
| `remove` | `remove <name>` | Remove it with its list and diary. Its sessions stay. |

---

## Web and desktop UI

### `kt web`

Run the web server (blocking, single process). In a terminal, when a KT of yours runs on this
computer already, `kt web` without `--host`, `--port` or `--dev` says where, opens its page and ends.

```
kt web [flags]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | Bind host. |
| `--port` | int | `8001` | Bind port. Auto-increments if busy. Giving one starts another KT beside one that runs. |
| `--dev` | flag | (none) | Start without a built page (run `vite dev` separately). |
| `--log-level` | as `kt run` | `INFO`, in the log file | Shows the log in the terminal too. |

### `kt app`

Open KT in a desktop window (needs pywebview: `pip install "kohakuterrarium[desktop]"`).

```
kt app [--port 8001] [--log-level ...]
kt app --quit
```

- While a Gems lives in it, KT keeps running after the window is closed; the next `kt app`
  opens a window on it. See [the guide](../guides/desktop-app.md#kt-app-and-a-gems).
- `--quit`: end a KT that runs without a window. While a window is open it changes
  nothing and exits with 1; quit it there.

### `kt serve`

Daemon management for the web server. Process state lives under
`~/.kohakuterrarium/run/web.{pid,json,log}`.

#### `kt serve start`

Start a detached server process. `kt serve` alone does the same with the
defaults; flags go after `start`.

```
kt serve start [flags]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | Bind host. |
| `--port` | int | `8001` | Bind port. |
| `--dev` | flag | (none) | As `kt web`. |
| `--log-level` | as `kt run` | | |
| `-f`, `--foreground` | flag | (none) | Run in this terminal instead of detaching. `status` and `stop` find it there too. |
| `--no-resume` | flag | (none) | Do not restore the sessions that were running when the server last stopped. |
| `--mode` | `standalone\|lab-host` | `standalone` | `lab-host` also accepts workers on other machines; see [Several machines](#several-machines). |
| `--lab-bind` | host:port | `127.0.0.1:8100` | `lab-host`: where workers connect. |
| `--lab-token` | str | made and saved in `<config dir>/host-token` | `lab-host`: shared token that workers must present. |
| `--home-dir` | path | `~/.kohakuterrarium` | Config folder; sets `KT_CONFIG_DIR`. |

On a full disk the server starts too, to read what is there. When not even its record fits,
the command says so and names the one that ends it, for `status` and `stop` do not find it.

#### `kt serve stop`

The server saves its sessions and ends; while creatures are at work, the command
names them. After `--timeout` seconds the server is ended whatever it does.

```
kt serve stop [--timeout 30] [--home-dir PATH]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--timeout` | float | `30` | Seconds it may take to end in order. |
| `--home-dir` | path | `~/.kohakuterrarium` | Folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`). |

#### `kt serve restart`

`stop`, then `start` with the flags the running server was started with. Takes
`--timeout` as `stop` does and every flag of `start`; one that you give replaces the one
from before. `--no-resume` counts for this restart only.

The page of a background server has a button that does the same once another version of
KT was installed: a bar at the top says so.

This also takes a server of KT 2.x over to the installed version. 2.x recorded only the
address, the port, `--dev` and the log level: give `--mode`, `--lab-bind` and
`--lab-token` once more.

```
kt serve restart [--timeout 30] [flags of start]
```

#### `kt serve status`

Print whether the server is running, and its address, process id, version, git
commit and log. After a server that ended without notice it says so, and exits with 1.

```
kt serve status [--home-dir PATH]
```

- `--home-dir`: folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`).

#### `kt serve at-login`

Start the server whenever this user logs in, without a window. Off by default.

```
kt serve at-login [on | off | status] [flags of start]
```

It takes the flags of `start` except `--dev`, `--foreground` and `--lab-token`. `on`
keeps them, and the `KT_*` variables that say where KT's files are and who may
reach it. Without a word it tells how it stands. It works for the user, without
administrator rights: a startup app on Windows, listed as **KohakuTerrarium**, a launch agent on macOS, a systemd unit
of the user on Linux. After a crash the server starts again; after `kt serve stop` it
stays stopped until the next login.

#### `kt serve logs`

Read `~/.kohakuterrarium/run/web.log`.

```
kt serve logs [--follow] [--lines 80] [--home-dir PATH]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--follow` | flag | (none) | Tail the log. |
| `--lines` | int | `80` | Initial lines to print. |
| `--home-dir` | path | `~/.kohakuterrarium` | Folder of the server, when it was started with one of its own (`--home-dir` or `KT_CONFIG_DIR`). |

#### `kt serve tunnel`

Use the running server from a phone; see [Use from outside](../guides/use-from-outside.md).
Without an action it opens the address, prints a QR code and asks whether to allow the device.

```
kt serve tunnel [--way <way>] [--machines] [--home-dir PATH] [status | close | remove <id> | forget <way> | page [<address>] | allow-public [<address>] | refuse-public [<address>]]
```

| Argument | Description |
|---|---|
| `status` | Address, paired devices and pages, and what was refused last. |
| `close [--way <way>]` | Close every address, or only that one. Devices paired at home stay in the list; one that knows only a temporary address is removed with it, and one that can use another address too stays until you remove it. |
| `remove <id>` | Remove a paired device or computer and disconnect it. |
| `forget <way>` | Forget the setup of `cloudflare-fixed` or `ngrok` and its devices. What was created in your account at the company stays there. |
| `page [<address>]` | Print a code that lets the page of another KT use this one, and ask about it. With the address of that page, also a link that opens it with the code. Only for a KT without a login. |
| `allow-public [<address>]`, `refuse-public [<address>]` | Let requests that come through a tunnel or under a public host name reach a KT without a login, because your own tunnel or proxy checks who gets in; and undo that. For the desktop app, add the address of your proxy: `allow-public my-pc.tail1234.ts.net`; `refuse-public` without one takes all away. |
| `--way` | How devices reach this computer. `home`: the home network. `cloudflare-quick`: a temporary address on the internet through Cloudflare (experimental); downloads `cloudflared` if it is not there. `cloudflare-fixed`: a name of your own domain at Cloudflare. `ngrok`: the address of your ngrok account. The last two ask for their setup the first time. |
| `--machines` | Open or close the way for computers of another network that [run creatures](../guides/laboratory.md#let-a-computer-of-another-network-join), instead of devices: prints the `kt join` line for one, and asks whether to allow it. |
| `--home-dir` | Config folder of the server, when it was started with `--home-dir`. |

---

## Several machines

See [Several computers](../guides/laboratory.md).

### `kt host`

Run the lab host in the foreground: `kt serve start --mode lab-host
--foreground` with a port for workers that other machines can reach. The page opens only on this
computer until `--host` opens it.

```
kt host [flags]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | Where the page listens; `0.0.0.0` opens it to other computers. |
| `--port` | int | `8001` | HTTP port. |
| `--lab-bind` | host:port | `0.0.0.0:8100` | Where workers connect. |
| `--lab-token` | str | `KT_HOST_TOKEN`, `<config dir>/host-token` | Shared token that workers must present. |
| `--home-dir` | path | `~/.kohakuterrarium` | Config folder of this host. |
| `--dev` | flag | (none) | As `kt web`. |
| `--log-level` | as `kt run` | | |

### `kt lab-client` (alias: `kt client`)

Connect this machine to a lab host as a worker, in the foreground.

```
kt lab-client --host <ws-url> --token <token> [flags]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--host` | URL | (none) | The host's `--lab-bind` address, e.g. `ws://192.168.1.10:8100`. |
| `--token` | str | (none) | The host's `--lab-token`. |
| `--name` | str | name of this computer | This worker's name, unique on the host. |
| `--home-dir` | path | `~/.kohakuterrarium` | Config folder of this worker: keys, OAuth tokens, profiles, sessions. |
| `--session-dir` | path | `<home-dir>/sessions` | Where session files go. |
| `--heartbeat-interval` | seconds | `5.0` | Time between heartbeats, more than 0. |
| `--log-level` | as `kt run` | | |

The host, token and name can also come from `KT_HOST_URL`, `KT_HOST_TOKEN` and
`KT_CLIENT_NAME`, or from `client.yaml` in the config folder: see
[Settings of a server without flags](#settings-of-a-server-without-flags).

### `kt join`

Let this computer work for a KT in [another network](../guides/laboratory.md#let-a-computer-of-another-network-join). That KT
shows the address and the code: Settings → **Machines**, or `kt serve tunnel --machines`.

```
kt join <address> <code> [--name NAME] [--at-login]
kt join <new address>
kt join [--leave]
```

With a code it shows a number, waits until that is allowed there, and then works in this terminal, as
`kt client` does. With an address alone it tells the worker the new address of the same KT, and starts it if it does
not run; the key stays. Without anything it lists the KTs this computer works for, how each connection stands, and since
when one is not reached.

| Argument | Description |
|---|---|
| `<address>` | As the other KT shows it, for example `brave-river.trycloudflare.com`. |
| `<code>` | Works once and for 5 minutes. In a terminal it is asked for when it is missing. |
| `--name` | What the other KT calls this computer; by default its name. With `--leave` or a new address: which worker is meant. |
| `--at-login` | Run in the background, and join again whenever you log in to this computer. `kt service install --client --name NAME` does the same later. |
| `--leave` | Work for that KT no more; the pairing ends there too, or it says that you have to remove this computer there. The folder with the sessions stays. |
| `--home-dir` | Config folder of the worker; by default `~/.kohakuterrarium`, and a folder below `~/.kohakuterrarium-workers` for a second one. |

`kt lab-client` alone, without `--host` and `--token`, starts a paired worker again, also in a container or a service.

### `kt machine`

Make a [server you reach with SSH](../guides/laboratory.md#add-a-server-you-reach-with-ssh) a machine of this KT. It asks
the KT that runs with this config folder, which keeps the connection after the command has ended.

```
kt machine
kt machine add <user@server> [--folder FOLDER]
kt machine again <name>
kt machine remove <name> [--keep] [--anyway]
```

Without an action it lists the servers and how each stands. `add` shows each step until the server is a machine or
something is in the way; Ctrl+C leaves the work to KT. In a terminal it also puts a key at a server that asks for a password.

| Argument | Description |
|---|---|
| `<user@server>` | What you would give to `ssh`, also a name of your SSH config. |
| `--folder` | Where KT goes there instead of `~/.local/share`, for example on a larger disk. |
| `again` | Try to reach a server now, after you repaired what was in the way. |
| `remove` | End the work there and delete what KT put there. |
| `--keep` | Leave KT and its conversations at the server. |
| `--anyway` | Delete KT there also when what was written there last did not come over. |
| `--home-dir` | The config folder of the running KT, when it is not the usual one. |

### `kt service`

`--client` keeps workers that
[start when you log in](../guides/laboratory.md#start-a-worker-when-you-log-in). On
Linux with `sudo`, install and manage systemd units of the whole computer: see
[systemd deployment](../guides/deployment-systemd.md).

```
kt service {install | uninstall | status | edit} {--host | --client | --all} [flags]
```

`kt service join [--name NAME]` lets a worker of this computer join again after it was
[disconnected at its host](../guides/laboratory.md#disconnect-a-machine). It takes no role.

One role is required: `--host` (lab host), `--client` (worker) or `--all` (both
in one service). `--name` picks the worker of `--client`: `worker-1` when it is not given; for
`status` and `edit` of workers that start at login, all of them.
`install` also takes:

| Flag | Default | Description |
|---|---|---|
| `--home-dir` | `/var/lib/kohakuterrarium…`; a worker that starts at login: `~/.kohakuterrarium` | Config folder. For `--client`: the parent of the workers' folders. |
| `--host-url` | (none) | `--client`: the lab host's WebSocket URL. |
| `--host-token` | generated for `--host` | Shared token. |
| `--http-host`, `--http-port` | `127.0.0.1`, `8001` | `--host`, `--all`: where the page listens; `0.0.0.0` opens it to other computers. |
| `--lab-bind` | `0.0.0.0:8100` | `--host`, `--all`: where workers connect. |
| `--no-install` | (none) | Write the files to the current directory instead of installing them; Windows, macOS: only say what would be done. |

---

## Administration

### `kt admin`

Access tokens, user accounts and invitations of the web server. See
[Authentication](../guides/authentication.md).

Every command takes `--home-dir PATH`: the folder of the server, when it was started with one of its own
(`--home-dir` or `KT_CONFIG_DIR`).

| Command | Notes |
|---|---|
| `kt admin set-host-token` | Generate and save a host token. |
| `kt admin rotate-host-token` | Replace it; existing clients lose access. |
| `kt admin show-host-token` | Print it. |
| `kt admin show-host-qr [--url URL]` | QR code that pairs a phone with this host. Everybody who sees the screen can connect. `--url` is the address the phone should use (default: this machine's LAN address, port `8001` or that of `KT_SERVE_PORT`). |
| `kt admin set-admin-token` | Generate and save an admin token. |
| `kt admin users list` | |
| `kt admin users add <username> [--role user\|admin] [--limited] [--folder PATH]` | Default role: `user`. The account is trusted: everything works, and in effect it can read everything on the host. With `--limited` it has its own work folder and each `--folder`, and no commands. `'<machine>: <path>'` names a folder of a connected machine. |
| `kt admin users grant <username>` / `kt admin users demote <username>` | Make a user an admin, or an admin a user. |
| `kt admin users trust <username>` | Everything works for the account. |
| `kt admin users limit <username> [--folder PATH]` | Limit it to its own work folder and each `--folder`, without commands. Its running creatures stop. |
| `kt admin users give <username> <session>` | Give the account [a copy of a session](../guides/give-a-copy.md) of this computer: a file, its name or its title. |
| `kt admin users reset-password <username>` | Asks for a new password twice and signs the user out. Their sessions stay. |
| `kt admin users disable <username>` / `kt admin users enable <username>` | Disabling also revokes the user's sessions. |
| `kt admin users delete <username> [--yes]` | Also deletes the user's login sessions and API tokens. `--yes` skips the question. |
| `kt admin invitations list` | Unused invitations. |
| `kt admin invitations create [--role user\|admin] [--limited] [--folder PATH] [--expires-in-hours N]` | Never expires by default. `--limited` and `--folder` as in `users add`. |
| `kt admin invitations revoke <id>` | |
| `kt admin migrate --from-shared-state --to-user <username> [--dry-run]` | Move the shared UI preferences, projects and sessions to a user. A session that is open stays, and the exit code is `1`. `--dry-run` only prints what would move. |

### `kt self-update`

Update an install that the launcher manages (the install script or the desktop
app). Update a pip install with pip. For a KT from a
[package manager](../guides/package-managers.md) it names the command to run and
exits with `2`. See [App update](../guides/app-update.md).

```
kt self-update [flags]
```

| Flag | Description |
|---|---|
| `--check-only` | Print the latest release. Exit code `0` when it is newer, `1` when up to date, `2` when it could not be found out. |
| `--dry-run` | Print what would be installed. |
| `--rollback` | Go back to the previously installed version. |
| `--channel` | `stable`, `beta` or `nightly`; saved for later updates. |
| `--feed-url` | Another release feed; saved. |
| `--pin` | Stay on this version; saved. An empty string clears it. |

### `kt self-uninstall`

Remove KohakuTerrarium from this computer, whichever way it was installed. It lists what goes and what stays and
asks once: the background server, the start of the server and of workers at login, the commands KT made and their
entry on your PATH, the runtime of the one-line install, and what KT downloaded. A program that pip, uv, pipx,
a [package manager](../guides/package-managers.md) or the desktop app put there stays; the last line names the
command that removes it.

```
kt self-uninstall [--purge] [-y|--yes]
```

- `--purge`: also remove sessions, settings, keys and packages (all of `~/.kohakuterrarium`), the desktops of
  creatures, and what KT keeps in the keychain of the system. The copy of a project that a creature works in stays
  when it holds work that is nowhere else.
- `-y`, `--yes`: do not ask.

Exit code `1` when nothing was removed. [What goes and what stays](../guides/terminal-commands.md#remove-kt-and-come-back).

---

## Extensions

### `kt extension list`

List every tool, plugin, LLM preset, and Drive registration contributed by
installed packages. Marks editable installs.

### `kt extension info`

Show package metadata plus its creatures, terrariums, tools, plugins,
LLM presets, and Drive registrations.

```
kt extension info <name>
```

### `kt extension new`

Make a small package that works at once, to change into your own: a tool, a plugin with a
setting, a creature that uses both, and a test. It is the package of
[Your first package](../tutorials/first-package.md). The command also says the next two: how to
install it and how to talk to its creature.

```
kt extension new <name> [--ui] [--dir .]
```

- `--ui`: make one for the dashboard instead: a settings section and a side panel
  ([UI extensions](../guides/ui-extensions.md)).
- `--dir`: folder to create it in (default: the current one).

---

## MCP

### `kt mcp list`

List the MCP servers a creature has when it starts, each with its transport, command, URL, args, and the names of its env variables
and headers.

```
kt mcp list --agent <path>
```

MCP servers can also live in the global catalog at
`~/.kohakuterrarium/mcp_servers.yaml`, managed by
[`kt config mcp`](#kt-config-mcp). Every creature gets those servers too; an entry of
its own with the same name goes before. `kt mcp list` shows both and
the servers of the [project](../guides/mcp.md#for-whom-a-server-is) of the current folder,
which is which, and which are off for this creature.

### `kt mcp logout`

Forget the OAuth login of an MCP server.

```
kt mcp logout <name> [--agent <path>]
```

`--agent` looks the server up in that agent's config instead of the global
catalog.

### `kt mcp-serve`

Offer KT's tools to other programs as an authenticated MCP server. See
[MCP server](../guides/mcp-server.md).

| Command | Notes |
|---|---|
| `kt mcp-serve setup [flags]` | Questions and answers, or the flags below with `--non-interactive`. |
| `kt mcp-serve start [--temporary] [--wait SECONDS]` | Registers the current folder as a workspace and starts the saved setup; without one, or with `--temporary`, at a temporary Cloudflare address. It downloads `cloudflared` for that if it is not there. `--wait`: seconds to wait until the public address answers (1 to 120). Without it, a fixed address that fails a few checks ends the wait, at most 30 seconds; a temporary address gets 120. Exits with 1 when the address does not answer, also when the server runs on this computer. |
| `kt mcp-serve restart [--wait SECONDS]` | Applies changed settings. A temporary address becomes a new one. |
| `kt mcp-serve stop` | |
| `kt mcp-serve status` | |
| `kt mcp-serve url [--configured]` | The connection URL. `--configured`: the one the next start will use. In the `openai` mode, the tunnel to choose in ChatGPT. |
| `kt mcp-serve rotate` | New secret; the endpoint must be stopped. |
| `kt mcp-serve workspace add <name> <path>` | Register a folder. |
| `kt mcp-serve workspace list` | |
| `kt mcp-serve workspace remove <name> [--force]` | |
| `kt mcp-serve migrate --workspace <path> --name <name> [--legacy-state-dir <path>]` | Import an endpoint of an earlier version. |

All of them take `--home-dir <path>` (another config folder), and all except
`url` take `--json`.

`setup` flags:

| Flag | Description |
|---|---|
| `--non-interactive` | Ask nothing; unset values keep what is saved. |
| `--mode` | `cloudflare-quick` (a temporary address, to try it out), `ngrok`, `cloudflare-fixed` or `cloudflare` (your own domain), `openai` (OpenAI's own tunnel, for ChatGPT) or `external` (you run the HTTPS entry yourself). |
| `--origin` | Public HTTPS address, without a path. Not in the modes `cloudflare-quick` and `openai`. |
| `--port` | Local port. |
| `--ngrok-bin`, `--ngrok-config`, `--clear-ngrok-config` | ngrok program and config file. |
| `--cloudflared-bin`, `--cloudflare-tunnel-id`, `--cloudflare-credentials` | Cloudflare tunnel. |
| `--tunnel-client-bin`, `--openai-tunnel-id`, `--openai-key-file` | OpenAI's tunnel: its program, the ID, and a file that holds the key alone. |
| `--probe-proxy`, `--clear-probe-proxy` | Local HTTP proxy for the check of the public address. |
| `--config`, `--clear-config` | YAML file with the tools and delegation targets to offer. |

---

## File paths

| Path | Purpose |
|---|---|
| `~/.kohakuterrarium/` | Home. |
| `~/.kohakuterrarium/llm_profiles.yaml` | LLM presets and providers. |
| `~/.kohakuterrarium/api_keys.yaml` | Stored API keys. |
| `~/.kohakuterrarium/mcp_servers.yaml` | Global MCP server catalog. |
| `~/.kohakuterrarium/ui_prefs.json` | UI preferences. |
| `~/.kohakuterrarium/ui_prefs_devices.json` | What each device has for itself: theme, sizes, layout, panels. |
| `~/.kohakuterrarium/codex-auth.json` | Codex OAuth tokens. |
| `~/.kohakuterrarium/sessions/*.kohakutr` | Saved sessions (legacy `*.kt` also accepted). |
| `~/.kohakuterrarium/packages/` | Installed packages (copies or `.link` pointers). |
| `~/.kohakuterrarium/run/web.{pid,json,log}` | Web daemon state. |
| `~/.kohakuterrarium/logs/` | Log files, one per process; [`logs.json`](configuration.md#log-files-logsjson) says how long they stay. |
| `~/.kohakuterrarium/config.toml`, `auth.db` | Tokens and accounts of the server; see [Authentication](../guides/authentication.md). |
| `~/.kohakuterrarium/host-token` | Token that workers present to a lab host. |
| `~/.kohakuterrarium/host.yaml`, `client.yaml` | [Settings of a server without flags](#settings-of-a-server-without-flags). |
| `~/.kohakuterrarium/drive-settings.yaml`, `spawn.json`, `node.json` | [Drives](configuration.md#drive-settings-drive-settingsyaml), [spawn limits](configuration.md#spawn-limits), [node process](configuration.md#node-process-nodejson). |
| `~/.kohakuterrarium/ktui.json` | Layout, theme and language of ktui. |
| `~/.kohakuterrarium/projects.json` | Projects. |
| `~/.kohakuterrarium/marketplace-sources.json` | Sources of `kt marketplace`. |

## Environment variables

| Var | Purpose |
|---|---|
| `EDITOR`, `VISUAL` | Editor for `kt edit` / `kt config edit`. |
| `VIRTUAL_ENV` | Reported by `kt --version --verbose`. |
| `<PROVIDER>_API_KEY` | Whatever `api_key_env` each provider references. |
| `KT_LOOP_STALL_MS` | Server processes: log where the event loop is once it has not responded for this many milliseconds. Default `500`, at least `20`; `0` turns it off. See [Serving](../guides/serving.md#when-the-server-stops-responding). |
| `KT_LOOP_STALL_LOG_SECONDS` | Server processes: the shortest time between two such log records. Default `10`. |
| `KT_LOOP_END_SECONDS` | Server processes, `kt run`, `kt resume`: end code of a package that has run this long without an `await`; a call that waits gets ten times as long. Default `60`; `0` ends nothing. |
| `KT_SECRET_STORE` | Where API keys are kept: `file` or `keychain`. Goes before the switch in Settings, which is then locked. |
| `KT_NODE_PROCESS` | Server processes: `separate` runs the creatures in a process of their own, `same` in the server. Goes before `node.json`; see [Node process](configuration.md#node-process-nodejson). |
| `KT_<SHELL>_PATH` | Override a specific shell executable (for example, `KT_BASH_PATH`); takes precedence over `KT_SHELL_PATH`. |
| `KT_SHELL_PATH` | Generic shell executable override used by the `bash` tool when no per-shell override is set. |
| `KT_CONFIG_DIR` | Where settings, keys, sessions, packages and the web daemon's state files live (default `~/.kohakuterrarium`). |
| `KT_SESSION_DIR` | Override the session directory for CLI, Studio, and the web API (default `<KT_CONFIG_DIR>/sessions`). Generated artifacts follow their session into sibling `*.artifacts/` directories. |
| `KT_SERVER_URL` | The KT server that `kt ui` and `kt attach` look at when `--url` is not given. |
| `KT_HOST_TOKEN` | Host token that `kt ui`, `kt attach`, `kt link` and `kt gems` send to a server that asks for one; for a lab host and its workers, the shared token. |
| `KT_LOG_STDERR` | `1` writes the log of any KT program to stderr too. |
| `KT_KTUI_RENDERER` | Layout of ktui: `inline`, `hybrid` or `fullscreen`. A flag goes before it, the remembered layout after it. |
| `KT_SESSION_SUMMARY_SOURCE` | Where the one-line summaries of sessions come from: `llm`, `compaction`, `heuristic` or `off`. Goes before the choice in Settings. |
| `KT_VOICE_BACKEND` | `cpu` keeps the [models that hear on this computer](../guides/voice.md#the-model) off the graphics card. |
| `KT_SANDBOX_ALLOW_UNLOCK` | `1` lets a [sandbox](builtin-plugins.md) that is locked be loosened. |
| `KT_CREATURES_DIRS`, `KT_TERRARIUMS_DIRS` | Server processes: more folders to look for creatures and recipes in, separated by commas. |
| `KT_MARKETPLACE_SOURCES`, `KT_MARKETPLACE_CACHE_TTL` | Sources of the marketplace, separated by commas, and how many seconds their lists are kept (default `3600`). See [Packages](../guides/packages.md). |
| `KT_DOWNLOAD_SOURCES` | `automatic`, `official` or `china`, and `https://START/=https://MIRROR/` pairs, separated by spaces. Stands above the setting. See [Downloads that do not arrive](../guides/downloads.md). |
| `KT_AUTH_*` | Tokens and accounts: see [Authentication](../guides/authentication.md). |
| `KT_UI_DEV` | Development of [UI extensions](../guides/ui-extensions.md). |
| `KT_SWITCH_INTERVAL_MS` | Server processes (`kt web`, `kt serve`, `kt app`, lab workers): how long a busy Python thread keeps the interpreter before others get a turn. Default `0.1`; `python` keeps Python's own 5 ms. A higher value makes requests slower while a long session is being read. |
| `KT_GC_THRESHOLDS` | Server processes: garbage-collection thresholds as `gen0,gen1,gen2`. Default `50000,20,10`; `python` keeps Python's own. A full collection stops every thread, about 0.1 s per million objects. Higher values collect less often, and objects that refer to each other in a cycle stay in memory longer. |
| `KT_STARTUP_TRACE`, `KT_STARTUP_ORIGIN_NS` | Write the milestones of a start to a file; see [Measuring startup](../dev/testing.md#measuring-startup). |

### Settings of a server without flags

`kt serve start`, `kt lab-client` and the container's `kt-aio` also read their settings from the
environment and from YAML files. A flag goes before a variable, a variable before a file.
The files are, a later one before an earlier one: `/etc/kohakuterrarium/<role>.yaml`,
`<role>.yaml` in the config folder, and the file that `KT_CONFIG_FILE` names. `<role>` is
`host` for `kt serve start`, `client` for `kt lab-client` and `all` for `kt-aio`.

| Variable | Key | Setting |
|---|---|---|
| `KT_HTTP_HOST`, `KT_HTTP_PORT` | `http.host`, `http.port` | `host`, `all`: `--host` and `--port`. |
| `KT_LAB_BIND` | `lab.bind` | `host`, `all`: `--lab-bind`. |
| `KT_HOST_TOKEN`, `KT_LAB_TOKEN` | `lab.token` | `host`, `all`: `--lab-token`. The first one goes before the second. |
| `KT_AUTO_RESUME` | `auto_resume` | `host`: `false` is `--no-resume`. |
| `KT_HOST_URL`, `KT_HOST_TOKEN` | `host_url`, `host_token` | `client`: `--host` and `--token`. |
| `KT_CLIENT_NAME` | `client_name` | `client`: `--name`; `all`: name of the worker in it. |
| `KT_SESSION_DIR` | `session_dir` | `client`: `--session-dir`. |
| `KT_HEARTBEAT_INTERVAL` | `heartbeat_interval` | `client`: `--heartbeat-interval`. A value that is no number above 0 counts as not set, and the log says so. |
| `KT_ENDS_WITHOUT_HOST_HOURS` | `ends_without_host_hours` | `client`: after how many hours without its host and without work a worker [reached with SSH](../guides/laboratory.md#add-a-server-you-reach-with-ssh) ends; 24 when not set. |
| `KT_LOG_LEVEL` | `log_level` | `client`: `--log-level`. |
| `KT_CONFIG_DIR` | `home_dir` | `--home-dir`. |

`kt host` has an address of its own for the workers, so it does not take `KT_LAB_BIND` from here.

## Exit codes

- `0`: success.
- `1`: generic error.
- `2`: wrong or missing arguments.
- A task (`--task`) and piped lines also have `124`, `130`, `143` and `129`; see [`kt run`](#kt-run).
- Editor exit code, for `kt edit` / `kt config edit`.
- `kt drive` uses an extended set so scripts can branch: `0` ok, `1`
  error, `2` usage, `3` conflict (revision moved — refetch), `4` not
  found, `5` permission denied. What went wrong is on stderr.

## Interactive prompts

These commands may drop into interactive prompts:

- `kt` on a new install, `kt setup`, `kt login`.
- `kt resume` with no argument, when several sessions fit, or when the folder or images of the
  session are gone.
- Every `... add`, `... edit` and `... delete` of `provider`, `llm` and `mcp` under `kt config`
  (`mcp delete` asks nothing), `kt config key delete`, and `kt config key set` with no value.
- `kt history rebuild` when the session has vectors.
- `kt gems connect`, `kt serve tunnel`, `kt mcp-serve setup`, `kt mcp-serve start`.
- `kt admin users add`, `reset-password` and `delete`; `kt service uninstall`; `kt self-uninstall`.

## Package reference syntax

`@<pkg-name>/<path-inside-pkg>` resolves to
`~/.kohakuterrarium/packages/<pkg-name>/<path-inside-pkg>`, or follows
`<pkg-name>.link`. Accepted by `kt run`, `kt ui`, `kt info`, `kt edit`,
`kt doctor`, and `--add`.

## Slash commands

Inside `kt run --mode tui`, `kt run --mode cli` and `kt ui`, the input bar
accepts slash commands: `/help` lists them, `/exit` leaves. See
[builtins.md#user-commands](builtins.md#user-commands).

## See also

- Concepts: [boundaries](../concepts/boundaries.md),
  [session persistence](../concepts/impl-notes/session-persistence.md).
- Guides: [getting-started](../guides/getting-started.md),
  [sessions](../guides/sessions.md),
  [terrariums](../guides/terrariums.md).
- Reference: [configuration](configuration.md), [builtins](builtins.md),
  [http](http.md).

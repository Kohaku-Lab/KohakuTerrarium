---
title: Terminal commands (kt, kt ui, kt attach)
summary: Install KohakuTerrarium for the terminal with one line, work with creatures in ktui, keep sessions running in the background, and manage the install.
tags:
  - guides
  - cli
  - tui
  - install
---

# Terminal commands

Everything of KT is in one command, `kt`. Alone it opens [ktui](ktui.md), the terminal interface; with
another word it does one thing:

| To | Command |
|---|---|
| Work with a creature or a team | `kt`, `kt ui <creature>`, `kt resume` |
| Join a session that runs in a server, here or elsewhere | `kt attach` |
| Give one task and read the answer, [in a script or CI](scripts.md) | `kt run <creature> --task "..."` |
| Connect a model, see and change settings | `kt setup`, `kt login`, `kt model`, `kt config` |
| Find what was said, see what it cost | `kt history search`, `kt usage` |
| Install creatures and other [packages](packages.md) | `kt install`, `kt update`, `kt marketplace` |
| Look after a [Gems](gems.md), a [goal](goal.md) or an [agent from outside](symbionts.md) | `kt gems`, `kt drive`, `kt link` |
| Run [the server](serving.md), reach it [from a phone](use-from-outside.md), add [another computer](laboratory.md) | `kt serve`, `kt client`, `kt service`, `kt admin` |
| Find out what is wrong | `kt doctor` |

This page is about installing it, starting it and removing it; the
[command reference](../reference/cli.md) has every command and option.

## Install with one line

Linux and macOS:

```sh
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

Windows PowerShell:

```powershell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

It installs for your user only, without administrator rights, and needs no Python of your
own:

| What | Where |
|---|---|
| A Python and the launcher, for the terminal; each version of them in its own folder | `~/.kohakuterrarium/runtime/terminal/` |
| The release itself (the desktop app uses the same trees) | `~/.kohakuterrarium/runtime/versions/` |
| `kt`, `kt-ui`, `kt-cli`, `kt-tui`, `kt-link` | `~/.local/bin/` (Windows: `%LOCALAPPDATA%\KohakuTerrarium\bin\`) |

On Windows the installer adds the commands' folder to your user PATH. On Linux and macOS
`~/.local/bin` is usually on PATH already; when it is not, the installer adds one marked line
to your shell's startup file. `kt self-uninstall` takes either out again.

When an older `kt` comes first in a new terminal, for example one from pip in conda, the installer ends with where that
one is and the command that removes it. Until then, start the new one with its full path, `~/.local/bin/kt`.

At the end the installer opens [`kt setup`](../reference/cli.md#kt-setup) in the same
terminal. Leaving it does not undo the install.

Options:

| | Linux / macOS (`... \| sh -s -- ...`) | Windows (set before `irm`) |
|---|---|---|
| Release channel (`stable`, `beta`, `nightly`) | `--channel nightly` | `$env:KT_CHANNEL = "nightly"` |
| Leave PATH alone | `KT_NO_MODIFY_PATH=1` | `$env:KT_NO_MODIFY_PATH = "1"` |
| Do not open the setup | `KT_NO_SETUP=1` | `$env:KT_NO_SETUP = "1"` |
| Another home than `~/.kohakuterrarium` | `KT_CONFIG_DIR=...` | `$env:KT_CONFIG_DIR = "..."` |

Builds exist for Linux (x64, arm64), macOS on Apple silicon and Windows x64. Elsewhere,
install with pip (below).

### Update and uninstall

```sh
kt self-update             # the newest release of your channel, installed beside the current one
kt self-update --rollback  # back to the previous one
kt self-uninstall          # remove KT; sessions, settings and keys stay
kt self-uninstall --purge  # remove those too
```

ktui says so when a newer release is out. Updates install side by side and switch over
at once.

### With pip, pipx or uv instead

```sh
pipx install "kohakuterrarium[ktui]"     # or: uv tool install "kohakuterrarium[ktui]"
```

apt, dnf, Homebrew and winget have KT too: [Package managers](package-managers.md).

The `ktui` extra brings kohakutui, which `kt ui` needs; without it `kt cli` and `kt tui` run
the previous front ends. `kt self-update` is for installs the launcher manages: update a pip
install with pip.

### Remove KT, and come back

`kt self-uninstall` works for every way of installing KT. It lists what goes and what stays, asks once, and
ends with the one command that removes the program itself when pip, uv, pipx, a package manager or the
desktop app put it there.

| | `kt self-uninstall` | with `--purge` |
|---|---|---|
| The background server, and the start of server and workers at login | goes | goes |
| The commands KT made, their place on `PATH`, the runtime of the one-line install | goes | goes |
| What KT downloaded: Chromium, `cloudflared`, what `computer` uses | goes; KT fetches it again when it is needed | goes |
| Sessions, settings, keys, packages, the logins of the kept browser | stay in `~/.kohakuterrarium` | go |
| Desktops of creatures | stay | go |
| Copies of projects that [creatures that became two](become-two.md#what-becomes-of-its-copy) worked in | stay | go, with their branches; one with work that is nowhere else stays, and KT names it |
| Keys and logins in the keychain of the system | stay | go |

Install KT again, in the same way or another, and it goes on with what stayed. Switch the start at login on again
if you had it.

Run it before `pip uninstall`, `uv tool uninstall`, `apt remove` and the like: those remove the program alone. When
the program is gone already, install it again and run `kt self-uninstall`, or delete
`~/.kohakuterrarium/browser/program`, `~/.kohakuterrarium/computer` and
`~/.kohakuterrarium/remote-access/programs` yourself.

- `apt remove` and `dnf remove` also end the server and the workers in the background. Updates do not.
- On Windows the files go in the background once the command has ended, which may take a minute. You can install
  KT again at once.
- A KT that is open in a terminal goes on until you close it; the command names its process.
- pip leaves the libraries it installed for KT. In a virtual environment of its own, delete that folder.
- With another KT on the same computer, what both use stays.
- A service that `sudo kt service install` made is only named, with the command for an administrator.

## `kt` and `kt ui`

```sh
kt                                            # the launcher
kt ui @kt-biome/creatures/general             # start a creature (or a terrarium)
kt ui general --add critic --channel reviews  # an ad-hoc team
kt resume [query | --last]                    # a saved session
kt attach [session]                           # a session running in the KT server
```

The launcher lists, in one picker:

- **this project**: when the folder you are in belongs to a [project](sessions.md#projects), its running
  sessions and then its saved ones. The groups below have the rest.
- **running**: sessions in the background KT server; `enter` attaches to one, `→` offers to stop it.
- **recent**: saved sessions, found by their title or by what was said in them; `enter` goes on with one,
  `→` offers to rename, pin, archive or delete it. A deleted one can be brought back for 30 days
  under **Recently deleted**.
- each package's **creatures and terrariums**, to start.

With `kt ui`, `--inline`, `--hybrid` and `--fullscreen` pick the layout for one run; otherwise the
remembered one is used (change it with `/renderer` or in Settings). The other options
(`--llm`, `--session` / `--no-session`, `--log-level`, `--log-stderr`) match `kt run`.

### Sessions that outlive the terminal

```sh
kt ui --daemon @kt-biome/creatures/general
```

runs the session in the background KT server instead of in the terminal. `/exit` then leaves
it working; `kt attach` (or the launcher's running group) comes back to it from any
terminal, several at once, or from the web UI. `/stop` in an attached session stops it there;
it stays saved and can be resumed.

The background server is the one `kt serve` runs. When none is running, `--daemon` starts
it, and a server started that way stops by itself two minutes after its last session has
ended. A server older than your install (updated since it started) is restarted when it has
no sessions. Attached to a server on this machine, the Debug page's Logs view shows its log
too.

### A server somewhere else

```sh
kt attach --url https://kt.example.org
```

opens a session of a KT on another computer. If that KT asks for a host token or an account,
ktui asks you for it, and keeps the sign-in on this computer, with your API keys. To forget it:
`/logout` in ktui, or `kt attach --forget --url https://kt.example.org`. When the server does not
take it any more, ktui forgets it, says so and asks again.

The creature works on the computer of the server, so `@` completes the files there and a `!`
command runs there, in the folder of the creature; its line names that computer. An account that
may not run commands is told so. `/attach`, a pasted path and `alt+v` take files of the computer
you sit at; ktui sends them over with the message.

The page and other terminals may have the same session open. Each shows at once what the others
send, answer, stop and choose; the text you are still typing is yours alone.

When the line breaks, go on typing. A row above the input says that the connection is lost,
and how many of your messages the server does not have yet. Messages, answers to approvals,
clicks in widgets and channel posts wait and go out once, in their order, when the line is back; `ctrl+x` takes the
last waiting message back into the input. On leaving, ktui prints what never reached the server,
so that you can copy it.

### First run

`kt` alone opens ktui. With no model connected yet, it starts your first creature and lists
what it found on this computer (logins, keys, a local model server) and every other way to
connect. You can type already: your messages wait and go out once a model answers. Then it
asks whether creatures should ask before they change something. `/setup` opens the same list at
any time; `ctrl+k` and the name of a setting, or `/login`, change single providers.

In a source checkout, which carries no packages, it first asks whether to install
`@kt-biome`. With "n" you start with a plain creature of your own;
`kt install @kt-biome` adds the package later.

## `kt cli` and `kt tui`

- **`kt cli`** opens ktui inline, in your terminal's scrollback (or hybrid when you have
  chosen that layout; it does not open full screen).
- **`kt tui`** opens ktui full screen.

They take the same arguments as `kt ui`. The previous front ends, the rich prompt-toolkit CLI
and the Textual TUI, remain as **`legacy-cli`** and **`legacy-tui`** for one release, and
are what `kt cli` / `kt tui` run when kohakutui is not installed.

## Commands on PATH for other installs: `kt shims`

```bash
kt shims status      # where the commands are and whether they are on PATH
kt shims install     # kt / kt-ui / kt-cli / kt-tui / kt-link into ~/.local/bin
kt shims uninstall   # remove the ones it created
```

With pip in a virtual environment the commands live in that environment's `bin/`; `kt shims
install` links them into a user directory. It never edits your shell profile: when the
directory is not on PATH it prints the line to add. On Windows, prefer pipx, which manages
PATH for you.

### Installed as the desktop app

Turn on **Settings → Desktop → Terminal command**. The switch writes the
wrappers into a per-user directory and adds it to your PATH (the per-user registry value on
Windows, a marked block in `~/.zprofile` on macOS), without administrator rights; turn it
off to remove both. The wrappers run the app's bundled interpreter and release, so the
commands follow the app's updates. On Windows, uninstalling the app removes them, their
PATH entry and the workers it starts at login; commands of a one-line install stay as
they are. `kt shims install` / `uninstall` do the same without
touching PATH; `kt shims install --add-to-path` adds it.

`kt doctor` reports your shim status alongside its other checks.

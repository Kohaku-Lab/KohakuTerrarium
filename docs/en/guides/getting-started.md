---
title: Getting started
summary: Install KohakuTerrarium, install the kt-biome showcase pack, and run a working agent in a few minutes.
tags:
  - guides
  - install
  - getting-started
---

# Getting Started

For readers who have never run KohakuTerrarium before and want a working agent on their machine in a few minutes.

KohakuTerrarium ships a core framework plus an install path for reusable creature/plugin packs. The official pack, `kt-biome`, gives you a ready-to-use software engineer, a researcher, a general assistant, and three teams. You don't have to write anything to try it.

Concept primer: [what is a creature](../concepts/foundations/what-is-an-agent.md), [why this framework](../concepts/foundations/why-kohakuterrarium.md).

## 1. Install

### With one line (recommended)

One line, for your user only, no administrator rights and no Python of your own needed (it downloads about 150 MB and uses about 600 MB on disk):

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

At the end it opens `kt setup`, which adds a provider for the models and starts your first session. Later `kt` opens KT in the terminal; `kt serve start` starts it for the browser and prints the address. If `kt` is not found afterwards, open a new terminal. Update with `kt self-update`, remove with `kt self-uninstall`; details in [Terminal commands](terminal-commands.md).

Builds exist for Linux x64 / arm64 (glibc 2.28 or newer: Debian 10, Ubuntu 20.04, RHEL 8 or later; not Alpine), macOS on Apple silicon, and Windows x64. On anything else, use pip.

### With a package manager

From KT 3.0 on, apt, dnf, Homebrew and winget (as soon as Microsoft has accepted the packages) work too:
[Package managers](package-managers.md).
Behind a proxy or on a company network: [Company and school networks](company-networks.md).
Where downloads are slow or do not arrive, as in mainland China: [Downloads that do not arrive](downloads.md).

### With pip (to use KT from your own Python code)

Using KohakuTerrarium as a Python library, or already managing your own environment? Install it with pip into a virtual environment (only Python 3.12 and newer is tested; with 3.15, take 3.15.2 or newer: the versions before it can fail while KT starts; current Linux distributions refuse `pip install` outside one):

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# optional extras: pip install "kohakuterrarium[full]"; the terminal front end that kt opens: "kohakuterrarium[ktui]"
```

This gives you the `kt` command. Verify:

```bash
kt --version
```

### From source (for development)

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

If you want `kt web` or `kt app` to serve the frontend, build it once:

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

Without the build step neither of them starts.

## 2. Set up

```bash
kt setup
```

It lists what it finds on your computer (a ChatGPT login of the Codex CLI, a Grok login, a key in an environment variable, a model server that is running, such as Ollama, LM Studio, vLLM, llama.cpp or Rapid-MLX, a signed-in Claude Code or Google Antigravity), then the subscriptions you can use (ChatGPT, Claude Code, Google Antigravity, Grok), then OpenRouter, pasting a key, or the address of your own model server or of another provider, with its key and its kind of API where it needs them. It reads a login of another program only when you choose that login or one of its models; `kt setup --forget` takes that back. A chosen login of the Codex CLI stays in the CLI's own file, where KT keeps it fresh for both. Then it sends one short request to see whether the model really answers, and saves everything only when it does. After that you say whether creatures ask before they change something, choose ready-made creatures or your own, and the first session opens.

Without an account, choose the demo at the end of the list: five short lessons in a practice folder, with answers that were written beforehand. The same lessons with your own model: Settings → **Learn KT**, or `kt setup --tutorial`. The practice session ends by itself when you start a session of your own after the lessons; it stays in History.

The web dashboard, the desktop app and the terminal interface first ask what you want: a creature that works with you, or a [Gems](gems.md) that looks after things by itself. What that way needs is asked on the way: a model when there is none, and for a creature also the two questions above. What KT installs on the way, such as Claude Code or `kt-biome`, goes on when you leave the page, load it again or do something else meanwhile; one line on the start page says what is still loading or left. Once a model is connected the ordinary start page is there, with the ways to begin as an offer that you can close. It goes for good then, and with your first session. Ready-made creatures and your own open the window for a new session, where you choose the folder; for a first try it has a practice folder. **Show me step by step** there, or **Add a provider** in Settings → **Providers**, leads through one way at a time: a ChatGPT subscription, Claude Code or Google Antigravity from its installation on, an OpenRouter key, or another provider. To change the answers later: the model in Settings → **Providers**, asking first in Settings → **Behaviour**. On a server with accounts only an administrator sets up; the others are told that the host is not ready yet.

The packages KT recommends are offered beside this, with a model or without: `kt-biome` with its ready-made creatures and
teams (the apps bring it along), and `kt-claude-code` or `kt-agy` when Claude Code or Google Antigravity is on the
computer. One press installs `kt-biome`; a program is installed where you [connect it](connect-agents.md). Later the Lab page and one line in the terminal interface name those that are still
missing, until you have them or press **No, thanks**; in the terminal that is in `/setup`. The Library shows them first.

The Android app asks one thing before all this: **Connect to my computer**, where KT runs on the computer and the phone
is its screen, or **Run on this phone**, where KT and its creatures run in the app. Both can stay side by side; see
[The Android app](use-from-outside.md#the-android-app). On a phone that runs KT by itself, Claude Code and Antigravity can
be [installed on the phone](connect-agents.md#in-the-android-app-without-a-computer). Grok runs on a computer: **Connect to KT on a
computer** opens the way to it.

The pages explain themselves when you first need them. Studio asks whether it shall lead you through raising your
first creature, or whether you look around yourself. The first time you open a session with its graph, a
second creature's channels, a canvas, the Library, or the settings for other machines, use from outside and
computer use, a frame shows where to press, three to five steps, and you do the real thing. **Skip**, `Esc` or doing
something else ends it, and it does not come back by itself, on no device of yours. The light bulb of the page shows
it again; all of them are in Settings → **Learn KT**. Whoever already has sessions sees only the light bulb.

An empty chat names the folder its creature works in, below "What should … work on?". Until your first message you can choose another there; creatures beside it that have not worked yet go along. Later, the session's settings change the folder of one creature under Workspace.

The next two sections do the same by hand.

## 3. Install the default creature pack

`kt-biome` contains the creatures `general`, `swe` and `researcher`, and the teams (terrariums) `swe_team`, `deep_research` and `adaptive_team`.

```bash
kt install @kt-biome
kt list
```

Installed packages live at `~/.kohakuterrarium/packages/<name>/` and are referenced with the `@<package>/path` syntax.

## 4. Authenticate a model provider

Pick one:

**Codex (ChatGPT subscription, no API key)**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

The sign-in page of ChatGPT opens in your browser and comes back to KT by itself; the login lands in `~/.kohakuterrarium/codex-auth.json`. Over SSH or on a machine without a desktop you get an address and a code instead, to enter on any device; `kt login codex --device-auth` asks for that directly.

**OpenAI-compatible provider (API key)**
```bash
kt config key set openai          # prompts for key
kt config llm add                 # asks for the model and its name
kt model default <name>
```

**Other providers**: `anthropic`, `openrouter`, `gemini`, `kimi-code`,
`glm-coding`, etc. are built-in backends. See `kt config provider list` and
[Configuration](configuration.md) for details.

## 5. Run a creature

```bash
kt ui @kt-biome/creatures/swe
```

You land in the [terminal interface](ktui.md) with the SWE creature. Type a request; it uses shell, file, and editing tools in the current working directory. Press Esc twice to stop a running turn. When nothing runs, press Ctrl+C twice or type `/exit` to leave; ktui then prints the command that resumes the session. `F1` lists the keys. Plain `kt` opens the same interface with the creature you chose during setup.

Without a terminal, [for a script or CI](scripts.md), give the creature one task. The reply goes to stdout:

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

Override the model for one run:

```bash
kt ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. Resume

Sessions auto-save to `~/.kohakuterrarium/sessions/*.kohakutr` (unless you pass `--no-session`). Restart any past session:

```bash
kt resume --last                # most recent
kt resume                       # interactive picker
kt resume "Shopping list"       # by title or file name
```

The agent rebuilds from the saved config, replays conversation, re-registers resumable triggers, and restores the memory and channel history. See [Sessions](sessions.md) for the full persistence model.

## 7. Search session history (hint)

Because sessions are stored operationally, you can search them like a small local knowledge base:

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

Full walk-through: [History search](history-search.md).

## 8. Open the web UI or desktop app

```bash
kt web           # local web server at http://127.0.0.1:8001
kt app           # a window of its own; with pip: pip install "kohakuterrarium[desktop]"
```

For a daemon that outlives your terminal:

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

See [Serving](serving.md) for when each surface is appropriate.

## Troubleshooting

- **KT says that parts of it are missing or do not fit together.** An update broke off, or another package changed a library of KT. Run the command it names; sessions and settings stay. `kt doctor` lists everything that is wrong.
- **`kt` is not found, or says that its Python is not there, after its folder was moved or an update broke off.** Nothing of KT runs then, so install it again the way you did, for example `<folder>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium` (on Windows `<folder>\Scripts\python.exe`).
- **An update changed nothing: `kt --version` still shows the old version.** Another KT comes first on `PATH`, such as the one of the app before the one of pip. `kt --version` lists them all and the command that removes each.
- **`kt login codex` doesn't open a browser.** Open the address the CLI prints in a browser on the same computer, or use `kt login codex --device-auth` and enter the code on any device. The browser comes back to port 1455 or 1457 of this computer; when both are taken, KT goes on with a code by itself.
- **`kt web` says that `web_dist` was not found.** The page isn't built. Run `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`. PyPI installs ship the built assets already.
- **`Permission denied` writing to `~/.kohakuterrarium/`.** The framework creates that directory on first run. If it already exists but is owned by another user (common after `sudo pip install`), fix ownership: `chown -R $USER ~/.kohakuterrarium`.
- **`kt run` says "no model set".** No model is connected. Run `kt setup`, or `kt model default <name>`, or pass `--llm <name>`.
- **The creature says it has no usable model, or that you are not signed in to Codex.** Set up the key or run `kt login codex`, then send the message again: a session that is already open picks it up and keeps the conversation.
- **Claude Code or Antigravity needs you to sign in.** KT has no sign-in for them. Run the command that the message names (`claude auth login`, `agy acp --login`) in a terminal on the computer where the creature works, then go on in the chat. In the app on a phone: Settings → **Claude Code, Codex, agy …** → **Work in a team**, open its row and press **Sign in**.
- **The limit of your plan is used up.** When it returns within 6 hours, the creature waits and goes on by itself. Otherwise the message says when; until then choose another model.
- **You are not sure the model works.** `kt doctor` checks that credentials are there; `kt doctor --ping` makes one real request with them.
- **`kt app` says that it needs pywebview.** Run the command it names. On Linux the window also needs a [webview of the system](desktop-app.md#kt-app-on-linux) and `kt app` opens the browser without one. `kt web` works without either.

## See also

- [Creatures](creatures.md) for how to inherit from or customize the OOTB agents.
- [Sessions](sessions.md) for resume semantics and compaction.
- [Serving](serving.md) to decide between `kt web`, `kt app`, and `kt serve`.
- [Reference / CLI](../reference/cli.md) for every command and flag.

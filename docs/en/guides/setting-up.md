---
title: Install and set up, every way
summary: "Every way to install KohakuTerrarium, what the first setup asks and finds, the lessons, and what to do when KT does not start."
tags:
  - guides
  - install
  - setup
---

# Install and set up, every way

The short way is in [Getting started](getting-started.md). Here are the others, and what to do when something does not work.

## Which one

| You want | Take |
|---|---|
| A window, icons, automatic updates | The desktop app from the [download page](https://terrarium.kohaku-lab.org/download). [Desktop app](desktop-app.md) |
| The terminal and the page in your browser | [One line](terminal-commands.md#install-with-one-line) |
| Updates together with your system | apt, dnf, Homebrew, winget. [Package managers](package-managers.md) |
| To use KT from your own Python code | [pip](#with-pip) |
| KT on a server | [Serving](serving.md), [Docker](deployment-docker.md) |
| KT on the phone itself | [The Android app](use-from-outside.md#the-android-app) |

The one line needs no administrator and no Python. It loads about 150 MB and takes about 600 MB on the disk. Builds exist for Linux x64 and arm64
(glibc 2.28 or newer: Debian 10, Ubuntu 20.04, RHEL 8 or later), macOS on Apple silicon, and Windows x64. On anything else, Alpine included, use pip.

Behind a proxy or on a company network: [Company and school networks](company-networks.md). Where downloads are slow or do not
arrive, as in mainland China: [Downloads that do not arrive](downloads.md).

## With pip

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

## From source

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

## What `kt setup` finds and asks

First it lists what it finds on your computer:

- a ChatGPT login of the Codex CLI, a Grok login, a signed-in Claude Code or Google Antigravity,
- a key in an environment variable,
- a model server that is running, such as Ollama, LM Studio, vLLM, llama.cpp or Rapid-MLX.

Then come the subscriptions you can use (ChatGPT, Claude Code, Google Antigravity, Grok), OpenRouter, pasting a key, and the address of
your own model server or of another provider.

It sends one short request to see whether the model really answers, and saves everything when it does. After that you say whether creatures ask before they
change something, choose ready-made creatures or your own, and the first session opens.

A login of another program is read only when you choose it or one of its models; `kt setup --forget` takes that back. A chosen login of the Codex CLI stays in
the CLI's own file, where KT keeps it fresh for both.

The packages KT recommends are offered beside this: `kt-biome` with its ready-made creatures and teams (the apps bring it along), and `kt-claude-code` or
`kt-agy` when Claude Code or Google Antigravity is on the computer. Later the Lab page and one line in the terminal interface name those that are
still missing, until you have them or press **No, thanks**. By hand: `kt install @kt-biome`, then `kt list`.

## The first start in the page

The web page, the desktop app and the terminal interface first ask what you want: a creature that works with you, or a
[Gems](gems.md) that looks after things by itself. What that way needs is asked on the way: a model when there is none, and for a creature whether it asks
before it changes something. What KT installs meanwhile goes on when you leave the page. Once a model is connected, the ordinary
start page is there, with the ways to begin as an offer that you can close.

**Show me step by step** leads through one way at a time: a ChatGPT subscription, Claude Code or Google Antigravity from its installation on, an OpenRouter
key, or another provider. On a server with accounts only an administrator sets up; the others are told that the host is not ready yet.

On a phone that runs KT by itself, Claude Code and Antigravity can be
[installed on the phone](connect-agents.md#in-the-android-app-without-a-computer). Grok runs on a computer: **Connect to KT on a computer** opens the way to it.

To change the answers later:

| Answer | Where |
|---|---|
| The provider | Settings → **Providers** |
| The default model | Settings → **Models** |
| Whether creatures ask first | Settings → **Behaviour** |

## The lessons and the demo

Without an account, choose the demo at the end of the list: five short lessons in a practice folder, with answers that were written beforehand. The same lessons with your own model: Settings → **Learn KT**, or `kt setup --tutorial`. The practice session ends by itself when you start a session of your own after the lessons; it stays in History.

The pages explain themselves when you first need them. Studio asks whether it shall lead you through raising your
first creature, or whether you look around yourself. The first time you open a session with its graph, a
second creature's channels, a canvas, the Library, or the settings for other machines, use from outside and
computer use, a frame shows where to press, three to five steps, and you do the real thing. **Skip**, `Esc` or doing
something else ends it, and it does not come back by itself, on no device of yours. The light bulb of the page shows
it again; all of them are in Settings → **Learn KT**. Whoever already has sessions sees only the light bulb.

## When something does not work

With Claude Code, Codex or Antigravity on the computer, let it look: [`kt triage`](../reference/cli.md#kt-triage) starts it with all it needs to know about your KT. It works when KT itself does not start.

- **KT says that parts of it are missing or do not fit together.** An update broke off, or another package changed a library of KT. Run the command it names; sessions and settings stay. `kt doctor` lists everything that is wrong.
- **`kt` is not found, or says that its Python is not there, after its folder was moved or an update broke off.** Nothing of KT runs then, so install it again the way you did, for example `<folder>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium` (on Windows `<folder>\Scripts\python.exe`).
- **An update changed nothing: `kt --version` still shows the old version.** Another KT comes first on `PATH`, such as the one of the app before the one of pip. `kt --version` lists them all and the command that removes each.
- **You installed KT with the one line, and `kt` still starts an older one.** The older one, often from pip in conda, comes first on `PATH`. `~/.local/bin/kt shims check` names it and the command that removes it (Windows: `& "$env:LOCALAPPDATA\KohakuTerrarium\bin\kt.cmd" shims check`).
- **`kt login codex` doesn't open a browser.** Open the address the CLI prints in a browser on the same computer, or use `kt login codex --device-auth` and enter the code on any device. The browser comes back to port 1455 or 1457 of this computer; when both are taken, KT goes on with a code by itself.
- **`kt web` says that `web_dist` was not found.** The page isn't built. Run `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`. PyPI installs ship the built assets already.
- **`Permission denied` writing to `~/.kohakuterrarium/`.** The framework creates that directory on first run. If it already exists but is owned by another user (common after `sudo pip install`), fix ownership: `chown -R $USER ~/.kohakuterrarium`.
- **`kt run` says "no model set".** No model is connected. Run `kt setup`, or `kt model default <name>`, or pass `--llm <name>`.
- **The creature says it has no usable model, or that you are not signed in to Codex.** Set up the key or run `kt login codex`, then send the message again: a session that is already open picks it up and keeps the conversation.
- **Claude Code or Antigravity needs you to sign in.** KT has no sign-in for them. Run the command that the message names (`claude auth login`, `agy login`) in a terminal on the computer where the creature works, then go on in the chat. An agy older than 1.5.28 has `agy acp --login` instead. In the app on a phone: Settings → **Claude Code, Codex, agy …** → **Work in a team**, open its row and press **Sign in**.
- **The limit of your plan is used up.** When it returns within 6 hours, the creature waits and goes on by itself. Otherwise the message says when; until then choose another model.
- **You are not sure the model works.** `kt doctor` checks that credentials are there; `kt doctor --ping` makes one real request with them.
- **`kt app` says that it needs pywebview.** Run the command it names. On Linux the window also needs a [webview of the system](desktop-app.md#kt-app-on-linux) and `kt app` opens the browser without one. `kt web` works without either.

## See also

- [Models and keys](models-and-keys.md)
- [Updates of the app](app-update.md)
- [Reference / CLI](../reference/cli.md): every command and flag.

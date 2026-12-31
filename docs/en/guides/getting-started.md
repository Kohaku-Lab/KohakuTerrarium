---
title: Getting started
summary: Install KohakuTerrarium, connect a model, and give a creature its first task.
tags:
  - guides
  - install
  - getting-started
---

# Getting started

Three steps: install, connect a model, say what you want done.

## 1. Install

**The app, with a window.** Take it from the [download page](https://terrarium.kohaku-lab.org/download): Windows, macOS on Apple silicon, Linux.

**The terminal, and the page in your browser.** One line, for your user only:

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

apt, dnf, Homebrew, winget, pip, Docker, Android: [Install and set up, every way](setting-up.md).

## 2. Connect a model

The app asks for it at its first start, and the one line opens `kt setup` at the end. Both list what is on your computer already and what
you can use:

- **A subscription you have**: ChatGPT, Claude Code, Google Antigravity, Grok.
- **A key**: paste it, and KT knows whose it is.
- **A model on your own computer**: Ollama, LM Studio, vLLM, llama.cpp and others.
- **Nothing yet**: the demo has five short lessons with answers written beforehand.

Then choose whether creatures ask before they run a command or change a file.

<img class="when-light" src="../pictures/start-found-light.webp#gh-light-mode-only" alt="The first start: what KT found on the computer, to choose a model from" width="400">
<img class="when-dark" src="../pictures/start-found-dark.webp#gh-dark-mode-only" alt="The first start: what KT found on the computer, to choose a model from" width="400">

More about each: [Models and keys](models-and-keys.md).

## 3. Say what you want done

**In the page or the app:** **New session** at the top left. Choose the folder it shall work in and a creature, for example **general**, then
write:

> Look through this folder and tell me what is in it, and what is out of date.

<img class="when-light" src="../pictures/chat-window-light.webp#gh-light-mode-only" alt="A session: the list at the left, the conversation in the middle" width="800">
<img class="when-dark" src="../pictures/chat-window-dark.webp#gh-dark-mode-only" alt="A session: the list at the left, the conversation in the middle" width="800">

**In the terminal:** go to the folder and type `kt`. It opens [the terminal interface](ktui.md) with the creature you chose at setup. `F1` lists the
keys, `Esc` twice stops a turn, `/exit` leaves.

What you see:

- **Each thing it does is a line**, such as a file it reads or a command it runs. A click opens it.
- **It asks before it changes something**, if you chose that. **Allow once** lets it.
- **The files it changed** are counted in one line under the answer: press it to see them, or **Undo this turn**.
- **You can write while it works.** It reads that at its next step.

The session is saved. It is in **History**, and `kt resume` lists it.

`kt serve start` starts KT for the browser, also when you installed the terminal only; it prints the address.

## Where to go now

| You want to | Read |
|---|---|
| Find your way in the page | [The page of KT](interface.md), [A conversation](conversation.md) |
| Have several creatures work together | [Terrariums](terrariums.md), [The graph](graph.md) |
| Make a creature of your own | [Studio](raising-creatures.md) |
| Have something looked after while you are away | [Gems](gems.md) |
| Use it from your phone | [Use from outside](use-from-outside.md) |
| Give one task from a script | [Scripts and CI](scripts.md) |
| See everything there is | [What is in KT](../whats-in-kt.md) |
| It does not start | [When something does not work](setting-up.md#when-something-does-not-work) |

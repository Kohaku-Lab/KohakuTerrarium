---
title: The terminal in the page
summary: A real shell in the folder of a creature, beside the chat, on the computer, server or container where the creature works.
tags:
  - guides
  - interface
  - terminal
---

# The terminal in the page

A shell of your own beside the chat, in the folder the creature works in: run the tests it wrote, look at `git log`, start the server it built.

<img class="when-light" src="../pictures/terminal-light.webp#gh-light-mode-only" alt="The chat of a team at the left, a terminal in the folder of the creature Lead at the right" width="800">
<img class="when-dark" src="../pictures/terminal-dark.webp#gh-dark-mode-only" alt="The chat of a team at the left, a terminal in the folder of the creature Lead at the right" width="800">

## Open it

`···` in the [dock](conversation.md#the-dock) → **Terminal**, or `Ctrl+K` and *terminal*. In a team, the menu at its top chooses whose folder it is.

It is the shell of your account; on Windows, PowerShell. Colours, wide characters, links and full-screen programs such as `vim` or `htop` work.

## Where it runs

Where the creature works: on this computer, on another [machine](laboratory.md), on a [server over SSH or in a container](work-elsewhere.md). KT
opens the shell there, in that folder.

It is yours alone. A creature does not see what you type there; paste what it should know into the chat, or name the file with `@`.

## Keys

- While the terminal has the focus it gets the keys, `Ctrl` with a digit too. Press `Ctrl+Alt` and let go to give them back to the page.
- On a phone or tablet, `Esc`, `Tab`, `Ctrl+C` and the arrows stand as buttons below it.
- **Connect** starts a new shell when the old one has ended.

An account that is [limited to certain folders](authentication.md) has no terminal.

## See also

- [Terminal interface](ktui.md): KT itself in a terminal.
- [The workspace](workspace.md)

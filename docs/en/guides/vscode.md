---
title: VS Code
summary: Work with your creatures beside your code. The extension installs and starts KT, shows its page in VS Code, tells creatures what you look at, and marks what they changed.
tags:
  - guides
  - vscode
  - editor
---

# VS Code

The extension **KohakuTerrarium** shows the KT of your computer inside VS Code, in the side bar or
in an editor tab, and joins it with the editor. It is in the Visual Studio Marketplace and at
Open VSX.

## Start

Press the KohakuTerrarium icon in the activity bar.

- **KT is installed**: it is started if none runs, and the page opens.
- **KT is not installed**: the view offers **Install KohakuTerrarium**. The line under the text is what
  the button runs in a terminal, the same as in
  [Install with one line](terminal-commands.md#install-with-one-line). The page opens when it is done.
- **KT does not start**: the view shows what `kt` said, with **Try Again** and **Open the Log**.

A KT that VS Code started keeps running after VS Code is closed, and your creatures with it.
`kt serve stop` ends it.

When the [desktop app](desktop-app.md) is open and no other KT runs, the view shows the KT of the app,
with the same sessions. It ends when you quit the app; the view then offers **Start one here**. While
the app only starts again, the view waits for it and goes on by itself. A KT that VS Code started stays
the one of the view when you open the app later. A session is open in one of the two at a time; the
other says which one has it.

In a folder you do not trust, VS Code turns the extension off.

## In the editor

| To do | How |
|---|---|
| Say what you look at | Nothing to do: a message names the open file and the marked lines, once, and again when they changed. The cross beside **Looking at** leaves it out |
| Ask about lines | Mark them, then **KohakuTerrarium** in the context menu: **Ask About This**, **Fix This**, **Explain This** |
| Fix a reported problem | The quick fixes of the problem: **KohakuTerrarium: fix this problem** |
| See what a creature changed | The lines are marked, with **Undo** and **What stood here** above them |
| Open a file from the chat | Press its name |
| Open KT in a tab | The first button above the view |

A new session starts in the folder that is open in VS Code.

## What waits for you

**KT** in the status bar shows how many creatures work, and turns yellow with a question mark and a number when one waits
for your answer. The icon of the view carries the same number. Press the status bar to go to what
waits first.

When the view is hidden or VS Code is in the background, a message with **Show** tells you as well.
**Settings → Notifications** in the page says which events do that and turns it off.

## SSH, WSL and containers

In a remote window the extension runs on the remote computer, where your files are, and KT has to
run there too. The view names that computer; installing and starting work the same way.

When only a KT somewhere else answers, for example the one of Windows in a WSL window, a line at the top
says so. You can use it, but its files do not open in the editor. **Start one here** starts one
beside your files.

## Settings

| Setting of VS Code | What it does |
|---|---|
| `kohakuterrarium.startAutomatically` | Start KT when the view opens and none is running. On by default |
| `kohakuterrarium.command` | Full path of `kt`, for example of one in a virtual environment. Empty: the one on `PATH`, or where the one-line install puts it |

KT is looked for on the ports 8001 to 8050, where `kt serve start` wrote its address, and in the desktop
app. For another one use the command **KohakuTerrarium: Set the Address of KohakuTerrarium**, and
**Find KohakuTerrarium by Itself** to go back. With a [host token or accounts](authentication.md) the
page asks for the login once and keeps it in the secret storage of VS Code.

## Versions

The page is part of the extension and works with every KT of the same main version. When one of the two
is too old for something, a line at the top says which one to update; the rest goes on.

## Not inside VS Code

Interfaces that [packages](ui-extensions.md) bring to KT are not run here. Their pages have a button that
opens them in the browser.

## See also

- [Terminal commands](terminal-commands.md): the one-line install and how to remove it.
- [Asking before changes](asking-before-changes.md): whether creatures ask before they change a file.
- [Serving](serving.md): `kt serve start`, `status`, `logs` and `stop`.

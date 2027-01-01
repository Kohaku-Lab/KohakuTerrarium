---
title: Find your way around
summary: "The page of KT, part by part: the list at the left, Lab, tabs side by side, the search with Ctrl+K, and the six pages of a session."
tags:
  - guides
  - interface
  - tabs
---

# Find your way around

KT has one page. The browser shows it (`kt web`, `kt serve start`), the [desktop app](desktop-app.md) is a window around it, and
[VS Code](vscode.md) has it in the side bar. This guide names its parts; each has a guide of its own.

<img class="when-light" src="../pictures/chat-window-light.webp#gh-light-mode-only" alt="The page with a session open. Left: projects and sessions. Middle: the creatures of a team and the conversation. Right: a page they made" width="800">
<img class="when-dark" src="../pictures/chat-window-dark.webp#gh-dark-mode-only" alt="The page with a session open. Left: projects and sessions. Middle: the creatures of a team and the conversation. Right: a page they made" width="800">

| Part | What it is for | Guide |
|---|---|---|
| The list at the left | Projects, sessions, what waits for you | [below](#the-list-at-the-left) |
| Lab | Everything that runs now | [below](#lab) |
| Tabs | Several pages at once, also side by side | [below](#tabs) |
| Ctrl+K | Search KT, run commands | [below](#search-and-commands-ctrlk) |
| **Chat** of a session | Talk with a creature, see what it does | [A conversation](conversation.md), [Channel rooms](channel-rooms.md) |
| **Graph** | The team as a drawing you change | [The graph](graph.md) |
| **Status**, **Debug** | Numbers, logs, the prompt | [Inspector and saved sessions](inspector.md#status) |
| **Workspace** | Files, editor and chat | [The workspace](workspace.md) |
| Terminal | A shell in the creature's folder | [The terminal in the page](terminal-in-the-page.md) |
| Inspector, **History** | The record of a session | [Inspector and saved sessions](inspector.md) |
| **For you to decide** | Questions and finished work | [What waits for you](proposals.md) |
| **Pearls** | Pages, documents and pictures creatures made | [Canvas and pearls](canvas.md) |
| **Studio** | Make and change creatures | [Studio](raising-creatures.md) |
| **Settings** | Models, look, devices, everything else | [Settings](settings.md) |

On a phone and a tablet the same parts are laid out for a finger: [KT on a phone or tablet](phone-and-tablet.md).

## The list at the left

From top to bottom:

- **Terrarium** and **Studio**: working with creatures, and making them.
- **New session**: [choose a creature or a team](conversation.md#start-one), a folder, a machine.
- **For you to decide**, while a creature in any session waits for an answer, with the number.
- **Gems**: one line for each [Gems](gems.md), with what it does now or when it wakes next. Below it stand the
  [outside agents](symbionts.md) that manage KT.
- **Lab**, **History**, **Pearls**, **Library**.
- Your sessions in two views:
  - **Projects** sorts them by the folder they work in. A project opens to its sessions, running and saved.
  - **Running** has those that run, with a mark for working, waiting for you, finished and failed.
- **Settings**, the server the page works with, the theme, the language.

Things you can do there:

- **Drag** a project to another place, or a session into another project: its creatures then work in that folder.
- **Right-click a running session**: open its chat or its [inspector](inspector.md), open it in a window of its own, pin it, archive it
  once it has ended, **Make a creature of this**, **Save this team…**, end it.
- **The menu of a project** (`···`): a new session there, pin, rename, archive, its [MCP servers](mcp.md).
- **The plus beside Projects** adds a folder that has no session yet.
- The button at the top folds the list to a strip of icons; its edge is dragged to a width.

More about projects: [Sessions](sessions.md#projects).

## Lab

The first page. Each running session is a tile with its name, how many creatures it has, what was said last, and a small live
drawing of its graph.

<img class="when-light" src="../pictures/lab-light.webp#gh-light-mode-only" alt="Lab with three running sessions. The first tile shows a team of six creatures and two channels" width="800">
<img class="when-dark" src="../pictures/lab-dark.webp#gh-dark-mode-only" alt="Lab with three running sessions. The first tile shows a team of six creatures and two channels" width="800">

- **Chat** on a tile opens the session. The menu (`···`) has **Look inside**, which shows its graph large and the others as a strip.
- **Previews** turns the drawings on and off, **Graph** shows the graph of all running sessions together.
- **Recent**, at the right, has the latest saved sessions. One opens to its last exchange, with **Resume**.
- The line at the bottom says what was used since your last visit, in tokens and money; a click lists it by session.
- The size on the disk leads to **Stats**: calls of the last five minutes, latency, tokens and money by model, disk by
  kind, and the state of each provider.
- Machines that are away stand there with their sessions.

With nothing running, Lab offers what you used last, the packages KT recommends and the tutorial.

## Tabs

Every page opens as a tab: sessions, inspectors, saved sessions, settings, a Gems, a pearl. The menu of a tab (right button)
closes the others or those on one side, reloads it, and opens a session in a window of its own.

**Side by side.** Drag a tab to an edge of the page: a tint shows where it will go, and the page is split. Do it again in either
half. Each part has its own tabs, so a session can stand beside another one, beside Lab or beside the settings.

<img class="when-light" src="../pictures/split-light.webp#gh-light-mode-only" alt="Lab at the left and the inspector of a session at the right, each part with its own tabs" width="800">
<img class="when-dark" src="../pictures/split-dark.webp#gh-dark-mode-only" alt="Lab at the left and the inspector of a session at the right, each part with its own tabs" width="800">

- Drag a tab into the middle of another part, or onto its strip, to move it there.
- Drag the line between two parts to share the room out.
- A part without tabs closes, and its neighbour takes the room.
- The arrangement stays in this browser.

| Key | Does |
|---|---|
| `Ctrl+\` | Split to the right |
| `Ctrl+Alt+\` | Split downwards |
| `Ctrl+Tab`, `Ctrl+Shift+Tab` | Next part, previous part |
| `Ctrl+1` … `Ctrl+9` | Go to that part; in a session, to that page |
| `Ctrl+Shift+W` | Close this part |

They work while you are not writing in a text box.

In the desktop app and the installed web app `Ctrl+W` (`Cmd+W` on a Mac) closes the tab in front, also
while you write. The Lab stays, and in a terminal `Ctrl+W` goes to the terminal. In a browser the key
belongs to the browser.

**Windows.** In the desktop app a tab is also dragged out of the window, and back in. See
[Session windows](desktop-app.md#session-windows).

**Back and Forward** of the browser lead through the pages in the order you opened them.

## Search and commands (Ctrl+K)

`Ctrl+K` (`Cmd+K` on a Mac), or the magnifier, opens one field for all of KT.

<img class="when-light" src="../pictures/find-light.webp#gh-light-mode-only" alt="The search with the word board: two sessions and a pearl are found" width="700">
<img class="when-dark" src="../pictures/find-dark.webp#gh-dark-mode-only" alt="The search with the word board: two sessions and a pearl are found" width="700">

- **Sessions**, running and saved, by title and by what was said in them. The last line opens [History](inspector.md#history) with everything found.
- **Pearls** by title, **Gems** and their chat apps.
- **Settings** and pages, also by other words for the same.
- **Commands**: a new session, the pages and tools of the open session, those of extensions.

With nothing typed it shows your latest sessions, the Gems and the pages. A first sign keeps to one kind: `>` commands,
`#` sessions, `@` Gems, `/` settings and pages.

## The six pages of a session

| Key | Page | What it holds |
|---|---|---|
| Ctrl+1 | **Chat** | The [conversation](conversation.md), the list of creatures and channels |
| Ctrl+2 | **Graph** | [Creatures, channels and wires](graph.md), live |
| Ctrl+3 | **Status** | [Numbers](inspector.md#status): context, tokens, money, drives, jobs, compactions |
| Ctrl+4 | **Workspace** | [Files, the editor, and the chat](workspace.md) |
| Ctrl+5 | **Debug** | [Events, logs, the system prompt, tool calls](inspector.md#debug) |
| Ctrl+6 | **Settings** | [Models, tools, folder, times, cost](conversation.md#settings-of-the-session) of this session |

The name at the left of the row is changed with a click. When a creature waits for you while another page is open, the row says who.
The square at the right ends the session; it stays in **History**.

## Bars over the page

When something concerns the whole KT, a bar stands above every page and says what to do: KT does not answer, the disk is full, the
process of the creatures stopped or hangs (**Restart**), another version was installed (**Reload**, which names what you have not saved).

## A page explains itself

The first time you open Studio, a graph, a team's channels, a canvas, the Library, or the settings for other machines, use from
outside and computer use, a frame shows where to press, three to five steps, and you do the real thing. `Esc` ends it. The light bulb of
the page shows it again; all of them are in Settings → **Learn KT**.

## Addresses of places

An address leads to a place of the page. Bookmark one, or send it to yourself:

| Address | Opens |
|---|---|
| `/?open=settings/models` | A section of the settings |
| `/?open=session/ID` | A session |
| `/?open=studio` | Studio |
| `/?open=guide/cost` | A page of this documentation |

## See also

- [Keys and screen reader](keyboard.md)
- [What is in KT](../whats-in-kt.md): everything, one line each.
- [Serving](serving.md): opening the page with `kt web`, `kt app` and `kt serve`.
- [UI extensions](ui-extensions.md): tabs, panels and commands of your own.

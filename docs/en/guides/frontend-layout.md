---
title: Frontend layout
summary: How the Vue 3 dashboard is organised, where to extend it, and how events flow from backend to UI.
tags:
  - guides
  - frontend
  - ui
---

# Frontend layout

For readers using or customising the web dashboard served by `kt web` / `kt app` / `kt serve`.

The dashboard is a list of sessions on the left and tabs beside it. A session is one tab with its own
six pages; the chat is the first of them, and tools open beside it when you need them.

See also: [Serving](serving.md) for how to open the dashboard.

## A session

| Key | Page | What it holds |
|-----|------|---------------|
| Ctrl+1 | Chat | the conversation, the list of creatures and channels, the dock |
| Ctrl+2 | Graph | creatures, channels and wires, live |
| Ctrl+3 | Status | creatures, channels, drives, jobs, token use, context, compactions |
| Ctrl+4 | Workspace | files, the editor, and the chat |
| Ctrl+5 | Debug | server log, trace, system prompt with its changes, events |
| Ctrl+6 | Settings | models, plugins, modules, triggers, extensions, environment, cost |

When tabs are split into groups and no session has the focus, a digit that matches a group focuses that
group instead. See [Splitting tabs](split-tabs.md).

### The dock

The dock in the chat opens a small floating widget: drives, jobs, canvas, usage, agents, channels,
memory, plugins, search, and the panels of extensions. The pin moves a widget to the side view.

### The side view

One view beside the chat at a time: canvas, a file, a sub-agent's run, a second look at a conversation,
a drive, the terminal, the graph, or a pinned widget. Drag its edge to change the width.

The terminal is a PTY shell (bash / PowerShell) in the creature's working directory.

### Two conversations

See [Multi-chat](multi-chat.md).

### Workspace

Files, editor and chat stand side by side; files and chat fold away. A click on an edit of the creature
opens its difference. Markdown files (`.md`, `.markdown`, `.mdx`) can be edited as code or as rich text.
Ctrl+S saves.

## A session in its own window

The command "Session: pop out into its own window" and the menu of a tab open the session in a window of
its own.

## On a phone

The same pages in a shell made for touch: one page at a time, a strip of creatures above the composer,
and a header with a way back.

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+K | Open the command palette |
| Ctrl+1..6 | Go to a page of the session |
| Esc | Stop the turn |
| Ctrl+Shift+> / < / 0 | Zoom in, out, reset |
| ? | List the keys that work on this page |

Ctrl+K and the page keys also work while an input is focused; a terminal keeps Ctrl and a digit for
itself.

## Command palette

Open with Ctrl+K. It matches loosely against every command: the pages and tools of the session on
screen, the running agents, and the commands of extensions.

Prefixes: `>` commands (default), `@` mentions, `#` sessions, `/` slash commands.

## Dashboard refresh preference

The Dashboard's auto-refresh selector remembers Off, 5s (default), 15s, or
60s through the shared UI preference storage, across tab switches and app
restarts. Opening the Dashboard always loads current data once; Off disables
its subsequent periodic refreshes. Leaving the Dashboard stops its timer.
The shell's running-instance poll and the statistics card's metrics poll
remain independent of this selector.

## Canvas

Shows the pages and images a creature made, long code blocks (15+ lines) and `##canvas##` markers from
assistant messages: code with line numbers, rendered markdown, or sandboxed HTML.

Use the `canvas_image` tool to publish a local image file. Completed image
publications appear even when the tool finishes in the background; older
results can also be recovered from their image output when preview metadata
is absent.

Closing a file or tool preview with × remembers the dismissed publications in
this browser for that session across refreshes. A new tool publication can
show the file again, including when its image contents are unchanged. Saved
dismissal records contain compact revision fingerprints rather than image data
or document bodies.

## See also

- [UI extensions](ui-extensions.md): add your own tabs, panels, renderers and commands.
- [Serving](serving.md): opening the dashboard via `kt web` / `kt app` / `kt serve`.
- [Development / Frontend](../dev/frontend.md): architecture for contributors.

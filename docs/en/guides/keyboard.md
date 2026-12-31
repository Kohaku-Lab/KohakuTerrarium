---
title: Keys and screen reader
summary: The keys of KT's page, what Enter does, and how to use KT without a mouse or with a screen reader.
tags:
  - guides
  - interface
  - keyboard
  - accessibility
---

# Keys and screen reader

`?` lists the keys that work on the page you see. On a Mac, `Cmd` takes the place of `Ctrl` for the search and for sending.

## Everywhere

| Key | Does |
|---|---|
| `Ctrl+K` | [Search KT and run commands](interface.md#search-and-commands-ctrlk) |
| `Ctrl+1` … `Ctrl+6` | The [pages of a session](interface.md#the-six-pages-of-a-session) |
| `F6`, `Shift+F6` | Next or previous part of the window: list, tabs, conversation, what stands beside it |
| Arrow keys | Move along tabs, menus, the file tree and the graph |
| `F2`, `Delete` on a tab | Rename it, close it |
| `Ctrl+Shift+>`, `<`, `0` | Zoom in, out, back |
| `Ctrl` with `+`, `-`, `0` or the wheel | Text size of the part under the pointer: chat, file tree, file, document |
| `Ctrl+Alt`, pressed and let go | Take the keys back from a [terminal](terminal-in-the-page.md) or a live [screen](computer-use.md) |

Keys for tabs side by side: [Tabs](interface.md#tabs). On the line between two parts, the arrow keys make a part wider or narrower,
`Home` and `End` as narrow and as wide as it goes, and `Enter` gives it the usual width.

## Writing

| Key | Does |
|---|---|
| `Enter` | Send; on a keyboard on the screen, begin a line |
| `Ctrl+Enter`, `Cmd+Enter` | Send, always |
| `Shift+Enter` | Begin a line, always |
| `Esc` | Stop the creature |
| `Ctrl+Shift+Space`; on a Mac `⌃⇧V` | [Speak](voice.md) into the message box |
| `/`, `@` | [Commands and skills](conversation.md#commands), [files and creatures](conversation.md#name-a-file-or-a-creature) |

What Enter alone does is chosen for each device: Settings → **Appearance** → **Enter key on this device**. It holds wherever you
write to a creature.

## In the workspace

| Key | Does |
|---|---|
| `Ctrl+S` | Save the file |
| `Ctrl+I` | [Ask about the marked lines](workspace.md#ask-about-lines), or the line of the cursor |

The editor has the keys of VS Code for finding, replacing and moving lines.

## On the graph

| Key | Does |
|---|---|
| Arrow keys | From node to node |
| `Enter` on a node or a line | Open the conversation in it, or the card of the line |
| `Enter` on a port, an arrow key, `Enter` | Connect two nodes |
| `Delete` | Remove what is marked |
| `F`, `/` | Fit the drawing, search in it |

## With a screen reader

Every control has a name, and `F6` leads from one part of the window to the next. What a creature writes is read
paragraph by paragraph while it writes; when it takes long, you hear that it still works and with what. A question or an approval is
told at once, with the answers there are. A row in a list says its name first, then how it stands.

On the graph the arrow keys go from node to node, and each node says which channels and wires it has. A reader passes the arrow
keys on by itself once you Tab to the graph. If yours still reads line by line there, switch it to focus mode: `Insert+A` in Orca,
`Insert+Space` in NVDA.

## See also

- [Terminal interface](ktui.md): the keys of ktui.
- [Settings](settings.md): text sizes, zoom, layout.

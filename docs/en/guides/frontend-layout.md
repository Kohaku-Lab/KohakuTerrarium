---
title: Frontend layout
summary: The pages of a session, what opens beside the chat, the keys, the search, and the phone.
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
| Ctrl+6 | Settings | models, tools and plugins, workspace, environment, triggers, cost, extensions |

When tabs are split into groups and no session has the focus, a digit that matches a group focuses that
group instead. See [Splitting tabs](split-tabs.md).

Drag a creature or a channel in the list of the chat to where you want it, or press Alt+Up or Alt+Down on it;
the order stays with the session, on every device. A phone and a tablet show it, but nothing is dragged there.

### The dock

The dock in the chat opens a small window: drives, jobs, canvas, usage, creatures, channels,
memory, plugins, search, and the panels of extensions.

Under the jobs stand programs that a command left running after it ended, such as a test server, with the
creature that started them. They stay there when that creature is gone or its conversation is closed, and
**Stop** ends one. KT ends none by itself, and a KT that is started again still lists them; `kt doctor` names
those of a KT that has ended. Commands that a sandbox runs are not among them.

The window lies over the page at the right edge, first over the list of members. Where it needs more
room, the text moves left into its margin and keeps its width, so no line wraps anew; in a narrow window
it covers a little of the conversation, but never the input box. Esc closes it when the focus is in it.

At the end of a conversation you can scroll on, until the last lines stand above the window. Beside a
second conversation it lies over the first one, which it tells of.

The pin in its head puts it beside the text for good, in every session on this device; drag its edge to
change the width. In a channel a button in its head shows the members in its place. The pin, the cross or
its button in the dock takes it away again.

### The side view

One view beside the chat at a time: canvas, a file, a sub-agent's run, a second look at a conversation,
a drive, the terminal, the screen a creature works on, the graph, or a pinned window. Drag its edge to change the width.

The terminal is a PTY shell (the shell of your account; PowerShell on Windows) in the creature's working directory.

### Two conversations

See [Two conversations at once](multi-chat.md).

### Workspace

Files, editor and chat stand side by side; files and chat fold away. A click on an edit of the creature
opens its difference. Markdown files (`.md`, `.markdown`, `.mdx`) can be edited as code or as rich text.
Ctrl+S saves. Text that is not saved yet stays on this device and is there again after a reload.

### Asking about lines of a file

Select lines in the editor or in a file beside the chat, on a phone tap them, and press **Ask about this**.
The message then carries a label such as `cart.py:13-15`. A click on it goes back to the lines, also when
they moved; when they were changed, it shows what they said at the time. A place in an answer
(`cart.py:13`) opens the same way.

Ctrl+I in the editor or in the difference of an edit does the same, for the line of the cursor when none is
selected. **Fix this** and **Explain** beside it are sent at once; a draft you have begun stays.

On a desktop a message also says which file is open and which lines are marked, once, and again only when
that changed. The × in the line above the message box leaves a file out; the switch is in Settings,
Appearance.

### Taking changes back

Lines a creature changed are green in the editor, and a small red mark stands where it removed some, until
they are committed. A click on the edge of such a line opens a strip below it: who changed it, **Undo** for this
place, and what stood there before. The bar above the file leads from one place to the next and undoes all of
them in this file.

A change can be taken back at the call in the chat, for each place, and at the end of the turn for each file or for
the whole turn. **Redo** makes it once more. The creature is told with your next message.

What you wrote stays, saved or not: a place whose lines are different by now is left as it is, and KT says
so. What a command such as `bash` changed in files is not known to KT and stays too. Sessions from before
version 3 show their edits without **Undo**.

### Naming a file

Type `@` and a part of the name in the message box. What the creature just changed and what is open in the
Workspace comes first. A file dragged from the file tree into the chat, or picked under **+** on a phone, does
the same. The creature is told where the file is and reads it itself. In a channel the list has the members
too.

## A session in its own window

The command "Session: pop out into its own window" and the menu of a tab open the session in a window of
its own. The desktop app has more ways, see [its guide](desktop-app.md#session-windows).

## On a phone

The same pages in a shell made for touch: one page at a time, and a header with a way back.

The message box has the text above and one row of buttons below it. Two of them are folders. **+** holds what
you add: a photo, a file, a command, a sticker. The one beside Send holds what goes on in the chat: the other
creatures and channels, jobs, context, the model's settings. Closed, it shows small what is in it, as a folder on a
home screen does: the faces of those you can change to, how full the context is, the settings, and at its corner
the number of jobs. It turns amber when something waits for you.

The first page shows what waits for you and what runs, then the projects used last and a few recent
sessions, each with a row to all of them. A project opens its own sessions; the plus beside it starts a
new one in its folder.

History lists every saved session under the day it was last active. A tap opens the chat of a running
session, and any other one for reading, with **Resume** below it. The three dots hold everything else.
Order, project and the machine to resume on are behind the button beside the search line; pulling the
list down reads it again.

A tablet shows two columns: the lists with the bar of pages on the left, the open page on the right.
This layout can be chosen on every device (Settings, Appearance), on a computer with a mouse too, where
the edge between the columns can be moved. A phone shows one column until it is turned on its side.
**Studio** is in the bar on both. What is open there has the whole screen, and the way back is at the
top left.

The layout of the desktop can be chosen on a tablet as well (Settings, Appearance). Its lists, tabs and
menus then have room for a finger. What a mouse does with a right-click, a finger does by holding a tab or
with the three dots of a row.

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+K | Search KT and run commands |
| Enter | Send the message; on a keyboard on the screen, begin a line |
| Ctrl+Enter, on a Mac also Cmd+Enter | Send the message, always |
| Shift+Enter | Begin a line, always |
| Ctrl+1..6 | Go to a page of the session |
| Esc | Stop the turn |
| F6, Shift+F6 | Go to the next or the previous part of the window: rail, tabs, conversation, what stands beside it |
| Arrow keys | Move along tabs, menus, the file tree and, on the graph, from node to node |
| Arrow keys, Home, End, Enter on the grip of a pane | Make it narrower or wider, narrowest, widest, back to the usual width |
| Enter on a graph node or line | Open the conversation in the node, or the card of the line |
| Enter on a port of a node, an arrow key, Enter | Connect the two nodes |
| F2, Delete on a tab | Rename it, close it |
| Ctrl+Alt, pressed and let go | Take the keys back from a terminal or a live screen |
| Ctrl+Shift+> / < / 0 | Zoom in, out, reset |
| Ctrl with +, - or 0, or Ctrl and the mouse wheel | Text size of the pane under the pointer: chat, file tree, file, document |
| ? | List the keys that work on this page |

What Enter alone does can be chosen for each device: Settings, Appearance, **Enter key on this device**.
The three keys do the same wherever you write to a creature, in answers to questions too.

Ctrl+K and the page keys also work while an input is focused; a terminal keeps Ctrl and a digit for
itself.

## With a screen reader

Every control has a name, and F6 leads from one part of the window to the next. What a creature writes is read aloud
paragraph by paragraph while it still writes; when it takes long, you hear that it still works and with what. A
question or an approval is told at once, with the answers there are. A row in a list says its name first, then how it
stands.

On the graph the arrow keys go from node to node, and each node says which channels and wires it has. A reader passes the
arrow keys on by itself once you Tab to the graph. Should yours still read line by line there, switch it to focus mode:
Insert+A in Orca, Insert+Space in NVDA.

## Search and commands

Ctrl+K, or the magnifier (on a phone it is at the top of the Lab), opens one search over all of
KT, in groups:

- **Sessions**, running and saved, by title and words, with the same search as History. The last
  line opens History with everything that was found.
- **Gems** and their chat apps, or the way to a first Gems.
- **Settings**, by the words the search in Settings knows, and the **pages** of KT.
- **Pearls**, by title, below everything else. The last line opens the page **Pearls** with the search.
- **Commands**: a new session, the practice session, the pages and tools of the session on screen,
  the running creatures, and the commands of extensions.

With nothing typed it shows the latest sessions, the Gems and the pages; on a KT that is new, the
few things to begin with. A leading sign asks for one kind: `>` commands, `#` sessions, `@` Gems,
`/` settings and pages.

The search in Settings leads the other way too: what is not a setting (a Gems, Discord, the canvas,
the graph) is listed under "Elsewhere in KT".

## Canvas

Shows the pages, documents, code and images a creature made, and what you put there with
**Open in canvas**. See
[Canvas](canvas.md).

What you take off the list under **Also on the canvas** stays away in this browser for the session. When
the creature publishes it again, it comes back. Pearls stay on the list.

## See also

- [UI extensions](ui-extensions.md): add your own tabs, panels, renderers and commands.
- [Serving](serving.md): opening the dashboard via `kt web` / `kt app` / `kt serve`.
- [Development / Frontend](../dev/frontend.md): architecture for contributors.

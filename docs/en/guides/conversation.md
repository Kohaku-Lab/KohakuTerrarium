---
title: A conversation
summary: "The chat page: start a creature, write while it works, see and undo what it changed, commands with /, files with @, two conversations at once, and what opens beside the chat."
tags:
  - guides
  - interface
  - chat
  - commands
---

# A conversation

The **Chat** page of a session: creatures and channels at the left, the conversation in the middle, and beside it what you open.

## Start one

**New session** in the list at the left:

1. **One creature** or **A team**. The list has your own, those of installed packages, and a folder or `@package/…` you type.
2. **Working directory**: the folder it reads and changes. Beside it you choose [where it works](work-elsewhere.md): this computer, a
   [machine](laboratory.md), a server over SSH, a container. **Just try it in the practice folder** has a few files where nothing can go wrong.
3. **Start**. The chat opens, or the chat and the [inspector](inspector.md).

A creature that [wakes by itself](configuration.md) says there when it does so next.

**Later you add more** with the plus beside **Creatures** or **Channels**: a creature, a whole team, a channel, a config of your
own typed as YAML, or [Claude Code, Codex and others](connect-agents.md). The dialog says in one line whom the new one hears and who gets its answers.

## What a creature did

<img class="when-light" src="../pictures/chat-answer-light.webp#gh-light-mode-only" alt="A question, two folded lines of tool calls, and the answer with a table" width="480">
<img class="when-dark" src="../pictures/chat-answer-dark.webp#gh-dark-mode-only" alt="A question, two folded lines of tool calls, and the answer with a table" width="480">

- **Tool calls and thinking** stand between the text as one folded line, however many they are. It says what runs now and
  what went wrong, and opens to all of them, each with what went in and what came out. While a command runs, it can be
  moved to the background or stopped. Where something is too long for the line, **Show all** opens all of it, with a
  button to copy each part; messages between creatures have it too.
- **A sub-agent** is a line too, with its tokens and time; its own conversation opens beside the chat.
- **A file named in the answer** is a link: it opens beside the chat at its line.
- **Pictures and diagrams** open large: wheel or two fingers to zoom, drag to move, copy, save.
- **Tables, charts and forms** that creatures draw can be used right there: [Chat widgets](chat-widgets.md).

Under an answer stand **Copy**, **Reply**, **Regenerate**, **Go on from here in a new session**, [Become two](become-two.md) and reading aloud. Under
your own message, **Edit** changes it and sends it again. Every version stays, with arrows between them.

### Take changes back

A call that changed a file shows the lines before and after. At the end of the turn one line under the
answer says how many files it changed; a press opens the list.

<img class="when-light" src="../pictures/chat-undo-light.webp#gh-light-mode-only" alt="The line at the end of a turn, opened: two files changed, with Undo for each and for the whole turn" width="519">
<img class="when-dark" src="../pictures/chat-undo-dark.webp#gh-dark-mode-only" alt="The line at the end of a turn, opened: two files changed, with Undo for each and for the whole turn" width="519">

- **Undo** at a place, at a file, or **Undo this turn**. **Redo** makes the change once more.
- What you wrote yourself stays: a place whose lines are different by now is left as it is, and KT says so.
- The creature is told with your next message.
- Files that a command such as `bash` changed stay as they are. The list names the commands, and the line says it too
  where it has room.

The same places are marked in the [editor of the workspace](workspace.md#lines-a-creature-changed).

## The message box

| Control | Does |
|---|---|
| **+**, the picture button | [Attach files](giving-files.md); dropping and pasting work too |
| Microphone | [Speak](voice.md) |
| Smiley | [Stickers](stickers.md) |
| The name of the model | Another model from here on, with its effort, speed and context length |
| **Asks first**, **Goes ahead** | Whether [this creature asks before changes](asking-before-changes.md) |
| The ring | How full the context is; it says at which share KT [compacts](sessions.md#compaction) |
| The two buttons beside Send | Compact now; clear the context (the record keeps everything) |

What you type stays as a draft, for each conversation by itself.

### Write while it works

Send whenever you like. The message waits above the box and joins at the creature's next step. While it waits:

- **Send now** stops the current reply and sends this message alone. The creature is told what was cut off and returns to it.
- **Edit** and **Cancel** put the text back into the box.
- Events from other creatures that wait stand there too.

**Stop** ends the turn: you do not want the work any more. A message that KT could not deliver stands there as **not sent**, to send or take back.

### Name a file or a creature

`@` and a part of the name. What the creature just changed and what is open comes first, then any file below the folder. A file
dragged from the [file tree](workspace.md) does the same. The creature is told the place and reads the file itself. In a channel the list has the
[members](channel-rooms.md#name-somebody) too.

### Commands

`/` in an empty box lists the commands and [skills](creatures.md) of the creature, with the five you use most on top. Go on typing to filter,
`Enter` picks. An arrow at the end of a row says that the command opens a page, such as `/model` or `/status`.

- A command runs in KT, and its result stands in the chat for you alone. A skill, `/name-of-the-skill` with your words behind it, starts a turn with
  its instructions.
- A text that begins with `/` and names neither, such as a path, goes to the creature.
- Some to know: `/compact`, `/goal`, `/bud`, `/triggers`, `/memory`, `/more`. [All of them](../reference/builtins.md#user-commands).

**`/btw QUESTION`** asks on the side. A small window answers with everything the conversation knows, and neither the question nor
the answer becomes part of it. Go on asking there; **Reopen** brings it back. `/btw --more` goes on after a money limit.
More: [sub-agents](sub-agents.md#context-forks-and-btw).

### Reply to one message

**Reply** under a message, yours or the creature's, quotes it above the box. Mark a part first, and only that part is quoted. The quote stays with
what you sent, and a click on it leads to the message.

## Two conversations at once

Point at a creature or channel in the list and press the split button on its row, or hold `Ctrl` (`Cmd`) and click it. It opens beside
the first one, with its own box, draft, model and queue.

<img class="when-light" src="../pictures/chat-two-light.webp#gh-light-mode-only" alt="The chat with a creature at the left and a channel of the same team at the right" width="742">
<img class="when-dark" src="../pictures/chat-two-dark.webp#gh-dark-mode-only" alt="The chat with a creature at the left and a channel of the same team at the right" width="742">

- A click on the second one in the list lets the two change places. The ✕ closes it.
- `Esc` stops the creature of the side you used last.
- The window has to be 1100 pixels wide.

Two sessions, or a session and another page: [Tabs](interface.md#tabs).

Drag a creature or channel in the list to where you want it, or press `Alt+Up` and `Alt+Down` on it. The order stays with the session.

## The dock

The small pill above the message box. It shows the context in use, and drives, jobs, the canvas and a screen as soon as there are some; `···` has all of it.

<img class="when-light" src="../pictures/dock-light.webp#gh-light-mode-only" alt="The menu of the dock: usage, creatures, channels, memory, tools and plugins, search, terminal, screen, graph, budget" width="800">
<img class="when-dark" src="../pictures/dock-dark.webp#gh-dark-mode-only" alt="The menu of the dock: usage, creatures, channels, memory, tools and plugins, search, terminal, screen, graph, budget" width="800">

| Window | What it holds |
|---|---|
| **Usage** | Context of each creature, tokens and money of conversation, sub-agents and side questions |
| **Jobs** | What runs, with **Stop**; also programs a command left running, such as a test server |
| **Drives** | [Goals and tasks](goal.md) a creature keeps at: make one, pause it, see why one stopped |
| **Memory** | The [notes](../concepts/modules/history-and-compaction.md#the-creatures-memory) of the creature: read, write, change, undo |
| **Creatures**, **Channels** | State and model of each, start and stop; look into another conversation |
| **Tools & Plugins**, **Budget** | What the creature has, with a switch each; its [limits](cost.md) |
| **Search** | Everything this session said and did, [by words or by meaning](history-search.md); a result leads to its place |

A window lies over the page at the right edge, and `Esc` closes it. The pin in its head keeps it beside the text, in every session on this device.

## The side view

One thing beside the chat at a time. Drag its edge to change the width.

- [Canvas](canvas.md), a file, a [proposal](proposals.md)
- The conversation of a sub-agent, or another conversation of the session
- The [terminal](terminal-in-the-page.md), the [screen](computer-use.md) a creature works on
- The [graph](graph.md), a drive

**A file** opens from its name in the chat: code with line numbers, Markdown, a page, pictures, PDF, video and sound. Mark lines there and
[ask about them](workspace.md#ask-about-lines). **Open in Workspace** takes it into the editor.

### Let the creature show it

Say what you want to see: *put the graph beside this*, *show only errors here*, *open the status page*. The creature opens it in the
window you write in, at once. A line says what changed, with **Undo**; it goes by itself as soon as you go on. Other windows stay as they are.

It can open the pages of the session, what stands beside the chat, the windows of the dock, and the [record](inspector.md) of the session with
its errors. On a phone it opens what a phone has. To switch it off: [`ui.view`](../reference/builtin-plugins.md#uiview).

## When it stops

The last line of the chat says why, with a button for what helps:

- **A limit is reached**: go on with more money, or change the limit.
- **The model service refuses**: the reason in a sentence (key, credit, plan, region, too long), and a button to that setting.
- **The service is silent**: when KT asks again; **Try now**, **Stop trying**, **Change model**.
- **Cut off**: **Continue**.

All reasons: [When a creature stops](sessions.md#when-a-creature-stops).

## Settings of the session

The last of the [six pages](interface.md#the-six-pages-of-a-session). It holds for this session alone.

<img class="when-light" src="../pictures/session-settings-light.webp#gh-light-mode-only" alt="The settings of a session: the model of each creature in one table" width="800">
<img class="when-dark" src="../pictures/session-settings-dark.webp#gh-dark-mode-only" alt="The settings of a session: the model of each creature in one table" width="800">

| Section | What you set |
|---|---|
| **Model** | The model of every creature in one table, with its effort and context length, applied together |
| **Tools & Plugins** | Switch each on or off, set its options; [MCP servers](mcp.md) too |
| **Workspace** | Another folder for a creature, while the session lives |
| **Environment** | See the variables its tools get, without secrets |
| **Triggers** | Times and events that wake it: *every weekday at 9, tell it …* |
| **Cost** | Tokens and money of each conversation |
| **Extensions** | The packages installed here |

## See also

- [Channel rooms](channel-rooms.md): talk with several creatures.
- [What waits for you](proposals.md): questions and finished work.
- [Sessions](sessions.md): go on later, fork, export.
- [Terminal interface](ktui.md): the same in a terminal.

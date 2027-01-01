---
title: Terminal interface
summary: "The pages, keys and commands of ktui, the terminal interface: several creatures, approvals, the palette, and what each page is for."
tags:
  - guides
  - cli
  - tui
---

# Terminal interface

ktui is the whole of KT in a terminal: talk with one creature or a team, change the graph while they work, answer
what waits for you, watch what runs, and reach every setting, also over SSH. `kt` opens it;
<img class="when-light" src="../pictures/ktui-chat-light.webp#gh-light-mode-only" alt="ktui in full screen: creatures and channels on the left, the conversation of one of them, and its question to answer" width="750">
<img class="when-dark" src="../pictures/ktui-chat-dark.webp#gh-dark-mode-only" alt="ktui in full screen: creatures and channels on the left, the conversation of one of them, and its question to answer" width="750">

[Terminal commands](terminal-commands.md) has every way to start and install it (with `pip` it is the extra
`ktui`: `pip install "kohakuterrarium[ktui]"`).

```sh
kt                                     # the launcher
kt ui @kt-biome/creatures/general      # start a creature or a terrarium
kt run my-creature --mode ktui         # the same from kt run
```

The launcher lists the sessions that run, the saved ones, and what can be started. Opened in a folder of
a [project](sessions.md#projects), it begins with **this project**: its sessions, those that run first. `←`
leads to the other groups. Type to search: a saved session is found by its title and by what was said in it. `enter` goes on with it, `→` offers to
rename, pin, archive, delete or stop it, `esc` and `ctrl+c` leave. Archived ones stand at the end, under
**archived sessions**; a deleted one can be [brought back](sessions.md#when-you-deleted-a-session). With `--url`, and with `/resume` in a session of a KT server, the list holds what
that server has, its [other machines](laboratory.md) included; each session names its machine.

## Three layouts

| Layout | What it is |
| --- | --- |
| `inline` | The conversation is your terminal's scrollback; lists open below the input. |
| `hybrid` (default) | The conversation as in `inline`, the larger panels full screen. |
| `fullscreen` | Pages across the top, panels beside the chat. |

`ctrl+t` switches full screen on and off. `/renderer inline`, `/renderer hybrid` and
`/renderer fullscreen` choose a layout and remember it. The pages below exist in full screen.

## The pages

`alt+1` to `alt+5` go to a page, `esc` goes back.

The first time you open Graph, Work or `ctrl+k`, a line above the input says what to press, a few steps, with the real
keys. `alt+l` or leaving the page ends it, and it does not come back by itself. `/lesson` shows one again.

**On a Mac**, `alt` is the Option key, and the terminal has to pass it on. As it comes, Terminal writes a
sign such as `™` instead, and `alt` with an arrow is the arrow alone. In Terminal tick **Settings > Profiles >
Keyboard > Use Option as Meta Key**; in iTerm2 set **Settings > Profiles > Keys > Left Option key** to
**Esc+**. Without that, `ctrl+k` goes to every page and every conversation.

**In xterm**, `alt` with a key writes a letter such as `²` until the line `XTerm*metaSendsEscape: true` is in
`~/.Xresources` (`xrdb -merge ~/.Xresources` reads it, for windows opened afterwards). `ctrl+k` works without it.

| Page | What it is for |
| --- | --- |
| **Chat** `alt+1` | The conversation. |
| **Graph** `alt+2` | Which creature sends to which channel and listens to it, as a table you change in place. |
| **Work** `alt+3` | What waits for your answer, what runs, the drives, the creatures' notes, and what is finished. |
| **Debug** `alt+4` | The log, the recorded events, the parts of the system prompt, and the tool calls. |
| **Settings** `alt+5` | This session (model, plugins, tools, folder, triggers), your KT (models, providers and their keys, MCP servers, what holds for every creature, look, KT itself), and what can only be read (environment, cost, packages). |

The width of the terminal decides what stands beside the chat:

| Columns | Beside the chat |
| --- | --- |
| below 100 | Nothing. The other conversations are a row of tabs above the input. |
| from 100 | On the left, the creatures and channels with their unread messages, and what runs. |
| from 160 | On the right what runs, with its last calls; on the left then only what the creature on screen does now. |

In a short terminal, such as a split of ten rows, the conversation keeps two thirds of the rows: the page tabs go
first, then the frame of the input box, the row of the other conversations and the line of keys. The keys work
all the same, and `ctrl+k` goes everywhere. A question then stands there once, with its answers side by side if they fit.
In a narrow one an answer goes on in the next row. A permission shows at any size which file or command it is about.
You can change the size at any time: your draft and the answer you are on stay.

`alt+r` and `alt+s` hide and show the two panels, `F6` moves the keys from one area to the next.
Drag a divider to change a width; ktui remembers it.

<img class="when-light" src="../pictures/ktui-graph-light.webp#gh-light-mode-only" alt="The page Graph: a table of creatures and channels with who sends and who listens" width="614">
<img class="when-dark" src="../pictures/ktui-graph-dark.webp#gh-dark-mode-only" alt="The page Graph: a table of creatures and channels with who sends and who listens" width="614">

<img class="when-light" src="../pictures/ktui-work-light.webp#gh-light-mode-only" alt="The page Work: what needs you, what runs, and the drives" width="432">
<img class="when-dark" src="../pictures/ktui-work-dark.webp#gh-dark-mode-only" alt="The page Work: what needs you, what runs, and the drives" width="432">

## The conversation

- **Tool calls** in a row fold into one line that names the files they changed, such as
  `5 tool calls  app.py +12 -3, 2 more files`; `ctrl+o` opens them, with all that each was given. A changed file shows its lines with numbers, the
  old and the new.
- **What a creature draws** is drawn in the terminal too: tables, code with colours, formulas, Mermaid flowcharts,
  pictures, and the [charts, forms, quizzes and timers](chat-widgets.md) of an answer, with keys of their own.
- **An earlier message**: `ctrl+↑` picks one, to copy it, answer it with a quote, edit and send it again, have the
  answer written again, or step through the versions of a turn.
- **Times**: a turn that took longer than 30 seconds says so at its end, and a message says when it came if it is the
  first of a day or follows a pause of more than 15 minutes.

## Write and stop

| Key | Does |
| --- | --- |
| `enter` | Send. While a turn runs, the message is queued. |
| `ctrl+s`, `ctrl+enter` | Send now, ahead of the running turn. What is queued goes on waiting. `ctrl+s` in an empty input sends the last queued message now. |
| `ctrl+↑`, then `a` | In full screen: pick a message, yours or the creature's, and answer it. Your next message quotes how it begins; `esc` takes the quote off. `ctrl+f` finds the message it came from. |
| `ctrl+x` | Cancel the last queued message. One that says "not sent" (KT stopped before a turn took it) goes back into the input. |
| `shift+enter`, `alt+enter` | New line. |
| `↑` | What you sent before. `ctrl+r` searches it. |
| `ctrl+←`, `alt+b`, `ctrl+w`, `ctrl+u`, `ctrl+y`, `ctrl+_` | Move and delete by word and line, put back, undo, as in a shell. A long message of yours shows its beginning and its end; `ctrl+o` opens it. |
| `@` | Name a file or a creature. The creature is told where the file is and reads it itself. |
| `!` | Run a shell command in the creature's folder, on the computer where the creature works. It runs until it ends or you stop it: `esc` twice or `ctrl+c` while it is what runs last, else `s` on the Work page or `ctrl+b`. Its output shows as it comes, and only the newest part is kept. Stopping it, or closing the terminal UI, ends everything it started except programs with a window of their own; what a finished command left running goes on. |
| `alt+v` | Attach the picture or files on the clipboard. `/attach <path>` attaches a file or a folder. An image dropped on the terminal, or its path pasted, is attached too. See [Give a creature files](giving-files.md). |
| `ctrl+g` | Write the message in `$EDITOR`. |
| `alt+t`, `alt+x` | While the service of a model does not answer: ask it now, or stop trying. |
| `alt+n` | When all creatures of the server have not answered for more than a minute, or their process is stopped: [restart them](serving.md#creatures-in-a-process-of-their-own). |
| `alt+m` | When a money limit ended the turn: go on with more. |
| `alt+g` | Download what [opens every kind of sound and video](giving-files.md#sound-and-video), where the creature runs. |
| `esc` | One step back: close, leave a page, clear the draft. |
| `esc` `esc` | Stop what you see: the creature, the whole team of a channel, or your `!` command that runs last. |
| `ctrl+l` | Draw the screen again. |
| `ctrl+z` | On Linux and macOS: put KT aside; `fg` brings it back. |
| `ctrl+c` | Clear the draft, otherwise stop at once, otherwise close the open dialog. Twice when there is nothing of that: leave. |
| `ctrl+d` | Leave, in an empty input. |
| `alt+l` | End the short lesson above the input. |

The last line of the screen shows the keys that work where you are. `F1` lists all of them.

## Go to anything

`ctrl+k` finds creatures, channels, running work, commands, models, plugins and settings by a few
letters, also by other words for the same: *rubbish*, *cost* or *phone* lead somewhere. What only the web
page has is listed with `↗` and opens there. `/` in an empty input lists the commands alone.
A creature that left is there too: `enter` opens what it said, as on the Work page and in the cost of the
Settings page.

`ctrl+k` and the name of a setting, such as `Default model` or `Log files`, opens it in every layout, and `/settings` lists
them. What the Settings page only shows (environment, cost, packages) is there in full screen.
Accounts, other devices, screens, the kinds of drives and updates are set in the web page: **KT itself** →
**More on the page** opens it when the session runs in a server.

What waits for you is at the top of the list. Choosing it opens the question; it does not answer it.

<img class="when-light" src="../pictures/ktui-find-light.webp#gh-light-mode-only" alt="ctrl+k with the word model: commands, settings and models that fit" width="530">
<img class="when-dark" src="../pictures/ktui-find-dark.webp#gh-dark-mode-only" alt="ctrl+k with the word model: commands, settings and models that fit" width="530">

## Your whole KT

These work in every session, also in one that runs in ktui itself:

| Command | Does |
| --- | --- |
| `/gems` | Your [Gems](gems.md): set one up, talk to it, its diary and list, wake it or let it rest, its settings and chat apps. |
| `/pearls` | The [pearls](canvas.md) of every session, found by name, text or creature: read one, its versions, copy, delete. |
| `/studio` | [Creatures of your own](raising-creatures.md): raise one, change one by talking, try it, start it, give it a login or a key it needs, make one of the creature you talk with. |
| `/invite` | Connect [Claude Code, Codex, agy and others](connect-agents.md): in this team, in this session, or managing the whole KT. Also who came in from outside ([Symbionts](symbionts.md)) and what each did last; write to one, take one out. |
| `/sessions` | The saved sessions: rename, pin, archive, delete one, or go on with it. |
| `/deleted` | The sessions you deleted lately: bring one back, or delete it for good. |
| `/usage` | What all sessions used and cost, by day, model and session, and what is left of subscriptions. |
| `/space` | What sessions take on the disk, and the files that may go. |
| `/machines` | The [machines](laboratory.md) of this KT; add one. |

An agent from outside and a creature on another machine need a session that runs in the KT server. ktui
offers to go on there: the conversation stays the same.

## Approvals and questions

When a creature asks before a change, or has a question, a notice stands above the input. `F2`, or `enter` in an empty input,
opens it, whichever creature it comes from, and `alt+j` shows the next one. The first row declines,
and `esc` keeps the question waiting. A change of a file is shown as the lines that go (`-`) and come (`+`).
The Work page shows the whole question, such as a long command or a diff, and is where a
[proposal](proposals.md) that nobody stands still for waits. Options are picked with their number, and
your own words are always an answer.

Attached to a server, the last line also says how much waits in its other sessions, and the
title of the terminal counts everything. The Work page lists it under **needs you in other
sessions**. `F2` with nothing left to answer here, or `enter` on one there, goes on in that
session with the question open. There `ctrl+k` and **Back to …** lead to the session you came from.
A question about a creature that is being made in Studio stands there by the name of that creature, and `F2` asks it
right here, a folder too; the rest of the making is in `/studio`.

After your answer the oldest question that a creature stands still for opens by itself, again on declining, and says which
one it is, such as `2 of 3`. What you press in its first 0.3 seconds counts for nothing. A question
that arrives within 2 seconds of your answer opens in the same way, unless you pressed something since.
If you have begun a message, the question is only announced.

At the very first start one opens by itself as well: how to add a provider. `esc` leaves it
waiting like the others. Leaving one of the ways leads back to the list, and in the tutorial a
lesson you go on to opens as well.

## Several creatures

Every creature has a conversation, a draft and a queue of its own.

- `alt+↑` and `alt+↓` step through the conversations, channels included. `/focus <name>` goes to a creature.
- `@name message` sends one message to another creature and keeps you where you are.
- In a channel, what you write is sent to it as `human`. `ctrl+↑` picks a message: `r` answers it, `d` marks it as a
  decision or takes the mark away, `c` copies it, `n` has those who read it later read it now (`/now`: all that waits in the channel). `/find` shows what was decided and finds messages by their words or writer.
- `ctrl+k` and **Stop …** beside a channel stops one creature that works; the others go on. `esc` twice stops everybody who works there.
- `ctrl+b` lists creatures, sub-agents, jobs and approvals.

On the Graph page, the arrow keys move over the creatures, the channels and where they cross:

| Key | Does |
| --- | --- |
| `s`, `l` | The creature sends to the channel or listens to it, or no longer. |
| `n`, `a` | A new channel, on which everyone sends and listens at first; a new creature. |
| `m`, `b`, `t` | The creature's model; whether it asks before changes; stop it or start it again. |
| `d`, `g` | The creature [becomes two](become-two.md); one that came out of another gives back what it learned and leaves. |
| `e` | Change the channel and when its messages are read; on a crossing, when this creature reads them there; on a creature, how many it may spawn. |
| `x` | Remove the creature or the channel. |
| `i` | Connect [Claude Code, Codex, agy and others](connect-agents.md): as a creature of this team, into the session, or to manage KT. |
| `p` | Another picture for the creature. |
| `u` | Undo the last change to a channel or to who sends or listens. |

### On several machines

The creatures of a session in a KT server may run on [several machines](laboratory.md). On the Graph page
`a` asks first where the new one runs, then which one it is, its name, and its folder there. The Graph page
names the machine of each creature that does not run on the server itself.

While a machine is away, its creatures stay in the list with a `–`:

- What you write to one waits at the server and arrives when the machine is back.
- A call or a `!` command that ran there says that it waits for the machine. It may go on there meanwhile.
- A question stays and can be answered at once. The answer waits at the server and arrives when the machine is back.
- A `!` command that you type now is not kept: it says that it was not run.

If a machine comes back but a creature cannot go on there, for example because its folder is gone, the Graph
page says why.

## What runs

The Work page shows an entry beside its list: a command with its output, the trace of a sub-agent, a
drive with its goal and progress.

A program that a command left running after it ended, such as a test server, has a group of its own, with the
creature that started it, also when that creature is gone. `s` ends it; nothing else does while it runs. KT still
lists it when KT itself is started again.

| Key | Does |
| --- | --- |
| `s` | Stop the call or the sub-agent. |
| `w` | Stop what the call waits for. |
| `b` | Let the call go on in the background. |
| `p` | Pause or resume the drive. |
| `n` | A new drive. |
| `e` | Edit the drive or the note. |
| `o` | Open the creature's conversation. |

## Look inside

The Debug page has a list on the left and the whole of the chosen record beside it: the log, every recorded
event, the system prompt by its headings, and each tool call with input and output. `←→` changes between
the four, `/` finds a word, `w` takes another creature, or an agent that a plugin ran beside one. On the
newest record it follows as new ones come.

## Commands

Besides the [commands every interface has](../reference/builtins.md#user-commands):

| Command | Does |
| --- | --- |
| `/agents` | Creatures, sub-agents, jobs and approvals. |
| `/config` | The settings. |
| `/setup`, `/login <provider>` | Add a provider, or install the packages KT recommends (`kt-biome`); sign in to a provider. What you send before a model is connected waits; if you leave first, it is there as "not sent" when you resume the session. |
| `/lesson [work\|graph\|palette]` | Show how the Work page, the Graph page or `ctrl+k` works, by doing it. |
| `/theme`, `/renderer` | Colours and layout, remembered. `/theme auto` follows the terminal. |
| `/new` | Start another creature or a team in a session of its own. |
| `/look` | Another picture for this creature. The Graph page shows it; `p` there changes that of the selected creature. |
| `/at [place]` | Let this creature [work on a server or in a container](work-elsewhere.md), add a place, connect again, or come back. |
| `/resume` | Go on with another saved session, found by its title or by what was said in it; the row shows the place. Attached to a server these are the sessions of that server, with those of its other machines. |
| `/rename <title>`, `/export [md\|html\|jsonl] [path]` | Title the session; write the conversation to a file. |
| `/parts` | In [a session from elsewhere](sessions.md#a-session-from-elsewhere): what was left out of it, and use it. |
| `/give [name]` | Attached to a server with accounts: give another account [a copy of this session](give-a-copy.md). |
| `/older`, `/copy` | Load older turns (`/older all`: all of them, so that `ctrl+f` finds them too), or older messages of the channel shown; copy the last reply. |
| `/find` | On a channel: what was decided in it; type to find messages. |
| `/logs` | The newest log lines. |
| `/keys` | Every key, as `F1`. |
| `/logout` | Attached to a server: forget the sign-in kept on this computer. |
| `/sticker` | Choose a [sticker](stickers.md) by its words; with words after it, send the one that fits. |
| `/exit` | Leave. A session in a KT server keeps running; `/stop` stops it there. |

## Language

ktui speaks [the language of the computer](../reference/builtins.md#user-commands). To choose another one, open **Appearance** → **Language** on the
Settings page: English, 繁體中文, 简体中文, 日本語, Deutsch or 한국어. The whole screen changes at once, and a
thing has the same name as on the web page.

## Colours and the terminal

With the theme `auto`, which ktui starts with, it is dark in a dark terminal and light in a light one.
`/theme` chooses one that stays.

- **ssh and tmux** need no setting. Text you select goes to the clipboard of the computer you sit at, if
  its terminal takes it (OSC 52); in tmux it is also in the tmux buffer.
- **A terminal that draws lines and dots two columns wide** (GNU screen with a Chinese, Japanese or
  Korean language) gets plainer signs in their place, so everything stays where it belongs.

## Where it is kept

Layout, theme, language, panel widths and notifications are in `~/.kohakuterrarium/ktui.json`.

## See also

- [Terminal commands](terminal-commands.md): install, start, attach, and sessions that outlive the terminal.
- [The same in the page, ktui and kt](cli-and-ui-equivalents.md): the same tasks in the web interface.
- [`kt ui`](../reference/cli.md): every option.

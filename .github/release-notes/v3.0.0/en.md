# KohakuTerrarium 3.0

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

1.0 was about building agents. 2.0 was about running them. **3.0 is about living with them.**

KohakuTerrarium (KT) is a program for your own computer in which AI agents work: they read and change files, run commands, use a
screen, and form teams that talk with each other. You see all of it in one place, in the browser, a desktop app, the terminal, VS Code
or on your phone, with the models you already have.

<p align="center"><a href="https://terrarium.kohaku-lab.org/en/whats-new/3.0"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../../site/src/assets/story/en/wide-30-dark.webp">
  <img src="../../../site/src/assets/story/en/wide-30-light.webp" width="800" alt="The window of KT: projects on the left, the three creatures of a team beside them, the conversation with a list of changed files, and on the right the page a creature made">
</picture></a></p>

**[What's new in 3.0, in pictures](https://terrarium.kohaku-lab.org/en/whats-new/3.0)** · [Coming from 2.x?](#before-you-update) · [Security](#security) · [Everything new](#what-is-new) ·
[What changes for you](#what-changes-for-you) · [Fixes](#fixes) · [Since 3.0.0rc1](#since-300rc1)

## Install

```bash
# macOS and Linux
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows, in PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

It connects a model and opens your first session. The files below are the desktop app for Windows, macOS and Linux, the app for Android, and the
extension for VS Code. In a Python environment of your own: `pip install "kohakuterrarium[ktui]"`, then `kt setup`.
[apt, dnf, Homebrew and winget](../../../docs/en/guides/package-managers.md)

## Highlights

1. **[Open it, and it looks different](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-look).** Files, the editor of VS Code and the chat stand side by side. Mark a few lines and ask
   about them; take back one place, one file or a whole turn. The inspector shows every model call, tool and cent of a turn on a timeline, and
   `Ctrl+K` finds anything. What a creature makes opens on the canvas beside the chat, and a small figure acts out what each one is doing.
2. **[A team that talks](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-teams).** Every creature can start helpers, open channels and lead the team it made. A channel is a chat room: who
   is named reads at once, the others later. Open a creature inside the graph and talk with it there. `/bud` makes one creature two, to try
   a second way. Finished work comes to you as one card, and your yes runs exactly what stands on it.
3. **[Your Claude Code or Codex walks in](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-symbionts).** Paste one text into an agent you already use, and it takes a seat in a team, or
   looks after all of KT. It stays in its own window, with its own login. ChatGPT works in folders you choose after one **Allow**.
4. **[It works where the work is](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-where).** The creature, the conversation and your keys stay here, while its commands and files are on a server
   over SSH or in a container, with nothing installed there. One team can work on several computers. On a desktop of its own a
   creature uses programs while you watch, and **Take over** gives you the mouse.
5. **[While you are away](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-away).** A Gems is a creature that wakes by itself, at least once a day, does what it finds to do in your projects, and
   tells you, in Discord, Telegram and QQ too. `/goal` works until the goal is reached, `/persistent` keeps an eye on something without an
   end. When the service of a model is down, a creature waits and asks again, for up to three hours.
6. **[From wherever you are](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-anywhere).** Scan a QR code, and your phone has your KT, from outside too. On Android you answer in the notification,
   and KT also runs on the phone itself. Speak instead of typing. The terminal has the team, the graph and every setting, and VS Code shows the
   whole of KT.
7. **[Raise one of your own](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-raise).** Say in one sentence what it shall do. The keeper writes it and tries it out, and you compare two
   generations on the same question.
8. **[Models and money](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-models).** Subscriptions, keys and the model servers on your computer are on one page. Models that draw and models that hear
   are chosen the same way. You see what each answer costs, and set a limit in dollars for a creature and all it starts.
9. **[For those who build](https://terrarium.kohaku-lab.org/en/whats-new/3.0#hl-build).** Karyo, the kernel of KT, is a library of its own, for Python, TypeScript, Rust and C. The composition
   algebra has lists, rounds, time limits and typed answers.

It is faster too: a session of 3,000 entries is back in 0.76 seconds instead of 21.6. [All numbers, also those that got worse](https://terrarium.kohaku-lab.org/en/whats-new/3.0#performance)

## Before you update

**From 3.0.0rc1**, just update. This is [what changed since](#since-300rc1).

**From 2.x**, know these first:

- **Update soon** if your server has user accounts: [why](#security).
- **Wait** if you need the old view with movable panels, or have a worker that you cannot update yet: its creatures do
  not answer a 3.0 host.
- **Your sessions stay.** 3.0 writes a new file beside each old one, so you can [go back](#sessions).
- **`kt` alone opens the terminal interface.** The window is `kt app`.
- **A KT without a login refuses requests that come through a tunnel or under a public name, and pages of other
  websites**, until you [allow them](#servers). Only a login protects a KT that others can reach.
- **If you wrote your own creatures**, look at them once. Limits and timers that did nothing in 2.x
  [now act](#creatures-and-configs).

Then follow [What to do](#what-to-do). With KT on one computer, steps 1, 2, 4 and 8 are enough. The rest of this page
is for looking things up; [the same list by area, with pictures](https://terrarium.kohaku-lab.org/en/whats-new/3.0#all), is on the website.

## What is new

### The page

- A new install opens a guide that finds the models you already have. A demo works without any model.
  [Getting started](../../../docs/en/guides/getting-started.md)
- New lessons lead you step by step to a creature of your own, or to KT in your own program.
  [Start here](../../../docs/en/tutorials/start-here.md)
- **Workspace:** mark lines and ask about them, or press **Fix this**. `@` names a file. What a creature changed is marked, and you can undo it
  piece by piece, or the whole turn on a card below the answer. **Changes** above the file tree lists every file that differs from the last commit, whoever changed it; a click shows both versions side by side. The terminal beside the chat opens in the creature's folder, also on a
  server. [Guide](../../../docs/en/guides/workspace.md)
- **Files named in an answer** open beside the chat, from outside the working folder too: code, documents, videos and sound. An HTML page shows and
  plays what lies beside it, and what it names by a whole path. Files of any size can be attached; before, pictures over 5 MB and other files over 10 MB were refused.
- **Reply** quotes a message, or the part of it that you selected. Charts and tables in the chat can read their data from a file.
- **`Ctrl+K`** finds sessions by what was said in them, Pearls, pages, settings and commands. Before, it was a list of commands. The **Inspector** follows
  a session while it runs. [Guide](../../../docs/en/guides/inspector.md)
- **Say what you want to see:** "put the graph beside this", "show only errors here". The creature opens it at once in the window you write in, and **Undo** takes it back. Before, you had to switch on the plugin `ui.view` and apply each proposal yourself. [Guide](../../../docs/en/guides/conversation.md#let-the-creature-show-it)
- **History** finds a session by a word that was said in it and opens it at that place. Pin sessions to keep them on top, or
  hide them. A branch from any answer has the team as it was at that moment. You can give a
  session away as one file with its pictures. [Guide](../../../docs/en/guides/sessions.md)
- A session now has **the same title in every list**: the name you gave it, else what it is about, else its first words. Before,
  the list of running sessions called it by its creature or recipe until you gave it a name, and ktui by its file.
- Hidden characters in the name of a file or a command, such as one that turns the direction of reading around, are now shown as a mark like `[U+202E]`: in the
  file tree, tabs, changes, tool calls and questions, on the page and in ktui.
- **Studio** makes a creature from a sentence, and saves what you change by itself. Say what it shall do and talk with it; when something is wrong, tell the
  keeper, who changes it and tries it out. **Compare with now** puts the creature before and after a change side by side, and you keep the
  better one. A whole team has a page there too. A password or key that it needs goes into a field and is kept with your API keys, not in the
  conversation. A creature can wake at times you set, now also on certain weekdays or days of the month, and a session can become a
  creature. [Guide](../../../docs/en/guides/raising-creatures.md)
- A program that a command left running, such as a test server, stands under the jobs with the creature that started it, and **Stop**
  ends it. ktui shows it too. After a restart KT still lists it, and `kt doctor` names it while no KT runs.
- **Voice:** press the microphone in the message box, speak, and press it again. Your words stand in the box, and you send them yourself. The
  answer to a spoken message is read aloud, any other at the press of a button. You choose the model that writes down what you say: one that you
  download to the computer KT runs on, which needs no graphics card, or a service you have a key for. A service also gets the names of your
  creatures, channels and projects with the recording. When a service takes no more
  requests for some seconds, KT waits and goes on by itself; when it is longer, it says in how many minutes you can speak again. **Talking** in both directions is experimental. When the model of a Gems does not hear, it
  gets the voice messages of chat apps as text.
  [Guide](../../../docs/en/guides/voice.md)
- The page is light, dark or as your system is (Settings → Appearance). On Windows and Linux, Traditional Chinese is
  drawn in Noto Sans TC, which comes with KT where the computer has none.
- Drag the creatures and channels of a session into an order of your own.
- Two conversations of one session side by side, and you can write in both. In the desktop app, a tab that became a window can be dragged back, and a right-click copies a picture.
- The page can be used without a mouse and with a screen reader, which reads an answer aloud paragraph by paragraph. The chat, the file tree, files and documents each keep
  a text size of their own.
- A small dragon girl acts out what each creature is doing. A right-click on her changes the look or hides
  her in the chat; Settings → Appearance turns them all off, or lets them stand still: each then shows one picture that
  changes only when something happens. Until you choose, they follow the motion setting of your system. You can use pictures of your own. The new icon of KT, in the page too, is a dragon girl on deep blue.
  The pictures of the figures are © Kohaku-Lab under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), those of Kohaku under
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/); the license of KT does not cover them.
- A browser that is too old for the page says so. It needs Chrome or Edge 97, Firefox 104, or Safari 16.4 (iPhone and iPad: iOS 16.4), or newer.
- The conversation of a sub-agent names the creature that gave it its task, and says who wrote each line: the creature, you or KT.
- The page, and now the terminal too, `kt` and its help included, speak English, Traditional and Simplified Chinese, Japanese, Korean and German.
  So does the tip at the icon in the tray now. A few places are still English, such as the log.

**VS Code:** the extension was written anew. It shows this page, starts KT when needed, and knows the lines you marked.
[Guide](../../../docs/en/guides/vscode.md)

### Teams and machines

- Every creature now has all the tools to manage the team below it; the creatures you add yourself manage the whole graph, as before. How many
  creatures a helper may have below it is limited: 16 for each one of the first generation, then 8, 4, 2, 1. You can change the numbers. A
  creature you add yourself has no limit.
- A creature sends its result to the one that made it, and that one is told when a helper ends without an answer.
- `/bud` makes two of a creature, also in the middle of its work. Both know the conversation so far, and each reads what the other
  was asked. They stay in the session and the project it began in. In a Git project the second one works in a copy,
  which goes away with it when nothing would be lost. [Guide](../../../docs/en/guides/become-two.md)
- On the graph, a click opens the chat of a creature inside its card. Who waits for you has an amber frame.
- Channels are chat rooms: beside the list of members there are now `@` mentions, replies and decisions that you find again. You can stop one creature
  there while the others go on. Beside a creature's name stands the model that wrote the message.
- **Save this team…** in the menu of a session keeps a team, and **New session** offers it from then on.
- **Let other machines join** in Settings → Machines is one switch. **Copy command** still gives the line for the other
  computer, where KT has to be installed.
- **A computer in another network** joins without an open port or a VPN: Settings → Machines → **From another network** → **Open** shows a line for the other computer, both show the same number, and one press lets it in. Each has a key of its own and can be removed alone. Cloudflare or ngrok carries the connection and can read it. After a restart of KT, the temporary Cloudflare address (experimental) is a new one, which you give the other computer once. [Guide](../../../docs/en/guides/laboratory.md#let-a-computer-of-another-network-join)
- **Disconnect** now keeps a machine away, also after a restart, until you press **Connect again** or join again on that machine. Before, it
  was back within a moment. A machine that is away can be taken off the list; its sessions stay.
  [Guide](../../../docs/en/guides/laboratory.md#disconnect-a-machine)
- You now work on the sessions of all machines as on those of this computer. When a machine leaves, the
  rest of the team goes on, and its creatures join again when it is back. A message to a machine that is away waits and arrives once, an open
  question can be answered meanwhile, and you can still go on with its session on another machine. Gems and agents that manage KT reach them all.

**Where it works.** A creature can live here and work on another computer: on a server that you reach by SSH, in a Docker container, or on a machine
that calls KT after you pasted one line there. Its commands, files and web requests are there. The conversation, its memory and your keys stay here.
Choose the place in **New session → Where it works**, or with `kt run <creature> --at dev@vps.example:/srv/bot`. When the server
does not answer, the page says so at once and KT connects again by itself; until then commands and work on files fail, and nothing runs on this computer instead. A creature has no browser and no desktop
there, and tools of packages that do not say where they work are off. The other computer runs Linux or macOS.
[Guide](../../../docs/en/guides/work-elsewhere.md)

In the home network the connection between machines is not encrypted. A recipe still runs on one machine.
Guides: [Terrariums](../../../docs/en/guides/terrariums.md), [Laboratory](../../../docs/en/guides/laboratory.md)

### Agents from outside

- **On this computer:** ChatGPT, Claude and other agents that speak MCP read and change files and run commands, as with `kt mcp-serve` in 2.x.
  Now you set it up on the page: in Settings → Phone and remote, choose folders for them, press **Open**, and paste the address into the agent.
  You allow each one once. A folder is where an agent works, not a wall: its commands reach the rest of the
  computer. Not every ChatGPT account can add a server.
  [Guide](../../../docs/en/guides/use-from-outside.md#let-an-agent-use-this-computer)
- **In KT, as a Symbiont:** any agent with a shell joins a session, or manages the whole KT for you.
  `kt link invite` prints the text to paste. When it closes or KT restarts, it keeps its place and its open question.
  [Guide](../../../docs/en/guides/symbionts.md)
- **As a creature of KT:** `kt link add` starts Claude Code or Antigravity for you, once it is installed and signed in. [Guide](../../../docs/en/guides/connect-agents.md)

### Creatures

**Gems** read everything in your KT, start sessions, and change settings when you ask. Ask one how something
works, and a frame in the page goes around the button you need, step by step. Gems live as long as KT runs;
the desktop app stays in the tray. When KT itself runs on an Android phone, a Gems wakes only while Android lets the app run. With the package `kt-biome` they also talk in Discord, Telegram and QQ, only
with people you allow. A Gems runs commands and changes files without asking. Changes to code that it thought of itself go to a
branch of their own, `gem/<name>`; that is a rule in its prompt, and nothing enforces it. Say in your own words when one shall wake for something: every day, on Mondays and Thursdays, on
the last day of the month. Its setup says about what it will use in a month, and one matter is one message. You can have
several; they write to each other. [Guide](../../../docs/en/guides/gems.md)

**When a model does not answer**, the creature tries again by itself, for up to three hours; a Gems does not give
up. The chat has **Try now**, **Change model** and **Stop trying**. **When a service says no**, KT says what is wrong
and what helps, in your language, and a button leads to the key, the sign-in or another model. Your message is kept.
When a service has your message and is silent, the chat says so, with the time.
[Guide](../../../docs/en/guides/models-and-keys.md#when-the-model-does-not-answer)

**Memory.** Every creature now has notes without any setup, and compacting the conversation still does not change them. About 2,000 tokens of them come back
word for word by themselves; of the others the creature sees the beginning, or the name and the first line, and reads them when needed. Notes
belong to a session, to a team, or are kept for later sessions. You can read and edit them as before, and now also see what a note said before. The plugin
`agentic_memory` of `kt-biome` adds a second agent that remembers for the creature.
[Guide](../../../docs/en/concepts/modules/history-and-compaction.md#the-creatures-memory)

**A screen.** A creature uses mouse and keyboard, many steps in one call: on a Linux desktop, on an Android emulator,
or in Windows programs behind your own windows, while your mouse and keyboard stay yours. For 3D, drawing and games
there is a **second Windows seat** (experimental, needs Windows Pro or higher). Programs of a Mac, behind your windows, are
experimental too.
[Guide](../../../docs/en/guides/computer-use.md)

**A browser.** You sign in to a website once, for all creatures. They take any number of steps in one call.
[Guide](../../../docs/en/guides/browser.md)

One switch each in Settings → Computer and browser turns them on. You see both live beside the chat, on the phone too,
and can click, type and take over. On a server with accounts, both are for the creatures of administrators only.

**Sound and video.** Give a creature a recording, or let it hear what plays on its own desktop, on its phone or in
its own programs. A model that hears gets the sound, and one that watches gets the video. The others get the length, the
loudness and pictures of it. For some formats KT offers a converter to download. A button above the picture of a desktop
lets you hear it too. [Guide](../../../docs/en/guides/giving-files.md#sound-and-video)

**Pearls.** Not only pages and pictures: documents, code and videos that a creature makes open beside the chat too, and you can go
back to every version. You can edit one, or point at a place and say what should change.
[Guide](../../../docs/en/guides/canvas.md)

**Questions and finished work.** A creature asks you with one kind of card: a question, a choice, or work it hands
in for your yes, with the changes, files and pictures. You can write a remark on a line or a spot. An option may ask for a remark too, such as who pays: pick it, write, and send both.
A question
stays open until you answer, also after a restart. **For you to decide** lists those of all sessions and
opens each at the creature that asks. Beside the model you see whether a creature **asks first** or **goes ahead**, and change it for
this one.
[Guide](../../../docs/en/guides/proposals.md)

**Lower cost.** What changes during a session, such as a plugin or a new member of the team, is told at the end of the
conversation, so what the provider has cached stays valid. Compaction reads the conversation from that
cache where it costs less. A cheaper model for it can now be chosen in Settings too. **Compact while idle**, off at
first, summarizes a long conversation just before the provider's cache of it runs out, when that costs less than coming back to all of it (#827). A goal whose turns get
nothing done waits longer and longer. The plugin `budget` now also stops a creature at a sum of money that you set; a
subscription, and a model without a known price, do not count. The page now knows the prices of current models for the cost of each session and model, and `kt usage` shows what all sessions
used in the last days. [Guide](../../../docs/en/guides/cost.md)

Also: `/persistent` keeps a creature working, the commands and MCP servers that you set up for Claude Code and Codex work
here too, and MCP servers no longer hold up the start.

**MCP servers for whom you want.** A server can now be for one creature, for every creature in a session, or for every session of a project.
Before, it was in the config of a creature, or for all. In the settings of a session each creature has a list of its servers, with a switch for each.
[Guide](../../../docs/en/guides/mcp.md#for-whom-a-server-is)

### Phone and outside

- The first page of the phone now also shows what waits for you, above what runs and what you used last. Approvals, files, changes and
  history each have a page. A tablet shows two columns, made for touch, and still has Studio. With enlarged text, more than half of the room above the keyboard stays for the chat.
- In a chat on the phone, the button beside **Send** now opens what goes on there: the other creatures and channels, jobs, context and the model's settings. Closed, it shows
  small what is in it, and it turns amber when something waits for you. Before, these were spread over the title, the menu and the box.
- An answer you give without a connection waits on the phone and goes out later. If the question has ended meanwhile, KT
  says so.
- The phone can tell you that a creature waits for your answer or has finished while KT is closed there. A browser needs an
  `https` address for this, and an iPhone or iPad KT on the home screen. The Android app works with every address.
  [Guide](../../../docs/en/guides/use-from-outside.md#notifications-while-kt-is-closed)
- Settings → Phone and remote now connects any device with a QR code and a number that you compare. Before, only `kt admin` had a QR code, for the Android app. On the home screen of an
  iPhone you type a code. The ways in are the home network (not encrypted), a temporary Cloudflare address
  (experimental), your own Cloudflare domain, or ngrok. A paired device can do everything, letting in another device
  included.

**The Android app** does more now:

- **Answer on the notification:** press an option or write. The answer waits on the phone while the computer cannot be reached. What needs
  your permission, and work that is handed in, still opens in KT.
- **Files:** what creatures write on the phone is in Android's Files app, under KohakuTerrarium.
- **Share** text, links and pictures from other apps with a creature; you send them yourself. A widget shows who waits for you, a creature can
  stand on the home screen, and the quick settings have a button to write to KT.
- **The phone works for a computer:** it becomes one of its machines, and creatures run there with its files, programs and network. Whoever may
  use KT on that computer can then run commands in the KT app of the phone.
- **The phone wakes a creature** or a Gems when it begins to charge or is unplugged; while no KT runs on the phone and it does not work for a computer,
  the computer hears of it some minutes later. An NFC tag, and a place that you arrive at or leave, do it too;
  both are experimental. KT is told only the name of a place. But Android has to allow the position all the time for it, and creatures that run
  code on the phone can then read it at any time.
- **Creatures on the phone** have a skill for its sensors, position, sound, PDF files, pictures and videos. Android asks you before the first use
  of position, microphone or camera. What you allow, every creature on the phone that runs code can use; Settings show it.

Guide: [Use from outside](../../../docs/en/guides/use-from-outside.md)

### The terminal

- ktui has a new page for work, beside those for chat, graph, debug and settings (`alt+1` to `alt+5`). `ctrl+k` now goes to anything and
  `F2` answers a question; to stop a reply, press `esc` twice instead of once. `!` still runs a command. [Guide](../../../docs/en/guides/ktui.md)
- `kt setup` does what the guide of the page does. `kt resume` takes the title of a session. ktui now also lists
  the saved sessions on other machines, and names the machine on which a creature runs.
- **In scripts:** `kt run --task` gives a creature one task and ends with its answer. Now it does so for a whole team too, and has `--json` for
  programs. It takes a command or a skill too: `--task "/release 1.2"`. `kt resume --task` goes on in an old session. When that
  session is open in the page, the work is done and shown there. The guide has scripts to copy.
  [KT in scripts](../../../docs/en/guides/scripts.md)
- A mistake in a config or recipe is one sentence that names the file and the place. After a mistyped name, KT says
  which one you may have meant.

### Models

- Settings → Models now begins with the default model. 62 models stand in front, Claude Opus 5.6 and Sonnet 5.6 among them; 68 earlier ones are
  kept for old configs.
- **Pictures:** one tool draws and changes them, with the model you choose: GPT Image, Nano Banana or Grok Imagine, over a subscription or a key. It makes
  versions of one picture, up to 10 variants at once, transparent ones, and up to 8K.
- **Settings → Providers** names everything KT can be connected to: the subscriptions, each company by its name,
  and your own server. When a sign-in or a key fails, KT says why, and a button leads on. Adding another provider
  leaves your default model as it is.
- **Several keys for one provider:** give each a name and put them in order. When one has no credit left, is limited or is not accepted, KT goes on with the next one and says so in the chat. A conversation or a creature can use a key of its own first. [Guide](../../../docs/en/guides/models-and-keys.md#several-keys-for-one-provider)
- **Services that call themselves OpenAI-compatible** differ in what they accept. KT learns it from their refusals, waits
  while a local server loads its model, and says whether the address, the key or the model is wrong. A server on this
  computer or in your network needs no key.
- **Small models:** when a message is too long for one, the chat says so before you send it, and the creature reads it in
  parts.

Guide: [Models and keys](../../../docs/en/guides/models-and-keys.md)

### Installation and servers

- KT also installs with **apt, dnf and Homebrew**, and with **winget** as soon as Microsoft has accepted it. Each has two packages: `kt` for
  the terminal, and the desktop app. [Guide](../../../docs/en/guides/package-managers.md)
- A server that runs while KT is updated stays the old version. Its page and ktui now say so, and **Restart KT** on the page starts the new one; in
  a terminal it is `kt serve restart`. Do it at once after apt, dnf, pip, pipx or uv, which replace the files of the running server. `kt` from
  winget, Homebrew and the one-line install keeps each version in a folder of its own.
- **An older `kt` in the way:** when a new terminal would start another `kt` than the one you have just installed, such as an older one from pip in conda, the one-line install says so and names the command that removes it. `kt doctor` and `kt self-update` do the same.
- **`kt self-uninstall`** now works for every way of installing: it takes away the background server, the start at login and everything KT downloaded, and names
  the one command that is left when pip or a package manager installed KT. Your sessions, settings and keys still stay;
  with `--purge` they go too. On Windows the uninstaller of the desktop app does this by itself. [Guide](../../../docs/en/guides/terminal-commands.md#remove-kt-and-come-back)
- **The Windows installers** (`.exe` and `.msi`) let an open KT save its sessions before they close it, and start the servers and workers that ran
  again, also after **Cancel** or a failed installation.
  `setup.exe` is in KT's six languages, and when you remove KT, the uninstaller ends by listing what stays on the
  computer.
- After an update that started well, KT now keeps one older version; before, it kept three. Settings → Version and updates changes how many
  stay. This is about the desktop app and the one-line install.
- **The desktop app itself** is a part of its own beside the KT in it. When it has changed since the one you have, KT says so on the first page, with a button that updates it, also for an app from 2.2. With **Install on launch**, the next ones are fetched while you work and put in at the start after. [Guide](../../../docs/en/guides/desktop-app.md#updates)
- **The `kt-biome` that came with KT** is brought up to date by an update of KT, as long as you changed nothing in it. When you go back to an older KT, one that it can read comes back too.
- The creatures of a server run in **one process apart from the page**, with user accounts one for each account. The page stays quick
  while they work, and stays when that process ends. They share it, so a creature that hangs holds up the others.
- **One KT on a computer:** `kt web` opens the KT that already runs. When two do run, such as the app and `kt serve`, each Gems
  lives in one of them, and History says which sessions the other has open.
- **When GitHub or PyPI does not answer or crawls**, as in mainland China, KT takes the file from a faster place by itself and goes on where
  it stopped. This holds for the one-line install, updates, Python libraries, the browser of the creatures, the marketplace and its
  packages, and the voice model Whisper large v3 turbo. By itself KT checks each file from a mirror against a SHA-256 of the official place
  or of KT's own site. Settings → Version and updates → **Download sources** has the choices: automatic, official only, or mirrors in
  mainland China first, whose own lists may be used too. The desktop app, and the packages of apt, dnf, winget and Homebrew, still come from
  GitHub. [Guide](../../../docs/en/guides/downloads.md)
- **On a company or school network** KT now also knows the certificates of your system and the setup script of a proxy (PAC), and `kt doctor` says what it
  cannot reach. When the proxy stops `kt install`, KT names the proxy; before, it only repeated what git said. [Guide](../../../docs/en/guides/company-networks.md)
- A server can start when you log in: Settings → Startup, or `kt serve at-login on`.
- **User accounts** are switched on in the page while KT runs: Settings → Account → **Several people use this KT**. Each
  person now also has a phone, a Studio project and a work folder of their own. You can [give somebody a copy](../../../docs/en/guides/give-a-copy.md) of a
  session or a Pearl, and see and end your own logins. [Guide](../../../docs/en/guides/authentication.md)
- Settings → Security check, and `kt doctor`, list what is open or risky.

### Python and packages

**Karyo**, the kernel of KT, is a library of its own, written in Rust, for Python, TypeScript, Rust and C. It decides what comes next in the loop of an
agent; KT, or a program of yours, carries it out. [Karyo on GitHub](https://github.com/Kohaku-Lab/Karyo)

The composition algebra has lists (`.each`), rounds (`.until`), the first answer of several (`first`), time limits
(`.within`), typed answers (`.returns`), and a record of the run (`.trace`, `.stream`).
[Guide](../../../docs/en/guides/composition.md)

- The package that `kt extension new <name>` writes now works at once
  ([First Package](../../../docs/en/tutorials/first-package.md)). In the page, Studio makes a package of a creature with
  its own tools.
- A package now also installs from a zip file, and brings the other packages it needs.
  An update never throws away files you changed. When a newer one is there, KT now says so where you use the package too; it still never installs by itself.
  [Sharing a Package](../../../docs/en/tutorials/sharing-a-package.md)
- A package can bring services that hear or read aloud (`voice_services:`). [Guide](../../../docs/en/guides/custom-modules.md#voice-services)
- A package can say its options in the user's language.
  [Guide](../../../docs/en/guides/packages.md#options-in-other-languages)
- `kt validate` checks a package without a model and names each fault with file and line.
- In a config, a tool or trigger can now be given by its name alone too, like a sub-agent or plugin: `tools: [canvas]`. `class` also takes
  a function with `@kohakuterrarium.tool`.
- The HTTP API has 803 routes and 17 WebSockets, before 389 and 11. All routes of 2.2 still work, except two that listed the marketplace.
  [Routes](../../../docs/en/reference/http-routes.md)
- A project can bring its own sub-agents, one text file each in `.kt/subagents`; every creature that works there has them.
  [Guide](../../../docs/en/guides/sub-agents.md#sub-agents-of-a-project)

## What changes for you

### Sessions

- After an orderly stop or restart, a turn that was cut off still goes on by itself. After a crash, a power cut or an end by force KT asks
  first, because you may have ended it to stop just that work: the turn stands in **For you to decide** and waits for **Continue** or a message.
  In the chat, a click on the question leads to where it broke off.
- When you go on with an old session, KT writes a new file beside it, `<name>.kohakutr-v4`. The old one is not
  changed. This happens once; a very long session needs some seconds for it.
  Settings → Files lists the old files and deletes them when you say so.
- You can go back to 2.x without moving a file. It opens the old files, without what you did since. What you add
  there is not lost: 3.0 shows it as a session of its own, with "(older KT)" behind its name. Sessions that you began in
  3.0 do not open in 2.x; back in 3.0 they open again. If the desktop app itself is still from 2.2 and is set to **Install on launch**, choose
  **Notify me on launch** under Settings → Version and updates before you restart; then 2.x stays.
- Long sessions open and switch much faster, and their files are smaller. KT now writes only what is new
  and stores each branch once; before, every turn wrote the whole conversation anew, and each record also carried the numbers of all turns before it. In our test with 3,000 messages the file is 8.4 MB
  instead of 39.8, and KT needs 35 MB of memory to open it instead of 136 (up to 68 the first time, when the file is converted). Ten questions with `/btw` beside a long conversation made its file 0.08 MB larger instead of 6.1.
  When you retry the last message there, KT's own part takes 0.16 seconds instead of 2.5; the model's answer comes on top. KT also no longer stands still for more than a second while it compacts such a session.
- Some things are slower than in 2.2: setting up a team of 40 creatures takes 3.8 seconds instead of 3.0, and in a turn with one tool call KT's own part
  takes 0.06 seconds instead of 0.025. While eight creatures write at once for 13 seconds with the chat open, KT uses 1.5 seconds of processor time instead
  of 0.7. At rest without a page it uses 0.3% of one core instead of 0.14%; with the page open it is 0.5% instead of 0.9%. The browser is not in
  these numbers.
- A session file no longer holds the keys and passwords from the settings of its creatures. A file from an earlier KT is cleaned
  when you go on with it. What was written in the conversation stays, also a key that you pasted or a command printed: look through it
  before you give the file away.
- A session file from somebody else, and also a single file of your own that you take to another computer,
  starts only what is installed and set up on the computer that opens it.
  What only the file names, such as tools, plugins, MCP servers and its working folder, is listed. It is used after you
  press "Use all of it" once for that session, or start `kt resume` with `--all-parts`.

### The page and the terminal

- The older session view with movable panels is gone, with its saved layouts. There is one view with six pages,
  `Ctrl+1` to `Ctrl+6`.
- Enter goes by the keyboard: a real one sends, also in a narrow window and on a laptop with a touch screen (#840); the one on the
  screen makes a new line. Ctrl+Enter, on a Mac also Cmd+Enter, always sends (#841), and Shift+Enter always makes a new line.
  Settings → Appearance changes it for each device.
- The terminal in the page opens the shell of your account, on Windows PowerShell.
- `kt` alone and `kt resume` open ktui. The former programs are still there for one release, as `legacy-cli` and
  `legacy-tui`.
- `kt run` prints what a person needs, and its errors go to stderr. The log goes to `~/.kohakuterrarium/logs`, for 30
  days. If a script of yours reads the log from stderr, add `--log-stderr on`.
- `kt` answers in the language of your computer. A script that reads its words sets `LC_ALL=en_US.UTF-8`, or uses `--json`
  where a command has it.
- Ending or stopping a session asks only while a creature works. `kt admin show-host-token` prints the token at once.

### Names

The old names still work in configs. Models see the new ones.

| Before | Now |
|---|---|
| `scratchpad` | `memory` |
| `search_memory` | `search_history` |
| `show_app`, `canvas_image` | `canvas` |
| `grok_image_gen` | `image_gen` |
| `ask_user`, `show_card` | `ask` |
| `group_start_node`, `group_stop_node`, `group_pause_node`, `group_resume_node`, `group_kill_node` | `group_control_node` |
| `group_spawn_child` | `group_add_node` |
| `memory.embedding` in a config | `history.embedding` |

Two exceptions: a config that lists `scratchpad` keeps the former tool, on the same notes. `show_card` in a config is
left out without an error; list `ask` instead.

### Creatures and configs

- A new install asks before a creature changes something in a session that you watch. If you already have sessions,
  it stays as it was. **Allow everything, never ask again** turns the questions off for all of KT. A session that a Gems
  or an outside agent starts never asks. Creatures and sub-agents that another creature starts follow its approval and
  sandbox settings.
- **Limits in a config now act.** With `max_tokens` or `idle_timeout` under `termination:`, a creature ends when it
  reaches them and says which one. In 2.x they did little or nothing. Look at yours.
- A `budget_usd` of the plugin `cost_tracker` from `kt-biome` still holds: the plugin `budget` now keeps it, and the creature names the line
  to write in its place. One thing is different: a subscription, and a model whose price KT does not know, are not counted, so the limit
  does not stop them. [Give a model its price](../../../docs/en/guides/cost.md#give-a-model-its-price) and it counts; with a subscription,
  `turn_budget: {hard: 100}` in the same plugin limits the number of model calls. `cost_tracker` counted every unknown model at one assumed
  price.
- Every trigger without a `name` runs. Before, only the last timer of a list did, so such a creature now wakes more
  often: look at its `triggers`.
- What a config writes for effort and temperature wins over the saved default model. What you pick for a session wins
  over both.
- A tool that you turn off for a creature is off for its sub-agents too. The rules of a sandbox now hold for MCP servers, for
  sub-agents and for the commands that a tool of a package names as well, so a call that went through before may be refused. When a sandbox itself
  fails, the call is refused too, and the session says so. Before, it went through without the sandbox.
- `working_dir` of `bash` and `python` is the folder in which their commands run. When it does not exist, the
  creature does not load, and says so.
- Interactive sub-agents, `output_to: external` and the builtin sub-agent `response` are gone. A config with them still
  starts.
- A goal now goes on by itself until the creature finds it reached; KT does not check that. Stopping a reply now holds it only until your next message; before, it stayed paused until `/goal resume`;
  `/goal pause` stops it.

### Commands and files

- A `bash` or `python` call without a `timeout` moves to the background after 60 seconds. It used to be ended. A
  program that asks something gets an empty input, and ends instead of waiting.
- `grep` is much faster: over the source of KT, about 4,200 files, it took about 4 seconds and now takes less than one.
- A creature gets at most about 25,000 tokens of one answer of a tool. The rest lies in a file that the answer names.
  `max_output` in a config sets another limit.
- Files in UTF-16 or an older encoding (Big5, GBK, Shift JIS and others) are now read, and an edit keeps the encoding. SVG files are read and edited as text.
- The browser of a creature opens local and private addresses, the page of KT itself, and addresses with a login in
  them. In a sandbox, and for accounts limited to a folder, KT stays closed. `allow_host_api: false`,
  `allow_loopback: false` and `allow_private: false` close them for others.
- `web_fetch` no longer uses crawl4ai, which you can uninstall. The extra `kohakuterrarium[browser]` is gone: pip warns
  about it and installs the rest.

### Model names and waiting

- `claude`, `sonnet` and `claude-sonnet` now mean Sonnet 5.6; `opus` and `claude-opus` mean Opus 5.6. A setting that names
  a model that is gone still uses its successor.
- Opus 5.6 needs an Anthropic account with 30 days of data retention. Without it, use `anthropic/claude-opus-5.5`.
- The GPT-6 models no longer have the level `ultra`; `max` takes its place.
- When a service does not answer, a turn may take up to three hours to end with an error.
  `kt config provider outage <name> off` ends it at once. `kt run --task`, piped input and composition flows do not wait,
  unless the creature's config has `outage: true` under `controller:`.

### Servers

- **Without a login**, KT refuses requests that come through a tunnel or a public proxy or under a public name, and pages of other
  websites. You can let the website in, or say that you protect KT yourself: `kt serve tunnel allow-public`.
  None of this replaces a login: set one before others can reach your KT. The home network and a VPN are not affected.
- **The page of `kt host`, `kt-aio` and `python -m kohakuterrarium.api.main` now opens only on the computer it runs on**, until you open it:
  `--host 0.0.0.0`, or `KT_HTTP_HOST=0.0.0.0` for a system service. 2.2 opened it on every network by itself. If other computers no longer
  reach the page after the update, this is why; workers are not affected. A `kohakuterrarium-host.service` of 2.2 stays open until you run
  `sudo kt service install --host` again and restart the service; the workers connect again by themselves. A container started with
  `-p 8001:8001` stays open too. `kt service status` says who can open the page of a service.
- `KT_AUTH_MULTI_USER=true` now means that everybody has to log in. If there is no administrator yet, open the page on
  the computer of the server to create one; your sessions and Gems then belong to that account.
- Settings of the whole server need an administrator. While an account is not active, its creatures rest.
- A new password ends all other logins with a browser. API tokens and apps stay until you end them.
- After five wrong passwords, each further try has to wait longer. Nobody is locked out.
- The separate process of the creatures takes about 60 MB more memory. `KT_NODE_PROCESS=same` puts everything in one
  process as before.

### Packages and Python

- Most packages and programs written for 2.2 run as they are. What they import from KT is also found where a module has
  moved, and the log names the new place once. When a package names only KT below 3.0.0, KT tells you that
  the author has not tried it. [From 2.2 to 3.0](../../../docs/en/guides/from-2-to-3.md) shows authors what to change.
- After the update the first page, ktui and `kt run` name the packages with a newer version; one press on **Update all**, or
  `kt update --all`, brings them. If an old package uses a part that is gone, its creature starts without that part and KT
  says which package it is. Saved sessions of old packages open as before.
- `kt update` and **Update** also bring the Python libraries that a package names to the newest version it accepts, except those that KT needs itself.
  Before, only what was missing or too old for the package was installed. [Guide](../../../docs/en/guides/packages.md)
- KT needs KohakuVault 1.4.1 or newer, and Karyo. pip brings both.
- Python 3.12, 3.13 and 3.14 are tested, 3.14 now on Windows too. Python 3.15 can be used from 3.15.2 on, but the automatic tests do
  not run on it yet; 2.2 did not install there without a compiler. 3.10 and 3.11 still install, without tests.
- **A tool class without `execution_mode` now runs direct**: the turn waits for its result. Before, it ran in the
  background. If your tool works for minutes, write `execution_mode = ExecutionMode.BACKGROUND`. Functions with
  `@kohakuterrarium.tool` do not change.
- Code of a package that holds up all creatures is ended: after 60 seconds without an `await`, or after 10 minutes in one
  waiting call. The error names the line. `KT_LOOP_END_SECONDS=0` turns this off.
  [Guide](../../../docs/en/guides/custom-modules.md#leave-the-others-their-turn)
- `add_creature()` makes a privileged creature, unless you pass `is_privileged=False` or name a parent.
- Compose flows no longer read the keyboard by default; `io="config"` brings that back. A step
  whose turn failed raises an error, so `|` and `*` act on it.
- `agent.update_system_prompt(text)` adds text without a new system prompt; `replace=True` builds it anew.
- A `post_tool_execute` hook returns a result with `.output`, or nothing. What else it returns is dropped.
- **A message in a conversation never changes.** Code that sets its `content` or another field gets an error that names the way to do it:
  `conversation.change(message, content="...")`. Hooks get the messages as dictionaries of their own, as in 2.2.
- `push_event` and `push_event_sync` of the controller are gone. A plugin uses `context.inject_event(event)`, which 2.2 has too, other code
  `agent.post_event(event)`. `core.conversation.sanitize` is gone, and `sanitize_orphan_tool_calls` in a config does nothing any more.
- `context.inject_event(event)` now wakes a creature that is at rest. In 2.2 the event waited for the next turn.
  [From 2.2 to 3.0](../../../docs/en/guides/from-2-to-3.md#a-plugin-or-a-tool)

## What to do

1. **Stop KT before you update**: `kt serve stop`. If you forgot, `kt serve restart` changes over afterwards, at the same
   address. Give `--mode`, `--lab-bind` and `--lab-token` once more if you used them.
2. **Update** the way you installed it: `pip install -U "kohakuterrarium[ktui]"`, `kt self-update` after the one-line
   install, or Settings → Software in the desktop app (3.0 calls this page Version and updates).
   pip may say that `pymupdf4llm` does not fit. That does no harm to KT, and the update is complete. After pip, uv pip or pipx, about
   60 MB of libraries from 2.2 can stay behind; `kt doctor` names them and gives the command that removes them. If a program of yours in
   the same environment uses `pymupdf4llm`, install `"pymupdf4llm<2"`.
   [After an update with pip](../../../docs/en/guides/from-2-to-3.md#after-an-update-with-pip)
3. **Several machines**: update the host first, then its workers. A 2.2.7 worker still connects and its sessions can be
   read, but its creatures do not answer until it is updated.
4. **Run `kt doctor`.** `kt doctor <folder>` checks one creature or a recipe with its whole team, and names
   settings that do nothing.
5. **If you had accounts already**: make somebody an administrator with `kt admin users grant <name>`. Then check what
   each account may do.
6. **A server behind a proxy without a login**: turn accounts on in Settings → Account, on the computer of the server.
   You become the first administrator. Or start the server, then run
   `kt serve tunnel allow-public` on the same machine.
7. **A server that other computers open**: its page may be closed to them after the update.
   [This table](../../../docs/en/guides/from-2-to-3.md#a-server-that-other-computers-open) names the line that opens or closes it. Set a login before you open it.
8. **Packages**: update them. `kt-claude-code` 0.4.11 is made for 3.0; "Compact while idle" with a Claude Code login needs it.
   With Antigravity, take `kt-agy` 0.1.6.
9. **Package authors**: run `kt validate` in your package, try it, and publish a version that names 3.x.
   What to change, and one package for both: [From 2.2 to 3.0](../../../docs/en/guides/from-2-to-3.md).

Keep the old session files until you are sure that you stay on 3.0. They are the way back.

## Security

**If your server has accounts turned on, update.** In every 2.x version, some parts of the server did not ask for a
login, although accounts were required. Whoever could reach the server could read and change files on it. On a
server with workers, sessions were open too. 3.0 asks for a login on all of them.

If other people could reach such a server, change the API keys and tokens stored on it. If you cannot update now,
let only people you trust reach it.

**Without a login, websites could reach your KT.** In 2.x, a KT without a login answered every web page that was open
in your browser, also when KT was only on your own computer. 3.0 answers a page of another website only after you let
it in. The desktop app has been protected from this since 2.2.1.

3.0 also closes ways in which a signed-in user could read or change the files of others, a sub-agent could use a tool its parent
had to ask for, a creature could leave its sandbox by starting another one, and a session across machines could read
or change another session.

## Fixes

- After a crash, a session goes on without a lost call or a repeated step. A power cut may take
  the last seconds, but no message that was shown as sent. When the disk is full or away, the chat says
  so, and KT saves what is new once it can. A damaged file opens with everything that can still be read.
- After a crash, the conversation of a sub-agent is in the session too. Before, it was saved only when the sub-agent was finished.
- KT works in folders that lie very deep, and beside programs that sync or hold its files.
- What you send while the connection is away waits in its conversation and goes out by itself. The page now also notices a connection
  that has died silently, as on a phone without a network, and catches up when it is back.
- When you regenerate a turn that another message had joined, it and what follows it are there after a resume. Edit and regenerate start a creature that was
  stopped (#711). A question that you answered or closed stays closed (#818).
- Teams keep their records when they merge or split (#510). A new creature with the name of one you removed no longer
  gets its conversation (#825). Messages sent together are read as separate requests (#761).
- A fork of a session no longer writes into the session it came from. In 2.2.7 that could happen when the first session was, or had been, a team and was not running, and you connected another creature to the fork or divided its team: both conversations then stood in one file. 3.0 does not separate files that are mixed already.
- Two searches by meaning at the same time in a saved session sent its new texts to a paid embedding service (`provider: api`) twice, and one of the two failed. Now each text is sent once and both answer.
- KT no longer logs the Codex CLI out. A running creature takes a changed key at its next turn, wherever you changed it; before, only a change on the page counted.
- A conversation that is too long for the model is shortened and goes on. Replies stream with the text tool formats too.
- With a text tool format (`tool_format` other than `native`), a call could run twice when the connection broke in the middle of an answer: the model
  was asked again without hearing that the call had run. Now it is told what the call did.
- What a creature has read stays read after a restart: it can change the file without reading it again.
- When another program changes a file right after a creature has read it, the creature notices and reads it again before it writes. Before, it could
  overwrite that change.
- A session that you open again while it is still being stopped runs.
- When KT ends, it no longer waits until a creature that works on a goal has finished its reply.
- A goal or another Drive that you renamed before its first turn, while its creature was busy with something else, did not start. Now it starts when the
  creature is free. When a creature was stopped in the middle of a turn of a Drive that is not a goal, that turn counted as done. Now it gets the turn
  again after its start.
- Time limits stand still while a creature waits for your answer. Stopping a command ends everything it had started, and so does the end of KT
  while the command runs, also one by force. On Linux and macOS some of it could stay behind before.
- These now always do what is written; some did so only in part before: `doc_mode`, `exit_commands`, `env` and the type of a plugin in a creature; environment
  variables, the short form of a channel, and `output_log` in a recipe.
- When KT cannot read a settings file, the next save no longer loses what was in it. KT leaves the file alone and says so, or keeps the old
  content beside the new file, and `kt doctor` names it. In `session-summary.json`, one wrong value no longer undoes the others.
- A model preset with a slash in its name, such as `org/model`, is found by that name alone; before, its provider had to stand in front.
- User accounts now work when KT is installed with pip. When the install of a package from a folder fails, the
  version you had stays.
- Two Studio windows on two folders each save into their own, no longer both into the folder opened last. Saving a creature there keeps what was changed in its files meanwhile.
- A session that you open again goes on with its own model (#858). Before, with a default model of Claude Code or Antigravity, a creature that had used another one could come back as theirs. The thinking level of the default model now counts for new creatures (#849).
- Work on a very long session, such as going to another branch or shortening it, no longer stops the server for the others (#618).
- **macOS:** when a creature's browser is ended, KT now also checks when each process began. Before, it could in rare cases end another program, if the system had given that one the number of a browser process that was already gone. The same held for Linux older than 5.3.
- **Windows:** the server goes on answering after somebody breaks off while connecting, such as a closed tab or a phone
  that loses its Wi-Fi. Before, it could stop answering everybody until it was started again.
  On a new Windows, KT finds its updates and installs packages without git, and says when Microsoft's Visual C++ runtime is missing. Embedding
  models load with a conda or mamba Python, and file types no longer depend on the registry (#817). Pressing Ctrl+C again while a worker was just ending could give a Python error. Now it ends the worker. The list of the providers whose keys are in the keychain loses no entry any more when another program holds the file for a moment.
- **Linux and Android:** the AppImage starts, and the app installed with apt or dnf opens session files. The Android app
  builds again, and each `python` call in it has a process of its own: **Stop** and a time limit end it, and a crash ends only that call. When the part of
  the phone that shows pages is too old, the app says what to update.

## Since 3.0.0rc1

**Setup and models**

- [Settings → Providers](#models) names every company and everything else you can connect, on one page.
- What KT installs during the first setup, such as Claude Code or `kt-biome`, goes on while you do something else,
  and the ways to begin are an offer that you can close.
- A sign-in or a key that fails says why, and a button leads on.
- Connecting another provider keeps your default model.
- One provider can have [several keys](#models); KT goes on with the next one when a key is used up or limited.
- The thinking level that you chose with the default model counts for new creatures too, also for one that a creature starts. Before, they could begin at medium.
- GLM-5.4 of the GLM Coding Plan offers its thinking levels: low, high and max.
- A GPT model that you add from a service of the type `codex` uses its WebSocket, as the builtin one does. When a service answers with something that is no answer, KT shows how it begins.
- When the output limit cuts a tool call, the model is told and asked again. Before, the turn ended. An output limit that you set yourself is now also sent to a service of the type `codex` with a key.

**Files and pictures**

- An HTML page that a creature wrote shows and plays what lies beside it: styles, scripts, pictures, sound, video and data. Names by a whole path work
  too, wherever the creature may read.
- Videos and sound named in the chat play from their place, at any size.
- A photo you send is shown where KT itself runs on the phone, and stands upright.
- Large pictures in a channel are still there after the page is loaded again.

**The page**

- Light, dark or as the system; a desktop app that follows the system opens dark on a dark Windows.
- Traditional Chinese on Windows and Linux is drawn in Noto Sans TC.
- You drag the creatures and channels of a session into your own order, the same in every window, on the phone and in ktui.
- The Inspector follows a conversation while it runs.
- One **Always allow** covers every tool that changes files, and a command that only lists or reads files is not asked about.
- A new Pearl opens beside the chat, and a deleted one comes back from its card in the chat, with every version.
- What a creature says to you in a channel stands out, and its unread mark carries an `@`.
- A call that waits behind an open question says so.
- **Add to session** asks for name, creature and channels first; the rest is under **More settings**.
- While you work in another window, the figures stand still and leave the processor alone. A figure can be taken with the mouse in every act.
- An answer you give in the moment in which a session is loaded again reaches its creature.
- The workspace lists every file that differs from the last commit, and shows both versions side by side.
- In a channel, the model that wrote a message stands beside the creature's name.
- Tool calls that follow each other are folded into one line, also when you allowed some of them in between.
- In the rail, only the list of projects or running sessions scrolls; the buttons above it stay.
- The notice that one long step holds up all creatures appears only where a creature works or was just written to.
- Ask a creature to [show you something](#the-page), such as the graph beside the chat or only the errors, and it opens it in your window.
- Lists and History stay quick while long conversations run, and a command on a long one no longer holds up the others.
- A creature that only waits for work in the background is shown as waiting.
- Chinese, Japanese and Korean in code and in terminals stand in a proper font.
- Where Claude models wrote a Markdown table, they now more often answer with a chart, a table or a small calculator that you use right in the chat.

**Phone and outside**

- Messages in a channel have more room, with the face beside the name or in a column of its own.
- Enter on the screen keyboard of a phone begins a new line with every keyboard; some sent the message.
- You can give a creature pictures of your own on a KT that runs on the phone, and a long name of a session ends before the buttons beside it.
- A key pressed on a keyboard no longer lays a grey sheet over the page of the Android app.
- What creatures write on the phone is in its Files app.
- An installation on the phone goes on when you leave the app, and after the network was away or Android ended KT.
- With a VPN or a proxy on, other devices are still given the address of your real network.
- A temporary address takes up to a minute to open and says so. Pairing goes on also when this computer itself cannot
  reach the address that your phone reaches.
- Once you open KT to your home network in Settings → Phone and remote, it opens there again whenever KT starts, until you close it.

**Creatures, teams and machines**

- You choose [for whom an MCP server is](#creatures): one creature, a session, a project, or everybody. A server that
  cannot start says why at once.
- A creature can look up which models it may start another one with: those you have a key or a sign-in for, each with its options, such as the reasoning effort.
- When a creature names a model that cannot be used, nothing is started, and it is told which ones come closest. Before, naming a Codex model while you were not signed in started a creature that could not answer.
- When a turn ends while a goal is still open, the creature is told so.
- A Gems with times on both sides of midnight wakes at each of them.
- Codex joins a session from outside without an error and is woken when somebody writes to it; Claude Code is woken in whatever folder it joined. `kt-link read` can print one channel, or what the guest and one creature wrote to each other.
- Adding a creature together with a new channel no longer flashes "name already taken", and can be tried again when a step failed.
- Copies that `/bud` left in a project tidy themselves, and Settings → Files shows how much room they take.
- Joining and splitting teams keeps the conversation readable.
- When the power goes or KT is ended by force in the moment after you sent a message, the creature still reads it after the restart.
- A code you paste to sign in is taken also when a second page was opened, or the page reloaded, just as the sign-in began.
- Messages that you type quickly for a machine that is away arrive in their order. A notification that did not get through is sent again, and one that comes twice takes the place of the first without a sound.
- Lists no longer wait for a long session on another machine.
- A session that you end while its machine is away stays ended when the machine comes back.
- After a broken connection, no message stands twice in the host's copy of a session from another machine.
- A restart with long conversations takes about half the time.
- Conversations of a gigabyte and more open after the update from 2.2. You can fork a running session while its other creatures go on, a very large one too.
- A session that you open again goes on with its own model, also when the default model has since become one of Claude Code or Antigravity.
- `kt run --task` waits for a test that has a server of its own. Before, it could take the test for an idle server and end it.
- A session or creature that you removed on a slow machine leaves the lists here too.
- On Windows, creatures know how a script starts a program without a console window opening on your desktop.
- [A computer in another network](#teams-and-machines) joins with one line and a number that you compare.
- A creature knows, before it starts another one, that this one stays and keeps what it learned, and whether a message, a channel or output wiring fits best.
- A message to a member of the team on a computer that has just come back arrives.

**Installation and packages**

- The Windows setup is in six languages, and the uninstaller ends by listing what stays on the computer.
- An update of a package also brings [its Python libraries](#packages-and-python) forward.
- `kt-agy` 0.1.6: you sign in to Antigravity once for all creatures, also on Android and on Linux without a keyring.
- On a beta, KT offers newer betas until the next stable version is out.
- A download place that stays silent is given up for another.
- A KT that a package manager installed is updated by that package manager, and KT says so.
- The one-line installers speak the language of your system.
- On Windows, KT can be installed again with the one line right after it was removed; `kt self-update` shows its progress; when another program has files of KT open, KT says so.
- When a new terminal would start an older `kt`, the installer names it, and the command that removes it.
- KT says when [the desktop app itself](#installation-and-servers) is older than its release, and can put in a new one at the next start. The `kt-biome` that came with KT is brought up to date as well.
- Models of Claude Code also load when the desktop app is older than the KT in it.
- When you set up the Linux desktop in WSL and WSL is missing, KT says so and how to install it.
- An older KT that still runs beside the new one no longer breaks the lists. What was broken that way is repaired at the next start.
- After you go back to an older version, KT says that a restart is due. When a desktop app from before 3.0.0 is set to **Install on launch** and would put the newer version in again, a button changes that.

**Also repaired**

- On the phone, the sheet with a question stays open.
- What a Gems points at also appears when the page was just loading again.
- A graph in which creatures work takes less processor time in the browser.
- The digits 407 or 403 in the name of a folder, a commit or a port are no longer taken for a proxy that refuses; KT then told you to sign in to it.
- What a creature had used before `/bud` counted for both of the two. Now it counts once, for the first one.
- When ffprobe breaks off while KT looks at a sound or a video, KT asks it again. Before, the turn ended.
- Number fields in the settings take every number. Before, the browser could call 100,000 or a price with cents invalid.
- The three buttons at marked lines stay whole in a narrow column too.
- Commands that a creature starts together stand in the list newest first, as all others do.
- A video or a sound that is open beside the chat stays at its place when you click its name again. Before, it began anew.
- On Windows, KT also saves a file while another program, such as a virus scanner, has it open. Before, the save could fail after two seconds.
- `kt serve start` says at once that the server runs. Before, it could wait 30 seconds and say that the server was still starting, although it already answered.
- A creature that you remove and add again under the same name in one session finds the notes it keeps with `memory: {folder: creature}` again. Plugins that you set for its name work for it again, and it knows itself by that name.
- On Windows, another program can hold the list of the logins you allowed for a moment. KT then reads it again. Before, it could take the list for empty, and the logins in it were lost.
- A search by meaning finds its results also when another search has just begun in the same session.

## Thank you

To those who sent changes:

- @172908710 for #782, #783, #785, #786, #787, #788, #789, #790, #796, #798, #802, #805, #807 and #808
- @cyber-meow for #773, #775, #792, #793, #794, #795, #814, #815, #852 and #853
- @SLAPaper for #800
- @DNLINYJ for #825

To those whose reports and wishes are done in 3.0:

- @SLAPaper for #188, #673, #711, #715, #717, #747, #748, #769, #776, #799, #801, #803, #804, #840, #841 and #859
- @172908710 for #761, #817, #818, #821, #822, #823, #824, #826, #827, #838, #842, #843, #844, #845, #846, #847, #848, #849, #855 and #857
- @leafmoone for #777, #778, #779, #780 and #781
- @cyber-meow for #516, #618, #728, #820, #839 and #851
- @WilliamQin7 for #510
- @hulyhulyhuly for #806
- @Andy-linux for #856 and #858
- @osyven for #816
- @raullenchai for #819
- @treeleaves30760 for #556 and #626
- @vivekgupta-memcode for #387
- @xxsxdylyxx for #797
- @2233admin for #57, in part: a team works across machines, a recipe still runs on one

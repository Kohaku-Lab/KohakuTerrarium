# KohakuTerrarium 3.0

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Creatures wake by themselves and work, find their own helpers, and are with you on every device.

## Is 3.0 for you?

**For most people, yes**, and you can go back to 2.x.

- **Update soon** if your server has user accounts: [why](#security).
- **Wait** if you need the old view with movable panels, or have a worker that you cannot update yet: its creatures do
  not answer a 3.0 host.
- **From 3.0.0rc1?** This is [what changed since](#since-300rc1).

Eleven things matter. Seven are new, or go much further than in 2.x:

1. **Creatures that work without being asked.** A [Gems](#creatures) is a creature with a job of its own. It
   wakes at least once a day, does what it finds to do, and tells you what came out.
2. **KT wherever you are.** Your phone has [pages of its own](#phone-and-outside). Scan a QR code and go on
   from anywhere.
3. **Your other agents join in.** [Claude Code, Codex and others](#agents-from-outside) join a session from their own
   window, or manage the whole KT. ChatGPT works on this computer after one **Allow**.
4. **Teams with more freedom.** Creatures could start helpers before. Now they also do it on
   [other machines](#teams-and-machines), a creature can become two with `/bud`, and you set how many helpers each creature may have.
5. **A creature works where your server is.** It stays here with the conversation and your keys, while its commands and files are
   [on a server over SSH or in a container](#teams-and-machines). You install nothing there.
6. **A desktop for your creatures.** They [use programs](#creatures) while you watch, and you can take over. Their
   browser is live beside the chat too, and stays signed in. It is off until you turn it on.
7. **Work goes on.** When the service of a model is down, a creature [waits and continues](#creatures) by
   itself, for up to three hours. When KT starts again, the team is back and goes on
   where it was. Only after a crash, a power cut or an end by force does a turn that was cut off wait for **Continue**.

Four to know before you update from 2.x:

8. **Your sessions stay.** 3.0 writes a new file beside each old one, so you can [go back](#sessions).
9. **`kt` alone opens the terminal front end.** The window is `kt app`.
10. **A KT without a login refuses requests that come through a tunnel or under a public name, and pages of other
   websites**, until you [allow them](#servers). Only a login protects a KT that others can reach.
11. **If you wrote your own creatures**, look at them once. Limits and timers that did nothing in 2.x
    [now act](#creatures-and-configs).

Then follow [What to do](#what-to-do). With KT on one computer, steps 1, 2, 4 and 8 are enough. The rest of this page
is for looking things up.

## What is new

### Creatures

**Gems** read everything in your KT, start sessions, and change settings when you ask. Ask one how something
works, and a frame in the page goes around the button you need, step by step. Gems live as long as KT runs;
the desktop app stays in the tray. When KT itself runs on an Android phone, a Gems wakes only while Android lets the app run. With the package `kt-biome` they also talk in Discord, Telegram and QQ, only
with people you allow. For QQ, KT says which of the two values from q.qq.com is wrong. A Gems runs commands and changes files without asking. Changes to code that it thought of itself go to a
branch of their own, `gem/<name>`; that is a rule in its prompt, and nothing enforces it. Say in your own words when one shall wake for something: every day, on Mondays and Thursdays, on
the last day of the month. Its setup says about what it will use in a month, and one matter is one message. You can have
several; they write to each other. [Guide](../../../docs/en/guides/gems.md)

**When a model does not answer**, the creature tries again by itself, for nearly three hours; a Gems does not give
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
experimental too, and [one person has used them on a Mac of their own so far](#not-tried-on-the-real-thing-yet).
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

### Teams and machines

- Every creature now has all the tools to manage the team below it; the creatures you add yourself manage the whole graph, as before. How many
  creatures a helper may have below it is limited: 16 for each one of the first generation, then 8, 4, 2, 1. You can change the numbers. A
  creature you add yourself has no limit.
- A creature sends its result to the one that made it, and that one is told when a helper ends without an answer.
- `/bud` makes two of a creature, also in the middle of its work. Both know the conversation so far, and each reads what the other
  was asked. They stay in the session and the project it began in. [Guide](../../../docs/en/guides/become-two.md)
- On the graph, a click opens the chat of a creature inside its card. Who waits for you has an amber frame.
- Channels are chat rooms: beside the list of members there are now `@` mentions, replies and decisions that you find again. You can stop one creature
  there while the others go on.
- **Save this team…** in the menu of a session keeps a team, and **New session** offers it from then on.
- **Let other machines join** in Settings → Machines is one switch. **Copy command** still gives the line for the other
  computer, where KT has to be installed.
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
[Not tried in every case yet](#not-tried-on-the-real-thing-yet). [Guide](../../../docs/en/guides/work-elsewhere.md)

This was tried with a Windows PC and a MacBook; [some cases are still open](#not-tried-on-the-real-thing-yet). In the home network the connection between machines is not encrypted. A recipe still runs on one machine.
Guides: [Terrariums](../../../docs/en/guides/terrariums.md), [Laboratory](../../../docs/en/guides/laboratory.md)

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

**The Android app** does more now. All of it was [tried in an emulator only](#not-tried-on-the-real-thing-yet).

- **Answer on the notification:** press an option or write. The answer waits on the phone while the computer cannot be reached. What needs
  your permission, and work that is handed in, still opens in KT.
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

### Agents from outside

- **On this computer:** ChatGPT, Claude and other agents that speak MCP read and change files and run commands, as with `kt mcp-serve` in 2.x.
  Now you set it up on the page: in Settings → Phone and remote, choose folders for them, press **Open**, and paste the address into the agent.
  You allow each one once. A folder is where an agent works, not a wall: its commands reach the rest of the
  computer. Not every ChatGPT account can add a server.
  [Guide](../../../docs/en/guides/use-from-outside.md#let-an-agent-use-this-computer)
- **In KT, as a Symbiont:** any agent with a shell joins a session, or manages the whole KT for you.
  `kt link invite` prints the text to paste. When it closes or KT restarts, it keeps its place and its open question.
  [Guide](../../../docs/en/guides/symbionts.md)

### The page

- A new install opens a guide that finds the models you already have. A demo works without any model.
  [Getting started](../../../docs/en/guides/getting-started.md)
- New lessons lead you step by step to a creature of your own, or to KT in your own program.
  [Start here](../../../docs/en/tutorials/start-here.md)
- **Files:** mark lines and ask about them, or press **Fix this**. `@` names a file. What a creature changed is marked,
  and you can undo it piece by piece. A file outside the working folder that a creature names opens too.
- **History** finds a session by a word that was said in it and opens it at that place. Pin sessions to keep them on top, or
  hide them. A branch from any answer has the team as it was at that moment. You can give a
  session away as one file with its pictures. [Guide](../../../docs/en/guides/sessions.md)
- A session now has **the same title in every list**: the name you gave it, else what it is about, else its first words. Before,
  the list of running sessions called it by its creature or recipe until you gave it a name, and ktui by its file.
- Hidden characters in the name of a file or a command, such as one that turns the direction of reading around, are now shown as a mark like `[U+202E]`: in the
  file tree, tabs, changes, tool calls and questions, on the page and in ktui.
- **Studio** makes a creature from a sentence, and saves what you change by itself. Say what it shall do and talk with it; when something is wrong, tell the
  keeper, who changes it and tries it out. **Compare with now** puts the creature before and after a change side by side, and you keep the
  better one. A password or key that it needs goes into a field and is kept with your API keys, not in the
  conversation. A creature can wake at times you set, now also on certain weekdays or days of the month, and a session can become a
  creature. [Guide](../../../docs/en/guides/raising-creatures.md)
- A program that a command left running, such as a test server, stands under the jobs with the creature that started it, and **Stop**
  ends it. ktui shows it too. After a restart KT still lists it, and `kt doctor` names it while no KT runs.
- **Voice:** press the microphone in the message box, speak, and press it again. Your words stand in the box, and you send them yourself. The
  answer to a spoken message is read aloud, any other at the press of a button. You choose the model that writes down what you say: one that you
  download to the computer KT runs on, which needs no graphics card, or a service you have a key for. A service also gets the names of your
  creatures, channels and projects with the recording. When a service takes no more
  requests for some seconds, KT waits and goes on by itself; when it is longer, it says in how many minutes you can speak again. **Talking** in both directions is experimental. When the model of a Gems does not hear, it
  gets the voice messages of chat apps as text. [Tried with recordings only](#not-tried-on-the-real-thing-yet).
  [Guide](../../../docs/en/guides/voice.md)
- Two conversations of one session side by side, and you can write in both. In the desktop app, a tab that became a window can be dragged back, and a right-click copies a picture.
- The page can be used without a mouse and with a screen reader, which reads an answer aloud paragraph by paragraph. The chat, the file tree, files and documents each keep
  a text size of their own.
- A small dragon girl acts out what each creature is doing. A right-click on her changes the look or hides
  her in the chat; Settings → Appearance turns them all off, or lets them stand still: each then shows one picture that
  changes only when something happens. Until you choose, they follow the motion setting of your system. The new icon of KT, in the page too, is a dragon girl on deep blue.
  The pictures of the figures are © Kohaku-Lab under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), those of Kohaku under
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/); the license of KT does not cover them.
- A browser that is too old for the page says so. It needs Chrome or Edge 97, Firefox 104, or Safari 16.4 (iPhone and iPad: iOS 16.4), or newer.
- The conversation of a sub-agent names the creature that gave it its task, and says who wrote each line: the creature, you or KT.
- The page, and now the terminal too, `kt` and its help included, speak English, Traditional and Simplified Chinese, Japanese, Korean and German.
  So does the tip at the icon in the tray now. A few places are still English, such as the log.

**VS Code:** the extension was written anew. It shows this page, starts KT when needed, and knows the lines you marked.
[Guide](../../../docs/en/guides/vscode.md)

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

- Settings → Models now begins with the default model. Claude Opus 5.6
  and Sonnet 5.6 are built in.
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
- **`kt self-uninstall`** now works for every way of installing: it takes away the background server, the start at login and everything KT downloaded, and names
  the one command that is left when pip or a package manager installed KT. Your sessions, settings and keys still stay;
  with `--purge` they go too. On Windows the uninstaller of the desktop app does this by itself. [Guide](../../../docs/en/guides/terminal-commands.md#remove-kt-and-come-back)
- **The Windows installers** (`.exe` and `.msi`) let an open KT save its sessions before they close it, and start the servers and workers that ran
  again, also after **Cancel** or a failed installation.
- After an update that started well, KT now keeps one older version; before, it kept three. Settings → Version and updates changes how many
  stay. This is about the desktop app and the one-line install.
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
- A project can bring its own sub-agents, one text file each in `.kt/subagents`; every creature that works there has them.
  [Guide](../../../docs/en/guides/sub-agents.md#sub-agents-of-a-project)

### Not tried on the real thing yet

These are built and tested against stand-ins. If you use one of them, you are among the first:

- **Several computers joined, in part.** Tried with a Windows PC as host and a MacBook in one home network, connected through SSH, with
  scripted answers: nothing was lost and nothing came twice. Not tried: a laptop that is closed and opened again, another Wi-Fi, the
  question of the Windows firewall, a real Linux computer as the other one, a real model, and many hours.
- **Working on another computer:** tried from a Windows PC with containers, over SSH with an ARM Linux computer in the same home network, and with that
  computer and a Mac that connect to KT themselves, the Linux one also through a temporary Cloudflare address, all with scripted answers. A real model
  (Sonnet 5.6 through Claude Code) worked for nine turns in a container on the same computer, over SSH; when the connection was cut in the middle of a command,
  it did not start the command again and asked what had been done. Not tried: a rented server or any other far away, a Mac over SSH, and a machine that connects
  through the home network address, ngrok or your own Cloudflare address.
- **A Gems over many days.** Whether it finds useful work each day is not known yet.
- **Large teams.** With real models, about three creatures at work for some ten minutes.
- **Programs of a Mac:** a script has tried TextEdit, Calculator, Terminal and Safari with macOS 15 and 26 on GitHub's Macs, and one person has
  used it on a Mac of their own. Other Macs, and the sound of a Mac, are open.
- **Telegram and QQ:** written after their documentation, not tried with a real bot. Discord was.
- **ChatGPT on this computer:** the new way in was not tried with a real ChatGPT account.
- **Notifications while KT is closed:** not received yet on a real Android phone, iPhone or iPad.
- **Screen readers:** heard with Orca on Linux, not with NVDA, VoiceOver or TalkBack.
- **Linux desktops for creatures** on computers with an ARM processor.
- **The Android emulator** on Linux and on a Mac.
- **Sound and video:** no real model has been given any yet. Hearing a desk was tried on Docker, WSL, Linux and the Android emulator, not on a
  real phone or a Mac.
- **Compact while idle:** tried with Claude Haiku through Claude Code and its real cache, with a shortened wait. The full wait, and API keys of
  Anthropic or OpenAI, were not tried.
- **Pictures with a key:** drawing with an API key of OpenAI, Gemini, OpenRouter or xAI follows their documentation and was tried against
  stand-ins only. With a ChatGPT sign-in the model names `gpt-image-2.6-flare` and `gpt-image-2.5-…` are not confirmed.
- **vLLM:** KT follows its documentation. Ollama and llama.cpp were tried with small models.
- **Studio and the graph on a tablet**, pinching and drawing lines included: used with imitated touch only, not on a real touch screen. The iPad was only
  imitated in a browser.
- **Voice:** tried with recordings on Windows only, most of them made by a computer and ten of a person, not on a Mac or on Linux. Nobody has spoken
  into a microphone directly yet, of the services only Groq was tried with a real key, and nobody has
  listened to the reading. Talking was tried only in a browser on a computer, not on a phone or in the app.
  Voice messages of chat apps were not tried with a real message.
- **The new parts of the Android app:** notifications with answers, sharing, the widget, the phone as a machine, and waking by the charger or a place were
  tried in an emulator only. No real NFC tag was used.
- **The Android app:** pairing with the camera, saving files and adding photos were tried in an emulator only.
- **`python` in the Android app:** tried in the emulator with Android 9, 15 and 16, not on a real phone.
- **Enter with a real keyboard on a touch device:** tried on Android only, not on a Windows laptop with a touch screen, an iPad or an iPhone.
- **Downloads from mirrors:** tried from end to end on Linux in a closed-off test network, on Windows only in parts, on a Mac not at all,
  and by nobody in China yet.
- **Company networks:** the Windows installer behind a real proxy, and a proxy that asks for the Windows account.
- **Japanese, Korean and German:** no native speaker has read the texts yet.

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
  3.0 do not open in 2.x.
- Long sessions open and switch clearly faster, most of all on a phone, and their files are much smaller. KT now writes only what is new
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
| `ask_user`, `show_card` | `ask` |
| `group_start_node`, `group_stop_node` | `group_control_node` |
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
- When a service does not answer, a turn may take nearly three hours to end with an error.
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
- KT needs KohakuVault 1.4.1 or newer, and Karyo, the library that decides what comes next in a turn. pip brings both.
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
- **macOS:** when a creature's browser is ended, KT now also checks when each process began. Before, it could in rare cases end another program, if the system had given that one the number of a browser process that was already gone. The same held for Linux older than 5.3.
- **Windows:** the server goes on answering after somebody breaks off while connecting, such as a closed tab or a phone
  that loses its Wi-Fi. Before, it could stop answering everybody until it was started again.
  On a new Windows, KT finds its updates and installs packages without git, and says when Microsoft's Visual C++ runtime is missing. Embedding
  models load with a conda or mamba Python, and file types no longer depend on the registry (#817).
- **Linux and Android:** the AppImage starts, and the app installed with apt or dnf opens session files. The Android app
  builds again, and each `python` call in it has a process of its own: **Stop** and a time limit end it, and a crash ends only that call. When the part of
  the phone that shows pages is too old, the app says what to update.

## Since 3.0.0rc1

New:

- You choose [for whom an MCP server is](#creatures): one creature, a session, a project, or everybody.
- An update of a package also brings [its Python libraries](#packages-and-python) forward.

Repaired:

- Lists no longer wait for a long session on another machine.
- A session that you end while its machine is away stays ended when the machine comes back.
- On the phone, the sheet with a question no longer closes by itself.
- What a Gems points at also appears when the page was just loading again.
- A graph in which creatures work takes less processor time in the browser.
- Two searches by meaning at the same moment pay a service only once. In rc1 it could still be twice.
- When a turn ends before a goal is reached, the creature is told that the goal is still open.

## Thank you

To those who sent changes:

- @172908710 for #782, #783, #785, #786, #787, #788, #789, #790, #796, #798, #802, #805, #807 and #808
- @cyber-meow for #773, #775, #792, #793, #794, #795, #814 and #815
- @SLAPaper for #800
- @DNLINYJ for #825

To those whose reports and wishes are done in 3.0:

- @SLAPaper for #188, #673, #711, #715, #717, #747, #748, #769, #776, #799, #801, #803, #804, #840 and #841
- @172908710 for #761, #817, #818, #821, #822, #823, #824, #826 and #827
- @leafmoone for #777, #778, #779, #780 and #781
- @cyber-meow for #516, #728 and #820
- @WilliamQin7 for #510
- @hulyhulyhuly for #806
- @osyven for #816
- @raullenchai for #819
- @treeleaves30760 for #556
- @vivekgupta-memcode for #387
- @xxsxdylyxx for #797
- @2233admin for #57, in part: a team works across machines, a recipe still runs on one

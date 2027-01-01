---
title: What is in KT
summary: Everything KohakuTerrarium 3.0 has, by area, one line each, with what is new or changed since 2.2 and the guide for it.
tags:
  - overview
  - features
---

# What is in KT

KohakuTerrarium (KT) is a home for agents. An agent in it is called a **creature**: it has a model, tools, a
working folder and a conversation with you. Several creatures that talk with each other are a **team**, and KT shows a team
as a graph that changes while it works. You reach the same KT from a browser, the desktop app, a terminal, VS Code or a
phone, and creatures work on your computer, on other computers, on a server or on a screen of their own.

This page lists what there is, one line each. A link leads to the guide.

- `new` came with 3.0.
- `changed` was there in 2.2 and does clearly more now.
- Without a mark it was there before.

| Area | What you find there |
|---|---|
| [The interface](#the-interface) | Chat, rooms, graph, workspace, terminal, inspector, canvas, Studio, settings |
| [Other ways in](#other-ways-in) | Desktop app, phone, VS Code, the terminal interface, the command `kt` |
| [What a creature can do](#what-a-creature-can-do) | Tools, sub-agents, plugins, memory, files, voice |
| [Models](#models) | Subscriptions, keys, local servers, prices |
| [Teams](#teams) | Channels, wires, helpers, one becomes two |
| [Work that goes on by itself](#work-that-goes-on-by-itself) | Goals, times, Gems, chat apps |
| [Other agents](#other-agents) | Claude Code, Codex, ChatGPT, MCP in both directions |
| [Where creatures work](#where-creatures-work) | Other computers, servers, containers, screens, a browser |
| [Servers and people](#servers-and-people) | One KT for several people, addresses, security |
| [Install, update, move](#install-update-move) | Every system and package manager |
| [Build with KT](#build-with-kt) | Packages, Python, pages of your own, HTTP |

## The interface

One page, the same in the browser and in the [desktop app](guides/desktop-app.md). A tour:
[Find your way around](guides/interface.md).

<img class="when-light" src="pictures/chat-window-light.webp#gh-light-mode-only" alt="KT with a session open: projects and sessions at the left, a team of three creatures, the conversation, and a page they made beside it" width="800">
<img class="when-dark" src="pictures/chat-window-dark.webp#gh-dark-mode-only" alt="KT with a session open: projects and sessions at the left, a team of three creatures, the conversation, and a page they made beside it" width="800">

### Finding your way

- **The list at the left**: new session, Lab, History, Library, and the switch to Studio. [Guide](guides/interface.md#the-list-at-the-left)
  - **Projects** `changed`: every working folder with its sessions; drag them into an order, or a session into another project.
  - **Running**: the same sessions by what they do now: working, waiting, finished, failed.
  - **For you to decide** `new`: how many creatures wait for an answer, in all sessions.
  - **Gems** and **outside agents** `new`: a line for each, with what it does or when it wakes.
- **Tabs**: every page is a tab. [Guide](guides/interface.md#tabs)
  - **Split**: drag a tab to an edge and the page is divided, as often as you like.
  - **A window of its own** `changed`: drag a tab out of the desktop app, and back in.
- **Ctrl+K** `changed`: one search over sessions and what was said in them, pearls, Gems, settings and commands. [Guide](guides/interface.md#search-and-commands-ctrlk)
- **Lab**, the first page: a tile for each running session with a live drawing of its graph. [Guide](guides/interface.md#lab)
  - **What was used since your last visit** `new`: money and tokens in one line, by session on a click.
  - **Stats** `changed`: tokens and money by model, calls, latency, disk, the state of each provider.
- **Keyboard and screen reader** `changed`: every page works without a mouse. [Guide](guides/keyboard.md)
- **Lessons** `new`: a tutorial in a practice folder, and nine short ones that frame the button to press on the page itself.
- **Bars over the page** `new` when KT does not answer, the disk is full or another version was installed, each with what to do.
- **Addresses** `new` such as `/?open=settings/models` that open a place of the page.
- **Six languages**: English, 繁體中文, 简体中文, 日本語, 한국어, Deutsch.

### A new session

- **One creature or a team**, from what is installed, a folder of yours or `@package/…`. [Guide](guides/conversation.md#start-one)
- **Where it works** `changed`: this computer, another one with KT, or `new` a server over SSH or a container.
- **Practice folder** `new`: a few files where nothing can go wrong.
- **A creature with a clock** `new` says before the start when it wakes next.
- **Later you add** a creature, a whole team, a channel, or a config typed as YAML; `new` Claude Code, Codex and others.

### A conversation

[Guide](guides/conversation.md)

- **The text**
  - Markdown, tables, code with colours, formulas, Mermaid diagrams, the thinking of the model.
  - **Pictures and diagrams open large** `changed`, with zoom, copy and save.
  - **A file named in an answer is a link** `new` and opens beside the chat at its line.
  - **Edit and send again, Regenerate**, with arrows between the versions.
  - **Reply to one message** `new`, or to a part of it.
  - **Go on from here in a new session** `new`, from any answer.
- **Tool calls**: one line each, open for input and output; several fold into one.
  - **Differences** `new`: the lines before and after, right in the call.
  - **Undo** `new`: one place, one file, or everything a turn changed; **Redo** too.
  - **Move to background** while a command runs.
- **The message box**
  - Attach files by button, paste or drop; `changed` any kind and any size.
  - Write while the creature works: messages wait in line, or go **now**.
  - **`@`** `new` names a file or a creature. **`/`** `changed` lists commands and skills.
  - **Model**: change it in the middle of a conversation, with its effort and speed.
  - **Ask me first / Go ahead** `new`: whether this creature asks before changes.
  - **Context meter**, **Compact**, **Clear**.
  - **Microphone** `new`: speak into the box. [Voice](guides/voice.md)
  - **Stickers** `new`: 71 drawn ones. [Stickers](guides/stickers.md)
- **Two conversations side by side** `new`.
- **Settings of the session**: the model of every creature in one table, tools and plugins, the folder, environment variables, `changed` set times, `new` MCP servers. [Guide](guides/conversation.md#settings-of-the-session)
- **`/btw`**: a question on the side that knows the conversation and leaves it alone.
- **Interactive answers**: creatures draw tables, charts, forms, quizzes and timers into the chat; `changed` straight from CSV and JSON files. [Chat widgets](guides/chat-widgets.md)
- **When something stops** `new`, the chat says why and offers the way on: continue, more money, another model, the key.
- **A figure on the message box** `new` acts out what the creature does; 19 looks, or your own pictures. [Pictures](guides/settings.md#the-pictures-of-creatures)

### Channel rooms

- **A channel as a chat room** `changed`: faces, names, days, who joined and left. [Guide](guides/channel-rooms.md)
- **`@name`, `@all`, answers with a quote** `new`.
- **Who reads at once and who later** `new`, for each member.
- **Decisions** `new`: mark a message as decided; the list stands at the side. **Search** `new` in the room.

### Beside the chat

- **The dock**: small windows over the chat; pin one and it stays beside the text. [Guide](guides/conversation.md#the-dock)
  - Usage, creatures, channels, jobs, canvas, tools and plugins, search.
  - **Drives** `changed`: goals and tasks a creature keeps at.
  - **Memory** `changed`: the notes of a creature, to read and to change.
  - **What a command left running** `new`, such as a test server, with a button to end it.
- **The side view**: one thing beside the chat, as wide as you like: a file, the canvas, a sub-agent, the graph, a terminal, a screen. [Guide](guides/conversation.md#the-side-view)
  - **Any file named in the chat** `new`: code, Markdown, PDF, picture, video, sound.
  - **The screen a creature works on** `new`, live, with **Take over**. [Computer use](guides/computer-use.md)

### The graph

[Guide](guides/graph.md)

- **Four live views** of a team: **Network**, **Flow**, **Spawn tree**, **Bus**. All of them can be edited.
- **Open a creature or a channel inside the drawing** `new` and talk there, several at once.
- **Pull a line from port to port** `changed`: two creatures hear each other, or one gets the answers of the other. You are told what it does before you let go.
- **On a card**: chat, stop, start, remove, model, tokens; `new` become two, give back, keep it as a creature of your own.
- **One session or all of them**, grouped by session or machine, with search and minimap.

### The workspace

[Guide](guides/workspace.md)

- **Files, editor and chat side by side.**
- **File tree** `changed`: new, rename, upload, download, delete; marks on what a creature changed.
- **Editor**: the one of VS Code (Monaco), with tabs, search and colours for more than 20 languages. Markdown also as rich text.
- **Lines a creature changed** `new`: who changed them, what stood there, Undo.
- **Ask about lines** `new`: mark some and press **Ctrl+I**; **Fix this** and **Explain** are sent at once.
- **Pictures, PDF, video, sound and HTML** `new` open in a tab too.

### The terminal

- **A real shell in the creature's folder**, beside the chat. [Guide](guides/terminal-in-the-page.md)
- **Where the creature works**: on another machine, and `new` on a server or in a container.

### Inspector and saved sessions

[Guide](guides/inspector.md)

- **Inspector**: the whole record of a running session beside its chat: calls, tokens, context, cost.
- **Trace**: every turn on a timeline with its model, tool and sub-agent calls; each opens to its input, output and tokens.
- **Cost** by turn and creature; **Find** by words or meaning; **Diff** between two sessions; the **tree** of forks.
- **History** `changed`: every saved session, found by what was said in it.
- **Export** as Markdown, HTML or JSONL; `new` as one file that opens in another KT.
- **Status**: creatures, channels, drives, jobs and context of a session on one page; `new` every compaction with its summary.
- **Debug**: events, logs, tool calls, and the system prompt exactly as the model gets it.

### What waits for you

[Guide](guides/proposals.md)

- **One list over all sessions** `new`: approvals, questions, finished work, goals that stopped.
- **Approval of a call** `changed`: the whole command, the folder and the machine; once, for this session, or never again.
- **Questions** `changed` with choices, a folder to pick, and always your own words.
- **Finished work to look at** `new`: files, pictures, texts and a branch as one difference. Remark on a line or a spot, leave parts out, say yes, and the calls named on the card run.

### Canvas and pearls

[Guide](guides/canvas.md)

- **What creatures make** `changed`: pages that run, documents, code, pictures and videos, shown while they are written.
- **Versions** `new`: look at an old one, compare, restore.
- **Point at a place** `new` and say what shall change there.
- **Edit it yourself** `new`; when the creature changed it meanwhile, compare the two or keep both.
- **Pearls** `new`: everything creatures made in any session, on one page, with search.

### Studio

[Guide](guides/raising-creatures.md)

- **Say what it shall do** `new`: one sentence, and the keeper builds the creature and tries it.
- **Design, keeper and trial side by side** `changed`: change it by hand or by talking, and see at once what it does.
- **Every generation is kept** `new`: go back, or let two answer the same question.
- **Parts**, a page each `changed`: tools, plugins, sub-agents, skills, MCP servers. Try a tool alone, a plugin on and off.
- **Teams** `new` raised in the same way.
- **From a conversation** `new`: a creature or a team that worked well becomes files.
- **Editors** for every kind of module, and **packages** to edit, copy from, and `new` make.

### Library and settings

- **Library**: the marketplace and what is installed; update all at once, `new` install a zip file. [Packages](guides/packages.md)
- **Settings**: everything in sections, from look to security, with a search. [Guide](guides/settings.md)
  - Appearance, notifications, `new` voice, desktop, `new` startup, `new` phone and remote, providers, models, MCP servers.
  - Tools and plugins, behaviour, `new` computer and browser, account, machines, version and updates, files, `new` security check.

## Other ways in

All of them show the same sessions of the same KT.

### Desktop app

[Guide](guides/desktop-app.md)

- **Windows, macOS and Linux**, with everything in it, Python too.
- **Tray**: who waits, what runs, a new session.
- **A key that brings KT to the front** from anywhere.
- **Windows**: sessions in windows of their own, and a small one on top that shows what creatures do.
- **Approvals answered from the notification.** Notifications of the system, keys in its keychain.
- **Files**: open a session file with a double click, a folder with the right button.
- **Keep the computer awake** while creatures work. Updates by itself.

### Phone and tablet

- **The page on a phone** `changed`: a layout of its own, with creatures, approvals, changes and files under a thumb. [Guide](guides/phone-and-tablet.md)
- **Pair by QR code** `new`: scan, compare a number, allow. [Use from outside](guides/use-from-outside.md)
  - At home, through a Cloudflare address (*experimental*), your own domain at Cloudflare, or ngrok.
- **Notifications while KT is closed there** `new`: a question, a finished answer.
- **Android app** `changed` [Guide](guides/use-from-outside.md#the-android-app)
  - The screen of your computer's KT, or KT itself on the phone, with bash and Git.
  - Answer in the notification, share into KT, a widget, a quick tile `new`.
  - Creatures use position, sensors, camera pictures and alarms of the phone when you allow it `new`.

### VS Code

- **The page of KT inside VS Code** `changed`; one button installs and starts KT. [Guide](guides/vscode.md)
- **Creatures know the open file and the marked lines** `new`. **Ask, Fix and Explain** on lines and problems `new`.
- **Lines creatures changed** are marked in the editor, with Undo `new`.

### In the terminal

- **`kt`** alone opens ktui, the terminal interface `changed`. [Guide](guides/ktui.md)
  - Five pages: chat, graph, `new` work, debug, settings.
  - **`ctrl+k`** `new` goes to anything: creatures, commands, settings, help.
  - Differences, pictures, tables and charts in the terminal. `!` runs a command, `@` names a file.
  - `/gems`, `/pearls`, `/studio`, `/machines`, `/usage` `new`: all of KT without a browser.
- **`kt attach`** joins a session that runs in a server, here or elsewhere. [Terminal commands](guides/terminal-commands.md)
- **Older interfaces**: [rich](guides/cli-multi-creature.md), textual, and plain for pipes.
- **`kt`** has 42 commands. [All of them](reference/cli.md)

### Scripts and CI

[Guide](guides/scripts.md)

- **`kt run CREATURE --task "…"`** `changed`: one task, the answer on standard output, an exit code. It waits for background work and the team.
- **`--json`** `new`: answer, tools, tokens, seconds.
- **`kt resume SESSION --task "…"`** `new`: the next task in the same conversation.
- **Ready scripts** `new`: commit message, review in GitHub Actions, nightly report.

## What a creature can do

A creature is a folder with a config and a text that says who it is. [Creatures](guides/creatures.md) ·
[Every tool](reference/builtins.md)

### The creature itself

- **What wakes it** `changed`: you, a time, a channel message, another creature, the end of a job, something that happens on a phone.
- **Write to it while it works** `changed`: it reads you at its next step. Stop it, or stop one call and let the rest go on.
- **Built on another one**: a config names a creature and writes only what is different. [Configuration](guides/configuration.md)
- **Limits of its own**: turns, tokens, seconds, silence, a word that ends it.
- **Values from the environment**, `new` or from KT's store of keys.
- **A mistake in the config** `changed` is told with its file, its line and what was probably meant.
- **A small model gets a small prompt** `new`, so that local models with little context can work.

### Tools

- **Files** `changed`: read, write, edit, several edits at once, find by name or content, Jupyter notebooks. PDF pages as text and picture.
- **Sound and video** `new`: played to a model that hears; others get length, loudness, a spectrogram and stills. [Giving files](guides/giving-files.md)
- **Commands** `changed`: bash, zsh, sh, fish, PowerShell, Python. A long one goes on in the background by itself.
- **Web** `changed`: search (DuckDuckGo, ChatGPT, DeepSeek) and read pages.
- **A real browser** `changed`: Chromium, Chrome or Edge, with logins that stay. [Browser](guides/browser.md)
- **A screen, mouse and keyboard** `new`. [Computer use](guides/computer-use.md)
- **Canvas** `changed`, **pictures** `changed` (up to 8K, variants, versions), **videos** (up to 15 seconds).
- **Ask** `changed`: questions and finished work for you, also without waiting.
- **Notes, history, skills, MCP, timers, its team**: more tools, each in its own part below.
- **Tools of your own** from a Python function. [Custom modules](guides/custom-modules.md)

### Sub-agents, skills and commands

- **Sub-agents**: `explore`, `critic`, `fork`, `summarize` and your own; read along and write to one that works. [Guide](guides/sub-agents.md)
  - **One Markdown file for a project** `new`, in `.kt/subagents/`.
- **Skills**: `SKILL.md` folders of the creature, the project, your home or a package. Those of Claude Code and Codex are used where they lie.
- **Slash commands**: 34, in six languages. [List](reference/builtins.md#user-commands)

### Plugins

Switched on and off while a creature runs. [Guide](guides/plugins.md) · [Reference](reference/builtin-plugins.md)

- **Asking before changes** `changed`: once, for the session or for good; reading is never asked about. [Guide](guides/asking-before-changes.md)
- **Budget**: a limit in turns, seconds and calls, `new` in dollars over the whole team. [Cost](guides/cost.md)
- **Sandbox**: which files, hosts and commands are allowed; `new` it holds for helpers and MCP servers too.
- **Repeat guard**: ends a call that fails the same way again and again.
- **Your own**: change, refuse or watch every model call and tool call. [Hooks](reference/plugin-hooks.md)

### Memory and long conversations

- **Notes** `changed`: come back word for word after a summary; `new` for the session, the team or later sessions. [Guide](concepts/modules/history-and-compaction.md)
- **Compaction** `changed`: a summary takes the place of old messages while the creature works on. Your own words and exact values stay. [Guide](guides/sessions.md#compaction)
- **Search in its own history** `changed`: by words, by meaning or both, in Chinese, Japanese and Korean too. [Guide](guides/history-search.md)
- **Agentic memory** `new`: a second agent remembers and speaks up when it matters. In the package `kt-biome`.

### Sessions

[Guide](guides/sessions.md)

- **One file for each session** with everything said, done and spent; you go on with it whenever you like, `new` on another machine too.
- **Pin, archive, rename, search, export, compare.**
- **A deleted session can be brought back** `new` for 30 days. [Guide](guides/sessions.md#when-you-deleted-a-session)
- **Give a copy** `new` to another account of the same KT. [Guide](guides/give-a-copy.md)
- **A session from elsewhere** `new` uses only what is installed here until you allow the rest.
- **Keys stay out of the file** `new`.

### Voice

[Guide](guides/voice.md) · all `new`

- **Speak into every message box**: written down on your own computer (Qwen3-ASR, Breeze ASR 25, Whisper) or by OpenAI, Groq, Mistral or OpenRouter.
- **Your own words**, names of creatures and projects are written right.
- **Read aloud**, and *experimental* a spoken conversation.

## Models

[Guide](guides/models-and-keys.md)

- **By a subscription**: ChatGPT, Grok, Kimi Code, GLM Coding Plan, OpenCode Go; Claude Code and Google Antigravity through their own programs.
- **By a key**: OpenAI, Anthropic, Google Gemini, OpenRouter, Xiaomi MiMo, DeepSeek, Qwen, MiniMax; `new` Kimi (Moonshot AI), Z.ai (GLM), xAI, Mistral AI, Groq, SiliconFlow, Together AI, Fireworks AI, Cerebras, DeepInfra, Hugging Face.
- **On your own computer** `changed`: Ollama, LM Studio, vLLM, llama.cpp, SGLang, MLX LM, Rapid-MLX, oMLX, KoboldCpp, TabbyAPI. A server that runs is found by itself.
- **Any other address** that speaks the OpenAI or Anthropic format.
- **Setup** `new` finds what is there, connects it and tries it with one short request.
- **Demo** `new`: five lessons without an account.
- **62 models with their settings** `changed`, and the list each provider has itself. Effort, speed and length of the cache by model; combine them in one name such as `openai/gpt-6.2-sol@reasoning=high`.
- **Another model for each job**: sub-agents, helpers, summaries, `new` pictures, hearing.
- **Models that draw** `changed`: GPT Image, Nano Banana, Grok Imagine, or your own.
- **When a service is silent** `changed`, the creature waits and asks again, for hours if need be; try now, change the model or stop.
- **Refused** `new`: no credit, a wrong key, a full plan with the time it returns, said in a sentence with what helps.
- **Prices** `new` of about 50 models with their source; give your own for others.
- **What it costs** `changed`: by answer, turn, sub-agent, creature, session, day and model. What is left of a ChatGPT or Grok plan. [Cost](guides/cost.md)

## Teams

[Guide](guides/terrariums.md)

- **A graph that changes while it works**: connect two teams and they are one, cut a line and they are two.
- **Channels** `changed`: everybody hears everything; who is named reads at once, the others when it is quiet.
- **Closed channels** `new`: only its own team lets others in.
- **Wires**: each finished answer of one creature goes to another by itself.
- **Creatures that build their own team** `changed`: spawn, stop and remove helpers, connect them, on other machines too, within limits you set.
- **Whoever gave work away is told** `new` when a helper fails or ends without an answer.
- **Become two** `new`: a twin with the whole conversation works in its own copy of the project, then gives back what it learned. [Guide](guides/become-two.md)
- **Recipes**: a team as one file; `new` a running team written down as one.
- **Ready teams** in `kt-biome`: `swe_team`, `deep_research`, `adaptive_team`.

## Work that goes on by itself

- **`/goal`** `changed`: turn after turn until the goal is reached, with limits you set. [Guide](guides/goal.md)
- **`/persistent`** `new`: work without an end; the creature sets its own next wake.
- **Set times** `changed`: every weekday at 9, on the last day of the month, every hour. [Guide](guides/configuration.md)
- **Something happens** `new`: a phone begins to charge, touches an NFC tag, arrives somewhere (*experimental*), or a script calls KT.
- **Gems** `new`: a creature that looks after your whole KT and wakes at least once a day. [Guide](guides/gems.md)
  - Sees every session and project, starts work, answers questions, keeps a list and a diary.
  - A rhythm you choose, quiet hours, **Rest today**; says before it begins what a month uses.
  - Asked "how do I …", it frames the button on your page.
- **Discord, Telegram and QQ** `new`: talk to a Gems there, privately or in a group.

## Other agents

[Which way, when](guides/connect-agents.md)

- **As a creature of your team**: Claude Code, Codex and Google Antigravity, with their own tools and login; `new` connected by the setup. [External creatures](guides/external-creatures.md)
- **From its own window** `new`: paste one text into Claude Code, Codex or any agent with a shell, and it sits in the team. [Symbionts](guides/symbionts.md)
- **As manager of the whole KT** `new`: it sees and steers every session, with a page of its own.
- **MCP servers for your creatures** `changed`: stdio, HTTP and SSE; for one creature, a session, a project or everybody. [Guide](guides/mcp.md)
- **KT as an MCP server** `changed`: ChatGPT, Claude and others work in folders you name; `new` set up on the page, one **Allow** for each. [Guide](guides/mcp-server.md)

## Where creatures work

- **Other computers with KT** `changed`: one team over several machines; a switch lets others join with one line. [Several computers](guides/laboratory.md)
  - A machine that is away keeps its place, and messages wait for it `new`.
- **A server over SSH or a container** `new`: the creature, its keys and the conversation stay here, commands and files are there. Nothing is installed there. [Guide](guides/work-elsewhere.md)
- **A screen of its own** `new` [Guide](guides/computer-use.md)
  - A Linux desktop in Docker, in WSL or beside yours; an Android phone in the emulator.
  - Programs behind your windows on Windows and, *experimental*, on a Mac; *experimental* a second Windows seat.
  - You watch it live, with sound, take over mouse and keyboard, and give them back.
- **A browser with its own logins** `changed`: sign in once, every creature is signed in. [Guide](guides/browser.md)

## Servers and people

- **`kt serve`**: KT in the background with its page; `new` started at login. [Guide](guides/serving.md)
- **Docker images, systemd, reverse proxy.** [Docker](guides/deployment-docker.md) · [systemd](guides/deployment-systemd.md) · [Proxy](guides/deployment-reverse-proxy.md)
- **Creatures in a process of their own** `new`, apart from the page.
- **Accounts** `changed`: switched on in the settings; everybody has sessions, folders, creatures and Gems of their own. [Guide](guides/authentication.md)
  - Invitations as links; trusted or `new` limited to certain folders, without commands.
- **Security check** `new`: one page that says in sentences what is open, with a button for each. [Guide](guides/settings.md#the-security-check-page)

## Install, update, move

- **One line** for the terminal and `kt serve`, without administrator rights. [Getting started](guides/getting-started.md)
- **Installers** of the desktop app for Windows, macOS and Linux.
- **apt, dnf, Homebrew, winget** `new`. [Package managers](guides/package-managers.md)
- **pip, uv, pipx**: Python 3.10 and later. **Docker**, **Android `.apk`**, **VS Code**.
- **Updates** with one press, back to an older version, stable or beta. [Guide](guides/app-update.md)
- **When GitHub or PyPI is slow** `new`, KT takes a mirror by itself. [Downloads](guides/downloads.md)
- **Company networks** `changed`: proxies, proxy scripts, certificates of the system. [Guide](guides/company-networks.md)
- **To another computer** `changed`: copy one folder. [Back up and move](guides/back-up-and-move.md)
- **`kt doctor`** `changed` checks the install, the network and the model, and names what helps.
- **`kt triage`** `new` has your Claude Code, Codex or Antigravity find out what is wrong with KT. [Reference](reference/cli.md#kt-triage)

## Build with KT

- **Packages**: creatures, teams, tools, plugins, skills, commands, models and pages in one folder; from the marketplace, Git, a folder or `new` a zip file. [Guide](guides/packages.md)
  - **`kt validate`** `new` names each fault with file and line. **`kt extension new`** makes one that works at once.
- **Pages of a package inside KT**: 18 places, from a tab to a tool's drawing or a tray entry. [UI extensions](guides/ui-extensions.md)
- **Python**: run a creature, a team or all of KT from your program, with typed answers and events. [Guide](guides/programmatic-usage.md)
- **Flows in Python** `changed`: `a >> b`, `a & b`, `a | b`, `a * 3`; `new` loops until done, time limits, typed answers, a record of what each step cost. [Flows in Python](guides/composition.md)
- **Tests without a model**: scripted models, recorders, builders. [Python API](reference/python.md)
- **[Karyo](https://github.com/Kohaku-Lab/Karyo)** `new`: the loop of an agent as a library of its own, in Rust, for Python, TypeScript, Rust and C.
- **HTTP and WebSocket**: everything the page does. [HTTP API](reference/http.md)
- **Examples**: creatures, teams, plugins, packages, scripts and Python programs. [List](guides/examples.md)

Coming from 2.2: [what an author changes](guides/from-2-to-3.md).

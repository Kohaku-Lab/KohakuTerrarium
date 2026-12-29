<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>A team of creatures, in one terrarium</b></p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-en.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-en.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-en.svg">
  <img src="images/readme/story-wide-light-en.svg" width="100%" alt="Three creatures share a task. One spawns a tester, asks a second team, and reports back.">
</picture>

<p align="center">
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/v/kohakuterrarium?color=5a4fcf&amp;labelColor=4a4038" alt="Latest version on PyPI"></a>
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/pyversions/kohakuterrarium?color=0f52ba&amp;labelColor=4a4038" alt="Python versions"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-KohakuTerrarium%201.0-4c9989?labelColor=4a4038" alt="License"></a>
</p>

<p align="center">
  <a href="https://terrarium.kohaku-lab.org/en">Website</a> ·
  <a href="https://terrarium.kohaku-lab.org/en/docs">Docs</a> ·
  <a href="https://discord.gg/xWYrkyvJ2s">Discord</a> ·
  <a href="README.zh.md">繁體中文</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

KohakuTerrarium (KT) runs AI agents, alone or as teams, on your computer, your server or your phone. Each agent is a **creature**: a model with tools, memory, sub-agents and triggers of its own. Creatures share channels, spawn helpers and join other teams while they work, and you watch and steer them from the browser, the terminal, VS Code or an app.

KT is a framework as well: every part of a creature and every step of its turn can be replaced, by a config file, in Python, or by saying what you want.

1.0 was about building agents, 2.0 about running them, 3.0 is about living with them: [What's new in 3.0](https://terrarium.kohaku-lab.org/en/whats-new/3.0).

## Install

```bash
# macOS and Linux
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows, in PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

The installer connects a model (an API key, a subscription, or one on your own computer) and opens your first session. After that:

```bash
kt                # in the terminal
kt serve start    # in the browser: prints the address
```

Prefer an app with a window of its own? Take the [desktop app](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) for Windows, macOS and Linux. There are also [Docker images](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-docker) and an [Android app](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside#the-android-app). There are packages for [apt, dnf and Homebrew](https://terrarium.kohaku-lab.org/en/docs/guides/package-managers) too.

In your own Python environment, 3.10 or newer (tested on 3.12 to 3.14):

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # connects a model
kt install @kt-biome      # ready-made creatures and teams, used below
```

## You can step in anywhere

**Workspace.** Mark a few lines and press `Ctrl+I` to ask about them or have them fixed. Click the green edge for who changed that place and what stood there, and take back only that. Files on a server over SSH or in a container open here too.

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/workspace-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/workspace-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/workspace-wide-dark-en.webp">
  <img src="images/readme/page/workspace-wide-light-en.webp" width="100%" alt="The workspace of a session: the file tree, the file retry.py with the lines a creature changed marked in green, and the chat with the creature">
</picture>
</p>

**Graph.** Pull a line from a creature's dot for a channel, from its diamond to hand its answers on; it works at once. A channel line into another session makes the two one. **Inspector.** The timeline shows which call was slow, and the page Cost the most expensive turns. Two forks can be compared.

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/graph-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/graph-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/graph-wide-dark-en.webp">
  <img src="images/readme/page/graph-wide-light-en.webp" width="410" alt="The graph of a team: five creatures, two channels and one output wire. Two creatures are working and one waits for the user">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/inspector-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/inspector-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/inspector-wide-dark-en.webp">
  <img src="images/readme/page/inspector-wide-light-en.webp" width="410" alt="The inspector shows a session as a timeline with lanes for input, model, tools and sub-agents, and each turn with its tokens and its cost">
</picture>
</p>

**Studio.** Ask two generations of a creature the same question and keep the better one. Every earlier one is still there. **Channels.** Whoever you name with `@` reads at once, the others later and all together, so one message does not wake everybody.

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/studio-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/studio-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/studio-wide-dark-en.webp">
  <img src="images/readme/page/studio-wide-light-en.webp" width="410" alt="Studio: a creature with what wakes it, who it is and what it is made of. Beside it is the keeper, which has just changed one sentence">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/channel-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/channel-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/channel-wide-dark-en.webp">
  <img src="images/readme/page/channel-wide-light-en.webp" width="410" alt="A channel as a chat room: the user, a reviewer and a lead settle a change, and one message is marked as the decision">
</picture>
</p>

**Terminal.** When the creature works on a server or in a container, the shell opens there. The creature does not see what you type. **ktui.** Log in over SSH and type `kt`. `F2` opens what waits for your answer.

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/terminal-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/terminal-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/terminal-wide-dark-en.webp">
  <img src="images/readme/page/terminal-wide-light-en.webp" width="410" alt="A chat with a terminal beside it that shows the difference and two tests that pass">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/ktui-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/ktui-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/ktui-wide-dark-en.webp">
  <img src="images/readme/page/ktui-wide-light-en.webp" width="410" alt="The same team in ktui, the terminal interface of KT">
</picture>
</p>

## What is in it

The short list. [Everything, line by line](https://terrarium.kohaku-lab.org/en/docs/whats-in-kt)

### The page

- **[Workspace](https://terrarium.kohaku-lab.org/en/docs/guides/workspace)**: a file tree, Monaco (the editor of VS Code), differences side by side. Mark lines and press `Ctrl+I` to ask about them, fix or explain them.
- **[Graph](https://terrarium.kohaku-lab.org/en/docs/guides/graph)** in four views: network, flow, spawn tree, and a table of who hears whom. All are live and can be edited.
- **[Terminal](https://terrarium.kohaku-lab.org/en/docs/guides/terminal-in-the-page)** in the creature's folder, also when that folder is on a server or in a container.
- **[Inspector](https://terrarium.kohaku-lab.org/en/docs/guides/inspector)** for running and saved sessions: timeline, conversation, cost per turn, search, comparison of two sessions, export as Markdown, HTML or JSONL.
- **[Debug](https://terrarium.kohaku-lab.org/en/docs/guides/inspector#debug)**: every event as JSON, live logs, and the system prompt exactly as the model gets it.
- **[Canvas](https://terrarium.kohaku-lab.org/en/docs/guides/canvas)**: pages, documents, code, pictures and videos that creatures make, with versions. Click a place on it and say what should change.
- **[For you to decide](https://terrarium.kohaku-lab.org/en/docs/guides/proposals)**: every question, approval and finished piece of work of all sessions in one list. Write a remark on a line or leave a part out before you say yes.
- **[Say what you want to see](https://terrarium.kohaku-lab.org/en/docs/guides/conversation#let-the-creature-show-it)**: "put the graph beside this", and the creature opens it in your window.

<details>
<summary><b>More of the page</b>: charts in answers, search in everything, voice, split tabs</summary>

- [46 components in answers](https://terrarium.kohaku-lab.org/en/docs/guides/chat-widgets): sortable tables, nine kinds of charts, diagrams, forms, quizzes, timers, galleries. What you choose goes back to the creature.
- [Channels as chat rooms](https://terrarium.kohaku-lab.org/en/docs/guides/channel-rooms) with quotes, `@name`, search and a list of decisions.
- [Two conversations](https://terrarium.kohaku-lab.org/en/docs/guides/conversation#two-conversations-at-once) beside each other, [tabs split](https://terrarium.kohaku-lab.org/en/docs/guides/interface#tabs) as often as you like, sessions in windows of their own.
- [`Ctrl+K`](https://terrarium.kohaku-lab.org/en/docs/guides/interface#search-and-commands-ctrlk) finds sessions by what was said in them, settings, commands and everything creatures made.
- A side question with `/btw`, which knows the conversation and leaves it undisturbed.
- [Voice](https://terrarium.kohaku-lab.org/en/docs/guides/voice): speak into any message box, with a model on your own computer (Qwen3-ASR, Breeze ASR 25, Whisper) or a service, and have answers read aloud.
- Tokens and [money](https://terrarium.kohaku-lab.org/en/docs/guides/cost) by answer, creature, session, model and day.
- 19 drawn looks for your creatures, [stickers](https://terrarium.kohaku-lab.org/en/docs/guides/stickers), dark and light, six languages.

</details>

### Tools

- **Files**: `read`, `write`, `edit`, `multi_edit`, `glob`, `grep`, `tree`. `read` opens PDF, pictures, Jupyter notebooks, sound and video too.
- **Commands**: `bash`, zsh, fish, PowerShell and Python, here, [on a server over SSH or in a container](https://terrarium.kohaku-lab.org/en/docs/guides/work-elsewhere). A long one goes on in the background, and its result comes back by itself.
- **Web**: search, pages as Markdown, and [a browser](https://terrarium.kohaku-lab.org/en/docs/guides/browser) that keeps its logins.
- **[A screen of its own](https://terrarium.kohaku-lab.org/en/docs/guides/computer-use)**: a Linux desktop, Windows or Mac programs in the background, an Android phone. You watch live and take over the mouse when you like.
- **Pictures and video** by GPT Image, Nano Banana and Grok Imagine.
- **[`ask`](https://terrarium.kohaku-lab.org/en/docs/guides/proposals)**: a question, a choice, or finished work on one card. After your yes, exactly the commands on the card run.
- **[MCP](https://terrarium.kohaku-lab.org/en/docs/guides/mcp)** servers over stdio, HTTP and SSE, for one creature, a project or everybody.
- **[Skills](https://terrarium.kohaku-lab.org/en/docs/guides/creatures#how-much-tool-documentation-goes-into-the-prompt)** in `SKILL.md`, those in `.claude/skills` and `.agents/skills` included.

[All built-in tools, sub-agents and commands](https://terrarium.kohaku-lab.org/en/docs/reference/builtins)

### Plugins and sub-agents

- **[Ask before changes](https://terrarium.kohaku-lab.org/en/docs/guides/asking-before-changes)**: once, for the session, or never again; for one creature or for all.
- **[Sandbox](https://terrarium.kohaku-lab.org/en/docs/reference/builtin-plugins)**: which files, hosts and commands are open to a creature. The kernel holds its commands on macOS (Seatbelt) and Linux (Landlock).
- **[Limits](https://terrarium.kohaku-lab.org/en/docs/guides/cost#stop-at-a-limit)** in dollars, calls or seconds, for a creature together with everyone it spawned.
- **[Sub-agents](https://terrarium.kohaku-lab.org/en/docs/guides/sub-agents)** that explore, criticise, summarize, or fork with the whole conversation. A project brings its own as Markdown files.
- **[Your own](https://terrarium.kohaku-lab.org/en/docs/guides/plugins)**: change, refuse or watch every model call, tool call and sub-agent; bring tools, commands and prompt text.

### Models

- **By subscription**: ChatGPT, Grok, Claude Code, Google Antigravity, Kimi Code, GLM Coding Plan, OpenCode Go.
- **By key**: OpenAI, Anthropic, Google Gemini, OpenRouter, DeepSeek, Qwen, Kimi, Z.ai, MiniMax, Xiaomi MiMo, xAI, Mistral AI, Groq and more; or any address that speaks the OpenAI, Responses or Anthropic format.
- **On your own computer**: Ollama, LM Studio, vLLM, llama.cpp, SGLang, MLX LM and four others. KT finds the ones that run.
- **[Several keys for one provider](https://terrarium.kohaku-lab.org/en/docs/guides/models-and-keys#several-keys-for-one-provider)**: when one is used up or limited, KT goes on with the next.
- **62 models are set up** with their options and context sizes; the lists of the providers have the rest. Change the model in the middle of a conversation.
- **When a service does not answer**, the creature waits and asks again by itself. You see the wait, and can switch to another model.

[Models and keys](https://terrarium.kohaku-lab.org/en/docs/guides/models-and-keys)

### Memory and long conversations

- **[Notes](https://terrarium.kohaku-lab.org/en/docs/concepts/modules/history-and-compaction#the-creatures-memory)** come back word for word however often a conversation is condensed. They belong to a session, to the team, or to every later session.
- **[Compaction](https://terrarium.kohaku-lab.org/en/docs/concepts/modules/history-and-compaction)** goes on beside the work, and keeps your own words and exact values.
- **[History search](https://terrarium.kohaku-lab.org/en/docs/guides/history-search)** by words, by meaning or both, for you and for the creature.
- **[Sessions](https://terrarium.kohaku-lab.org/en/docs/guides/sessions)** are one file each: resume, branch, fork from the middle, share, open on another computer.

### Teams

- **[Channels](https://terrarium.kohaku-lab.org/en/docs/guides/terrariums)** that everybody in them hears. Whoever is named reads at once, the others later, so small talk wakes nobody.
- **Output wires** that hand each finished answer to the next creature.
- **Spawning**: a creature starts helpers, gives them work, and lets them go. You set how large a team may grow.
- **[Become two](https://terrarium.kohaku-lab.org/en/docs/guides/become-two)**: a creature with everything it knows gets a twin on a Git branch of its own, and the twin gives back what it learned.
- **Recipes**: a team as one YAML file, also written from a team that is running.

### Work without you

- **[`/goal`](https://terrarium.kohaku-lab.org/en/docs/guides/goal)**: turn after turn until the goal is reached. **`/persistent`**: work without an end, for which the creature sets its own alarm.
- **[Timers and schedules](https://terrarium.kohaku-lab.org/en/docs/guides/creatures#triggers)**: `/triggers daily 09:00 on mon,thu check the backups`.
- **[Gems](https://terrarium.kohaku-lab.org/en/docs/guides/gems)**: a creature that looks after your whole KT, wakes at least once a day, and writes to you in KT, Discord, Telegram or QQ.
- **[Scripts and CI](https://terrarium.kohaku-lab.org/en/docs/guides/scripts)**: `kt run … --task "…" --json` gives the answer, the exit code and the cost.

### Other agents

- **[Claude Code and Google Antigravity](https://terrarium.kohaku-lab.org/en/docs/guides/connect-agents)** as creatures of a team.
- **[Claude Code, Codex or any agent with a shell](https://terrarium.kohaku-lab.org/en/docs/guides/symbionts)** as a guest from its own window: paste one text, and it is in the channel.
- **[KT as an MCP server](https://terrarium.kohaku-lab.org/en/docs/guides/mcp-server)**: ChatGPT, Claude and others work in the folders you choose.

### Making and sharing

- **[Studio](https://terrarium.kohaku-lab.org/en/docs/guides/raising-creatures)**: say what you need, try it beside the design, and compare two generations on the same question.
- **[Packages](https://terrarium.kohaku-lab.org/en/docs/guides/packages)** of creatures, teams, tools, plugins, skills, models, chat apps and pages, from the marketplace, Git, a folder or a zip file.
- **[kt-biome](https://github.com/Kohaku-Lab/kt-biome)**, the official one: a software engineer, a researcher, a general assistant, three teams, long-term memory, and the chat apps.

## How it is put together

A **creature** is one agent, a **terrarium** is a team of them, and a **laboratory** is the computers they live on:

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-en.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-en.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-en.svg">
  <img src="images/readme/layers-wide-light-en.svg" width="100%" alt="A laboratory holds terrariums, a terrarium holds creatures, and inside a creature are its prompt, model, tools, plugins, memory, triggers, sub-agents, input and output">
</picture>
</p>

### A creature

It wakes when something happens: you write, a timer fires, a channel or another creature speaks. The controller asks the model and runs the tools and sub-agents it calls for, and the output goes where you send it. Plugins stand between all of these. On disk it is a folder with a config and a prompt, and it can build on another creature and change only what differs. [More on creatures](https://terrarium.kohaku-lab.org/en/docs/concepts/foundations/what-is-an-agent)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-en.webp">
  <img src="images/readme/body-wide-light-en.webp" width="100%" alt="A creature with names at its parts: controller, input, output, triggers, memory, sub-agents, tools, prompt and plugins">
</picture>
</p>

### A terrarium

A terrarium is a graph: who is there, and which channels and wires connect them. It changes while it runs. A channel between two teams makes them one, with the records of both. Cut it, and each side goes on by itself with a copy. [More on the graph](https://terrarium.kohaku-lab.org/en/docs/concepts/multi-agent/dynamic-graph)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-en.webp">
  <img src="images/readme/join-wide-light-en.webp" width="100%" alt="The terrarium of a clerk and the terrarium of a gardener reach for each other over the channel #care">
</picture>
</p>

### A laboratory

Let your other computers join with one line, and one team spreads over all of them: the creature that trains lives on the machine with the graphics card, the one that writes lives on your laptop. Each uses the files and commands of its own machine, and you see them in one graph. When a machine is away, messages wait for it. [More on the laboratory](https://terrarium.kohaku-lab.org/en/docs/guides/laboratory)

### Karyo, the kernel

Under every creature runs [Karyo](https://github.com/Kohaku-Lab/Karyo), the loop of an agent as a library of its own for Python, TypeScript, Rust and C. Use KT when you want agents and teams that are ready to live. Use Karyo when you want to decide everything yourself.

## In Python

**A tool and a creature.** A function is a tool, and its text tells the model what it is for:

```python
import asyncio
import kohakuterrarium as kt

RUNNING = {"api": "1.8.2", "web": "3.1.0"}

@kt.tool
def running_version(service: str) -> str:
    """Which version of a service runs in production."""
    return RUNNING.get(service, "no such service")

async def main():
    agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[running_version], io="headless")
    await agent.start()
    result = await agent.run("Which entries of CHANGELOG.md are not in production yet?")
    print(result.text)
    await agent.stop()

asyncio.run(main())
```

**A team.** Two creatures, one channel, and what the second one does as a stream:

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium(session_dir="sessions") as engine:
    coder = await engine.add_creature("@kt-biome/creatures/swe", name="coder", io="headless")
    reviewer = await engine.add_creature("@kt-biome/creatures/general", name="reviewer", io="headless")
    await engine.connect(coder, reviewer, channel="drafts")

    async with reviewer.attach() as events:
        await coder.run("Fix the date parser and describe the change. Send it to #drafts.")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

**A flow.** With the [composition algebra](https://terrarium.kohaku-lab.org/en/docs/guides/composition) you decide the steps. Creatures and your own functions are joined by operators:

```python
from kohakuterrarium.compose import factory

swe = factory("@kt-biome/creatures/swe", io="headless")
general = factory("@kt-biome/creatures/general", io="headless")

files = swe.returns(list[str])
bugs = (lambda path: f"Look for bugs in {path}.") >> swe
gaps = (lambda path: f"What do the tests of {path} leave out?") >> swe

check = (bugs & gaps).within(300) * 2 | (lambda path: f"{path}: not checked")
report = files >> check.each(limit=4) >> (lambda found: ["Put the worst first:", *found]) >> general

trace = await report.trace("Which files below src/ read user input?")
print(trace.value, trace.tokens)
```

| You write | What happens |
|---|---|
| `a >> b` | first `a`, then `b` with its result |
| `a & b` | both at the same time |
| `a \| b` | `b` when `a` fails |
| `a * 2` | two tries at most |
| `.returns(list[str])` | a typed answer: a type or a pydantic model, asked again until it fits |
| `.within(300)` | five minutes at most |
| `.each(limit=4)` | for every item of a list, four at a time |
| `.until(done)` | again until `done` says so |
| `.trace(x)` | the result, with a record and the tokens of every step |

Also there: [events, sessions and recipes from Python](https://terrarium.kohaku-lab.org/en/docs/guides/programmatic-usage), typed errors below `KTError`, a scripted model and a fake clock [for your tests](https://terrarium.kohaku-lab.org/en/docs/guides/programmatic-usage#testing-your-integration), and `kt validate`, which checks a package and names file and line. [Examples with code](examples/)

## What you write for what you want

| You want | You write | Start here |
|---|---|---|
| a creature of another kind | a sentence in Studio, or a folder with a prompt | [Raise one](https://terrarium.kohaku-lab.org/en/docs/guides/raising-creatures), [by hand](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-creature) |
| something new it can do | a Python function | [Your first tool](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-custom-tool) |
| a rule for everything it does | a plugin | [Your first plugin](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-plugin) |
| something else that wakes it | a trigger | [Your first trigger](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-trigger) |
| a team with fixed roles | a `terrarium.yaml` | [Your first team](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-terrarium) |
| another way in or out, a sub-agent | a class for each | [Custom modules](https://terrarium.kohaku-lab.org/en/docs/guides/custom-modules) |
| another chat app or voice service | one class in a package | [Chat apps](https://terrarium.kohaku-lab.org/en/docs/guides/custom-modules#chat-apps) |
| a tab, panel, chart or button in the page | a JavaScript module in a package | [UI extensions](https://terrarium.kohaku-lab.org/en/docs/guides/ui-extensions) |
| another agent program as a creature | a subclass with one method | [External creatures](https://terrarium.kohaku-lab.org/en/docs/guides/external-creatures) |
| a creature behind your website | a few lines in your FastAPI app | [In your service](https://karyo.kohaku-lab.org/en/terrarium#serve) |
| KT from another language | requests to its API | [HTTP and WebSocket](https://terrarium.kohaku-lab.org/en/docs/reference/http) |

## Where it runs

| Reach it from | How |
|---|---|
| **the browser** | `kt serve start` |
| **the desktop** | [an app](https://terrarium.kohaku-lab.org/en/docs/guides/desktop-app) for Windows, macOS and Linux with tray, notifications and a key that brings it to the front |
| **the terminal** | `kt` opens [ktui](https://terrarium.kohaku-lab.org/en/docs/guides/ktui) with chat, graph, work, debug and settings |
| **your phone** | [scan a QR code](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside), at home or from anywhere, and answer from the notification |
| **an Android phone alone** | [the app](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside#the-android-app) runs KT itself, with a shell and Git |
| **VS Code** | [the extension](extensions/vscode/README.md): ask, fix and explain on marked lines |
| **Discord, Telegram, QQ** | [talk to a Gems](https://terrarium.kohaku-lab.org/en/docs/guides/gems#in-discord) |

| Let it work | How |
|---|---|
| **on a server or in a container** | `kt run @kt-biome/creatures/swe --at me@server:/srv/app`: [commands and files are there](https://terrarium.kohaku-lab.org/en/docs/guides/work-elsewhere), KT and your keys stay here |
| **on your other computers** | [the laboratory](https://terrarium.kohaku-lab.org/en/docs/guides/laboratory): one line on each |
| **always on, for you** | `kt serve start`, and `kt serve at-login on` |
| **always on, for several people** | [Docker](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-docker) or [systemd](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-systemd), behind [your own domain](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-reverse-proxy) |

```bash
docker run -d -p 127.0.0.1:8001:8001 -v kt-home:/home/kt/.kohakuterrarium ghcr.io/kohaku-lab/kohakuterrarium
```

With [accounts](https://terrarium.kohaku-lab.org/en/docs/guides/authentication) on, everybody has sessions, projects, a folder and Gems of their own. An account can be limited to named folders, without commands.

## From here

- [Getting started](https://terrarium.kohaku-lab.org/en/docs/guides/getting-started), [short lessons](https://terrarium.kohaku-lab.org/en/docs/tutorials/start-here), and [ready-made teams to try](https://terrarium.kohaku-lab.org/en/examples)
- [How it works inside](https://terrarium.kohaku-lab.org/en/docs/concepts), and [the source, package by package](src/kohakuterrarium/README.md)
- [Contribute](CONTRIBUTING.md), or talk to us on [Discord](https://discord.gg/xWYrkyvJ2s) or in the QQ group `1097666427`

[KohakuTerrarium License 1.0](LICENSE), based on Apache-2.0: works built on it keep "Kohaku" or "Terrarium" in their name and say visibly where they come from. Made at [Kohaku Lab](https://kohaku-lab.org).

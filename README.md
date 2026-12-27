<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>A team of creatures, in one terrarium</b></p>

<p align="center">3.0 is on its way, and this page describes it. What you install today is 2.2.7: <a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/v2.2.7/README.md">its README</a>.</p>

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

1.0 was about building agents. 2.0 was about running them. 3.0 is about living with them.

KohakuTerrarium (KT) is a framework for teams of AI agents. How they think, use tools, talk to each other and pick up where they stopped is already there; you write only what makes yours different.

KT is built on [Karyo](https://github.com/Kohaku-Lab/Karyo), its kernel. Building an agent of your own from the ground up? Take Karyo.

## Install

```bash
# macOS and Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows, in PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

It helps you connect a model and opens your first session. Rather not use a terminal? The [desktop app](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) has a window of its own.

In your own Python environment, 3.12 or newer:

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # connects a model
kt install @kt-biome      # the creatures used below
```

## What you build with

A **creature** is one agent, a **terrarium** is a team of them, and a **laboratory** is the computers they live on:

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-en.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-en.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-en.svg">
  <img src="images/readme/layers-wide-light-en.svg" width="100%" alt="A laboratory holds terrariums, a terrarium holds creatures, and inside a creature are its prompt, model, tools, plugins, memory, triggers, sub-agents, input and output">
</picture>

Under all of it is [Karyo](https://github.com/Kohaku-Lab/Karyo): the loop of an agent as a library, for Python, TypeScript, Rust and C. KT has decided the hard parts of a complex agent or a team for you; with Karyo you decide everything yourself.

## It begins with one creature

A creature is a whole agent: a model that thinks, with everything it needs to act by itself.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-en.webp">
  <img src="images/readme/body-wide-light-en.webp" width="100%" alt="A creature with names at its parts: controller, input, output, triggers, memory, sub-agents, tools, prompt and plugins">
</picture>

Say you have a plant shop. Your clerk needs one thing no model knows: what is in stock. A Python function is enough, and its text tells the model what it is for:

```python
import asyncio
import kohakuterrarium as kt

STOCK = {"fern": 3, "moss": 12}

@kt.tool
def check_stock(item: str) -> str:
    """How many of a plant we have."""
    return f"{item}: {STOCK.get(item, 0)}"

async def main():
    clerk = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock], io="headless")
    await clerk.start()
    result = await clerk.run("Can I sell five ferns?")
    print(result.text)
    await clerk.stop()

asyncio.run(main())
```

## Then it gets help

A terrarium is the graph its creatures live in: who is there, and which channels connect them. It changes while it runs. A creature that needs help spawns another one, and lets it go when the work is done. A channel between two teams makes them one, with the records of both. Cut it, and each side goes on by itself.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-en.webp">
  <img src="images/readme/join-wide-light-en.webp" width="100%" alt="The terrarium of a clerk and the terrarium of a gardener reach for each other over the channel #care">
</picture>

You can do the same from Python, inside `main()`:

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium() as engine:
    writer = await engine.add_creature("@kt-biome/creatures/general", name="writer", io="headless")
    editor = await engine.add_creature("@kt-biome/creatures/general", name="editor", io="headless")
    await engine.connect(writer, editor, channel="drafts")

    async with editor.attach() as events:
        await writer.run("Write a label for the fern. Send it to #drafts.")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

## It goes on without you

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/night-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/night-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/night-wide-dark-en.webp">
  <img src="images/readme/night-wide-light-en.webp" width="100%" alt="One night. 18:00: you give the clerk the goal to label every plant, and close the page. 23:40: 41 of 60 are done. 03:00: KT restarts. 09:00: a Gems says that all 60 are done, and asks whether to order more ivy.">
</picture>

Creatures live in KT, not in the window. This is one night of your clerk, after `kt serve start`:

- **18:00.** You type `/goal label every plant` and close the page. The clerk works on, turn after turn, [until it finds the goal reached](https://terrarium.kohaku-lab.org/en/docs/guides/goal).
- **23:40.** 41 of 60 plants have a label. The conversation has grown long and [is condensed](https://terrarium.kohaku-lab.org/en/docs/concepts/modules/history-and-compaction); the notes of the clerk stay as it wrote them.
- **03:00.** KT is restarted. Every [session is a file](https://terrarium.kohaku-lab.org/en/docs/guides/sessions), so the clerk goes on with the 42nd label.
- **09:00.** [A Gems](https://terrarium.kohaku-lab.org/en/docs/guides/gems) wakes, a creature that looks after your whole KT and gets up by itself at least once a day. It sees that all 60 are done and the ivy is sold out, and asks: "Order more ivy?"

You say yes over your coffee. A timer, a schedule or a message in a channel can wake a creature too.

## It works where the work is

- **On your other computers.** A [laboratory](https://terrarium.kohaku-lab.org/en/docs/guides/laboratory) is several of them working as one. A team spreads over all, and each creature uses the files and commands of the computer it runs on.
- **At a screen of its own.** [A browser](https://terrarium.kohaku-lab.org/en/docs/guides/browser), [a Linux desktop, Windows programs in the background, an Android phone](https://terrarium.kohaku-lab.org/en/docs/guides/computer-use): you watch it live, and your own mouse stays yours.
- **Where you are.** You answer its questions [on your phone](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside), and talk to a Gems [in Discord, Telegram or QQ](https://terrarium.kohaku-lab.org/en/docs/guides/gems#in-discord).

## Or you decide the steps

Then write them as an expression. Creatures and your own functions mix freely:

```python
from kohakuterrarium.compose import factory

general = factory("@kt-biome/creatures/general", io="headless")

def choose(labels):
    return "Answer with the better label only:\n\n" + "\n\n".join(labels)

def fits(label):
    if len(label) > 80:
        raise ValueError("too long for the pot")
    return label

label = ((general & general) >> choose >> general >> fits) * 3 | (lambda task: "Fern")
print(await label("Write a pot label for a fern, 80 letters at most."))
```

Two write at the same time (`&`), a third picks (`>>`). Too long for the pot? Again, three times at most (`*`), and after that the plain name will do (`|`). [More on composing](https://terrarium.kohaku-lab.org/en/docs/guides/composition)

## The ways in

| From | How |
|---|---|
| **The browser** | `kt serve start` prints the address: chats, files and the living graph side by side |
| **A window of its own** | the [desktop app](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) for Windows, macOS and Linux |
| **The terminal** | `kt` opens [ktui](https://terrarium.kohaku-lab.org/en/docs/guides/ktui) |
| **A script** | `kt run @kt-biome/creatures/general --task "…"` [prints the answer and ends](https://terrarium.kohaku-lab.org/en/docs/guides/scripts) |
| **Your phone** | [scan a QR code](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside), and allow the phone at the computer |
| **VS Code** | [the extension](extensions/vscode/README.md) |
| **Your own program** | [Python](https://terrarium.kohaku-lab.org/en/docs/guides/programmatic-usage), or [HTTP and WebSocket](https://terrarium.kohaku-lab.org/en/docs/reference/http) from any language |
| **MCP** | creatures use [the tools of any MCP server](https://terrarium.kohaku-lab.org/en/docs/guides/mcp); the other way round, [ChatGPT and others use those of KT](https://terrarium.kohaku-lab.org/en/docs/guides/mcp-server) |
| **Claude Code, Codex, agy** | [`kt link`](https://terrarium.kohaku-lab.org/en/docs/guides/connect-agents): Claude Code and agy as creatures of the team, all three as guests from their own window (Symbionts), or one of them as the manager of the whole KT |

## What is built in

Tools for files, shell, notebooks, the web, pictures and video. [Sub-agents](https://terrarium.kohaku-lab.org/en/docs/guides/sub-agents) that explore and criticise. Plugins that [ask before changes](https://terrarium.kohaku-lab.org/en/docs/guides/asking-before-changes), [limit the cost](https://terrarium.kohaku-lab.org/en/docs/guides/cost) or keep a creature in a sandbox. A [canvas](https://terrarium.kohaku-lab.org/en/docs/guides/canvas) for what they make. [Over 100 models](https://terrarium.kohaku-lab.org/en/docs/guides/models-and-keys) by key, by a ChatGPT or Grok subscription, or from a server of your own. And [packages](https://terrarium.kohaku-lab.org/en/docs/guides/packages) with more.

## What you write

| You want | You write | Start here |
|---|---|---|
| a creature of another kind | a folder with a prompt | [Your first creature](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-creature) |
| something new it can do | a Python function | [Your first tool](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-custom-tool) |
| a rule for everything it does | a plugin | [Your first plugin](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-plugin) |
| a team with fixed roles | a folder that names its creatures | [Your first team](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-terrarium) |
| a creature behind your website | a few lines in your FastAPI app | [In your service](https://karyo.kohaku-lab.org/en/terrarium#serve) |

## For more than one person

Put KT on a server with [Docker](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-docker) or as a [systemd service](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-systemd), under [your own domain](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-reverse-proxy) if you like. With [accounts](https://terrarium.kohaku-lab.org/en/docs/guides/authentication) on, everybody has sessions and a folder of their own.

## From here

- [Getting started](https://terrarium.kohaku-lab.org/en/docs/guides/getting-started), or [ready-made teams to try](https://terrarium.kohaku-lab.org/en/examples)
- [How it works inside](https://terrarium.kohaku-lab.org/en/docs/concepts), and [examples with code](examples/)
- [Contribute](CONTRIBUTING.md), or talk to us on [Discord](https://discord.gg/xWYrkyvJ2s) or in the QQ group `1097666427`

[KohakuTerrarium License 1.0](LICENSE), based on Apache-2.0: works built on it keep "Kohaku" or "Terrarium" in their name and say visibly where they come from. Made at [Kohaku Lab](https://kohaku-lab.org).

<h1 align="center"><img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>A team of creatures, in one terrarium</b></p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-tall-dark-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-tall-light-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-wide-dark-en.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-wide-light-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/story-tall-dark-en.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/story-tall-light-en.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/story-wide-dark-en.svg">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/story-wide-light-en.svg" width="100%" alt="Three creatures share a task. One spawns a tester, asks a second team, and reports back.">
</picture>

<p align="center">
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/v/kohakuterrarium?color=5a4fcf&amp;labelColor=4a4038" alt="Latest version on PyPI"></a>
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/pyversions/kohakuterrarium?color=0f52ba&amp;labelColor=4a4038" alt="Python versions"></a>
  <a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-KohakuTerrarium%201.0-4c9989?labelColor=4a4038" alt="License"></a>
</p>

<p align="center">
  <a href="https://terrarium.kohaku-lab.org/en">Website</a> ·
  <a href="https://terrarium.kohaku-lab.org/en/docs">Docs</a> ·
  <a href="https://discord.gg/xWYrkyvJ2s">Discord</a> ·
  <a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/README.zh.md">繁體中文</a> ·
  <a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/README.zh-CN.md">简体中文</a>
</p>

KohakuTerrarium (KT) runs teams of AI agents, and it is the ground to build your own on. How they think, use tools, talk to each other and pick up where they stopped is already there; you write only what makes yours different.

There are three things to know: a [creature](#a-creature) is one agent, a [terrarium](#a-terrarium) is a team of them, and a [laboratory](#a-laboratory) is the computers they live on.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/layers-tall-dark-en.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/layers-tall-light-en.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/layers-wide-dark-en.svg">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/layers-wide-light-en.svg" width="100%" alt="A laboratory holds terrariums, a terrarium holds creatures, and inside a creature are its prompt, model, tools, plugins, memory, triggers, sub-agents, input and output">
</picture>

## Install

```bash
# macOS and Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows, in PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

It helps you connect a model and opens your first session.

Rather not use a terminal? The [desktop app](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) has a window of its own: `.exe` or `.msi`, `.dmg`, `.AppImage`, `.deb` or `.rpm`.

For your own Python, 3.12 or newer, in a virtual environment:

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
kt setup                  # connects a model
kt install @kt-biome      # the creatures used below
```

## A creature

A creature is a whole agent: a model that thinks, with everything it needs to act by itself.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/body-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/body-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/body-wide-dark-en.webp">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/body-wide-light-en.webp" width="100%" alt="A creature with names at its parts: controller, input, output, triggers, memory, sub-agents, tools, prompt and plugins">
</picture>

Every part is a few lines. Change one, and you have a new creature; the rest comes from its parent.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/kin-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/kin-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/kin-wide-dark-en.webp">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/kin-wide-light-en.webp" width="100%" alt="general, the base. swe has a prompt of its own. my-swe has one more tool.">
</picture>

Here is one with a tool of yours. A Python function is enough, and its text tells the model what it is for:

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

## A terrarium

A terrarium is the graph its creatures live in: who is there, and which channels and wires connect them. It has no model of its own. The thinking is theirs.

The graph changes while it runs. A creature that needs help spawns another one, and lets it go when the work is done:

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-wide-dark-en.webp">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/spawn-wide-light-en.webp" width="100%" alt="A writer says that it needs someone who writes German, and a new creature appears beside it">
</picture>

A channel between two teams makes them one, with the records of both. Cut it, and each side goes on by itself:

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/join-tall-dark-en.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/join-tall-light-en.webp">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/join-wide-dark-en.webp">
  <img src="https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/images/readme/join-wide-light-en.webp" width="100%" alt="The terrarium of a clerk and the terrarium of a gardener reach for each other over the channel #care">
</picture>

You can do the same from Python. This goes into `main()`, like the piece above:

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

## A laboratory

A laboratory is the computers your creatures live on, working as one. One of them is the host; the others join it, and a team can spread over all of them.

Each creature uses the files and commands of the computer it runs on, and channels reach across by themselves. [How to join a second computer](https://terrarium.kohaku-lab.org/en/docs/guides/laboratory)

## Compose them in Python

When the steps are yours to decide, write them as an expression. Creatures and your own functions mix freely:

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

Two write at the same time (`&`) and a third picks (`>>`). Too long for the pot? Then again, three times at most (`*`), and after that the plain name will do (`|`). [More on composing](https://terrarium.kohaku-lab.org/en/docs/guides/composition)

## What is already there

| Part | What you get |
|---|---|
| **Tools** | files, shell, Python, notebooks, web search, pictures and video; [a browser](https://terrarium.kohaku-lab.org/en/docs/guides/browser), and [a Linux desktop or Android phone of its own](https://terrarium.kohaku-lab.org/en/docs/guides/computer-use) |
| **Sub-agents** | [sent out to explore, criticise or summarise](https://terrarium.kohaku-lab.org/en/docs/guides/sub-agents), so that the search takes no room in the conversation |
| **Plugins** | [ask before changes](https://terrarium.kohaku-lab.org/en/docs/guides/asking-before-changes), [limit the cost](https://terrarium.kohaku-lab.org/en/docs/guides/cost), sandbox, stop a loop, [work until a goal is reached](https://terrarium.kohaku-lab.org/en/docs/guides/goal) |
| **Memory** | notes that stay word for word when a [long conversation is condensed](https://terrarium.kohaku-lab.org/en/docs/concepts/modules/history-and-compaction), and a [search over the whole history](https://terrarium.kohaku-lab.org/en/docs/guides/history-search) |
| **Sessions** | [one file each](https://terrarium.kohaku-lab.org/en/docs/guides/sessions): go on after a restart, branch, search |
| **Models** | [over 100 presets](https://terrarium.kohaku-lab.org/en/docs/guides/models-and-keys): OpenAI, Anthropic, Gemini, OpenRouter and more by key, ChatGPT or Grok by subscription, or a server of your own |
| **Canvas** | [pages, documents, code and images](https://terrarium.kohaku-lab.org/en/docs/guides/canvas) that creatures make, with every version |
| **Chat rooms** | [every channel is one](https://terrarium.kohaku-lab.org/en/docs/guides/terrariums): read along, write, quote |
| **Gems** | [creatures that wake by themselves](https://terrarium.kohaku-lab.org/en/docs/guides/gems) and look after your whole KT |
| **Symbionts** | [Claude Code, Codex or another agent](https://terrarium.kohaku-lab.org/en/docs/guides/symbionts) joins a session as one more member |
| **Add-ons** | skills, [MCP servers](https://terrarium.kohaku-lab.org/en/docs/guides/mcp), and [packages](https://terrarium.kohaku-lab.org/en/docs/guides/packages) from a marketplace or any git address |

## Run it

| Where | When | Start |
|---|---|---|
| Terminal | you live there anyway | `kt-ui` [Keys and pages](https://terrarium.kohaku-lab.org/en/docs/guides/ktui) |
| Browser | you want sessions, files and the graph side by side | `kt serve start` prints the address |
| Desktop app | you want a window and nothing to start | [Download](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) |
| Phone | you are out, and the team at home has a question | [Scan a QR code](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside) |
| VS Code | you want to ask beside your code | [The extension](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/extensions/vscode/README.md) |
| Python | it is part of your program | [In your own code](https://terrarium.kohaku-lab.org/en/docs/guides/programmatic-usage) |
| HTTP and WebSocket | your program is written in something else | [All calls](https://terrarium.kohaku-lab.org/en/docs/reference/http) |

## Deploy it

- **On a server:** [Docker images](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-docker), or a [systemd service](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-systemd)
- **For several people:** [logins and accounts](https://terrarium.kohaku-lab.org/en/docs/guides/authentication), each with sessions and a folder of their own
- **Under your own domain:** [behind nginx or a Cloudflare tunnel](https://terrarium.kohaku-lab.org/en/docs/guides/deployment-reverse-proxy)
- **From home, reached from outside:** [over your network, Cloudflare or ngrok](https://terrarium.kohaku-lab.org/en/docs/guides/use-from-outside), and you allow each device yourself
- **On several machines:** [a laboratory](https://terrarium.kohaku-lab.org/en/docs/guides/laboratory)

## Build on it

| You want | You write | Start here |
|---|---|---|
| a creature of another kind | a folder with a prompt | [Your first creature](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-creature) |
| something new it can do | a Python function | [Your first tool](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-custom-tool) |
| a rule for everything it does: ask first, limit the cost, block | a plugin | [Your first plugin](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-plugin) |
| a team with fixed roles | a folder that names its creatures | [Your first team](https://terrarium.kohaku-lab.org/en/docs/tutorials/first-terrarium) |
| tools that others wrote | the address of an MCP server | [MCP](https://terrarium.kohaku-lab.org/en/docs/guides/mcp) |
| a creature behind your website | a few lines in your FastAPI app | [In your service](https://terrarium.kohaku-lab.org/en/build#job-service) |
| to share what you made | a package | [Packages](https://terrarium.kohaku-lab.org/en/docs/guides/packages) |

## From here

- [Getting started](https://terrarium.kohaku-lab.org/en/docs/guides/getting-started), or [ready-made teams to try](https://terrarium.kohaku-lab.org/en/examples)
- [How it works inside](https://terrarium.kohaku-lab.org/en/docs/concepts), and [examples with code](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples)
- [Contribute](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md), or talk to us on [Discord](https://discord.gg/xWYrkyvJ2s) or in the QQ group `1097666427`

[KohakuTerrarium License 1.0](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/LICENSE), based on Apache-2.0: works built on it keep "Kohaku" or "Terrarium" in their name and say visibly where they come from. Made at [Kohaku Lab](https://kohaku-lab.org).

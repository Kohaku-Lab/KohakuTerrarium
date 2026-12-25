---
title: Start here
summary: Use it, build your own, or put it into your program. Choose what you want to do today and see the first step.
tags:
  - tutorials
  - getting-started
  - overview
---

# Start here

KohakuTerrarium lets AI models do work on your computer: read files, change files, look things up. They can also start working by themselves when something happens. An AI that works for you is called a **creature** here. The ones others made, the ones you build and the ones inside your own program are all creatures.

What do you want to do today? Choose one. You do not need to read the other two first.

| I want to… | First step | You can stop when |
| --- | --- | --- |
| [Use it](#use-it) | Install it, connect a model, say the first sentence | you can open yesterday's conversation and go on |
| [Build my own](#build-your-own) | Write a file with only a name and instructions | something new is needed and you know which part to change |
| [Put it into my program](#put-it-into-your-program) | Run it once from Python and get the result | your program handles success and failure, and stops properly |

## Use it

You do not need to write code.

1. Follow steps 1 and 2 of [Getting Started](../guides/getting-started.md): install it and connect a model. The model is the AI that answers you. It can be one of your ChatGPT or Claude account, or one that runs on your own computer. The setup asks whether creatures should ask you before they change something.
2. When the setup is done, a conversation opens. Ask for something real, for example to tidy up the files in a folder.
3. Close it, then open the same conversation again. Each conversation you start, together with the creatures in it, is called a **session**. [Sessions](../guides/sessions.md) lists every way to open one again.

No account for any model yet? In the setup, choose the demo at the end of the list and take five short lessons in a practice folder. The answers there were written beforehand. You get to know the screen, but it cannot do your own work.

Read these when you need them:

- To change whether it asks you first: [Asking before changes](../guides/asking-before-changes.md).
- To see what it costs: [Cost](../guides/cost.md).
- For one that is always there, wakes by itself and looks after things: [Gems](../guides/gems.md).

## Build your own

The first two pages use a configuration file (YAML). At the end of the second you paste a short piece of Python, which you do not need to understand. For the third you should be able to read a little Python. First follow steps 1 and 2 of [Getting Started](../guides/getting-started.md) to install it and connect a model. Then go in this order:

1. [A creature from scratch](creature-from-scratch.md): add one thing at a time and see what changes.
2. [Where a behaviour belongs](thinking-in-modules.md): what the model may decide, and what has to happen every time.
3. [First trigger](first-trigger.md): start it without anyone typing.

Each page has an exercise: the situation changes, you answer, and the answers follow below. If you can answer, go on. If not, read that page once more.

You would rather change a finished one than start from nothing? Go to [First Creature](first-creature.md). It starts from a creature of the official package `kt-biome`, and you do not need the three pages above for it.

One creature can do a lot. When you need several that work separately and talk to each other, read [First Terrarium](first-terrarium.md).

## Put it into your program

You need to write Python (3.12 or later) and know `async` and `await`. You do not need the web page first.

1. Follow step 1 of [First Python Embedding](first-python-embedding.md): install it with `pip` and connect a model.
2. Do step 2: run it once and get the result. You see how success and failure differ, and how to stop.
3. Do the later steps when you need them: showing the answer as it is written, tools of your own, saving and resuming.

Read these when you need them:

- To chain several creatures: [Composition](../guides/composition.md).
- To let it use a Python function of yours: step 4 of [First Python Embedding](first-python-embedding.md).
- To learn how a creature's configuration file is written: "Build your own" above.

## I only want to look something up

- To get something done: [Guides](../guides/README.md).
- To look up a command or a field: [Reference](../reference/README.md).
- To learn why it is designed this way: [Concepts](../concepts/README.md).
- To see whether it suits you: [Boundaries](../concepts/boundaries.md).
- To change KohakuTerrarium itself: [Development](../dev/README.md).

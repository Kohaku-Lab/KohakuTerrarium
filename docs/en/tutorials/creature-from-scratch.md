---
title: A creature from scratch
summary: Begin with a file that has only a name and instructions, add one thing at a time and see what changes.
tags:
  - tutorials
  - creature
---

# A creature from scratch

**Question:** what is a creature made of, and what does each part do? (A creature is an AI agent that can use tools and can start working by itself.)

**When you are done:** you see a new requirement and can say which part of the configuration to change, and which part stays.

**You need:** steps 1 and 2 of [Getting Started](../guides/getting-started.md), so it is installed and a model is connected. If it is installed but you have [no model yet](#no-model-yet), you can still follow part of this page.

**You do not need yet:**

- `base_config` and `kt-biome`: nothing here is inherited from a finished creature. To change a finished one, go to [First Creature](first-creature.md).
- Plugins, sub-agents, channels: not used on this page.
- Python: this page only uses a configuration file.

## Prepare

Make a folder `library-helper` and put two files into it.

`hours.txt`:

```text
Open until nine this evening.
```

`config.yaml`:

```yaml
name: Jasmine
system_prompt: |
  You help in a library. Answer in one or two sentences.
  The opening hours are in hours.txt.
```

### No model yet

You can follow along with the demo. Add these two lines at the end of `config.yaml` (skip this if you have a model):

```yaml
controller:
  llm: demo/demo-en
```

It needs no account and costs nothing, but **the answers were written beforehand**. Whatever you ask, you get the same sentence, and it uses no tools. The page says "Demo" at the top all the time.

So you can see what is added to the list and whether the timer goes off, but not how it reads the file and answers. When you have a model, delete these two lines and start again from the top.

### Open it

Run `kt web` in a terminal and open `http://127.0.0.1:8001` in a browser (if it is already open, just use that). Then:

1. Press "New session" and stay on "One creature".
2. For "Working directory" choose `library-helper`. The creature works in this folder.
3. In "Or a local config folder or @package path" enter the full path of `library-helper` too, or pick it with "Browse…" beside it.
4. Press "Start".

The large name on the page belongs to this session and was chosen for you, for example `azure-bonsai`. The name you wrote is in small letters beside it.

Each time you change `config.yaml` below, start a new session the same way. A session that is already open does not follow the file.

## Only a name and instructions

This is already a creature. Say something and it answers.

The file names no model, so it uses your default model. You can type to it and its answer appears on the page. You did not have to write that either.

Now open "Settings" at the top, beside "Chat", and choose "Tools & Plugins". These are the settings of this session; the "Settings" at the bottom left are those of all of KohakuTerrarium. You wrote no tools, yet **the list is not empty**: there is memory, the canvas, tools to manage other creatures, and more. KohakuTerrarium gives these to every creature.

So "it is not in the file" does not mean "it cannot do it". To know what it has, look at this list, not only at the file.

Look for `read` in the list, the tool that reads files. It is not there, because it only comes when you write it into the file. The names of the other tools you can write are in [Built-ins](../reference/builtins.md).

## Add a tool

First ask it "How late are you open today?". It has no `read`, but it may still answer: when we tried it, it opened the file with the canvas tool from the list and was right. It may also say it does not know, or guess a time.

Now guess: what will be different with `read`?

Add two lines at the end of `config.yaml`:

```yaml
tools:
  - name: read
```

Start a new session and look at "Tools & Plugins" again. Now `read` is there.

Ask again: "How late are you open today?". This time there is a line `read` above the answer, followed by `hours.txt`. It read the file directly and then answered.

The sentence "The opening hours are in hours.txt" was there both times. Without `read` it may be right too, but it has to find a way by itself, and that may differ each time. **What to do goes into the instructions; what it does it with depends on the tools.** To know which way it took, look at the tools above the answer, not only at whether the answer is right.

To make sure these two lines made the difference, delete them and start another session: `read` is gone from the list. Then put them back.

## Without typing

So far it only started when you spoke first. Add four more lines at the end of the file:

```yaml
triggers:
  - type: timer
    interval: 60
    prompt: Say in one sentence how late the library is open today.
```

`interval` is in seconds. `prompt` is what the timer says to it each time, as if you had typed it.

Start a new session, type nothing and wait a minute.

A line "Triggered by timer" appears in the conversation. Then it reads `hours.txt` as before and speaks.

Only one thing changed: who starts it. `system_prompt`, the tool and the way it works are the same.

You can see the timer in "Settings" under "Triggers", marked "running".

When it has spoken, press ■ at the top right to stop the session. As long as it is open, it calls the model once a minute. With a paid model, each call costs money.

## What each part does

| What changed | Where to change it |
| --- | --- |
| How it talks, what it should watch for | `system_prompt` |
| An ability it must have | `tools` |
| When it starts working, and what it is told then | `triggers` |
| Which model it uses | Switch it below the conversation, or change the default model. Only to fix one model, write `controller:` and `llm:` below it into the file |

When it has answered, it has not stopped. It is still there and waits for your next sentence, or for the timer to go off again. It stops when you stop the session.

## A different situation

Try to answer without looking above:

> It should now read a file whenever someone puts a new one into the folder, and then say one sentence. It should not speak every minute.

1. Which part do you replace?
2. Does `read` have to be rewritten?
3. Where can you write what it should do with a new file?

### Answers

1. `triggers`. The moment it starts changes from "every minute" to "there is a new file".
2. No. The way it reads a file has not changed.
3. In two places. In `system_prompt` it sees it every time it starts working. In what the trigger says to it, it gets it only when that trigger wakes it.

`timer` cannot do "start when there is a new file" from question 1. For that you write a trigger yourself, which is what [First trigger](first-trigger.md) does.

## You can stop here

If you can answer all three, you are done with this page. You can delete the folder.

What next depends on what you want:

- It should be in a group without answering every message: [Where a behaviour belongs](thinking-in-modules.md).
- Something else should wake it: [First trigger](first-trigger.md).
- More finished abilities: [First Creature](first-creature.md), which starts from a creature of `kt-biome`.
- Every field: [Creatures](../guides/creatures.md).

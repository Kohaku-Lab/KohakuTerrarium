---
title: Where a behaviour belongs
summary: It got the message, so why is the group silent? Tell apart what it heard, what it decided to say, what was sent, and what has to happen every time.
tags:
  - tutorials
  - creature
  - channel
---

# Where a behaviour belongs

**Question:** it got the message, so why is the group silent? You want a creature in a group that reads every message but does not have to answer each one. What do you change?

**When you are done:** when the group is silent, you can say whether the creature did not hear, heard and chose not to speak, or wanted to speak and could not. You can also tell which things the model may decide, and which it may not.

**You need:** to have run a creature and to understand its configuration file. [A creature from scratch](creature-from-scratch.md) is enough. This page needs a real model. The demo is not enough, because the creature has to decide by itself whether to use a tool.

**You do not need yet:**

- How to write a plugin: the last step uses a finished one that you paste.
- How to connect a platform such as Discord: the group here is a channel in KohakuTerrarium, on your computer.

## Prepare

`config.yaml` on the last page described one creature. Now there is a group too, so you write a `terrarium.yaml`. It puts several creatures and the channels between them into one file, also called a "recipe". What you can write below each creature is the same as in `config.yaml`.

Make a folder `front-desk` with one file in it, `terrarium.yaml`:

```yaml
terrarium:
  name: front_desk
  creatures:
    - name: Jasmine
      system_prompt: |
        You are on duty in a library's group chat. The library is open until nine every evening and closed on Mondays.
        You get every message in the group.
        When someone asks about the opening hours, answer in the group with send_channel.
        Do not answer other small talk. Just write one sentence in your own conversation about why you do not answer.
      channels:
        listen:   [chat]
        can_send: [chat]
  channels:
    chat: The library's group
```

`listen` is the channels it hears, `can_send` the channels it may speak in. These are two different things, so they have a line each.

`send_channel` is the tool that sends words to a channel. Every creature has it; you do not write it under `tools`.

Run `kt web` and open `http://127.0.0.1:8001` in a browser. Then:

1. Press "New session" and choose "A team".
2. In "Or a local recipe folder or @package path" enter the full path of `front-desk`, or pick it with "Browse…" beside it. Leave "Working directory" as it is; this lesson does not use it.
3. Press "Start".

On the left are two things: the creature under "Creatures", and `# chat` under "Channels". Click `# chat`, and you also see the creature among the members on the right, marked "Listens and writes".

These are the two places to watch: **the group** (`# chat`) and **its own conversation** (click its name).

## Guess first

You will say two things in the group:

- "What's for breakfast?"
- "How late are you open today?"

It gets both. Decide before you read on: how many messages of its own will appear in the group? And in its own conversation?

## It heard, and said nothing

Write "What's for breakfast?" in `# chat`.

There is no new message in the group. Below your sentence there is a small line, "Answered in their own chat:", and its name.

Click its name. Its conversation has your sentence, and below it the reason it wrote, something like "This is small talk, so I do not answer".

**It heard you and thought about it.** What it writes stays in its own conversation and does not appear in the group by itself.

## It heard, and spoke

Go back to `# chat` and write "How late are you open today?".

This time its answer appears in the group. Look at its own conversation again: there is one more line than before, `send_channel`, with a tick in front and what it sent behind.

**That tool sent the words in the group.** The only difference between the two is whether it used `send_channel`, and the model decided that after reading your instructions.

The model words things differently each time, and now and then it judges wrongly. If it answered the one about breakfast, change the instructions in `system_prompt`. `listen` and `can_send` stay as they are.

## It did not hear at all

Among the members on the right of `# chat`, press "⋯" beside its name and choose "Remove from this channel". Then write "How late are you open tomorrow?".

The group is silent again, but the small line is different: "No creature is listening here right now". Your sentence is not in its own conversation either. It did not decide to stay silent; it does not know that anyone asked.

When you have seen it, press "+" beside its name under "Can join" to put it back. What you said while it was away does not wake it. Ask again and it hears you. It may then look through the channel's history by itself and answer the earlier one too.

## One more: it wants to speak and cannot

Press "⋯" beside its name, choose "Only listens", and ask "Are you open on Monday?".

There is no answer in the group, and the small line says "Answered in their own chat:" again, just like breakfast. Its conversation shows the difference: this time it wanted to answer. You see one of two things. There is a `send_channel` with a cross in front; open it and it says that the creature cannot speak in this channel. Or it noticed beforehand that it may not speak here, did not try, and only wrote that.

It may also try to get its voice back. That changes who may speak, so it stops first and asks you in its conversation; press "Deny". If you chose during the setup that it need not ask, it does it directly. When you have seen it, set it back to "Listens and writes".

Most of the time it honestly writes that nothing was sent. But that too is only something it wrote. **To know whether something was sent, look for a `send_channel` with a tick.**

Changing members on the page only affects this session; `terrarium.yaml` does not change. You made the change on the page, so you undo it on the page. Change the line in the file only when later sessions should be like that too.

All four together:

| What you did | In the group | In its own conversation | What to change |
| --- | --- | --- | --- |
| Small talk | No answer | Your words, no `send_channel` | If it should answer: `system_prompt` |
| Asked about the opening hours | An answer | Your words, `send_channel` with a tick | Nothing |
| Removed it, then asked | No answer | Nothing | The members of the channel, or `listen` in the file |
| Set it to "Only listens", then asked | No answer | Your words, and `send_channel` with a cross or a note that it may not speak | The members of the channel, or `can_send` in the file |

## Something new: hand over every time

The new requirement: **after every message it has dealt with, it passes the result to the creature on the next shift. Also when it did not answer.**

Guess first: is it enough to add "When you are done, hand over with `send_channel`" to `system_prompt`?

It will mostly do it, but not every time. The model decides whether to use a tool, and this must not be its decision. So this does not go into the instructions. It needs a wire: one line `output_wiring` in the configuration file.

Open `terrarium.yaml` and replace the whole file with this. Only two things are new: Jasmine's last line, `output_wiring`, and Mint, who takes the next shift.

```yaml
terrarium:
  name: front_desk
  creatures:
    - name: Jasmine
      system_prompt: |
        You are on duty in a library's group chat. The library is open until nine every evening and closed on Mondays.
        You get every message in the group.
        When someone asks about the opening hours, answer in the group with send_channel.
        Do not answer other small talk. Just write one sentence in your own conversation about why you do not answer.
      channels:
        listen:   [chat]
        can_send: [chat]
      output_wiring: [Mint]      # new: hand everything to Mint when done
    - name: Mint                 # new: the creature on the next shift
      system_prompt: |
        You take the next shift. Note down each result that is handed to you in one sentence.
  channels:
    chat: The library's group
```

A session that is already open does not follow the file, so stop it with the square at the top right and "End session", and start a new one the same way. Now there are two under "Creatures". Look at Mint's conversation first: it is empty.

Go back to `# chat`, say "What's for breakfast?" and "How late are you open today?" again, then open Mint's conversation:

- Both results arrived, **also the one without an answer**.
- Mint got what Jasmine wrote in its own conversation at the end, not what it sent to the group with `send_channel`. If Mint should know more, say in Jasmine's instructions what it should write at the end.
- Mint is not a member of `# chat` and heard nothing of the group. If you added it, both would get every message in the group, not just one of them.

`output_wiring` sends the result each time Jasmine is done, without asking the model. It guarantees that the result arrives. It does not guarantee that Mint understands it or does the right thing.

Then why not use a wire for the answer in the group too? Because a wire sends every time, also for breakfast. What needs a choice goes to a tool; what has to be sent every time it is done goes to a wire.

If you only want a record, you do not need Mint. The conversation of each creature is saved in the session, and you can open it later in "History". Another creature means one more call to the model at every hand-over.

## A different situation

Try to answer without looking above:

> A warehouse has a group, with a channel called `chat`. A sensor reports the temperature there every ten minutes. One creature tells everyone only when it is too hot. The manager also wants the creature on the night shift to know after every reading, whether everyone was told or not.

1. "Tell everyone" and "let the night shift know": which is a tool, which is a wire?
2. There was not a single warning in the group today. Where do you look first, and how do you tell apart: the sensor sent nothing, it was not hot enough, the creature did not hear, or nothing was sent?
3. The creature on the night shift should also hear each temperature itself. Which line do you change? Does the first creature change?

### Answers

1. Telling everyone depends on the temperature, so the model decides, with `send_channel`. Letting the night shift know happens every time, so it is `output_wiring`. The model judges wrongly now and then. If a warning must never be missed, do not leave it to the model: write a small program that compares the temperature, for example [a trigger of your own](first-trigger.md).
2. First look in the group for the temperatures. None means the sensor sent nothing. If they are there, look at the creature's own conversation. No temperature there: it did not hear, so check the members and `listen`. The temperature is there without `send_channel`: it decided not to speak, so check the temperature and the instructions. `send_channel` with a cross, or a note that it may not speak here: it was not sent, so check `can_send`.
3. Add `channels:` with `listen: [chat]` to the creature on the night shift. The first one does not change. Every creature that listens gets every message in the channel; another creature does not take it away.

## You can stop here

If you can answer all three, you can tell "it may decide" from "every time". One more step follows, in which you paste a short piece of Python. You do not need to understand it.

## The last step: look before every thought

The new requirement: **short-notice changes are written into a file. Jasmine has to see the last line before it judges anything.**

Guess first: where does this go? In `system_prompt` it will mostly read the file, but not every time. A wire does not work either, because it sends only after the creature has finished thinking. This has to be put in front of it **before** it thinks, every time. A plugin does that.

Put two more files into `front-desk`. `record.txt`:

```text
The copier is broken. Someone is coming to repair it.
The air conditioning is broken. We close at five today.
```

`last_record.py`:

```python
"""See the last line of the record at every waking."""

from pathlib import Path

from kohakuterrarium.modules.plugin.base import BasePlugin

RECORD = Path(__file__).parent / "record.txt"


class LastRecordPlugin(BasePlugin):
    name = "last_record"

    async def on_load(self, context) -> None:
        self.context = context

    async def on_event(self, event) -> None:
        last = RECORD.read_text(encoding="utf-8").strip().split("\n")[-1]
        self.context.add_slip(f"[Last line of the duty record: {last}]", key="last_record")
```

Then replace all of `terrarium.yaml` with:

```yaml
terrarium:
  name: front_desk
  creatures:
    - name: Jasmine
      system_prompt: |
        You are on duty in a library's group chat. The library is open until nine every evening and closed on Mondays.
        You get every message in the group.
        When someone asks about the opening hours, answer in the group with send_channel.
        Do not answer other small talk. Just write one sentence in your own conversation about why you do not answer.
      channels:
        listen:   [chat]
        can_send: [chat]
      output_wiring: [Mint]
      plugins:                   # new: the five lines from here
        - name: last_record
          type: custom
          module: ./last_record.py
          class: LastRecordPlugin
    - name: Mint
      system_prompt: |
        You take the next shift. Note down each result that is handed to you in one sentence.
  channels:
    chat: The library's group
```

Start a new session and ask "How late are you open today?" in `# chat`. It says five o'clock, although the instructions say nine.

If it still says nine, open "Settings" at the top, choose "Tools & Plugins", then "Plugins", and look for `last_record`. If it is not there, the file was not loaded: `last_record.py` has to be in the same folder as `terrarium.yaml`, with exactly this name. Correct it and start a new session.

Leave the session open. Add a line to the end of `record.txt`, "The air conditioning is repaired. We are open until nine again today.", save it, and ask "Are you still closing at five?". It knows that this is over. There is no tool that reads a file in its conversation, because it did not read the file: the plugin put the line in front of it each time.

The plugin puts that line beside your newest message and leaves everything before it as it was. The model service then does not have to work through the earlier part again, which saves time and money.

The plugin guarantees that it **sees the line every time**. It does not guarantee that it judges rightly every time. This plugin gives only the last line; it does not see the earlier ones in the file.

To write one yourself: [First Plugin](first-plugin.md).

## Where a behaviour belongs

| Ask first | When | Where it goes |
| --- | --- | --- |
| May it decide whether to do it? | While it thinks; it chooses | A tool, with instructions in `system_prompt` |
| Must it be sent every time it has finished thinking? | After it thinks, every time | `output_wiring` |
| Must it be seen every time before it thinks? | Before it thinks, every time | A plugin |

What you write in the instructions, it will mostly do. Do not leave something that must happen to the instructions alone.

One question comes before these three: what makes it start working? In this lesson it is `listen` of the channel. To start when nobody speaks, see [First trigger](first-trigger.md).

## A second exercise

> A configuration file has three creatures for guard duty, and two are on duty at a time. Both have to hear an alarm, and each judges for itself. Whoever thinks something has to be done reports it: perhaps both, perhaps neither. Before each judgement they have to see the last action taken, which is written in a file. Guards can change over at any time.

1. Where do hearing the alarm, reporting, and seeing the last action each go?
2. One goes off duty and the third takes over. What do you do on the page? What does the new one not know?

### Answers to the second exercise

1. Both have the alarm's channel in `listen`, and both get every alarm. Each decides about reporting: `can_send` together with `send_channel`. The last action comes from a plugin, and all three need it.
2. Among the members of the channel, remove the one that goes off duty and add the third under "Can join". Earlier alarms do not wake the new one; it only knows of them if it looks through the channel's history. It does see the last action, as long as its configuration has the plugin too.

## What next

You can stop the session you opened and delete the folder `front-desk`.

- The next page in this order: [First trigger](first-trigger.md).
- To let it do more: [First Custom Tool](first-custom-tool.md).
- To let several creatures work together: [First Terrarium](first-terrarium.md).
- What else a wire can do: [Terrariums: output wiring](../guides/terrariums.md#output-wiring).

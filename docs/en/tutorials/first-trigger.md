---
title: First trigger
summary: Write a trigger that wakes a creature when there is a new file, and tell "no event" from "an event, but nothing done".
tags:
  - tutorials
  - trigger
  - extending
---

# First trigger

**Question:** nobody typed anything, but something happened, and you want a creature to start working. Here, the thing that happens is a new file in a folder.

**When you are done:** you have a trigger you wrote yourself. When a file goes in and nothing happens, you know whether to look at the trigger or at the creature.

**You need:** [A creature from scratch](creature-from-scratch.md), and to be able to read a simple Python class. If you cannot, you can still paste it; it is explained below, and you only need it to change the code. This page needs a real model. The demo is not enough, because the creature has to read a file by itself.

**You do not need yet:**

- How to connect a webhook or a chat platform. We use a folder on your computer, with no account.
- Tools of your own: we use `read`, which is already there.

If all you want is "every so often", use the built-in `timer`, and for a certain time of day the built-in `schedule`. You need no code for either.

## Prepare

Make a folder `inbox-keeper` and put two files into it.

`inbox_trigger.py`:

```python
"""Wake the creature when a new file is put into the inbox folder."""

import asyncio
from pathlib import Path

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger

INBOX = Path(__file__).parent / "inbox"


class InboxTrigger(BaseTrigger):
    """Send one event for each new file."""

    async def _on_start(self) -> None:
        INBOX.mkdir(exist_ok=True)
        self.seen = set(INBOX.iterdir())

    async def wait_for_trigger(self) -> TriggerEvent | None:
        while True:
            new = sorted(set(INBOX.iterdir()) - self.seen)
            if new:
                self.seen.add(new[0])
                return self._create_event("new_file", f"New file: inbox/{new[0].name}")
            await asyncio.sleep(1)
```

`config.yaml`:

```yaml
name: Jasmine
system_prompt: |
  You help in a library. Answer in one or two sentences.
  When there is a new file, read it first. If someone returns a book, say which one.
  For anything else, say "Nothing to do".
tools:
  - name: read
triggers:
  - name: inbox
    type: custom
    module: ./inbox_trigger.py
    class: InboxTrigger
```

`type: custom` says you wrote it yourself, `module` is the file, and `class` is the name in that file.

## What the trigger does

A trigger decides only two things: **when to wake the creature, and what to tell it then.**

- `_on_start` runs once when the session starts. Here it makes the folder and notes the files that are already in it.
- `wait_for_trigger` waits, and returns an event only when something happened. After that, KohakuTerrarium calls it again to wait for the next thing.
- With several new files it sends one at a time. The next call sends the next one.
- Always wait with `await`, for example `asyncio.sleep`. `time.sleep` would stop every creature at once.
- The first string of `_create_event` is the name of this kind of event, and you choose it. The second is what the creature is told. Here it only gets the place of the file. Whether to read it, and what to do then, is up to the creature.

The trigger does not read the file or judge whether it matters. That is written in `system_prompt` and `tools`.

## Run it

Start a new session with `kt web`: stay on "One creature", then enter the full path of `inbox-keeper` in both "Working directory" and the config folder.

Both have to be the same. The `inbox` the trigger watches is beside `inbox_trigger.py`, and the `inbox/a.txt` the creature reads starts from the "Working directory".

First see whether it is waiting. Open "Settings" above the conversation and choose "Triggers". There is an `inbox`, with `InboxTrigger` below it, marked "running". The folder now has an `inbox` too.

Go back to "Chat" and type nothing. Write a file `a.txt` in `inbox-keeper` (not in `inbox`), then move it into `inbox` (drag it, or cut and paste). It says:

```text
Returned: The Little Prince
```

Why move it? The trigger sees a file as soon as it appears, whether or not you have finished writing. If you make a new text file directly in `inbox`, the empty file wakes the creature first, and renaming it wakes it again.

After a second or two a line "Triggered by inbox" appears in the conversation, then `read` with `inbox/a.txt`, and at the end what the creature says.

Now move in `b.txt`, which says "Nice weather today.". Guess first: will there be a "Triggered by inbox"?

Yes. It reads the file and then says there is nothing to do.

**A trigger decides when the creature wakes, not what it does once it is awake.**

If you put in two files together, you see "Triggered by inbox" twice, but it may look at both at once and answer only once. Nothing was lost: count the "Triggered by inbox" lines and the files it read, not the answers.

## Nothing happens

First look for "Triggered by inbox" in the conversation:

| You see | What went wrong | What to check |
| --- | --- | --- |
| No "Triggered by inbox" | No event was sent | Is `inbox` under "Triggers", and "running"? Is the file in `inbox-keeper/inbox`? Did a file of that name go in before? (A name that was there does not trigger again.) |
| It is there, but no `read` | It woke, but did not read | What `system_prompt` says; whether "Tools & Plugins" has `read` |
| There is a `read` with a cross | It wanted to read and could not | Open it to see why; whether "Working directory" is `inbox-keeper` |

## After you stop it

Press the square at the top right to stop the session, then put in a `c.txt`. Nothing happens, because the trigger stopped too.

Guess first: if you press "Resume" in "History" on the left, will `c.txt` be handled?

No. When the session resumes, the trigger starts again, and `_on_start` notes the files that are there once more. `c.txt` is among them. Only files put in after that wake the creature.

This comes from how this trigger is written; it does not have to be so. Whether files that arrive while it is stopped should be handled later is your decision. If they should, let the trigger save the names it has sent in a file and read them back in `_on_start`, instead of taking every file it finds as seen.

## A different situation

> The returns now come from another system and are no longer files. That system keeps every record, and each has a number. Records added while the session was stopped must not be missed.

1. Which file do you rewrite? Do you still need `read`? Does `system_prompt` change?
2. Can "must not be missed" go into `system_prompt`?
3. After the change there is a new record and nothing happens. Where do you look first?

### Answers

1. Rewrite `inbox_trigger.py` so that it waits for the other system. If the text of the event already has the record in it, you do not need `read`, and "read it first" in `system_prompt` has to change. "If someone returns a book, say which one" stays.
2. No. Without an event the creature does not wake, so it never sees `system_prompt`. The trigger has to save the last number it sent in a file, and go on from there the next time it starts.
3. Whether "Triggered by inbox" is in the conversation. If not, look at the trigger. If so, look at the creature.

## You can stop here

If you can answer all three, you are done with this page. Remember to stop the session. You can delete the folder.

What next depends on what you want:

- It should decide by itself whether to tell others: [Where a behaviour belongs](thinking-in-modules.md).
- An ability no finished tool has: [First Custom Tool](first-custom-tool.md).
- What else triggers can do: [Triggers](../concepts/modules/trigger.md) and [Custom modules](../guides/custom-modules.md).
- One that wakes by itself and lives in a chat app, without building it yourself: [Gems](../guides/gems.md).

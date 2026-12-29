---
title: What waits for you
summary: "Everything creatures ask you, in one list: approvals, questions, choices and finished work. How to answer, and how to say what to change."
tags:
  - guides
  - interface
  - approvals
---

# What waits for you

A creature that needs you says so in one place, for all your sessions: **For you to decide**, at the top of the list at the left.
The row is there while something is open, with its number.

<img class="when-light" src="../pictures/ask-waiting-light.webp#gh-light-mode-only" alt="The list For you to decide with three questions from three sessions" width="360">
<img class="when-dark" src="../pictures/ask-waiting-dark.webp#gh-dark-mode-only" alt="The list For you to decide with three questions from three sessions" width="360">

| What waits | What you do |
|---|---|
| **An approval**: a command it wants to run, a file it wants to change | **Allow once**, **Always allow … in this session**, **Deny**. [Asking before changes](asking-before-changes.md) |
| **A question** | Pick an answer or write your own |
| **A choice** between things to look at | Look, and pick one |
| **Finished work** | Read it, remark on it, say yes or no |
| **A stopped Drive, a turn that was cut off** | Go on, or let it be |

What somebody stands still for comes first, then the newest. Answer in the list, in the chat, on the phone, in ktui or in a plain terminal.

## Where to set it

| To do | Web page, desktop app | ktui, terminal |
|---|---|---|
| See all that waits for you, in every session | **For you to decide** in the left column | How many wait stands beside each session in the list of `kt` and `/resume`: questions, stopped Drives and turns that were cut off; open one to answer |
| Answer one | The card in the chat, beside it or in that list; that of an agent managing KT also on its page | The card in the chat; that of a [Gems](gems.md) or an agent managing KT beside any session opened with `kt attach` |
| Say whether creatures ask before they change something | See [Asking before changes](asking-before-changes.md) | The same page |

## Answer

- Press **Yes** or **No, or not now**, pick an option, or say it in your own words. Own words are always an answer.
- `Enter` sends and `Shift+Enter` begins a line. On a keyboard on the screen `Enter` begins a line and **Send** sends.
- An option that wants a remark, such as who pays, opens the field for it; **Send** sends both.
- A creature that cannot go on stands still until you answer. Words you type in the chat answer it too.
- Otherwise it goes on, and you answer when you like. The answer reaches it as a message. A bare "no" starts no turn: it reads that
  with your next message.

<img class="when-light" src="../pictures/ask-choice-light.webp#gh-light-mode-only" alt="A question with three signs for a bakery to choose from, each with its picture" width="360">
<img class="when-dark" src="../pictures/ask-choice-dark.webp#gh-dark-mode-only" alt="A question with three signs for a bakery to choose from, each with its picture" width="360">

## Finished work

A creature hands work in when the next step is yours to order: a change on its own branch that could go into main, a message
somebody else will get, something to buy. What you asked it to change right in your files, it just does.

<img class="when-light" src="../pictures/ask-proposal-light.webp#gh-light-mode-only" alt="A card that asks whether a repair shall be merged, with the diff, what yes means, the command that runs, and how to undo it" width="360">
<img class="when-dark" src="../pictures/ask-proposal-dark.webp#gh-dark-mode-only" alt="A card that asks whether a repair shall be merged, with the diff, what yes means, the command that runs, and how to undo it" width="360">

The card says what is new, what is uncertain, what a yes does and how to undo it. It opens beside the chat with everything there is to look at:
diffs, files, pictures, links and [pearls](canvas.md). A branch is one diff of all it holds that main does not, uncommitted and
new files included. Files are copied when the creature asks, so you see what it handed in.

### Say something to a place

<img class="when-light" src="../pictures/ask-remark-light.webp#gh-light-mode-only" alt="A remark written to one line of a diff, with the buttons Yes and No below" width="460">
<img class="when-dark" src="../pictures/ask-remark-dark.webp#gh-dark-mode-only" alt="A remark written to one line of a diff, with the buttons Yes and No below" width="460">

Choose a line, a paragraph, marked words, or a spot on a picture, and write what you think of it. Your remarks go to the creature
together, with any answer.

- **Leave out** takes one of several files or pictures away.
- With **Yes, with 1 remark** the creature does what you said first.
- The next version takes the place of the card; **Only what is new** shows what changed.
- In ktui, `alt+3` shows it all on the Work page and `F2` answers; **Comment on a line** and **Leave a part out** do the same there.

A creature can name the commands it ran as proof. KT looks up the newest run of each in the session and marks it as
worked or failed; one that KT finds no result for has no mark.

### When it is out of date

The list says so: **Already in main** when the branch it goes into holds the whole change by now, **is gone** when the branch or a file
no longer exists. **Not needed** ends such a card on the spot.

## What a yes allows

A card can name calls that run right after your yes. Each of them runs once without being asked about
again, if it is exactly the one on the card. Everything else follows
[your settings](asking-before-changes.md). A yes typed in the chat allows none of them.
The plain terminal has no buttons: there the card says which words to type, and typing just `yes` is the button.
An agent from outside KT, a [symbiont](symbionts.md), runs the commands on its card itself, in its own
program.
Commands stand on the card as they are. Calls of other tools are behind **Details**, because the card already says in
a sentence what your yes does; without such a sentence they stand open. The plain terminal leaves out the calls behind **Details**.

## Who else may answer

A [Gems](gems.md) or an outside agent that manages KT can answer plain questions for you. Finished work is always yours to decide: what
they say to it stands on the card under their name, and the card stays open. An agent outside KT asks you with the same card, through
[`kt-link ask user`](symbionts.md#what-it-puts-to-you).

While the machine of a creature is away you can answer all the same; the answer arrives when the machine is back.

## In a config

Creatures of the packages have the tool. In your own config:

```yaml
tools:
  - { name: ask, type: builtin }
```

`ask_user` in a config is this tool. `show_card` is left out without an error. The arguments are in the
[reference](../reference/builtins.md#interactive-and-memory).

## See also

- [Notifications while KT is closed](use-from-outside.md#notifications-while-kt-is-closed)
- [Asking before changes](asking-before-changes.md)

---
title: Proposals
summary: Answer what creatures ask, look at what they hand in and say what to change.
tags:
  - guides
  - frontend
---

# Proposals

A creature asks you with one tool, `ask`: a question, a choice between things you can look at, or finished
work it hands in for your yes. All of them are one card in the chat, the same in the page, in ktui and in
the plain terminal. An agent outside KT asks you with the same card, through
[`kt-link ask user`](symbionts.md#what-it-puts-to-you).

A creature hands work in when the next step is yours to order: a change on a branch of its own that could
go into main, a report or message somebody else will get, something to buy. What you asked it to change
right in your files, it just does. The card says what is new, what is uncertain and what a yes does.

## Answer

- Press **Yes** or **No, or not now**, pick an option, or say it in your own words. Own words are always
  an answer.
  In a field for an answer, `Enter` sends and `Shift+Enter` begins a line. On a keyboard on the screen
  `Enter` begins a line and **Send** sends.
- An option that asks for a remark, such as who pays, is only picked by the click: the field then says what is
  wanted, and **Send** sends both. The field may stay empty. In ktui the line for it opens by itself.
- A creature that cannot go on stands still until you answer. Words you type in the chat answer it too.
- Otherwise it goes on, and you answer when you like, also after a restart. The answer reaches it as a
  message. A bare "no" starts no turn: it reads that with your next message.

**For you to decide** in the left column lists what is open in every session; what somebody stands still
for comes first, then the newest. The row is there while something is open.

What was handed in long ago may be out of date. The list says so: **Already in main** when the branch it goes
into holds all of the change by now, whoever merged it and however, and **is gone** when the branch or a file
does not exist any more. **Not needed** ends such a card there and then: it is the "no" of the card, starts no
turn and does not start a session that sleeps.

Gems and outside agents that manage KT can answer plain questions for you. What is handed in for a yes is
always yours to decide: what they say to it stands on the card under their name, and the card stays open.

## Where to set it

| To do | Web page, desktop app | ktui, terminal |
|---|---|---|
| See all that waits for you, in every session | **For you to decide** in the left column | How many wait stands beside each session in the list of `kt` and `/resume`: questions, stopped Drives and turns that were cut off; open one to answer |
| Answer one | The card in the chat, beside it or in that list; that of an agent managing KT also on its page | The card in the chat; that of a [Gems](gems.md) or an agent managing KT beside any session opened with `kt attach` |
| Say whether creatures ask before they change something | See [Asking before changes](asking-before-changes.md) | The same page |

## Look and talk to a place

The card opens beside the chat with everything there is to look at: diffs, files, pictures, links and
pearls. Files are copied when the creature asks, so you see what it handed in. A branch is shown as one diff of
everything it holds that main does not, uncommitted and new files included.

Choose a line, a paragraph or marked words of a text, or a spot on a picture, and write what you think of that
place. Your remarks go to the creature together, with any answer.

When a yes covers several files or pictures, **Leave out** takes one of them away. Press **Yes, with 1 remark**
and the creature does what you said first. A listed call that has to change for it is asked about like any other.

While the machine of a creature is away you can answer all the same. The answer waits at the server and arrives
when the machine is back.

The next version takes the place of the card; **Only what is new** shows what changed since the last one.

In ktui, press `alt+3` to see it all on the Work page and `F2` to answer; **Comment on a line** lets you
pick a line and **Leave a part out** a file or a picture. The question shows what you left out (`✗`) and what you
said to a line (`✎`) until you answer. Of the next version, what is new comes first there.

A creature can name the commands it ran as proof. KT looks up the newest run of each in the session and
marks it as worked or failed, also when it was one of several in a call that worked; one without a mark
has no run there that says how it ended.

## What a yes allows

A card can name calls that run right after your yes. Each of them runs once without being asked about
again, if it is exactly the one on the card. Everything else follows
[your settings](asking-before-changes.md). A yes typed in the chat allows none of them.
The plain terminal has no buttons: there the card says which words to type, and typing just `yes` is the button.
An agent from outside KT, a [symbiont](symbionts.md), runs the commands on its card itself, in its own
program.

## In a config

Creatures of the packages have the tool. In your own config:

```yaml
tools:
  - { name: ask, type: builtin }
```

`ask_user` in a config is this tool. `show_card` is left out without an error. The arguments are in the
[reference](../reference/builtins.md#interactive-and-memory).

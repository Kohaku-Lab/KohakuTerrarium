---
title: Channel rooms
summary: "A channel of a team as a chat room: write to everyone or call one creature by name, choose who reads at once, reply, mark decisions, and change the members."
tags:
  - guides
  - interface
  - channel
  - team
---

# Channel rooms

The creatures of a [team](terrariums.md) talk in channels. Each channel is a chat room, and you are in it too: choose it under **Channels**
in the list at the left of the chat.

<img class="when-light" src="../pictures/chat-room-light.webp#gh-light-mode-only" alt="A room: you ask the reviewer by name, it answers with a quote; the lead's answer is marked as a decision; below each stands who reads it later" width="412">
<img class="when-dark" src="../pictures/chat-room-dark.webp#gh-dark-mode-only" alt="A room: you ask the reviewer by name, it answers with a quote; the lead's answer is marked as a decision; below each stands who reads it later" width="412">

Your messages are at the right, those of creatures at the left with their face, their name and beside it the model that wrote the message. Point at the
model for its provider and options; messages from before KT 3.0 name none. The room says who joined and left. What came while you were
elsewhere begins at **New messages**, on every device.

## Name somebody

`@` lists the members, **all**, and files.

<img class="when-light" src="../pictures/chat-room-names-light.webp#gh-light-mode-only" alt="The list after typing @: members with what they do in the channel, all, and files that just changed" width="432">
<img class="when-dark" src="../pictures/chat-room-names-dark.webp#gh-dark-mode-only" alt="The list after typing @: members with what they do in the channel, all, and files that just changed" width="432">

- **`@name`**: that creature reads the message at once and answers. The others get it as well.
- **`@all`**: everyone reads it at once.
- **No name**: those answer who are in the conversation; when nobody is, everyone reads it.
- **Reply** under a message quotes it, and it counts as written to whoever wrote it.

To give work to one creature, name it. Without a name, several may take it up.

### Call your Gems

Below the members the list has your [Gems](gems.md), and an agent that [manages the whole KT](symbionts.md#the-whole-kt) while it is connected.
Write `@Ruby what did we decide about the date?`, and Ruby comes and answers in the room, with its own picture and name. An answer to one of its messages calls it again.

- It reads your message and at most the last 10 of the room. Each call is one wake, also while it rests.
- Until its answer stands there, a line under your message says how far it is: about to read, working, or why it cannot answer and when it tries again.
- The creatures of the team read both messages with their next turn. Name one beside it, `@Ruby and @writer`, and that one reads yours at once.
- Only you call it this way. A creature reaches it with `group_send`.

## Who reads at once

Every member gets every message. Reading one at once costs a turn, so most of them wait: under a message, **Reads later** names those who read it with
the next ones, when the channel is quiet for a minute or many wait. Press a name to have that creature read it now.

Under the members you choose, for the channel or for one creature (**When it reads…**):

| Choice | What starts a turn |
|---|---|
| **those it is for** | A message with its name, an answer to it, `@all` |
| **everyone** | Every message, for every member |
| **only who is named** | Only its name; the rest it reads with its next turn |

For all of KT it is in Settings → **Behaviour** → **Messages in a channel**, in a recipe [`attention`](../reference/configuration.md#when-a-channel-message-is-read).

## Members

The button at the top right opens the side of the room.

<img class="when-light" src="../pictures/chat-room-decisions-light.webp#gh-light-mode-only" alt="The side of the room: the search, one decision, three members, who reads at once, and New creature" width="238">
<img class="when-dark" src="../pictures/chat-room-decisions-dark.webp#gh-dark-mode-only" alt="The side of the room: the search, one decision, three members, who reads at once, and New creature" width="238">

- **Listens and writes**, **Only listens**, **Only writes**: the menu of a member changes it, stops the creature or takes it out. A removal can be undone.
- A creature of the session that is not in the room joins with one click. **New creature…** starts another one.
- A new member reads the earlier messages that nobody has answered yet.

A red square beside the text field stops everybody who works in the room.

## Decisions and search

- **Mark as decision** in the menu of a message. Creatures mark theirs too. **Decisions** lists them at the side.
- **Find in #…** finds messages by their words or by who wrote them, and leads to the place.

## A channel beside a chat

Hold `Ctrl` (`Cmd`) and click the channel: it opens [beside the conversation](conversation.md#two-conversations-at-once). On the
[graph](graph.md) a channel opens inside the drawing. In ktui it is one of the [conversations](ktui.md#several-creatures).

## See also

- [Terrariums](terrariums.md): how channels and wires are declared.
- [Channel](../concepts/modules/channel.md): what a channel is.

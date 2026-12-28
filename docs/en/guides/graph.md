---
title: The graph
summary: "The Graph page: a team as a live drawing in four views, talking inside a node, connecting creatures by pulling a line, adding and removing them."
tags:
  - guides
  - interface
  - graph
  - team
---

# The graph

The **Graph** page of a session (`Ctrl+2`) draws its creatures, their channels and their wires while they work. You change the team there. The button **Graph** on
the [Lab](interface.md#lab) page shows all running sessions in one drawing.

<img class="when-light" src="../pictures/graph-network-light.webp#gh-light-mode-only" alt="The view Network: six creatures, two channels in green, and blue wires from one creature to the next" width="800">
<img class="when-dark" src="../pictures/graph-network-dark.webp#gh-dark-mode-only" alt="The view Network: six creatures, two channels in green, and blue wires from one creature to the next" width="800">

- A **box** is a creature: what it does now, its model, its sub-agents and tools. An amber edge means that it waits for you.
- A **green pill** is a channel, with the number of messages you have not read.
- A **green line** joins a creature and a channel: it speaks there, hears it, or both.
- A **blue line** is an output wire: when one creature has finished its turn, its answer goes to the other.

## Four views

| View | What it shows best |
|---|---|
| **Network** | Who is connected with whom. The view to connect things in |
| **Flow** | How work moves, from the head of the team downwards, with the channels written on the way |
| **Spawn tree** | Who made whom, beginning with you. Each card lists what the creature hears, where it writes, and to whom it hands its answer |
| **Bus** | A table: channels and wires as rows, creatures as columns. A click on a crossing changes listen, send, both, none |

<img class="when-light" src="../pictures/graph-tree-light.webp#gh-light-mode-only" alt="The view Spawn tree: you, the lead below you, and those it made" width="800">
<img class="when-dark" src="../pictures/graph-tree-dark.webp#gh-dark-mode-only" alt="The view Spawn tree: you, the lead below you, and those it made" width="800">

<img class="when-light" src="../pictures/graph-bus-light.webp#gh-light-mode-only" alt="The view Bus: each channel a row with a mark where a creature sends or listens" width="800">
<img class="when-dark" src="../pictures/graph-bus-dark.webp#gh-dark-mode-only" alt="The view Bus: each channel a row with a mark where a creature sends or listens" width="800">

## Talk inside the drawing

Click a creature. It opens where it stands, with **Chat** and **Details**; drag its corner to a size, and open several at once. A channel opens as its
[room](channel-rooms.md).

<img class="when-light" src="../pictures/graph-chat-light.webp#gh-light-mode-only" alt="A creature opened in the graph: its state, its conversation and the message box" width="530">
<img class="when-dark" src="../pictures/graph-chat-dark.webp#gh-dark-mode-only" alt="A creature opened in the graph: its state, its conversation and the message box" width="530">

**Details** has its model, tokens and context, the channels with **send** and **listen** as switches, its wires, who made it, and how many creatures it may spawn.

## Connect

Each box has two kinds of ports: a circle for channels, a diamond for answers. What comes in is at the top or the left, what goes out at the bottom or the right. Pull a line from one:

<img class="when-light" src="../pictures/graph-connect-light.webp#gh-light-mode-only" alt="A line pulled from one creature to another; beside it stands what it will do" width="522">
<img class="when-dark" src="../pictures/graph-connect-dark.webp#gh-dark-mode-only" alt="A line pulled from one creature to another; beside it stands what it will do" width="522">

| From | To | What happens |
|---|---|---|
| Circle of a creature | A channel | It speaks there |
| A channel | Circle of a creature | It hears the channel |
| Circle of a creature | Circle of another | A new channel: one speaks, the other hears |
| Diamond of a creature | Diamond of another | The second gets the answers of the first |
| The circle where it speaks | Empty space | A new channel in which it speaks |
| The diamond where its answer goes out | Empty space | A new creature that gets its answers |

A few words beside the pointer say what it will do before you let go. A line between two sessions makes them one.

On a line, the right button changes it: content or only a **ping** that the turn is over, a prompt template for the hand-over, the other direction, disconnect.

## Change the team

**Add** at the top right, or the right button on the empty drawing, adds a creature, a channel, or [Claude Code, Codex and others](connect-agents.md). The right button
on a creature has:

- **Chat**, **Open tab**, **Inspect**, **Interrupt**, **Start**, **Stop**, **Rename…**, **Change look**
- [**Become two…**](become-two.md), and for the second one **Give back**
- **New channel from here…**, **New creature wired from here…**
- **Make a creature of this**: its files go into [Studio](raising-creatures.md)
- **Remove creature**: KT asks what becomes of those it made, and says so when the session will split into two

## Large teams

- **Search** finds a creature or channel. **Focus** fades everything that is not connected with the marked one.
- **Group** puts creatures into frames by session or by machine; a frame folds.
- **Display** chooses which kinds of lines are drawn, their shape, the minimap, and channels as nodes or written on the lines.
- The round arrow lays everything out again, the frame beside it fits the view.

Keys: arrow keys go from node to node, `Enter` opens, `Delete` removes, `F` fits, `/` searches. [All keys](keyboard.md#on-the-graph).

## See also

- [Terrariums](terrariums.md): teams in files, channels and wires.
- [One creature becomes two](become-two.md)
- [Terminal interface](ktui.md): the same as a table, on its Graph page.

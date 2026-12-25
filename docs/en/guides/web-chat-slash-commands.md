---
title: Slash commands in the web chat
summary: "Commands and skills in the chat of the web page: the / menu, what a typed command does, /goal and /btw."
tags:
  - guides
  - chat
  - commands
---

# Slash commands in the web chat

Type `/` at the start of an empty Web Chat composer to open the live command and skill menu for the selected creature. Continue typing to filter by name. Use Up/Down to move, Enter or Tab to select, Escape to close, or click an item.

The menu lists every command and every enabled skill of the creature, in groups. The five you use most stand first. Picking a command that needs no arguments runs it; one that takes some is written into the box for you to go on. An arrow at the end of the row says that the command opens a page or a control instead: `/model` the model selector, `/status` the Status page. Tab only writes the name.

A command hides a skill of the same name or alias.

A typed command runs through the command endpoint, with the rights of the signed-in user, and its result or error appears in the chat under the line you typed. The model does not see either. Commands that ask first, such as `/clear`, open a confirmation. `/exit` and `/settings` belong to the terminal; in the Web Chat they say what to do instead, and the session goes on. `/btw QUESTION` also uses command routing, opening a context-aware side conversation rather than sending a parent chat turn. Neither the side question nor its answer becomes parent LLM input. Reopen, continue, or stop it with `/btw --open JOB_ID`, `/btw --continue JOB_ID QUESTION`, or `/btw --stop JOB_ID`; `/btw --more JOB_ID` goes on after the money limit stopped it. The inherited parent prefix is hidden from the side transcript. With `fork_enabled: false`, `/btw` is disabled. See [sub-agents](sub-agents.md#context-forks-and-btw).

Selecting a skill inserts `/<skill>`. Sending it starts a turn with the skill's instructions and your arguments; the chat shows the line you typed, with the instructions folded under it. A disabled skill is refused with a message. Text that starts with `/` but names no command or skill, such as a path, goes to the model as it is. The existing `/fork` session-copy operation is distinct from `/btw`.

The inventory is cached briefly per session tab and refreshed after expiry. Changing sessions or tabs cannot apply a stale response to the new composer.

Commands answer in the interface language, and so do their descriptions in the menu. This holds for the built-in commands and those of built-in plugins such as `/goal`; error details that come from below, ids and status values stay as they are. Commands from packages, constructors, or other plugins are never translated, even when they share a built-in command's name. Skill descriptions come from the optional `description_i18n` mapping in `SKILL.md` front matter (see [creatures](creatures.md#localized-skill-descriptions)); the menu picks the current locale and falls back to `description`. Switching the interface language updates an open menu immediately, without refetching the inventory: the cached inventory carries every locale. Commands and skills in the inventory carry their translations in `description_i18n`.

## Switching models from the graph

In **Graph**, click a creature: it opens in place, with **Chat** and **Details**. Click the model in **Details**, or the one below the message box; the same picker as in the chat opens. Choose a model and any variations, then click **Switch**. The change applies only to this creature; **Cancel** leaves it unchanged.

## API

- `GET /api/sessions/{session_id}/creatures/{creature_id}/command-inventory`
- `POST /api/sessions/{session_id}/creatures/{creature_id}/command`

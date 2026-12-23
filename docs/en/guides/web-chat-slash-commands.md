# Web Chat goals and skill discovery

Type `/` at the start of an empty Web Chat composer to open the live command and skill menu for the selected creature. Continue typing to filter by name. Use Up/Down to move, Enter or Tab to select, Escape to close, or click an item.

The menu includes the available `/goal` and `/btw` commands and enabled skills that the creature may invoke. Other user commands are left out of the menu because the Web UI has controls, selectors, inspectors, or settings for them: the model selector for `/model`, the status panels for `/status`, the composer button for `/compact`. They still run when you type them.

The complete command namespace still shadows colliding skill names and aliases, even though those commands are hidden from the menu. This prevents a suggestion from resolving differently on the server.

A typed command runs through the command endpoint, with the rights of the signed-in user, and its result or error appears in the chat under the line you typed. The model does not see either. Commands that ask first, such as `/clear`, open a confirmation. `/exit` and `/settings` belong to the terminal; in the Web Chat they say what to do instead, and the session goes on. `/btw QUESTION` also uses command routing, opening a context-aware side conversation rather than sending a parent chat turn. Neither the side question nor its answer becomes parent LLM input. Reopen, continue, or stop it with `/btw --open JOB_ID`, `/btw --continue JOB_ID QUESTION`, or `/btw --stop JOB_ID`. The inherited parent prefix is hidden from the side transcript. With `fork_enabled: false`, `/btw` is disabled. See [sub-agents](sub-agents.md#context-forks-and-btw).

Selecting a skill inserts `/<skill>`. Sending it starts a turn with the skill's instructions and your arguments; the chat shows the line you typed, with the instructions folded under it. A disabled skill is refused with a message. Text that starts with `/` but names no command or skill, such as a path, goes to the model as it is. The existing `/fork` session-copy operation is distinct from `/btw`.

The inventory is cached briefly per session tab and refreshed after expiry. Changing sessions or tabs cannot apply a stale response to the new composer.

Menu descriptions follow the interface language. Built-in commands (`source: "builtin"`, plus commands contributed by built-in plugins such as `/goal`) have their descriptions in the frontend locale files keyed by command name, and fall back to the server's description when the interface language has no entry (en, ja, de and ko show the server text). Commands from packages, constructors, or other plugins are never translated, even when they share a built-in command's name. Skill descriptions come from the optional `description_i18n` mapping in `SKILL.md` front matter (see [creatures](creatures.md#localized-skill-descriptions)); the menu picks the current locale and falls back to `description`. Switching the interface language updates an open menu immediately, without refetching the inventory: the cached inventory carries every locale. Skill entries in the inventory include a `description_i18n` field; existing fields are unchanged.

## Switching models from the graph

In **Graph**, select a creature and click its model in the right-hand **Details** sidebar. The same model picker used by Chat opens without leaving the graph. Choose a model and any variations, then click **Switch**. The change applies only to the selected creature; **Cancel** leaves it unchanged. The graph and sidebar refresh after switching. Sample graphs are read-only.

## API

- `GET /api/sessions/{session_id}/creatures/{creature_id}/command-inventory`
- `POST /api/sessions/{session_id}/creatures/{creature_id}/command`

## Screenshot instructions

No private/local screenshot file should be committed. For release notes or documentation screenshots:

1. Start Web Chat with a creature that has `/goal` and at least one enabled, invocable skill.
2. Select the creature tab and type `/` in an empty composer.
3. Capture the Goal and Skills menu, with one keyboard-selected option visible.
4. Type a filtering prefix and capture the narrowed menu.
5. Select `/goal` and capture its inline result, or select a skill and capture the streamed response.
6. Remove account names, tokens, filesystem paths, and private conversation content before publishing.

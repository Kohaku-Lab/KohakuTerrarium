# KohakuTerrarium 3.0.9

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

A small release with repairs for teams, approvals and Windows after [3.0.8](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.8). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @cyber-meow, who repaired how KT tells that Gemini declined a request (#910).

## What is new

- A right click on a row now opens its menu, for example in History, on models, keys and computers. In Studio the menu of a creature, a team or a part also opens it, starts a conversation, copies it, renames it or copies its path.
- In a conversation with a single creature, its menu in the list on the left can delete the conversation.
- The folder dialog opens where you last were, or beside your newest projects, and shows more folders at once.
- A PlantUML diagram in a Markdown file stays as text until you press **Draw it**. Its text then goes to plantuml.com, which draws it.
- **Settings** → **Version and updates** → **Never look for one by itself** now also stops the daily look for newer packages, and every install has it. The Library still checks when you open it.

## Fixes

### Approvals, settings and Gems

- A quick second press on **Allow once** could allow the next request before you had seen it. The buttons of that request now count only after they have stayed still for a moment.
- A mistake in `config.toml` no longer changes who may come in. **Settings** → **Security check** shows which line is wrong.
- When you ask your Gems to tell a group something, it is now reminded to leave out what is private and to tell you what it left out.

### Teams

- A helper that a creature starts on another computer and removes again stays in its team's conversation: one row in the history, where you can read what it did. Rows left from before move into their team by themselves when their files show that they belong to it.
- The size a recipe plans for a team (`max_creatures`) no longer stops it from growing. The creature that adds another is told how many there are and how many were planned. `adaptive_team` of kt-biome now grows as its lead needs (kt-biome 4.2.3).
- After KT starts, each team is listed as soon as it is back, without waiting for the others.
- A creature that came to this computer from another one could have its cost counted twice, and lose what its removed helpers had cost. Both are counted correctly now.
- A team in Studio that lacks a creature now says which one, and where you can bring it back.

### Other

- On Windows, KT could take a setting or a login for missing at the very moment it was being saved. It waits for the file now.
- KT starts with its own modules only.
- On Windows, the install line shows its words correctly in Chinese, Japanese and Korean. After `kt self-update` the first `kt` renews all its commands.
- When Gemini's filter stops an answer, KT now says that the request was declined, and by which filter. It looked like an empty answer before.
- What `/skill` or `/model` answered stays where you asked for it. On a device that was still reading the conversation it moved below each new answer.
- In a low window, the title and buttons of every dialog stay in sight, and the middle scrolls.
- A conversation that you open no longer jumps up a line for a moment while the row under the input loads.
- The formatted view of a Markdown file now works without internet.
- The desktop app, the page and ktui share one check for a new version, so KT asks less often.
- In the terminal, older conversations show dots where a helper had typed something.

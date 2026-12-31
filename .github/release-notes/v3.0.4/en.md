# KohakuTerrarium 3.0.4

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.3](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.3). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## What is new

- **Settings** → **Providers** shows how much of a GLM Coding Plan is used, for 5 hours and for the week, and its reset cards. A card can be used from there, after a question (#850, #883, thanks to @172908710).
- A large HTML page in the file panel shows while it still loads, with how much of it is here, and is not read again after every turn. The same goes for one that is handed in with a question (#882).
- `glob` and `grep` stop after a minute, give what they found and name the folders they did not finish. The creature can give them more time.
- `kt run --task --json` tells the tokens of the sub-agents too, as `all_tokens`.

## Fixes

### Creatures

- Searching files no longer runs forever when a folder links back to its own parent, or when a search starts at `/` on Linux.
- When a model's tool call arrives as broken text, the creature is told once and makes the call again. Before, the task ended as if it were done.
- When a model spends its whole output limit on thinking, the creature is told and goes on. Before, the task ended with an error.
- Two creatures that each have a helper file of the same name beside their own tools now each get their own. Before, the second silently ran the first one's helper.
- When a model refuses a sound recording, the creature still answers. Before, its answer could be empty if another creature had failed to start.
- When `kt run --task` or `kt resume --task` ends because a model service is busy or does not answer, the error says how to have KT wait for it.

### Several machines and Gems

- A message to a creature on another machine is no longer read twice when KT on that machine is started again at that moment.
- After a Gems stops a session on another machine, it sees the questions that are still open there at once.
- A Gems no longer shows 'In another KT' after accounts are turned on or off.
- A Gems that starts while the disk is full lives, and is saved once there is room. Before, it showed 'In another KT' until KT was started again.

### The page

- A long download no longer makes the page say that the server does not answer.
- HTML files opened in KT run in a more robust frame.

### Windows and installing

- On a busy Windows computer, KT no longer risks being ended by a question Python asks about the system.
- Stopping a `!` line also ends its helpers in the rare case that Windows had given the id of an ended process to another program.
- `kt self-uninstall` names every KT that is still open, also in the rare case that it was missed before.
- When the installer cannot download something, it no longer takes a port or a time with 403 in it for a network that forbids it.

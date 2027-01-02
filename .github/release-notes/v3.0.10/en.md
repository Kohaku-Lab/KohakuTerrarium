# KohakuTerrarium 3.0.10

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

A small release after [3.0.9](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.9) with ten repairs. Download a file below, or install with the one line on the [website](https://terrarium.kohaku-lab.org).

Thank you @wfjsw for the clear report about the desktop app (#911).

## Fixes

- A creature that works on a goal (`/goal` or a Drive) was told only the first 240 characters of it at each run, at most six points of when it is done, and none of its limits. Now it gets the whole goal each time.
- In the desktop app, the side buttons of a mouse, and `Alt+Left` on Windows, led back to the page "Starting KohakuTerrarium..." and the window stayed there. Now you stay in KT (#911).
- On Windows, a Python script that uses KT and gets its input from another program could stand still in its first turn. Now it runs through.
- The desktop and mobile apps bring kt-biome 4.2.3. Its team `adaptive_team` grows as its root needs, where it stopped at five creatures before.
- A button that a model puts under its answer sends a text of its own, which can say more than the button. Point at the button to read the whole text before you press it.
- The list of models that xAI gives for a Grok sign-in lost the thinking levels, showed models that xAI hides, and could not be read at all in some forms. Now it is read whole, so a new Grok model shows up by itself, with its levels. The Grok models that KT brings have thinking levels too.
- Google's Antigravity CLI has a new sign-in, `agy login`, and refuses the command that KT named until now once you have used it. Now KT names the new one, and its app on a phone uses it. With kt-agy 0.1.9 a creature also finds this login where the computer has no keyring: on Android, in WSL, in a container, over SSH.
- `kt update` and Update on the page said "already the newest" for up to an hour after a new version of a package was out. Now an update asks the market for what it has at that moment; an install too.
- `/compact`, and the button for it, answered "Nothing to compact yet" in a long conversation when the model had room for much more, such as 371k tokens of 1M. Now what you ask for by hand at least halves the context.
- The newest turns of a conversation could disappear from the page, or each new message was refused, until you reloaded. It happened after you had looked at another version of an answer with its arrows and an earlier answer was then made again, also in a second window or on your phone. The creature still had every turn that was missing. Now the page shows each turn the creature goes on with, unless you are reading an older version at that moment.

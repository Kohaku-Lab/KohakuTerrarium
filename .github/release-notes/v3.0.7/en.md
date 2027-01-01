# KohakuTerrarium 3.0.7

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.6](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.6). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @SLAPaper, who asked for the sessions of a project to come first (#891).

## What is new

### In the terminal

- Run `kt` in the folder of a project and the list begins with the sessions of this project, the running ones before the saved ones.
- `kt attach` and `kt resume` put the sessions of this project first too. In `kt resume`, Enter takes the newest of this project.

### Starting a creature

- While a creature starts, the rest of KT goes on: the files it is built from are read on the side. You notice it when KT or its data folder is on a slow disk or a network share.

## Fixes

- The list of running sessions comes when a creature joins or leaves at that moment. Before, it could answer with an error.
- A server that works for KT over SSH connects again also when its connection breaks just as KT writes to it. Before, on Linux and macOS, it could stay away until KT was restarted.
- A Gems, and an agent that manages KT, hears again from the creatures on other machines, and what those write to it arrives. Before, neither worked while a session ran on this computer too.
- In a team on several machines, a message said at the moment its channel gets another name arrives. Before, it could be given up.
- On Windows, a picture you have just given arrives also while a virus scanner still has it open.
- The extra `media` leaves out PyAV 19.2.0, which came out today and cannot write a stereo recording as MP3. Where it is installed already, KohakuTerrarium offers to download a version that can.
- A pearl that a creature on another machine made leaves the list as soon as you delete it. Before, it could stay there for up to ten minutes.
- At an address for paired devices, what a package adds to the page shows its words.
- The icons of what is chosen and of buttons stay bright where Chrome darkens pages by itself.
- The arrow that folds the list of recent conversations points the right way.
- The log no longer has two warnings that meant nothing.
- Turning accounts on while the Gems are looked after leaves no error in the log.

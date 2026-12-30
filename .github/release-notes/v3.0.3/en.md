# KohakuTerrarium 3.0.3

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.2](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.2). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## What is new

- **Add a Linux server with nothing but its SSH login.** Write `user@server` in **Settings** → **Machines** (or `kt machine add user@server`), and creatures can work there a minute or two later. When it asks for a password, KT shows one line to run in a terminal, which sets up a key once. KT installs itself on the server without administrator rights, keeps the connection and comes back to it after a break. The server needs no open port, no tunnel and not even the internet. Removing it can delete KT there too.
- **A Gems keeps as much of its conversation as you chose with its model.** Until now it was summed up at 200K tokens, whatever context length you had chosen. What you choose last holds, at the setup, in its chat or in its settings, and the picker shows the length that really holds. A length you chose earlier with its model holds after the update.
- Opening a long conversation of KT 2.x for the first time now says at once that it is being converted, how far it is, and that KT has to stay open until it is done; closing it means starting over.
- **Settings** → **Providers** shows how much of your Claude Code plan is used, as it does for Codex. It needs kt-claude-code 0.4.17, and any other package can do the same.
- Above the list of a provider's models stands which program named them, for example Claude Code 2.1.358.
- KT works with version 2 of the library `mcp` too (2.3 and newer), which another package may bring along when you update it. Where a version does not fit, KT says so in one sentence, with the command that repairs it.
- A package can bring a model that turns your speech into text in the browser itself: choose it in **Settings** → **Voice** under **In this browser**, and KT does not send the recording to its server (#877, thanks to @SLAPaper).
- A Gems that you have just made says hello, has a short look around and asks you what you would like, before anything else. In the morning your own matters come first. A Gems you already have takes the new instructions with the next start of KT.

## Fixes

### The page and the desktop app

- After you connect a provider, Settings no longer lists it below as something still to install.
- After an update or a restart, an open page shows the new lists of models by itself; it no longer needs a reload.
- Studio: going on with a trial or with the keeper, and starting over, no longer fail with 'Session is open in this process' in the Android app.
- When a conversation cannot be opened, or one of several you delete is in use, the page says why in your language, without a process number and a file path.
- On Windows, a package installs from KT's own copy again when GitHub is slow, and from GitHub when a mirror you set does not answer.
- The conversation no longer jumps when the buttons at the lower right of a chat get wider (#878).
- Mac: a window whose size macOS does not tell can no longer end the connection to the screen (#879).

### Conversations and teams

- A context length that you choose with the model of a creature now comes before the one in its config file.
- After a lost connection, creatures on slow machines get the notes of their team again.
- On macOS, opening a conversation no longer hangs now and then.
- On Windows, a team that you stop while it is still starting no longer leaves files of its Drives behind.
- Starting over, stopping or deleting a conversation while it is still loading no longer leaves it locked until KohakuTerrarium is restarted.
- A creature no longer gets the same piece of work twice when its team is joined or split at the moment the work is handed to it.
- Changing a long note without spaces, as in Chinese or Japanese, no longer makes the whole of KT stand still for seconds.
- Where KT's folder has two names, as on Android or behind a link, Gems and outside agents that manage KT go on hearing from the conversations they follow after a restart, and a last answer is not sent into the chat twice.
- What was said while the disk was full comes back into its conversation there too.
- `kt self-uninstall --purge` no longer deletes the copy of a project in which a creature has work that is nowhere else; it tells you where that copy is.

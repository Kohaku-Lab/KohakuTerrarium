# KohakuTerrarium 3.0.3

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.2](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.2). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## What is new

- **Settings** → **Providers** shows how much of your Claude Code plan is used, as it does for Codex. It needs kt-claude-code 0.4.17, and any other package can do the same.
- Above the list of a provider's models stands which program named them, for example Claude Code 2.1.358.

## Fixes

### The page and the desktop app

- After you connect a provider, Settings no longer lists it below as something still to install.
- After an update or a restart, an open page shows the new lists of models by itself; it no longer needs a reload.
- Studio: going on with a trial or with the keeper, and starting over, no longer fail with 'Session is open in this process' in the Android app.
- When a conversation cannot be opened because something else uses it, the page says so in your language, without a process number and a file path.

### Conversations and teams

- On macOS, opening a conversation no longer hangs now and then.
- On Windows, a team that you stop while it is still starting no longer leaves files of its Drives behind.

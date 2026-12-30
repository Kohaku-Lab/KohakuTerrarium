# KohakuTerrarium 3.0.2

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Small repairs after [3.0.1](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.1). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## What is new

- A provider of your own of the type `codex` takes picture models such as `gemini-nano-banana-3`: add one under **Settings** → **Models** → **Model for pictures** and choose how it is asked, as OpenAI images, Gemini or Codex. One address and key serve both chat and pictures (#861). [Guide](../../../docs/en/guides/models-and-keys.md#the-model-that-draws)
- Creatures change part of a file with `edit` and `multi_edit` without reading it first, which saves a step. To replace a whole file with `write` they still read it before.
- When something is wrong with KT, `kt triage` starts the Claude Code, Codex or Antigravity on your computer with all it needs to know about your KT. It finds the fault with you, and asks before it repairs something or files an issue. It works when KT itself does not start (#873). [Reference](../../../docs/en/reference/cli.md#kt-triage)

## Fixes

### The page and the desktop app

- Tool calls and thinking are always one folded line in the chat, from the first one on. It says what is running now and what went wrong, and opens to everything.
- The tray menu says that KT is running as soon as it is, in the language of the app, and long titles of conversations are cut there.
- On a touch screen, a button no longer stays grey after you pressed it.
- A conversation on another machine stays on the screen when that machine goes away.
- The Simplified Chinese of KT was read and polished by a native reader (#874).

### Teams, packages and creatures

- The channels of a team keep their order after a restart, and a renamed channel keeps its place.
- A creature or a recipe that you add to a session gets the defaults of **Settings** → **Tools & Plugins**, such as the sandbox, as a new session does (#875).
- On Windows, a team that you stop while it is still starting leaves no empty conversation behind.
- When you uninstall a package that was installed with `-e`, the Library and `kt uninstall` say that its folder stays, and where it is.
- On Windows, uninstalling such a package waits a moment when another program holds its link.
- kt-agy 0.1.7 uses `gemini-helium` by default, thanks to @hulyhulyhuly ([kt-agy#6](https://github.com/Kohaku-Lab/kt-agy/pull/6)).

### Gems

- **Remember earlier things** uses tokens only when something new reaches the Gems, and it takes a small model of the same service where KT knows one. The settings name the model.

### The terminal

- After the connection drops for a moment, ktui shows creatures, channels, names and answers as they are, and a reply that was cut off goes on without a doubled blank.

## Thank you

@172908710 for reporting #861 and for the Simplified Chinese (#874). @felix920506 for `kt triage` (#873) and #864. @cyber-meow for the defaults of creatures that join a session (#875).

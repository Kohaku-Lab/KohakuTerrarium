# KohakuTerrarium 3.0.1

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

A version of repairs for [3.0](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.0), with a few additions. Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## Before you update

Only if one of these is yours:

- To pair a computer again, update KohakuTerrarium on both sides first; with 3.0.0 on one side it comes in under a new name, such as `laptop-2`. Computers that are paired already just go on.
- **You linked a QQ group to a Gems:** remove the group in the settings of the Gems and link it again with a new code, so that it knows which one there is you. Discord and Telegram need nothing.
- **You drag files out of KT on Linux:** this needs the new desktop app.
- **You reach the desktop app through a proxy of your own with "I protect it myself":** it now lets in the addresses you name, one press each.

## What is new

- A phone knows several addresses of its computer. The home network and addresses on the internet can be open side by side, you pair once, and the new Android app takes the one that answers. [Guide](../../../docs/en/guides/use-from-outside.md)
- **Status** and **Settings** of a conversation choose a model with its effort, context length and other options, and so does a Gems.
- The desktop app can be used through your own Tailscale or proxy: press **I protect it myself** for the address. [Guide](../../../docs/en/guides/authentication.md)
- In the desktop app and the installed web app, `Ctrl+W` (`Cmd+W` on a Mac) closes the active tab (#860).

## Fixes

### The page and the desktop app

- After you switch to a model that has no display name, the page shows the new model.
- On Linux, a right click on a tab, project or session opens the menu where you clicked.
- On Linux, files you drag out of the desktop app arrive.
- Under Wayland, KT no longer offers a desktop window for things it cannot draw there, such as the desktop pet.
- On Linux and macOS, dragging a tab no longer selects text on the page.
- A creature you are making in Studio keeps its wishes and its name; before, it could end up called "new-creature".
- On Windows, a note, key or setting changed twice within a moment is read correctly.

### Long conversations and tasks

- Compaction while idle starts early enough on long conversations, and tries once more after a passing failure (#863).
- A task waits for a creature that joined while it was waiting for the others (#865).
- `kt resume` no longer picks a Pearl that somebody gave you (#868).

### Gems

- A Gems that someone speaks to in a group, with `@` or a reply, answers there. What you ask there counts as yours, and the settings show who wrote without getting an answer.
- A Gems answers in the channels of its own conversation, and to the creatures beside it (#872).

### Phone, agents and other computers

- On Android, a code you scan or type leads to its computer, and a phone that was removed is told so, with the way to pair again.
- `kt-link` reaches KT at every address, the desktop app included, and the invitation names the address for an agent on another computer.
- `kt mcp-serve` answers an agent that has the secret under any address.
- A computer that joins again gets its old name back, **Leave** ends the pairing on both sides, and a name under which no computer ever came is free again.
- On Windows, deleting a conversation removes its copy on another computer also when that computer is busy.
- When KT refuses a request, the message says what to do, and a command to copy in the terminal stays on one line.

## Thank you

@WilliamQin7 for reporting #865, #868 and #872, and @172908710 for #860 and #863.

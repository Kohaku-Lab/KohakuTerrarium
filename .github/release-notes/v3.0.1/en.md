# KohakuTerrarium 3.0.1

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Your Gems becomes a personal assistant that you simply talk to, and [3.0](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.0) gets its first repairs. Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

## Before you update

Only if one of these is yours:

- To pair a computer again, update KohakuTerrarium on both sides first; with 3.0.0 on one side it comes in under a new name, such as `laptop-2`. Computers that are paired already just go on.
- **You linked a QQ group to a Gems:** remove the group in the settings of the Gems and link it again with a new code, so that it knows which one there is you. Discord and Telegram need nothing.
- **You have a Gems:** it takes on the new way at its next wake. What you wrote about what you want it for stays, and so do its settings for your projects: the folders you chose and where its own changes go.
- **You drag files out of KT on Linux:** this needs the new desktop app.

## What is new

### Gems, your assistant

- A Gems is now your personal assistant, and KT, with the computers it can reach, is the home you share. It looks after your projects, files and sessions, and it lends a hand outside too, with a trip, an office or an appointment. [Guide](../../../docs/en/guides/gems.md)
- Press it and talk. Its diary runs through the same conversation, and beside it stand the decisions that wait for you anywhere in KT (#862), the teams at work for you and the list you share. A team opens over the page, and all of this works on a phone too.
- **What it knows of you** is one book for all your Gems, sorted by subject, where a birthday or a deadline comes up in time. You read it, correct it and take lines out.
- It has a browser of its own, which you watch live in the conversation and can take over at any moment. Choose a place for it to work and it has a computer of its own as well.
- A Gems can **remember earlier things**, with Agentic Memory of kt-biome. It is off until you switch it on, at the setup or in the settings; KT installs kt-biome for it, and it uses tokens of its own at every wake.
- It knows its way through an expense or insurance claim, a tax return or a refund: it reads the rules, fills in copies of the forms and tells you what only you can do.
- Write `@` and its name in any chat room, or in a channel of its own conversation, and it comes and answers there (#872).

### Also new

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
- A page that was open while KT was started again now says so, and how to go on.
- Tool calls and the thoughts among them fold into one line.
- `Ctrl+K` takes what you type from the moment you press it.
- A session window stays open when only the main page is loaded anew.
- With accounts or session windows, what you typed stays when a session is stopped from somewhere else.

### Creatures and their tools

- A card that a creature puts up with `ask` shows at the first try, also with choices beside its yes.
- `web_fetch` keeps the links of a page and reads PDF files.
- Skills in the folder that `KT_CONFIG_DIR` names are found.

### Long conversations, tasks and `kt`

- Compaction while idle starts early enough on long conversations, and tries once more after a passing failure (#863).
- A task waits for a creature that joined while it was waiting for the others (#865).
- `kt resume` no longer picks a Pearl that somebody gave you, and on the file of one it says what it is (#868).
- `kt resume` asks its questions apart from its output, so `--json` prints JSON alone, and without a terminal it asks nothing (#866).
- `kt resume --last` finds the last conversation sooner when many were saved lately (#870).
- `--task-timeout` refuses a value that is no number, and takes `inf` as no limit (#869).
- A Cursor login is no longer taken for a Grok subscription; Grok, Codex and other providers that you sign in to elsewhere keep no API key, and typing one or running `kt login grok-subscription` tells you how to sign in (#867).

### Gems

- A Gems that someone speaks to in a group, with `@` or a reply, answers there. What you ask there it does as if you had asked in KT, and the settings show who wrote without getting an answer.
- The model you choose in the settings of a Gems is the one it uses from its next turn.

### Phone, agents and other computers

- On Android, a code you scan or type leads to its computer, and a phone that was removed is told so, with the way to pair again.
- The Android app reaches a computer in two ways: scan its QR code, or connect directly by the address your browser opens it with.
- The Android app keeps every computer you connect it to until you remove it, and lists them all whichever one is open, so changing takes one press.
- The pairing page leads back to the phone, and a pairing that nobody answers is forgotten.
- A page that holds the host token can allow a new device.
- `kt-link` reaches KT at every address, the desktop app included, and the invitation names the address for an agent on another computer.
- An agent you connected with `kt mcp-serve` also gets in through your own address.
- A computer that joins again gets its old name back, **Leave** ends the pairing on both sides, and a name under which no computer ever came is free again.
- On Windows, deleting a conversation removes its copy on another computer also when that computer is busy.
- When KT refuses a request, the message says what to do.

## Thank you

@WilliamQin7 for reporting #865 to #870 and #872, and for the change that repairs #867 (#871). @172908710 for reporting #860, #862 and #863.

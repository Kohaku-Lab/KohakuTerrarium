# KohakuTerrarium 3.0.8

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Deleted conversations can be brought back, and more repairs after [3.0.7](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.7). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @cyber-meow, who repaired two faults (#893, #894), to @172908710, who reported the ones with names and nightly updates (#907, #892), and to @kevin-zf1123, who asked for clearer Chinese (#904).

## What is new

### Deleting and archiving

- A conversation you delete stays for 30 days, and you can bring it back with its name, project, Pearls and pictures. Press **Restore** in the notice right after deleting, or open **History** → **Recently deleted** later. In the terminal, type `/deleted`.
- **Settings** → **Files** shows how much room the deleted ones take, empties them, and sets the number of days. With 0, a conversation is gone at once. With accounts on, the administrator sets the days for everybody.
- When the disk is nearly full, KT offers to delete for good at once and says how much room that frees.
- **Hide** is now called **Archive**, for conversations and for projects.

### A new conversation

- A new conversation opens with fewer waits. You notice it most when KT keeps its data on a slow disk.

## Fixes

- A conversation opens when a name in it holds `#`, `?` or `/`, on the page, in the terminal interface and in `kt`.
- A picture that is gone from the disk no longer stops a creature that has answered it already. The creature gets its file name in its place, and the picture is back when the file is.
- A project keeps its notes when you moved its folder and also the folder around its new place.
- Nightly and release candidate desktop apps can be updated again. When an update cannot be installed, the app comes back by itself and says why.
- The window of the desktop app answers KT's own page alone.
- A computer that KT reaches over SSH, and that ends by itself after some hours without work, starts again for a host that connects at just that moment. What it could not send, it sends again.
- A folder of a saved conversation that your account may not open counts as missing, so the conversation opens and the creature goes on.
- In the terminal, what you type right after you answer or close a question is no longer lost.
- A Pearl made just after you open a conversation opens by itself.
- The message box of a Gems no longer shows whether it asks first: a Gems never asks.
- The list shows at once that a conversation on another computer has ended.
- Through a tunnel or a proxy, a request no longer gets lost after the page was idle for a while.
- In Chinese, the second answer to a question now says clearly that it is about this question only.
- To install the `.msi` from a network drive, copy it to this computer first, or take the `.exe`.

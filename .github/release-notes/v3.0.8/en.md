# KohakuTerrarium 3.0.8

[繁體中文](zh-TW.md) · [简体中文](zh-CN.md)

Deleted conversations can be brought back, paired phones stay paired, and more repairs after [3.0.7](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/tag/v3.0.7). Install with the files below or the line on [the website](https://terrarium.kohaku-lab.org).

Many thanks to @cyber-meow, who repaired three faults (#893, #894, #908), to @172908710, who reported the ones with names and nightly updates (#907, #892), and to @kevin-zf1123, who asked for clearer Chinese (#904).

## What is new

### Deleting and archiving

- A conversation you delete stays for 30 days, and you can bring it back with its name, project, Pearls and pictures. Press **Restore** in the notice right after deleting, or open **History** → **Recently deleted** later. In the terminal, type `/deleted`.
- **Settings** → **Files** shows how much room the deleted ones take, empties them, and sets the number of days. With 0, a conversation is gone at once. With accounts on, the administrator sets the days for everybody.
- When the disk is nearly full, KT offers to delete for good at once and says how much room that frees.
- **Hide** is now called **Archive**, for conversations and for projects.
- In Studio you can delete a creature, a team or a part such as a tool: right-click it, or press **⋯**. It stays for 30 days under **Recently deleted** in Studio, conversations that use it go on, and **Restore** puts it back where it was.

### Calls and messages

- Press a tool call to see what it was given and what it gave back. Where something is cut, **Show all** opens everything, to read and to copy. In ktui, press `ctrl+o`.
- Messages from other creatures, channel messages and triggers can be read whole in the creature that received them, in older conversations too. Before, they were cut without a sign.

### A new conversation

- A new conversation opens with fewer waits. You notice it most when KT keeps its data on a slow disk.

## Fixes

- Security: a conversation file you got from somebody else can no longer get around the limits KT sets for it. Update before you open files from people you do not know.

### Phones and other devices

- A paired phone stays paired. It could lose its pairing when its page or app was open while KT started, when two KTs ran on one computer on your home network, or when it changed addresses and an answer got lost. For two KTs on one computer, update the Android app too.
- KT keeps its port on the home network, so the address your phone saved still works after a restart. A pairing whose answer got lost goes on by itself.
- With accounts on, a browser you use stays signed in. Before, it asked for the password again after 90 days.
- Opened from the home screen of an iPhone or iPad with iOS 27, the top of the page is sharp now. Before, the system blurred it.
- You still pair anew when the computer gets another address at home, or a temporary Cloudflare address after a restart.

### Conversations

- A large conversation with messages from before 3.0 could stop KT from answering for more than 40 seconds after each start. It opens at once now, and the old messages that were missing are shown again.
- An answer you type to a creature's question is no longer lost when you press **Stop** right after it.
- A queued message that you change and send at once goes out with its new words and pictures.
- A timer that goes off just as KT closes keeps its time. After KT was ended by force, it no longer wakes the creature twice for the same thing.
- A conversation opens when a name in it holds `#`, `?` or `/`, on the page, in the terminal interface and in `kt`.
- A picture that is gone from the disk no longer stops a creature that has answered it already. The creature gets the file name in its place, and the picture is back when the file is.
- A saved conversation that points into a folder your account may not open, such as one of another account of the computer, opens, and the creature goes on.
- A project keeps its notes when you moved its folder and also the folder around its new place.
- Opening a channel with new messages no longer pushes the whole conversation up, with its top cut off and an empty strip at the bottom.
- A Pearl made just after you open a conversation opens by itself.
- The list shows at once that a conversation on another computer has ended, and the last words of a conversation, also on a slow computer.
- A team you start on another computer is listed under the folder it works in. Before, it stood under the folder in which KT was started there, and its own project said that it had no conversation yet. Teams that stand in the wrong place move to the right one after you update KT on this computer.
- Conversations of the last months are listed without the year, so that their names have room again after New Year.
- When another creature writes to your Gems and it then tells you something, you see its answer right away. Before, all of it was folded into "It and other creatures wrote to each other".
- The message box of a Gems no longer shows whether it asks first: a Gems never asks.

### The desktop app and `kt app`

- Nightly and release candidate apps can be updated again. When an update cannot be installed, the app comes back by itself and says why.
- In `kt app` on Windows, **Reload** after KT was started again loads the page anew. Before, nothing happened.
- The window of the desktop app answers KT's own page alone.
- To install the `.msi` from a network drive, copy it to this computer first, or take the `.exe`.

### Other

- Through a tunnel or a proxy, a request no longer gets lost after the page was idle for a while.
- A computer that KT reaches over SSH ends by itself after some hours without work. Connecting at just that moment works now, and what it could not send is sent again.
- In the terminal, what you type right after you close a question with Esc is no longer lost, and a panel or command you open right after Esc opens.
- In Chinese, the button that turns a question down is worded more clearly.
- With a ChatGPT (Codex) login on Windows, KT could say for a moment that you are not signed in, just while the login was being renewed. It waits for the new one now.
- With tools called as text (`tool_format: bracket` or `xml`), an answer you stopped while its tool was already running could be missing from an export.

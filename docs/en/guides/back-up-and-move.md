---
title: Back up and move
summary: Copy KT to a backup, a new computer or another system, and what KT finds again by itself.
tags:
  - guides
  - backup
  - sessions
---

# Back up and move

KT keeps everything in one folder, `~/.kohakuterrarium` (`kt config path` shows where yours is). A copy
of it is a backup, and the same copy on another computer is your KT there. No export is needed.

## Copy

1. Stop KT: quit the desktop app from its tray icon, or `kt serve stop`. A copy made while KT runs may
   lack the last messages.
2. Copy `~/.kohakuterrarium`. If you set `KT_SESSION_DIR`, copy that folder too.
3. Copy the folders your creatures work in, and those of your own creatures and packages that lie
   elsewhere. Git repositories can also be cloned again.

For another computer, leave `runtime/` out: it is the installed KT itself. Only its file `live.kvault` is
worth taking, if the sessions that were running should come back by themselves. These can stay behind too,
since KT makes them again:

| In `~/.kohakuterrarium` | What it is |
|---|---|
| `logs/`, `run/` | Log files, and which server runs |
| `browser/program/` | The browser KT downloaded |
| `computer/` | The screens of creatures. What lies on them goes with it |

The copy holds your API keys and logins. Keep it where you would keep a password.

## On the other computer

1. Install KT, and quit it if it has started.
2. Put the copy into `~/.kohakuterrarium` of the new user, beside the `runtime/` that is there. If KT was
   used there already, move everything but `runtime/` aside first: two KT folders cannot be merged.
3. Put your project folders where they were below your home folder. `C:\Users\ann\code\shop` becomes
   `/home/bob/code/shop`, for example.
4. Run `kt doctor`, then start KT.

KT notices that it is at another place. User name, home folder and system may all be different: sessions,
projects, kept memory, Gems, linked packages, MCP servers and the folders named for accounts are found
below the new home folder. Sessions that were running come back, and Gems go on in the conversation
they had.

### Folders that are somewhere else now

A project that lay outside your home folder, or that you put at another place, is shown as missing. Tell KT where it is:

```bash
kt config moved "D:\work\shop" ~/code/shop
```

Everything in KT that names the old folder, or a folder in it, uses the new one from then on. This also
works for a folder you moved on the same computer. `kt config moved` alone shows what you told it.

A linked package (`kt install -e`) whose folder is missing is marked in **Library** → **Installed**, and
`kt list` and `kt doctor` name it too.

## What stays behind

| What | What to do |
|---|---|
| API keys in the [system keychain](desktop-app.md#api-keys-in-the-system-keychain) | Turn the keychain off before you copy, or enter the keys again |
| Logins in the browser KT keeps for creatures | Sign in again. The system encrypts them for one user of one computer |
| Start at login, the `kt` command in the terminal | Turn them on again on the new computer |
| Python libraries that only you installed | Install them again. KT brings those of packages back by itself |
| Work a Gems has not committed in a Git worktree of its own | Commit it first, or run `git worktree repair` in the project |
| Programs and paths inside your own config files and scripts | Change them by hand, above all between Windows and Linux |

Sessions on [other machines](laboratory.md) stay on those machines. They join again once the new
computer has the address they connect to.

## Do not run both

After the move, use one of the two. Both would answer the same chats, wake the same Gems and use the same
logins, and their sessions grow apart. To try a backup, turn the other KT off first.

## Go back to a backup

On the same computer, a backup may hold `runtime/` as well. Stop KT, move the present `~/.kohakuterrarium` aside, put the backup in its place and start KT. An older
KT may not read the sessions of a newer one, so install the version you had, or a newer one.

One session alone can be copied too: [Copying or backing up sessions](sessions.md#copying-or-backing-up-sessions).
On another computer it is [a session from elsewhere](sessions.md#a-session-from-elsewhere): one press uses the tools, programs and folders it names. With the whole `~/.kohakuterrarium`
moved, nothing is asked.

## See also

- [Sessions](sessions.md)
- [Packages](packages.md)
- [Settings of the app](settings.md)

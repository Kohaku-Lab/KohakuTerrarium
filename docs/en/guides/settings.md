---
title: Settings
summary: "Every section of the Settings page, and theme, language, text size, notifications and sounds, log files, folders, the settings files and the security check."
tags:
  - guides
  - interface
  - settings
  - log files
---

# Settings

**Settings** is at the bottom of the list at the left. The search at its top finds a setting by its words. Any [Gems](gems.md#ask-it-about-kt) also tells
you where one is, and changes it when you ask.

<img class="when-light" src="../pictures/settings-light.webp#gh-light-mode-only" alt="The page Settings with its sections at the left" width="800">
<img class="when-dark" src="../pictures/settings-dark.webp#gh-dark-mode-only" alt="The page Settings with its sections at the left" width="800">

| Section | What is there | More |
|---|---|---|
| **Appearance** | Theme, language, zoom, text size of each place, layout on this device, the pictures of creatures | [below](#what-belongs-to-a-device-and-what-to-kt) |
| **Notifications** | Which come, with which sound, and on a phone while KT is closed | [Use from outside](use-from-outside.md#notifications-while-kt-is-closed) |
| **Voice** | Speak into the message box, have answers read aloud | [Voice](voice.md) |
| **Desktop**, **Startup** | Tray, start with the computer, keep awake, shortcut | [Desktop app](desktop-app.md) |
| **Phone and remote** | QR code, ways in from outside, paired devices, agents that work on this computer | [Use from outside](use-from-outside.md) |
| **Account** | Accounts, invitations, where you are logged in, API tokens | [Authentication](authentication.md) |
| **Machines** | Let other computers join, one line to copy | [Several computers](laboratory.md) |
| **Providers** | Keys, subscriptions, model servers | [Models and keys](models-and-keys.md) |
| **Models** | Which model by default, for compaction, pictures and voice; prices | [Models and keys](models-and-keys.md) |
| **MCP Servers** | Tools of other programs, for every session | [MCP](mcp.md) |
| **Tools & Plugins** | What new sessions begin with | [Plugins](plugins.md) |
| **Behaviour** | Asking before changes, how many creatures may be started, when channel messages are read, Drives | [Asking before changes](asking-before-changes.md) |
| **Computer and browser** | The browser of the creatures and its logins, the desktops they work on | [Computer use](computer-use.md) |
| **Version and updates** | Update, go back to an older version, where to download from | [Updates of the app](app-update.md) |
| **Files** | Where everything is, what takes the space, log files, settings files | [below](#files-and-log-files) |
| **Security check** | What is open, and to whom | [below](#the-security-check-page) |
| **Learn KT** | The lessons again | [Install and set up](setting-up.md#the-lessons-and-the-demo) |
| **Claude Code, Codex, agy …** | Put outside agents to work in KT, or let one manage it | [Connect agents](connect-agents.md) |

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Do the tutorial again, try the demo | Settings → **Learn KT** | `/setup` | |
| Have a page show you where to press, again | The light bulb of the page, or Settings → **Learn KT** → **On the page itself** | `/lesson` | |
| Light or dark theme, language | Settings → **Appearance** | `ctrl+k` → **Appearance** | `kt` speaks [the language of the computer](../reference/cli.md#language) |
| Desktop, tablet or phone layout on this device | Settings → **Appearance** → **Display** → **Layout on this device** | | |
| Where the face stands in a channel, on a phone or tablet | Settings → **Appearance** → **Display** → **Messages in a channel**, on that device | | |
| Whether Enter sends a message on this device | Settings → **Appearance** → **Display** → **Enter key on this device** | | |
| Zoom and reading size, when the text is too small or too large | Settings → **Appearance** → **Display** | | |
| Text size of the chat, the file tree, files, documents, each by itself | Settings → **Appearance** → **Advanced** → **Text size of each place**, or the button at the top of the pane | | |
| The figures that show what a creature is doing, the one in the chat (off or its size), whether they move, faces in lists | Settings → **Appearance** → **Pictures of creatures and Gems** | `/look`: the picture of a creature, seen on the Graph page | |
| Whether creatures hear which file is open | Settings → **Behaviour** → **Tell creatures which file is open** | | |
| Which notifications come, and with which sound | Settings → **Notifications** | `ctrl+k` → **Appearance** | |
| How many images of the chat a Codex model gets again | Settings → **Behaviour** → **Advanced** → **How many pictures of a conversation Codex models see** | `ctrl+k` → **Pictures** | |
| How long KT keeps its log files | Settings → **Files** → **Log files** | `ctrl+k` → **Log files** | `kt config logs set keep_days <days>` |
| Where KT downloads from | Settings → **Version and updates** → **Download sources** | `ctrl+k` → **Download sources** | `kt config downloads set kind <automatic\|official\|china>` |
| Compact idle conversations | Settings → **Models** → **Compact while idle** | `ctrl+k` → **Compact while idle** | `kt config compaction set when_idle <tokens>` |
| Which model draws | Settings → **Models** → **Model for pictures** | `ctrl+k` → **Default model for pictures** | `kt config pictures set model <name>` |
| Speaking into the message box, reading aloud ([Voice](voice.md)) | Settings → **Voice** | | `kt config voice` |
| See the folders KT uses | Settings → **Files** → **Where things are** | | `kt config path` |
| How long a deleted session, creature or team can be brought back, and the room they take | Settings → **Files** → **Recently deleted** | `/space`, `/deleted` | |
| See and delete the files of deleted sessions, and old session files left after an upgrade | Settings → **Files** | `/space` | |
| See and delete releases and libraries KT itself no longer uses | Settings → **Files** | | |
| Edit a settings file by hand | Settings → **Files** | | `kt config edit <name>` |
| See what is open to others or runs without asking | Settings → **Security check** | | |

## What belongs to a device, and what to KT

Each device has its own look: theme, zoom, reading size, layout, the figures, the widths of
panels, the view of the graph, and which notifications and sounds come. So your phone and your
computer can differ, and a new device begins with KT's usual look and not with that of another
one. KT keeps a copy for each device: it is given back when the desktop app has another
address, or when a browser on this computer was cleared. A phone whose browser was cleared
pairs again and counts as a new device.

A few choices go with you: a new device begins with the language, what is read aloud and the
models you used last.

When you ask a [Gems](gems.md#ask-it-about-kt) or an agent that manages KT to change one of
these, all your devices take it, and ktui takes the theme and the notifications. What you
choose on a device afterwards stays there.

Everything else on the settings pages belongs to KT and is the same everywhere.

A browser shows notifications only after you allowed them there. It can also get them
[while KT is closed](use-from-outside.md#notifications-while-kt-is-closed). The desktop app
needs no such step.

What waits for you has one count, in all sessions, Gems and agents that manage KT: at **For
you to decide**, in the title and icon of the browser tab, at the icon of the desktop app and
in the title of ktui. `(?3)` in front of the title means three things wait for you, `●2` that
two turns ended while you were away. A drive that stopped counts too, until you decide about it. What the open
conversation asks you is not counted while you look at it.

A notification opens the question it tells of. Once that is answered, on any device, the
browser and the desktop app on Windows take the notification away.

## The pictures of creatures

<img class="when-light" src="../pictures/faces-choose-light.webp#gh-light-mode-only" alt="The dragon girls to choose from as the look of a creature" width="536">
<img class="when-dark" src="../pictures/faces-choose-dark.webp#gh-dark-mode-only" alt="The dragon girls to choose from as the look of a creature" width="536">

KT shows each creature as a small dragon girl that acts out what it does: at work,
waiting for you, idle, asleep. An axolotl beside her is a sub-agent, a fish a command in
the background. Settings → **Appearance** → **Pictures of creatures and Gems** hides them
all, or only some: **Figure in the chat** is the one on the message box, which can also be
**None**, and **Faces in lists** are those in lists, on tabs and beside messages. The figure
has the same choice itself: right-click it, or keep a finger on it, and pick **Hide it here**.

Drag the figure with the mouse or a finger to where it is not in your way: along the message
box, or into the free space beside it, where it covers no text. It stays there in every chat on
this device. Its menu has **Move left**, **Move right** and **Back to its place**. It still makes
way for an open window and comes back afterwards.

**Movement of the figures** can be **Still**: each then shows one picture that changes only when
something happens, so you still see who works, waits for you or sleeps. The menu of the figure has
it as **Keep it still**. As long as you have not chosen, they are still where your system
asks for less motion. The pets of the extension `virtual_pet` do not follow this choice.

A creature gets one at random and keeps it. To choose another, right-click the figure on
the message box, or keep a finger on it, and pick **Change look**. The same entry is in the
menu of the creature in the list and on its card in the graph, behind its face above the
conversation, and on a phone on the sheet of the creature. You can also use
[pictures of your own](gems.md#a-picture-of-your-own). The choice shows at once in every
window and stays with the session.

KT's own pictures are © Kohaku-Lab under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Those of Kohaku are under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): not for commercial use, and what you make of them
is shared under the same licence. That is about pictures taken out of KT: as a part of it everybody
may use them, companies included. The license of KT does not cover the pictures.

A creature you write starts with the same look every time when you choose one on its page
in Studio, or with [`look:`](../reference/configuration.md#top-level-fields) in its config.

## Files and log files

The settings are files in `~/.kohakuterrarium/`, or in the folder that
`KT_CONFIG_DIR` names. [Configuration](../reference/configuration.md) describes each.
Sessions are in `sessions/` below it, logs in `logs/`. Log files are kept
for 30 days, or for as many as you set: Settings → **Files** → **Log files**. Deleting older
log files never touches a session.

## The Security check page

<img class="when-light" src="../pictures/settings-audit-light.webp#gh-light-mode-only" alt="The page Security check, each line with what it means and a button to the setting" width="399">
<img class="when-dark" src="../pictures/settings-audit-dark.webp#gh-dark-mode-only" alt="The page Security check, each line with what it means and a button to the setting" width="399">

It lists what other people or devices could reach, and what happens without a question
to you: a server open to the network without a login, tools you always allow, a machine
connected without encryption. Each line says what it means, and most have a button that
leads to the setting. Nothing there is blocked.

A settings file that KT cannot read, for example because a comma is missing, is not lost
when you change a setting: what was in it stays beside the new file as
`<name>.damaged-<mark>`, and this page names it. A single value that KT does not know counts
as not set; the others in the file still hold. For `network` and
`project_folder` of the computer settings, which are on by default, it counts as off.

## See also

- [Back up and move](back-up-and-move.md)
- [Models and keys](models-and-keys.md)
- [Asking before changes](asking-before-changes.md)
- [Use from outside](use-from-outside.md): phone and other devices.
- [Desktop app](desktop-app.md): tray, start with the computer, shortcut.
- [Plugins](plugins.md): switch tools and plugins on or off.

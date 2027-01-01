---
title: Desktop app
summary: "KT as an app of Windows, macOS and Linux: tray, notifications you can answer, a key that calls it, a small window that stays on top, windows of their own for sessions, and your files by drag and drop."
tags:
  - guides
  - desktop
  - install
---

# Desktop app

The app has the whole page of KT in a window of its own, and what only an app can do: creatures go on
working from the tray, a notification can be answered where it appears, one key brings KT to the front from
anywhere, and a small window that stays on top shows who is at work.

There are two ways to get the window. They show the same interface and share
`~/.kohakuterrarium` (settings, sessions, installed packages), so you can switch
between them. Everything on this page is in the installed app; what `kt app` has is in
[its own section](#kt-app-and-a-gems).

| | Installed app | `kt app` |
|---|---|---|
| Get it | `.msi` / `.exe` (Windows), `.dmg` (macOS), `.AppImage` / `.deb` / `.rpm` (Linux) from the release page, or a [package manager](package-managers.md) | `pip install "kohakuterrarium[desktop]"` |
| Window | Tauri (system webview) | pywebview |
| Python | bundled with the app | your interpreter |
| Updates | new releases install through the launcher's update flow, without reinstalling ([App update](app-update.md)) | `pip install -U` |
| Platforms | Windows, macOS on Apple silicon, Linux (x64, arm64) | Windows, macOS, Linux (best effort) |

On Windows KT is installed once: the `.exe` takes the place of an installed `.msi`, and the `.msi` that
of an installed `.exe`. Sessions, settings, the terminal commands and the version to go back to stay.

If the `.msi` is on a network drive, copy it to a disk of this computer first, or take the `.exe`: Windows installs
an `.msi` as administrator, who does not see your network drives.

## Where to set it

What only the desktop app has is set in its window, under Settings → **Desktop**:

| To do | Settings → **Desktop** |
|---|---|
| Keep it running when the window is closed, start it at login | **Keep running in the tray**, **Start at login**, **Start in the tray** |
| Bring it to the front with a key | **Summon shortcut** |
| Allow or deny a call from the notification (Windows) | **Answer approvals from notifications** |
| Keep the computer awake while creatures work | **Keep the computer awake** |
| Open a folder from Explorer (Windows) | **Open folders from Explorer** |
| See the desktop through the side bar (Windows 11) | **Window material** |
| Use `kt` in a terminal | **Terminal command** |
| Store API keys in the system keychain | **Keep API keys in the system keychain** |
| Update the window, look at the backend | **App updates**, **Backend process**, **Diagnostics** |

## What the installed app contains

An interpreter, the launcher, and one release of KohakuTerrarium. On first start it
unpacks that release into `~/.kohakuterrarium/runtime` and shows the progress in
the window. Later starts reuse it; updates swap in a newer release without
reinstalling the app. Tools that start Python (the `python` tool, MCP servers,
package installs) use the bundled interpreter. An `.AppImage` is only open while the
app runs, so there the interpreter is a copy in `~/.kohakuterrarium/runtime/image`.

## Updates

Two things update separately. The Python runtime (the release tree) updates through
the launcher without reinstalling. The desktop shell itself (the window, tray and
native features) updates from **Settings → Desktop → App
updates**: **Check for updates** looks for a newer shell published with the latest
stable release, and **Install and restart** downloads it, verifies its signature
against the key built into the app, installs it and restarts. Shell updates are
rare; most releases only change the runtime.

When the app itself has changed since the one you have, KohakuTerrarium says so on the first page and under
**Settings → Version and updates**, with a button that updates the app, or that opens the download page where
the app cannot do it. What else happens follows **Automatic updates**:

| Automatic updates | The desktop app itself |
|---|---|
| **Install on launch** | The newer app is fetched while you work, checked, and put in when you next open the app, before any session begins. It waits while another KohakuTerrarium runs from the app, such as the one that starts at login. |
| **Notify me on launch** | The line with the button |
| **Never look for one by itself** | Looked for only when you press **Check for updates** |

An app from before 3.0.0 shows the line unless it is to look for nothing by itself, and is updated by its button. An
app from winget or the Homebrew cask updates itself in the same way.

Every `.deb` and `.rpm` is updated as a whole by [apt or dnf](package-managers.md). The app then shows the
command instead of installing updates itself.

## Terminal command

The installed app can put `kt`, `kt-ui` and the other commands on your PATH. It is off by
default; see [Terminal commands](terminal-commands.md#installed-as-the-desktop-app).
The first-run card offers the same switch, so a fresh install can enable the
commands without hunting for the settings page.

## Tray and attention

The installed app puts an icon in the system tray (menu bar on macOS). The icon
shows an amber question mark while a creature stands still for you, a red dot when a turn
failed and a blue dot when a question is left open or work has finished; its tooltip says how
many, and the
taskbar entry (Windows) or Dock icon (macOS) carries the same indicator plus a
progress bar: moving while agents work, yellow when one waits for you, red after a
failure. Clicking the icon brings the window back and opens what waits for you: the
question when it is the only one, else the list of them.

The tray menu lists what waits for you, by session, then your other sessions (choose one
to open its tab), **New session**, **Open folder as session...** (the system folder
dialog), the backend's state and memory, **Restart backend** and **Export
diagnostics...**.

**Settings → Desktop → Keep running in the tray** (off by default) makes closing the
window hide it instead of quitting, so agents keep working. Quit from the tray menu.
While a [Gems](gems.md) lives in the app, the window is hidden even with this off.
**Start in the tray** (with start at login on) opens no window when the system starts
the app at login. **Keep the computer awake** stops sleep while agents work (never,
while agents work, or only on mains power). Settings are stored in
`shell-settings.json` in the app's config folder. A **Desktop** button beside
**Settings** in the left rail lists the current values and opens this section; a card on the first start
offers the most useful switches.

## Answer from the notification

On Windows, **Settings → Desktop → Answer approvals from notifications** (off until you turn it on) puts
the buttons for allowing and denying onto the notification of the system. A creature that waits for your
permission goes on without your opening the window. Which events notify you at all is in **Settings →
Notifications**.

## A small window that stays on top

**Show or hide the creatures window** in the tray menu, or **Running creatures: show or hide the
overlay** in the search (Ctrl+K), opens a small window above all other programs. It lists the running
sessions with their creatures, who is at work and how many tokens each has used. Click a session and the
main window comes to the front with it. Drag it where you want it. In a browser the same list
floats in the page. [Packages](ui-extensions.md#overlays) can bring such windows too.

## The backend and the runtime

**Settings → Desktop → Backend** shows whether the backend process is running, its
memory, uptime and restarts, and restarts it or opens its log. If it crashes the app
restarts it (up to three times in two minutes, keeping your windows); after that a
banner offers **Restart backend** and **Open logs**. The same actions are in the tray
and in the search (Ctrl+K).

**Runtime** names the active release and the one shipped with the app. **Repair
runtime** stops the backend, reinstalls the shipped release and starts it again; it is
also offered on the loading page when the app cannot start. **Export diagnostics**
saves one zip with versions, the log tail, the runtime pointer, settings and `kt
doctor` output for a bug report. Every file passes through a redaction that removes API
keys, tokens, cookies, passwords and credential-shaped strings before it is written.

## API keys in the system keychain

When the machine has a keychain (Windows Credential Manager, macOS Keychain, or a Linux
Secret Service), **Settings → Desktop → Keep API keys in the system keychain** moves your
provider keys out of `api_keys.yaml` into it. Each key is written and read back before the
file is emptied, so a failure leaves everything as it was; turning the switch off moves
the keys back. The installed app ships with the needed library; with pip, install
`kohakuterrarium[keychain]`. If the keychain later becomes unavailable the app falls back
to the key file and your environment variables instead of failing. `KT_SECRET_STORE`
(`file` or `keychain`) in the environment of KT decides the place itself; the switch is
then locked and names the variable.

## Session windows

Right-click a session tab and choose **Move to new window**, drag the tab out of the
window, right-click a session in the left rail and choose **Open in new window**, or run
**Session: pop out into its own window** from the search (Ctrl+K). The session
opens alone in a second window, handy for a second monitor; each session gets one
window, and doing it again raises it. The window shows the same live session as the
tab it came from. Close it (also with Ctrl+W), or drag it onto the tabs of the main window, and the session
is a tab there again. Session windows that are
open when you quit come back at the next start (**Reopen session windows**, on by
default).

## Deleting a saved session from the sidebar

In the desktop app, right-click a saved session's row under its project in the
left sidebar and choose **Delete**. A confirmation asks first. For 30 days it can be
[brought back](sessions.md#when-you-deleted-a-session).
Sessions that live on a remote worker node's project offer no menu there — delete
those from the History page on that node instead.

The WebView's own right-click menu (Back, Refresh, Save as, Print) never opens
in the app window; the native menu stays available on text fields and on
selected text so copy and paste keep working.

## Pictures

Right-click a picture in the chat, on the canvas, among the pearls, in a tool result or in
the picture viewer, or the shown screen of a creature, for **Copy image**, **Save image
as…** and **Open in a new window**. The window shows the picture alone; click it to
switch between its full size and the whole picture. While you use a creature's screen, a
right-click there goes to that screen. A picture of another website that does not let
KT read it opens in your browser and cannot be copied or saved here. In a browser and
on a phone, the menu of the browser is used.

<img class="when-light" src="../pictures/desktop-picture-light.webp#gh-light-mode-only" alt="The menu of a picture: copy, save, open in a new window" width="395">
<img class="when-dark" src="../pictures/desktop-picture-dark.webp#gh-dark-mode-only" alt="The menu of a picture: copy, save, open in a new window" width="395">

## Dragging generated images out

In the installed desktop app, drag a tool's session-artifact image from the chat
onto your desktop or another application to hand it the existing image file.
This works in the main window and popped-out session windows, including collapsed
tool previews, for the KT of this computer. With a KT elsewhere, and for other
images, dragging does what it does in a browser.

## Application menu (macOS)

On macOS the menu bar has the standard application, File, Edit, View, Window and Help
menus. Edit carries cut, copy, paste and select all (the page needs them for the keyboard
shortcuts to work), and the app-specific items — Settings (⌘,), New Session (⌘N), Search
(⌘K) and Pop Out Session — do what their names say. ⌘W closes the tab in front first, and the window
once only the Lab is left. Windows has no menu bar; the search
(Ctrl+K) finds the same actions.

## Opening files and folders

The installers register `.kohakutr` and `.kohakutr-v4` session files with the app. Opening one (double-click,
or `KohakuTerrarium <file>`) copies it into your saved sessions under a free name and
shows its history; if the app is already running, that window handles it. Passing a
folder (`KohakuTerrarium <folder>`) opens the new-session dialog with that folder as the
working directory. A file that is not a session is refused with a message.

From a terminal, `kt open <folder-or-session-file>` does the same. On Windows,
**Settings → Desktop → Open folders from Explorer** adds "Open with KohakuTerrarium" to
the right-click menu of folders (the NSIS uninstaller removes it), and sessions you open
appear under Recent in the taskbar jump list.

Folder pickers in the app use the operating system's dialog when you work on this
computer; with a remote host or a remote worker node they keep the in-page picker, since
the system dialog cannot show another machine's disks.

## Pasting files

In the Windows Tauri desktop app, copy files in Explorer and paste into the message
box to insert their full paths at the selected text or caret, one quoted path per
line. This works in the main window and popped-out session windows. Paths refer to
this computer; pasting them does not upload the files to a remote host.

Text is pasted as text, and a screenshot becomes an attachment. In a browser, in `kt app` and on
macOS and Linux, pasted files become attachments too.

## Summon shortcut

**Settings → Desktop → Summon shortcut** registers a system-wide key combination (off
until you set one). Pressing it from any app raises the window, even when it is hidden
in the tray, and puts the cursor in the message box (or opens the search when
no chat is showing). The shortcut needs at least one modifier key. If another app
already owns the combination, the setting says so and keeps the previous one.

## Dropping files

Drag files from your desktop onto a chat and their full paths are added to the message
box, one backtick-quoted path per line, ready for the agent to read. They replace the marked text or
go in at the caret. The chat highlights while the files are over it; in a split view they go to
the chat under the pointer. In a browser, dropped files become attachments.

## Links

Links to other sites open in your default browser, never inside the app window.
`kt://session/<name>` links open that saved session's history in the app,
`kt://live/<id>` shows a running session, `kt://new[?path=<folder>]` opens the
new-session dialog, and `kt://install/<name>` asks for confirmation (naming the
package) before installing that marketplace package. Anything else in a `kt://` link is
ignored.

On Windows 11 the title bar and window border take the page's colours.

## `kt app` and a Gems

`kt app` has no tray icon. While a [Gems](gems.md) lives in it, closing the window
leaves KT running without one, and the closing question says so. The next `kt app`
opens a window on the same KT, with the sessions as they are. After an update of KT it
ends the old one first and starts the new one.

Such a KT ends when its last Gems is gone and no session is working any more. To end it
yourself, use **Quit KT** in the settings of your Gems or in **Settings → Desktop**, or
run `kt app --quit`. Your other sessions keep working after the window closes too, and
a device paired with this KT reaches it as long as it runs. After a restart of the
computer, open KT once and your Gems wakes again.

## How the local server is protected

The window talks to a server on `127.0.0.1`. Each launch generates a one-time
token that only the app knows; the server exchanges it for a cookie that the
window alone holds, and refuses every request without it, including requests from
web pages in your browser. Requests whose `Host` or `Origin` is not the local
address are refused too. `kt serve` and `kt web` are unchanged.

When KT was started again behind a page that is still open, it does not know that page any more, and
an amber line over the page says so. In the window of the app, **Reload** in that line opens it anew. In
a browser, run `kt web`: the page goes on by itself then. Drafts and messages that were not sent yet stay.

Another program of yours, such as the [VS Code extension](vscode.md), gets in with a key
file in the KT folder that only your account may read. It signs a request for this one
server, which works once and within half a minute, and gets a pass that ends with the
server. A [host token or accounts](authentication.md) are asked for as before.

A KT that `kt app` left running without a window lets no window in with what it had
before. When you open a window again it makes a new one-time token for it, in a file of
the KT folder that only your account may read; the token is removed from there at once
and works once.

<a id="first-run-on-an-unsigned-build"></a>

## The first start

- **macOS:** the app is signed and checked by Apple (notarized). It opens like any other.
- **Windows:** the installers are not signed, so Edge and Windows ask before they open one. In Edge, at the
  download, press **⋯ → Keep**, then the arrow beside **Delete → Keep anyway**. In the window "Windows protected
  your PC", press **More info → Run anyway**.

Release assets list SHA-256 sums so you can verify the download.

## Uninstalling

Remove the app the way your system removes apps. On Windows its uninstaller also takes
away the terminal commands, the start at login, the releases the app unpacked and what KT
downloaded, such as Chromium, unless another KT on the computer uses them. On macOS and
Linux, run [`kt self-uninstall`](terminal-commands.md#remove-kt-and-come-back) first, which
does the same.

Close KT in your terminals before that. When one is still open, the Windows uninstaller names
it and waits. If you go on without closing it, the uninstaller of `setup.exe` ends it. With the
`.msi` Windows asks whether to close it; if you leave it open, Windows deletes the files it uses
later, at a sign-in or restart. An uninstall without windows, such as one by a script, closes
what is open.

Your sessions, settings, keys and packages stay in `~/.kohakuterrarium`, and on Windows also
what the window itself remembers, such as text you have not sent. The uninstaller of `setup.exe`
offers to delete the latter. Installed again, the app finds them. To remove them too, run
`kt self-uninstall --purge` before you remove the app, or delete that folder.

## `kt app` on Linux

`kt app` needs a webview backend: GTK with WebKit2GTK, or Qt. Without one it opens
the interface in your default browser instead, and `kt doctor` names the missing
system packages. The `kt` of the installed app opens that app instead.

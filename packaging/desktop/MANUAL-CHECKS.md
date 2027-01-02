# Manual checks for the desktop shell

Automated tests and the headless self-check cover the shell's logic and its wiring. The items below need a human at a real desktop; run them on a nightly installer before a release.

Each section names the milestone that added it and the surface to look at.

## A computer that never had it
Use a computer or a virtual machine without developer tools. A clean Windows matters: without the Visual C++ Redistributable, without git, and with the few root certificates it comes with.

Windows:
- Run the installer: SmartScreen shows "Windows protected your PC"; More info -> Run anyway; the installer needs no administrator.
- First start: the bar moves while the release is unpacked, the line below says that this happens once, and the page opens within about three minutes.
- Choose the demo without a key and finish its first lesson.
- Library -> install a package: it installs although there is no git.
- Give a session a PDF and ask what is in it: the creature reads it. In a terminal, `kt doctor` names no package that does not load.
- Close the window and open the app again: the session is there.
- Uninstall while the app runs and `kt` is open in a terminal: both end, the last window names the folder of the sessions, and the app folder, the `kt` commands and `%USERPROFILE%\.kohakuterrarium\runtime\versions` are gone; sessions and settings in `.kohakuterrarium` stay, and a new installation finds them.

macOS (Apple silicon):
- Download the `.dmg` with Safari, so that Gatekeeper checks it, open it and drag the app to Applications.
- A notarized build opens after one "downloaded from the internet" question. One without the signing secrets is blocked: System Settings -> Privacy & Security -> Open Anyway, once.
- Then as on Windows from "First start" on, the uninstaller left out: move the app to the Trash and delete `~/.kohakuterrarium/runtime/versions` by hand.
- Install a newer build over it: the session is there and nothing is asked twice.
- In a terminal: `codesign --verify --deep --strict /Applications/KohakuTerrarium.app` and `spctl -a -vv /Applications/KohakuTerrarium.app`, once after the install and once after a day of use. The first prints nothing both times.

`.github/workflows/mac-trial.yml` does install, update, start at login and removal on GitHub's Macs, started by hand; the first start with its question of Gatekeeper needs a person.

## Mac programs in the background
`scripts/mac_trial/programs.py` does what a script can on GitHub's Macs; a check that fails there has its reason in `report.json` and a picture beside it. It cannot tell how this feels, nor ask macOS for the two switches.
On a Mac somebody works at, with Settings -> Computer and browser -> Mac programs in the background:
- Set up: macOS asks, System Settings opens at Accessibility, the row names the app that stands in the list, and "Not allowed yet" turns to "Allowed" by itself within a few seconds. The same for Screen & System Audio Recording.
- Ask a creature to write a note in TextEdit while you type in another window with Zhuyin or Pinyin: your text has none of its letters, its text none of yours, and your input method is the same afterwards.
- Have a letter open in TextEdit and ask for a new one: a second TextEdit appears behind yours. Stop the session: yours stays, an unsaved one of the creature asks you.
- Ask it to change your open letter, and type in it meanwhile: it waits, and says so in the chat.
- Turn Stage Manager on, put a window on another Space, and cover VS Code or Slack completely: note what the creature still sees.
- Install a newer unsigned build: the row says "Not allowed yet"; removing the app from the list with − and pressing the button again brings it back.

## Native dialogs (M1)
- New session -> Browse...: the operating system's folder dialog opens, starts in the path typed in the field, and the chosen folder lands in the field.
- Cancelling the dialog leaves the field unchanged and shows no second picker.
- With a remote host selected, or a remote worker node, Browse... still shows the in-page picker.

## Tray and taskbar (M2)
- Start a long turn: the taskbar button shows a moving (indeterminate) bar; the tray tooltip says "1 running".
- Make a session ask you something: the bar turns yellow, the tray icon gets a red dot, the tooltip says "waiting for you".
- Cause a turn error: the bar turns red and the dot is amber while nothing is waiting; viewing the tab clears it.
- Right-click the tray icon: "Waiting for you" lists the waiting session first, "Sessions" lists the others, and choosing one opens its tab and raises the window.
- Tray "New session" opens the new-session dialog; "Open folder as session..." opens the OS folder dialog and then the dialog in that folder.

## Session windows (M3)
- Right-click a session tab -> "Move to new window": a window opens with that session and the tab closes in the main window.
- Right-click a session in the left rail -> "Open in new window": the window opens and the rail item stays.
- Drag a session tab out of the main window and release it over the desktop: a window opens under the pointer and the tab closes.
- Drop a tab on another tab: it reorders as before and no window opens.
- Close a session window: the session shows in the main window.
- Quit with a session window open, start again: the window comes back; close it first and it does not.

## Finding the desktop settings (M4)
- First start of a fresh install: a card "Set up the desktop app" appears bottom right with close-to-tray and start-at-login switches; "Done" removes it for good, "All desktop settings" opens Settings scrolled to the desktop section.
- Beside Settings at the bottom of the rail, a screen icon has a dot until the card was dismissed, and is a cup while the computer is kept awake; hovering lists the current values; clicking opens the desktop section.
- Settings -> Desktop app is grouped under Window, Startup, Shortcuts, Updates and Integration, and "Reopen session windows" is there.

## Backend control, repair and diagnostics (M5, M6)
- Settings -> Desktop app -> Backend shows running, memory, uptime and restarts; "Restart backend" shows a banner, then the window reloads on a fresh backend.
- End the backend's python process in Task Manager: a "Restarting the backend" banner appears and the window reloads by itself. Do it four times within two minutes: the fourth time a "backend stopped" banner with Restart backend and Open logs stays.
- Tray menu shows "Backend: running - N MB"; "Restart backend" and "Export diagnostics..." work from there.
- Settings -> Runtime shows the active and the shipped release; "Repair runtime" asks for a second click, then the window restarts on the shipped release. With a stale runtime (active older than shipped) the warning line is shown.
- Settings -> Diagnostics -> Export: a save dialog opens; the zip holds info.json, app.log, runtime/, shell-settings.json and doctor.txt, and a search for your API key in them finds nothing.
- Rename `~/.kohakuterrarium/runtime/versions/<active>` while the app is closed and start: the app unpacks its shipped release and comes up.
- Empty `~/.kohakuterrarium/runtime` while the app is closed, take the right to write there from your account and start: the loading page says so in the language of the system, with Restart, Repair, Export diagnostics and Open logs. Give the right back: Repair brings the app up.
- Search (Ctrl+K): "Desktop: settings / restart backend / export diagnostics / open backend log".

## Operating-system integration (M7)
- Settings -> Desktop app -> "Keep the computer awake": with "While creatures work" start a long turn and check `powercfg /requests` (Windows) lists the app under SYSTEM; it disappears about 20 seconds after the turn ends. "Never" holds nothing; on battery with "on mains power" it holds nothing.
- Double-click a `.kohakutr` and a `.kohakutr-v4` file, then right-click the taskbar icon: it appears under "Recent" in the jump list.
- Settings -> Explorer: turn "Open folders from Explorer" on; right-click a folder (Windows 11: "Show more options") -> "Open with KohakuTerrarium" opens the new-session dialog in it; turn it off and the entry is gone. After uninstalling with the NSIS installer the entry is gone too.
- In a terminal with the `kt` command installed: `kt open <folder>` raises the running app on that folder; `kt open file.txt` refuses.
- Open `kt://new?path=<folder>` and `kt://live/<scope>` from the Run dialog; `kt://install/<name>` shows a confirmation naming the package and installs nothing until "Install" is pressed; `kt://install/https%3A%2F%2Fx` does nothing.

## Window frame (M10)
- Windows 11: the title bar and window border take the colour at the top of the page (warm beige in light mode, dark brown in dark mode) and change when the theme is switched; the title text stays readable. On Windows 10 the frame stays the system one.

- Right-click a tab: the operating system's own menu opens (refresh, move to new window, the close commands, then extension actions); Close left/right/others are greyed when nothing applies; Escape closes it without doing anything. In a browser and on Linux the in-page menu appears, at the pointer.
- Ctrl+P (or "Desktop: print this conversation" in the search): the print preview shows the conversation without the tab strip, rail and message box, and long chats continue onto further pages.

- Right-click a session in the left rail: the operating system's menu opens (open or close chat, open or close inspector, open in new window, detach all tabs, end session, then extension actions); Detach is greyed while nothing is open for the session.
- Right-click a saved session's row under its project in the left rail: the menu offers Delete; confirming removes the session data (generated artifacts retained) and the row disappears at once without a manual refresh. On a remote node's project no menu opens. In a browser and on Linux the in-page menu appears.
- Right-click a picture in the chat, on the canvas and in the picture viewer: Copy image pastes into another application, Save image as… asks for a place and writes the file there, Open in a new window shows the picture alone; closing the app closes that window. The same with `kt app`.
- Right-click empty page areas and chat messages: the WebView's stock Back / Refresh / Save as / Print menu does not open; right-click a text field or selected text and the native menu with Copy / Paste still does.
- Settings -> Desktop app -> Window material (Windows 11 22H2 or later): choose Mica, restart the app: the left sidebar shows a faint translucent tint of the wallpaper, every other surface stays solid, and dark mode follows the theme. "Off" restores the solid sidebar after a restart. Before Windows 11 22H2 nothing changes.

## Notifications and the creatures window (M8, M10)
- Settings -> Desktop app -> "Answer approvals from notifications" (Windows only): turn it on, make a session ask to run a gated tool while the window is in the background: the toast shows the question and an "Allow once" and a "Deny" button but no "Always allow". Pressing a button answers the prompt without bringing the window forward; clicking the toast body opens the session on the prompt. With the switch off, or on macOS, the toast has no buttons.
- Search (Ctrl+K), "Running creatures: show or hide the overlay" (or the tray entry "Show or hide the creatures window"): a small always-on-top window lists running sessions with their creatures and token counts, working ones first; clicking a session raises the main window on it; hiding it closes the window. In a browser the same list floats inside the page.

## Back and Forward
- Right after the start press the side button of the mouse for Back, and Alt+Left: the page stays, and the loading page does not come. The same with a few pages open, after "Restart backend", and in a session window.

## Dragging inside the window
- Left rail, Projects view: drag a project above another and a session into another project. An insertion line follows the pointer, the cursor is not the "forbidden" one, and the new order survives a restart. Check this on Windows in the packaged app; a browser does not show whether the shell lets the drag through.

## Files (M7)
- Drag files and a folder from the file manager onto the message box: their paths appear at the caret, also for names with spaces or non-ASCII characters, and nothing is attached. Escape during the drag removes the drop hint.
- File tree of a session's workspace (local backend only): drag a file row out of the window onto the desktop or into another application: a copy of the file lands there with its name. Folders cannot be dragged, and with a remote host selected nothing drags.

## Updates (M9)
- With the runtime channel set to nightly (Settings -> Updates), "Check for updates" in Settings -> Desktop app finds a newer nightly shell when one exists and says "up to date" when the installed build is the newest nightly; on the stable channel it only ever offers stable releases. Needs two nightlies published after this change.

## Linux (x64 and arm64)
- Install the `.deb` (Ubuntu 22.04 or later) and the `.rpm` (Fedora) on a real desktop: the app starts from the launcher entry, opens a window, and a `.kohakutr` file and a `kt://` link open in it.
- Run the `.AppImage` directly: Settings -> Desktop app -> Check for updates offers the install button; on a `.deb` or `.rpm` install the same row offers "Open the releases page" instead.
- On a Wayland session (KDE) right-click a tab, a project, a running and a saved session in the left rail: KT's own menu opens at the pointer, stays inside the window at its edges, and a click beside it or Escape closes it. Shift+F10 and the menu key open it at the item that has the focus. The same on X11.
- On Wayland right-click a text field and marked text: the menu of the WebView opens at the pointer, and Copy and Paste work. Right-click a picture: Copy image, Save image as... and Open in a new window work.
- On Wayland drag a session tab out of the window: a window opens where the desktop puts it, and no text of the page is marked meanwhile. Quit with it open and start again: it comes back, and the main window has its size.
- Drag a file from the Workspace tree into Dolphin and into an editor, one with a space and a non-ASCII name too: the file arrives. The same on X11.
- On Wayland show the creatures window from the search: it can be dragged by its head; other windows can cover it. The settings of a desktop pet offer no switch for the desktop.
- On KDE right-click the tray icon: its menu opens at the icon, and "Show KohakuTerrarium" brings the window back.
- On a Wayland session the Shortcuts section of Settings -> Desktop app is absent; on X11 the summon shortcut works.
- Turn on close-to-tray on GNOME without the AppIndicator extension: the window closes with no icon to bring it back, so leave it off there.

## Settings (all shells)
- Settings -> Desktop: every toggle survives closing and reopening the app.

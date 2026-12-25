# computer/: a creature works at a screen

A creature sees a screen and works at it with mouse, keyboard and scripts. Where
that screen is, the user chooses: `computer.json` in the config folder holds the
chosen places, for every creature. Without a place no creature has the tools.

| Part | What it is |
| --- | --- |
| `places/protocol.py` | `Place` (state, set up, open, stop, remove) and `Screen` (picture, windows, words, perform) |
| `places/known.py` | the places of this version |
| `places/holds.py` | who has a place that exists once for the whole computer |
| `steps/` | reading, checking and doing a list of steps; conditions |
| `session/session.py` | one creature at one desk: `look`, `do`, stopping and starting over; a screen of [`screen/`](../screen/README.md) for the user |
| `desks.py` | the desks that are kept, whose they are now, and deleting those of a session |
| `linux/` | the Linux screen; `hand/` runs beside it, `system/` is the recipe of the desktop; the places are `docker/`, `wsl/` and `direct/` |
| `android/` | virtual phones; `sdk/` gets Google's programs, `phone/` starts, copies and reaches the phones, `hand/` has mouse and keyboard |
| `behind/` | what programs behind the user's own have in common on Windows and macOS: the place, the screen, the driver and its download, KohakuTerrarium's browser on the desk |
| `windows/` | programs of the user's Windows behind their own windows; `hand/` holds them |
| `macos/` | the same on a Mac; `permissions.py` has the two switches of macOS |
| `sound/` | what a desk plays: `takes.py` records beside a screen, `live.py` gives it to who hears it live, `mixing.py` makes one sound of several programs, `recording.py` reaches both from KohakuTerrarium |
| `shared/` | getting files, and talking to a program beside a screen |
| `settings.py`, `access.py` | the user's choice; how a tool finds the session |

The package imports only `errors` and `utils` (`scripts/dep_graph.py`). The
tools are in `builtins/tools/computer/`, the plugin that owns the sessions in
`builtins/plugins/computer/`, the stream to the panel in
`studio/node/attach/screen.py` and `api/ws/screen.py`. The settings are
`studio/node/computer.py` and `api/routes/identity/computer.py`; they belong to one
machine, and the route takes `node` for a connected one.

## A new place

Write a `Place` and a `Screen`, and add the place to `places/known.py`. Lists of
steps, waiting, checks, the live view and take-over need nothing further.
A place whose programs come under terms of someone else is also `Licensed`: the
settings show the text and set the place up only after the user has accepted it.
`Features.steps` names the kinds of steps the screen can do; `Features.shared`
marks a place that only one creature can use at a time.

A place that was set up before keeps working after an update of KohakuTerrarium. Its
state is then `READY` with a reason, and `set_up` brings it what is newer; the settings
show a button for that. A download that failed is tried again the same way.

## The Linux places

| Place | A desk is | Apart from the user's files | New programs |
| --- | --- | --- | --- |
| `linux.docker` | a container | yes; the project folder is `/work` | `sudo apt-get install`, in this desk |
| `linux.wsl` | a layer over one WSL distribution of our own | yes; the project folder is `/work` | the same |
| `linux.direct` | a virtual screen and a home folder | no | those of the computer |

`linux.wsl` never touches the user's distributions. `system/desk.sh` starts a desk with
its own mounts, processes and name, six device files, and without the rights to
mount, to make devices or to see other desks; `sudo` inside has no more than that.
The distribution mounts no Windows drive and starts no Windows program. Commands
run with an empty environment, because the one WSL gives names the user's own
desktop, where a program would then open its window. WSL is no wall against a
program that attacks the Linux kernel.

A desk in Docker or WSL has a sound output that nobody hears (PulseAudio with a null
sink, `/run/kt/sound`): without one, programs such as MuseScore do not play. A recording
of the source `default` has what is played; `listen` takes it from there. A desk of
`linux.direct` has such a server in its `run/` folder where `pulseaudio` is installed.
Elsewhere it is one more output of the sound server of the user, PulseAudio or PipeWire,
which goes with the desk; `run/output.json` says which of the two.

`linux.docker` makes new desks of the image of this version, or else of the newest one
there is; a desk keeps its image. `system/reader.sh` is the last stage of the image and
the last step in WSL, so the desktop is there when only the reader of words cannot be
fetched. Bringing the WSL distribution up to date ends its desks first, as they are layers
over what changes; their files stay. `system/packages.sh` may be cut off at any point, by a
lost network or the end of Windows: run again, it first finishes what `dpkg` had begun.
WSL gives each distribution a start menu entry, a folder there and a terminal profile;
`wsl/entries.py` deletes them, and `wsl.conf` keeps its programs out of the start menu.

`linux.direct` gives programs only a few variables of KohakuTerrarium's environment, so
that they see no keys. It cannot keep a desk from the network and refuses instead.
`set_up` fetches in fixed versions with their SHA-256, without root and without pip, into
`computer/desks/hand` of the config folder: python-xlib (`direct/xlib.py`), without which
the place does not work, unless this Python has it; then what reads words well,
onnxruntime for this Python and the two networks of `shared/reader.py`
(`shared/reader_package.py`, as for `windows.background`). Without that second part the
place works. A desk that is open uses it from the next start of its session. Until then,
and where there is no onnxruntime (another C library than glibc 2.28
or newer, a Python it is not made for), tesseract reads if it is installed. What needs a
system package is named with its command in the state of the place.

## The Android phones

A desk is a virtual phone in Google's emulator, without a window and without sound at the
user's speakers.

- **Programs.** `sdk/` uses the user's SDK when it is complete and never writes to it.
  Otherwise it fetches the emulator, `adb` and one Android system from Google into
  `computer/android/sdk` of the config folder, after the licence. KohakuTerrarium
  ships none of them.
- **Files.** Setting up starts one phone, prepares it and puts it to sleep
  (`computer/android/phones/kt-base.avd`). Every desk is a copy of it and wakes where
  it fell asleep. `clear` removes the phones and the fetched SDK, never the user's.
- **The user's phones stay out.** The ADB server is our own, on a free port, and takes
  no USB device. Every request names the serial. An emulator belongs to us only when its
  console names a phone in our folder. The emulator uses folders of ours in place of
  `~/.android`; only `~/.emulator_console_auth_token` it always writes in the home folder.
- **Mouse and keyboard** go through the server of scrcpy (Apache 2.0), which is fetched
  with a fixed checksum. Words come from `uiautomator`. Each recording of `listen` is a
  server of its own (`hand/sound.py`), which sends what the apps play as plain samples.
- **Pictures** for the creature come from `screencap`. The live view has the emulator's
  own picture stream (`android/live/`), a gRPC call on 127.0.0.1 with a token that the
  emulator writes down. It sends each change in the size the panel shows, and the next
  one only when the last was taken. Without it, pictures come from `screencap` too.
- **Falling asleep.** The screen is off while a phone is saved, and on again when it woke.
  One that is saved while something moves can wake up frozen for good.
- **Connections break.** The emulator drops the ADB connection of a running phone now and
  then, mostly in its first seconds. `PhoneScreen` connects again: reading is repeated,
  a step that was under way is reported as cut off and never repeated.
- **Network off** is a rule in the phone's own firewall, with `su` covered by an empty file
  so that nothing in the phone takes it away. It is set at every start.
- **Acceleration** is looked for before anything is fetched: Windows Hypervisor Platform,
  or `/dev/kvm`. Tried on Windows x64 only; Linux and macOS are written after Google's
  lists and not tried.

## Windows programs in the background

`windows.background` has one process for each desk, `windows/hand/`. It speaks the same
lines as the hand of a Linux screen. The screen is a part of the first monitor, and the
picture is put together from the windows of the desk alone.

- **Whose windows.** The hand is in a Windows job with everything it starts. A window
  belongs to the desk when its process is in the job, or when it is one of the user's
  that `computer_look` was asked for by title. The user's are never moved; they are drawn
  on the desk, smaller when they do not fit.
- **Beside the user.** `hand/user.py` tells typing and clicks from the time of the last
  input, the pointer, the mouse button and the front window, without hooks and without
  reading a key. Moving the mouse is not work, also not by less than a pixel. A step for
  the window the user works in is not done; `steps/beside.py` asks again until they have
  stopped for two seconds.
- **The end.** `hand/leaving.py` asks its own windows to close. One that stays open, as
  it asks about unsaved work, is let go of the job and its task bar button flashes; the
  other programs end with the hand. It runs also when KT itself ends.
- **Which is on top** for the creature is kept in `hand/desk.py`; on the monitor all of
  them lie behind the user's.
- **The live view** (`hand/view.py`) has each window drawn by Windows (`PrintWindow`) and
  compared: 30 times a second while it moves and the one on top after a step, four times a
  second when not, never when nobody watches. Windows may draw black or an old picture of
  a program that the graphics card draws, so the driver, which takes a tenth of a second,
  is asked for its own: before a window is first shown, after a step, and every five
  seconds, every two for the one on top. A window where the two differ is shown as the
  driver sees it, about nine times a second while it moves, and for five seconds up to a
  minute after that: each picture of the driver makes Windows draw a covered window once,
  so agreeing with it proves little. `view` is answered beside a step. On a computer where
  Windows cannot draw them at all, every picture is the driver's, and the panel says that
  it moves less smoothly.
- **The front.** `FrontGuard` looks 60 times a second and gives the front back when a
  program of the desk took it without an input of the user. Windows lets a process do
  that once; from then on the window itself is minimised, which passes the front on to
  the one behind it, and is opened again behind all others. That takes about 90 ms. A
  window of the user is never minimised, so a dialog the creature opens in one can keep
  the front.
- **The driver** is cua-driver (MIT) in one fixed version, fetched with its checksum. It
  is only told to work in the background, its telemetry and update check are off, and its
  settings are never saved, as they lie in the home folder.
- **Opening.** `hand/opening/` finds what an `open` step names as the Start menu would:
  registered programs, the path, shortcuts, programs of the Store, files and addresses.
- **The entrance.** A program that is a browser underneath (`has_entrance`) is started
  with `--remote-debugging-pipe`: a pair of pipes, and no port that other programs could
  use. `hand/entrance/` sends clicks, keys, text and the wheel to the page of its window;
  dialogs of Windows and what lies beside the page go through the driver. The words of
  the page come from the page and take the place of those read from the picture.
  Such a program ends itself, with everything unsaved, when the other side of its
  entrance closes. It therefore gets a copy of that side too and goes on without KT.
  The pipe has room for 16 MB, as a full one would keep it from ending later. One that
  already runs takes over the new start, without an entrance, and is driven like any
  other program.
- **Websites.** Chrome and Edge keep their entrance shut on the user's own profile. A
  website, a page on disk or a browser that an `open` step names therefore opens in a
  window of KohakuTerrarium's own browser (`behind/browser.py`, `browser/kept/`), which
  the desk shows and drives like any other window. The `Desk` brings what opens it, so
  nothing here imports the browser. With switches in `arguments`, without a part in that
  browser, or while it cannot open, the user's browser opens, and the creature is told.
- **What the driver leaves out.** `hand/own/` posts keys, text and clicks to the part of
  a window that listens, with Ctrl, Shift and Alt set only for its thread; scrolls pages
  through UI Automation; and draws menus the driver gives no picture of. The pointer, the
  front and the keyboard of the user are not used.
- **A borrowed pointer.** Programs written with Tk hear no posted click; the driver makes
  one with the pointer there. `hand/own/pointer.py` puts it back where the user had it,
  unless they moved it on, and what Windows tells meanwhile does not count as the user.
  The buttons of Tk (`hand/tk.py`) and its drags hear not even that: the step fails, and
  the creature is told to use keys.
- **Giving the front back.** A window that Windows only takes the front from by minimising
  it is shown again at once. Until then the desk has it as it lay before, and the next
  step waits for it.
- **Keys and text** go through `hand/own/keyboard.py` first, as the driver calls keys sent
  that never arrived. A character that has a key is posted as that key, as MuseScore and
  games take nothing else; an input method leaves posted keys alone. Before a key that
  needs Shift, and between keys and characters without one, it waits until the program
  took what came before. A program that reads the keyboard itself (raw input), such as
  Blender, gets no keys here.
- **Programs made with Qt** (`hand/qt.py` knows them by the class of a window) are clicked
  by `hand/own/mouse.py` and not by the driver, which asks them what lies at a point and
  can wait in vain. A click first makes the window the one its program works in, as
  Windows does for the user; without that MuseScore gives its keys to nobody. Qt also
  hears of the user's pointer where it lies over the window, so the two presses of a
  double click go out together, and after a click it is told of that place again. Its
  menus and some dialogs name no owner: a menu belongs to the window its program works in,
  a dialog to the one that takes nothing meanwhile. A dialog that comes to the front is
  sent back only after 0.4 seconds, as minimising one that still opens can end the
  program; it comes to the front only when the user has pressed nothing for a while.
- **Without an effect.** `screen/effect.py` compares the window before and after `type`
  and `key`, here, on a Linux desktop and on a phone; when nothing changed within 1.5
  seconds the creature gets a sentence, and the list goes on. A caret alone is an effect
  only of a key that moves it. A phone is compared at half its size in a picture stream of
  its own (`android/live/effect.py`), which takes 0.2 seconds a step. On Linux
  `linux/hand/method.py` switches fcitx or ibus to plain letters while keys are pressed. A
  phone is asked before `type` whether a text field listens; one that was just tapped gets
  the same time for it. Without a field the creature is told whether the app showed
  anything of the keys, as a game does.
- **Words** are read from the picture of the desk by `shared/reader.py`, in the hand.
  Setting up fetches onnxruntime (MIT) for this Python and the two PP-OCRv6 networks
  (Apache 2.0) with fixed checksums; numpy comes with KohakuTerrarium. When they cannot
  be fetched, or there is no onnxruntime for this Python, the place works without words.
  A hand that already runs has them from its next start. Reading also needs Microsoft's
  Visual C++ runtime (`windows/runtime.py`): KT looks for it and links to the installer.
  `hand/words.py` loads the libraries before the hand listens: on Windows, loading them
  while a thread waits for the input never ends. What the hand has on `PYTHONPATH` is not
  passed on to the programs of the creature.
- **Honest results.** An action the driver refused is told with what to use instead. One
  it lost, such as a click that opens a dialog, counts as done when the windows or the
  picture changed; otherwise the creature is told that nobody knows.
- **Buttons of dialogs.** A message box or file dialog of Windows that is not in front
  ignores a click on its buttons, while the driver calls it sent. A plain click on a push
  button there is therefore told to the dialog itself (`WM_COMMAND`), as the dialog
  hears it from its own button. Everything else in a dialog goes through the driver.
- **Tried** on Windows 11 with the classic Notepad as the creature's program, Krita as
  the user's and a game in front: clicks, typing and drags reach both while the pointer,
  the clipboard and the time of the last input stay as they are, and a step waits while
  the user draws. A text typed without a pause arrives whole while two programs open.

## Mac programs in the background

`macos.background` is made like `windows.background`: one process for each desk,
`macos/hand/`, the same lines, the same driver. `hand/system/` holds every call into macOS
(ctypes) and loads only there; the rest is tested with a Mac made of plain values
(`tests/helpers/computer/fake_mac.py`).

- **Permissions.** macOS counts Accessibility and Screen Recording for the app that answers
  for a process: KohakuTerrarium.app, or the terminal `kt` was started in. A running
  process is not told of a change, so `hand/asking.py` runs anew for each question. Without
  both the place is `CAN_SET_UP` with `permissions_missing`; its `controls` lead to the two
  pages of System Settings. An app without a signature loses both at every update while the
  switch stays on.
- **Whose windows.** On a Mac one program has windows of the user and of the creature, so
  the desk owns windows and not programs (`hand/owners.py`): those of programs it started,
  and in a program that ran before only those that came with a step. The programs of a
  script are told by their session (`getsid`), as they lose their parent.
- **Opening** starts a program that the user has open a second time. Browsers, Finder,
  System Settings, App Store, Mail and Messages exist once and get a window more.
- **Quitting.** Cmd+Q, Cmd+H and the like act on a whole program. Where one has a window of
  the user they are not sent, and the creature is told to close its own window.
- **Typing.** Text goes to the text field through Accessibility or as characters to the one
  process. Keys need a plain layout: `hand/writing.py` turns one on when they are sent, not
  while the user types, and the user's input method comes back after that.
- **Pictures.** The driver takes each window by itself, also a covered one. macOS tells
  nobody that a window changed, so the live view asks: ten times a second while something
  moves, twice for the top one, every two seconds for the others.
- **The menu bar** belongs to the program in front and is not on the desk; a `menu` step
  chooses from it by name through Accessibility.
- **Signs as keys.** The driver knows letters, digits and the signs a key writes alone.
  `system/letters.py` reads the layout in use, and `keys.py` finds the keys for `*` or `?`.
- **Open and Save panels** are drawn by another program of macOS, which misses clicks and
  some keys sent to the one they belong to. `system/panels.py` presses their buttons and
  chooses their files through Accessibility; a name is written as keys, or into the field
  when those do not arrive, and is read back.
- **Sheets**, the dialogs that hang on a window, macOS gives as a picture together with
  that window, made small. `system/pictures.py` takes the sheet alone; where that is empty,
  `sheets.py` cuts it out.
- **The end** closes each window by its own button, where a document that was never saved
  asks. TextEdit closes such a one without a question when it quits as a whole.
- **Refused by the driver:** clicks in Tk, which asks the real pointer where it is, and the
  right mouse button where macOS would show its menu in front of the user.
- **Words** need the onnxruntime wheel for Apple silicon and macOS 14.
- **Tried** with `scripts/mac_trial/` on GitHub's Macs with macOS 15.8, Apple silicon and
  Intel, and macOS 26.7: opening beside the user, typing with Pinyin on, menus, the wheel,
  drags, clicks at an exact point of a page, signs in Calculator, saving under a name, the
  live view, the question about unsaved work, ktui, and on Apple silicon words. Not seen
  yet: choosing a file in an Open panel, a sheet taken alone, sound, and on macOS 26 that
  it waits for the user. No person has used it.

## The program beside a Linux screen

`linux/hand/` is copied into the desktop and started there with
`python3 -m kohakuterrarium.computer.linux.hand`. It reads one JSON request per
line and answers with one line. It imports only the standard library, Pillow and
python-xlib, because nothing else of KohakuTerrarium is in the desktop.

## Rules

- A list is checked as a whole before its first step.
- A `run` that is stopped or runs out of time ends with what works for it, and what it
  opened stays: on Linux a program with a window or detached with `setsid` or in a sandbox
  such as flatpak's, with all it started and what reads its output (`linux/hand/ending.py`); on Windows a program with
  a window or outside the console of the script, as with `Start-Process`
  with the launcher of the Python it runs in (`windows/hand/programs/scripts.py`); on a phone every app. On Linux the keys and buttons that
  are still pressed are let go, also those the script pressed.
- A `run` has ten minutes when no `timeout` is given (`SCRIPT_S` in `steps/run.py`); the
  hands have no time of their own. A script on Linux or Windows that waits for nothing but
  a program with a window goes on beside the list after some seconds.
- `open` on Linux (`linux/hand/opening.py`) finds a file, an address, a program on the
  path or one the menu names, starts it apart from the hand and waits for a window with a
  title. A program that ends with an error is a failed step, with what it said.
- After a list the hand waits until the picture is still, 1.5 s at most; not after a last
  step that has just watched the screen (`WATCHES`).
- `listen` begins at once and goes on beside the steps after it. The list waits for it at
  its end, and gives what there is by then when it ends early. Each place has one source of
  sound (`Source` in `sound/takes.py`), beside its screen: on Linux the monitor of the
  desk's output (`linux/hand/sound.py`), in the second seat the output of its Windows
  session, in the background of Windows the processes the desk owns, each heard once and
  mixed (`windows/sound/programs.py`), never the output the user hears. An app of the
  Microsoft Store is started by Windows itself and counts from its first window on
  (`windows/hand/playing.py`). On a Mac each program that is heard has a tap of Core Audio
  (`macos/hand/system/sound.py`), which macOS gives from 14.2 on and after asking the user;
  helpers count for the program in whose name they work (`macos/hand/playing.py`). On both,
  a program in which the user has a window is not heard.
- The user hears a desk live from the same sources: `hear` is answered beside the step that
  runs, half a second is kept, and a listener that asks no more for ten seconds is gone.
- `Features.deaf` says as a code why a place has no sound: `linux.direct` without a sound
  server or without `parec` (`linux/direct/sound.py`), a Mac older than 14.2.
- A creature gets a whole picture, and then only what differs from the last whole one: a
  sentence, or the part, as long as that is less than a sixth of the screen
  (`builtins/tools/computer/pictures.py`). A new turn, a compaction and a
  `computer_look` without a region start with a whole picture; a sub-agent and an agent
  outside always get whole ones. Every picture is sent again with each later request, so
  one has 200 KB at most, and old ones leave the request, thirty at a time
  (`core/conversation/old_pictures.py`); the last five looks and the newest whole
  picture stay, and the saved session has them all.
- A Linux desk may use every processor and gives way: a container has an eighth of the
  usual share, the others run with `nice`. This counts among the programs of one Linux;
  Windows does not see it inside its virtual machine.
- A list ends at a failed step, wait or check, at an unexpected window, and when
  the user takes over. Lists written in the same answer after it are not done.
- A click on a text is resolved to a point in `steps/reading.py`, so a screen gets
  a click with `x` and `y`. It is done only where the words were read exactly, in
  one place or in the one `nth` names. `Words.parts` lets a word inside a longer
  line be found.
- A repeat always ends: after 100 rounds when `times` is not given.
- The first point of a list is compared with the creature's last picture; the
  list is refused only where the screen changed there.
- The user's take-over ends by itself: offered after three minutes without
  input, done after five, and ten seconds after the panel is gone.
- A desktop keeps its files and programs until it is reset. The one of a session
  that is not saved is removed with its creature.

## The second Windows seat

`windows.seat` is a child session of Windows: a second sign-in of the same user, shown by a
connection of Remote Desktop from this computer to itself. It belongs to the user, not to a
desk, and outlives sessions and KohakuTerrarium.

- **The holder** (`windows/seat/holder/holder.ps1`) owns that connection in a window beyond
  every monitor. First Windows tries by itself: it keeps the password of the user's own
  sign-in for this, if seats were allowed by then. When that is refused, or the seat still
  shows its lock screen after 20 seconds, the window comes to the front and Windows asks
  for the password in its own dialog, once; the script only names the user. The question
  gets the keyboard, as only a press of the user on "Open the seat" leads to it; where
  Windows refuses that, the page says to click into the field first. A standard user
  outside the group Remote Desktop Users never gets back into a seat that is signed in. The
  holder is a process of its own, as each new connection may cost a password, and is found
  again by its number and start time. `sound.txt` tells it whether the seat is heard, and
  `holder.log` holds what it says. It ends when the connection does.
- **The hand** (`windows/seat/hand/`) is started by the Explorer of the seat, which
  `start.ps1` asks through COM, so there is no task and no entry in the registry. It gets
  only the variables of `windows/environment.py`. It has no job: programs outlive it.
- **The line** is a named pipe that only this user may open and that the network cannot
  reach. KohakuTerrarium checks that its server runs in the seat. Each screen has a line and
  a hand of its own; a second KohakuTerrarium is refused while the first has one. A hand of
  other code than this KohakuTerrarium's is asked to quit and started anew.
- **In front.** Windows keeps programs started by a hidden one behind the others. The hand
  turns that off for its session, in memory.
- **Graphics cards.** `hand/cards.py` adds up, from the counters of Windows, how long each
  program with a window drew on each card, and names those on another than the one with the
  most memory. The creature gets the two ways to choose the card in `screen.note`.
- **Typing.** `hand/fields.py` asks UI Automation whether a field for text has the keyboard:
  it gets characters. Any other program gets keys by their place, as Blender and MuseScore
  read nothing else. `hand/letters.py` gives the window the keyboard of a language without
  an input method meanwhile, if the user has one. If not, and the input method composes,
  it is closed meanwhile and characters are sent, which Blender's console ignores; an open
  Japanese one would compose characters as well. What changed nothing on the screen
  is told, for `type` and for `key`.
- **Not reached** are the questions of Windows for an administrator, which show on a desktop
  no program may touch.

### Repairing the seat

- **Its files** lie in `computer/seat/` of the KT folder: `holder.json` (number and start time
  of the holder), `holder.log` (`asks`, `connected`, `signed in`, `locked`, `ended <reason>`
  with the words of Windows), `sound.txt`, `start.json` (what the hand is started with) and `fault.txt` (the
  error of a hand that did not start; its last line is in the message of the creature).
- **Ending the holder** leaves the programs of the seat running, but Windows draws nothing
  for them until a new one is connected. Ending the hand costs nothing: the
  next use starts one. Changing any `.py` below `computer/` has the hand started anew.
- **Without a seat**: `tests/unit/computer/windows/seat/`, and `holder.ps1 -Check` with the
  other parameters, which builds the window of the holder and connects nothing.
- **With a seat**, hold the user's pointer, front window and clipboard against their last
  input the whole time, and look at what is under a point before clicking on it.
- **Pictures** of the live view come from comparing the screen. Windows itself brings a 3D
  program in the seat to 26 to 32 new pictures a second, mostly 31 to 32, also with every
  processor of the computer busy. How many of them reach the panel is not measured.
- **Not tried on a real seat**: the question for an administrator, the sound switch of the
  holder, switching seats off, a lock, sleep, monitors that come and go, and
  more than a few minutes of work with this hand.

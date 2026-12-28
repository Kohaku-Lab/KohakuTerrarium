---
title: Computer use
summary: Let creatures work at a screen of their own with mouse and keyboard. Choose a place, watch the screen, take over, and delete the desktops that are kept.
tags:
  - guides
  - computer-use
  - plugins
  - tools
---

# Computer use

Give a creature a screen, a mouse and a keyboard of its own, and it works in any program that has windows: draw,
model in 3D, mix sound, play, fill in a form, or try the application it is building. You go on working
at your own screen meanwhile, watch it live beside the chat, and take over whenever you want.

<img class="when-light" src="../pictures/screens-chat-light.webp#gh-light-mode-only" alt="A creature works in a 3D program on its own desktop; the picture of the screen stands in the conversation" width="396">
<img class="when-dark" src="../pictures/screens-chat-dark.webp#gh-dark-mode-only" alt="A creature works in a 3D program on its own desktop; the picture of the screen stands in the conversation" width="396">

One call of a creature holds a whole list of steps, so it does a stretch of work at once and looks at the
result: click (also on a word it reads), drag, type, use menus, repeat, wait until a text or a file is there, run a
script, record the sound.

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Choose where creatures work | Settings → **Computer and browser** | | |
| Internet and project folder of new desktops | Settings → **Computer and browser** → **New desktops** | | |
| Switch it on or off for a running creature | The session's **Settings** → **Tools & Plugins** → **Plugins** → **Computer and browser** → **Its own computer** | `/plugin` → **Computer and browser** | |
| Give one creature its own place | **Studio** → the creature → **Plugins** | | `computer` under `plugins:` in its config |
| Watch the screen, work at it | **Screen** at the bottom right of the chat, or the screen button on a card | | |
| See the desktops that are kept | Settings → **Computer and browser** | `/computer list` | |
| Delete a desktop | Settings → **Computer and browser** | `/computer delete <id>` | |
| Start a creature's desktop over | `/computer reset` in the chat | `/computer reset` | |

## Choose a place

Open **Settings > Computer and browser** and turn a place on. That is all: every creature
then has the tools `computer_look` and `computer_do`. With no place on, no
creature has them.

| Place | What it is | Needs |
| --- | --- | --- |
| Windows programs in the background | programs of your Windows, in windows behind yours; recommended on Windows | Windows; about 0.2 GB |
| Mac programs in the background (experimental) | programs of your Mac, in windows behind yours | macOS 13 or newer, and two switches in System Settings; about 0.25 GB |
| Linux desktop in Docker | a container for each creature | Docker; about 2 GB |
| Linux desktop in WSL | the same in one small WSL system that belongs to KohakuTerrarium | Windows with WSL; about 3 GB |
| Android phone | a phone for each creature in Google's emulator, without a window | a processor with virtualization; about 7 GB, and 3 to 4 GB for each phone |
| Second Windows seat (experimental) | a second desktop of your Windows, with its own mouse and keyboard | Windows Pro, Enterprise or Education; an administrator once, and your password |
| Second screen on this Linux | an invisible screen with the programs of this computer | Linux, and the packages the page names |

<img class="when-light" src="../pictures/screens-places-light.webp#gh-light-mode-only" alt="Settings, Computer and browser: the places where creatures work, each with a button or a switch" width="486">
<img class="when-dark" src="../pictures/screens-places-dark.webp#gh-dark-mode-only" alt="Settings, Computer and browser: the places where creatures work, each with a button or a switch" width="486">

A button on the page sets up each of them. On the Linux desktops the creature
can install programs with `sudo apt-get install`, and it reaches none of your
files except the working folder of its session, at `/work`. Turn **Project
folder** off to keep that apart too, and **Internet** off for desktops without a
network. Both count for desktops made afterwards. Programs there can play sound: the
creature hears it, and so do you once you [switch it on](#sound-and-video).

With several places on, a creature works in the one you turned on first unless it, or you in
the chat, names another. The set-up of WSL asks for an administrator, and Windows may have
to restart once.

A place that is set up keeps working after an update of KohakuTerrarium. When something
newer can be had for it, such as better reading of words, its row says so and has a
button **Set up again**. The same button tries a download again that did not work. Your
desktops stay; a Docker desktop that exists already keeps what it has, new ones get the
newer parts. In WSL the desktops that run end first, and their files stay. A creature
that is working in Windows programs at that moment reads words once its session
was stopped and started again.

The WSL system lies in `computer/wsl` of KohakuTerrarium's own folder, so on the drive
of your user folder unless `KT_CONFIG_DIR` names another. A set-up that was cut off, by a
lost network or a restart, goes on with the same button. Its disk grows and does
not shrink: what a deleted desktop leaves is used by the next ones. **Delete everything**
takes the whole system away again.

On a desktop or phone of its own the creature may do everything, `sudo` on Linux included.
Only what holds up the place itself stays closed: it is not root on the phone, and a
Docker or WSL desktop cannot mount drives or create devices.

Where the [sandbox](../reference/builtin-plugins.md#sandbox) is on, its rules hold for
desktops too: the network, what the project folder shows and whether it can be written, and
the `run` and `open` steps. A desktop starts again when these rules change. What clicks and keys
do inside a program, no rule holds.

### Android phones

An installed Android SDK is used if it has the emulator, `adb` and the Android 16
system image; it is not changed. Otherwise the button first shows Google's licence, and
the programs are downloaded after you accept it.

- **Speed:** the emulator needs the virtualization of the processor. On Windows that is
  the feature *Windows Hypervisor Platform*, which works beside Hyper-V, WSL and Docker;
  on Linux it is `/dev/kvm`. The page says what is missing.
- **Without an effect:** when nothing on the phone has changed after it typed or pressed a
  key, the creature is told so, as on a desktop.
- **Your own phone** is not used, also when it is connected to the computer. The phones
  have an ADB server of their own.
- **Files:** the project folder is not in the phone. A creature that has a terminal gets
  the `adb` command for its phone, to install an app or copy files.
- **Network:** with **Internet** off a phone reaches nothing. With it on, it also reaches
  the services of this computer and the devices of your network, as a container does.
- **Memory:** a running phone takes 1.5 to 3 GB.

### Windows programs in the background

The creature opens programs of your Windows. Their windows open behind yours, and
KohakuTerrarium sends them clicks and keys directly, partly through
[cua-driver](https://github.com/trycua/cua). Your mouse, your keyboard and the window you
are in stay yours.

| Works | Does not work |
| --- | --- |
| Clicks, straight drags, typing, keys and shortcuts of a program | Shortcuts of Windows itself, such as Win+R |
| Menus, dialogs, buttons, tool bars | Curved drags in one stroke |
| The mouse wheel in most programs | Keys in some apps from the Store, such as Calculator |
| Reading words in Latin, Chinese and Japanese letters | Reading Korean and Russian |

How far it goes depends on the program:

| Program | What works |
| --- | --- |
| Notepad, Notepad++, LibreOffice Writer | clicks, typing, shortcuts, wheel, menus |
| VS Code, Obsidian | the same, also when they were already running |
| Chrome, Edge | the same, and page dialogs in KohakuTerrarium's own browser |
| Paint | clicks, drawing, shortcuts, wheel, menus |
| File Explorer | clicks, shortcuts, renaming |
| Windows Terminal | typing, Enter, arrow keys, Ctrl+C |
| Calculator | its buttons; no keys |
| MuseScore | clicks, notes by their letters, text, menus, dialogs |
| Blender | clicks and menus; no keys, as it hears only the real keyboard |

**Websites** open in KohakuTerrarium's own browser when the creature has the
[browser](browser.md). You sign in there yourself under **Logins to websites** in
**Settings > Computer and browser**, with **Sign in here** or **Sign in in a window**. When the creature has no browser, or KohakuTerrarium's
own cannot open, your browser opens instead, with your logins; so does it when you ask for
a window you have open. Pages the creature reads with its browser tools stay hidden
meanwhile. A login in one counts in the other within seconds, unless a website keeps it
elsewhere than in its cookies.

If VS Code or Obsidian is already running, a file the creature opens lands there. When the
session stops, VS Code closes and shows unsaved text again at its next start. When
KohakuTerrarium is cut off in the middle of its work, the program goes on with everything
in it.

Reading words needs Microsoft's Visual C++ runtime, which most computers have. Where it is
missing, the row in the settings links to Microsoft's installer; all else works without it.

When something does not get through, the creature is told so and what to use instead. It is
also told when nothing was seen to change within 1.5 seconds after it typed or pressed a
key. An input method that is on, such as Bopomofo, does not get in the way of what it types.

- **Its own programs first.** It works in the programs it opened. It also sees which
  windows you have open, and when you ask for one, as in "change this picture in my
  Krita", it uses that one. Your window stays where it is.
- **It waits for you.** While you type or click in the window it works in, it waits, and
  goes on two seconds after you have stopped. The chat says so.
- **Your files.** Programs there reach your files and your network, as in a terminal.
- **At the end.** When the session stops, its own programs close, never a window of
  yours. One with unsaved work stays open and asks you whether to save.
- **Your windows.** You see its windows on the task bar and can use them yourself.

### Mac programs in the background

Experimental. The creature opens programs of your Mac. Their windows open behind yours, and
KohakuTerrarium sends them clicks and keys directly, through
[cua-driver](https://github.com/trycua/cua). Your mouse, your keyboard and the window you
are in stay yours.

**Two switches in macOS.** macOS lets a program see and use other programs only when you
allow it. **Set up** gets the driver, about 250 MB, and then opens **System Settings >
Privacy & Security**. Switch on the app that KohakuTerrarium runs in under both:

- **Accessibility**, for clicks, keys and menus;
- **Screen & System Audio Recording**, for pictures of the windows. Older versions of macOS
  call it Screen Recording.

The row in the settings names the app: KohakuTerrarium for the installed app, your terminal
program when you started `kt` there. It shows which switch is still off, with a button that
leads to it, and notices by itself when you have turned it. Until both are on, the creature
is told that only you can change this.

After an update of an app without a signature of Apple's, macOS keeps the switch on but no
longer counts it. Take the app out of the list with **−** and press the button in the
settings again.

| Works | Does not work |
| --- | --- |
| Clicks, straight drags, typing, shortcuts of a program such as Cmd+S | Shortcuts of macOS itself, such as Cmd+Space or Cmd+Tab |
| Menus of the menu bar, by their name | Menus of the right mouse button, which would come up in front of you; clicks while a key such as Cmd is held |
| The mouse wheel; Open and Save dialogs, where a click chooses a file | Curved drags in one stroke |
| Signs such as `*` and `?` as keys, for example in Calculator | Clicks in programs made with Tk, such as IDLE: they ask your own mouse where it is |
| Text in every language, also while an input method such as Pinyin or Zhuyin is on | Programs that hear only the real keyboard, such as some games |
| Reading words in Latin, Chinese and Japanese letters, on Apple silicon with macOS 14 or newer | Reading words on Macs with an Intel processor |

- **Its own programs first.** When you ask for a window you have open, it uses that one, and
  the window stays where it is.
- **A program you have open** is started a second time for the creature, so your windows
  and its windows stay apart. Finder, Mail, Messages, browsers and some others exist only
  once; there it opens a window beside yours.
- **It waits for you.** While you type or click in the window it works in, it waits, and
  goes on two seconds after you have stopped.
- **It never quits a program that holds a window of yours**, also not with Cmd+Q. It closes
  its own window instead.
- **At the end.** When the session stops, its own windows and programs close. One with
  unsaved work stays open and asks you.
- **Your files.** Programs there reach your files and your network, as in a terminal.
- **The live picture** moves less smoothly than on the other places.

### The second Windows seat

Experimental. A second desktop of your Windows, with a mouse, a keyboard and a front window
of its own. Everything works there that works on a desktop: shortcuts, drags, menus, and
programs that draw their whole window themselves, such as 3D, drawing and games. You do not
see it on your monitors; you watch it, and work in it yourself, under **Screen** beside the
chat.

**Open the seat** in **Settings > Computer and browser** opens it: Windows asks for an administrator
the first time, then for your Windows password, not the PIN, unless it still has it from your
own sign-in. You can type at once: its question has the keyboard. KohakuTerrarium never sees the password. Only you
can open the seat.

Know this before you open it:

- **It is not isolated from you.** It runs under your Windows account, so creatures reach
  your files, your programs and the websites you are signed in to there.
- **Windows Home does not have it.**
- **One seat per computer.** One creature at a time uses it, and one KohakuTerrarium.
- **No restart or shutdown while it is open.** Sign the seat out first.
- **The password again**, perhaps, after each restart of the computer and after sleep.
- **An account that is no administrator** gets back into a seat that lost its connection only
  as a member of the group Remote Desktop Users. Otherwise sign the seat out and open it anew.
- **Programs that start with Windows** start there once more and need memory.
- **Questions of Windows for an administrator** cannot be answered there.

Fields for text get what the creature types as text. Programs that do not say they have
one, such as games and Blender, get the keys of the keyboard, and an input method makes way
meanwhile. With Chinese, Japanese or Korean as the only keyboards of your Windows the input
method cannot make way: the text then goes as text, or, with the input method on plain
letters, with keys, and the creature is told that capitals and signs may be wrong. Add an
English keyboard in the language settings of Windows to avoid it. Characters without a key,
such as Chinese, always go as text, which some of these programs, such as Blender, ignore.
When the window does not change, the creature is told so, and can paste from the clipboard
instead.

What is opened there stays open when the session or KohakuTerrarium ends, and `/computer
reset` leaves the seat as it is. On its row in the settings:

- **Hear the seat** switches its sound at your speakers. Programs there go on playing.
- **Sign the seat out** ends it with all of its programs. What is not saved is lost.
- **Switch off** also turns the feature of Windows off, which needs the administrator again.

With several graphics cards Windows may let a program in the seat draw on a slower one. The
settings and the panel beside the chat then name the program and both cards, and the
creature is told how to start it on the faster one.

The second screen on Linux is not apart: programs there reach your files, as in a
terminal, and it cannot be kept from the network. It works after
**Set up**, which gets what moves its mouse, types and reads words, about 110 MB, without
administrator rights. If a program of the system is missing, the page first shows the
command that installs it. On Alpine Linux and other systems without glibc 2.28 or newer,
words are read by the package `tesseract-ocr`, which you install yourself; it reads less
well.

In a setup with several machines the page has a choice of the machine; each has
places of its own.

### Sound and video

A creature hears what plays on its desktop for as long as it wants to: it starts a recording, presses
play, and gets the sound with the answer. A model that hears gets the sound itself, any other its length,
its loudness and a spectrogram: a picture of which tones sound when, and how strongly. The recording is
in the chat, where you can play it too. What it has saved as a file, into `/work` on a Linux desktop, it
opens with `read` in the same way. See [Give a creature files](giving-files.md#sound-and-video).

| Where | What it hears |
| --- | --- |
| Linux desktop in Docker or WSL, second Windows seat | Everything that plays there |
| Android phone | What its apps play; an app may forbid it, as some that stream films do |
| Windows programs in the background | The programs it opened itself, also those from the Microsoft Store. Never yours, not a program in which you have a window too, nor anything else you hear |
| Mac programs in the background | The same, from macOS 14.2 on. macOS may ask you once whether KohakuTerrarium may record system audio |
| Second screen on Linux | Everything that plays there, once `pulseaudio` or your own sound server and `pulseaudio-utils` are there; the settings show the command. Start the desktop again after that |

**You hear it too.** The button with the loudspeaker above the picture of a desktop plays what
sounds there, live. It is off at first, and off again when you go to another screen. Programs
in the background of your Windows or Mac have no output of their own: they also play on the
computer they run on. A browser has no such button.

### For one creature only

The plugin `computer` takes places of its own, which count instead of those of
the settings:

```yaml
plugins:
  - name: computer
    options:
      places: [linux.docker]     # or linux.wsl, linux.direct, android, windows.background,
                                 # windows.seat, macos.background
```

## Watch and work at the screen

As soon as a creature of the session has a computer, the chat has **Screen** at its
bottom right, and a phone has it in the folder beside the Send button. It opens
the screen beside the chat and starts the desktop if it does not run. The button with a
screen on a `computer_do` or `computer_look` row leads there too. Several screens are tabs;
the one used last in the conversation is shown first.

While the creature works there, the conversation shows a card with the screen as it is and
what the creature does; a click opens the view. When the turn is over, the last picture
stays on the card, also after a restart. KohakuTerrarium cannot tell what is typed into a
program on a desktop, so such a picture may show anything that was on the screen then.

The picture follows what changes on the screen. On a slow line you see fewer pictures, but
always the present one.

The loudspeaker above the picture lets you [hear the desktop](#sound-and-video) as well.

Click or type in the picture and it goes to the desktop at once. Until five seconds
after your last input the creature leaves the screen to you, and it is told that you
worked there. A list of steps it wrote without having seen what you did is not done: the creature
gets the screen as you left it and decides anew. On a touch screen, tap to click and move the
finger to scroll. Hold it still for a moment and lift it for a right click, or move it then to
drag. On an Android phone your finger is a finger there too.

What the creature did last is one line below the picture, without the text it typed.

From the moment the creature works there until its turn ends, the picture says what it does
now. The button **Take over** is always above the picture, also while the creature rests. It
ends the list of steps that runs and gives you mouse and keyboard; the creature is told so and its next list waits until you press **Give back**.
After three minutes without input the panel offers the return, after five it happens by
itself. When you close the panel it happens after ten seconds. When the creature ended its
turn while you had the screen, **Give back** wakes it with one line on what you did.

When you stop a creature while a script of its runs, or the script runs out of time, the
script ends and the programs it opened stay open, with what is not saved in them.

## Desktops are kept

A desktop keeps its programs and files, also when it is stopped.

When Docker, WSL or the machine is shut down, the desktop stops with it. The creature
is told, and its next call starts the desktop again: files and installed programs are
still there, programs that were open are not. A screen that is open
meanwhile offers to start it.

A phone that is stopped falls asleep and wakes with its programs open. When the computer
is shut down while it runs, it starts anew, with its files and apps.

The desktop belongs to its creature: it stays with it when the creature is renamed and
when its session is joined with another or split. A fork of the session begins with a
new, empty desktop.

- `/computer reset` in the chat starts the desktop of a creature over.
- Deleting a session offers to delete its desktops together with its pictures and
  other files. The box is not ticked.
- **Settings > Computer and browser** lists the desktops that are left, with their size and
  a button to delete each one. **Delete everything** on a place removes all of its
  desktops and what was set up for it.

## Accounts

Where accounts are on, only the creatures of administrators have a computer. An
administrator also chooses the places and sees the list of desktops.

## See also

- [Browser](browser.md): pages as text with element references, without a desktop. You
  watch it and work in it the same way.
- [Built-in plugins](../reference/builtin-plugins.md)

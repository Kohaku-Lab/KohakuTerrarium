# Checks on a real Android phone

What no test here can see: a first installation, and how the app ends on a real device.
About 40 minutes.  Walk the list with an APK of the workflow `android.yml` before it is
released: on GitHub, Actions -> the Android workflow -> Run workflow, with **sign** on.

## Before you start

- **The right APK.**  Start the workflow with **sign** on.  A signed APK installs over the
  KT that is on the phone and keeps its sessions.  A debug APK (`…-debug-android.apk`, the
  result without **sign**) does not install over it.  Never uninstall KT to make room for
  one: that deletes its sessions, keys and settings.  Use another phone instead.
- **The phone:** 64-bit ARM, Android 8 or later.  Check 3 needs Android 15 or later.
- **In KT on the phone:** a model that works, and one new session.  Check 0 needs neither.
- **The computer, for the log:** USB debugging on the phone, then

  ```bash
  adb devices                                      # note the serial of the phone
  adb -s <serial> logcat -c                        # empty the log before each check
  adb -s <serial> logcat -s KtHostService:I AndroidRuntime:E
  ```

  Checks 1, 2 and 4 work without a computer too; then leave out what the log says.

**The long turn** used below: ask the creature *"Write a story of 3000 words"* and go on
once the text is running.

**After every check**, open KT again.  It must show, within about half a minute:

- the session is open again, by itself;
- the text of the turn is there, up to about the moment the app was ended;
- below it stands "This turn was cut off before it was done.", and the creature goes on.

## 0. A phone that never had KT

Use a phone without KT, or a second user of the phone.  Do not uninstall a KT in use.

| Do | You must see |
|---|---|
| Open the APK from the file manager or the browser | Android asks once whether that app may install others, then installs KT |
| Open KT and allow notifications | "Starting KohakuTerrarium…", then the question where KT should run; note how long it took |
| Choose **Run on this phone** | The setup page |
| Choose the demo without a key and finish its first lesson | Answers come, and the approval box works |
| Install a package from the Library | It installs |
| Restart the phone and open KT | The session of the demo is there |
| Install a newer signed APK over it | Android says "update"; the session is there, and the setup does not come again |

Wrong: "This takes longer than usual" or "KohakuTerrarium stopped on this phone" at the first start, "App not installed", or a setup
that asks a second time.

## 0a. Claude Code and Antigravity on the phone

Needs a subscription of the tester.  Claude Code once, Antigravity once.

| Do | You must see |
|---|---|
| Settings, "Claude Code, Codex, agy …", "Work in a team", open the row, "Install here" | The download counts up; about 130 MB, then the first start |
| During the download press "Stop", then "Go on with the download" | It goes on where it was |
| "Sign in": the program itself opens in a terminal. "Open the page", sign in there, copy the code, come back, "Paste the code"; for Antigravity then tap the terminal and type the number of the plan | The row says "installed and signed in on this phone" |
| "Use it", choose a model, start the session, ask for `git clone` of a small project and a file | The answer comes, the files are there |
| Ask for something that takes a minute, turn the screen off, look again after two minutes | The turn is done |
| During the download open the browser and turn the screen off for two minutes | The notification of KT counts up; the download went on |
| Antigravity: after "Sign in" look at its models, then start two sessions with it at once | The models are listed, never "not signed in"; both answer |
| Go on in both sessions more than an hour later (agy has renewed its login) | Both answer without a new sign-in |
| Swipe KT away, open it again, go on in one of them | It answers without a new sign-in |
| Run `agy logout` with the tool `bash`, then "Sign in" with another account and start a new session | Between the two KT says "not signed in"; then the new session answers |
| Install a newer APK over it and open the session | It answers; nothing has to be installed or signed in again |
| "Remove" | About 300 MB are free again |

Wrong: "it does not start on this phone".  Copy the whole line; it says what the program said.

## 0b. Python of a creature

| Ask the creature to run with its tool `python` | You must see |
|---|---|
| `import numpy, os; print(numpy.__version__, os.getpid())`, twice | The version, and another number each time |
| The number of sensors of the phone, through the application context | A number above 0 |
| `while True: pass`; then press Stop | The turn ends, and the phone does not get warm |
| `import os; os.abort()` | "Python exited with code -6" in the result (before Android 11 "code -1"); KT is still there, and Android says nothing about an app that stopped |

## 0c. A phone with memory pages of 16 KB

Only for a phone with the developer option "Boot with 16 KB page size"; to switch it may wipe the phone.

| Do | You must see |
|---|---|
| Open KT on Android 16 or later | It starts as on other phones, and a creature answers |
| Open KT on Android 15 | One sentence that names the option and Android 16; the app stays open |

## 0d. A phone whose browser part is old

The page is shown by "Android System WebView", on Android 9 and before by Chrome.  A phone that was never
updated has an old one: the emulator images of Android 9 (69) and 12 (91), without a store.

| Do | You must see |
|---|---|
| Open KT where it is older than 97 | One sentence that names the part to update, and a button |
| Press the button | The page of that part in the store, without a store in the browser |
| Open KT where it is 97 or newer | It starts as on other phones |

`OLDEST` in `BrowserPart.java` is the oldest Chromium in which a conversation opens and is answered.  To find it
again: open the built page in old builds of Chromium (`chromium-browser-snapshots`), start with `--headless`, and
open a conversation, not only the first screen, which already shows from 92 on.  Below 105 the Library and some
settings are cramped, because their layout uses container queries.

## 1. Swipe the app away during a turn

| Do | You must see |
|---|---|
| Start the long turn, open the recent apps, swipe KT away | The notification of KT changes to "Saving your sessions, then it stops by itself." (in the language of the phone) and is gone a few seconds later |
| Read the log | `task removed; ending the host`, then `the host has saved and returned`, at most about 5 seconds apart; no `FATAL EXCEPTION` |
| Open KT again | As under "After every check" |

Wrong: the notification stays, "Runs on this phone" is there again without you opening KT, or the
second line is missing in the log.

## 2. Swipe it away and open it at once

| Do | You must see |
|---|---|
| Start the long turn, swipe KT away, and tap its icon within a second | "Starting KohakuTerrarium…", then the page, within about half a minute |
| Read the log | Either `opened again while saving; booting a new host`, or, if you were slower than the save, a normal start; no `FATAL EXCEPTION` |
| Wait a minute | The page still works: send a message, an answer comes |
| Swipe it away once more | It ends as in check 1 |

Wrong: "KohakuTerrarium stopped on this phone", an empty page, or a page that does not answer.

Try it three times: how fast you are decides which way it goes.

## 3. A long time in the background

| Do | You must see |
|---|---|
| Open KT, start a turn that takes long, go to the home screen (do not swipe KT away) and leave the phone on its charger for more than six hours | The notification of KT is still there, and the turn has gone on |

Wrong: the notification is gone, or "KT keeps stopping".

## 4. Phones that kill an app on a swipe

Some makers end the whole process when an app is swiped away.  KT is not asked then, so
nothing can be saved at that moment; what was already written must be enough.

| Do | You must see |
|---|---|
| Do check 1 on the phone and look at the log | On such a phone the log stops at the swipe, without `the host has saved and returned` |
| Leave the phone alone for two minutes | KT does not come back by itself: no notification |
| Open KT again | As under "After every check"; the last second or two of the text may be missing |

To try the same on any phone, start the long turn and force KT to stop:

```bash
adb -s <serial> shell am force-stop com.kohaku.terrarium.kohakuterrarium
```

## 5. The KT of a computer

Needs a computer with KT in the same Wi-Fi.

| Do | You must see |
|---|---|
| On the first page, tap the line "Runs on this phone" and choose **Connect to my computer**, then **Scan the QR code**: hold the code of the computer in its frame | Android asks once for the camera; the page of the computer with a number, and after the computer allowed it "Runs on" with its name |
| Swipe KT away and open it again | The page of the computer, without a code; no notification of a host on the phone |
| End KT on the computer, open the app again | The name of the computer "does not answer", with a way to the phone; once KT runs on the computer again, its page comes by itself |
| Tap the line, choose **This phone**, and go back the same way | Each time the sessions of that place |
| Connect a second computer from the page of the first, then tap the line there | The line says "2 computers"; the list has this phone and both, each with whether it answers; one tap leads to each, from every one of them |
| ⋮ beside the computer that is on the page, **Remove this computer** | The phone's own page with the list, without that computer; opened again, it asks for the pairing or the token |
| Turn the phone while the computer is on the page | The page stays |

Wrong: "Nothing answers there" although the browser of the phone opens the address, or a code
that the camera shows and the app does not read.

### Two addresses of that computer

On the computer, Settings, **Phone and remote**: **Home network** and the temporary Cloudflare address are both
open. The phone was paired at home, once, and has a mobile network too.

| Do | You must see |
|---|---|
| Open the app in the Wi-Fi of the computer, wait a minute, switch the Wi-Fi of the phone off | "KT does not answer", and within half a minute the same conversation again, without a code or a question |
| Switch the Wi-Fi on, swipe KT away and open it again | The page comes at once |
| On the mobile network, swipe KT away and open it again | The page of the computer within about five seconds |
| Write something and do not send it, switch the network again | The text stays; the bar at the top has **Go on at another address**, which stays there until you tap it, and leads there |
| On the mobile network, answer a question on its notification while the app is closed | The creature has the answer |
| At the computer, look at the paired devices | One row for this phone |
| At the computer, remove this phone, once while the app shows the computer at home and once before you open the app there | "This phone may not be paired with" the computer "any more", with **Scan the QR code** and **Try again** |
| Scan the code of the home network; once with a phone paired at home, once with one paired at the temporary address | The page that pairs opens, and the phone is let in |
| Close the temporary address, open it again, open the app at home, wait a minute, switch the Wi-Fi off | The same as the first line, at the new address |

Wrong: a page that asks to pair, a second row for the phone, or the phone's own KT although one of the
two addresses opens in the browser of the phone.

### The phone as a machine of that computer

On the computer, Settings, **Machines**: **Let other machines join**, in the home network.

| Do | You must see |
|---|---|
| In the app, Settings, **Phone and remote**, switch on **This phone works for the computer** | "Connected as" with the model of the phone within a minute; a notification with **Turn off**; the phone among the machines of the computer |
| At the computer, start a session on the phone and have the creature list its files | It answers from the phone |
| Swipe the app away; leave the phone for an hour, once plugged in and once on its battery | Plugged in it stays connected; on the battery it may be away, and is back within a minute after the screen goes on |
| Restart the phone and unlock it, without opening the app | The notification and the machine come back |
| Press **Turn off** on the notification | It goes, the machine is away, the switch is off |

### A tag and the charger

Give a creature of a running session a time "When your phone touches an NFC tag", with the name Desk, and one for charging.

| Do | You must see |
|---|---|
| Write "Desk" on an empty NTAG213 under **Write an NFC tag**; on a locked one too | "Written"; for the locked one that it cannot be written |
| Close the app and touch the tag with the unlocked phone | "Tag read: Desk", and the creature wakes |
| Write it again with a conversation to open, and touch it | The app opens that conversation |
| Plug the phone in and unplug it, with the switch above on, then with it off and the app closed | At once; then about a quarter of an hour after plugging in, or at once above 90 % |

## 6. Files, Back and the dark theme

| Do | You must see |
|---|---|
| In a session, "+", **Files**: choose two | Both stand above the message field |
| "+", **Take a photo** | Android asks once for the camera; the photo stands above the field |
| Send that photo, and one from the gallery; leave the session and open it again | Both are in the message, upright, before and after |
| Open a text file of the session and press **Save** | "Saved in Downloads", and the file is there |
| History, "…" of a session, **Export as a session file** | The same |
| Save the same two things with the KT of a computer on the page | The same |
| Settings, **Appearance**, theme **System**; then turn the dark theme of the phone on and off | The page, the strip with the clock and the bar at the bottom change together, and the page is not loaded again |
| Connect a keyboard, touch no text field, press Tab a few times | A ring goes from one control to the next; the page keeps its colours |
| Open a session, a file in it, and go Back three times | Each step goes back one page; only the first page leaves KT |
| Settings, **Version and updates**, "Programs in this app", **Licences** | Each program with the text of its licence |

### What creatures write, in the Files app

With **Run on this phone**, and a creature that wrote a few files into a folder.

| Do | You must see |
|---|---|
| Settings, **Files**, **Open in Files** | The Files app of Android, or the file manager of the maker, with the folders of the creatures.  Write down which app opened |
| Without KT: open every file app of the phone (on ASUS "File Manager" too) and look at its menu | In Android's own "Files" stands KohakuTerrarium; write down which of the others have it |
| Change a text file there, make a folder, rename and delete one, then ask the creature for its files | It names what is there now, and reads the new text |
| Leave the Files app open and have the creature write a file | It appears by itself |
| Press the folder of a project long, menu, **Copy to…**, Downloads | The whole folder is in Downloads, every file under its own name |
| In another app, such as a mail, attach a file and choose KohakuTerrarium in the menu | The file is attached |
| In KT, the menu of a project, and a file of a session: **Open in Files** | The folder of it |

### A place

Give a creature of a running session a time "When your phone leaves a place" and one "When your phone arrives at a place".

| Do | You must see |
|---|---|
| At home, Settings, **Phone and remote**, **Name this place**, 200 m | Android asks for the position, then opens its settings; after "Allow all the time" the place is in the list |
| Close the app, go at least 500 m away and stay ten minutes | The creature was woken once, "left", with the time it was noticed |
| Come home | The same, "arrived" |
| Restart the phone at home, without opening the app | Nothing is told |
| Restart it away from home, then come home | "arrived" is told; on a phone without Google's services not, if it was off while it left |
| Stop the app by force in Android's settings, open it once, leave and come home | Both are told |

Write down how many minutes late each one came.

## 7. Notifications, sharing and the home screen

Once with the KT of a computer on the page and once with **Run on this phone**.  The model must be able to use tools.

| Do | You must see |
|---|---|
| Settings, **Notifications**, switch them on | Android asks once; four more switches appear below |
| Ask a creature: *"Ask me with the tool ask whether the shed gets amber or moss green."* Then leave KT and lock the phone | A notification with the face of the creature, the question and both options |
| Press an option without opening KT | "Sent" beside it, then it goes away; the creature goes on with that answer |
| The same once more, but write the answer in the notification | The same |
| Swipe KT away, wait ten minutes, ask from the computer | The notification comes all the same |
| End KT on the computer, press an option, start KT again | "Is sent as soon as your computer can be reached"; within some minutes the creature has it |
| Give a creature work of two minutes and leave KT | After twenty seconds a silent note says who works; it becomes the answer |
| In the gallery share a picture with KT, choose a creature | The picture stands above its message field; nothing was sent |
| Mark text in the browser, "…", **Give to KohakuTerrarium** | The text stands in the message field |
| Settings, **Phone and remote**, add the widget, a creature and the tile | Each works from the home screen, also after a restart of the phone |
| Settings, **Models**, **Voice**: no model. Press the microphone in the message field and speak | The speech screen of the phone, then the words in the field |
| Choose a model there, press the microphone, speak, press it again | Android asks once; the levels move, then the words stand in the field, with none missing at the beginning or end |
| Leave KT while it records | The recording ends, and what was said until then stands in the field |
| Send a spoken message | The answer is read aloud with a voice of the phone; pressing the microphone ends it |
| **Run on this phone**: ask a creature where the phone is, and stay in KT | Android asks once; the creature names a position. Settings, **Phone and remote** shows "Location: allowed" |
| The same for a recording of ten seconds, but refuse | The creature says that it may not |
| **Run on this phone**: ask a creature for an alarm in five minutes and for a timer, and stay in KT | The clock has both, and rings |
| The same, but go to the home screen before it answers | It asks you to open KT; opened and answered, the clock has it |

Wrong: a notification of something that is already answered, two for one question, or one while its conversation is open.

## What to write down

The model of the phone, its Android version, the version of KT, and for each check: right,
or what you saw instead, with the lines of the log from the swipe on.

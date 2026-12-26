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
| "Sign in": the program itself opens in a terminal. "Open the page", sign in there, copy the code, come back, "Paste the code" | The row says "installed and signed in on this phone" |
| "Use it", choose a model, start the session, ask for `git clone` of a small project and a file | The answer comes, the files are there |
| Ask for something that takes a minute, turn the screen off, look again after two minutes | The turn is done |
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

## 3. The time limit of Android 15

Android 15 lets the service of KT run for six hours a day in the background.  For the check
the limit is set to one minute.  It holds for all apps of the phone, so set it back after it.

```bash
adb -s <serial> shell device_config put activity_manager data_sync_fgs_timeout_duration 60000
```

| Do | You must see |
|---|---|
| Open KT, start the long turn, go to the home screen (do not swipe KT away), and wait two minutes | The notification of KT goes away by itself; no message that KT keeps stopping |
| Read the log | `time in the background used up; ending the host`, then `the host has saved and returned` within 5 seconds; no `did not stop within its timeout` |
| Open KT again from the recent apps | The page loads anew and works, as under "After every check" |

Then set the limit back and restart the phone:

```bash
adb -s <serial> shell device_config delete activity_manager data_sync_fgs_timeout_duration
adb -s <serial> shell device_config get activity_manager data_sync_fgs_timeout_duration   # null
```

Wrong: "KT keeps stopping", or an old page that no longer answers after you come back.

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
| On the first page, tap the line "Runs on this phone" and choose **Connect to my computer**; the camera opens by itself: hold the code of the computer in its frame | Android asks once for the camera; the page of the computer with a number, and after the computer allowed it "Runs on" with its name |
| Swipe KT away and open it again | The page of the computer, without a code; no notification of a host on the phone |
| End KT on the computer, open the app again | The name of the computer "does not answer", with a way to the phone; once KT runs on the computer again, its page comes by itself |
| Tap the line, choose **This phone**, and go back the same way | Each time the sessions of that place |
| Turn the phone while the computer is on the page | The page stays |

Wrong: "Nothing answers there" although the browser of the phone opens the address, or a code
that the camera shows and the app does not read.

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
| Plug the phone in and unplug it, with the switch above on, then with it off and the app closed | At once; then within some minutes |

## 6. Files, Back and the dark theme

| Do | You must see |
|---|---|
| In a session, "+", **Files**: choose two | Both stand above the message field |
| "+", **Take a photo** | Android asks once for the camera; the photo stands above the field |
| Open a text file of the session and press **Save** | "Saved in Downloads", and the file is there |
| History, "…" of a session, **Export as a session file** | The same |
| Save the same two things with the KT of a computer on the page | The same |
| Settings, **Appearance**, theme **System**; then turn the dark theme of the phone on and off | The page, the strip with the clock and the bar at the bottom change together, and the page is not loaded again |
| Open a session, a file in it, and go Back three times | Each step goes back one page; only the first page leaves KT |
| Settings, **Version and updates**, "Programs in this app", **Licences** | Each program with the text of its licence |

## What to write down

The model of the phone, its Android version, the version of KT, and for each check: right,
or what you saw instead, with the lines of the log from the swipe on.

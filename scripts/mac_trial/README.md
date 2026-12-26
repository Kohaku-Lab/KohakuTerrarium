# Trial on a Mac

What only a Mac shows, started by hand on GitHub's Macs: Actions > **Trial on a Mac** >
Run workflow (`.github/workflows/mac-trial.yml`). Nothing is released, and no account, no
secret and no model is used.

- `programs.py` lets the hand of a creature work beside a user in TextEdit with its
  Open and Save panels, a page in Safari (`page.py`), Calculator, a Tk window that takes no
  clicks (`small_window.py`) and Terminal with ktui (`ktui_here.py`), through `MacPlace` as
  a session does, and checks that it hears what the creature plays and not what the user
  does (`heard.wav`). `parts.py` writes down what Accessibility says of a panel.
  `person.py` is the user at the keyboard. `allow.py` switches on the three permissions,
  which works only where the protection of the system is off, as on GitHub's Macs.
- `tutorials.py` follows the first three tutorials with a model server of the tests: the
  commands and files of the pages, ktui in Terminal, also with Option and an arrow, what the
  Option key sends there and in iTerm (`keys_here.py`), and the language `kt` speaks.
- `signing.py` signs a small app as the release does, with the real tools of macOS and a
  certificate made for the run, and looks that nothing of it stays: after signing, and after
  a build that was killed in the middle. The part `signing cut off` waits in the middle, for
  somebody who cancels the run. In `signing late` Apple does not answer, and "Re-run failed
  jobs" goes on with what the first attempt kept.
- `browsers_end.py` ends a creature's browser in every way it can end (closed, hanging,
  killed from outside, KT itself killed) and looks for processes that still run. It
  changes nothing on the computer and runs on any system.
- `hidden_browser.py` lets a creature browse while the user writes in TextEdit, with
  KohakuTerrarium's own Chromium, Chrome and Edge, and writes down each window, each icon
  in the Dock and each program in front meanwhile (`watching.py`). The user then opens
  their own Chrome or Edge, follows a link and quits it. `--here` runs it on a Mac of a
  person, in the desktop of whoever starts it.
- `questions.py` answers what macOS asks in front of everything with no.
- `local_server.py` serves the page and the update without a question of macOS.
- `app.py` takes the app in two versions, built with a key made for the run. It installs the
  first from its `.dmg`, lets it update itself to the second, sees whether
  a release that a program runs from is known, starts the app and the server the way a
  login does, and removes everything.

Every check is tried, also after one failed. `report.json` has each with its time, what was
found and the text of a failure; beside it lie pictures of the desk and of the whole monitor.
The other scripts change the Mac they run on, so they start only where `GITHUB_ACTIONS` is set.

With the input `mac`, the label of a Mac of our own, the parts `app` and `signing` run there instead
of on GitHub's. The app then goes to the folder in `KT_TRIAL_APPS` and not to `/Applications`. The
other parts need `sudo` and stay on GitHub's.

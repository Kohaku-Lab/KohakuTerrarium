# screen

The screen a creature works at, shown to the user live and shared with them. A
desktop (`computer/`) and a browser (`browser/`) are both a `Source`; the panel, the
taking over and the wire format are the same for them. The package imports only
`errors` and `utils`.

| Module | What it holds |
|--------|---------------|
| `source.py` | `Source`, the screen of one creature, and `View`, one panel's connection to it |
| `control.py` | `Control`: the creature or the user has mouse and keyboard |
| `steps.py` | `Steps`: the step that runs and the last three, without what is typed |
| `backlog.py` | `Backlog`: what the user did that the screen has not done yet; turns of the wheel become one |
| `panel.py` | `Panel`: one open panel, with pictures, state and the user's input |
| `effect.py` | whether what was typed or pressed is seen: two pictures compared |
| `kept.py` | `keep`: the one small picture that stays in the conversation after a turn |
| `errors.py` | an input that was left out, and one of which nobody knows |

## Pictures

Pictures are taken when the screen says that something changed, not by the clock.
The panel says how large it shows the screen (`view`) and when a picture was shown
(`shown`); at most two are on the way, so a slow line gets fewer pictures and never
old ones. While something moves they are of quality 55, and once it rests a sharp one
follows. Without a panel nothing is taken.

A Linux desktop hears of changes from XDamage, a browser from Chromium's screencast, a
phone from its emulator. A Windows desk has each window drawn and compares it. Where the
usual way fails, a slower one gives the pictures, `View.slow` says so and the panel tells
the user.
Chromium drops a change for good while two pictures are not acknowledged. After it may
have, `browser/live/playwright.py` starts the screencast anew: the first picture of a
screencast is the page as it is then.

## Sound

A `View` that is a `HearingView` can be heard. The panel says when the user wants to
(`sound`, off at first) and when a piece has arrived (`heard`): with sixteen on the way the
next ones are left out, and silence is not sent. It is 16 bit stereo at 48 kHz without a
codec, 190 kB a second while something plays; on the socket each piece begins with `KTs\0`.
When there is no sound after all, `muted` says why. `about()` of a desk has `deaf`, empty or
the code of why it has no sound; a browser has none, and the page shows no button.

## The card in the conversation

`Source.glance()` says what the screen shows (`title`, `url`) and whether that is
`private`: a password field has the keyboard, a password can be read, or a value of
`secrets` stands on the page. A desktop cannot tell. A panel with `"card": true` in
`view` hears it with the state and gets no picture while it is so, or while the page
does not say.

At the end of a turn `builtins/plugins/screens.py` keeps one picture of each screen that
the creature itself worked at: a JPEG of at most 960x600 under `screens/` in the
session's files, and an activity `screen_kept` in its log with the first call of the turn
there (`job_id`) and `{place, picture, title, url, private}`; `picture` is the address
the server has it at, so a branch of the session shows it too. The folder goes with the
session when it is deleted, also when its other pictures stay.

## Who has it

- Nobody works there: the user's click or key simply works, and five seconds after the
  last one the creature may go on.
- The creature is in the middle of a list of steps (`doing`): the user takes over
  first, which ends the list before its next step.
- The next result tells the creature that the user worked there. A list of steps that it
  wrote without having seen what they did is not done; it gets the screen as it is now.
  Moving the pointer and scrolling do not count. That holds for every list of the answer
  in which it is told, as `round` of the source counts them.
- The creature's turn ended while the user had taken over: `Control.hand_back()`, the user's
  own press, tells whoever asked with `on_return()`, and `builtins/plugins/screens.py` wakes
  the creature. When the screen comes back by itself, nobody is told.

## Beside the picture

`Source.about()` is what a picture cannot show. A browser gives its tabs, a dialog of
the page, that the field with the keyboard takes a password, the choices of an opened
list, which Chromium draws outside the page, the download that ended last (`saved`: its path,
or the reason why it was not kept), and that the page wants files. Those come
from the user's device in pieces (`file`), then `files` hands them over; the browser keeps
them until it closes, since a page reads a file only when it sends it.

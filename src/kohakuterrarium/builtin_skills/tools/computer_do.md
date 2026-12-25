---
name: computer_do
description: 'Do a list of steps on the screen of your computer. Use it to work there: put the steps of one intent in one call; returns a new picture.'
category: builtin
tags: [computer, screen]
---

# computer_do

Does steps and returns what happened, the open windows and a picture,
once it is still.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| steps | array | yes | E.g. `[{"do": "click", "x": 400, "y": 300}]` |
| on_new_window | string | no | `stop` (default) or `go` when one opens unexpectedly |
| place | string | no | Which computer; `""` for the first |

## Behavior

- One list can hold a whole stretch: act, `wait` until it shows, changes or is
  still, `picture`, go on.
- With a fault in the list nothing is done. It ends early at a step that fails, a
  `wait` or `check` that does not hold, or a window that opens without one of them
  as the next step; `computer_do` calls after it in the same answer are not done.
- `open` starts a program and waits for its window. `run` waits for its script.
- `listen` records what plays during the steps after it.
- Where only a part differs from your last whole picture, you get that part.
- `click` with `text` finds the words; `repeat` does its `steps` until
  something holds:

```json
[{"do": "open", "text": "atril", "arguments": "/work/a.pdf"},
 {"do": "repeat",
  "steps": [{"do": "click", "text": "Next"}],
  "until": {"text": "Page 9 of 9"}},
 {"do": "picture", "region": [600, 0, 400, 300]}]
```

## Limits

- When the screen has changed at the first point since your last picture, nothing
  is done.

## Reference

### Steps

| do | Fields |
| --- | --- |
| click | `x`, `y`, or `text` with `region`, `nth`, `timeout` seconds (2); `button` left, middle or right; `count` 2 for a double click; `with` keys held; `ms` held down |
| move | `x`, `y`, or `path`; `ms` |
| down, up | `x`, `y`; `button` |
| drag | `path` of two points or more; `button`, `with`, `ms` for the whole way |
| scroll | `dy` notches down, `dx` right, negative for the other way; `x`, `y`; `with` |
| key | `keys` such as `ctrl+shift+s`, or several to press one after the other: `n 7 e shift+g`; `count`; `ms` held down |
| menu | `text` such as `File > Save`, where a menu bar closes when it is clicked; not on every computer |
| open | `text`: a program by name, a file or an address; `arguments` for the program; `timeout` seconds (20) for its window; not on a phone |
| type | `text`, line breaks are Enter; `ms` between characters |
| wait | `ms`, or `until` a condition with `timeout` seconds (15) |
| check | `that` condition, with `timeout` seconds (2) |
| hold | `keys`, kept down during its `steps` |
| repeat | `steps`; `times` (100), `until` a condition |
| picture | one more picture at this point; with `region` only that part, enlarged |
| listen | `seconds`: put it before the step that plays. The call ends with the recording. You hear it, or get its loudness and spectrogram |
| run | `code` in `language` bash or python; `timeout` seconds (600) |

Without `x` and `y` a click or scroll happens where the pointer is.

### Clicking on a text

`text` is whole words as they stand there, upper and lower case do not count. It
is looked for until `timeout`. When it stands there twice, nothing is clicked and
you get all places: add `region`, or `nth` (1 is the first from top to bottom).
When it cannot be read, you get what looks alike with its place, as small letters
are at times read wrongly.

`until` of a `repeat` is looked at after each round. When all `times` are over and
it does not hold, the list ends there. `3.2.1` is step 3, round 2, inner step 1.

### Conditions

| Condition | Holds when |
| --- | --- |
| `{"window": "Save"}` | a window has this in its title |
| `{"window_gone": "Save"}` | no window has it any more |
| `{"text": "Done"}` | these words can be read; slow and unsure for small letters |
| `{"text_gone": "Loading"}` | they cannot be read any more |
| `{"changed": true}` | the picture differs from before the last step that did something; `false` for no difference |
| `{"still": 300}` | nothing moved for so many milliseconds; when it does not hold, you get where it moves |
| `{"file": "/work/out.png"}` | the file exists; with `"text": "done"` beside it, has that in it, as a log |

`"region": [x, y, width, height]` limits text, text_gone, changed and still to a part, as
to the button or figure that matters on a map that never stands still. Such a wait goes
on at once when it holds; one with `ms` always takes its time.

### Scripts

`run` works beside the screen, in the home folder. A program with a window is for `open`;
a script that waits for one is left to itself after some seconds, and the list goes on.

When a script is stopped or runs out of time, what it opened with a window stays open;
the rest ends. A server that should stay is started with `setsid` on Linux and with
`Start-Process` on Windows.

On an Android phone `run` is the shell of the phone, without Python: `am start`,
`pm list packages`, `input`. Nothing waits for the app it starts.

### Phones

A click is a tap, `ms` or the right button a long press, `drag` a swipe. `key` also
takes `back`, `home`, `recents`, `volumeup` and `power`.

### What the user does

The user sees the screen and can take over mouse and keyboard. A running list
then stops after its step, and your next call waits until they give it back.

On a desktop you share with the user, a step waits while they type or click in the
same window, and goes on when they have stopped. The answer says how long it was.

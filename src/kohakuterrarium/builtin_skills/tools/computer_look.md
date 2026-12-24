---
name: computer_look
description: 'See the screen of your computer. Use it to start, or to look closer at a window or region.'
category: builtin
tags: [computer, screen]
---

# computer_look

Returns a picture of the screen, the open windows with their places, and on
request the words that can be read.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| region | array | no | `[x, y, width, height]`, shown enlarged; `[]` for all |
| window | string | no | Only the window with this in its title; `""` for all |
| text | boolean | no | Also read the words, each line with its middle point |
| place | string | no | Which of your computers; `""` for the first |

## Behavior

- Points are pixels of the whole screen, counted from its upper left corner. In
  an enlarged region, add the region's own `x` and `y` and mind the scale.
- `computer_do` already returns a picture, so a look after it is only needed
  for a closer view or for a screen that changes by itself.
- The first use starts the computer, which takes a few seconds. Its files and
  programs stay for the next time.

- On a desktop you share with the user, your own programs are the place to work. The
  answer also names the windows the user has open; when they ask for one, `window` with
  its title lays it on your screen, and steps work in it as in yours.

## Limits

- Reading words takes up to some seconds for the whole screen and misses small
  or drawn letters. The picture is the better source where you can see it.

## Reference

### Windows

One line per window: title, `[x, y, width, height]`, and `active` for the one
that gets the keys; `the user's own` marks one of the user's. The last one lies in front. Menus, hints and dialogs that a
program draws inside its own window are not listed.

### Words

`[text that cannot be read]` marks a line in letters it does not know, such as Korean
or Russian; look at the picture there.

### Errors

- **is still being set up** / **is not set up yet**: the user has to finish the
  choice in the settings; go on with something else or tell them.
- **is in use by …**: the place exists once, and another creature works there.
  The text says since when and when it becomes free.
- **no window is called …**: the text lists the open windows.

---
name: canvas
description: 'Put a page (HTML app), document, code, image or SVG logo on the canvas. Use it for what the user will keep, use or change. Not for project files - use write.'
category: builtin
tags: [interaction, ui, media]
---

# canvas

Makes, changes and reads pearls: what is on the canvas beside the chat.
Every change is a version.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `make`, `edit` or `read` |
| kind | string | no | To make: `page`, `doc`, `code`, `image` |
| title | string | no | To make: its name |
| content | string | no | The whole text; of an image SVG |
| path | string | no | Local file instead |
| pearl | string | no | Id `make` returned |
| version | integer | no | What your edit starts from; what to read |
| edits | array | no | `{find, replace}`; each `find` matches once |
| data | object | no | Page: JSON it reads as `kt.data` |
| surface | string | no | Page: `canvas` or `chat` |
| wait_for | array | no | Page: messages to wait for |
| timeout_s | number | no | Bound the wait |

## Behavior

- When a newer version exists, `edits` that still fit are applied to it.
  Otherwise you get it: repeat on that one.
- `read` without `pearl` lists what there is.
- `wait_for` returns the first matching `kt.send` message or a script error;
  with `edit` it may stand alone.

## Limits

- A page loads only from the allowed hosts; of files only `<img>` pictures.
- Live data: `fetch` it in the page on a timer (https, any origin, no key).
  The user allows the host once, above the page.
- Edit your team's pearls; if privileged, any.

## Reference

### Images

`path` is a PNG, JPEG, GIF, WEBP or SVG file up to 20 MB, copied into the session;
the same file again is its next version. `content` is an SVG with `xmlns` and
`viewBox`; you see it drawn. A local picture in `<image href>` is put inside.

### A page

The result names what will not load.
`fetch` and `WebSocket` reach the hosts the user has allowed; until then a request
fails, so say in the page what is missing. `alert`, `confirm` and `prompt` show nothing.
`localStorage` holds up to 48 KB and is kept with the page like `kt.state`.

A page with sounds, films, fonts or more pages of its own is no pearl: write it into the
working folder with its files beside it, use relative names, and name it in your answer.
The user opens it there, and it loads all that lies in its folder and below.

### How much is enough

A page answers one question, on its first screen.

- Each table, chart and large number answers a question this user asks next
  ("Which shop throws away the most?"). One without, or a second with the same,
  goes. What only proves an answer goes into a closed `<details>`.
- Strike a sentence that says what the screen shows ("This page shows", "Tap a
  jar to sort"), unless somebody would be stuck without it.
- Each fact stands once, where the eye already is, and not again in other words.
  So does what the numbers cannot tell.
- Only what was asked for: no export, setting, limit or promise ("saved in this
  browser") on top. One good default instead of a choice.
- Where nothing is yet, only the first field stands there. An answer stands above
  what one puts in.
- Name keys only under `@media (pointer: fine)`, a tap only under `(pointer: coarse)`.

Usually enough: for a tool a heading, what goes in and what comes out; for a report
the answer in a sentence, up to three numbers, one or two charts, one table, what
to do now; for a game the board, the score and the start.

### How a page looks

- What the user asked for wins. When they named no look, take KT's:
  `<link rel="stylesheet" href="kohaku-gems">`; its pieces are in `info` on
  `canvas:gems`. A game or an invitation may have a character of its own.
- The heading names the thing ("Book a table"). No slogan, small capitals, 01/02
  before headings, dots between facts, arrows or emoji as icons.
- No gradient or glow. A colour says something: the accent is what one presses or
  has chosen, and a state has its word too. A ground of your own has words of your own.
- One filled button for each decision. Corners: 8px for what one presses, 12px for a
  card, no pills for choices. A card is for a thing that could stand elsewhere, and
  has no coloured bar.
- 16px to read, 14px to work with, never under 12px, in `--kt-font`. Numbers of a
  column end at the right, with `tabular-nums`. A finger needs 44px.
- Do it and offer undo; ask only before what cannot be brought back.
- Empty, loading and failed have their words.

### Bridge (inside a page)

| Call | Meaning |
| --- | --- |
| `kt.data` | the `data` passed by the tool |
| `kt.state.get()` / `kt.state.set(patch)` | state kept with the page across reloads |
| `kt.send(name, data)` | a message to you; needs a recent user click in the page |
| `kt.openLink(url)` | open a link in a new tab |
| `kt.viewport` | `{width, height, mode}`; mode is `chat`, `canvas`, `fullscreen` or `tab` |
| `kt.on(name, fn)` | `theme`, `data`, `state` and `viewport` changes from the host |

Theme variables: `--kt-bg`, `--kt-fg`, `--kt-muted`, `--kt-accent` (a button
with white words), `--kt-accent-text` (words in the accent colour),
`--kt-border`, `--kt-card`, `--kt-font`, `--kt-mono`; `--kt-done`, `--kt-waiting`,
`--kt-failed` for a dot, bar or line, with `-text` behind the name for words.

Messages from a page reach you as `widget_event` input marked untrusted when no
call is waiting for them.

### Script errors

When a page of yours fails while the user has it open, the next message says so,
with the line in its source. The texts come from the page.

### A place the user points at

A message can say at what the user points: the pearl and version, and the element
with its text, the lines, or the area in percent. Its text comes from the pearl.

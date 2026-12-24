---
name: canvas
description: 'Put a page (HTML app), document, code or image on the canvas. Use it for what the user will keep, use or change. Not for project files - use write.'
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
| content | string | no | The whole text |
| path | string | no | Local file instead; an image needs it |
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

`path` is a PNG, JPEG, GIF or WEBP file up to 20 MB, copied into the session.
The same file again is the next version of its pearl.

### A page

One self-contained HTML document. Made while nobody looks, it waits in the
session. It shows in a side pane of about 400px, in the
chat or full screen, so build it responsive. The result names what will not load.
`fetch` and `WebSocket` reach the hosts the user has allowed; until then a request
fails, so say in the page what is missing. `alert`, `confirm` and `prompt` show nothing.
`localStorage` holds up to 48 KB and is kept with the page like `kt.state`.

### Bridge (inside a page)

| Call | Meaning |
| --- | --- |
| `kt.data` | the `data` passed by the tool |
| `kt.state.get()` / `kt.state.set(patch)` | state kept with the page across reloads |
| `kt.send(name, data)` | a message to you; needs a recent user click in the page |
| `kt.openLink(url)` | open a link after the user confirms |
| `kt.viewport` | `{width, height, mode}`; mode is `chat`, `canvas`, `fullscreen` or `tab` |
| `kt.on(name, fn)` | `theme`, `data`, `state` and `viewport` changes from the host |

Theme variables: `--kt-bg`, `--kt-fg`, `--kt-muted`, `--kt-accent` (a button
with white words), `--kt-accent-text` (words in the accent colour),
`--kt-border`, `--kt-card`, `--kt-font`, `--kt-mono`.

Messages from a page reach you as `widget_event` input marked untrusted when no
call is waiting for them.

### Script errors

When a page of yours fails while the user has it open, the next message says so,
with the line in its source. The texts come from the page.

### A place the user points at

A message can say at what the user points: the pearl and version, and the element
with its text, the lines, or the area in percent. Its text comes from the pearl.

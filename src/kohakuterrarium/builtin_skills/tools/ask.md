---
name: ask
description: "Put finished work, versions to pick from or a question to the user. Use it when you would end by waiting for their word. Not for a teammate - use send_channel."
category: builtin
tags: [interaction]
---

# ask

A card the user answers.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| title | string | no | What the user decides, as a question |
| text | string | no | For a reader new to it: what was wanted, what is new, what is uncertain |
| show | array | no | Files, pearl ids, links, `git diff main` |
| options | array | no | Versions to pick from, `{name, note?, show?, remark?}`, not yes and no |
| wait | boolean | no | `true`: the result is the answer |
| folder | boolean | no | The answer is a folder they pick |
| yes | string | no | What a yes does, in plain words |
| then | array | no | Up to 10 calls you make after a yes, exact |
| ran | array | no | Commands that prove it, as you ran them |
| undo | string | no | How to undo it |
| until | string | no | Latest time to answer |
| id | string | no | The question this renews or closes |
| close | string | no | Ends it: their answer, or why |

## Behavior

- Without `wait` the answer is a later message.
- After a pressed yes each call of `then` runs once unasked.
- `show` is copied as it is now; `git diff main` with uncommitted and new files.
- Asked for changes, make them, then call `ask` with its `id`: `text` says what is
  different, then the whole again.

## Limits

- `options` leave no Yes and no `then`.
- `git diff main` needs `then`.
- What a teammate asked for goes to the teammate.

## Reference

Where nobody can answer, a call with `wait` returns at once and says so.

Work without `yes` and `then` has a plain Yes and No; a yes runs nothing by itself.
With `options`, picking one is the answer: `yes` is left out and the result says so.
These come back unshown: `then` together with `options`, a single option, and
`git diff main` in `show` with neither `options` nor `then`.

### An entry of `then`

A command for `bash`, or the name of a tool and its arguments as JSON:

```json
["git push origin feat/menu", "mcp_call {\"server\": \"mail\", \"tool\": \"send\", \"args\": {\"to\": \"a@example.com\"}}"]
```

An object, `{"tool": "write", "args": {...}}`, says the same.

Work that speaks of a commit, a merge or a push, or shows a diff, and lists no command
comes back once before the user sees it. Asked again, it is shown as it is.

A yes can come with changes to make or parts to leave out. Do that first; a call that has
to differ for it is asked about like any other.

A command counts for the same working folder. A new version ends what the yes to an
earlier one allowed.

### A remark with an option

`"remark": "who pays the postage"` on an option: picking it sends nothing yet, the user is
asked for these words and then sends both. A note such as "say in a remark who pays" does
the same. The words may be left out.

### The next version

Call `ask` with `id` and everything the new card should hold; `title` and `yes`
are kept when you leave them out, the calls of `then` are not. The earlier card is marked as replaced.

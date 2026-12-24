---
name: ask
description: 'Ask the user: a question, a choice, or finished work for their yes. Use it when what comes next is theirs to decide. Not for showing something - just write it.'
category: builtin
tags: [interaction]
---

# ask

Puts one card before the user. They press a button or answer in their own words.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| title | string | yes | The question in one line; not needed with `id` |
| text | string | no | What and why, and what you are unsure of |
| show | array | no | What they look at: pearl ids, files, links |
| options | array | no | `{name, note?, show?}`; the user picks one |
| wait | boolean | no | `true` returns the answer as the result; else it comes as a message |
| yes | string | no | What a yes does |
| then | array | no | Calls you make after a yes, word for word |
| ran | array | no | Commands you ran that prove it works |
| undo | string | no | How to undo it |
| until | string | no | When it is too late to answer |
| id | string | no | An open question: this is its next version, or with `close` its end |
| close | string | no | Ends `id`: what the user answered in the chat, or why it is settled |

## Behavior

- Without `wait` the call returns an id at once. The answer comes later as a message
  that names the id, also after a restart.
- A pressed yes lets each call of `then` run once without asking again, if it is
  exactly the one you listed. Anything else is asked about as usual.
- Files in `show` are copied as they are now.
- Where nobody can answer, a call with `wait` returns at once.

## Limits

- `then` takes up to 10 calls and does not go with `options`.
- `ask` always reaches the user. Answer a teammate through a channel or a message.

## Reference

### An entry of `then`

A command for `bash`, or the name of a tool and its arguments as JSON:

```json
["git push origin feat/menu", "mcp_call {\"server\": \"mail\", \"tool\": \"send\", \"args\": {\"to\": \"a@example.com\"}}"]
```

A command counts for the same working folder. A new version ends what the yes to an
earlier one allowed.

### The next version

Call `ask` with `id` and everything the new card should hold; only `title` is kept
when you leave it out. The earlier card is marked as replaced.

---
name: ask_user
description: 'Ask the user a free-text question and wait for the answer. Use it whenever you need a fact or decision from the user. Not for a pick-one choice - use show_card.'
category: builtin
tags: [interaction]
---

# ask_user

Puts a question to the user and blocks until they answer.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| question | string | yes | What to ask |
| placeholder | string | no | Hint text inside the empty input box |
| multiline | boolean | no | Offer a multi-line box for a longer answer |
| timeout_s | number | no | Bound the wait; unset waits indefinitely |
| surface | string | no | `chat` (default) or `modal` |

## Behavior

- Where no user can answer, the call returns a no-responder note at once. In a KT
  server the question waits for the user, also while no page is open.
- The wait is unbounded unless `timeout_s` is set.

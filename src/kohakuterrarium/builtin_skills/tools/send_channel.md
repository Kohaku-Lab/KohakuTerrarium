---
name: send_channel
description: 'Say something in a channel, where all members hear it and the user reads along. Use it to discuss, ask and tell. Not for one creature - use group_send.'
category: builtin
tags: [group]
---

# send_channel

Publishes onto a named group channel.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| channel | string | yes | Channel you are allowed to send on |
| message | string | yes | Body to send |
| reply_to | string | no | Id of the message this answers, as shown in its tag |
| decision | boolean | no | True for the message that says what was decided |
| metadata | object | no | Extra data sent along with the message |

## Behavior

- Write what the others need, not that you are done. It is not echoed back to you.
- Those you name with `@name`, whom you answer with `reply_to`, or the only listener
  there is, read it at once; `@all` is everyone. The others read what was said when the
  talk pauses, for a minute or so. So ask and end your turn: that pause wakes you, too.
- A word of the user is read at once by those who talk there, or by all if nobody does.
- Members answer each other directly, by `@name` or `reply_to`, without being called on.
  A discussion ends when one of you says what was decided, with `decision`: one message
  that is clear by itself. The user finds it on the list of decisions.
- `held_for` in the result: it waits for a machine that is away. Do not send it again.

## Reference

`not_named` in the result: an `@` that means nobody who listens now. Who joins under that
name reads it then.
`held_for` names machines that are away; you are told if nobody listens there when they
are back. `not_delivered_to` names those where nobody listens any more.

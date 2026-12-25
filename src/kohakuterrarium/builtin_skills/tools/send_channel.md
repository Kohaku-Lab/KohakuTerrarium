---
name: send_channel
description: 'Send a message to a channel in your group. Use it to broadcast a task or update to every listener. Not for one creature - use group_send.'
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
| reply_to | string | no | Id of the message this answers, as shown in its tag; the start of that message goes along |
| decision | boolean | no | True for the message that says what was decided |
| metadata | object | no | Extra data sent along with the message |

## Behavior

- Broadcast: every listener receives it, and it is not echoed back to you. Write what the
  others need, not that you are done.
- Those you name with `@name`, whom you answer with `reply_to`, or the only listener
  there is, read it at once; `@all` is everyone. The others read it later, together with
  what else is said, unless the channel is set otherwise.
- `not_named` in the result: an `@` that meant nobody who listens there.
- The channels you may send on are listed in your group section. A privileged
  creature sends on every channel of the group, also one that only creatures
  on another machine use.
- Use `decision` when a question of the group is settled: say the outcome in one
  message that is clear by itself. The user and later members find it on the
  list of decisions.
- `held_for` in the result names machines that are away. The message
  waits until they are back, so do not send it again; you are told if
  nobody listens there by then.
- `not_delivered_to` names machines where nobody listens any more.

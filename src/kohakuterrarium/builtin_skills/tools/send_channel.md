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
| reply_to | string | no | Id of the message this answers |
| metadata | object | no | Extra data sent along with the message |

## Behavior

- Broadcast: every listener receives it, and it is not echoed back to you.
- The channels you may send on are listed in your group section.
- `not_confirmed_by` in the result names machines that did not
  confirm the message; creatures there may not have it.

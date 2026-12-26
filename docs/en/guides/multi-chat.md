---
title: Two conversations at once
summary: A second conversation beside the first in the Chat page, what happens to queued messages, and how to reply to one message.
tags:
  - guides
  - chat
---

# Two conversations at once

In a session, the Chat page shows a second conversation beside the
first. Point at a creature or channel in the conversation list and press the
split button on its row, or hold Ctrl (⌘ on a Mac) and click the row. Each
column has its own transcript, scroll position, draft, attachments, model and
queue; `Esc` stops the turn of the column you used last.

- Picking the second conversation in the list lets the two change places.
- The ✕ in the second column's head, or on its row, closes it.
- The choice is remembered per session, in this browser.
- It is offered in windows from 1100 px wide. In a narrower one the second
  column is hidden and comes back with the room. A side view that leaves no
  room for both hides the conversation you are not using until it closes.

## Sending queued messages now

In the composer, each queued message has a **Send now** action beside
Edit and Cancel. It stops that conversation's current reply and sends that
message alone. The others stay queued in their order and follow as usual: at the
next step of the new reply, or after it. Other conversations are not interrupted.
The creature is told which request was cut off, so that it returns to it after
your message or says that it is still open. **Stop** does not say this: it means
that you do not want the work any more.
The button is disabled while that message's cancellation is pending.

Cancelling a queued message puts its text back into the composer input and
focuses it with the caret at the end. When the input already holds text, the
cancelled text is appended on a new line, the same line break Shift+Enter
inserts, so several cancelled messages stack in the order they were cancelled.
The text is put back only when the cancellation is confirmed; a message that
was already sent is not returned.

A message still queued when KT stops or crashes is sent once KT has brought the
session back. When you open the session yourself instead, the message stands above
the input as **not sent**: send it or take it back. So does a message whose page
was closed before KT had it, when you open the session in the same browser again.

## Reply to one message

Reply under a message, yours or the creature's, quotes it over the message box. The cross or `Esc` takes the quote off.
On a phone the button stands with the others: under an answer, and under your own message after a tap on it.

- Select a part of the message first, and only that part is quoted.
- The quote stays above what you sent, also when you edit it or it waits in the queue. A press on it leads to the message,
  however far back it is, and a button leads back. When that answer now shows another version, the page says so.
- The creature reads one line that says which message you mean and how it begins, not the whole message again.
- A command such as `/compact` answers nothing; the quote waits for your next message.

In ktui: [`a` on a picked message](ktui.md#write-and-stop).

## See also

- [Splitting tabs](split-tabs.md): two sessions, or a session and another page, side by side.
- [Pages of a session](frontend-layout.md).

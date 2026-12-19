---
name: todo
description: 'Keep the to-do list of your current work. Use it when a task has several steps, and again each time a step starts or finishes.'
category: builtin
tags: [memory, planning]
---

# todo

Saves the to-do list of the work in progress. While items are open, a short
copy is repeated near the latest message, so the list stays in view in a long
conversation.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| items | array | no | The whole list, replacing the saved one; `[]` clears it. Omit it to read the saved list |
| items[].content | string | yes | One step, up to 300 characters |
| items[].status | string | yes | `pending`, `in_progress` or `completed` |

## Behavior

- Every call sends the complete list: an item left out is removed. If
  several `todo` calls run in the same parallel batch, the last one processed
  wins and replaces the whole list.
- Mark a step `in_progress` when you start it and `completed` when it is done.
- A rejected call says what is wrong and leaves the saved list as it was.
- When every item is `completed` or the list is cleared with `[]`, one short
  final reminder says so; after that no new reminders are attached.
- For notes, findings and other values, use `scratchpad`.

## Limits

- At most 100 items.
- `run_in_background` is not supported; `todo` runs immediately.
- The list belongs to this creature. Sub-agents and other creatures can
  neither read nor change it.

## Reference

### Reminders

A reminder is appended to the last message as `[todo reminder]` followed by one
line per item: `[ ]` pending, `[~]` in progress, `[x]` completed. Each one
records the list as it stood at that message; the latest reminder is current,
including the final `All items are completed.` or `The to-do list is empty.`
copy. A list longer than the plugin's `max_items_shown` is shortened,
unfinished items first, and the reminder says how many items it leaves out.
Reminder placements live in memory for the running process: after resuming a
session or re-enabling the plugin, the next request gets a fresh copy of the
current list immediately.

### Branches

The list follows the conversation. After a regenerate or an edit of an earlier
message it is the one that was current at that point, and returning to the
other branch brings that branch's list back.

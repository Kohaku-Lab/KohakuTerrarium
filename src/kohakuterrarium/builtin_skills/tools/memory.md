---
name: memory
description: 'Your memory: named notes that return word for word after older messages are summarized. Use it when a plan, finding or decision must not get lost.'
category: builtin
tags: [memory]
---

# memory

Long conversations are summarized from time to time, and a summary loses detail.
Your memory does not: after each summary its notes stand behind it word for word.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `write`, `edit`, `read` or `delete` |
| name | string | no | Short name such as `plan`. `read` without it lists the notes |
| content | string | no | The whole text for `write`; for `edit`, what replaces `old` |
| old | string | no | For `edit`: the exact text to replace, found once in the note |
| where | string | no | `session`, or `kept` for a note that later sessions have too |

## Behavior

- Write down what later work depends on: the plan with what is done, decisions
  and their reasons, findings, exact numbers, paths and names.
- Keep one note per subject and update it with `edit` instead of adding another.
- The user sees the notes and can change them. A note someone else changed is
  shown to you before your own `write` or `edit` is accepted.
- A note belongs to this session. With `where: kept` later sessions have it too:
  what stays true, such as how the project is built or what the user prefers.
- What the user should receive is a file or an answer, not a note.

## Reference

- `write` creates a note or replaces its whole text. `edit` with an empty
  `content` removes the old text.
- After a summary about 2,000 tokens of notes return whole, the newest first. A
  longer one returns by its beginning, the others by name and first line; `read`
  gives the full text.
- Without `where` a call finds the note of this session first, then the kept one.
  Writing with `where: kept` moves this session's note of that name there.
- Kept notes are shared, usually by all sessions in the same project folder, and
  follow no branch. When another session changes one, you are told.
- Notes of this session follow the branch of the conversation: when a message is edited or a turn
  is run again, changes made in the replaced turns no longer count.
- Keys in a known format are masked when a note is saved. Note where a key is
  kept instead of the key.
- A sub-agent has this tool only when its own tool list names it, and then works
  on the same notes. `explore`, `critic` and `fork` do not have it.

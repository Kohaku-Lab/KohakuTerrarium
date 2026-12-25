---
name: memory
description: 'Your memory: named notes that return word for word after older messages are summarized. Use it when a plan, finding or decision must not get lost.'
category: builtin
tags: [memory]
---

# memory

Your notes stand word for word behind a summary of older messages.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| action | string | yes | `write`, `edit`, `read` or `delete` |
| name | string | no | Short name such as `plan`. `read` without it lists the notes |
| content | string | no | The whole text; for `edit`, what replaces `old` |
| old | string | no | For `edit`: the exact text to replace, found once |
| find | string | no | For `read`: words to look for in all notes, or in `name` |
| line | integer | no | For `read`: the line of a long note to begin with |
| where | string | no | Default `session`, the work at hand. `kept`: only what later sessions on other work need |

## Behavior

- Write down what later work depends on: the plan and where it stands, decisions
  and reasons, findings, exact numbers, paths, names.
- Keep one note per subject. When a value in it changes, `edit` it: a later change
  told elsewhere holds over a note. After a change you are told which other notes
  still say what you replaced.
- `kept` is for what stays true once this work is done, such as how the project
  is built or what the user prefers. The state of a task is not.
- The user sees and can change the notes. You are shown such a change before your
  own is accepted.
- With others in the group, `where: team` shares a note with all of them.

## Reference

- What the user should receive is a file or an answer, not a note.
- `write` creates a note or replaces its whole text. `edit` with an empty
  `content` removes the old text.
- After a summary about 2,000 tokens of notes return whole, the newest first. A
  longer one returns by its beginning, the others by name and first line; `read`
  gives the text, a long one in parts of about 8,000 tokens.
- `find` gives the lines that have all the words, or else one of them, with the
  number of the line. Kept notes and those of the team come with their date.
- A log or a table that grows belongs into a file; a note says where it is. A kept
  note has at most 1 MB.
- Without `where` a call finds the note of this session first, then that of the
  team, then the kept one. Writing with `where: team` or `kept` moves this
  session's note of that name there. To have a kept note in this session alone,
  write it with `where: session` and delete the kept one.
- A team note is there for every creature of the group and the user, and follows no
  branch. The others are told by name that it changed, and are not woken: to have
  something done at once, send a message. When two groups join and both have a note
  of one name, the later one is renamed, such as `plan-2`.
- Kept notes are shared, usually by all sessions in the same project folder, and
  follow no branch. When another session changes one, you are told.
- Notes of this session follow the branch of the conversation: when a message is edited or a turn
  is run again, changes made in the replaced turns no longer count.
- Keys in a known format are masked when a note is saved. Note where a key is
  kept instead of the key.
- A sub-agent has this tool only when its own tool list names it, and then works
  on the same notes. `explore`, `critic` and `fork` do not have it.

---
name: adjust_view
description: "Change what the user's KT page shows: a tab, the graph beside the chat, only errors. Use it when they ask to see something there."
category: builtin
tags: [interaction, ui]
---

# adjust_view

Shows the user something in the window they wrote their message in. It happens at once;
they see one line that says what changed, with Undo.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| change | string | no | A name the page can change; without it you read what the page shows |
| to | string | with change | One of the values of that name |
| window | integer | no | Only when a result asks which window |

## Behavior

- What can be changed, and to which values, stands beside the message of the user.
- The result says what the page shows afterwards. What can be changed may be more then:
  the filter of the trace is there once the record is open at the trace.
- When the page has come to show something else since the user wrote, nothing changes and
  the result says what it shows. The same call again does it.

## Limits

- Only the window of the message changes, also when others show the same session.
- ktui, chat apps and channels have nothing to change; there, answer in words.

## Reference

### Names

| Name | What it is |
| --- | --- |
| `tab` | the page of the session: `chat`, `graph`, `status`, `workspace`, the views of Debug (`events`, `logs`, `prompt`, `trace`), `settings` |
| `beside_chat` | what stands beside the chat: `canvas`, `graph`, the `screen` a creature works at, or `none` |
| `panel` | the small window over the chat: `usage`, `agents`, `channels`, `memory`, `plugins`, `search`, `drives`, `jobs`, or `none` |
| `record` | the whole record of the session, beside its chat: `overview`, `trace`, `cost`, or `closed` |
| `trace_errors_only` | the filter of the record's trace: `on` or `off` |

A phone has no `beside_chat`, `record` and `workspace`. A name or value that is not there
now is not among those beside the message.

### Results

| Begins with | Meaning |
| --- | --- |
| `Done` | it is shown |
| `The page shows that already` | nothing had to change |
| `Nothing changed` | the rest of the line says why, and what to do |

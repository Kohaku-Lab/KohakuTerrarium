---
name: edit
description: 'Edit one file by unified diff or one search/replace. Use it to apply a patch or a single change. Not for several edits - use multi_edit.'
category: builtin
tags: [file, edit, diff]
---

# edit

Applies either a unified diff or a single exact search/replace to one file.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to edit |
| diff | string | no | Unified diff to apply |
| old | string | no | Exact text to find |
| new | string | no | Replacement text |
| replace_all | boolean | no | Replace every occurrence, default false |

## Behavior

- Supply either `diff`, or `old` plus `new`; supplying neither is an error.
- Diff mode is the only editing path available under text tool-call formats,
  where arguments cannot carry arrays.
- Needs no `read` before: what counts is that the old text is in the file as it
  stands now. When something else changes the file during the call, nothing is written.
- Encoding and line endings of the file stay; write `\n` in `old`, `new` and `diff`.

## Limits

- One file. For several search/replace edits with a failure policy, use
  `multi_edit`.

## Reference

Unified diffs use original-file coordinates, including zero-context insertions.
Hunk line counts, ordered non-overlapping ranges, and exact old content must
match before any write. Multi-file patches are rejected. Standard
`\ No newline at end of file` markers preserve line termination explicitly.

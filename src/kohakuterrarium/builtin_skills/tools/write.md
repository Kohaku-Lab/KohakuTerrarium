---
name: write
description: 'Create a file or replace its contents; read an existing file first. Use it for new files and full rewrites. Not for changing part of a file - use multi_edit.'
category: builtin
tags: [file, io]
---

# write

Writes `content` to `path`, creating parent directories as needed.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to write |
| content | string | yes | Complete new contents |

## Behavior

- An existing file must have been read first; the tool refuses otherwise so a
  blind overwrite cannot discard content you never saw.
- The write replaces the whole file. Preserving part of it means reading,
  composing the full new text, then writing.

## Limits

- Text only. A new file is UTF-8 with the line endings given; an existing one keeps
  its encoding, and its line endings unless the content has `\r\n` of its own.

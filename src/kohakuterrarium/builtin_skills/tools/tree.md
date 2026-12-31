---
name: tree
description: 'List a directory as a tree, respecting .gitignore. Use it to orient in an unfamiliar project. Not for finding a specific file - use glob.'
category: builtin
tags: [search, files]
---

# tree

Renders a directory as an indented tree.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | no | Directory to render; defaults to the working directory |
| depth | integer | no | Maximum depth to descend |
| limit | integer | no | Maximum lines, default 100 |
| hidden | boolean | no | Include dot-prefixed entries, default false |
| gitignore | boolean | no | Follow .gitignore rules, default true |

## Behavior

- `.gitignore` and common noise directories are excluded, so the output
  reflects the project rather than its build artifacts.
- Folders are opened level by level until `limit` lines are used, so every top folder
  is seen; `... N more` stands where entries are missing.
- A linked folder is listed under its link, unless it leads to a folder above it.

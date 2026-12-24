---
name: multi_edit
description: 'Apply ordered exact search/replace edits to one file. Use it to change a file in one or more places. Not for whole-file rewrites - use write.'
category: builtin
tags: [file, edit]
---

# multi_edit

Applies each edit in order to a single file; edit N sees the file as edit N-1
left it.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to edit |
| edits | array | yes | Ordered `{old, new, replace_all?}` objects |
| strict | boolean | no | Default true. Any failure leaves the file untouched |
| best_effort | boolean | no | Apply what matches, skip failures. Rejects strict=true |

```json
{
  "path": "src/foo.py",
  "edits": [
    { "old": "class OldName", "new": "class NewName" },
    { "old": "OldName(", "new": "NewName(", "replace_all": true }
  ]
}
```

## Behavior

- Matching is exact: whitespace, indentation, punctuation, and case all count.
- An edit fails when `old` is absent, or appears more than once without
  `replace_all`. The error shows the closest place to copy.
- The three policies differ only in what reaches disk after a failure:
  **strict** writes nothing, **partial** (`strict=false`) writes the edits
  before the first failure, **best_effort** writes every edit that matched.
- Requires a prior `read`; re-read after any external modification.
- Encoding and line endings of the file stay; write `\n` in `old` and `new`.

## Limits

- One file, exact strings only. No regex, no unified diff.
- `old` must be non-empty; `new` may be empty to delete.
- Binary files are rejected.

## Reference

### Output format

The changed places with their line numbers. Long runs of lines and long lines are
shortened there, never in the file.

```text
Edited src/foo.py
edit[1]: 7 replacements

@@ -12,3 +12,3 @@
 import os
-class OldName:
+class NewName:
     x = 1
```

The error names every edit that failed, with the closest place in the file:

```text
Nothing was changed.
edit[1]: old is not in the file; with other spaces, as it stands there:
    40→    def size(self):
```

### Edge cases

- `old == new` is a permitted no-op.
- A run whose net effect is identical to the original still succeeds.
- `strict=true` with `best_effort=true` is rejected outright.

---
name: skill
description: 'Use it to browse or search skills, or load one by name and follow its instructions. Not for preview only - use info.'
category: builtin
tags: [skills]
---

# skill

Browse, search, or load a procedural skill. `name` returns the full body;
without `name`, list or search discoverable metadata without loading bodies.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| name | string | no | Skill name to invoke |
| arguments | string | no | Text passed through to the invoked skill |
| query | string | no | Search names and descriptions; all words must match |
| offset | integer | no | Result start, default 0 |
| limit | integer | no | Results per page, default 10, maximum 50 |

## Behavior

- With `name`, return that skill's body plus optional `arguments`. Explicit
  invocation also works for skills hidden from model discovery.
- With `query`, search model-discoverable skill names and descriptions
  (case-insensitive substring; every word must match). Exact name matches
  rank first. Results never load skill bodies.
- `name` and `query` conflict; `arguments` requires `name`.
- Without `name` or `query`, browse all model-discoverable skills.
- Discovery covers enabled skills not hidden from model invocation.
- Each entry is one line with the full name and a capped one-line
  description. Results include the total and a `Next page` call while more
  remain.

## Output

- Results include a `Next page:` line with `offset`, `limit`, and a bounded
  `query` echo or same-query instruction when searching.

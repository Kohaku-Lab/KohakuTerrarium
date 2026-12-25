---
name: glob
description: 'Find files by path pattern, newest first. Use it when you know part of a name or the extension. Not for searching file contents - use grep.'
category: builtin
tags: [search, files]
---

# glob

Matches paths against a glob pattern and returns them sorted by modification
time, newest first.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| pattern | string | yes | Glob such as `**/*.py` or `*.{md,txt}`; may begin with a whole path |
| path | string | no | Directory to search from; defaults to the working directory |
| limit | integer | no | Maximum paths to return, default 100 |
| gitignore | boolean | no | Follow scoped `.gitignore` rules; default true. Set false to disable this filtering |

## Behavior

- Paths start in the working directory, or are absolute outside it: use them as
  they stand.
- `gitignore=false` disables only `.gitignore` filtering. Recursive traversal
  still skips dot-prefixed entries and built-in dependency/cache directories.

## Limits

- Matches paths only. Finding text inside files is `grep`.

## Reference

`.gitignore` rules count for each folder, with anchored paths, nested overrides and `!`
re-inclusion; an excluded parent must be re-included before its children can be found.
Ancestor rules are read up to the nearest repository root; outside a repository, rules
start at the folder of the search. Git's index, global excludes and
`.git/info/exclude` are not consulted.

### Output format

One path per line. A long list from one deep folder names that folder once, in its first line, and every
path below starts with `.../` in its place:

```
.../ = packages/app/src/components/settings/
.../dialogs/reset.py
```

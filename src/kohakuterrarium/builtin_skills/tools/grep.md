---
name: grep
description: 'Search file contents by regex. Use it to find where something is defined, used or mentioned. Not for finding files by name - use glob.'
category: builtin
tags: [search, content]
---

# grep

Searches file contents with Python regular expressions and returns matching
lines with their paths and line numbers.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| pattern | string | yes | Python regex |
| path | string | no | Directory or file to search; defaults to the working directory |
| glob | string | no | File filter, e.g. `**/*.py` |
| limit | integer | no | Maximum matches; must be positive, default 50 |
| ignore_case | boolean | no | Case-insensitive match |
| gitignore | boolean | no | Follow scoped `.gitignore` rules; default true. Set false to include paths excluded by those rules |
| timeout | number | no | Seconds to search, default 60; 0 for no limit |

## Behavior

- Directory searches respect `.gitignore`; `gitignore=false` disables those
  rules, not hidden-item or built-in directory exclusions. An explicitly
  addressed single file bypasses directory filtering.
- Python `re` syntax, not ripgrep or shell grep; escape `(`, `[`, and `.`.
- Binary files are skipped.
- Paths start in the working directory, or are absolute outside it: use them as
  they stand.
- Search stops when `limit` matches have been collected, including within a
  single file. The output then says more matches may exist: narrow the pattern
  or file filter.

## Limits

- Of a line over 500 characters only the part around the match is shown.

## Reference

### Ignore rules

Recursive and non-recursive file filters apply directory-scoped `.gitignore`
rules. Ancestors are loaded up to the nearest repository root; outside a
repository, rules start at the requested search directory. Anchored paths,
nested overrides and `!` re-inclusion are supported. An excluded parent must
be re-included before its children can be searched.

`gitignore=false` only disables `.gitignore` filtering. Recursive traversal
still skips dot-prefixed entries and built-in dependency/cache directories.
Git's index, global excludes and `.git/info/exclude` are not consulted, so a
tracked file can still match a search ignore rule.

### Folders and links

Each folder is searched once. One that a link leads to is searched at its own place
when that is below `path`, else under the link. A search from `/` leaves out `/proc`
and `/sys`; name one as `path` to search it.

After `timeout` the result holds what was found so far and names the folders that
were not searched to the end.

### Output format

```
src/main.py:10: def main():
src/utils.py:25: def helper(x):

(2 matches in 2 of 15 files)
```

With one file as `path` the lines carry only their number, and the last line
names the file:

```
10: def main():

(1 matches in src/main.py)
```

A long list from one deep folder names that folder once, in its first line, and every
path below starts with `.../` in its place:

```
.../ = packages/app/src/components/settings/
.../dialogs/reset.py:7: def reset():
```

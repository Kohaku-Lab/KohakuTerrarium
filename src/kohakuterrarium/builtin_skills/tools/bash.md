---
name: bash
description: 'Run a shell command. Use it for builds, tests, git, installs and process control. Not for reading or editing files - use read, glob, grep, multi_edit.'
category: builtin
tags: [shell, command, system]
---

# bash

Runs a command and returns its combined output and exit status.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| command | string | yes | Command to run |
| type | string | no | Shell: bash (default), zsh, sh, fish, pwsh, powershell |
| timeout | number | no | End it after it ran this many seconds; 0 = never |
| allow_concurrent | boolean | no | Skip the serial lock when this call is safe to parallelize |
| run_in_background | boolean | no | Return immediately; the result arrives in a later turn |

## Behavior

- Commands run through bash on every platform unless `type` says otherwise;
  the ambient `$SHELL` is not consulted.
- Without `timeout`, a command still running after 60 seconds goes on in the
  background; its result arrives in a later turn. (In a sub-agent it ends.)
- A command has no input: a program that asks gets the end of it at once.
  Answer in the command: `git commit -m …`, `npm init -y`, `echo y | …`.
- Until it exits, a command holds the lock that `bash`, `write`, `edit` and
  `multi_edit` calls share, in the background too. Reads do not wait for it.
- A call that waits 60 seconds for the lock does not start and names the job that
  holds it: wait, or end that job with `stop_task`.
- Set `allow_concurrent=true` on independent commands and long-running servers.
  Keep the lock for edits and builds that use the same files.

## Reference

### Shell resolution order

1. `KT_<SHELL>_PATH`, e.g. `KT_BASH_PATH`
2. `KT_SHELL_PATH`
3. Platform discovery

### What a command leaves running

A program that is still running when its command has finished goes on, such as a
server started with `&`. A stop or a `timeout` ends the command and everything
it started.

### Missing shells

If the requested shell is missing, the error names the shells that are
installed.

### Chaining

Separate calls still serialize by default. To run independent commands in
parallel, set `allow_concurrent=true` on each call. Chain with
`&&` when a later command depends on an earlier one, `;` when failure is
acceptable.

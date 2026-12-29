---
name: bash
description: 'Run a shell command. Use it for builds, tests, git, installs, process control. Not for reading or editing files (cat, sed) - use read, glob, grep, multi_edit.'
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
| run_in_background | boolean | no | For a server or a long command: go on once it has started |

## Behavior

- Commands run through bash on every platform unless `type` says otherwise;
  the ambient `$SHELL` is not consulted.
- With `run_in_background=true` you get the job id and what it printed in its
  first three seconds. `stop_task` ends it.
- Without `timeout`, a command moves there by itself after 60 seconds. (In a
  sub-agent it ends.)
- A command has no input. Answer in the command: `npm init -y`, `echo y | …`.
- Of more than 32 KB of output you get both ends and the file with all of it.

## Reference

### Shell resolution order

1. `KT_<SHELL>_PATH`, e.g. `KT_BASH_PATH`
2. `KT_SHELL_PATH`
3. Platform discovery

### What a command leaves running

A program that is still running when its command has finished goes on, such as a
server started with `&`. A stop or a `timeout` ends the command and everything
it started.

### On Windows

A program that a script starts with `creationflags=subprocess.CREATE_NO_WINDOW`
opens no window and may outlive the script. With `DETACHED_PROCESS` some, such as
the `python` of a venv, open a console window on the user's desktop. A server or
a long command needs no script for it: use `run_in_background`.
In PowerShell, `Start-Process` takes `-WindowStyle Hidden`.

### Missing shells

If the requested shell is missing, the error names the shells that are
installed.

### Chaining

Separate calls of one answer run one after the other, also when an earlier one
fails. Chain with `&&` when a later command depends on an earlier one, `;` when
failure is acceptable. To run independent commands side by side, set
`run_in_background` on them.

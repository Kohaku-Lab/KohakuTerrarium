---
name: python
description: 'Run a Python snippet and return its stdout. Use it for computation, data munging and quick checks. Not for shell pipelines - use bash.'
category: builtin
tags: [shell, system]
---

# python

Executes a Python snippet in a subprocess and returns whatever it prints.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| code | string | yes | Python source to run |
| timeout | number | no | End the code after this many seconds; 0 = never |
| run_in_background | boolean | no | For long work: go on once it has started |

## Behavior

- What is printed and errors come back, so a value you want to see must be printed.
- Without `timeout`, code still running after 60 seconds goes on in the
  background and its result arrives in a later turn.
- With `run_in_background=true` you get, after about three seconds, the job id,
  what it printed so far and the file that collects the rest.
- Of more than 32 KB of output you get the beginning and the end, and the file
  that holds all of it.
- There is no input: `input()` raises `EOFError`.
- Each call is a fresh process; nothing persists between calls.

---
name: python
description: 'Run a Python snippet and return its stdout. Use it for computation, data munging and quick checks. Not for shell pipelines - use bash.'
category: builtin
tags: [shell, system]
---

# python

Executes a Python snippet in a process of its own and returns whatever it prints.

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

## Reference

### On Windows

A program that a script starts with `creationflags=subprocess.CREATE_NO_WINDOW`
opens no window and may outlive the script. With `DETACHED_PROCESS` some, such as
the `python` of a venv, open a console window on the user's desktop. A server or
a long command needs no script for it: use `run_in_background`.

### In the app on a phone

- A call is a process of its own there too; code that crashes or never ends leaves KT and
  the other calls alone. Up to four run at once, further ones wait for one of them.
- NumPy and the other libraries of the app are there. There is no `pip` and no `python`
  program, so `subprocess` cannot start another Python.
- `from java import jclass` reaches the classes of Android. The application context, and
  through it sensors and system services, is
  `jclass("com.chaquo.python.Python").getPlatform().getApplication()`. The skill `android`
  has code that works for sensors, PDF, pictures, video and alarms.
- A callback of Android comes on the main thread, which is free while the code waits.
  The code itself runs on a thread of its own.
- When Android gives the app no process, for example without memory, the result says so
  and the code was not run.

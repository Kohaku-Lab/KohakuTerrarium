# computer/: a creature works at a screen

A creature sees a screen and works at it with mouse, keyboard and scripts. Where
that screen is, the user chooses: `computer.json` in the config folder holds the
chosen places, for every creature. Without a place no creature has the tools.

| Part | What it is |
| --- | --- |
| `places/protocol.py` | `Place` (state, set up, open, stop, remove) and `Screen` (picture, windows, words, perform) |
| `places/known.py` | the places of this version |
| `places/setup.py` | setting a place up: once at a time, its stage, its last failure |
| `places/holds.py` | who has a place that exists once for the whole computer |
| `steps/` | reading, checking and doing a list of steps; conditions |
| `session/session.py` | one creature at one desk: `look`, `do`, stopping and starting over |
| `session/control.py` | who has mouse and keyboard, the user or the creature |
| `session/panel.py` | the user's side: live picture, take-over, input |
| `desks.py` | the desks that are kept, whose they are now, and deleting those of a session |
| `linux/` | the Linux screen; `hand/` runs beside it, `system/` is the recipe of the desktop; the places are `docker/`, `wsl/` and `direct/` |
| `settings.py`, `access.py` | the user's choice; how a tool finds the session |

The package imports only `errors` and `utils` (`scripts/dep_graph.py`). The
tools are in `builtins/tools/computer/`, the plugin that owns the sessions in
`builtins/plugins/computer/`, the stream to the panel in
`studio/node/attach/screen.py` and `api/ws/screen.py`. The settings are
`studio/node/computer.py` and `api/routes/identity/computer.py`; they belong to one
machine, and the route takes `node` for a connected one.

## A new place

Write a `Place` and a `Screen`, and add the place to `places/known.py`. Lists of
steps, waiting, checks, the live view and take-over need nothing further.
`Features.steps` names the kinds of steps the screen can do; `Features.shared`
marks a place that only one creature can use at a time.

## The Linux places

| Place | A desk is | Apart from the user's files | New programs |
| --- | --- | --- | --- |
| `linux.docker` | a container | yes; the project folder is `/work` | `sudo apt-get install`, in this desk |
| `linux.wsl` | a layer over one WSL distribution of our own | yes; the project folder is `/work` | the same |
| `linux.direct` | a virtual screen and a home folder | no | those of the computer |

`linux.wsl` never touches the user's distributions. `system/desk.sh` starts a desk with
its own mounts, processes and name, six device files, and without the rights to
mount, to make devices or to see other desks; `sudo` inside has no more than that.
The distribution mounts no Windows drive and starts no Windows program. Commands
run with an empty environment, because the one WSL gives names the user's own
desktop, where a program would then open its window. WSL is no wall against a
program that attacks the Linux kernel.

`linux.direct` gives programs only a few variables of KohakuTerrarium's environment, so
that they see no keys. It cannot keep a desk from the network and refuses instead.

## The program beside a Linux screen

`linux/hand/` is copied into the desktop and started there with
`python3 -m kohakuterrarium.computer.linux.hand`. It reads one JSON request per
line and answers with one line. It imports only the standard library, Pillow and
python-xlib, because nothing else of KohakuTerrarium is in the desktop.

## Rules

- A list is checked as a whole before its first step.
- A list ends at a failed step, wait or check, at an unexpected window, and when
  the user takes over. Lists written in the same answer after it are not done.
- The first point of a list is compared with the creature's last picture; the
  list is refused only where the screen changed there.
- The user's take-over ends by itself: offered after three minutes without
  input, done after five, and ten seconds after the panel is gone.
- A desktop keeps its files and programs until it is reset. The one of a session
  that is not saved is removed with its creature.

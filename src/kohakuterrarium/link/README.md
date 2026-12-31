# link

`kt-link`: the command with which an agent outside KT, such as Claude Code or Codex, takes
part in a session or manages the whole KT.

| Module | What it holds |
|--------|---------------|
| `client/` | the command; it speaks to a running server over HTTP |
| `one_file.py` | the parts of `client/` as one file, which a machine without KT downloads |
| `lines.py` | the text the user pastes into the chat with that agent |

The parts of `client/`, each using only those above it:

| Module | What it holds |
|--------|---------------|
| `texts.py`, `server.py`, `files.py` | what the agent is told; a request; files that several commands use at once |
| `program.py` | the program of the agent, found among the processes, and the folder it was started in |
| `hooks.py` | the hooks in the settings of Claude Code |
| `seats.py` | the seats of this machine's agents, one file each |
| `printing.py`, `news.py` | what is printed; what was not read yet |
| `waking.py` | waiting, and waking Claude Code or Codex |
| `joining.py`, `asking.py`, `talking.py`, `fetching.py` | the commands; the last copies the files of a message to the agent |
| `command_line.py` | their words and arguments; `__main__.py` starts it |

A part names what it takes from another with `from ... import ...`, and no two have a name
in common at their top, so that they can become one file. They import only Python's own
library, and little of it, because the agent starts it again for every message. The
other end is `external/` for a session and `studio/symbionts/` for the whole KT.

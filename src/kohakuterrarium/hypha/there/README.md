# there

What runs at the other place. Nothing of it is installed: `boot.py` is executed as text by
a Python there, imports from the line, and `hand.py` answers KT until the line closes.

| File | What it does |
|---|---|
| `boot.py` | the importer that asks KT for modules; keeps the pipes of the line for itself |
| `hand.py` | reads frames, runs calls and streams, stops them, ends with the line |
| `calls.py` | one call of a tool: its class, its surroundings, its result as plain data |
| `state.py` | what a creature did here: the files it read, its guard |
| `files.py` | pieces of files for KT: fetch, put, follow |
| `streams.py` | two-way streams: a connection to a port, a terminal, a watch |

A module here imports only what plain Python has, `yaml`, `aiofiles` and KT itself. No
bytecode, setting or key of KT comes here.

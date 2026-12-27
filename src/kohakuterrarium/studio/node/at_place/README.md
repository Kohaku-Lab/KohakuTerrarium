# `studio.node.at_place`: the page at the place a creature works at

| File | What it does |
|---|---|
| `places.py` | `places.*`: whether a place answers, containers, machines that call, sending a creature to a place |
| `files.py` | `place.*`: tree, open, save, changes, undo, upload and download of a place |
| `streams.py` | the terminal, the watch on a folder and the `!` lines |
| `there/` | what runs at the other place for these; sent there like the tools |

Every operation runs where the creature lives, since the line starts from there.

# `hypha`: a creature that lives here and works at another place

The creature, its conversation and the keys stay in this process. Its tools run on another
computer: the tool classes of KT are sent there as text, into the memory of a Python that the
line starts. Nothing is installed there. How it works as a whole:
[`docs/en/dev/hypha.md`](../../../docs/en/dev/hypha.md).

| File | What it does |
|---|---|
| `place.py` | `Place`, and the text that names it (`user@host:/folder`, `container:NAME`, ...) |
| `saved.py` | the places a user saved, in `<config>/hypha/places.json` |
| `opening.py` | hands for a creature whose config says `works_at` |
| `hands.py` | `Hands`: what an executor asks; each call runs there, here, or is refused |
| `carrying.py` | the part of `Hands` that brings files here and there |
| `works.py` | the word a tool says: `there`, `here`, `here_with_files`, `off` |
| `pool.py` | one line to each place, shared by all who work there; connecting again |
| `link.py`, `frames.py` | calls, streams and events on a line |
| `received.py` | the shape of each answer; what does not fit it falls away |
| `code.py` | the modules that travel |
| `reads.py`, `project.py`, `mirror.py`, `media.py`, `web.py` | what the creature has read; its project files for the prompt; output while a command runs; pictures and documents; requests that go out over there |
| `told.py` | the paragraph in the prompt |
| `errors.py`, `words.py` | why a place is not reached, and that in the languages of the terminal |

| Folder | What it does |
|---|---|
| `lines/` | the ways to a place: `ssh`, `docker exec`, a machine that called; a Python brought there |
| `calling/` | codes, and the script of a machine that calls KT |
| `there/` | what runs at the other place |

`hands` is a field of the executor and no plugin: a hook that fails is passed over, and the
command would run here. A creature without a place has `None` there and pays one comparison.

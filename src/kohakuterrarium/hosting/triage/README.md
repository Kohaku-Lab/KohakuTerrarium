# hosting/triage

`kt triage`: writes down what this KT is, and starts Claude Code, Codex or Antigravity with it.

| File | Description |
| --- | --- |
| `triage.py` | The command: write the folder, choose the agent, give it the terminal, and say how to go on by hand |
| `folder.py` | The folder below `<config folder>/triage/` with `context.md` (facts, paths, what is never read) and the playbook; a temporary folder when the config folder cannot be written |
| `agents.py` | The three agents, which of them is on PATH, and how each is started |
| `PLAYBOOK.md` | What the agent is told to do. A running `kt triage` also reads the one on `main` of the repository, at this path |
| `options.py` | `--agent` and `--model` |
| `alone.py` | The command for an install that is not whole; `doors.py` goes there when the rest of KT cannot be imported |
| `words.py` | What it says, in every language |

Everything here needs Python's own library and modules of KT that need no more, so it works
when a library of KT is missing. The secret places come from `SECRET_PLACES` in `utils/file/private.py`.

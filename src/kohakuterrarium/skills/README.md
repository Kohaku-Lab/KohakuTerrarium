# skills

Skills: folders with a `SKILL.md` that tell a model how to do something. They come from
the user (the KT folder, also the one `KT_CONFIG_DIR` names), the project, packages, the
creature and the app KT runs in (`KT_APP_SKILLS`: what a phone can do,
`hosting/on_phone/skills/`); the nearer place wins.

| Module | What it holds |
|--------|---------------|
| `discovery.py`, `paths.py` | finding skills, and which files of the working folder one of them is for |
| `registry.py`, `settings.py` | the skills of a session and which are on; which folders a creature reads |
| `index.py` | the list of skills in the system prompt, of limited size |
| `hints.py` | telling the model of a skill when it touches files the skill is for |
| `search.py` | browsing and searching without loading the texts |
| `user_slash.py`, `command.py` | `/<skill>` typed by the user; the command of creatures with a text format |

The texts about built-in tools are something else: `builtin_skills/`.

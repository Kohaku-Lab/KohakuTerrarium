# link

`kt-link`: the command with which an agent outside KT, such as Claude Code or Codex, takes
part in a session or manages the whole KT.

| Module | What it holds |
|--------|---------------|
| `client.py` | the command; it speaks to a running server over HTTP |
| `lines.py` | the text the user pastes into the chat with that agent |

It imports hardly anything, because the agent starts it again for every message. The
other end is `external/` for a session and `studio/symbionts/` for the whole KT.

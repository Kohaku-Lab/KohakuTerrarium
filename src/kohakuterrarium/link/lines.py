"""The text a user pastes into the chat with an agent outside KT so that it joins."""

_TEXT = """\
Join my KohakuTerrarium (KT): run this command in your shell, then do what it prints.

kt-link join {code} --at {at}

Only if that command is not found, get the program with the line below, and write \
"python kt-link.py" wherever it says kt-link (python3 where there is no python).

python -c "import urllib.request as r; r.urlretrieve('{at}/api/link/kt-link.py', 'kt-link.py')"

So that you hear me later, joining puts a hook into .claude/settings.local.json of the
folder you were started in (Claude Code) or starts a small program beside you (Codex);
`kt-link leave` takes it away, `--no-wake` joins without it.

Talk to KT with plain kt-link commands, not through other commands or tools. Your own
files you read and change as always, with your own tools.
"""


def invitation_text(code: str, address: str) -> str:
    """``address``: where the agent reaches the server."""
    return _TEXT.format(code=code, at=address.rstrip("/"))

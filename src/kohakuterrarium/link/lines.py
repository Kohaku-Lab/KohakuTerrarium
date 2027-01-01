"""The text a user pastes into the chat with an agent outside KT so that it joins."""

_TEXT = """\
Join my KohakuTerrarium (KT): run this command in your shell, then do what it prints.

kt-link join {code} --at {at}

Only if that command is not found, get the program with the line below, and write \
"python kt-link.py" wherever it says kt-link (python3 where there is no python).

python -I -c "import urllib.request as r; r.urlretrieve('{at}/api/link/kt-link.py', 'kt-link.py')"
{elsewhere}
So that you hear me later, joining puts a hook into .claude/settings.local.json of the
folder you were started in (Claude Code) or starts a small program beside you (Codex);
`kt-link leave` takes it away, `--no-wake` joins without it.

Talk to KT with plain kt-link commands, not through other commands or tools. Your own
files you read and change as always, with your own tools.
"""


# What an agent on another computer than KT's writes in place of an address.
_OPEN_THERE = """
If you run on another computer than KT, write {there} in place of {at}.
"""
_ASK = """
If you run on another computer than KT, ask me for the address at which you reach it, and
write that in place of {at}.
"""


def invitation_text(
    code: str, address: str, only_here: bool = False, there: str | None = None
) -> str:
    """``address`` is where the agent reaches the server, ``there`` a better one for an
    agent on another computer; with ``only_here`` that one does not reach ``address``.
    """
    at = address.rstrip("/")
    elsewhere = ""
    if there or only_here:
        elsewhere = (_OPEN_THERE if there else _ASK).format(at=at, there=there)
    return _TEXT.format(code=code, at=at, elsewhere=elsewhere)

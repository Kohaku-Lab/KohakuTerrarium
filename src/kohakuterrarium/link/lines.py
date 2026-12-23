"""The text a user pastes into the chat with an agent outside KT so that it joins."""

_TEXT = """\
Join my KohakuTerrarium (KT) with this command, then do what it prints:

kt-link join {code} --at {at}

If your shell has no kt-link command, get the program first and write "python kt-link.py" \
wherever it says kt-link (python3 where there is no python):

python -c "import urllib.request as r; r.urlretrieve('{at}/api/link/kt-link.py', 'kt-link.py')"
"""


def invitation_text(code: str, address: str) -> str:
    """``address``: where the agent reaches the server."""
    return _TEXT.format(code=code, at=address.rstrip("/"))

"""Names of the copies of session files sent to a machine that resumes them."""

import re
from pathlib import Path

STAGING_FOLDER = "resume"
_STAGED = re.compile(r"[0-9a-f]{32}-(?=.)")


def staged_path(token: str, name: str) -> str:
    """Where file ``name`` goes below the receiver's config folder.

    ``token``, a UUID in hex, gives each copy a folder of its own, so that its
    artifacts keep the address they have in the history.
    """
    return f"{STAGING_FOLDER}/{token}/{name}"


def sent_name(path: str | Path) -> str:
    """The file name of a session file, for a staged copy the name it was sent under.

    Copies of older versions lie beside each other with their token in the name.
    """
    # A path of another machine may be written the way of another system.
    *_, folder, name = ("", *re.split(r"[\\/]", str(path)))
    return _STAGED.sub("", name, count=1) if folder == STAGING_FOLDER else name

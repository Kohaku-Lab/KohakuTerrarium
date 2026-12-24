"""Folders for temporary files."""

import getpass
import hashlib
import tempfile
from pathlib import Path


def user_temp_folder(name: str) -> Path:
    """The folder ``name`` of this user in the temporary folder, which users may share.

    It need not be there yet. Every process of the user gets the same one.
    """
    try:
        user = getpass.getuser()
    except (KeyError, OSError, ImportError):
        user = "user"
    whose = hashlib.sha256(user.encode()).hexdigest()[:8]
    return Path(tempfile.gettempdir()) / f"kohakuterrarium-{name}-{whose}"

"""Names of the copies of session files sent to a machine that resumes them."""

import re
from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.session.files import is_session_database
from kohakuterrarium.utils.config_dir import config_dir

STAGING_FOLDER = "resume"
# In the folder of a copy whose machine sent all of it back; holds its session id.
_SENT = ".sent"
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


def staging_folder_of(path: str | Path) -> Path | None:
    """The folder that was made for the copy at ``path``; None for any other file."""
    folder = Path(path).resolve().parent
    return folder if folder.parent == _staging() else None


def mark_sent(folder: Path, session_id: str) -> None:
    """Note that nothing of the copy in ``folder`` is missing where it came from."""
    (folder / _SENT).write_text(session_id, encoding="utf-8")


def sent_copies(session_id: str) -> list[Path]:
    """The folders of this machine's copies of a session that :func:`mark_sent` noted."""
    return _marked({session_id})


def without_file(session_ids: Collection[str]) -> list[Path]:
    """Those folders of older copies that hold only pictures and other files."""
    return [
        folder
        for folder in _marked(session_ids)
        if not any(is_session_database(one.name) for one in folder.iterdir())
    ]


def _marked(session_ids: Collection[str]) -> list[Path]:
    found = []
    for note in _staging().glob(f"*/{_SENT}"):
        try:
            if note.read_text(encoding="utf-8") in session_ids:
                found.append(note.parent)
        except (OSError, UnicodeDecodeError):
            continue
    return found


def _staging() -> Path:
    return (config_dir() / STAGING_FOLDER).resolve()

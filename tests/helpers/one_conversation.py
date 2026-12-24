"""Check that a session is one conversation, however many copies of it are saved."""

from pathlib import Path

from kohakuterrarium.session.files import is_session_file_name, normalize_session_stem
from kohakuterrarium.session.readonly.reader import SessionReader


def _said(path: Path) -> list[str]:
    """What the user said in a session file; nothing when it cannot be read."""
    try:
        with SessionReader(path) as reader:
            return [
                str(event["content"])
                for agent in reader.agents
                for event in reader.events(agent)
                if event["type"] == "user_message"
            ]
    except Exception:
        return []


def assert_one_conversation(said: list[str], *folders: Path) -> None:
    """The session files of one machine are copies of one session, one of them whole.

    A copy may be older; one that goes on otherwise is a second conversation.
    """
    files = [
        path
        for folder in folders
        for path in folder.rglob("*.kohakutr*")
        if path.is_file() and is_session_file_name(path.name)
    ]
    copies = {str(path): _said(path) for path in files}
    assert len({normalize_session_stem(path) for path in files}) == 1, copies
    assert all(one == said[: len(one)] for one in copies.values()), copies
    assert said in copies.values(), copies


__all__ = ["assert_one_conversation"]

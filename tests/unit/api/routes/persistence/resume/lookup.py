"""Replace the saved-session lookup of the resume routes."""

from kohakuterrarium.api.caller import session_folders
from kohakuterrarium.api.routes.persistence.resume import resume


def patch_session_lookup(monkeypatch, resolve) -> None:
    """Use ``resolve(name, session_dir)`` for the named session and its members."""
    monkeypatch.setattr(session_folders, "resolve_session_path", _any_match(resolve))
    monkeypatch.setattr(resume, "resolve_session_path_in", resolve)


def _any_match(resolve):
    return lambda name, folder, partial=True: resolve(name, folder)

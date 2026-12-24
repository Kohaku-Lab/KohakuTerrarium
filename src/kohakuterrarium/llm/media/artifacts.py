"""Resolve provider media references in a session, else in the saved sessions."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.media.reference import (
    artifact_reference,
    current_media_session_path,
    prepare_image_urls,
    open_file_path,
    resolve_media_url,
    session_media_path,
)
from kohakuterrarium.llm.media.reference import (
    file_reference_path as file_reference_path,
)
from kohakuterrarium.llm.media.sounds import with_sound_data
from kohakuterrarium.session.store.records.artifacts import (
    resolve_artifact_file,
    saved_artifacts,
)
from kohakuterrarium.utils.config_dir import saved_sessions_dir


def _local_media_path(url: str) -> Path | None:
    """Locate a file reference or an artifact of a saved session."""
    file_path = open_file_path(url)
    if file_path is not None:
        return file_path
    reference = artifact_reference(url)
    if reference is None:
        return None
    namespace, filename = reference
    folder = saved_artifacts(namespace, saved_sessions_dir())
    if folder is None:
        raise NotFoundError("session artifacts not found")
    return resolve_artifact_file(folder, filename)


def resolve_artifact_url(url: str, *, session_path: str | Path | None = None) -> str:
    """Inline a local reference, preserving its original URL on failure."""
    return resolve_media_url(url, _paths_of(session_path))


def _paths_of(session_path: str | Path | None) -> Callable[[str], Path | None]:
    """What finds local media for this session, the bound one or a saved one."""
    session_path = session_path or current_media_session_path()
    if session_path is None:
        return _local_media_path
    return partial(session_media_path, session_path=Path(session_path))


def resolve_message_image_urls(
    messages: list[dict[str, Any]], *, session_path: str | Path | None = None
) -> list[dict[str, Any]]:
    """Prepare effective image blocks, rejecting unavailable required local media."""
    return prepare_image_urls(messages, _paths_of(session_path))


def resolve_message_sounds(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put the content of given sounds into a request (blocking)."""
    return with_sound_data(messages, _paths_of(None))

"""Delete sessions on a machine whose KohakuTerrarium has no operation for it.

Such a machine still lists and deletes files below its settings folder.
"""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.session.resume.staged import STAGING_FOLDER, sent_name
from kohakuterrarium.studio.persistence.viewer.paths import is_session_file_name

_SECONDS = 60.0
_SCOPE = "config://"
_FOLDERS = ("sessions", STAGING_FOLDER)


async def delete_there(
    host: Any, node: str, session_ids: Collection[str], *, artifacts: bool
) -> bool:
    """Stop these sessions on ``node`` and delete their files.

    False when their files are not in the usual folders of that machine.
    """
    found: list[str] = []
    for folder in _FOLDERS:
        answer = await _ask(host, node, "files", "list", {"path": folder})
        for entry in answer.get("entries", ()):
            path = f"{folder}/{entry['name']}"
            found.append(path)
            if folder == STAGING_FOLDER and entry["is_dir"]:
                inside = await _ask(host, node, "files", "list", {"path": path})
                found += [f"{path}/{one['name']}" for one in inside.get("entries", ())]
    files = [path for path in found if _session_of(path) in session_ids]
    if not any(is_session_file_name(path) for path in files):
        return False
    for session_id in session_ids:
        await _ask(host, node, "session", "unload", {"graph_id": session_id})
    # The session file comes before the files that SQLite keeps beside it.
    for path in sorted(files):
        if path.endswith(".artifacts") and not artifacts:
            continue
        answer = await _ask(host, node, "files", "delete", {"path": path})
        if (error := _message(answer)) and "no such path" not in error:
            raise KTError(f"{path!r} was not deleted on {node!r}: {error}")
    return True


def _session_of(path: str) -> str:
    """The session a file belongs to, empty when it is none of a session."""
    name = sent_name(path)
    for ending in (".artifacts", ".kohakutr"):
        stem, mark, _rest = name.partition(ending)
        if mark:
            return stem
    return ""


async def _ask(
    host: Any, node: str, adapter: str, type_: str, body: dict[str, Any]
) -> dict[str, Any]:
    if adapter == "files":
        body = {"scope": _SCOPE, **body}
    answer = await host.request(
        to_node=node,
        namespace=f"terrarium.{adapter}",
        type=type_,
        body=body,
        timeout=_SECONDS,
    )
    return answer if isinstance(answer, dict) else {}


def _message(answer: dict[str, Any]) -> str:
    error = answer.get("error")
    return str(error.get("message") if isinstance(error, dict) else error or "")


__all__ = ["delete_there"]

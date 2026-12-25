"""Hold a resume to the folders its caller may work in."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.auth.host_paths import refusal_detail
from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.studio.persistence.resume.folders import LEGACY, saved_folders
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.resume.workspace import WorkspaceStatus


@dataclass(frozen=True)
class ResumeFolders:
    """The folders to resume in, and the creatures whose saved one is not open."""

    pwd: str | None = None
    overrides: dict[str, str] | None = None
    closed: list[str] = field(default_factory=list)


async def limit_resume(
    work: WorkFolders,
    path: Path,
    *,
    service: Any,
    node: str,
    pwd: str | None = None,
    overrides: dict[str, str] | None = None,
    choose: bool = False,
) -> ResumeFolders:
    """Check the chosen and the saved folders of one saved session on its machine.

    ``choose`` leaves it to the caller to ask for other folders; otherwise a saved
    folder that is not open and has no replacement raises a 403.
    """
    if not work.limited:
        return ResumeFolders(pwd, overrides)
    if pwd:
        return ResumeFolders(await work.check(pwd, service=service, node=node))
    chosen = {
        target: await work.check(folder, service=service, node=node)
        for target, folder in (overrides or {}).items()
    }
    saved = {
        creature: folder
        for creature, folder in (await asyncio.to_thread(saved_folders, path)).items()
        if folder
    }
    judged = await work.judge(list(saved.values()), service=service, node=node)
    closed = [
        creature
        for creature, refusal in zip(saved, judged.refusals, strict=True)
        if refusal
    ]
    if closed and not chosen and not choose:
        raise HTTPException(403, refusal_detail("outside", judged.folders, node))
    return ResumeFolders(None, chosen or None, closed)


def ask_for_legacy_folder(result: dict[str, Any], folders: ResumeFolders) -> dict:
    """``result`` of a preflight, asking for a folder when the saved one is not open."""
    if not result.get("legacy") or LEGACY not in folders.closed:
        return result
    gap = {
        "gap_id": LEGACY,
        "saved_pwd": "",
        "status": WorkspaceStatus.NOT_OPEN.value,
        "creature_ids": [],
    }
    return {**result, "ready": False, "gaps": [gap]}


__all__ = [
    "HOST_NODE",
    "ResumeFolders",
    "ask_for_legacy_folder",
    "limit_resume",
]

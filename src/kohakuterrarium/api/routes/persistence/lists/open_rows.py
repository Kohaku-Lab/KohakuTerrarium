"""Which saved sessions another KT has open, such as a terminal."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.session.occupancy.open_elsewhere import open_in
from kohakuterrarium.session.occupancy.open_words import in_all_languages
from kohakuterrarium.studio.persistence.session_index.folding import PARTS
from kohakuterrarium.utils.process.name import process_name


def say_open_elsewhere(folders: SessionFolders, rows: Iterable[dict[str, Any]]) -> None:
    """Give those of ``rows`` ``open_in``: the ``text`` that says where, and what it is in
    the other languages, ``said`` (requires blocking)."""
    places, name = [folder for folder, _owner in folders.listed()], process_name()
    for row in rows:
        for part in row.get(PARTS) or (row,):
            file = part.get("filename") or row.get("filename")
            if part.get("node_id") or row.get("damage") or not file:
                continue
            path = next((p for at in places if (p := at / Path(file)).is_file()), None)
            if path is not None and (text := open_in(path, name)):
                said = in_all_languages(text)
                row["open_in"] = {"text": _plain(text), "said": _all_plain(said)}


def _plain(text: str) -> str:
    return text.replace("`", "")


def _all_plain(said: dict[str, str]) -> dict[str, str]:
    return {language: _plain(text) for language, text in said.items()}


__all__ = ["say_open_elsewhere"]

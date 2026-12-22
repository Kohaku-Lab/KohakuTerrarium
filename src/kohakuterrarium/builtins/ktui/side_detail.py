"""A picture, video or sound of the conversation, drawn in the side panel in place of its lists;
``‹ back`` returns to them.
"""

from typing import TYPE_CHECKING

from kohakuterrarium.builtins.ktui.pages.sections import Section
from kohakuterrarium.builtins.ktui.tool_bodies import image_cell, media_cell

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

BACK = {"label": "‹ back", "value": "side:back", "tone": "info"}
WIDTH = 30


class SideDetail:
    """``item``: ``art:<creature>:<its number>``."""

    def __init__(self, shell: "KtuiShell", item: str):
        self.shell = shell
        self.item = item
        self._cid, _, self._index = item.partition(":")[2].rpartition(":")

    def sections(self) -> list[Section]:
        entry = self.shell.entries.get(self._cid)
        art = entry.view.artifacts if entry else []
        actions: Section = ("actions", None, "tree", [BACK])
        if not self._index.isdigit() or int(self._index) >= len(art):
            return [actions, ("gone", None, "text", "gone")]
        kind, url, name = art[int(self._index)]
        body = (
            image_cell(url, name, width=WIDTH, place=entry.view.media)
            if kind == "image"
            else media_cell(url, name, kind, entry.view.media)
        )
        title = f"{kind} · {name or 'untitled'}"
        return [actions, ("body", title, "spec", (f"art:{self._index}", body))]

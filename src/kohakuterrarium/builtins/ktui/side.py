"""The right side panel of the Chat page.

The panel shows only what has something in it, one section under another: the open
channel's members, running tools (Jobs), sub-agents, drives, open tool widgets and the
scratchpad. Enter or a click on an entry opens its detail in the panel (``side_detail.py``: a
sub-agent's live trace, a job, a drive; a member opens its chat). With nothing to show the
panel is hidden, and comes back when something starts.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Node

import kohakuterrarium.builtins.ktui.chrome_data as data
from kohakuterrarium.builtins.ktui.pages.sections import Section, Sections
from kohakuterrarium.builtins.ktui.side_detail import SideDetail

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

EMPTY = "Nothing running."


class Side:
    """The Chat page's right panel."""

    def __init__(self, shell: "KtuiShell", drives: data.Drives):
        self.shell = shell
        self.drives = drives
        self.sections: Sections | None = None
        self.pane: Node | None = None
        self.detail: SideDetail | None = None
        # nothing to show: the pane is hidden (the chrome asks before showing it again);
        # None until the first refresh decides
        self.empty: bool | None = None

    def build(self, pane: Node) -> None:
        self.pane = pane
        self.sections = Sections(pane)
        self.refresh()

    def open(self, item: str) -> None:
        """Shows an entry's detail (its value: ``trace:<creature>:<job>``, ``drive:<id>``…)."""
        if self.detail is None or self.detail.item != item:
            self.close_detail()
            self.detail = SideDetail(self.shell, item)
        self.refresh()

    def close_detail(self) -> None:
        if self.detail is not None:
            self.detail.close()
            self.detail = None

    def act(self, what: str) -> None:
        """``side:<what>``: back to the lists, or the open detail's action."""
        if what == "back":
            self.shell.chrome.back()
        elif self.detail is not None:
            self.detail.act(what)
        self.refresh()

    def lists(self) -> set[int]:
        """Ids of the section lists (their select events are the panel's)."""
        return self.sections.trees() if self.sections else set()

    def _content(self) -> list[Section]:
        shell = self.shell
        out: list[Section] = []
        channel = shell.chrome.channel
        if channel is not None:
            who = data.members(shell, channel.name)
            title = f"#{channel.name} · {len(who)} members"
            if who:
                out.append(("members", title, "tree", who))
            else:
                out.append(
                    ("members", title, "text", "nobody listens or sends here yet")
                )
        jobs = data.jobs(shell)
        if jobs:
            out.append(("jobs", f"Jobs · {len(jobs)}", "tree", jobs))
        agents = data.subagents(shell)
        if agents:
            running = data.running_subagents(shell)
            count = f"{running} running" if running else str(len(agents))
            out.append(("agents", f"Sub-agents · {count}", "tree", agents))
        self.drives.poll(self.refresh)
        drives = self.drives.items()
        if drives:
            drives = [
                *drives,
                {"label": "+ new goal", "value": "cfg:goal", "tone": "info"},
            ]
            out.append(("drives", f"Drives · {len(drives) - 1}", "tree", drives))
        art = self._canvas()
        if art:
            out.append(("canvas", f"Canvas · {len(art)}", "tree", art))
        widgets = data.widgets(shell)
        if widgets:
            out.append(("widgets", f"Widgets · {len(widgets)}", "tree", widgets))
        pad = data.scratchpad(shell)
        if pad:
            out.append(("pad", f"Scratchpad · {len(pad)}", "kv", pad))
        return out

    def _canvas(self) -> list[dict]:
        """The open conversation's pictures, videos and sounds, newest first."""
        entry = self.shell.focused
        icons = {"image": "🖼", "video": "▶", "audio": "♪"}
        art = entry.view.artifacts
        return [
            {
                "label": name or url.rsplit("/", 1)[-1][:40] or kind,
                "icon": icons.get(kind, "·"),
                "value": f"art:{entry.creature.creature_id}:{i}",
            }
            for i, (kind, url, name) in reversed(list(enumerate(art)))
        ][:12]

    def refresh(self) -> None:
        if self.sections is None:
            return
        try:
            content = self.detail.sections() if self.detail else self._content()
        except Exception:  # the panel must never take the UI down
            content = []
        empty = not content
        self.sections.show(content or [("empty", None, "text", EMPTY)])
        if empty != self.empty:
            self.empty = empty
            if self.pane is not None and self.shell.chrome.page == "chat":
                self.pane.update(hidden=empty)

"""What one machine leaves open whichever creatures run: its packages and defaults."""

from kohakuterrarium.packages.bundled import is_as_brought
from kohakuterrarium.packages.installed.record import untried_note
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.audit.finding import OWNER, Finding
from kohakuterrarium.studio.setup.approvals import asks


def machine_findings() -> list[Finding]:
    """The findings of this machine. Reads files; call it in a thread."""
    found = []
    if not asks():
        found.append(Finding("approvals.off", OWNER, fix="ask"))
    names = [p["name"] for p in list_packages() if not p.get("local")]
    lists = (
        ("packages.full_access", names),
        ("packages.untried", [name for name in names if untried_note(name)]),
    )
    for finding, listed in lists:
        if listed:
            items = tuple(_package(name) for name in listed)
            found.append(Finding(finding, OWNER, items=items, fix="library"))
    return found


def _package(name: str) -> dict[str, str | bool]:
    """``brought``: it came with KohakuTerrarium and is unchanged; no page counts it as new."""
    return {"label": name, **({"brought": True} if is_as_brought(name) else {})}


__all__ = ["machine_findings"]

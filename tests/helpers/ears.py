"""What a screen reader meets in a page, read from the browser's own accessibility tree."""

from collections import Counter
from typing import Any

# What can be used or is a picture; each of these is told by its name.
TOLD_BY_NAME = frozenset(
    "button link textbox searchbox combobox checkbox radio switch tab slider spinbutton "
    "menuitem menuitemradio menuitemcheckbox option treeitem image dialog alertdialog "
    "tablist radiogroup listbox menu".split()
)
# Of these, two with one name leave it open which is which.
TOLD_APART = frozenset("button link combobox textbox tab".split())
# A reader may take what stands in one of these for a part of its name.
WHOLE = frozenset("button link checkbox radio switch menuitem option".split())
# Going into one of these is told with its name; an article is read from its own beginning.
AROUND = frozenset(
    "region group form dialog document radiogroup toolbar tabpanel navigation".split()
)


def unheard(page: Any) -> list[str]:
    """What a screen reader could not tell of ``page``: unnamed things, twins, a main or a control in another."""
    cdp = page.context.new_cdp_session(page)
    try:
        nodes = cdp.send("Accessibility.getFullAXTree")["nodes"]
        found = [(node, why) for node, why in _faults(nodes)]
        return sorted(f"{why}: {_html(cdp, node)}" for node, why in found)
    finally:
        cdp.detach()


def _faults(nodes: list[dict]):
    by_id = {node["nodeId"]: node for node in nodes}
    told = []

    def walk(node: dict, around: tuple[str, ...], in_main: bool, whole: str = ""):
        role = _text(node, "role")
        if not node.get("ignored"):
            name = _text(node, "name")
            if role in TOLD_BY_NAME and not name:
                yield node, f"{role} without a name"
            if role == "main" and in_main:
                yield node, "a main in a main"
            if role in TOLD_APART and name:
                told.append((node, (role, name, _text(node, "description"), around)))
            if role in WHOLE:
                if whole:
                    yield node, f"{role} {name!r} in {whole}"
                whole = f"{role} {name!r}"
            in_main = in_main or role == "main"
            if role == "article":
                around = (*around, node["nodeId"])
            elif role in AROUND and name:
                around = (*around, name)
        for child in node.get("childIds", ()):
            if child in by_id:
                yield from walk(by_id[child], around, in_main, whole)

    yield from walk(nodes[0], (), False)
    times = Counter(words for _, words in told)
    for node, words in told:
        if times[words] > 1:
            yield node, f"{times[words]} times {words[0]} {words[1]!r}"


def _text(node: dict, part: str) -> str:
    return str(node.get(part, {}).get("value") or "").strip()


def _html(cdp: Any, node: dict) -> str:
    """The first tag of the element behind ``node``."""
    where = {"backendNodeId": node["backendDOMNodeId"]}
    thing = cdp.send("DOM.resolveNode", where)["object"]
    said = "function () { return (this.outerHTML || this.textContent).slice(0, 200) }"
    asked = {"objectId": thing["objectId"], "functionDeclaration": said}
    return cdp.send("Runtime.callFunctionOn", {**asked, "returnByValue": True})[
        "result"
    ]["value"]

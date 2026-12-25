"""What lies over a control that could not be clicked, for the answer."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Protocol

from kohakuterrarium.browser.actions.kinds import NAME_SHOWN
from kohakuterrarium.browser.errors import ActionFailedError, DriverError
from kohakuterrarium.browser.page.snapshot import (
    Node,
    is_interactive,
    normalize,
    walk,
)

TEXT_SHOWN = 160
# ``{text, controls, dialog}`` of the topmost element over the middle of ``element``.
# For a layer without text they are those of the open dialog, and ``dialog`` is true.
COVER_JS = """element => {
  const box = element.getBoundingClientRect();
  const page = element.getRootNode();
  if (!page.elementFromPoint) return null;
  const hit = page.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
  if (!hit || hit.contains(element) || element.contains(hit)) return null;
  if (page.host && hit.contains(page.host)) return null;
  if ([...(element.labels || [])].some(label => label.contains(hit))) return null;
  let over = hit;
  while (over.parentElement && !over.parentElement.contains(element)) {
    over = over.parentElement;
  }
  let dialog = false;
  if (!(over.innerText || '').trim()) {
    const kinds = 'dialog[open], [role=dialog], [role=alertdialog], [aria-modal=true]';
    const open = [...new Set([page, element.ownerDocument])]
      .flatMap(root => [...root.querySelectorAll(kinds)])
      .filter(node => node.checkVisibility() && (node.innerText || '').trim());
    if (open.length) { over = open[open.length - 1]; dialog = true; }
  }
  const said = node => (node.getAttribute('aria-label') || node.innerText || '').trim();
  return {
    dialog, text: (over.innerText || '').slice(0, 400),
    controls: [...over.querySelectorAll('button, a[href], [role=button]')]
      .slice(0, 5).map(node => said(node).slice(0, 200)),
  };
}"""


class Reaching(Protocol):
    """What :func:`raise_covered` needs from the session."""

    async def call(
        self, operation: Callable[[], Awaitable[Any]], timeout: float
    ) -> Any: ...

    async def cover_of(self, ref: str) -> str: ...


async def raise_covered(ref: str, ctx: Reaching) -> None:
    """``ActionFailedError`` that tells what lies over ``ref``, when something does."""
    try:
        over = await ctx.cover_of(ref)
    except DriverError:
        return
    if over:
        reason = "something lies over it and was not clicked; it is named below"
        raise ActionFailedError(reason, detail=over)


def told_cover(
    found: Mapping[str, Any], nodes: Sequence[Node]
) -> tuple[str, list[Node]]:
    """A line about what lies there, and its controls that the page shows."""
    text = normalize(str(found.get("text") or ""))
    if len(text) > TEXT_SHOWN:
        text = text[: TEXT_SHOWN - 1] + "…"
    names = [normalize(str(name)) for name in found.get("controls") or ()]
    controls = [
        node
        for node, _, _ in walk(list(nodes))
        if node.ref and is_interactive(node) and node.name in names
    ][: len(names)]
    over = "the layer of an open dialog: " if found.get("dialog") else ""
    said = f"over it lies: {over}{text or 'something without text'}"
    if controls:
        said += "; it has " + ", ".join(
            f'{node.role} "{(node.name or "")[:NAME_SHOWN]}" [ref={node.ref}]'
            for node in controls
        )
    return said, controls

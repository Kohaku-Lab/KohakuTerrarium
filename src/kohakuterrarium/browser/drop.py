"""Dropping files on a page, as if they came from the file manager."""

from collections.abc import Sequence
from typing import Any

from kohakuterrarium.browser.errors import DriverError

_INPUT_JS = """(el) => {
  const input = el.ownerDocument.createElement("input");
  input.type = "file";
  input.multiple = true;
  return input;
}"""
_DROP_JS = """(input, el) => {
  const view = el.ownerDocument.defaultView;
  const carried = new view.DataTransfer();
  for (const file of input.files) carried.items.add(file);
  const box = el.getBoundingClientRect();
  const tell = (type) => el.dispatchEvent(new view.DragEvent(type, {
    bubbles: true, cancelable: true, composed: true, dataTransfer: carried,
    clientX: box.x + box.width / 2, clientY: box.y + box.height / 2,
  }));
  tell("dragenter");
  if (tell("dragover")) { tell("dragleave"); return false; }
  tell("drop");
  return true;
}"""
_AT_JS = "([x, y]) => document.elementFromPoint(x, y)"


async def element_at(page: Any, x: float, y: float) -> Any:
    """The element at a point of the viewport, inside a frame when one is there."""
    frame = page
    while True:
        found = (await frame.evaluate_handle(_AT_JS, [x, y])).as_element()
        if found is None:
            raise DriverError("there is nothing at this place of the page")
        inner = await found.content_frame()
        if inner is None:
            return found
        # a box counts from the corner of the page, a point from that of its frame
        inside = await inner.frame_element()
        box = await inside.bounding_box()
        outer = {"x": 0, "y": 0}
        if frame is not page:
            outer = await (await frame.frame_element()).bounding_box() or outer
        if box is None:
            return found
        x, y = x - (box["x"] - outer["x"]), y - (box["y"] - outer["y"])
        frame = inner


async def drop_on(element: Any, files: Sequence[str], timeout_ms: float) -> bool:
    """Drop ``files`` on ``element``; whether the page takes files there."""
    held = (await element.evaluate_handle(_INPUT_JS)).as_element()
    try:
        await held.set_input_files(list(files), timeout=timeout_ms)
        return await held.evaluate(_DROP_JS, element)
    finally:
        await held.dispose()

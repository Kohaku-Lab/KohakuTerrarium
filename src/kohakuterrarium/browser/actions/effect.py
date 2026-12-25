"""Whether what was typed or pressed did anything that a page shows."""

import asyncio
import base64
import io
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from PIL import Image

from kohakuterrarium.browser.errors import DialogOpenedError
from kohakuterrarium.browser.protocol import PageDriver
from kohakuterrarium.computer.shared import effect
from kohakuterrarium.errors import KTError

# How long one question about it may take.
ASK_S = 2.0
FIELD, FRAME = "field", "frame"
SAME_TEXT = (
    "the field shows the same as before so far: look at it before you type again"
)
NO_FIELD = (
    "no text field that takes it has the focus, and nothing is seen to have changed "
    "so far: if it was for a field, click that first"
)
NOTHING_SEEN = "nothing is seen to have changed so far, and a page may answer later"

# Notes from now on what changes in the document of ``element``, or in the page where the
# focus is. ``pictures``: a part of it changes without a trace in the document.
_BEGIN_JS = """element => {
  const KEY = Symbol.for('kt.effect');
  window[KEY]?.stop();
  const NO_TEXT = ['button', 'checkbox', 'color', 'file', 'hidden', 'image', 'radio',
    'range', 'reset', 'submit'];
  const SIGNS = ['beforeunload', 'change', 'click', 'copy', 'cut', 'fullscreenchange',
    'input', 'pagehide', 'paste', 'scroll', 'selectionchange', 'submit', 'toggle'];
  const inside = at => { try { return at.contentDocument || null; } catch { return null; } };
  const deepest = () => {
    let at = document.activeElement;
    for (;;) {
      const root = at && (at.shadowRoot || inside(at));
      if (!root || !root.activeElement) return at;
      at = root.activeElement;
    }
  };
  const rich = at => at.isContentEditable || at.ownerDocument.designMode === 'on';
  const plain = at => at.localName === 'textarea'
    || (at.localName === 'input' && !NO_TEXT.includes(at.type));
  const writes = at => !!at && (rich(at) || (plain(at) && !at.readOnly && !at.disabled));
  const held = at => (plain(at) ? at.value : at.innerText) ?? '';
  const state = at => at && JSON.stringify(
    [at.value, at.checked, at.selectionStart, at.selectionEnd].map(String));
  const start = element ? element.control || element : deepest();
  const isField = writes(start);
  const before = isField ? held(start) : '';
  const was = state(start);

  const roots = [];
  let pictures = window !== window.top;
  const enter = root => {
    roots.push(root);
    for (const node of root.querySelectorAll('*')) {
      const name = node.localName;
      const within = node.shadowRoot
        || (name === 'iframe' || name === 'frame' ? inside(node) : null);
      if (within) { enter(within); continue; }
      const closed = name.includes('-') && customElements.get(name) && !node.childNodes.length;
      if (closed || ['canvas', 'embed', 'frame', 'iframe', 'object'].includes(name)) {
        const box = node.getBoundingClientRect();
        pictures ||= box.width >= 16 && box.height >= 16;
      }
    }
  };
  enter(document);

  let moved = false, drawn = false, heard = 0, open = 0, taken = false;
  const note = rows => {
    moved ||= rows.length > 0;
    drawn ||= rows.some(row => row.type !== 'attributes');
  };
  const observer = new MutationObserver(note);
  const sign = () => { moved = true; };
  const comes = () => { heard += 1; open += 1; };
  const goes = event => { open -= 1; taken ||= event.defaultPrevented; };
  const views = [...new Set(roots.map(root => root.defaultView).filter(Boolean))];
  for (const root of roots) {
    observer.observe(root,
      {subtree: true, childList: true, attributes: true, characterData: true});
  }
  const listen = how => {
    for (const at of [...views, ...roots.filter(root => root.host)]) {
      for (const name of SIGNS) at[how](name, sign, true);
    }
    for (const view of views) {
      view[how]('keydown', comes, true);
      view[how]('keydown', goes);
    }
  };
  listen('addEventListener');
  const stop = () => {
    clearTimeout(late);
    observer.disconnect();
    listen('removeEventListener');
    delete window[KEY];
  };
  const late = setTimeout(stop, 120000);
  const read = ({typed, text, last}) => {
    note(observer.takeRecords());
    const gone = !!start && !start.isConnected;
    let unseen;
    if (typed && isField) {
      const now = held(start);
      const there = text === null ? now !== '' : now.trim() === text.trim();
      unseen = !gone && !drawn && !there && now === before && !start.validity?.badInput;
    } else {
      unseen = !(gone || moved || taken || open || (!typed && !heard)
        || deepest() !== start || state(start) !== was);
    }
    if (!unseen || last) stop();
    const isFrame = !!start && ['embed', 'frame', 'iframe', 'object'].includes(start.localName);
    return {unseen, where: isField ? 'field' : isFrame ? 'frame' : ''};
  };
  window[KEY] = {read, stop};
  return {pictures, top: window === window.top};
}"""
_READ_JS = """(...given) =>
  window[Symbol.for('kt.effect')]?.read(given[given.length - 1]) ?? null"""


class Watched(Protocol):
    """What :func:`watching` needs from the session."""

    page: PageDriver

    async def call(
        self, operation: Callable[[], Awaitable[Any]], timeout: float
    ) -> Any: ...

    async def pause(self, seconds: float) -> None: ...


class Watch:
    """One look at a page from before a key until something is seen of it."""

    def __init__(
        self, ctx: Watched, ref: str | None, before: Image.Image | None, pictures: bool
    ) -> None:
        self._ctx = ctx
        self._ref = ref
        self._before = before
        self._pictures = pictures

    async def typed(self, text: str | None) -> str:
        """What is to be said of text that was typed; ``None`` for a secret."""
        match await self._unseen({"typed": True, "text": text}, effect.TYPED_S):
            case None:
                return ""
            case where if where == FIELD:
                return SAME_TEXT
            case where:
                return NOTHING_SEEN if where == FRAME else NO_FIELD

    async def pressed(self) -> str:
        """What is to be said of a key that was pressed."""
        where = await self._unseen({"typed": False}, effect.PRESSED_S)
        return "" if where is None else NOTHING_SEEN

    async def _unseen(self, asked: dict[str, Any], seconds: float) -> str | None:
        """Where the keys went when nothing was seen for ``seconds``, else ``None``."""
        if self._pictures and self._before is None:
            return None
        clock = asyncio.get_running_loop().time
        until = clock() + seconds
        try:
            while True:
                last = clock() > until
                found = await self._ctx.call(
                    lambda: self._ctx.page.evaluate(
                        _READ_JS, {**asked, "last": last}, ref=self._ref, timeout=ASK_S
                    ),
                    ASK_S,
                )
                if not isinstance(found, dict) or not found.get("unseen"):
                    return None
                if self._pictures:
                    now = await picture(self._ctx)
                    if now is None or effect.written(self._before, now):
                        return None
                if last:
                    return found["where"]
                await self._ctx.pause(effect.LOOK_EVERY_S)
        except KTError:
            # the page went on to another one, or asks something
            return None


async def watching(ref: str | None, ctx: Watched) -> Watch | None:
    """Look at the page before keys go to ``ref``, or to the focus without one."""
    try:
        begun = await ctx.call(
            lambda: ctx.page.evaluate(_BEGIN_JS, ref=ref, timeout=ASK_S), ASK_S
        )
    except DialogOpenedError:
        raise
    except KTError:
        return None
    if not isinstance(begun, dict):
        return None
    pictures = bool(begun["pictures"])
    before = await picture(ctx) if pictures else None
    return Watch(ctx, None if begun["top"] else ref, before, pictures)


async def picture(ctx: Watched) -> Image.Image | None:
    """What the page shows now; ``None`` when it gives no picture."""
    try:
        shot = await ctx.call(
            lambda: ctx.page.devtools(
                "Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True}
            ),
            ASK_S,
        )
    except DialogOpenedError:
        raise
    except KTError:
        return None
    return await asyncio.to_thread(_opened, shot["data"])


def _opened(data: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")

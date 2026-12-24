"""Pictures of one X screen, its windows, and the words that can be read on it."""

import csv
import io
import os
import select
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw
from Xlib import X, Xatom, error
from Xlib.ext import damage, res

from kohakuterrarium.computer.linux.hand.hands import HandError
from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.computer.shared.reader import Reader, open_reader

PNG_LEVEL = 1
# How often a waiting view asks where the pointer is.
POINTER_S = 0.05
READER_FOLDER = Path(os.environ.get("KT_READER", "/opt/kt-reader"))
# tesseract reads interface text better when it is larger
READ_SCALE = 2
READ_CONFIDENCE = 40.0
READ_LIMIT_S = 60.0
NO_READER = (
    "what reads words was missing when this desk started. The user gets it in the "
    'settings of KohakuTerrarium, under computer use, with "Set up" beside this '
    "place, or with: sudo apt-get install tesseract-ocr. If it was set up since, it "
    "works from the next start of the session"
)
FURNITURE = frozenset({"_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP"})

Region = tuple[int, int, int, int]


class Eyes:
    """Looks at the screen of ``display``; remembers the last view frame it gave.

    A waiting view ends when ``hurried`` says so, which is asked after each byte that
    can be read from the file ``wake``.
    """

    def __init__(
        self, display, wake: int, hurried: Callable[[], bool] = lambda: False
    ) -> None:
        self._display = display
        self._wake = wake
        self._hurried = hurried
        self._damage: int | None = None
        self._pointer_seen: tuple[int, int] | None = None
        screen = display.screen()
        self._root = screen.root
        self._last_view: Image.Image | None = None
        self._reader: Reader | None = None
        self._looked_for_reader = False

    @property
    def size(self) -> tuple[int, int]:
        shape = self._root.get_geometry()
        return shape.width, shape.height

    def image(self, region: Region | None = None) -> Image.Image:
        x, y, width, height = region or (0, 0, *self.size)
        raw = self._root.get_image(x, y, width, height, X.ZPixmap, 0xFFFFFFFF)
        return Image.frombytes("RGB", (width, height), raw.data, "raw", "BGRX")

    def png(self, region: Region | None = None, pointer: bool = True) -> bytes:
        image = self.image(region)
        if pointer:
            self._draw_pointer(image, region)
        out = io.BytesIO()
        image.save(out, "PNG", compress_level=PNG_LEVEL)
        return out.getvalue()

    def view(
        self,
        fresh: bool = False,
        fit: tuple[int, int] | None = None,
        quality: int = VIEW_QUALITY,
        wait: float = 0.0,
    ) -> bytes | None:
        """The screen for a person, once it looks other than last time.

        ``None`` when it did not within ``wait`` seconds, or when it was hurried.
        """
        until = time.monotonic() + wait
        fresh = fresh or self._last_view is None
        while fresh or self._changes(until):
            if self._damage is not None:
                self._display.damage_subtract(self._damage)
            self._pointer_seen = self._pointer()
            image = self.image()
            self._draw_pointer(image, None)
            last = self._last_view
            if (
                fresh
                or last.size != image.size
                or ImageChops.difference(last, image).getbbox() is not None
            ):
                self._last_view = image
                return for_a_person(image, fit, quality)
        return None

    def _changes(self, until: float) -> bool:
        """Wait for something to be drawn or the pointer to move, at most ``until``."""
        if self._damage is None:
            self._damage = self._watched()
            return True
        while True:
            moved = self._pointer() != self._pointer_seen
            if self._drawn() or moved:
                return True
            left = until - time.monotonic()
            if left <= 0 or self._hurried():
                return False
            ready, _, _ = select.select(
                [self._display, self._wake], [], [], min(left, POINTER_S)
            )
            if self._wake in ready:
                os.read(self._wake, 4096)

    def _watched(self) -> int:
        """Have the screen tell when something is drawn on it."""
        self._display.damage_query_version()
        return self._root.damage_create(damage.DamageReportNonEmpty)

    def _drawn(self) -> bool:
        drawn, kind = False, self._display.extension_event.DamageNotify
        while self._display.pending_events():
            drawn |= self._display.next_event().type == kind
        return drawn

    def _pointer(self) -> tuple[int, int]:
        at = self._root.query_pointer()
        return at.root_x, at.root_y

    def windows(self) -> list[dict[str, Any]]:
        """The open windows as the window manager lists them, the lowest first."""
        listed = self._values(self._root, "_NET_CLIENT_LIST_STACKING")
        active = next(iter(self._values(self._root, "_NET_ACTIVE_WINDOW")), 0)
        found = []
        for number in listed:
            window = self._display.create_resource_object("window", number)
            try:
                if self._is_furniture(window):
                    continue
                shape = window.get_geometry()
                place = window.translate_coords(self._root, 0, 0)
            except error.XError:
                continue
            found.append(
                {
                    "id": str(number),
                    "title": self._title(window),
                    "x": -place.x,
                    "y": -place.y,
                    "width": shape.width,
                    "height": shape.height,
                    "active": number == active,
                }
            )
        return found

    def programs(self) -> set[int]:
        """The processes that have a window, also one that is not shown yet."""
        windows = {window.id for window in self._root.query_tree().children}
        windows.update(self._values(self._root, "_NET_CLIENT_LIST"))
        asked = [
            {"client": window, "mask": res.LocalClientPIDMask} for window in windows
        ]
        answer = self._display.res_query_client_ids(asked)
        return {number for one in answer.ids for number in one.value}

    def words(self, region: Region | None = None) -> list[dict[str, Any]]:
        """Each line of text that can be read, with the box it stands in.

        tesseract reads where the better reader is not installed.
        """
        image = self.image(region)
        left, top = region[:2] if region else (0, 0)
        if not self._looked_for_reader:
            self._looked_for_reader = True
            self._reader = open_reader(READER_FOLDER)
        if self._reader is not None:
            return self._reader.lines(image, left, top)
        out = io.BytesIO()
        image.resize(
            (image.width * READ_SCALE, image.height * READ_SCALE), Image.LANCZOS
        ).save(out, "PNG", compress_level=PNG_LEVEL)
        try:
            done = subprocess.run(
                ["tesseract", "-", "-", "--psm", "11", "tsv"],
                input=out.getvalue(),
                capture_output=True,
                timeout=READ_LIMIT_S,
            )
        except FileNotFoundError as exc:
            raise HandError(NO_READER) from exc
        table = done.stdout.decode("utf-8", "replace")
        return read_lines(table, left, top)

    def _draw_pointer(self, image: Image.Image, region: Region | None) -> None:
        x, y = self._pointer()
        if region:
            x, y = x - region[0], y - region[1]
        ImageDraw.Draw(image).polygon(
            [(x, y), (x, y + 15), (x + 4, y + 11), (x + 10, y + 11)],
            fill="white",
            outline="black",
        )

    def _title(self, window) -> str:
        for name in ("_NET_WM_NAME", "WM_NAME"):
            try:
                found = window.get_full_property(
                    self._display.intern_atom(name), X.AnyPropertyType
                )
            except error.XError:
                return ""
            if found is not None and found.value:
                value = found.value
                if isinstance(value, bytes):
                    return value.decode("utf-8", "replace")
                return str(value)
        return ""

    def _is_furniture(self, window) -> bool:
        """Whether ``window`` is a task bar or the background, not a program's window."""
        kinds = self._values(window, "_NET_WM_WINDOW_TYPE", Xatom.ATOM)
        names = {self._display.get_atom_name(kind) for kind in kinds}
        return not names.isdisjoint(FURNITURE)

    def _values(self, window, name: str, kind: int = Xatom.WINDOW) -> list[int]:
        found = window.get_full_property(self._display.intern_atom(name), kind)
        return list(found.value) if found is not None else []


def read_lines(table: str, left: int = 0, top: int = 0) -> list[dict[str, Any]]:
    """The lines of a tesseract word table, in pixels of the screen."""
    lines: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for row in csv.DictReader(io.StringIO(table), delimiter="\t", quoting=3):
        text = (row.get("text") or "").strip()
        try:
            sure = float(row.get("conf") or -1)
        except ValueError:
            continue
        if not text or sure < READ_CONFIDENCE:
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        box = {
            "text": text,
            **{name: int(row[name]) for name in ("left", "top", "width", "height")},
        }
        lines.setdefault(key, []).append(box)
    return [_joined(words, left, top) for words in lines.values()]


def _joined(words: list[dict[str, Any]], left: int, top: int) -> dict[str, Any]:
    """The line made of ``words``, with each of them in its own box."""
    parts = [_boxed([word], left, top) for word in words]
    return {**_boxed(words, left, top), "parts": parts}


def _boxed(words: list[dict[str, Any]], left: int, top: int) -> dict[str, Any]:
    x1 = min(w["left"] for w in words)
    y1 = min(w["top"] for w in words)
    x2 = max(w["left"] + w["width"] for w in words)
    y2 = max(w["top"] + w["height"] for w in words)
    return {
        "text": " ".join(w["text"] for w in words),
        "x": left + x1 // READ_SCALE,
        "y": top + y1 // READ_SCALE,
        "width": (x2 - x1) // READ_SCALE,
        "height": (y2 - y1) // READ_SCALE,
    }

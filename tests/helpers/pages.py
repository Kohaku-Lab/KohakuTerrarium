"""The code blocks of a page, used from the top down as a reader meets them."""

import ast
import asyncio
import inspect
import re
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

_FENCE = re.compile(r"^([ \t]*)```([\w-]*)[^\n]*\n(.*?)^\1```[ \t]*$", re.M | re.S)
_FILE_ABOVE = re.compile(r"`([\w./-]+\.\w+)`[^`\n]*[:：]\s*$")
_FILE_INSIDE = re.compile(r"\s*#\s*([\w./-]+\.(?:py|yaml|md))(?=\s|$)")
_NOTE = re.compile(r"<!--\s*kt-docs:[^>]*-->\s*$")
_NOT_RUN = re.compile(r"<!--\s*kt-docs: not run: [^>]*\w[^>]*-->\s*$")
_NEEDS = re.compile(r"<!--\s*kt-docs: needs kt-biome ([\d.]+)\s*-->\s*$")


@dataclass(frozen=True)
class Piece:
    """One block: where it stands, what is in it, the file the page says it is, and
    whether the page says that it does not run as it stands, and the kt-biome it needs.
    """

    where: str
    language: str
    text: str
    file: str
    not_run: bool
    needs: str = ""


def pieces(page: Path, *languages: str) -> Iterator[Piece]:
    """The blocks of ``page`` in order, those of ``languages`` when some are named."""
    whole = page.read_text(encoding="utf-8")
    for found in _FENCE.finditer(whole):
        if languages and found[2] not in languages:
            continue
        above = whole[: found.start()].rstrip()
        text = textwrap.dedent(found[3])
        told = _NOTE.sub("", above).rstrip()
        named = _FILE_ABOVE.search(told) or _FILE_INSIDE.match(text)
        needs = _NEEDS.search(above)
        line = whole.count("\n", 0, found.start()) + 1
        yield Piece(
            f"{page.relative_to(ROOT).as_posix()}:{line}",
            found[2],
            text,
            named[1] if named else "",
            bool(_NOT_RUN.search(above)),
            needs[1] if needs else "",
        )


class Reader:
    """Somebody who types a page into one folder and one Python session."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.names: dict[str, object] = {"__name__": "__main__"}

    def keep(self, piece: Piece) -> None:
        """Write the file the page says the block is; also one of the system stays in
        the folder."""
        path = self.folder / piece.file.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(piece.text, encoding="utf-8")

    async def python(self, piece: Piece) -> None:
        """Run the block with the names the blocks above it left."""
        self.names.pop("__file__", None)
        if piece.file:
            self.names["__file__"] = str(self.folder / piece.file.lstrip("/"))
        flags = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
        code = compile(piece.text, piece.where, "exec", flags=flags)
        if code.co_flags & inspect.CO_COROUTINE:
            await eval(code, self.names)
        elif "asyncio.run(" in piece.text:
            await asyncio.to_thread(exec, code, self.names)
        else:
            exec(code, self.names)

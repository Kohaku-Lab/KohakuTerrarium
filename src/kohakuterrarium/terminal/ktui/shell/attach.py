"""The composer's helpers: ``@`` completion, attachments, pasted images, the external editor.

* ``@`` completes creature names (several creatures) and paths under the focused creature's
  working directory; a folder keeps completing. In a session of a server they are read from
  the machine the creature works on.
* Every ``@path`` in a message that names an existing file tells the creature where that
  file is; its content is not sent.
* ``/attach <path>``, alt+v (an image on the clipboard) and the path of an image dropped or
  pasted into the input attach files and folders, as the web's paperclip. They show as chips on the input box, and a line says what of them the
  creature does not get; backspace in an empty input drops the last one. On send pictures
  go by their bytes and other files by their path (attached to a server they are brought
  there first: ``remote_files.py``).
* ctrl+g opens the draft in ``$VISUAL`` / ``$EDITOR``.
* Each conversation keeps its own unsent draft, files and the message it answers: switching
  creature or channel swaps them.
"""

import asyncio
import json
import os
import tempfile
import time
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.part import by_path, last_not_given, part_of
from kohakuterrarium.core.incoming.pointing import POINTING_MIME
from kohakuterrarium.llm.media.played import clock
from kohakuterrarium.llm.message import (
    FilePart,
    TextPart,
    content_part_from_dict,
)
from kohakuterrarium.terminal.ktui.dropped import dropped_images
from kohakuterrarium.terminal.ktui.format import size_text
from kohakuterrarium.terminal.ktui.notices import EDIT, tell_about
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.attention.named import EVERYBODY
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.answered import part_of_quote
from kohakuterrarium.utils.wording.signs import signs_shown

try:  # optional: alt+v reads an image from the clipboard
    from PIL import ImageGrab
except ImportError:  # pragma: no cover - depends on the environment
    ImageGrab = None

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

MAX_SUGGESTIONS = 40
# between two parts of what a console hands over as one piece
PIECE_SECONDS = 0.1
# What the creature does not get of a file, as :func:`last_not_given` names it.
NOT_GIVEN = {
    "picture": "{name}: this model does not see pictures; it gets the name and place",
    "sound": "{name}: this model does not hear; it gets the name, place, length and loudness",
    "frames": "{name}: this model does not watch videos; it gets pictures from it",
    "video": "{name}: this model does not watch videos; it gets the name, place and length",
    "converter": "{name}: this computer has nothing yet that opens it; alt+g downloads that",
    "heard": "{name}: the creature hears the first {time} and plays more where it needs to",
    "watched": "{name}: the creature watches the first {time} and plays more where it needs to",
    "crowded": "{name}: this model has no room for more pictures; the creature opens it itself",
    "few": "{name}: this model has room for {count} pages of a PDF at once; "
    "the creature reads on where it needs to",
    "pages": "{name}: of a long PDF the creature reads the pages it needs",
    "rest": "{name}: the creature gets the beginning and reads on where it needs to",
    "content": "{name}: the creature gets its name and place and opens what it needs",
}


def working_dir(agent: Any) -> Path:
    """The creature's working directory (its workspace helper, else the executor's)."""
    ws = getattr(agent, "workspace", None)
    try:
        path = (
            ws.get() if ws is not None else getattr(agent.executor, "_working_dir", "")
        )
    except Exception:
        path = ""
    return Path(path or os.getcwd())


def shown_folder(agent: Any) -> PurePath:
    """Where the creature works, as its own machine writes that."""
    files = getattr(agent, "files", None)
    return working_dir(agent) if files is None else files.folder


def path_suggestions(root: Path, query: str) -> list[dict]:
    """Entries under ``root`` completing ``query`` (``src/ma`` → ``src/main.py``)."""
    folder = query.replace("\\", "/").rpartition("/")[0]
    try:
        entries = sorted(
            (root / folder).iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())
        )
    except OSError:
        return []
    return completions(((p.name, p.is_dir(), _size(p)) for p in entries), query)


def completions(entries: Iterable[tuple[str, bool, str]], query: str) -> list[dict]:
    """The ``entries`` (name, whether a folder, size) of the folder that ``query`` names
    which complete it."""
    folder, _, stem = query.replace("\\", "/").rpartition("/")
    out = []
    for name, is_dir, size in entries:
        if name.startswith(".") and not stem.startswith("."):
            continue
        if stem and not name.lower().startswith(stem.lower()):
            continue
        rel = f"{folder}/{name}" if folder else name
        out.append(
            {
                "label": signs_shown(rel) + ("/" if is_dir else ""),
                "value": rel + ("/" if is_dir else ""),
                "detail": say("folder") if is_dir else size,
            }
        )
        if len(out) >= MAX_SUGGESTIONS:
            break
    return out


def _size(path: Path) -> str:
    try:
        return size_text(path.stat().st_size)
    except OSError:
        return ""


def mentioned_files(text: str, root: Path) -> list[Path]:
    """Existing files named by ``@path`` words in ``text``."""
    out = []
    for word in file_words(text):
        path = root / word
        if path.is_file() and path not in out:
            out.append(path)
    return out


def file_words(text: str) -> Iterator[str]:
    """What the ``@path`` words in ``text`` name."""
    for word in text.split():
        if word.startswith("@") and (named := word[1:].rstrip(".,;:!?)")):
            yield named


def place_part(path: PurePath, root: PurePath) -> FilePart:
    """A content part that says where ``path`` is, relative to ``root`` when it is below."""
    place = path.relative_to(root) if path.is_relative_to(root) else path
    said = {"target": "file", "path": place.as_posix()}
    return FilePart(
        name=path.name,
        mime=POINTING_MIME,
        content=json.dumps(said, ensure_ascii=False),
        encoding="utf-8",
        is_inline=True,
    )


def _chip(path: Path) -> str:
    """An attached file as the input box shows it."""
    size = "" if path.is_dir() else _size(path)
    name = signs_shown(path.name)
    return f"{name} · {size}" if size else name


class ComposerHelper:
    """Answers the composer's ``change`` events and keeps the attachments of the next message."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # what is attached and not sent, per conversation
        self._files: dict[str, list[Path]] = {}
        # the earlier message that the next one answers, per conversation
        self._quotes: dict[str, dict[str, Any]] = {}
        # pasted pictures, until ktui ends
        self._pasted: tempfile.TemporaryDirectory | None = None
        # what was typed and not sent, per conversation (a creature, or ``ch:<name>``)
        self.drafts: dict[str, str] = {}
        self._showing: str | None = None
        # the draft put aside while a sent message is edited (conversation, text)
        self._stash: tuple[str, str] | None = None
        # the word being typed whose completions are listed, such as ``@src/ma``
        self._completed = ""
        # a submit clears the box: that report belongs to the conversation it was sent in
        self._sent = False
        # what was asked to be completed last
        self._asked = ""
        # the draft before the piece that comes in, and when a part of it came last
        self._piece = ""
        self._drafted = 0.0

    def _conversation(self) -> str:
        channel = self.shell.chrome.channel
        return f"ch:{channel.name}" if channel is not None else self.shell.focus_id

    @property
    def files(self) -> list[Path]:
        """The files attached for the conversation on screen."""
        return self._files.setdefault(self._conversation(), [])

    @property
    def quote(self) -> dict[str, Any] | None:
        """What the next message of the conversation on screen answers."""
        return self._quotes.get(self._conversation())

    def answer(self, quote: dict[str, Any] | None) -> None:
        """The next message answers ``quote``, or nothing."""
        if quote:
            self._quotes[self._conversation()] = quote
        else:
            self.drop_answer()

    def drop_answer(self) -> None:
        self._quotes.pop(self._conversation(), None)

    def follow_conversation(self) -> None:
        """Another conversation shown: its own draft goes into the composer (an edit of a
        sent message in the one left is given up)."""
        key = self._conversation()
        if key == self._showing:
            return
        if self.shell.messages.editing is not None:
            self.shell.messages.editing = None
            tell_about(self.shell.app, EDIT, say("edit cancelled"))
            self.end_edit(show=False)
        if self._showing is not None and self.shell.composer is not None:
            self.shell.composer.update(value=self.drafts.get(key, ""))
        self._showing = key
        self.show()

    def set_text(self, text: str) -> None:
        """Puts ``text`` in the composer as this conversation's draft."""
        if self.shell.composer is not None:
            self.shell.composer.update(value=text)
        self.drafts[self._conversation()] = text

    def suggest(self, text: str) -> None:
        """Puts a message in the composer that enter sends and typing replaces."""
        self.shell.composer.update(value=text, gives_way=True)
        self.drafts[self._conversation()] = text

    def replace(self, text: str) -> None:
        """Puts ``text`` in the composer; ↑ brings back what was there."""
        before = self.drafts.get(self._conversation(), "")
        self.set_text(text)
        if before.strip() and not before.startswith("/"):
            self.shell.composer.update(history=self.shell.history.recall(before))

    def begin_edit(self) -> None:
        """A sent message is being edited: the draft waits until the edit ends."""
        key = self._conversation()
        if self._stash is None:
            self._stash = (key, self.drafts.get(key, ""))

    def end_edit(self, show: bool = True) -> None:
        """The edit ended: the draft put aside comes back."""
        if self._stash is None:
            return
        key, text = self._stash
        self._stash = None
        if show and key == self._conversation():
            self.set_text(text)
        else:
            self.drafts[key] = text

    @property
    def draft(self) -> str:
        """What is typed and not sent in the conversation on screen."""
        return self.drafts.get(self._conversation(), "")

    @property
    def has_draft(self) -> bool:
        """Something is typed or attached for the conversation on screen."""
        return bool(self.draft or self.files)

    @property
    def completing(self) -> bool:
        """Completions of the word being typed are listed under the input."""
        draft = self.drafts.get(self._conversation(), "")
        return bool(self._completed) and draft.endswith(self._completed)

    def clear(self) -> None:
        """Empties the input; ↑ brings the text back."""
        self.shell.palette.close()
        self.drop_answer()
        text = self.drafts.get(self._conversation(), "")
        self.set_text("")
        if text.strip():
            self.shell.composer.update(history=self.shell.history.recall(text))
        if self.files:
            self.files.clear()
            self.show()

    def submitted(self) -> None:
        """The box was sent and is empty."""
        self.drafts[self._showing or self._conversation()] = ""
        self._sent = True

    def root(self) -> Path:
        return working_dir(self.shell.focused.agent)

    def handle_change(self, value: Any) -> bool:
        """A composer ``change``; True when handled."""
        if not isinstance(value, dict):
            return False
        if "complete" in value:
            self._complete(value["complete"] or {})
        elif "dismissed" in value:
            if value["dismissed"] == "suggestions":
                self._completed = ""
                self.shell.keys.refresh()
        elif "detach" in value:
            index = int(value["detach"] or 0)
            if 0 <= index < len(self.files):
                self.files.pop(index)
                self.show()
        elif "edit" in value:
            self.shell.spawn(self._edit(str(value["edit"] or "")))
        elif "enter" in value:
            self.shell.interactions.enter_pressed()
        elif "draft" in value:
            text = str(value["draft"] or "")
            before = self.drafts.get(self._showing or self._conversation(), "")
            images, rest = dropped_images(self._before_piece(before), text)
            if images:
                self._drafted = 0.0
                self.set_text(rest)
                for image in images:
                    self.add(image)
                self.shell.keys.refresh()
                return True
            if self._sent and not text:
                # the box cleared by a send: already recorded where it was sent
                self._sent = False
            else:
                self._sent = False
                self.drafts[self._showing or self._conversation()] = text
                if text == "?" and self.shell.messages.editing is None:
                    self.set_text("")
                    self.shell.spawn(self.shell.show_help())
            self.shell.interactions.follow_draft()
            self.shell.palette.drafted(before, text)
            self.shell.keys.refresh()
        else:
            return False
        return True

    def _before_piece(self, before: str) -> str:
        """The draft before what comes in one piece, of which ``before`` may have a part: a
        console hands a paste over as keys, in several goes."""
        now = time.monotonic()
        if now - self._drafted > PIECE_SECONDS:
            self._piece = before
        self._drafted = now
        return self._piece

    def _complete(self, ask: dict) -> None:
        query = self._asked = str(ask.get("query", ""))
        shell = self.shell
        items: list[dict] = []
        if shell.multi and "/" not in query:
            for entry in shell.entries.values():
                name = entry.creature.name
                if name.lower().startswith(query.lower()):
                    items.append(
                        {"label": name, "value": name, "detail": say("creature")}
                    )
            if shell.chrome.channel is not None and EVERYBODY.startswith(query.lower()):
                detail = say("everyone reads it at once")
                items.append({"label": EVERYBODY, "value": EVERYBODY, "detail": detail})
        there = getattr(shell.focused.agent, "files", None)
        word = f"{ask.get('trigger') or '@'}{query}"
        if there is not None:
            shell.spawn(self._complete_there(there, word, items))
        else:
            items += path_suggestions(self.root(), query)
        self._completed = word if items else ""
        shell.composer.update(suggestions=items)

    async def _complete_there(self, files: Any, word: str, items: list[dict]) -> None:
        """The files of the creature's machine, unless something else is typed by then."""
        query = self._asked
        found = await files.suggestions(query)
        if query == self._asked:
            self._completed = word if items or found else ""
            self.shell.composer.update(suggestions=items + found)
            self.shell.keys.refresh()

    async def _edit(self, text: str) -> None:
        edited = await asyncio.to_thread(self.shell.app.edit_text, text)
        if edited is None:
            self.shell.app.notify(
                say("the editor did not save (set $EDITOR)"), "warning"
            )
            return
        self.set_text(edited.rstrip("\n"))
        self.shell.composer.focus()

    def attach(self, raw: str) -> None:
        """``/attach <path>``: a file or a folder for the next message."""
        raw = raw.strip().strip('"')
        if not raw:
            self.shell.app.notify(say("usage: /attach <path>"), "info")
            return
        path = Path(raw).expanduser()
        if getattr(self.shell.focused.agent, "files", None) is not None:
            # the creature's folder is on the server: from the folder ktui was started in
            path = path.absolute()
        if not path.is_absolute():
            path = self.root() / path
        if not path.exists():
            self.shell.app.notify(say("no file {raw}", raw=raw), "error")
            return
        self.add(path)

    def add(self, path: Path) -> None:
        there = getattr(self.shell.focused.agent, "files", None) is not None
        if there and path.is_dir():
            said = say("{name} is a folder; name files", name=path.name)
            self.shell.app.notify(said, "error")
            return
        if path not in self.files:
            self.files.append(path)
            self.shell.spawn(self._say_not_given(list(self.files), self.shell.focused))
        self.show()

    async def _say_not_given(self, paths: list[Path], entry: "Entry") -> None:
        """Tell what of the last file the creature will not get, before it is sent."""
        try:
            missing, fit = await asyncio.to_thread(
                last_not_given, paths, entry.view.usage.given
            )
        except OSError:
            return
        if missing:
            entry.view.usage.lacks_converter |= missing == "converter"
            self.shell.keys.refresh()
            most = fit.heard if missing == "heard" else fit.watched
            said = say(
                NOT_GIVEN[missing],
                name=paths[-1].name,
                time=clock(most or 0),
                count=fit.pages,
            )
            self.shell.app.notify(said, "info")

    def paste_image(self) -> None:
        """alt+v: the clipboard's image, saved to a temporary file, as an attachment."""
        if ImageGrab is None:
            self.shell.app.notify(say("pasting images needs Pillow"), "warning")
            return
        try:
            image = ImageGrab.grabclipboard()
        except Exception as exc:
            self.shell.app.notify(
                say("no image on the clipboard ({why})", why=exc), "warning"
            )
            return
        if isinstance(image, list):  # files copied in a file manager
            for name in image:
                if Path(name).exists():
                    self.add(Path(name))
            return
        if image is None:
            self.shell.app.notify(say("no image on the clipboard"), "info")
            return
        if self._pasted is None:
            self._pasted = tempfile.TemporaryDirectory(prefix="ktui-paste-")
        folder = Path(self._pasted.name)
        path = folder / f"pasted-{len(list(folder.iterdir())) + 1}.png"
        image.save(path, "PNG")
        self.add(path)

    def show(self) -> None:
        if self.shell.composer is not None:
            self.shell.composer.update(attachments=[_chip(p) for p in self.files])

    def content(self, text: str, entry: "Entry") -> str | list:
        """The message to send: plain text, or text after what it answers, plus the attached
        files and the places of the mentioned ones, which a server is asked for on the way.

        Raises :class:`OSError` when an attached file cannot be read any more; everything
        stays attached then.
        """
        files = list(self.files)
        root = working_dir(entry.agent)
        there = getattr(entry.agent, "files", None) is not None
        found = [] if there else mentioned_files(text, root)
        named = [path for path in found if path not in files]
        quote = self.quote if entry is self.shell.focused else None
        if not files and not named and not quote:
            return text
        parts: list[Any] = (
            [content_part_from_dict(part_of_quote(quote))] if quote else []
        )
        parts += [TextPart(text=text)] if text.strip() else []
        for path in files:
            path.stat()
            parts.append(by_path(path) if there else part_of(path))
        parts += [place_part(path, root) for path in named]
        if quote:
            self.drop_answer()
        self.files.clear()
        self.show()
        return parts

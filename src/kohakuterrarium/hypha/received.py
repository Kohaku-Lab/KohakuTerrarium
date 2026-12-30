"""What another computer answers, made anew from the little that KT takes.

Nothing that comes over a line is used as it came: it may be from a computer that
somebody else holds. Each question of KT has a shape here, and :meth:`Link.ask` gives
back only what fits it; the rest falls away. A question without a shape is not asked.
"""

import re
from collections.abc import Callable, Mapping
from typing import Any

from kohakuterrarium.hypha.errors import ThereError
from kohakuterrarium.utils.wording.signs import signs_shown

# Of one text, and of the entries of one list.
MOST_TEXT = 4 * 1024 * 1024
MOST_ROWS = 20_000
# Of one answer altogether, so that no answer holds up the others for long.
MOST_ENTRIES = 200_000
_MOST_PATH = 4096
_MOST_NUMBER = 2**63

Shape = Callable[[Any], Any]


class WrongShapeError(ValueError):
    """Something that is not what was asked for."""


class _Count:
    """How many entries the answer that is taken now may still have, in all its lists."""

    left = MOST_ENTRIES

    def begin(self) -> None:
        self.left = MOST_ENTRIES

    def take(self, entries: int) -> None:
        self.left -= entries
        if self.left < 0:
            raise TooMuchError("more entries than anybody reads")


class TooMuchError(Exception):
    """An answer as a whole is too large."""


_COUNT = _Count()


def _wrong(value: Any) -> WrongShapeError:
    return WrongShapeError(f"no such value: {type(value).__name__}")


def text(most: int = MOST_TEXT) -> Shape:
    """A text; what is longer is cut."""

    def take(value: Any) -> str:
        if not isinstance(value, str):
            raise _wrong(value)
        return value[:most].encode("utf-8", "replace").decode("utf-8")

    return take


def number(value: Any) -> int:
    """A whole number that fits everywhere."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _wrong(value)
    if abs(value) >= _MOST_NUMBER:
        raise _wrong(value)
    return value


def flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _wrong(value)
    return value


def octets(value: Any) -> bytes:
    if not isinstance(value, bytes):
        raise _wrong(value)
    return value


def nothing(value: Any) -> None:
    """For a question whose answer says only that it is done."""
    return None


def maybe(shape: Shape) -> Shape:
    return lambda value: None if value is None else shape(value)


def one_of(*words: str) -> Shape:
    def take(value: Any) -> str:
        if value not in words:
            raise _wrong(value)
        return value

    return take


def many(shape: Shape, most: int = MOST_ROWS) -> Shape:
    """A list; entries of another shape fall away."""

    def take(value: Any) -> list[Any]:
        if not isinstance(value, list):
            raise _wrong(value)
        found = []
        _COUNT.take(min(len(value), most))
        for one in value[:most]:
            try:
                found.append(shape(one))
            except WrongShapeError:
                continue
        return found

    return take


def by_name(shape: Shape, most: int = MOST_ROWS) -> Shape:
    """A table from texts to ``shape``."""

    def take(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise _wrong(value)
        found = {}
        _COUNT.take(min(len(value), most))
        for name, one in list(value.items())[:most]:
            try:
                found[path(name)] = shape(one)
            except WrongShapeError:
                continue
        return found

    return take


def fields(*needed: str, **shapes: Shape) -> Shape:
    """A table with these fields and no others; without the ``needed`` ones it is wrong."""

    def take(value: Any) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            raise _wrong(value)
        found = {}
        for name, shape in shapes.items():
            if name not in value:
                continue
            try:
                found[name] = shape(value[name])
            except WrongShapeError:
                if name in needed:
                    raise
        if missing := [name for name in needed if name not in found]:
            raise WrongShapeError(f"without {missing[0]}")
        return found

    return take


def path(value: Any) -> str:
    """A name of a file; one that is too long is none, for a cut one is another file."""
    named = text(_MOST_PATH + 1)(value)
    if len(named) > _MOST_PATH or "\0" in named:
        raise _wrong(value)
    return named


def plain_path(value: Any) -> str:
    """A path that may stand in the middle of a sentence of the prompt."""
    named = path(value)
    if not named.isprintable():
        raise _wrong(value)
    return named


def word(value: Any) -> str:
    """A few words in one line, each hidden sign as a mark such as ``[U+202E]``."""
    return signs_shown(" ".join(text(2000)(value).split()), joiners=True)[:200]


HUNK = fields(
    "at", "old", "new", at=number, old=text(), new=text(), above=text(), below=text()
)
# What a tool changed in a file, as ``utils/file/text/change.py`` writes it.
CHANGE = fields(
    "id",
    "path",
    id=word,
    path=path,
    hunks=many(HUNK),
    made=fields("lines", "digest", lines=number, digest=word),
    lost=one_of("size", "text"),
)
CUT = fields(
    "truncated",
    truncated=flag,
    original_text_bytes=number,
    max_output_bytes=number,
    omitted_text_bytes=number,
)


def _read_row(value: Any) -> list[Any]:
    """A read of a creature: path, time, whether a part, when, and how it was."""
    if not isinstance(value, list) or len(value) != 5:
        raise _wrong(value)
    named, *facts = value
    if not all(
        one is None or isinstance(one, (bool, int, float, str)) for one in facts
    ):
        raise _wrong(value)
    return [path(named), *(word(o) if isinstance(o, str) else o for o in facts)]


_READS = many(_read_row)
_PICTURE = re.compile(r"data:image/(?:png|jpeg|gif|webp|bmp);base64,[A-Za-z0-9+/=\s]*")


def _picture(value: Any) -> dict[str, Any]:
    """The address of a picture that holds its bytes; one that names a file or an address
    is none."""
    if not isinstance(value, Mapping) or not isinstance(value.get("url"), str):
        raise _wrong(value)
    if not _PICTURE.fullmatch(value["url"]):
        raise _wrong(value)
    return {"url": value["url"]}


def _part(value: Any) -> dict[str, Any]:
    """A part of an output: a text, or a picture with its bytes in it."""
    kind = value.get("type") if isinstance(value, Mapping) else None
    if kind == "text":
        return {"type": "text", **fields("text", text=text())(value)}
    if kind == "image_url":
        return {
            "type": "image_url",
            **fields("image_url", image_url=_picture)(value),
        }
    raise _wrong(value)


def _output(value: Any) -> str | list[dict[str, Any]]:
    return many(_part, 200)(value) if isinstance(value, list) else text()(value)


_RESULT = fields(
    output=_output,
    exit_code=maybe(number),
    error=maybe(text()),
    metadata=fields(change=CHANGE, refused=flag),
    cut=CUT,
    media=path,
    blocked=text(20_000),
    notes=many(text(2000), 100),
    reads=_READS,
)

_FACTS = fields(
    "exists",
    exists=flag,
    is_file=flag,
    is_dir=flag,
    size=number,
    mtime_ns=number,
    path=path,
)
_DONE = fields(success=flag, size=number)


def _node(value: Any, deep: int = 12) -> dict[str, Any]:
    """An entry of a file tree with what is below it."""
    known = fields(
        "path",
        name=path,
        path=path,
        type=one_of("file", "directory"),
        size=number,
        has_children=flag,
    )(value)
    if deep and isinstance(value.get("children"), list):
        known["children"] = many(lambda one: _node(one, deep - 1))(value["children"])
    return known


_TEXT_FILE = fields(
    "path",
    "content",
    path=path,
    content=text(16 * 1024 * 1024),
    size=number,
    modified=word,
)


def _plain(value: Any, deep: int = 6) -> Any:
    """Data for the eye alone, of no fixed shape: texts, numbers, lists and tables."""
    if value is None or isinstance(value, (bool, float)):
        return value
    if isinstance(value, int):
        return number(value)
    if isinstance(value, str):
        return text()(value)
    if deep and isinstance(value, list):
        return many(lambda one: _plain(one, deep - 1))(value)
    if deep and isinstance(value, Mapping):
        return by_name(lambda one: _plain(one, deep - 1), 1000)(value)
    raise _wrong(value)


_CALLS = "kohakuterrarium.hypha.there.calls:"
_FILES = "kohakuterrarium.hypha.there.files:"
_STATE = "kohakuterrarium.hypha.there.state:"
_GIT = "kohakuterrarium.hypha.there.git:"
_PAGE = "kohakuterrarium.studio.node.at_place.there.page:"
_LIVE = "kohakuterrarium.studio.node.at_place.there.live:"
_SSH = "kohakuterrarium.machines.by_ssh.there."
# The worker of a server that is a machine by SSH alone.
_WORKER = fields(
    "state",
    state=one_of("off", "here", "elsewhere"),
    host=word,
    socket=path,
    laboratory=word,
)
_PAIRING = fields(
    *("id", "address", "host", "host_key", "key"),
    id=word,
    address=word,
    host=word,
    host_key=word,
    key=word,
)

ANSWERS: dict[str, Shape] = {
    f"{_CALLS}run_tool": _RESULT,
    f"{_CALLS}resolved": path,
    f"{_CALLS}left_runs": flag,
    f"{_CALLS}end_left": flag,
    f"{_FILES}facts": _FACTS,
    f"{_FILES}piece": octets,
    f"{_FILES}put_piece": path,
    f"{_FILES}write_piece": maybe(_FACTS),
    f"{_FILES}allow": nothing,
    f"{_FILES}mark_read": _READS,
    f"{_FILES}remove_kept": nothing,
    f"{_STATE}remember": nothing,
    f"{_SSH}look:look": fields(
        *("host", "port", "system", "machine", "libc", "release", "base", "free"),
        *("brought", "installs", "pairing", "worker", "from"),
        host=word,
        port=word,
        system=word,
        machine=word,
        libc=one_of("gnu", "musl"),
        release=word,
        base=plain_path,
        free=number,
        brought=word,
        installs=many(
            fields(
                *("name", "laboratory"),
                name=word,
                version=word,
                laboratory=word,
                megabytes=number,
            ),
            100,
        ),
        **{"from": path},
        pairing=word,
        worker=_WORKER,
    ),
    f"{_SSH}look:users_kts": many(
        fields(
            *("command", "laboratory"),
            command=plain_path,
            version=word,
            laboratory=word,
        ),
        10,
    ),
    f"{_SSH}look:pairings": many(_PAIRING, 10),
    f"{_SSH}worker:keep": nothing,
    f"{_SSH}worker:start": _WORKER,
    f"{_SSH}worker:end": flag,
    f"{_SSH}worker:drop_unused": nothing,
    f"{_SSH}worker:remove": fields("ended", ended=flag, left=text(_MOST_PATH)),
    f"{_STATE}forget": nothing,
    "kohakuterrarium.hypha.there.project:gather": fields(
        "marks", "changed", marks=by_name(word), changed=by_name(text())
    ),
    f"{_GIT}diff": fields("branch", "data", branch=word, data=octets),
    f"{_GIT}changes": fields(
        "files",
        working_dir=path,
        root=maybe(path),
        base=maybe(fields(commit=maybe(word), branch=maybe(word))),
        reason=maybe(word),
        files=many(_plain),
        truncated=flag,
        repos=many(_plain),
    ),
    f"{_GIT}file": fields(
        path=path,
        status=maybe(word),
        kind=maybe(word),
        added=maybe(number),
        removed=maybe(number),
        binary=flag,
        old_path=maybe(path),
        mode_changed=flag,
        readable=flag,
        root=maybe(path),
        reason=maybe(word),
        truncated=flag,
        hunks=many(_plain),
    ),
    "kohakuterrarium.utils.process.shown_env:shown_env": by_name(text(32_000), 2000),
    f"{_FILES}take_back": fields(
        "done",
        "refused",
        done=many(
            fields("key", "path", key=word, path=path, hunk=maybe(HUNK), by=word)
        ),
        refused=many(fields("key", "path", key=word, path=path, reason=word)),
        texts=by_name(maybe(text(16 * 1024 * 1024))),
    ),
    f"{_PAGE}tree": _node,
    f"{_PAGE}browse": fields(
        "directories",
        current=maybe(_node),
        parent=maybe(path),
        roots=many(_node),
        directories=many(_node),
        files=maybe(number),
    ),
    f"{_PAGE}find": fields("children", children=many(_node)),
    f"{_PAGE}read": _TEXT_FILE,
    f"{_PAGE}text": _TEXT_FILE,
    f"{_PAGE}write": _DONE,
    f"{_PAGE}rename": _DONE,
    f"{_PAGE}delete": _DONE,
    f"{_PAGE}mkdir": _DONE,
    f"{_PAGE}space": fields(free=number),
    f"{_PAGE}part": fields(
        "data", "size", "modified", data=octets, size=number, modified=number
    ),
    f"{_PAGE}named": fields("path", "size", path=path, size=number),
    f"{_PAGE}is_folder": fields("path", "exists", path=path, exists=flag),
    f"{_PAGE}new_name": path,
    f"{_PAGE}take": nothing,
    f"{_PAGE}drop": nothing,
    f"{_LIVE}run_line": nothing,
    f"{_LIVE}stop_line": nothing,
    f"{_LIVE}line_news": fields(
        "start",
        "text",
        "cursor",
        "running",
        start=number,
        text=text(),
        cursor=number,
        running=flag,
        code=maybe(number),
        error=text(2000),
        stopped=flag,
        left=many(text(2000), 100),
    ),
}

# What a hand says of its computer once it is ready; parts of it stand in the prompt.
ABOUT = fields(
    system=word,
    platform=word,
    machine=word,
    host=word,
    home=plain_path,
    user=word,
    is_root=flag,
    shell=word,
    python=word,
    brought=flag,
    free_bytes=number,
    folder=plain_path,
)

# What a call tells while it runs, and the frames of streams.
TOLD = fields(writes_to=path, out=number, left=number, command=text(20_000))
FRAMES: dict[str, Shape] = {
    f"{_SSH}carry:carry": fields(ready=flag, data=flag, end=flag, took=number),
    f"{_SSH}install:install": fields(
        ready=flag,
        ok=flag,
        took=number,
        step=one_of("unpack", "libraries", "put"),
        library=word,
        wants=one_of("libraries"),
        failed=one_of(
            "disk_full", "no_build", "no_internet", "not_installed", "not_written"
        ),
        text=word,
    ),
    "kohakuterrarium.hypha.there.streams:connect": fields(
        ready=flag, data=flag, eof=flag
    ),
    f"{_LIVE}terminal": fields(
        "type", type=one_of("output", "error"), data=text(), text=text(2000)
    ),
    f"{_LIVE}watch": fields(
        "type",
        type=one_of("ready", "change", "error"),
        root=path,
        text=text(2000),
        changes=many(
            fields(
                "path",
                "action",
                path=path,
                abs_path=path,
                action=one_of("added", "deleted", "modified"),
            )
        ),
    ),
}


def taken(do: str, answer: Any) -> Any:
    """The answer to the question ``do``, made anew."""
    _COUNT.begin()
    try:
        return ANSWERS[do](answer)
    except (WrongShapeError, TooMuchError) as error:
        raise ThereError(f"The other computer does not answer as KT does: {error}")


def taken_frame(shape: Shape, frame: Any) -> Any:
    """What the other side says by itself, made anew; raises ``ValueError``."""
    _COUNT.begin()
    try:
        return shape(frame)
    except TooMuchError as error:
        raise WrongShapeError(str(error)) from None


__all__ = [
    "ABOUT",
    "ANSWERS",
    "CHANGE",
    "FRAMES",
    "TOLD",
    "WrongShapeError",
    "taken",
    "taken_frame",
]

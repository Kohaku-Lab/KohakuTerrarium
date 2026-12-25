"""The arguments of a ``canvas`` call, those of the former tools included."""

import json
from dataclasses import dataclass
from pathlib import PurePath
from typing import Any

ACTIONS = ("make", "edit", "read")
KINDS = ("page", "doc", "code", "image")
SURFACES = ("canvas", "chat")
# Argument of ``show_app`` -> argument of ``canvas``.
_FORMER = {"html": "content", "patch": "edits"}
_KIND_OF_SUFFIX = {
    **dict.fromkeys((".html", ".htm"), "page"),
    **dict.fromkeys((".md", ".markdown"), "doc"),
    **dict.fromkeys((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"), "image"),
}
_CHANGES = ("content", "path", "edits", "title", "data", "wait_for")
OMITTED = "[canvas content"
# A call that carries less than this stays as it was written.
_WORTH_OMITTING = 600
_OMITTED = (OMITTED, "[app document")


def current_arguments(args: dict[str, Any]) -> dict[str, Any]:
    """``args`` under the names ``canvas`` uses, with the action and kind they mean."""
    out = {_FORMER.get(key, key): value for key, value in args.items()}
    if isinstance(out.get("edits"), str) and out["edits"].strip():
        # In a text format the lines after the first arrive as the content.
        rest = out.pop("content", None) or ""
        out["edits"] = _json(f"{out['edits']}\n{rest}")
    for former, action in (("read", "read"), ("update", "edit")):
        pearl = out.pop(former, None)
        if pearl:
            out.setdefault("action", action)
            out["pearl"] = pearl
    if not out.get("action"):
        changes = any(out.get(key) for key in _CHANGES)
        out["action"] = (
            "read" if not changes else "edit" if out.get("pearl") else "make"
        )
    if out["action"] == "make" and not out.get("kind"):
        out["kind"] = "page" if "html" in args else _kind_of(out.get("path"))
    return out


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("edits must be a JSON list of {find, replace}") from None


def _kind_of(path: Any) -> str:
    if not isinstance(path, str) or not path.strip():
        return ""
    return _KIND_OF_SUFFIX.get(PurePath(path.strip()).suffix.lower(), "code")


@dataclass(frozen=True)
class CanvasCall:
    """One checked call; what it does not say is empty or ``None``."""

    action: str
    kind: str = ""
    title: str = ""
    content: str | None = None
    path: str = ""
    pearl: str = ""
    version: int | None = None
    edits: Any = None
    data: Any = None
    surface: str = ""
    wait_for: tuple[str, ...] = ()
    timeout_s: float | None = None

    @property
    def new_text(self) -> bool:
        return self.content is not None or bool(self.path) or self.edits is not None

    @property
    def changes(self) -> bool:
        """Whether an edit has anything to change besides waiting."""
        return self.new_text or bool(self.title) or self.data is not None


def parse_call(args: dict[str, Any]) -> CanvasCall:
    """Check the arguments of a call; raises ``ValueError`` with what is wrong."""
    args = current_arguments(args)
    action = args["action"]
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {', '.join(ACTIONS)}")
    kind = args.get("kind") or ""
    if action == "make" and kind not in KINDS:
        raise ValueError(f"make needs a kind: {', '.join(KINDS)}")
    surface = args.get("surface") or ""
    if surface and surface not in SURFACES:
        raise ValueError(f"surface must be one of {', '.join(SURFACES)}")
    content, edits = args.get("content"), args.get("edits") or None
    if content is not None and not isinstance(content, str):
        raise ValueError("content must be text")
    if isinstance(content, str) and content.startswith(_OMITTED):
        raise ValueError(
            "that content is a placeholder left by compaction; read the pearl "
            "first (action=read)"
        )
    path, pearl = _text(args, "path"), _text(args, "pearl")
    # Some models send every argument, the unused ones empty.
    if content == "" and (path or edits or action != "make"):
        content = None
    if content is not None and path:
        raise ValueError("give either content or path, not both")
    if edits is not None and (content is not None or path):
        raise ValueError("give either edits or the whole new content, not both")
    if action == "edit" and not pearl:
        raise ValueError("edit needs the id of a pearl")
    return CanvasCall(
        action=action,
        kind=kind,
        title=_text(args, "title"),
        content=content,
        path=path,
        pearl=pearl,
        version=_number(args.get("version", args.get("based_on"))),
        edits=edits,
        data=args.get("data"),
        surface=surface,
        wait_for=_names(args.get("wait_for")),
        timeout_s=_seconds(args.get("timeout_s")),
    )


def _text(args: dict[str, Any], name: str) -> str:
    value = args.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    return value.strip()


def _number(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("version must be a version number") from None


def _names(value: Any) -> tuple[str, ...]:
    if not value:
        return ()
    if not isinstance(value, list) or not all(isinstance(n, str) for n in value):
        raise ValueError("wait_for must be a list of message names")
    return tuple(value)


def _seconds(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("timeout_s must be a number of seconds") from None


def shortened_arguments(args: dict[str, Any]) -> dict[str, Any] | None:
    """The arguments of an old call without the content it carried, when that is long."""
    held = {key: args.get(key) for key in ("content", "html", "edits", "patch")}
    text = held["content"] if isinstance(held["content"], str) else held["html"]
    if isinstance(text, str) and text.startswith(_OMITTED):
        return None
    if not (isinstance(text, str) and text) and not (held["edits"] or held["patch"]):
        return None
    if len(json.dumps(held, ensure_ascii=False, default=str)) < _WORTH_OMITTING:
        return None
    size = len(text.encode("utf-8")) if isinstance(text, str) else 0
    what = f"{size // 1024 + 1} KB" if size else "edits"
    target = args.get("pearl") or args.get("update") or "the id in this call's result"
    kept = {key: value for key, value in args.items() if key not in held}
    kept["html" if held["html"] or held["patch"] else "content"] = (
        f"{OMITTED} ({what}) omitted after compaction; if the call succeeded, canvas "
        f"with action=read and pearl={target} shows it as it is now]"
    )
    return kept


__all__ = [
    "OMITTED",
    "CanvasCall",
    "current_arguments",
    "parse_call",
    "shortened_arguments",
]

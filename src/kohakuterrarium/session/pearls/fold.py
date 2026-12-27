"""Fold recorded events into pearls and their numbered versions."""

import json
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import unquote

from kohakuterrarium.session.pearls.record import (
    EVENT_TYPE,
    IMAGE_TYPES,
    PAGE_RENDERER,
    image_pearl_id,
    is_deletion,
    is_return,
)
from kohakuterrarium.session.store.events.carried import INHERITED, is_carried

_VERSION_FIELDS = (
    "kind",
    "title",
    "artifact",
    "media_type",
    "size",
    "made_by",
    "by",
    "change",
    "data",
    "allowed_hosts",
)


def fold_pearls(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The pearls ``events`` describe, in the order they were first made.

    ``events`` are one creature's records on one conversation branch, oldest
    first. Sessions without ``pearl_version`` events are read from the widget
    and image results that made the pearls.
    """
    return read_pearls(events)[0]


def read_pearls(
    events: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """:func:`fold_pearls`, and the pearls the user deleted: the artifacts of each."""
    fold = _Fold()
    for event in events:
        if isinstance(event, dict):
            fold.add(event)
    pearls = fold.result()
    present = {pearl["pearl_id"] for pearl in pearls}
    return pearls, {
        pearl_id: sorted(artifacts)
        for pearl_id, artifacts in fold.deleted.items()
        if pearl_id not in present
    }


def gone_pearls(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The pearls the user deleted, by id, as :func:`fold_pearls` had them before."""
    fold = _Fold()
    for event in events:
        if isinstance(event, dict):
            fold.add(event)
    present = {pearl["pearl_id"] for pearl in fold.result()}
    return {
        pearl_id: pearl
        for pearl_id, pearl in fold.gone.items()
        if pearl_id not in present and pearl["versions"]
    }


class _Fold:
    def __init__(self) -> None:
        self._pearls: dict[str, dict[str, Any]] = {}
        # What each deleted pearl was.
        self.gone: dict[str, dict[str, Any]] = {}
        # The content each deleted pearl had.
        self.deleted: dict[str, set[str]] = {}
        self._carried = self._inherited = False

    def add(self, event: dict[str, Any]) -> None:
        self._carried = is_carried(event)
        self._inherited = INHERITED in event
        match event.get("type"):
            case kind if kind == EVENT_TYPE and is_deletion(event):
                pearl_id = str(event.get("pearl_id") or "")
                if pearl_id in self._pearls:
                    self.gone[pearl_id] = self._pearls.pop(pearl_id)
                held = self.deleted.setdefault(pearl_id, set())
                held.update(event.get("artifacts") or ())
            case kind if kind == EVENT_TYPE and is_return(event):
                pearl_id = str(event.get("pearl_id") or "")
                if pearl_id in self.gone and pearl_id not in self._pearls:
                    self._pearls[pearl_id] = self.gone.pop(pearl_id)
                    self.deleted.pop(pearl_id, None)
            case kind if kind == EVENT_TYPE:
                self._recorded(event)
            case "widget" if event.get("renderer") == PAGE_RENDERER:
                pearl = self._pearl(str(event.get("widget_id") or ""), "page")
                pearl["surface"] = event.get("surface") or "canvas"
                pearl["state"] = dict(event.get("state") or {})
                self._page(pearl, event, event.get("spec"), event.get("title"))
            case "widget_update":
                pearl = self._pearls.get(str(event.get("widget_id") or ""))
                patch = event.get("patch")
                if pearl is not None and isinstance(patch, dict):
                    self._page(pearl, event, patch.get("spec"), patch.get("title"))
            case "widget_state":
                pearl = self._pearls.get(str(event.get("widget_id") or ""))
                if pearl is not None and isinstance(event.get("state"), dict):
                    pearl["state"] = dict(event["state"])
                    pearl["inherited"] &= self._inherited
            case "tool_result":
                self._image(event)

    def result(self) -> list[dict[str, Any]]:
        pearls = [pearl for pearl in self._pearls.values() if pearl["versions"]]
        for pearl in pearls:
            numbers = {}
            for number, version in enumerate(pearl["versions"], start=1):
                version["number"] = number
                numbers.update(dict.fromkeys(version["ids"], number))
            for version in pearl["versions"]:
                version["change"] = _shown_change(version, numbers)
        return pearls

    def _pearl(self, pearl_id: str, kind: str) -> dict[str, Any]:
        return self._pearls.setdefault(
            pearl_id,
            {
                "pearl_id": pearl_id,
                "kind": kind,
                "title": "",
                "surface": "canvas",
                "state": {},
                # Whether all of it is from before a bud went its own way.
                "inherited": True,
                "versions": [],
            },
        )

    def _recorded(self, event: dict[str, Any]) -> None:
        pearl_id, version_id = event.get("pearl_id"), event.get("version_id")
        if not pearl_id or not version_id or not event.get("artifact"):
            return
        pearl = self._pearl(str(pearl_id), str(event.get("kind") or "page"))
        if event.get("surface"):
            pearl["surface"] = event["surface"]
        version = {key: event[key] for key in _VERSION_FIELDS if key in event}
        version["change"] = dict(event.get("change") or {"kind": "made"})
        self._append(pearl, event, version, version_id, recorded=True)

    def _page(
        self, pearl: dict[str, Any], event: dict[str, Any], spec: Any, title: Any
    ) -> None:
        """A version read from an app widget, or a rename when only the title changed."""
        pearl["inherited"] &= self._inherited
        if isinstance(title, str) and title:
            pearl["title"] = title
        sha = spec.get("sha256") if isinstance(spec, dict) else None
        if not isinstance(sha, str) or not spec.get("document_url"):
            return
        version = {
            "kind": "page",
            "title": pearl["title"],
            "artifact": f"apps/docs/{sha}.html",
            "media_type": "text/html",
            "size": None,
            "made_by": "creature",
            "change": {"kind": "made"},
            "data": spec.get("data"),
            "allowed_hosts": list(spec.get("allowed_hosts") or []),
        }
        self._append(pearl, event, version, event_version_id(event), recorded=False)

    def _image(self, event: dict[str, Any]) -> None:
        preview = event.get("canvas_preview")
        if not isinstance(preview, dict) or preview.get("kind") != "image":
            return
        path, url = str(preview.get("file_path") or ""), preview.get("content")
        artifact = _artifact_of(url)
        if not path or not artifact:
            return
        known = preview.get("pearl_id")
        pearl = self._pearl(str(known or image_pearl_id(path)), "image")
        if any(v["recorded"] and v["artifact"] == artifact for v in pearl["versions"]):
            return
        version = {
            "kind": "image",
            "title": _file_name(path),
            "artifact": artifact,
            "media_type": IMAGE_TYPES.get(str(preview.get("lang")), "image/png"),
            "size": preview.get("bytes") or None,
            "made_by": "creature",
            "change": {"kind": "made"},
        }
        self._append(pearl, event, version, event_version_id(event), recorded=False)

    def _append(
        self,
        pearl: dict[str, Any],
        event: dict[str, Any],
        version: dict[str, Any],
        version_id: str,
        *,
        recorded: bool,
    ) -> None:
        """Add ``version``; content equal to the newest version is that same version.

        A row that only repeats content the user deleted since adds nothing.
        """
        deleted = self.deleted.get(pearl["pearl_id"], set())
        if self._carried and version["artifact"] in deleted:
            return
        deleted.discard(version["artifact"])
        pearl["inherited"] &= self._inherited
        if version.get("title"):
            pearl["title"] = version["title"]
        last = pearl["versions"][-1] if pearl["versions"] else None
        if last is not None and _content(last) == _content(version):
            last["ids"].append(version_id)
            if recorded and not last["recorded"]:
                last.update(version, version_id=version_id, recorded=True)
            last["title"] = version.get("title") or last["title"]
            return
        pearl["versions"].append(
            {
                **version,
                "version_id": version_id,
                "ids": [version_id],
                "recorded": recorded,
                "made_at": event.get("ts"),
            }
        )


def _shown_change(version: dict[str, Any], numbers: dict[str, int]) -> dict[str, Any]:
    """The change with a restored version's number, and only the first one ``made``."""
    change = version["change"]
    if change.get("from") is not None:
        return {"kind": "restored", "number": numbers.get(change["from"])}
    if change.get("kind") == "made" and version["number"] > 1:
        return {"kind": "updated"}
    return change


def _content(version: dict[str, Any]) -> tuple[str, str]:
    data = json.dumps(version.get("data"), sort_keys=True, default=str)
    return str(version.get("artifact")), data


def event_version_id(event: dict[str, Any]) -> str:
    """The id of the version that an event made which does not name one."""
    return f"e_{event.get('event_id')}"


def _artifact_of(url: Any) -> str:
    """The artifact path inside a served artifact URL, or an empty string."""
    if not isinstance(url, str) or not url.startswith("/api/sessions/"):
        return ""
    _, found, path = url.partition("/artifacts/")
    return unquote(path) if found else ""


def _file_name(path: str) -> str:
    parts = PureWindowsPath(path) if "\\" in path else PurePosixPath(path)
    return parts.name or path

"""Saves the profile file into what the user wrote: comments and order stay."""

import io
from typing import Any

import yaml

from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ruamel = deferred_module("ruamel.yaml")


def profile_text(data: dict[str, Any], written: bytes) -> bytes:
    """``data`` as YAML, laid out like ``written`` where the two agree."""
    plain = yaml.safe_dump(data, default_flow_style=False, sort_keys=False)
    if written.strip():
        try:
            stored = yaml.safe_load(plain)
            text = _into(written.decode("utf-8-sig"), stored)
            if yaml.safe_load(text) == stored:
                return text.encode("utf-8")
        except Exception as exc:
            logger.debug("Profile file is laid out anew", error=type(exc).__name__)
    return plain.encode("utf-8")


def _into(written: str, data: dict[str, Any]) -> str:
    editor = ruamel.YAML(typ="rt")
    editor.preserve_quotes = True
    editor.width = 4096
    document = editor.load(written.replace("\r\n", "\n"))
    _merge(document, data)
    stream = io.StringIO()
    editor.dump(document, stream)
    return stream.getvalue()


def _merge(target: Any, data: dict[str, Any]) -> None:
    for key in [key for key in target if key not in data]:
        del target[key]
    for key, value in data.items():
        old = target.get(key)
        if isinstance(value, dict) and isinstance(old, dict) and value and old:
            _merge(old, value)
        elif key not in target or old != value:
            target[key] = value


__all__ = ["profile_text"]

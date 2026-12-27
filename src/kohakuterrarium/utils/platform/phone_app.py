"""The Java classes of the app that KT runs in on a phone."""

import importlib
from functools import cache
from typing import Any

from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


@cache
def app_class(name: str) -> Any:
    """The class ``name`` of the app; None where KT runs in no app. Blocks the first time."""
    if not is_mobile_profile():
        return None
    try:
        return importlib.import_module("java").jclass(f"org.kohaku.terrarium.{name}")
    except Exception:  # noqa: BLE001 - an app from before, or no app at all
        return None


__all__ = ["app_class"]

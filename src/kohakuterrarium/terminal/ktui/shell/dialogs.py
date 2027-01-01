"""Dialogs that follow one another."""

from collections.abc import Callable
from typing import Any

from kohakutui import App
from kohakutui.ui import Component, Node


async def answer_of(
    app: App,
    spec: Component,
    on_open: Callable[[Node], Any] | None = None,
    unseen: float = 0.0,
    following: Callable[[Any], Component | None] | None = None,
) -> Any:
    """The answer to the dialog ``spec``, or to the last of those after it.

    It takes no key before it was on screen for ``unseen`` seconds. A dialog that
    ``following`` returns for an answer takes its place at once: no key goes past it. What
    is typed after esc closed such a one is for what lies under it, however busy KT is.
    """
    shown, settle = spec, unseen
    followed = None if following is None else True
    while shown is not None:
        answer = await app.run_dialog_async(
            shown, on_open=on_open, settle=settle, followed=followed
        )
        shown, settle = following(answer) if following else None, 0.0
    return answer


__all__ = ["answer_of"]

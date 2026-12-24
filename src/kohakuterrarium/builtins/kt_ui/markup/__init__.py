"""The inline markup of ``kt.ui``: finds the ``<ui>`` blocks of a reply (``split``), reads
their tags (``lex``) and turns each into a spec that can be drawn (``convert``)."""

from kohakuterrarium.builtins.kt_ui.markup.convert import (
    Reading,
    convert_block,
    read_block,
)
from kohakuterrarium.builtins.kt_ui.markup.split import (
    may_have_markup,
    may_open_block,
    split_message,
)

__all__ = [
    "Reading",
    "convert_block",
    "may_have_markup",
    "may_open_block",
    "read_block",
    "split_message",
]

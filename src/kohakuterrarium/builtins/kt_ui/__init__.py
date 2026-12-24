"""The ``kt.ui`` declarative format: inline markup, spec validation, expressions, text fallback.

An assistant reply carries ``<ui>`` blocks (:func:`split_message`); each block
is read into a spec (:func:`read_block`), which :func:`render_fallback` turns into
text. :func:`validate_spec` checks a spec that a model wrote as JSON. The web frontend implements the
same markup and expression rules; both run the shared conformance files
``tests/fixtures/kt_ui_markup.json`` and ``tests/fixtures/kt_ui_expressions.json``.
"""

from kohakuterrarium.builtins.kt_ui.expr import (
    ExprError,
    evaluate,
    interpolate,
    parse,
    to_display,
)
from kohakuterrarium.builtins.kt_ui.fallback import render_fallback
from kohakuterrarium.builtins.kt_ui.markup import (
    Reading,
    convert_block,
    read_block,
    split_message,
)
from kohakuterrarium.builtins.kt_ui.spec import (
    SpecError,
    ValidatedSpec,
    json_schema,
    validate_spec,
)

__all__ = [
    "ExprError",
    "Reading",
    "SpecError",
    "ValidatedSpec",
    "convert_block",
    "evaluate",
    "interpolate",
    "json_schema",
    "parse",
    "read_block",
    "render_fallback",
    "split_message",
    "to_display",
    "validate_spec",
]

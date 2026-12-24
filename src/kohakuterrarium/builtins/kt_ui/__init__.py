"""The ``kt.ui`` declarative format: inline markup, spec validation, expressions, text fallback.

An assistant reply carries ``<ui>`` blocks (:func:`split_message`); each block
is read into a spec (:func:`read_block`), which :func:`render_fallback` turns into
text. :func:`validate_spec` checks a spec that a model wrote as JSON. The web frontend implements the
same markup and expression rules; both run the shared conformance files
``tests/fixtures/kt_ui_markup.json`` and ``tests/fixtures/kt_ui_expressions.json``.
"""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPR = "kohakuterrarium.builtins.kt_ui.expr"
_MARKUP = "kohakuterrarium.builtins.kt_ui.markup"
_SPEC = "kohakuterrarium.builtins.kt_ui.spec"

__getattr__, __dir__ = lazy_exports(
    __name__,
    {
        "ExprError": _EXPR,
        "Reading": _MARKUP,
        "SpecError": _SPEC,
        "ValidatedSpec": _SPEC,
        "convert_block": _MARKUP,
        "evaluate": _EXPR,
        "interpolate": _EXPR,
        "json_schema": _SPEC,
        "parse": _EXPR,
        "read_block": _MARKUP,
        "render_fallback": "kohakuterrarium.builtins.kt_ui.fallback",
        "split_message": _MARKUP,
        "to_display": _EXPR,
        "validate_spec": _SPEC,
    },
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

"""What every code generator offers, without the parser it works with."""

import ast
from typing import Protocol


class RoundTripError(ValueError):
    """Raised when an AST-based round-trip cannot preserve the file."""


class NotPythonError(ValueError):
    """A piece of source that Python cannot parse: where, and what Python says.

    ``part`` names the method whose body it is; empty for a whole file.
    """

    def __init__(self, line: int, reason: str, part: str = "") -> None:
        where = f"{part}, line {line}" if part else f"line {line}"
        super().__init__(f"{where}: {reason}")
        self.line = line
        self.reason = reason
        self.part = part


def check_python(source: str, part: str = "", skipped: int = 0) -> None:
    """Raise ``NotPythonError`` unless ``source`` parses.

    ``skipped`` counts the lines above ``source`` that the writer also sees.
    """
    try:
        ast.parse(source)
    except SyntaxError as e:
        raise NotPythonError((e.lineno or 1) + skipped, e.msg, part) from e


class Codegen(Protocol):
    """Protocol implemented by each per-kind codegen module.

    ``class_name`` is the class to read and write in a file that holds several.
    """

    def render_new(self, form: dict) -> str: ...
    def update_existing(
        self, source: str, form: dict, execute_body: str, class_name: str = ""
    ) -> str: ...
    def parse_back(self, source: str, class_name: str = "") -> dict: ...


__all__ = ["Codegen", "NotPythonError", "RoundTripError", "check_python"]

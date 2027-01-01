"""Render Jinja prompts and resolve reusable fragments from packages or files."""

from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

from kohakuterrarium.packages.slots.slots import resolve_package_prompt
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.limits import is_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
jinja2 = deferred_module("jinja2")
SandboxedEnvironment = deferred("jinja2.sandbox:SandboxedEnvironment")


def read_fragment(template: str) -> tuple[str, str, Callable[[], bool]] | None:
    """What an include names: a fragment of a package, else a file."""
    path: Path | None = None
    try:
        path = resolve_package_prompt(template)
    except ValueError as exc:
        # Report collisions through Jinja's expected loader exception.
        logger.error("Prompt fragment collision", fragment=template, error=str(exc))
        raise jinja2.TemplateNotFound(template, message=str(exc)) from exc

    if path is None:
        candidate = Path(template)
        if candidate.exists() and candidate.is_file():
            path = candidate.resolve()

    if path is None or not path.exists() or not is_open(path):
        return None

    source = path.read_text(encoding="utf-8")
    mtime = path.stat().st_mtime

    def uptodate() -> bool:
        try:
            return path.stat().st_mtime == mtime
        except OSError:
            return False

    return source, str(path), uptodate


@cache
def _env() -> Any:
    """Prompts come from creature folders: a template reads its variables, runs no code."""
    return SandboxedEnvironment(
        loader=jinja2.FunctionLoader(read_fragment),
        autoescape=False,  # Prompt text must remain literal.
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_template(template: str, **variables: Any) -> str:
    """Render a Jinja prompt with variables and package-aware includes."""
    try:
        jinja_template = _env().from_string(template)
        result = jinja_template.render(**variables)
        return result
    except jinja2.TemplateSyntaxError as e:
        # ``message`` is reserved by LogRecord and cannot be an extra field.
        logger.error("Template syntax error", line=e.lineno, error=str(e))
        raise


def render_template_safe(template: str, **variables: Any) -> str:
    """Render a prompt, returning the source unchanged on any failure."""
    try:
        return render_template(template, **variables)
    except Exception as e:
        logger.warning("Template rendering failed, using original", error=str(e))
        return template


class PromptTemplate:
    """Compile a reusable Jinja prompt once for repeated rendering."""

    def __init__(self, template: str):
        """Compile the provided Jinja source."""
        self._source = template
        self._template = _env().from_string(template)

    def render(self, **variables: Any) -> str:
        """Render the compiled template with supplied variables."""
        return self._template.render(**variables)

    @property
    def source(self) -> str:
        """Return the original uncompiled template source."""
        return self._source

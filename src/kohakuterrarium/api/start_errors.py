"""What a page is told when a creature or a team cannot be started."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import HTTPException

from kohakuterrarium.errors import KTError, NotFoundError, error_text
from kohakuterrarium.packages.installed.at_fault import with_package
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
explained_text = deferred("kohakuterrarium.utils.install.trouble:explained_text")


@contextmanager
def reasons_told() -> Iterator[None]:
    """Answer an error that has no answer of its own, as one of a package's code, with
    what it says and the name of the package."""
    try:
        yield
    except (HTTPException, KTError, OSError):
        raise
    except Exception as error:
        logger.error("Start failed", error=str(error), exc_info=True)
        said = explained_text(error) or with_package(
            error, error_text(error) or type(error).__name__
        )
        raise HTTPException(500, said) from error


@contextmanager
def start_errors_told() -> Iterator[None]:
    """:func:`reasons_told`, where a value or a file that was asked for is no good."""
    with reasons_told():
        try:
            yield
        except NotFoundError:
            raise
        except (ValueError, KeyError, FileNotFoundError) as error:
            raise HTTPException(400, error_text(error)) from error


__all__ = ["reasons_told", "start_errors_told"]

"""What becomes of a start on a worker that fails, or whose end is not known."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from kohakuterrarium.errors import UnansweredError
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.terrarium.service.node.unanswered import (
    LOST,
    OF_ADDS,
    OF_STARTS,
    kind_of,
    not_answered,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@contextmanager
def cut_off_told(
    service: Any, machine: str, *, joins: bool = False, asked: bool = True
) -> Iterator[None]:
    """Raise :class:`UnansweredError` when ``machine`` does not answer in the block.

    It says that the start may have happened. ``asked`` says that the machine was
    asked for something before, so that one which is not there any more may have
    started it too.
    """
    codes = OF_ADDS if joins else OF_STARTS
    try:
        yield
    except UnansweredError:
        raise
    except KeyError as exc:
        if not asked or machine in service.connected_nodes():
            raise
        raise not_answered(codes[LOST], machine) from exc
    except Exception as exc:
        if (code := codes.get(kind_of(exc))) is None:
            raise
        raise not_answered(code, machine) from exc


@asynccontextmanager
async def undone_on_failure(undo: Callable[[], Awaitable[None]]) -> AsyncIterator[None]:
    """Run ``undo`` to its end when the block fails or is cancelled.

    What may have started before its machine fell silent stays. The caller always
    gets the failure of the block, not one of ``undo``.
    """

    async def take_back() -> None:
        try:
            await undo()
        except Exception:
            logger.warning("A failed start was not taken back", exc_info=True)

    try:
        yield
    except UnansweredError:
        raise
    except BaseException:
        await finish_owned(take_back())
        raise


__all__ = ["cut_off_told", "undone_on_failure"]

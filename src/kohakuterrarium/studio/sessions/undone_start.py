"""What becomes of a start on a worker that fails, or whose end is not known."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from kohakuterrarium.errors import StartCutOffError
from kohakuterrarium.laboratory._internal.client import RequestAbortedError
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@contextmanager
def cut_off_told(
    service: Any, machine: str, *, joins: bool = False, asked: bool = True
) -> Iterator[None]:
    """Raise :class:`StartCutOffError` when the line to ``machine`` breaks in the block.

    ``asked`` says that the machine was asked for something before, so that one
    which is not there any more may have started it too.
    """
    try:
        yield
    except (RequestAbortedError, NodeLostError) as exc:
        raise StartCutOffError(machine, joins=joins) from exc
    except KeyError as exc:
        if not asked or machine in service.connected_nodes():
            raise
        raise StartCutOffError(machine, joins=joins) from exc


@asynccontextmanager
async def undone_on_failure(undo: Callable[[], Awaitable[None]]) -> AsyncIterator[None]:
    """Run ``undo`` to its end when the block fails or is cancelled.

    What may have started before its machine was lost stays. The caller always gets
    the failure of the block, not one of ``undo``.
    """

    async def take_back() -> None:
        try:
            await undo()
        except Exception:
            logger.warning("A failed start was not taken back", exc_info=True)

    try:
        yield
    except StartCutOffError:
        raise
    except BaseException:
        await finish_owned(take_back())
        raise


__all__ = ["cut_off_told", "undone_on_failure"]

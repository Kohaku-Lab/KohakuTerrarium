"""The operations of a manager behind one call."""

import asyncio
from collections.abc import Mapping
from typing import Any

from kohakuterrarium.builtins.plugins.gems.specs import TOOL_SPECS
from kohakuterrarium.errors import InvalidRequestError, KTError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.adjust import adjust
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.change.change import change
from kohakuterrarium.studio.manage.catalog import projects
from kohakuterrarium.studio.manage.look import glance, look
from kohakuterrarium.studio.manage.point.point import point
from kohakuterrarium.studio.manage.record.entries import named_session
from kohakuterrarium.studio.manage.send import send
from kohakuterrarium.studio.manage.start import start
from kohakuterrarium.studio.manage.targets import Targets
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Manage:
    """What can be done in the KT of one account.

    Plain data goes in and words come out, so a caller may as well be outside this
    process. Mistakes of the caller come back as a failed :class:`Outcome`.
    """

    def __init__(self, service: Any, reach: Reach) -> None:
        self._service = service
        self.reach = reach
        self.targets = Targets(service, reach)

    @staticmethod
    def tools() -> list[dict[str, Any]]:
        """Name, description and parameters of every operation."""
        return [dict(spec) for spec in TOOL_SPECS]

    async def call(
        self,
        caller: Caller,
        name: str,
        args: dict[str, Any],
        *,
        book: Book,
        call_id: str = "",
        worker: str = "",
    ) -> Outcome:
        """Carry out one operation; ``worker`` is what it starts if none is named."""
        try:
            _check_names(name, args)
            return await self._run(caller, name, args, book, call_id, worker)
        except (KTError, ValueError, KeyError, OSError) as exc:
            text = str(exc.args[0]) if isinstance(exc, KeyError) else str(exc)
            return Outcome(text, failed=True)
        except Exception as exc:  # noqa: BLE001 - the caller goes on with its turn
            logger.exception("A call of a manager failed", tool_name=name)
            return Outcome(f"{type(exc).__name__}: {exc}", failed=True)

    async def glance(
        self, caller: Caller, since: float, earlier: Mapping[str, float]
    ) -> tuple[str, str]:
        """What runs, and which saved sessions something happened in after ``since``.

        ``earlier`` has the machines whose sessions count from a time before.
        """
        return await glance(self._service, self.reach, caller, since, earlier)

    async def silent(self) -> set[str]:
        """The machines with projects of the account that cannot be asked now."""
        rows = await asyncio.to_thread(projects, self.reach)
        away = {row["node"] for row in rows if row["node"]}
        return away - set(await link.machines(as_engine(self._service)))

    async def _run(
        self,
        caller: Caller,
        name: str,
        args: dict[str, Any],
        book: Book,
        call_id: str,
        worker: str,
    ) -> Outcome:
        service, reach, targets = self._service, self.reach, self.targets
        match name:
            case "kt_look":
                return await look(service, reach, caller, book, args)
            case "kt_start":
                return await start(
                    service,
                    reach,
                    caller,
                    book,
                    targets,
                    args,
                    call_id=call_id,
                    worker=worker,
                )
            case "kt_send":
                return await send(service, reach, caller, book, targets, args)
            case "kt_change":
                return await change(service, reach, caller, book, targets, args)
            case "kt_set":
                return await adjust(service, reach, args)
            case "kt_point":
                return await point(service, reach, args)
            case "kt_work":
                named = await named_session(service, args, caller.home)
                return book.work(args, named)
        return Outcome(f"There is no operation {name!r}", failed=True)


def _check_names(name: str, args: dict[str, Any]) -> None:
    """Refuse an argument the operation does not have, naming those it has."""
    spec = next((spec for spec in TOOL_SPECS if spec["name"] == name), None)
    known = spec["parameters"]["properties"] if spec else args
    unknown = [key for key in args if key not in known]
    if unknown:
        raise InvalidRequestError(
            f"{name} has no {', '.join(map(repr, unknown))}. It takes: "
            f"{', '.join(known)}. Nothing was done."
        )


__all__ = ["Manage"]

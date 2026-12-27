"""The output of a command that runs elsewhere, in a file here while it runs."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.tools.whole_output import new_output_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So much of one output is written here while it runs.
MOST_SHOWN = 256 * 1024 * 1024
# So many ended commands of one call may have left something.
MOST_LEFT = 100


class Mirror:
    """Writes what comes over the line to a file that the views of a job read."""

    def __init__(self, tool: str, context: Any) -> None:
        self._tool, self._context = tool, context
        self._file: Any = None
        self._room = MOST_SHOWN
        self._over, self._left = False, 0
        self.left: Callable[[int, str], None] = lambda *_: None

    def hear(self, frame: dict[str, Any], body: bytes) -> None:
        """What the running call tells."""
        if self._over and "left" not in frame:
            return
        if "writes_to" in frame:
            self._begin(str(frame["writes_to"]))
        elif "out" in frame and self._file is not None:
            if frame["out"]:
                self._write(f"\n... [{frame['out']} bytes not shown here]\n".encode())
            self._write(body)
        elif "left" in frame and self._left < MOST_LEFT:
            self._left += 1
            self.left(int(frame["left"]), str(frame.get("command") or ""))

    def _begin(self, there: str) -> None:
        report = getattr(self._context, "report_output_file", None)
        if report is None or self._file is not None:
            return
        try:
            self._file = new_output_file(self._tool)
        except OSError as error:
            logger.warning("No file for a running output", error=str(error))
            return
        report(Path(self._file.name), there)

    def _write(self, data: bytes) -> None:
        self._room -= len(data)
        if self._room < 0:
            return
        try:
            self._file.write(data)
            self._file.flush()
        except OSError as error:
            logger.debug("A running output was not shown", error=str(error))

    def end(self, *, keep: bool) -> None:
        """The call is over; its result says all unless it was cut or stopped."""
        self._over = True
        if self._file is None:
            return
        self._file.close()
        if not keep:
            Path(self._file.name).unlink(missing_ok=True)


class LeftThere:
    """Programs that an ended command left running at another place."""

    def __init__(self, link: Any, number: int) -> None:
        self._link, self._number = link, number
        self._runs, self._asking = True, None

    def runs(self) -> bool:
        """Whether they ran when they were last asked for; asks again beside this."""
        if self._runs and self._link.alive and self._asking is None:
            self._asking = self._link.start(self._look())
        return self._runs and self._link.alive

    async def _look(self) -> None:
        try:
            self._runs = await self._link.ask(
                "kohakuterrarium.hypha.there.calls:left_runs", number=self._number
            )
        except Exception as error:  # noqa: BLE001 - it is asked again
            logger.debug("Not known what still runs there", error=str(error))
        finally:
            self._asking = None

    async def end(self) -> bool:
        ended = await self._link.ask(
            "kohakuterrarium.hypha.there.calls:end_left", number=self._number
        )
        self._runs = not ended
        return ended


__all__ = ["LeftThere", "Mirror"]

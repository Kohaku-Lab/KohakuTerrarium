"""Discard module-level output for headless, batch and hosted execution.

Router observers and session stores still receive events; only the default sink
is suppressed to prevent concurrent console interleaving.
"""

from typing import Any

from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class HostedOutput(BaseOutputModule):
    """In place of the terminal on a server: its clients show the text and answer."""

    async def _on_start(self) -> None:
        logger.debug("Output started (all writes discarded)")

    async def _on_stop(self) -> None:
        logger.debug("Output stopped")

    async def write(self, content: str) -> None:
        """Discard complete content."""

    async def write_stream(self, chunk: str) -> None:
        """Discard a streaming chunk."""

    async def flush(self) -> None:
        """Complete the no-op flush contract."""


class NoneOutput(HostedOutput):
    """Discard sink writes without suppressing router-level observers."""

    # No prompt can be rendered, so interactive tools must not wait for replies.
    supports_interactive: bool = False
    discards = True


def leave_terminal(router: Any) -> None:
    """Take a default output that prints on the terminal off a creature's router."""
    if isinstance(router.default_output, StdoutOutput):
        router.default_output = HostedOutput()

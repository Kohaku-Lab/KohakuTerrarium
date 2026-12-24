"""A recognizer without a microphone: every typed line counts as spoken."""

import asyncio
import sys

from asr import ASRModule, ASRResult


class ConsoleASR(ASRModule):
    """Read lines from the console in place of speech."""

    async def _start_listening(self) -> None:
        print("[ConsoleASR] Type what you would say, and press Enter.")

    async def _stop_listening(self) -> None:
        """Nothing runs between two lines."""

    async def _transcribe(self) -> ASRResult | None:
        line = await asyncio.to_thread(sys.stdin.readline)
        if not line:
            # The end of the input: the creature stops.
            self.exit_requested = True
            return None
        return ASRResult(text=line.strip())

"""The base of an input that listens: transcriptions become messages of the user.

``console_asr.py`` and ``whisper_asr.py`` are two of them. Another speech
recognizer needs the same three methods.
"""

import asyncio
from abc import abstractmethod
from dataclasses import dataclass

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ASRResult:
    """One utterance as text.

    Attributes:
        text: Transcribed text
        language: Detected language
        duration: Length of the audio in seconds
    """

    text: str
    language: str = "unknown"
    duration: float = 0.0

    def to_event(self) -> TriggerEvent:
        """The utterance as a message of the user."""
        return TriggerEvent(
            type=EventType.USER_INPUT,
            content=self.text,
            context={
                "source": "asr",
                "language": self.language,
                "duration": self.duration,
            },
        )


class ASRModule(BaseInputModule):
    """Turn what a recognizer hears into input of the creature."""

    async def _on_start(self) -> None:
        await self._start_listening()

    async def _on_stop(self) -> None:
        await self._stop_listening()

    async def get_input(self) -> TriggerEvent | None:
        """The next utterance; ``None`` when there was none for a while."""
        try:
            result = await self._transcribe()
        except Exception as e:
            logger.error("Transcription failed", error=str(e))
            await asyncio.sleep(0.5)
            return None
        if result is None or not result.text.strip():
            return None
        return result.to_event()

    @abstractmethod
    async def _start_listening(self) -> None:
        """Begin to capture sound."""

    @abstractmethod
    async def _stop_listening(self) -> None:
        """End the capture."""

    @abstractmethod
    async def _transcribe(self) -> ASRResult | None:
        """Wait a moment for speech and return its text, if there was any."""

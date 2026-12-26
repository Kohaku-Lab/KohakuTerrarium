"""What turns speech into text or text into speech, as KT asks for it.

A package names its class under ``voice_services:`` in ``kohaku.yaml``. KT records,
chooses, cuts long recordings and plays; the class only asks its service.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.voice.sound import Sound
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class VoiceError(KTError):
    """It was not heard or not spoken; the text is fit to show the user.

    ``code`` says what is wrong: ``no_model``, ``no_key``, ``bad_key``, ``too_many``,
    ``too_long``, ``unreachable``, ``silent`` or ``failed``. A recording that was not
    heard is worth another try, but for ``silent``. ``wait`` are the seconds until the
    service hears again, 0 when it did not say.
    """

    def __init__(self, message: str, code: str = "failed", wait: float = 0.0) -> None:
        super().__init__(message)
        self.code = code
        self.wait = wait


@dataclass(frozen=True)
class Caller:
    """Who speaks: the account, None on a KT without accounts."""

    user_id: int | None = None

    @property
    def has_account(self) -> bool:
        return self.user_id is not None


@dataclass(frozen=True)
class Heard:
    """What a service has to know to write down one recording.

    ``words`` are names that may occur, the likeliest first. ``language`` is that of
    the page, such as ``zh-TW``, or empty when the service has to find out; English
    words may stand in every language.
    """

    sound: Sound
    model: str
    words: tuple[str, ...] = ()
    language: str = ""
    caller: Caller = field(default_factory=Caller)


@dataclass(frozen=True)
class VoiceModel:
    """One model of a service, or one of its voices.

    ``ready`` is False while something is missing, such as a key; ``note`` says it, or
    what else there is to know. ``language`` is that of a voice.
    """

    id: str
    name: str = ""
    note: str = ""
    ready: bool = True
    language: str = ""

    @property
    def title(self) -> str:
        return self.name or self.id


@contextmanager
def told_as_voice_error(service: str) -> Iterator[None]:
    """Give whatever fails in a service, which may be of a package, as a VoiceError."""
    try:
        yield
    except VoiceError:
        raise
    except Exception as exc:
        logger.warning("a service for speech failed", service=service, exc_info=True)
        raise VoiceError(f"{service}: {exc or type(exc).__name__}") from exc


class VoiceService:
    """Hears, speaks, or both: a service has models, voices, or both of them.

    ``longest_s`` is the longest recording of one request; KT cuts a longer one where
    nobody speaks. ``models`` and ``voices`` may read files; they run in a thread.
    """

    longest_s: float = 600.0

    def models(self, caller: Caller) -> Sequence[VoiceModel]:
        """The models that write down what is said, the best one first."""
        return ()

    async def hear(self, heard: Heard) -> str:
        """What is said in the recording. Raises :class:`VoiceError`."""
        raise NotImplementedError

    def voices(self, caller: Caller) -> Sequence[VoiceModel]:
        """The voices that read aloud."""
        return ()

    async def say(self, text: str, voice: str, language: str, caller: Caller) -> bytes:
        """``text`` as a sound file of a kind that browsers play: WAV, MP3, Ogg or FLAC.
        Raises :class:`VoiceError`."""
        raise NotImplementedError


__all__ = [
    "Caller",
    "Heard",
    "Sound",
    "VoiceError",
    "VoiceModel",
    "VoiceService",
    "told_as_voice_error",
]

"""The models of this computer as one voice service."""

from collections.abc import Sequence

from kohakuterrarium.llm.voice.local.catalog import BY_ID, MODELS
from kohakuterrarium.llm.voice.local.place import PLACE
from kohakuterrarium.llm.voice.local.process import EARS
from kohakuterrarium.llm.voice.service import (
    Caller,
    Heard,
    VoiceError,
    VoiceModel,
    VoiceService,
)


class LocalVoice(VoiceService):
    """Hears on this computer; nothing that is said leaves it."""

    # As much as Whisper hears at a time; the others lose names in longer ones.
    longest_s = 30.0

    def models(self, caller: Caller) -> Sequence[VoiceModel]:
        if not PLACE.runs_here:
            return ()
        return [
            VoiceModel(model.id, model.name, ready=PLACE.has(model)) for model in MODELS
        ]

    async def hear(self, heard: Heard) -> str:
        model = BY_ID.get(heard.model)
        if model is None or not PLACE.has(model):
            raise VoiceError(
                f"{model.name if model else heard.model} is not on this computer; "
                "download it in Settings > Models",
                "no_model",
            )
        samples = heard.sound.samples.astype("<f4") / 32768.0
        language = heard.language.lower().partition("-")[0]
        return await EARS.hear(
            PLACE.engine, PLACE.file(model), samples, list(heard.words), language
        )


__all__ = ["LocalVoice"]

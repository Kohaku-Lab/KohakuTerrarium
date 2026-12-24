"""What a model takes beside text: pictures, sounds and videos."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.llm.media.played import PLAYED, SOUND, VIDEO
from kohakuterrarium.llm.model_registry import known_model
from kohakuterrarium.llm.profiles.types import model_identity_for

PICTURE = "image"


@dataclass(frozen=True)
class Senses:
    """What one model gets as it is; it is told of the rest in words or pictures."""

    pictures: bool = True
    sound: bool = False
    video: bool = False

    @property
    def played(self) -> frozenset[str]:
        """The kinds of recordings that are played to it."""
        given = {SOUND: self.sound, VIDEO: self.video}
        return frozenset(kind for kind in PLAYED if given[kind])


def senses_of(llm: Any) -> Senses:
    """What ``llm`` takes: what its preset says, else its server, else the list of models.

    A model that nobody knows gets pictures. Sounds and videos go only through a service
    that has a place for them and did not refuse them.
    """
    told = getattr(llm, "takes", None)
    told = getattr(llm, "told_takes", None) if told is None else told
    if told is None:
        model = model_identity_for(llm).model
        facts = known_model(model) if model else None
        told = facts.input_modalities if facts and facts.input_modalities else None
    if told is None:
        return Senses()
    carried = getattr(llm, "plays", ()) or ()
    refused = getattr(llm, "refused_kinds", ()) or ()

    def plays(kind: str) -> bool:
        return kind in told and kind in carried and kind not in refused

    return Senses(PICTURE in told, plays(SOUND), plays(VIDEO))


__all__ = ["PICTURE", "Senses", "senses_of"]

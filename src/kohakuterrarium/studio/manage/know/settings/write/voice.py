"""Which model hears the user, the names they say, and what is read to them."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.voice.choice import get_voice_model
from kohakuterrarium.studio.identity.llm.voice import (
    change_model,
    change_words,
    words_of,
)
from kohakuterrarium.studio.identity.ui_prefs import load_prefs, save_prefs
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Value,
    group,
    one_of,
)

READ_KEY = "kt.voice.read"
PAUSE_KEY = "kt.voice.pause"
_PAUSES = (0.8, 1.3, 2.5)


def _names(given: Any) -> list[str]:
    if isinstance(given, str):
        given = given.split(",")
    if not isinstance(given, (list, tuple)):
        raise ValueError(given)
    return [str(word) for word in given]


def _pause(given: Any) -> float:
    seconds = float(given)
    if seconds not in _PAUSES:
        raise ValueError(given)
    return seconds


def _save(here: Any, new: dict[str, Any]) -> None:
    if "words" in new:
        change_words(new["words"] or [], here.reach.user_id)
    keys = {"read": READ_KEY, "pause": PAUSE_KEY}
    if said := {keys[name]: value for name, value in new.items() if name in keys}:
        save_prefs(said, user_id=here.reach.user_id, everywhere=True)


def _save_model(here: Any, new: dict[str, Any]) -> None:
    name = str(new["model"] or "").strip()
    try:
        change_model("" if name.lower() == "none" else name)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc


MODEL = group(
    [
        Value(
            "model",
            "a model for speech as provider/model from kt_look at='settings/voice-model', or "
            "none: the first that is there",
            lambda here: get_voice_model(),
        ),
    ],
    _save_model,
    "It holds from the next recording on. A model for this computer is downloaded in "
    "Settings > Models, by the user.",
)
VOICE = group(
    [
        Value(
            "words",
            "every name the user says often and that is misheard, as a list; it replaces "
            "the one there is",
            lambda here: words_of(here.reach.user_id),
            _names,
        ),
        Value(
            "read",
            "which answers are read aloud: never, spoken (those to a spoken message) or "
            "always",
            lambda here: load_prefs(here.reach.user_id).get(READ_KEY, "spoken"),
            one_of("never", "spoken", "always"),
        ),
        Value(
            "pause",
            "while talking: after how many seconds of silence what was said is sent, "
            "0.8, 1.3 or 2.5",
            lambda here: float(load_prefs(here.reach.user_id).get(PAUSE_KEY) or 1.3),
            _pause,
        ),
    ],
    _save,
    "It holds from the next recording and the next answer on.",
)

__all__ = ["MODEL", "READ_KEY", "VOICE"]

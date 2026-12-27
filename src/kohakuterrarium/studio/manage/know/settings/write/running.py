"""How creatures run: their model, their limits, whether they ask, what is kept."""

from dataclasses import asdict
from typing import Any

from kohakuterrarium.core.config.attention import (
    ADDRESSED,
    EVERYONE,
    MODES,
    NAMED,
)
from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.launcher.outside.chosen import KINDS, pairs_of
from kohakuterrarium.llm.codex.image.budget import (
    global_image_count,
    save_image_count,
    valid_image_count,
)
from kohakuterrarium.llm.pictures.choice import (
    CREATURE_DECIDES,
    get_last_pictures,
    get_picture_model,
)
from kohakuterrarium.llm.profiles.compaction.idle import (
    DEFAULT_TOKENS,
    get_compact_when_idle,
    set_compact_when_idle,
)
from kohakuterrarium.llm.profiles.compaction.model import get_compact_model
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.identity.downloads import load_downloads, save_downloads
from kohakuterrarium.studio.identity.llm import pictures
from kohakuterrarium.studio.identity.llm.default import (
    choose_compact_model,
    get_default,
    resolve_and_set_default,
    set_default,
)
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    NO,
    YES,
    Value,
    group,
    one_of,
    switch,
    whole,
)
from kohakuterrarium.studio.manage.unattended import GATE
from kohakuterrarium.studio.manage.views import sessions
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.switches import SUMMARY_SOURCE


def _use_model(here: Any, new: dict[str, Any]) -> None:
    name = _model(new["default"])
    if not name:
        set_default("")
        return
    _, error = resolve_and_set_default(name)
    if error:
        raise InvalidRequestError(error)


def _model(given: Any) -> str:
    """The name of a model; empty for none."""
    name = str(given or "").strip()
    return "" if name.lower() == "none" else name


MODELS = group(
    [
        Value(
            "default",
            "a model as provider/name from the list, or none",
            lambda here: get_default(),
        )
    ],
    _use_model,
    "New creatures start with it; the ones there are keep their model. For one of those: "
    "kt_change(action='model', at=SESSION/CREATURE, args={'model': NAME}).",
)


def _set_compactions(here: Any, new: dict[str, Any]) -> None:
    if "model" in new:
        _, error = choose_compact_model(_model(new["model"]))
        if error:
            raise InvalidRequestError(error)
    if "when_idle" in new:
        set_compact_when_idle(new["when_idle"])


def _idle_tokens(given: Any) -> int:
    """A number of tokens; on is the default one."""
    if not isinstance(given, (int, float)) or isinstance(given, bool):
        word = str(given).strip().lower()
        if word in YES | NO:
            return DEFAULT_TOKENS if word in YES else 0
    if (tokens := whole(given)) < 0:
        raise ValueError(given)
    return tokens


COMPACTIONS = group(
    [
        Value(
            "model",
            "a model as provider/name from kt_look at='settings/models', or none: each "
            "creature's own",
            lambda here: get_compact_model(),
        ),
        Value(
            "when_idle",
            "from how many tokens on a conversation is summarized once while nobody is "
            "there, shortly before the provider's cache of it runs out and only if that "
            f"is cheaper: a whole number, on ({DEFAULT_TOKENS}) or off",
            lambda here: get_compact_when_idle(),
            _idle_tokens,
        ),
    ],
    _set_compactions,
    "It holds from the next compaction on, for running creatures too. A creature that "
    "names a model or a number for it in its own settings keeps that one.",
)


def _set_pictures(here: Any, new: dict[str, Any]) -> None:
    changes = dict(new)
    if "model" in changes:
        changes["model"] = _model(changes["model"])
    try:
        pictures.change_settings(changes)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc


def _last_pictures(given: Any) -> int:
    word = str(given).strip().lower()
    return CREATURE_DECIDES if word in ("creature", "-1") else whole(given)


PICTURES = group(
    [
        Value(
            "model",
            "a picture model as provider/model from kt_look at='settings/picture-model', "
            "or none: that of the service the user is signed in to",
            lambda here: get_picture_model(),
        ),
        Value(
            "last_pictures",
            "how many of the last pictures of a conversation go along with every "
            "request: 0 to 16, or creature: it decides itself",
            lambda here: get_last_pictures(),
            _last_pictures,
        ),
    ],
    _set_pictures,
    "It holds from the next picture on, for every creature with the tool image_gen whose "
    "conversation or own settings do not name another model.",
)


def _summary(name: str):
    return lambda here: getattr(session_summary.load_settings(apply_env=False), name)


def _save_summary(here: Any, new: dict[str, Any]) -> None:
    default = asdict(session_summary.SummarySettings())
    session_summary.save_settings(
        {name: default[name] if v is None else v for name, v in new.items()}
    )


def _decided_outside() -> str:
    chosen = SUMMARY_SOURCE.read()
    if not chosen:
        return ""
    return (
        f"The environment of this KT ({session_summary.SOURCE_ENV}) says {chosen!r} "
        "and goes before the source chosen here."
    )


SUMMARIES = group(
    [
        Value(
            "source",
            "who writes them: llm, compaction, heuristic (the first words) or off",
            _summary("source"),
            one_of(*session_summary.SOURCES),
        ),
        Value(
            "every_n_turns",
            "a whole number from 1: after how many turns a summary is written again",
            _summary("every_n_turns"),
            whole,
        ),
        Value(
            "model",
            "the model that writes them; default is the model of the session",
            _summary("model"),
            str,
        ),
    ],
    _save_summary,
    "It holds from the next summary on.",
    _decided_outside,
)


def _pictures(given: Any) -> int:
    count = whole(given)
    if not valid_image_count(count):
        raise ValueError(given)
    return count


IMAGES = group(
    [
        Value(
            "count",
            "how many pictures, a whole number from 1",
            lambda here: global_image_count(),
            _pictures,
        )
    ],
    lambda here, new: save_image_count(new["count"]),
    "It holds from the next request on.",
)


def _first(given: Any) -> int | str:
    return UNLIMITED if str(given).strip().lower() == UNLIMITED else whole(given)


async def _save_spawn(here: Any, new: dict[str, Any]) -> None:
    # The engines that hear of it live on this loop.
    spawn.save_settings(new)


SPAWN = group(
    [
        Value(
            "first",
            "how many creatures may live below one of the first generation: a whole "
            f"number, or {UNLIMITED}",
            lambda here: spawn.load_settings().first,
            _first,
        ),
        Value(
            "ratio",
            "what each further generation keeps of that, from 0 to 1",
            lambda here: spawn.load_settings().ratio,
            float,
        ),
    ],
    _save_spawn,
    "It holds at once, for teams at work too.",
)


async def _save_attention(here: Any, new: dict[str, Any]) -> None:
    attention.save_settings(new)


def _attention(name: str):
    return lambda here: getattr(attention.load_settings(), name)


ATTENTION = group(
    [
        Value(
            "mode",
            f"{ADDRESSED}: those a message is for read it at once, the others later; "
            f"{EVERYONE}: everybody at once; {NAMED}: only who is named",
            _attention("mode"),
            one_of(*MODES),
        ),
        Value(
            "quiet_seconds",
            "the others read once the channel has been quiet for so many seconds",
            _attention("quiet_seconds"),
            float,
        ),
        Value(
            "messages",
            "or once so many messages wait, a whole number from 1",
            _attention("messages"),
            whole,
        ),
        Value(
            "pause_seconds",
            "the least number of seconds between two such readings of one creature",
            _attention("pause_seconds"),
            float,
        ),
        Value(
            "active_turns",
            "a message of the user is for those who wrote in the channel within so many "
            "of their last turns, a whole number from 0",
            _attention("active_turns"),
            whole,
        ),
    ],
    _save_attention,
    "It holds at once. A channel or a creature may say otherwise for itself.",
)


def _own(given: Any) -> list[str]:
    lines = given.split() if isinstance(given, str) else given
    if not isinstance(lines, list):
        raise ValueError(given)
    pairs_of(lines)
    return lines


DOWNLOADS = group(
    [
        Value(
            "kind",
            "automatic, official (nothing else), or china (mirrors there first)",
            lambda here: load_downloads()["kind"],
            one_of(*KINDS),
        ),
        Value(
            "own",
            "addresses of the user, a list of https://START/=https://MIRROR/ lines; "
            "default for none",
            lambda here: [f"{a}={b}" for a, b in load_downloads()["own"].items()],
            _own,
        ),
    ],
    lambda here, new: save_downloads(new),
    "It holds from the next download on.",
)

LOGS = group(
    [
        Value(
            "keep_days",
            "after how many days, a whole number; 0 keeps all",
            lambda here: log_files.load_settings().keep_days,
            whole,
        )
    ],
    lambda here, new: log_files.save_settings(new),
    "It holds from the next time KT cleans up, once a day.",
)


async def _choose_asking(here: Any, new: dict[str, Any]) -> None:
    # Off lets through what is being asked now, and those questions wait on this loop.
    approvals.choose(new["ask"] is not False)


async def go_on_without_asking(here: Any) -> list[str]:
    """The running creatures of the user that do not ask, while new ones do."""
    if here.service is None or not approvals.asks():
        return []
    free = [
        f'"{view.title}" ({view.word}/{one.name})'
        for view in await sessions(here.service)
        if not view.started_by
        for one in view.members
        if one.asks is False
    ]
    if not free:
        return []
    return [
        f"These go on without asking: {', '.join(free)}. When the user means them too: "
        f'kt_change(action=\'switch\', at=SESSION/CREATURE, args={{"name": "{GATE}", '
        '"on": true}) for each. Tell the user which ones ask now and which do not.'
    ]


APPROVALS = group(
    [Value("ask", "on or off", lambda here: approvals.asks(), switch)],
    _choose_asking,
    "Off holds for every creature at once, with what is being asked now. On holds for "
    "every new session, and at once for those that began while it was on; one that "
    "began while it was off goes on without asking. A session that a Gems or an agent "
    "outside KT starts never asks, for nobody sits in front of it.",
    leaves=go_on_without_asking,
)

__all__ = [
    "APPROVALS",
    "COMPACTIONS",
    "IMAGES",
    "DOWNLOADS",
    "LOGS",
    "MODELS",
    "PICTURES",
    "ATTENTION",
    "SPAWN",
    "SUMMARIES",
    "go_on_without_asking",
]

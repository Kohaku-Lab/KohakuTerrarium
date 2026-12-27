"""Whether this install can already answer, and whether setup should offer itself."""

from kohakuterrarium.llm.profiles.api_keys import stored_key
from kohakuterrarium.llm.profiles.backends import load_yaml_store
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    provider_available,
    provider_default,
)
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup.known_programs import PROGRAMS
from kohakuterrarium.studio.setup.state import SetupState, load, update
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.saved_sessions import any_saved_session


def usable_model() -> str:
    """The default model when its login is there, or an empty string."""
    model = get_default_model()
    provider = model.partition("/")[0]
    return model if model and provider_available(provider) else ""


def own_creature(state: SetupState) -> str:
    """The creature that runs without a KT model, when setup connected one."""
    for program in PROGRAMS.values():
        if program.creature and program.creature == state.creature:
            installed = get_package_root(program.package) is not None
            return program.creature if installed else ""
    return ""


def own_model(state: SetupState) -> str:
    """The model that the creature of a program thinks with, where KT has no other."""
    if usable_model() or not (creature := own_creature(state)):
        return ""
    [provider] = [p.provider for p in PROGRAMS.values() if p.creature == creature]
    return f"{provider}/{provider_default(provider)}"


def connected(state: SetupState) -> bool:
    """Whether the user has given KT something that answers.

    A key in the environment or a login of another application works, but was
    never chosen, so it alone does not count.
    """
    if own_creature(state):
        return True
    model = usable_model()
    if not model:
        return False
    if load_yaml_store().get("default_model"):
        return True
    provider = model.partition("/")[0]
    if provider == state.unanswered and not state.first_answer:
        return False
    own_login = provider == "codex" and (config_path() / "codex-auth.json").is_file()
    return own_login or bool(stored_key(provider))


def begun_model() -> str:
    """The default model the user chose or has worked with, or an empty string.

    One that stands in only because its key lies on this computer does not count, nor
    one of a sign-in that no model has answered with yet.
    """
    model = usable_model()
    if not model or load_yaml_store().get("default_model"):
        return model
    state = load()
    if model.partition("/")[0] == state.unanswered:
        return ""
    worked = state.first_answer or (not state.begun and any_saved_session())
    return model if worked or connected(state) else ""


def kept_model(begun: str) -> str:
    """The default model that connecting a provider leaves as it is, or an empty string.

    ``begun`` is :func:`begun_model` from before its login came in.
    """
    chosen = load_yaml_store().get("default_model")
    return usable_model() if chosen else begun


def needed(state: SetupState) -> bool:
    """Whether setup opens by itself."""
    if state.dismissed or state.first_answer or connected(state):
        return False
    return state.begun or not any_saved_session()


def stay_open() -> None:
    """Called before a Gem begins its session: that one does not end the first run."""
    known = load()
    if not known.begun and needed(known):
        update(begun=True)


def unfinished(state: SetupState) -> bool:
    """Whether a question of the first steps is open although something answers."""
    over = state.first_answer or state.dismissed or state.approvals_later
    return state.begun and connected(state) and not (over or approvals.answered())


def may_begin(state: SetupState) -> bool:
    """Whether the start page offers the ways to begin: until that was closed, or there
    was a conversation of any kind besides the lessons."""
    over = state.first_answer or state.dismissed or state.offer_closed
    if over or not state.begun or not connected(state):
        return False
    return not any_saved_session(state.practice_sessions)


__all__ = [
    "begun_model",
    "connected",
    "kept_model",
    "may_begin",
    "needed",
    "own_creature",
    "own_model",
    "stay_open",
    "unfinished",
    "usable_model",
]

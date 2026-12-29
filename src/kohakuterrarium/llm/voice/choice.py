"""Which model writes down what is said: those there are, and the one that is chosen.

``voice_model`` and the models of one's own lie in ``llm_profiles.yaml`` beside the
model for pictures. It is chosen once for the KT and not for a creature: a person
speaks, and the creature gets the text.
"""

from dataclasses import dataclass, field
from functools import partial
from typing import Any

from kohakuterrarium.llm.endpoint import is_local_endpoint
from kohakuterrarium.llm.pictures.models import host_of
from kohakuterrarium.llm.presets.store import (
    get_voice_settings,
    load_presets,
    model_settings,
    serialize_user_data,
)
from kohakuterrarium.llm.profiles.api_keys import NO_KEY, has_several, usable_key
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    profile_update,
    write_yaml_locked,
)
from kohakuterrarium.llm.profiles.companies import info
from kohakuterrarium.llm.profiles.resolve import provider_available
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.voice.local.service import LocalVoice
from kohakuterrarium.llm.voice.models import (
    name_of,
    price_of,
    shipped_models,
    takes_sound,
)
from kohakuterrarium.llm.voice.packages import package_services
from kohakuterrarium.llm.voice.service import (
    Caller,
    Heard,
    VoiceError,
    VoiceModel,
    VoiceService,
)
from kohakuterrarium.llm.voice.transcriptions import LONGEST_S, transcribe
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.env_interp import interpolate_env_vars

ask_with_keys = deferred("kohakuterrarium.llm.keys.using:ask_with_keys")

# The provider of the models on this computer.
HERE = "this-computer"
_ORDER = ("openai", "groq", "openrouter", "mistral")
_NOBODY = Caller()


class ProviderVoice(VoiceService):
    """The transcriptions of one provider, with the key it has in KT."""

    longest_s = LONGEST_S

    def __init__(self, backend: LLMBackend) -> None:
        self._backend = backend

    async def hear(self, heard: Heard) -> str:
        backend = self._backend
        key = usable_key(backend.name, backend.api_key_env, backend.base_url)
        if not key:
            raise VoiceError(f"There is no key for {info(backend.name).name}", "no_key")
        if not has_several(backend.name):
            return await self._ask(heard, key)
        ask = partial(self._ask, heard, waits_most=0)
        try:
            return await ask_with_keys(ask, key, backend.name, backend.api_key_env)
        except VoiceError as exc:
            if not exc.wait:
                raise
        # Each key rests: the first that comes back is waited for.
        key = usable_key(backend.name, backend.api_key_env, backend.base_url)
        return await self._ask(heard, key)

    async def _ask(self, heard: Heard, key: str, **how: Any) -> str:
        return await transcribe(
            heard,
            base_url=interpolate_env_vars(self._backend.base_url),
            host=host_of(self._backend),
            key="" if key == NO_KEY else key,
            **how,
        )


@dataclass(frozen=True)
class VoiceChoice:
    """One model of one service. ``kind`` is ``here``, ``package`` or ``provider``.

    ``near`` is one that can be asked as often as one likes: it runs on this computer or
    in its network, where nobody counts requests.
    """

    provider: str
    title: str
    kind: str
    model: VoiceModel
    service: VoiceService = field(repr=False)
    own: bool = False
    price: float | None = None
    near: bool = False

    @property
    def selector(self) -> str:
        return f"{self.provider}/{self.model.id}"

    def to_dict(self) -> dict[str, Any]:
        """The model as a page lists it."""
        return {
            "selector": self.selector,
            "provider": self.provider,
            "provider_title": self.title,
            "kind": self.kind,
            "model": self.model.id,
            "name": self.model.title,
            "note": self.model.note,
            "available": self.model.ready,
            "own": self.own,
            "price_per_hour": self.price,
            "near": self.near,
        }


def list_models(caller: Caller = _NOBODY) -> list[VoiceChoice]:
    """Every model there is: on this computer, of packages, of providers. Requires
    blocking."""
    here = LocalVoice()
    found = [
        VoiceChoice(HERE, "", "here", model, here, near=True)
        for model in here.models(caller)
    ]
    for name, (title, service) in package_services().items():
        found += [
            VoiceChoice(name, title, "package", model, service)
            for model in service.models(caller)
        ]
    own = get_voice_settings()["voice_models"]
    backends = load_backends()
    for provider in sorted(backends, key=_place):
        backend = backends[provider]
        shipped = shipped_models(backend)
        added = own.get(provider, ()) if takes_sound(backend) else ()
        found += [
            _of_provider(backend, model, own=model not in shipped)
            for model in dict.fromkeys((*shipped, *added))
        ]
    return found


def _place(provider: str) -> tuple[int, str]:
    known = provider in _ORDER
    return (_ORDER.index(provider) if known else len(_ORDER), provider)


def _of_provider(backend: LLMBackend, model: str, own: bool = False) -> VoiceChoice:
    return VoiceChoice(
        backend.name,
        info(backend.name).name,
        "provider",
        VoiceModel(model, name_of(model), ready=provider_available(backend.name)),
        ProviderVoice(backend),
        own,
        price_of(host_of(backend), model),
        is_local_endpoint(interpolate_env_vars(backend.base_url)),
    )


def usual(models: list[VoiceChoice] | None = None) -> str:
    """The model that hears when nobody chose one, ``""`` when none can.

    What was fetched or installed for it comes before a key that is there for chats.
    """
    listed = list_models() if models is None else models
    return next((one.selector for one in listed if one.model.ready), "")


def resolve(selector: str, caller: Caller = _NOBODY) -> VoiceChoice:
    """The model that ``provider/model`` names, one KT does not know as well."""
    provider, sep, model = selector.strip().partition("/")
    for one in list_models(caller):
        if one.selector == selector.strip():
            return one
    backend = load_backends().get(provider)
    if not sep or not model or backend is None or not takes_sound(backend):
        raise ValueError(f"{selector!r} is no model for speech")
    return _of_provider(backend, model, own=True)


def choice_for(caller: Caller = _NOBODY) -> VoiceChoice:
    """The model that hears now. Raises :class:`VoiceError` without one."""
    if chosen := get_voice_model():
        try:
            return resolve(chosen, caller)
        except ValueError as exc:
            raise VoiceError(str(exc), "no_model") from exc
    ready = [one for one in list_models(caller) if one.model.ready]
    if not ready:
        raise VoiceError(
            "No model for speech is there yet; choose one in Settings > Models",
            "no_model",
        )
    return ready[0]


# -- the settings --------------------------------------------------------


def get_voice_model() -> str:
    """The saved model for speech, ``""`` for the usual one."""
    return get_voice_settings()["voice_model"]


def set_voice_model(selector: str) -> str:
    """Save the model for speech; an empty one means the usual one."""
    name = resolve(selector).selector if selector else ""
    _save(voice_model=name)
    return name


def add_model(provider: str, model: str) -> VoiceChoice:
    """Add a model of one's own to a provider."""
    backend = load_backends().get(provider)
    model = model.strip().strip("/")
    if backend is None:
        raise ValueError(f"No provider is called {provider!r}")
    if not takes_sound(backend):
        raise ValueError(f"No model for speech can be added to {provider}")
    if not model:
        raise ValueError("The model needs its id")
    if model not in shipped_models(backend):
        _change_own(provider, lambda mine: list(dict.fromkeys([*mine, model])))
    return resolve(f"{provider}/{model}")


def remove_model(provider: str, model: str) -> bool:
    """Take a model of one's own out of the list; whether it was there."""
    if model not in get_voice_settings()["voice_models"].get(provider, ()):
        return False
    _change_own(provider, lambda mine: [one for one in mine if one != model])
    return True


@profile_update()
def _change_own(provider: str, change: Any) -> None:
    models = dict(model_settings()["voice"]["voice_models"])
    models[provider] = change(models.get(provider, []))
    _write(voice_models={name: mine for name, mine in models.items() if mine})


@profile_update()
def _save(**changes: Any) -> None:
    _write(**changes)


def _write(**changes: Any) -> None:
    settings = model_settings()
    settings["voice"] = {**settings["voice"], **changes}
    write_yaml_locked(
        serialize_user_data(
            load_presets(include_remote=False),
            load_backends(include_remote=False),
            **settings,
        )
    )


__all__ = [
    "HERE",
    "VoiceChoice",
    "add_model",
    "choice_for",
    "get_voice_model",
    "list_models",
    "remove_model",
    "resolve",
    "set_voice_model",
    "usual",
]

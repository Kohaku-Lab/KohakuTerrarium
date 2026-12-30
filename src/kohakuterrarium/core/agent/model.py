"""Agent LLM-profile switching + canonical-identifier helpers.

Provide model switching and canonical LLM identifiers for agents.
"""

from typing import Any
from uuid import uuid4

from kohakuterrarium.bootstrap.llm import (
    create_llm_from_profile_name,
    picked_model,
    stated_knobs,
    stated_of_own_model,
)
from kohakuterrarium.core.agent.model_name import find_model_name, known_nameless
from kohakuterrarium.core.recovery.budget import attach_recovery_hooks
from kohakuterrarium.core.agent.history.selection import (
    forget_model_selection,
    load_model_selection,
    persist_key_choice,
    persist_model_selection,
)
from kohakuterrarium.core.config.settings import keep_setting
from kohakuterrarium.core.agent.observability import shown_name
from kohakuterrarium.core.agent.tools.provider_tools import sync_provider_tools
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.errors import (
    ExternalBackendBindingError,
    LLMNotConfiguredError,
    ProviderMissingError,
)
from kohakuterrarium.llm.profiles.access import check_model_selection
from kohakuterrarium.llm.base import BaseLLMProvider, fork_llm
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.api_keys import keys_stamp
from kohakuterrarium.llm.profiles.background import (
    BackgroundModel,
    least_reasoning,
    runs_in_parallel,
    selector_with,
    small_model,
)
from kohakuterrarium.llm.profiles.compaction.length import split_length
from kohakuterrarium.llm.profiles.resolve import (
    _get_preset_definition as get_preset_definition,
)
from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    provider_available,
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.llm.profiles.types import ModelIdentity, model_identity_for
from kohakuterrarium.session.store.identity import CACHE_KEY
from kohakuterrarium.session.store.records.harness import HARNESS_STATE_SUFFIX
from kohakuterrarium.core.host_resources import host_resources_allowed
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

_key_named = deferred("kohakuterrarium.llm.keys.choosing:key_named")

logger = get_logger(__name__)


def _access_of(llm: Any) -> tuple:
    """Where and in which format a provider asks, and the key it cannot read again."""
    where = getattr(llm, "base_url", None) or getattr(llm, "_base_url", None)
    key = None if _reloads_itself(llm) else getattr(llm, "_api_key", None)
    return type(llm), where, getattr(llm, "api_dialect", None), key


def _reloads_itself(llm: Any) -> bool:
    own = getattr(type(llm), "reload_credentials", None)
    if getattr(llm, "keys", None) is not None:
        return True
    return own is not None and own is not BaseLLMProvider.reload_credentials


class AgentModelMixin:
    """Switch an agent's model and report its canonical identifier."""

    # These annotations describe state supplied by ``Agent.__init__``. A stub
    # for ``_build_own_llm`` would shadow ``AgentCompactMixin`` through MRO.
    llm: Any
    controller: Any
    compact_manager: Any
    output_router: Any
    config: Any
    session_store: Any
    _llm_selector: str | None
    _llm_identifier: str

    def _init_model_state(self, llm: Any) -> None:
        # A chat without a SessionStore still owns one routing ID across switches.
        self._ephemeral_model_session_id = uuid4().hex
        # Raw llm= argument (instance | selector string | profile | None).
        self._llm_spec = llm
        # Selector string, when one was given — feeds llm_identifier()
        # and compact-LLM resolution.  Instance injections leave it None.
        self._llm_selector = llm if isinstance(llm, str) else None
        # The caller gave the model itself, not a name of one.
        self._llm_is_given = llm is not None and not isinstance(llm, str)
        self._retired_llms: list[Any] = []
        self._keys_seen = keys_stamp()
        # A provider that another creature also uses, which closes it.
        self._shared_llm: Any = None
        # Canonical provider/name[@variations] id; lazy via llm_identifier().
        self._llm_identifier = ""
        # The key that the user chose: ``provider``, ``id`` and ``name``; empty for none.
        self.key_choice: dict[str, str] = {}

    def share_llm(self) -> None:
        """Leave the present provider open at the end: another creature uses it too."""
        self._shared_llm = self.llm

    def _bind_model_session(self, provider: Any) -> str:
        """Bind the main provider to this chat, including after a model switch."""
        session_id = ""
        if self.session_store is not None:
            try:
                session_id = self.session_store.meta.get("session_id", "")
            except Exception:
                logger.warning(
                    "Failed to read session ID for model routing", exc_info=True
                )
        if session_id and hasattr(provider, "prompt_cache_key"):
            provider.prompt_cache_key = self._cache_key(session_id)
        elif bind_ephemeral := getattr(provider, "bind_ephemeral_session", None):
            bind_ephemeral(self._ephemeral_model_session_id)
        return session_id

    def _cache_key(self, session_id: str) -> str:
        """What the provider finds this conversation by, also in a fork of the session."""
        store, key = self.session_store, f"{self.config.name}:{CACHE_KEY}"
        kept = store.state.get(key)
        if not kept:
            keep_setting(store, key, session_id)
        return kept or session_id

    def switch_model(self, profile_name: str) -> str:
        """Switch the LLM provider to a different model profile.

        Args:
            profile_name: Canonical selector — ``provider/name[@group=option,...]``.
                Bare names are also accepted but will fail on ambiguity
                if the name exists under multiple providers.

        Returns:
            The canonical ``provider/name[@variations]`` identifier —
            the same string the pickers emit, so a round-trip
            ``switch_model(picker_output) == picker_output`` is safe.

        Raises:
            ModelSelectionRestrictedError: A backend flag forbids this selection.
            ExternalBackendBindingError: The profile's backend runs its own creature.
        """
        length = 0
        if self._hears_length is not None:
            profile_name, length = split_length(profile_name)
        picked = resolve_controller_llm({}, llm=profile_name)
        if picked is None:
            raise unresolved_model(profile_name)
        stated = stated_knobs(self.config)
        profile = resolve_controller_llm(stated, llm=profile_name)
        check_model_selection(self, profile)
        if host_resources_allowed(self):
            login_consent.choose(profile.provider)
        elif login_consent.waiting(profile.provider) and not provider_available(
            profile.provider
        ):
            raise LLMNotConfiguredError(
                f"This KT does not use its {profile.provider} login yet; an "
                "administrator can switch it on in Settings or with "
                f"{to_run('kt setup', '`')}."
            )
        new_llm = create_llm_from_profile_name(profile_name, **stated)
        identifier = profile_to_identifier(profile)
        # The canonical name of the pick, not the raw user input: a bare alias may
        # become ambiguous until a resume restores it.
        self._llm_selector = profile_to_identifier(picked)
        if length:
            self.conversation_length = length
        self._adopt_llm(new_llm, identifier)
        persist_model_selection(self, self._llm_selector)
        self._announce_llm(identifier)
        if length:
            self._hears_length(length)
        return identifier

    def chosen_model(self) -> str:
        """The model somebody picked for this creature, "" while it follows its config or
        the default model."""
        return self._llm_selector or picked_model(self.config) or ""

    def use_own_model(self, named: str = "") -> str:
        """Take back what was picked: ``named``, the model its files name, else the default.

        Returns its canonical name; raises like :meth:`switch_model` and then changes
        nothing.
        """
        config = self.config
        before = config.llm_profile, config.llm_is_picked, self._llm_spec
        config.llm_profile, config.llm_is_picked, self._llm_spec = named, False, None
        try:
            new_llm = self._resolve_configured_llm()
        except Exception:
            config.llm_profile, config.llm_is_picked, self._llm_spec = before
            raise
        self._llm_selector = None
        self._adopt_llm(new_llm, "")
        forget_model_selection(self)
        identifier = self.llm_identifier()
        self._announce_llm(identifier)
        return identifier

    def _bind_deferred_model(self) -> None:
        """Give an agent built without a usable model the one configured since.

        The model chosen for this session comes first, then what a new agent
        would get. Without either the placeholder stays, with the current reason.
        """
        if not isinstance(self.llm, DeferredLLMProvider):
            return
        chosen = load_model_selection(self)
        if chosen:
            try:
                self.switch_model(chosen)
                return
            except ProviderMissingError as exc:
                self.llm.reason = str(exc)
                return
            except Exception as exc:
                logger.debug(
                    "Chosen model still unusable", selector=chosen, error=str(exc)
                )
        if self._is_of_a_program():
            return
        try:
            new_llm = self._resolve_configured_llm()
        except ExternalBackendBindingError:
            return
        except Exception as exc:
            self.llm.reason = str(exc)
            return
        self._llm_identifier = ""
        identifier = self.llm_identifier()
        self._adopt_llm(new_llm, identifier)
        self._announce_llm(identifier)

    def _is_of_a_program(self) -> bool:
        """Whether a program outside KT has the conversation, whose package is gone.

        Only the user gives such a creature a model of KT.
        """
        store, key = self.session_store, f"{self.config.name}:{HARNESS_STATE_SUFFIX}"
        return store is not None and store.state.get(key) is not None

    def reload_credentials(self) -> bool:
        """Have the models of this creature read their key again; whether one changed.

        A model that the caller gave keeps the key it came with.
        """
        if self._llm_is_given and not hasattr(self.llm, "_profile_max_context"):
            return False
        beside = getattr(self.compact_manager, "_llm", None)
        models = [self.llm] if beside is self.llm else [self.llm, beside]
        reloads = [getattr(model, "reload_credentials", None) for model in models]
        return any([bool(reload()) for reload in reloads if reload is not None])

    def choose_key(self, key_id: str) -> None:
        """Use this key of the model's provider before the others; "" for none.

        Raises:
            ValueError: the provider has no such key.
        """
        choice = {}
        if key_id:
            keys = getattr(self.llm, "keys", None)
            found = _key_named(keys.listed(), key_id) if keys is not None else None
            if found is None:
                raise ValueError(f"There is no key {key_id!r} for this model.")
            choice = {"provider": keys.provider, "id": found.id, "name": found.name}
        self.key_choice = choice
        persist_key_choice(self, choice)
        self.follow_key_choice()
        self.reload_credentials()
        if (outage := getattr(self, "outage", None)) is not None:
            outage.model_changed()

    def keys_now(self) -> dict[str, Any]:
        """The keys of its model's provider as ``ProviderKeys.view`` gives them, and
        ``whose`` choice the wanted one is: ``here``, ``creature`` (its config's) or
        ``nobody`` (requires blocking)."""
        if (keys := getattr(self.llm, "keys", None)) is None:
            return {"provider": "", "keys": [], "wanted": "", "whose": "nobody"}
        view = keys.view(self.llm._api_key or "")
        whose = (
            "here" if self.key_choice.get("provider") == keys.provider else "creature"
        )
        return {**view, "whose": whose if view["wanted"] else "nobody"}

    def follow_key_choice(self, *more: Any) -> None:
        """Have the models of this creature, and ``more``, use the chosen key first.

        The key that its config names is one of its own model's provider.
        """
        beside = getattr(getattr(self, "compact_manager", None), "_llm", None)
        own = getattr(getattr(self.llm, "keys", None), "provider", None)
        for llm in (self.llm, beside, *more):
            if (keys := getattr(llm, "keys", None)) is None:
                continue
            chosen = self.key_choice
            if chosen.get("provider") == keys.provider:
                keys.wanted, keys.wanted_name = chosen["id"], chosen.get("name", "")
            elif keys.provider == own:
                keys.wanted = keys.wanted_name = self.config.key_name

    async def _renew_model_access(self) -> None:
        """Take over a key that was changed, or an address that was corrected.

        The keys are read again when their files changed; both are looked at when
        the service refused the last request.
        """
        if isinstance(self.llm, DeferredLLMProvider):
            return
        refused = self.controller.model_fault is not None
        stamp = keys_stamp()
        if stamp == self._keys_seen and not refused:
            return
        self._keys_seen = stamp
        try:
            self.reload_credentials()
            if refused or not _reloads_itself(self.llm):
                await self._rebuild_model_if_changed()
        except Exception as exc:
            logger.debug("Model stays as it is", error=str(exc))

    async def _rebuild_model_if_changed(self) -> None:
        # Only a provider that was made from a profile has such settings.
        if not hasattr(self.llm, "_profile_max_context"):
            return
        name = self.llm_identifier()
        own = stated_knobs if self._llm_selector else stated_of_own_model
        new_llm = create_llm_from_profile_name(name, **own(self.config))
        if _access_of(new_llm) != _access_of(self.llm):
            self._adopt_llm(new_llm, name)
        else:
            await new_llm.close()

    def wait_for_model(self, selector: str, reason: str) -> None:
        """Keep ``selector`` as the model although it cannot be used now.

        A turn fails with ``reason`` until the model works again or another
        one is chosen.
        """
        self._llm_selector = selector
        self._adopt_llm(DeferredLLMProvider(reason), selector)

    def _adopt_llm(self, new_llm: Any, identifier: str) -> None:
        """Make ``new_llm`` the provider of the agent and everything it runs."""
        self._bind_model_session(new_llm)
        self._retired_llms.append(self.llm)
        if self.compact_manager:
            self._retired_llms.append(self.compact_manager._llm)

        self._llm_identifier = identifier
        self._llm_is_given = False
        self.llm = new_llm
        self.controller.llm = new_llm
        self._give_room(new_llm)
        if (outage := getattr(self, "outage", None)) is not None:
            outage.model_changed()
        sync_provider_tools(self)
        self.follow_key_choice()
        # A fresh provider needs the boot provider's recovery sync, or a drop or
        # repair after the switch leaves the controller holding refused content.
        attach_recovery_hooks(self, new_llm)
        # Sub-agents take their model from the manager's when they start and
        # while they wait for a silent service.
        subagent_manager = getattr(self, "subagent_manager", None)
        if subagent_manager is not None:
            subagent_manager.llm = new_llm
        if self.compact_manager:
            window = getattr(new_llm, "_profile_max_context", 0)
            self.compact_manager.use_model(self._build_own_llm(), window)
            self._follow_length()
            self._wire_overflow_rescue()

    def _announce_llm(self, identifier: str) -> None:
        """Tell the log and every display surface which model is bound now."""
        model_name = getattr(self.llm, "model", identifier)
        logger.info(
            "Model switched",
            agent_name=self.config.name,
            identifier=identifier,
            model=model_name,
        )
        # ``llm_name`` in the session_info metadata now carries the full
        # ``provider/name@variations`` form so every display surface can
        # show it verbatim.
        self.output_router.notify_activity(
            "session_info",
            f"Model switched to {identifier}",
            metadata={
                "model": model_name,
                "llm_name": identifier,
                "agent_name": shown_name(self),
                "session_id": self._bind_model_session(self.llm),
                **context_figures(self),
            },
        )

    def background_model(self, selector: str = "") -> BackgroundModel | None:
        """A new model for work beside this agent.

        ``selector`` is the user's choice, and raises when it cannot be built.
        Without one it is the small model of the agent's provider, else the agent's
        own, both with the least reasoning, or ``None`` when neither can be built. A
        model that the caller gave is only copied: its name may stand for another one.
        """
        if selector:
            llm = create_llm_from_profile_name(selector)
            provider = model_identity_for(llm).provider or selector.partition("/")[0]
            parallel = runs_in_parallel(provider)
            return BackgroundModel(llm, selector, is_own=False, parallel=parallel)
        own = model_identity_for(self.llm)
        if self._llm_is_given:
            own = ModelIdentity(model=own.model)
        selector = small_model(own)
        if selector and selector.partition("@")[0] != f"{own.provider}/{own.preset}":
            try:
                llm = create_llm_from_profile_name(selector)
                parallel = runs_in_parallel(own.provider)
                return BackgroundModel(llm, selector, is_own=False, parallel=parallel)
            except Exception as exc:
                logger.warning(
                    "Small model unusable; background work runs on the agent's own",
                    agent_name=self.config.name,
                    selector=selector,
                    error=str(exc),
                )
        return self._own_background_model(own)

    def _own_background_model(self, own: ModelIdentity) -> BackgroundModel | None:
        """The agent's own model as an instance of its own."""
        parallel = runs_in_parallel(own.provider)
        preset = (
            get_preset_definition(own.preset, own.provider)
            if own.preset and own.provider
            else None
        )
        if preset is not None:
            chosen = least_reasoning(preset, dict(own.selected_variations or {}))
            selector = selector_with(preset, chosen)
            try:
                llm = create_llm_from_profile_name(selector)
                return BackgroundModel(llm, selector, is_own=True, parallel=parallel)
            except Exception as exc:
                logger.debug("Own model not rebuilt", selector=selector, error=str(exc))
        if isinstance(self.llm, DeferredLLMProvider):
            return None
        llm = fork_llm(self.llm)
        if llm is self.llm:
            return None
        return BackgroundModel(llm, own.model or "", is_own=True, parallel=parallel)

    def llm_identifier(self) -> str:
        """Return the canonical ``provider/name[@variations]`` for the
        currently-bound LLM profile.

        Populated on every :meth:`switch_model` call. On startup the
        agent goes through the bootstrap path instead, so first access
        resolves from config and caches the result — the banner,
        ``/model`` command, and frontend pill all see the identifier
        the user can paste back into ``/model``.
        """
        request = self.model_request()
        if request is None:
            return self._llm_identifier
        if known_nameless(self):
            return ""
        return self.name_model(find_model_name(request))

    def answering_model(self) -> str:
        """The canonical name of the model that wrote the last answer, "" when unknown.

        :meth:`llm_identifier` names the next one, once the model was switched meanwhile.
        """
        asked = self.controller.asked_llm
        if asked is self.llm:
            return self.llm_identifier()
        return (
            getattr(asked, "_llm_identifier", "")
            or model_identity_for(asked).model
            or ""
        )

    def model_request(self) -> dict[str, Any] | None:
        """What the model's name is looked up by; None once the name is known.

        A model that the caller gave is called what it calls itself.
        """
        if self._llm_is_given and not self._llm_identifier:
            self.name_model(getattr(self.llm, "_llm_identifier", ""))
        if self._llm_identifier or self._llm_is_given:
            return None
        controller_data: dict[str, Any] = {
            "picked": self._llm_selector or picked_model(self.config),
            "llm": self.config.llm_profile,
            "model": self.config.model,
            "provider": self.config.provider,
            "variation_selections": dict(self.config.variation_selections or {}),
            **stated_knobs(self.config),
        }
        return {k: v for k, v in controller_data.items() if v not in (None, "", {})}

    def name_model(self, found: str) -> str:
        """Keep the name that was looked up, else the raw id of the bound model."""
        self._llm_identifier = found or model_identity_for(self.llm).model or ""
        return self._llm_identifier

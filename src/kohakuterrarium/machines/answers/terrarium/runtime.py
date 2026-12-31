"""Expose a Terrarium engine through the ``terrarium.runtime`` namespace."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.machines.answers.terrarium.runtime_drive import (
    handle_drive_request,
    is_drive_verb,
)
from kohakuterrarium.machines.answers.terrarium.spawned import spawn_creature
from kohakuterrarium.machines.identity_cache import IdentityNotFound
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.llm.dialect import validate_api_dialect
from kohakuterrarium.llm.pictures.choice import CODEX, GROK, take_from_host
from kohakuterrarium.llm.profiles.backend_registry import remember_package
from kohakuterrarium.llm.profiles.backends import set_remote_backend
from kohakuterrarium.llm.profiles.outage import set_remote_outage
from kohakuterrarium.llm.presets.store import (
    forget_remote_preset,
    model_settings,
    preset_from_data,
    set_remote_default,
    set_remote_preset,
)
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.llm.profiles.variations import parse_variation_selector
from kohakuterrarium.session.history.raw import UserMessageSelector
from kohakuterrarium.session.readonly.models import config_models
from kohakuterrarium.studio.identity.session_summary import (
    SummarySettings,
    parse_settings,
)
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.changes import (
    agent_workspace_changes,
    agent_workspace_diff,
)
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.ops import (
    agent_command_inventory,
    agent_execute_command,
)
from kohakuterrarium.terrarium.graph.identity import GraphIdentityError
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.recipe.models import recipe_models
from kohakuterrarium.terrarium.recipe.discard import discard_recipe_graph_shielded
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.service.pearls import pack_pearl_content
from kohakuterrarium.terrarium.service.service import (
    LocalTerrariumService,
    _normalize_command_args,
    creature_to_info,
)
from kohakuterrarium.terrarium.session.autosession import end_failed_session
from kohakuterrarium.terrarium.service.wire import (
    pack_channel_info,
    pack_connection_result,
    pack_creature_info,
    pack_disconnection_result,
    pack_graph_topology,
    pack_topology_delta,
    unpack_content,
    unpack_creature_build_input,
)
from kohakuterrarium.terrarium.attention.hearers import tell_listeners
from kohakuterrarium.terrarium.creature.status_read import status_read
from kohakuterrarium.terrarium.service.limited import received, without_caller
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.errors import (
    ChannelRenameError,
    ConflictError,
    HistoryMutationConflictError,
    error_text,
)
from kohakuterrarium.utils.wording.language import DEFAULT

logger = get_logger(__name__)

# How long a message waits for the host to say what a model costs.
PRICE_WAIT_S = 3.0
_CHANGES_LISTENERS = {"connect", "disconnect", "start_creature", "wire_creature"}


class _NotHostedHere(KeyError):
    """Signal that routing selected a worker which does not host the creature.

    Remaining a :class:`KeyError` subtype preserves generic error handling while
    allowing the controller to retry stale home-node routing safely.
    """


def _placed(body: dict[str, Any]) -> dict[str, Any]:
    """The other place that the host names for what it adds."""
    given = body.get("placed") or {}
    return {
        key: given[key] for key in ("works_at", "package_tools_here") if key in given
    }


async def _added(
    creatures: list[Creature], defaults: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """What the host is told of creatures it asked for, with ``defaults`` or without."""
    async with status_read(creatures):
        infos = [creature_to_info(creature) for creature in creatures]
    return [pack_creature_info(replace(i, prepared=bool(defaults))) for i in infos]


class TerrariumRuntimeAdapter:
    """Bind a local Terrarium engine to laboratory runtime requests."""

    NAMESPACE = "terrarium.runtime"

    def __init__(
        self,
        engine: Terrarium,
        lab_node: LabRegistrar,
        *,
        node_id: str | None = None,
        session_attacher: "Any" = None,
        identity_cache: "Any" = None,
    ) -> None:
        self._engine = engine
        self._node = lab_node
        if node_id is not None:
            self._node_id = node_id
        else:
            self._node_id = getattr(lab_node, "client_id", None) or "_host"
        self._session_attacher = session_attacher
        # Workers prewarm remote identity before constructing LLM providers.
        self._identity_cache = identity_cache
        self._service: LocalTerrariumService | None = None
        self._seen = SeenMessages()
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        logger.info(
            "lab adapter registered",
            namespace=self.NAMESPACE,
            node_id=self._node_id,
            has_session_attacher=session_attacher is not None,
            has_identity_cache=identity_cache is not None,
        )

    @property
    def node_id(self) -> str:
        return self._node_id

    def detach(self) -> None:
        """Unregister the APP extension. Safe to call once."""
        self._node.unregister_app_extension(self.NAMESPACE)
        logger.info(
            "lab adapter detached",
            namespace=self.NAMESPACE,
            node_id=self._node_id,
        )

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        try:
            with received(msg.type, msg.body or {}) as type_:
                answer = await self._handle(replace(msg, type=type_))
                if type_ in _CHANGES_LISTENERS:
                    await tell_listeners(self._engine)
                return answer
        except _NotHostedHere as e:
            # Catch the routing sentinel before its KeyError base class.
            return {"error": {"kind": "creature_not_hosted", "message": error_text(e)}}
        except (KeyError, FileNotFoundError) as e:
            return {"error": {"kind": "not_found", "message": error_text(e)}}
        except ConflictError as e:
            # Coded conflicts carry their structured detail (code + data)
            # so the caller can rebuild the error.
            error = {"kind": "conflict", "message": str(e)}
            if isinstance(e, (ChannelRenameError, HistoryMutationConflictError)):
                error["code"] = e.code
                error["data"] = getattr(e, "data", None)
            return {"error": error}
        except (ValueError, GraphIdentityError) as e:
            return {"error": {"kind": "invalid", "message": str(e)}}
        except Exception as e:  # pragma: no cover - defensive
            logger.exception("terrarium.runtime handler failed: %s", msg.type)
            return {"error": {"kind": "engine", "message": error_text(e)}}

    async def _send_channel_message(
        self, service: LocalTerrariumService, body: dict[str, Any]
    ) -> dict[str, Any]:
        """Send a user's message to a channel; one that comes again counts once.

        One for a session that is being resumed waits until its file can tell.
        """
        message_id = body.get("message_id") or ""
        await self._engine._restoring_stores.until_over(body["graph_id"])
        key = (body["graph_id"], body["name"], message_id)
        if message_id and key in self._seen:
            return SentToChannel(message_id).to_dict()
        with self._seen.taking(key):
            sent = await service.send_channel_message(
                body["graph_id"],
                body["name"],
                unpack_content(body["content"]),
                sender=body.get("sender", "human"),
                message_id=message_id,
                reply_to=body.get("reply_to"),
                sender_id=body.get("sender_id"),
                outside=body.get("outside"),
            )
        return sent.to_dict()

    def _require_hosted(self, creature_id: str):
        """Look up the creature on this engine or raise :class:`_NotHostedHere`."""
        try:
            return self._engine.get_creature(creature_id)
        except KeyError:
            raise _NotHostedHere(creature_id) from None

    async def _attach_then_start(self, creature: Creature, start: bool) -> None:
        """Give an added creature its session and settings, then start it.

        A failure undoes the add.
        """
        try:
            await self._session_attacher.attach(creature.creature_id)
            store = self._engine._session_stores.get(creature.graph_id)
            if store is not None:
                await self._engine.attach_session(creature.graph_id, store)
            await self._engine.settle(creature)
            if start:
                await self._engine.start(creature.creature_id)
        except BaseException:
            await self._undo_add(creature)
            raise

    async def _undo_add(self, creature: Creature) -> None:
        """Remove a creature that did not start, with the session made for it.

        A session that held anything before stays, here and at the controller.
        """
        attacher, graph_id = self._session_attacher, creature.graph_id
        graph = self._engine._topology.graphs.get(graph_id)
        alone = graph is not None and graph.creature_ids == {creature.creature_id}
        if attacher is not None and alone:
            attacher.discard_graph(graph_id)
        if creature.creature_id in self._engine:
            await self._engine.remove_creature(creature.creature_id, split=False)
        if attacher is None:
            return
        names = [record_key(creature)]
        created = [creature.created_session or ""]
        if await end_failed_session(self._engine, graph_id, created, names):
            await attacher.withdraw(graph_id, names)

    async def _start_added(self, creature: Creature, start: bool = True) -> None:
        """Settle and start a creature, with a session where this worker keeps them."""
        if self._session_attacher is not None:
            await self._attach_then_start(creature, start)
            return
        try:
            await self._engine.settle(creature)
            if start:
                await self._engine.start(creature.creature_id)
        except BaseException:
            await self._undo_add(creature)
            raise

    async def _start_recipe(self, members: list[Creature], graph_id: str) -> None:
        """Settle and start the creatures of a recipe; a failure discards all."""
        try:
            for creature in members:
                await self._engine.settle(creature)
            await self._engine.start_all(members)
        except BaseException:
            await self._discard_recipe(graph_id)
            raise

    async def _discard_recipe(self, graph_id: str) -> None:
        """Remove a recipe that was just applied, with its session here and at the host."""
        names = [record_key(one) for one in self._members_of(graph_id)]
        attacher = self._session_attacher
        await discard_recipe_graph_shielded(
            self._engine,
            graph_id,
            before_store_close=lambda: attacher and attacher.discard_graph(graph_id),
        )
        if attacher is not None:
            await attacher.withdraw(graph_id, names)

    def _members_of(self, graph_id: str) -> list[Creature]:
        return [c for c in self._engine.list_creatures() if c.graph_id == graph_id]

    async def _prewarm_identity(self, config: Any, llm: Any = None) -> None:
        """Best-effort preload remote profiles and credentials for LLM creation.

        ``llm`` is the model chosen instead of the one in ``config``.
        """
        if self._identity_cache is None:
            return
        if isinstance(llm, str) and llm:
            await self.prepare_model(llm)
        # Path inputs must be loaded before profile and provider fields are visible.
        if isinstance(config, (str, Path)):
            try:
                config = load_agent_config(config)
            except Exception:  # adding the creature reports it
                return
        if isinstance(config, AgentConfig):
            for selector in config_models(pack_agent_config(config)):
                await self.prepare_model(selector)
        await self.prepare_shared_models()

    async def _prepare_recipe(self, recipe_path: str, llm: str | None) -> None:
        """Get what the models of a recipe need from the controller, if it has it."""
        if self._identity_cache is None:
            return
        try:
            recipe = await asyncio.to_thread(load_terrarium_config, recipe_path)
        except Exception:  # applying the recipe reports it
            return
        models = await asyncio.to_thread(recipe_models, recipe) or ()
        for selector in dict.fromkeys([*models, llm or ""]):
            await self.prepare_model(selector)
        await self.prepare_shared_models()

    async def prepare_model(self, selector: str) -> None:
        """Get what building a model needs from the controller, if it has it."""
        if self._identity_cache is None:
            return
        await self._prewarm_profile_by_selector(selector)
        provider, sep, _name = selector.partition("/")
        if sep:
            await self._identity_cache.prefetch_for_provider(provider)
        if provider == CODEX:
            await self._identity_cache.prefetch_for_codex_if_needed()

    async def _use_price_of_now(self, creature: Creature) -> None:
        """Know what the user gave as the price of the creature's model by now."""
        cache = self._identity_cache
        if cache is None:
            return
        try:
            model = creature.agent.llm_identifier().partition("@")[0]
            if not model:
                return
            cache.invalidate(kind="profile", name=model)
            profile = await asyncio.wait_for(cache.get_profile(model), PRICE_WAIT_S)
            self._stash_remote_preset(model, profile)
        except Exception as exc:
            logger.debug("price of a model not known anew", error=str(exc))

    async def host_compact_model(self) -> str:
        """The host's model for compactions, with what building it needs."""
        if self._identity_cache is None:
            return ""
        model = await self._identity_cache.get_compact_model()
        if model:
            await self.prepare_model(model)
        return model

    async def host_compact_when_idle(self) -> int:
        """From how many tokens on the host has idle conversations compacted."""
        if self._identity_cache is None:
            return 0
        return await self._identity_cache.get_compact_when_idle()

    async def host_pictures(self, selector: str, own_provider: str) -> dict[str, Any]:
        """The host's choice for pictures, with the login or key it needs."""
        cache = self._identity_cache
        if cache is None:
            return {}
        told = await cache.get_pictures(selector, own_provider)
        provider = str(told.get("selector") or "").partition("/")[0]
        if provider and told["format"] == CODEX and not told["backend"].get("base_url"):
            await cache.prefetch_for_codex_if_needed()
        elif provider and told["format"] != GROK:
            await cache.prefetch_for_provider(provider)
        return told

    async def _know_host_pictures(self) -> None:
        """Know what the host has chosen for pictures."""
        take_from_host(await self.host_pictures("", ""))

    async def host_summary_settings(self) -> SummarySettings:
        """How the host has sessions summarized, with what building its model needs."""
        if self._identity_cache is None:
            return SummarySettings()
        settings = parse_settings(await self._identity_cache.get_session_summary())
        if settings.model:
            await self.prepare_model(settings.model)
        return settings

    async def _use_host_default(self) -> None:
        """Know the host's default model, with what building it needs."""
        if self._identity_cache is None or model_settings()["default_model"]:
            return
        model = await self._identity_cache.get_default_model()
        set_remote_default(model)
        if model:
            await self.prepare_model(model)

    async def prepare_shared_models(self) -> None:
        """Get what the default model, compactions and pictures need, while the host has
        a creature built.
        """
        for get in (
            self._use_host_default,
            self.host_compact_model,
            self._know_host_pictures,
        ):
            try:
                await get()
            except Exception as exc:
                logger.debug("a model of the host not prepared", error=str(exc))

    async def _prewarm_profile_by_selector(self, selector: str) -> None:
        """Preload a selected host profile before switching a worker model."""
        cache = self._identity_cache
        if cache is None or not selector:
            return
        try:
            base, _ = parse_variation_selector(selector)
            profile = await cache.get_profile(base)
        except IdentityNotFound:
            provider, sep, name = base.partition("/")
            forget_remote_preset(provider if sep else "", name if sep else base)
            return
        except Exception:  # pragma: no cover - best-effort
            return
        if not isinstance(profile, dict):
            return
        self._stash_remote_preset(base, profile)
        prov = profile.get("provider") or ""
        if prov:
            await cache.prefetch_for_provider(prov)
        if (profile.get("backend_type") or "") == "codex":
            await cache.prefetch_for_codex_if_needed()

    @staticmethod
    def _stash_remote_preset(profile_name: str, profile: dict) -> None:
        """Register a host-fetched backend and preset for synchronous resolution."""
        if "/" in profile_name:
            prov_part, name_part = profile_name.split("/", 1)
        else:
            prov_part = ""
            name_part = profile_name
        provider = prov_part or profile.get("provider") or ""
        if not provider:
            return
        backend_type = profile.get("backend_type") or provider
        backend = LLMBackend(
            name=provider,
            backend_type=backend_type,
            base_url=profile.get("base_url", "") or "",
            api_key_env=profile.get("api_key_env", "") or "",
            provider_name=profile.get("backend_provider_name") or "",
            provider_native_tools=list(profile.get("backend_native_tools") or []),
            api_dialect=profile.get("backend_api_dialect"),
        )
        validate_api_dialect(profile.get("api_dialect"), backend_type)
        try:
            preset = preset_from_data(name_part, profile, provider)
        except Exception:  # pragma: no cover - defensive
            return
        set_remote_backend(backend)
        remember_package(backend_type, str(profile.get("backend_package") or ""))
        set_remote_outage(provider, profile.get("backend_outage"))
        set_remote_preset(provider, name_part, preset)

    async def _apply_recipe(self, body: dict[str, Any]) -> dict[str, Any]:
        """Apply a recipe into a fresh graph for the host."""
        llm = body.get("llm")
        if llm is not None and not isinstance(llm, str):
            raise ValueError("llm must be a selector string")
        recipe_path = str(body.get("recipe_path") or "")
        if not recipe_path:
            raise ValueError("recipe_path is required")
        if "session_path" in body:
            raise ValueError("session_path is worker-owned and cannot be provided")
        persist = body.get("persist", False)
        if not isinstance(persist, bool):
            raise ValueError("persist must be a boolean")
        await self._prepare_recipe(recipe_path, llm)
        defaults = body.get("defaults")
        ids = self._engine._recipe_identities
        with ids.avoiding(body.get("taken_ids", [])):
            graph = await self._engine.apply_recipe(
                recipe_path,
                pwd=body.get("pwd"),
                llm=llm,
                strict=bool(body.get("strict", True)),
                start=bool(body.get("start", True)),
                session=True if persist else False,
                session_name=str(body.get("session_name") or ""),
                io="hosted",
                settings={"defaults": defaults} if defaults else None,
                **_placed(body),
            )
        members = self._members_of(graph.graph_id)
        if defaults:
            await self._start_recipe(members, graph.graph_id)
        return {
            "graph": pack_graph_topology(graph),
            "creatures": await _added(members, defaults),
        }

    async def _add_creature(self, body: dict[str, Any]) -> dict[str, Any]:
        """Add the creature that the host asks for, with its session."""
        config = unpack_creature_build_input(body["config"])
        # LLM construction needs remote profiles and credentials already cached.
        await self._prewarm_identity(config, body.get("llm"))
        # With a session, the start waits until the store records it.
        start = bool(body.get("start", True))
        defaults = body.get("defaults")
        creature = await self._engine.add_creature(
            config,
            graph=body.get("graph_id"),
            creature_id=body.get("creature_id"),
            llm=body.get("llm"),
            pwd=body.get("pwd"),
            start=start and self._session_attacher is None and not defaults,
            is_privileged=body.get("is_privileged"),
            parent_creature_id=body.get("parent_creature_id"),
            # Studio display names override the packaged config name.
            name=body.get("name"),
            # Remote attach owns input; configured CLI input would steal worker stdin.
            io="hosted",
            # Studio can repair model and configuration failures after spawn.
            strict=False,
            # WorkerSessionAttacher is the sole persistence owner for remote creatures.
            session=False,
            settings={"defaults": defaults} if defaults else None,
            _look=body.get("look", ""),
            **_placed(body),
        )
        # The tee keeps worker persistence and the controller mirror consistent.
        if defaults:
            starts = bool(body.get("start_prepared"))
            await self._start_added(creature, starts)
        elif self._session_attacher is not None:
            await self._attach_then_start(creature, start)
        if body.get("enroll"):
            await self._engine.enroll_members(creature.graph_id)
        (info,) = await _added([creature], defaults)
        return {"creature_info": info}

    def _local_service(self) -> LocalTerrariumService:
        """The in-process service over this engine, built on first use."""
        if self._service is None:
            self._service = LocalTerrariumService(self._engine, node_id=self._node_id)
        return self._service

    async def _handle(self, msg: AppMessage) -> dict[str, Any]:
        service = self._local_service()
        # Drive dispatch preserves typed errors before generic mapping applies.
        if is_drive_verb(msg.type):
            return await handle_drive_request(service, msg)
        match msg.type:
            case "node_id":
                # Client IDs may be assigned after adapter construction.
                live = getattr(self._node, "client_id", None) or self._node_id
                return {"node_id": live}

            case "list_creatures":
                found = await service.list_creatures()
                return {"creatures": [pack_creature_info(info) for info in found]}

            case "get_creature_info":
                # Fan-out reads use null to mean "not on this node" and continue elsewhere.
                info = await service.get_creature_info(msg.body["creature_id"])
                return {"creature_info": info and pack_creature_info(info)}

            case "list_graphs":
                return {
                    "graphs": [
                        pack_graph_topology(g) for g in self._engine.list_graphs()
                    ]
                }

            case "get_graph":
                try:
                    g = self._engine.get_graph(msg.body["graph_id"])
                except KeyError:
                    return {"graph": None}
                return {"graph": pack_graph_topology(g)}

            case "list_channels":
                try:
                    g = self._engine.get_graph(msg.body["graph_id"])
                except KeyError:
                    return {"channels": []}
                return {
                    "channels": [
                        pack_channel_info(info) for info in g.channels.values()
                    ]
                }

            case "creature_status":
                return {
                    "status": await service.creature_status(msg.body["creature_id"])
                }

            case "status_snapshot":
                return {"status": await service.status_snapshot()}

            case "apply_recipe":
                return await self._engine.arrivals.run(self._apply_recipe(msg.body))

            case "discard_recipe":
                graph_id = str(msg.body.get("graph_id") or "")
                if not graph_id:
                    raise ValueError("graph_id is required")
                await self._discard_recipe(graph_id)
                return {}
            case "add_creature":
                return await self._engine.arrivals.run(self._add_creature(msg.body))

            case "spawn_creature":
                creature = await self._engine.arrivals.run(
                    spawn_creature(
                        self._engine,
                        msg.body,
                        prepare_model=self.prepare_model,
                        prewarm=self._prewarm_identity,
                        start=self._start_added,
                    )
                )
                (info,) = await _added([creature])
                return {"creature_info": info}

            case "remove_creature":
                cid = msg.body["creature_id"]
                # Validate routing before mutation so inner failures cannot trigger a retry.
                self._require_hosted(cid)
                await self._engine.remove_creature(
                    cid, subtree=bool(msg.body.get("subtree", False))
                )
                return {}

            case "set_spawn_budget":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                await self._engine.set_spawn_budget(cid, **msg.body["limits"])
                return {}

            case "start_creature":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                await self._engine.start(cid)
                return {}

            case "stop_creature":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                await self._engine.stop(cid)
                return {}

            case "shutdown":
                await self._engine.shutdown()
                return {}

            case "add_channel":
                info = await self._engine.add_channel(
                    msg.body["graph_id"],
                    msg.body["name"],
                    msg.body.get("description", ""),
                )
                return {"channel": pack_channel_info(info)}

            case "rename_channel":
                name = await self._engine.rename_channel(
                    msg.body["graph_id"],
                    msg.body["name"],
                    msg.body["new_name"],
                    team=msg.body.get("team", ()),
                )
                return {"name": name}

            case "update_channel":
                info = await self._engine.update_channel(
                    msg.body["graph_id"],
                    msg.body["name"],
                    description=msg.body.get("description"),
                    closed=msg.body.get("closed"),
                    attention=msg.body.get("attention"),
                )
                return {"channel": pack_channel_info(info)}

            case "remove_channel":
                delta = await self._engine.remove_channel(
                    msg.body["graph_id"], msg.body["name"]
                )
                return {"delta": pack_topology_delta(delta)}

            case "channel_history":
                history = await service.channel_history(
                    msg.body["graph_id"],
                    msg.body["name"],
                    limit=msg.body.get("limit"),
                    recorded=bool(msg.body.get("recorded")),
                )
                return {"messages": history}

            case "send_channel_message":
                return await self._send_channel_message(service, msg.body)

            case "connect":
                result = await self._engine.connect(
                    msg.body["sender_id"],
                    msg.body["receiver_id"],
                    channel=msg.body.get("channel"),
                    into=msg.body.get("into"),
                )
                return {"result": pack_connection_result(result)}

            case "disconnect":
                result = await self._engine.disconnect(
                    msg.body["sender_id"],
                    msg.body["receiver_id"],
                    channel=msg.body.get("channel"),
                    heard_elsewhere=msg.body.get("heard_elsewhere") or (),
                )
                return {"result": pack_disconnection_result(result)}

            case "inject_input":
                # Validate routing before injection to prevent retries duplicating input.
                cid = msg.body["creature_id"]
                await self._use_price_of_now(self._require_hosted(cid))
                await service.inject_input(
                    cid,
                    unpack_content(msg.body["message"]),
                    source=msg.body.get("source", "chat"),
                )
                return {}

            # Hosted checks let the controller repair stale home-node routing.
            case "interrupt":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                send_now = msg.body.get("send_now") or False
                by_user = bool(msg.body.get("by_user", True))
                await service.interrupt(cid, send_now=send_now, by_user=by_user)
                return {}

            case "list_jobs":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"jobs": await service.list_jobs(cid)}

            case "stop_job":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                cancelled = await service.stop_job(cid, msg.body["job_id"])
                return {"cancelled": bool(cancelled)}

            case "promote_job":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"promoted": await service.promote_job(cid, msg.body["job_id"])}

            case "job_output":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                output = await service.job_output(
                    cid, msg.body["job_id"], msg.body.get("after")
                )
                return {"output": output}

            case "capture_context":
                creature = self._require_hosted(msg.body["creature_id"])
                return creature.capture_context().to_dict()

            case (
                "read_subagent_conversation"
                | "send_to_subagent"
                | "list_pearls"
                | "read_pearl_version"
                | "read_pearl_content"
                | "restore_pearl"
                | "save_pearl"
                | "report_page_errors"
                | "make_pearl"
                | "delete_pearl"
            ):
                body = dict(msg.body)
                cid = body.pop("creature_id")
                self._require_hosted(cid)
                result = await getattr(service, msg.type)(cid, **body)
                if msg.type == "read_pearl_content":
                    return pack_pearl_content(result)
                return result

            case "seat_guest" | "guest_request":
                body = without_caller(msg.body)
                cid = body.pop("creature_id")
                self._require_hosted(cid)
                return await getattr(service, msg.type)(cid, **body)

            case "chat_history":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"history": await service.chat_history(cid)}

            case (
                "chat_history_detail"
                | "chat_history_page"
                | "channel_history_page"
                | "channel_history_detail"
            ):
                body = dict(msg.body)
                if msg.type in ("chat_history_page", "chat_history_detail"):
                    cid = body.pop("creature_id")
                    self._require_hosted(cid)
                    result = await getattr(service, msg.type)(cid, **body)
                else:
                    graph_id, name = body.pop("graph_id"), body.pop("name")
                    operation = getattr(service, msg.type)
                    result = await operation(graph_id, name, **body)
                return {"history": result}

            case "chat_branches":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"branches": await service.chat_branches(cid)}

            case "regenerate":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                raw_target = msg.body.get("target")
                return await service.regenerate(
                    cid,
                    turn_index=msg.body.get("turn_index"),
                    branch_view=msg.body.get("branch_view"),
                    request_id=msg.body.get("request_id"),
                    target=UserMessageSelector(**raw_target) if raw_target else None,
                    on_busy=msg.body.get("on_busy", "reject"),
                )

            case "edit_message":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                raw_target = msg.body.get("target")
                return await service.edit_message(
                    cid,
                    msg.body["msg_idx"],
                    unpack_content(msg.body["content"]),
                    turn_index=msg.body.get("turn_index"),
                    user_position=msg.body.get("user_position"),
                    branch_view=msg.body.get("branch_view"),
                    request_id=msg.body.get("request_id"),
                    target=UserMessageSelector(**raw_target) if raw_target else None,
                    on_busy=msg.body.get("on_busy", "reject"),
                )

            case "rewind":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                await service.rewind(cid, msg.body["msg_idx"])
                return {}

            case "get_scratchpad":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"scratchpad": await service.get_scratchpad(cid)}

            case "patch_scratchpad":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {
                    "scratchpad": await service.patch_scratchpad(
                        cid, msg.body["updates"]
                    )
                }

            case "list_triggers":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"triggers": await service.list_triggers(cid)}

            case "get_env":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"env": await service.get_env(cid)}

            case "get_system_prompt":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.get_system_prompt(cid)

            case "get_working_dir":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"working_dir": await service.get_working_dir(cid)}

            case "set_working_dir":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                applied = await service.set_working_dir(cid, msg.body["new_path"])
                return {"working_dir": applied}

            case "workspace_changes":
                creature = self._require_hosted(msg.body["creature_id"])
                return await agent_workspace_changes(
                    creature.agent, msg.body.get("root")
                )

            case "workspace_diff":
                creature = self._require_hosted(msg.body["creature_id"])
                return await agent_workspace_diff(
                    creature.agent,
                    msg.body["path"],
                    old_path=msg.body.get("old_path"),
                    root=msg.body.get("root"),
                    context=int(msg.body.get("context", 3)),
                )

            case "native_tool_inventory":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"inventory": await service.native_tool_inventory(cid)}

            case "get_native_tool_options":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"options": await service.get_native_tool_options(cid)}

            case "set_native_tool_options":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                options = await service.set_native_tool_options(
                    cid, msg.body["tool"], msg.body.get("values", {})
                )
                return {"options": options}

            case "switch_model":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                model = msg.body["model"]
                # Remote profiles must be registered before synchronous model resolution,
                # as the host has them now.
                if self._identity_cache is not None:
                    self._identity_cache.invalidate(
                        kind="profile", name=model.partition("@")[0]
                    )
                await self._prewarm_profile_by_selector(model)
                return {"model": await service.switch_model(cid, model)}

            case "list_plugins":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"plugins": await service.list_plugins(cid)}

            case "toggle_plugin":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.toggle_plugin(
                    cid,
                    msg.body["plugin_name"],
                    bool(msg.body.get("enabled", True)),
                    by_hand=bool(msg.body.get("by_hand", True)),
                )

            case "list_output_wiring":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return {"edges": await service.list_output_wiring(cid)}

            case "wire_output":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.wire_output(
                    cid,
                    msg.body["target"],
                    cluster_target=bool(msg.body.get("cluster_target", False)),
                )

            case "unwire_output":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                ok = await service.unwire_output(cid, msg.body["edge_id"])
                return {"unwired": ok}

            case "unwire_output_sink":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                ok = await service.unwire_output_sink(cid, msg.body["sink_id"])
                return {"unwired": ok}

            case "wire_creature":
                # Wiring lookup failures are resource errors, not stale home-node signals.
                await service.wire_creature(
                    msg.body["graph_id"],
                    msg.body["creature_id"],
                    msg.body["channel"],
                    msg.body["direction"],
                    enabled=bool(msg.body.get("enabled", True)),
                    join=bool(msg.body.get("join", False)),
                )
                return {}

            case "attach_policies":
                return {
                    "policies": await service.attach_policies(msg.body["creature_id"])
                }

            case "session_attach_policies":
                sid = msg.body["session_id"]
                return {"policies": await service.session_attach_policies(sid)}

            case "runtime_graph_snapshot":
                return {"snapshot": await service.runtime_graph_snapshot()}

            case "list_modules":
                cid = msg.body["creature_id"]
                await self._use_price_of_now(self._require_hosted(cid))
                return {"modules": await service.list_modules(cid)}

            case "get_module_options":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.get_module_options(
                    cid,
                    msg.body["module_type"],
                    msg.body["module_name"],
                )

            case "set_module_options":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.set_module_options(
                    cid,
                    msg.body["module_type"],
                    msg.body["module_name"],
                    msg.body.get("values", {}),
                )

            case "toggle_module":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.toggle_module(
                    cid, msg.body["module_type"], msg.body["module_name"]
                )

            case "switch_module":
                cid = msg.body["creature_id"]
                self._require_hosted(cid)
                return await service.toggle_module(
                    cid,
                    msg.body["module_type"],
                    msg.body["module_name"],
                    bool(msg.body["enabled"]),
                )

            case "command_inventory":
                if msg.sender_node != HOST_NODE_ID:
                    return {
                        "error": {
                            "kind": "forbidden",
                            "message": (
                                "command_inventory refused from non-host origin "
                                f"{msg.sender_node!r}"
                            ),
                        }
                    }
                cid = msg.body["creature_id"]
                creature = self._require_hosted(cid)
                return agent_command_inventory(creature.agent)

            case "execute_command":
                # Principal and operator authority may only originate from the host.
                if msg.sender_node != HOST_NODE_ID:
                    return {
                        "error": {
                            "kind": "forbidden",
                            "message": (
                                "execute_command refused from non-host origin "
                                f"{msg.sender_node!r}"
                            ),
                        }
                    }
                cid = msg.body["creature_id"]
                creature = self._require_hosted(cid)
                # Shared coercion keeps remote command arguments aligned with local calls.
                args = _normalize_command_args(msg.body.get("args"))
                folders = msg.body.get("folders")
                return await agent_execute_command(
                    creature.agent,
                    msg.body["command"],
                    args,
                    service=service,
                    engine=self._engine,
                    creature_id=cid,
                    principal=msg.body.get("principal", "user:local"),
                    is_operator=msg.body.get("is_operator", False),
                    folders=(
                        OpenFolders.from_body(folders) if folders is not None else None
                    ),
                    language=msg.body.get("language", DEFAULT),
                    typed=msg.body.get("typed", ""),
                )

            case _:
                return {
                    "error": {
                        "kind": "unknown_type",
                        "message": f"unsupported terrarium.runtime type: {msg.type!r}",
                    }
                }


__all__ = ["TerrariumRuntimeAdapter"]

"""Terrarium runtime engine.

The engine hosts every running creature in the process and owns the
graph-level state (which creatures share a session, which channels
exist, who listens / sends).  A standalone ``kt run creature.yaml``
becomes a 1-creature graph; a multi-agent recipe becomes one or more
larger graphs.  Topology can change at runtime — channels can be
added or rewired between any pair of creatures, and the engine fans
the change out to live agents (channel-trigger injection, environment
union on graph merge, session-store copy on graph split).
"""

import asyncio
import time
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import AbstractAsyncContextManager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.session.run_state as _run_state
import kohakuterrarium.terrarium.commands  # noqa: F401  (offers its commands)
import kohakuterrarium.terrarium.session.autosession as _autosession
import kohakuterrarium.terrarium.channels.lifecycle as _lifecycle
import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.creature.settling as _settling
import kohakuterrarium.terrarium.engine.creature_add as _engine_creature_add
import kohakuterrarium.terrarium.engine.observability as _observability
import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
import kohakuterrarium.terrarium.graph.identity_engine as _identity
import kohakuterrarium.terrarium.recipe.loader as _recipe
import kohakuterrarium.terrarium.recipe.identity as _recipe_identity
import kohakuterrarium.terrarium.recipe.transaction as _recipe_transaction
import kohakuterrarium.terrarium.resume.resume as _resume
from kohakuterrarium.session.resume.images import MissingImagesPolicy
import kohakuterrarium.terrarium.root as _root
import kohakuterrarium.terrarium.graph.topology as _topo
import kohakuterrarium.terrarium.spawn.elsewhere as _elsewhere
import kohakuterrarium.terrarium.wiring.wiring as _wiring
import kohakuterrarium.terrarium.drive.runtime as _drive_runtime
from kohakuterrarium.core.config.attention import (
    changed_block,
    channel_block,
    newer_block,
)
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.jobs.left_running import LeftRunning
from kohakuterrarium.errors import EndedMeanwhileError, HistoryMutationConflictError
from kohakuterrarium.llm.profiles.access import supports_history_edit
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.terrarium.attention.settings import watch_attention_settings
from kohakuterrarium.terrarium.attention.watch import look_again
from kohakuterrarium.terrarium.budding.asked import BudAsked
from kohakuterrarium.terrarium.budding.leaving import CopiesOfBuds
from kohakuterrarium.terrarium.channels.rename import rename_live_channel
from kohakuterrarium.terrarium.creature.host import (
    Creature,
    CreatureBuildInput,
    build_creature,
)
from kohakuterrarium.terrarium.creature.looks import keep_no_look, no_look_kept
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.engine.arrivals import Arrivals
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    DisconnectionResult,
    EngineEvent,
    EventFilter,
    EventKind,
    RootAssignment,
)
from kohakuterrarium.terrarium.resume.not_restored import tell_left_out
from kohakuterrarium.terrarium.resume.restoring import RestoringStores
from kohakuterrarium.terrarium.runtime_prompt import RuntimeGraphPrompt
from kohakuterrarium.terrarium.session.precopy import (
    PreparedCopies,
    close_retired,
    topology_change,
)
from kohakuterrarium.terrarium.spawn.budget import Place, set_budget
from kohakuterrarium.terrarium.spawn.money import MoneyOfTeams
from kohakuterrarium.terrarium.spawn.settings import watch as watch_spawn_settings
from kohakuterrarium.terrarium.tools.group import sync_group_tools
from kohakuterrarium.terrarium.graph.attendance import STRUCTURE
from kohakuterrarium.terrarium.graph.ownership import (
    children_of,
    descendants,
    parent_elsewhere,
)
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyDelta,
    TopologyState,
)
from kohakuterrarium.modules.plugin.creature import (
    CreatureInfo,
    DriveInfo,
    SessionInfo,
)
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import Limits, current_limits, limits_of, under
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.terrarium.drive.store.store import DriveRepositoryClosedError
from kohakuterrarium.terrarium.spawn.host_settings import HostSettings

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.config import TerrariumConfig

_bud = deferred("kohakuterrarium.terrarium.budding.bud:bud")
_give_back = deferred("kohakuterrarium.terrarium.budding.give_back:give_back")
_creature_info = deferred("kohakuterrarium.terrarium.creature.info:creature_info")
_drives_known = deferred("kohakuterrarium.terrarium.creature.info:drives_known")
_sessions_known = deferred("kohakuterrarium.terrarium.creature.info:sessions_known")
_pearls_of = deferred("kohakuterrarium.terrarium.creature.team_pearls:pearls_of")

_logger = get_logger(__name__)

# How many creatures the error about an unknown one names.
_MOST_NAMED = 10

# A few user-facing aliases so callers can refer to creatures and graphs
# either by handle or by id.  The engine accepts both forms.
CreatureRef = Creature | str
GraphRef = GraphTopology | str


class Terrarium:
    """Multi-agent runtime engine.

    Hosts any number of creatures (single agents) and connects them via
    channels.  A standalone agent is a 1-creature graph; a "terrarium
    config" is a multi-creature graph.  Topology can change at runtime.
    See :meth:`from_recipe`, :meth:`resume`, :meth:`with_creature` for
    the three common construction shapes.
    """

    # Construction

    def __init__(
        self,
        *,
        pwd: str | None = None,
        session_dir: str | None = None,
        drive_config: Any = None,
        drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
        drive_store: Any = None,
        host_resources: bool = True,
        data_dir: str | None = None,
        limits: Limits | None = None,
        served: bool = False,
    ) -> None:
        """Create an engine.

        ``session_dir`` turns on **autosession**: every new graph gets a
        ``<session_dir>/<graph_id>.kohakutr`` store automatically (and
        merge/split children land there too).  Without it, persistence
        is opt-in per call via ``add_creature(session=...)`` /
        ``apply_recipe(session=...)`` / ``attach_session``.

        Drive is enabled by default with fresh generic and goal registrations.
        ``DriveRuntimeConfig(enabled=False)`` explicitly opts out, while an
        explicitly empty registration set is invalid for an enabled runtime.
        ``drive_store`` overrides the default in-memory repository.
        ``data_dir`` is where plugins of its creatures keep files that outlive a
        session; without it they use the config directory. The engine
        never reads Studio settings or ``~/.kohakuterrarium``. ``limits`` apply to
        every creature it builds. ``served`` says that a server shows what its
        creatures ask, so a question waits there while nobody looks.
        """
        self._pwd = pwd
        self._session_dir = session_dir
        self._data_dir = data_dir
        self._host_resources = bool(host_resources)
        self._limits = limits
        # What the host of a laboratory has set for all creatures; None on the host.
        self.settings_of_host: HostSettings | None = None
        # The MCP servers of the project that a creature works in (blocking); set by
        # whoever keeps projects.
        self.project_servers: Callable[[Any], list[Any]] | None = None
        # Built by default; an explicitly disabled config opts out.
        self._drive_runtime = _drive_runtime.build_drive_runtime(
            self, drive_config, drive_registrations, drive_store
        )
        self._topology = TopologyState()
        self._creatures: dict[str, Creature] = {}
        self._recipe_identities = _recipe_identity.RecipeIdentityReservations()
        self._recipe_graph_locks: dict[str, asyncio.Lock] = {}
        self._environments: dict[str, Environment] = {}
        # Long operations at work on this engine (service/node/jobs.py).
        self._node_jobs: Any = None
        self._session_stores: dict[str, "SessionStore"] = {}
        # Saved sessions of graphs whose creatures are still being restored.
        self._restoring_stores = RestoringStores()
        self.arrivals = Arrivals()
        # What commands of its creatures left running, also of those that are gone.
        self.left_running = LeftRunning(session_dir)
        self.bud_copies = CopiesOfBuds(self)
        # Held from planning a graph merge or split until it is applied.
        self._topology_lock = asyncio.Lock()
        # Graphs of the merge being prepared: their record keys stay distinct.
        self._merging_graphs: tuple[str, ...] = ()
        # Session copies made ahead for the change being applied.
        self._prepared_copies: PreparedCopies | None = None
        # Closers of the stores a merge or split replaced.
        self._retired_stores: list[Callable[[], None]] = []
        # Unfinished copies of an earlier run are removed from the session dir once.
        self._session_dir_swept = False
        # The looks a new creature leaves to others while it can.
        self.looks_taken: Callable[[], Iterable[str]] = tuple
        # The looks on other machines: in the team of a graph, and in others.
        self.looks_beyond: Callable[[str], tuple[Iterable[str], Iterable[str]]] = (
            lambda _graph_id: ((), ())
        )
        # The look that is kept for what a new creature is made of, "" for none.
        self.look_kept: Callable[[Creature], Awaitable[str]] = no_look_kept
        # Keeps the look the user chose for a creature for what that is made of.
        self.keep_look: Callable[[Creature, str], Awaitable[None]] = keep_no_look
        # Told the id of a creature and the look the user chose for it.
        self.look_chosen: Callable[[str, str], None] = lambda _id, _look: None
        # Where splits put new session files when there is no session dir.
        self._split_dir: Path | None = None
        # Finds the file of a session that ended here and is still being sent.
        self._ended_session: Callable[[str], Path | None] = lambda _sid: None
        # Waits until the host has every record of a session that ended here.
        self._records_sent: Callable[[str], Awaitable[None]] | None = None
        # Sends the host what was added to the file of a session that ended here.
        self._send_added: Callable[[str, Path], None] = lambda _sid, _path: None
        # Keeps the sender away from a session that ended here while it is deleted.
        self._deleting_ended: Callable[[str], AbstractAsyncContextManager] = (
            lambda _sid: nullcontext()
        )
        self._workspace_move_stop_hook: (
            Callable[[Terrarium, str], Awaitable[None]] | None
        ) = None
        # Guests somebody removed: they may not take their seat again.
        self._dismissed_guests: set[str] = set()
        # graph_ids whose stores THIS engine minted (closed on shutdown).
        self._owned_sessions: set[str] = set()
        self._subscribers: list[_observability.Subscriber] = []
        # Called with every event the moment it is emitted.
        self.on_event: list[Callable[[EngineEvent], None]] = []
        # Each says whether it takes the questions of a creature that nobody sees.
        self._answerers: list[Callable[[Creature], bool]] = (
            [lambda _creature: True] if served else []
        )
        self._running = True
        self._shutting_down = False
        # Live runtime-graph prompt block — refreshed reactively when the
        # engine emits topology / wire / parent-link events. Attaches
        # lazily on the first ``async with`` / ``__aenter__`` so a sync
        # construction in tests doesn't require an event loop.
        self._runtime_prompt = RuntimeGraphPrompt(self)
        self.money = MoneyOfTeams(self)
        watch_spawn_settings(self)
        watch_attention_settings(self)

    @classmethod
    async def from_recipe(
        cls,
        recipe: "TerrariumConfig | str",
        *,
        pwd: str | None = None,
        llm: Any = None,
        io: str = "config",
        session: "bool | str | Path | SessionStore | None" = None,
        drive_config: Any = None,
        drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
        drive_store: Any = None,
    ) -> "Terrarium":
        """Build a Terrarium from a recipe.

        ``llm``, ``io`` and ``session`` are those of :meth:`apply_recipe`. Drive
        configuration belongs to the engine constructor, never to the recipe.
        """
        engine = cls(
            pwd=pwd,
            drive_config=drive_config,
            drive_registrations=drive_registrations,
            drive_store=drive_store,
        )
        await engine.apply_recipe(recipe, pwd=pwd, llm=llm, io=io, session=session)
        engine._runtime_prompt.attach()
        return engine

    @classmethod
    async def resume(
        cls,
        store: "SessionStore | str",
        *,
        pwd: str | None = None,
        workspace_overrides: dict[str, str] | None = None,
        llm: Any = None,
        drive_config: Any = None,
        drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
        drive_store: Any = None,
        missing_images: MissingImagesPolicy = "warn",
        image_repair_confirmation: str | None = None,
        io: str = "none",
        use_all_parts: bool = False,
        guard_defaults: Mapping[str, Any] | None = None,
    ) -> "Terrarium":
        """Preflight and adopt a saved session into a fresh engine.

        ``io`` is the one of :meth:`add_creature`; by default the config's
        output runs and its input does not. ``use_all_parts`` and
        ``guard_defaults`` are those of :meth:`adopt_session`. A failed preflight cannot create
        Drive/runtime side effects."""
        return await _resume.resume_new_engine(
            cls,
            store,
            pwd=pwd,
            workspace_overrides=workspace_overrides,
            llm=llm,
            drive_config=drive_config,
            drive_registrations=drive_registrations,
            drive_store=drive_store,
            missing_images=missing_images,
            image_repair_confirmation=image_repair_confirmation,
            io=io,
            use_all_parts=use_all_parts,
            guard_defaults=guard_defaults,
        )

    async def adopt_session(
        self,
        store: "SessionStore | str",
        *,
        pwd: str | None = None,
        workspace_overrides: dict[str, str] | None = None,
        llm: Any = None,
        io: str = "none",
        missing_images: MissingImagesPolicy = "warn",
        image_repair_confirmation: str | None = None,
        graph_id: str | None = None,
        closed_members: Collection[str] = (),
        use_all_parts: bool = False,
        known_parts: Collection[str] = (),
        guard_defaults: Mapping[str, Any] | None = None,
    ) -> str:
        """Adopt a saved session; ``io`` is the one of :meth:`add_creature`.

        One that runs here already stays as it is, and its graph id is the answer.
        ``graph_id`` is the id the graph gets unless another live graph has it.
        ``closed_members`` are creatures that may not resume in their saved folder.

        Of a session that this KT did not run, its creatures go without what only the
        file names: programs, code, addresses, folders. Its plugins that check calls
        stand as for a new creature, which ``guard_defaults`` says by plugin: options,
        and whether it is ``enabled``. ``use_all_parts`` uses all of the file, from then
        on; ``known_parts`` are fingerprints that another machine vouches for.
        """
        kwargs = {
            "pwd": pwd,
            "llm": llm,
            "missing_images": missing_images,
            "image_repair_confirmation": image_repair_confirmation,
        }
        if io != "none":
            kwargs["io"] = io
        if workspace_overrides is not None:
            kwargs["workspace_overrides"] = workspace_overrides
        if graph_id is not None:
            kwargs["graph_id"] = graph_id
        if closed_members:
            kwargs["closed_members"] = closed_members
        if use_all_parts:
            kwargs["use_all_parts"] = True
        if known_parts:
            kwargs["known_parts"] = known_parts
        if guard_defaults:
            kwargs["guard_defaults"] = guard_defaults
        with under(self.limits_for_new()):
            graph_id = await self.arrivals.run(
                _resume.resume_into_engine(self, store, **kwargs)
            )
        if io != "hosted":
            members = self.get_graph(graph_id).creature_ids
            tell_left_out(self.get_creature(one) for one in sorted(members))
        return graph_id

    @classmethod
    async def with_creature(
        cls,
        config: "CreatureBuildInput | Creature",
        *,
        pwd: str | None = None,
        works_at: str | None = None,
        drive_config: Any = None,
        drive_registrations: "tuple[Any, ...] | list[Any] | None" = None,
        drive_store: Any = None,
        io: str | None = None,
    ) -> "tuple[Terrarium, Creature]":
        """Construct a Terrarium and add a single creature in one call; Drive
        args go to the constructor, ``io`` to :meth:`add_creature`. Returns
        ``(terrarium, creature)``::

            t, alice = await Terrarium.with_creature("alice.yaml")
        """
        engine = cls(
            pwd=pwd,
            drive_config=drive_config,
            drive_registrations=drive_registrations,
            drive_store=drive_store,
        )
        creature = await engine.add_creature(config, io=io, works_at=works_at)
        return engine, creature

    # ------------------------------------------------------------------
    # async context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "Terrarium":
        self._running = True
        self._shutting_down = False
        self._runtime_prompt.attach()
        if self._drive_runtime is not None:
            await self._drive_runtime.start()
        return self

    async def __aexit__(self, *exc) -> None:
        self._runtime_prompt.detach()
        await self.shutdown()

    # ------------------------------------------------------------------
    # Drive runtime (optional; None when the engine is Drive-disabled)
    # ------------------------------------------------------------------

    @property
    def drives(self):
        """The engine's :class:`DriveRuntime`, or ``None`` when Drive-disabled.

        The façade over the DriveManager (create / list / update / assign /
        transition Drives, reconcile, reconfigure).  ``None`` means the engine
        was constructed without ``drive_config`` — no manager exists.
        """
        return self._drive_runtime

    @property
    def session_dir(self) -> str | None:
        """Where new sessions are saved by themselves, or None."""
        return self._session_dir

    @property
    def data_dir(self) -> str | None:
        """The folder of the account this engine runs for, or None."""
        return self._data_dir

    @property
    def host_resources(self) -> bool:
        """Whether creatures here may use host-wide resources.

        An opaque flag set by whoever builds the engine; creature code reads
        it through :func:`kohakuterrarium.terrarium.host_resources_allowed`.
        """
        return self._host_resources

    def set_host_resources(self, allowed: bool) -> None:
        """Change the host-resources flag for every creature in this engine."""
        self._host_resources = bool(allowed)

    @property
    def limits(self) -> Limits | None:
        """What no creature of this engine may do; ``None`` without limits."""
        return self._limits

    def set_limits(self, limits: Limits | None) -> None:
        """Change the limits: folders for creatures that run too, the rest for new ones."""
        if self._limits is not None and limits is not None:
            self._limits.follow(limits)
            return
        if self._limits is not None:
            self._limits.forget()
        self._limits = limits

    def limits_for_new(self, parent_id: str | None = None) -> Limits | None:
        """The limits of a creature about to be built: the engine's, the caller's or its parent's."""
        parent = self._creatures.get(parent_id) if parent_id else None
        return self._limits or current_limits() or limits_of(parent)

    def reconfigure_drives(self, drive_registrations) -> str:
        """Apply a Drive registry change; returns ``applied_live`` /
        ``restart_required`` / ``rejected``. Raises when the
        engine has no Drive runtime."""
        if self._drive_runtime is None:
            raise RuntimeError("this terrarium has no Drive runtime to reconfigure")
        return self._drive_runtime.reconfigure(drive_registrations)

    # creature CRUD

    async def add_creature(
        self,
        config: CreatureBuildInput | Creature,
        *,
        graph: GraphRef | None = None,
        creature_id: str | None = None,
        llm: Any = None,
        pwd: str | None = None,
        works_at: str | None = None,
        package_tools_here: bool | None = None,
        start: bool = True,
        is_privileged: bool | None = None,
        parent_creature_id: str | None = None,
        spawn_limit: int | None = None,
        io: str | None = None,
        strict: bool = True,
        session: bool | str | Path | SessionStore | None = None,
        name: str | None = None,
        tools: list[Any] | None = None,
        plugins: list[Any] | None = None,
        fallback_llm: str | None = None,
        _identity_reserved: bool = False,
        _generation: int | None = None,
        _creator: Place | None = None,
        _admit: Callable[[], None] | None = None,
        _look: str = "",
        settings: "_engine_creature_add.CreatureSettings | None" = None,
    ) -> Creature:
        """Build and insert one creature into the engine.

        ``is_privileged=None`` makes a creature privileged unless another one
        spawns it (``parent_creature_id``); ``spawn_limit`` lowers how many
        creatures may live below a spawned one. ``fallback_llm`` selects the
        model when neither ``llm`` nor the config does. ``io`` is described at
        :func:`build_creature`. ``settings`` (see ``creature.settling``) are given to
        it before it starts; without ``start`` by :meth:`settle`. ``works_at`` names
        another place its tools work at (``hypha/place.py``), empty for this computer.
        """
        limits = self.limits_for_new(parent_creature_id)
        if limits is not None and isinstance(config, Creature):
            if getattr(config.agent, "limits", limits) is None:
                raise ValueError("a creature built without limits cannot join here")
        settles = start and settings is not None

        async def add() -> Creature:
            added = await _engine_creature_add.add_creature(
                self,
                config,
                graph=graph,
                creature_id=creature_id,
                llm=llm,
                fallback_llm=fallback_llm,
                pwd=pwd,
                works_at=works_at,
                package_tools_here=package_tools_here,
                start=start and not settles,
                is_privileged=is_privileged,
                parent_creature_id=parent_creature_id,
                spawn_limit=spawn_limit,
                generation=_generation,
                creator=_creator,
                io=io,
                strict=strict,
                session=session,
                name=name,
                tools=tools,
                plugins=plugins,
                identity_reserved=_identity_reserved,
                admit=_admit,
                look=_look,
                settings=settings,
                builder=build_creature,
                sync_tools=sync_group_tools,
            )
            if settles:
                try:
                    await self.settle(added)
                    await self.start(added)
                except BaseException:
                    await finish_owned(self._take_back(added))
                    raise
            return added

        with under(limits):
            return await self.arrivals.run(add())

    async def _take_back(self, creature: Creature) -> None:
        """Undo the add of ``creature``, unless it was removed meanwhile."""
        if creature.creature_id in self:
            await self.remove_creature(creature, split=False)

    async def bud(
        self, creature: CreatureRef, asked: BudAsked | None = None, **how: Any
    ) -> Creature:
        """Make a second creature out of ``creature``, which goes on undisturbed.

        The bud has its settings and its conversation up to now, or up to the end of
        ``turn``, and is in the same graph. ``asked`` or the fields of a
        :class:`BudAsked` as keywords say how it shall be. It needs a session.
        """
        return await _bud(self, self._creature(creature), asked or BudAsked(**how))

    async def give_back(self, creature: CreatureRef) -> Creature:
        """Have a bud write its original what it learned; returns the original.

        The bud is removed after that turn.
        """
        return await _give_back(self, self._creature(creature))

    async def settle(self, creature: CreatureRef) -> None:
        """Give an added creature the settings it waits for, and record that it has them."""
        c = self._creature(creature)
        if c.unsettled is None:
            return
        await _settling.give_settings(c.agent, c.unsettled)
        c.unsettled = None
        await _checkpoint.checkpoint(self, c.graph_id)

    async def set_spawn_budget(
        self, creature: CreatureRef, **limits: int | float | str
    ) -> None:
        """Change how many creatures may live below a creature.

        Takes the fields of :class:`~kohakuterrarium.core.config.types.SpawnConfig`:
        ``limit`` for this creature, ``first`` and ``ratio`` for its whole line.
        ``"default"`` clears one.
        """
        c = self._creature(creature)
        self._spawn_limits_changed(set_budget(self, c, limits))
        await _checkpoint.checkpoint(self, c.graph_id)

    def attention_settings_changed(self) -> None:
        """Have every creature look when to read what waits for it in a channel."""
        look_again(self)

    def spawn_settings_changed(self) -> None:
        """Give every creature the spawn tool its limit allows now."""
        self._spawn_limits_changed(list(self._creatures.values()))

    def _spawn_limits_changed(self, creatures: list[Creature]) -> None:
        for creature in creatures:
            sync_group_tools(creature)
        for graph_id in {c.graph_id: None for c in creatures}:
            first = next(c for c in creatures if c.graph_id == graph_id)
            self._emit_parent_link(first, "budget")

    def _emit_parent_link(self, creature: Creature, change: str) -> None:
        self._emit(
            EngineEvent(
                kind=EventKind.PARENT_LINK_CHANGED,
                creature_id=creature.creature_id,
                graph_id=creature.graph_id,
                payload={"parent": creature.parent_creature_id, "change": change},
            )
        )

    async def remove_creature(
        self, creature: CreatureRef, *, split: bool = True, subtree: bool = False
    ) -> None:
        """Stop and remove a creature.  May split the graph it lived in.

        The creatures it spawned and its channels go to the creature that
        spawned it. ``subtree=True`` removes everything below it as well,
        deepest first. ``split=False`` keeps the remaining members in one graph;
        it is for undoing an add that just happened, so the graph returns exactly
        to how it was. What a guest leaves behind always stays in one graph.
        With the last creature of a graph its guests leave, and its session is
        paused and closed; after an undone add that is up to the caller.
        The copy of a project that a bud worked in goes with it when nothing in it would
        be lost; ``bud_copies.left_by`` tells of one that stays.
        Raises ``KeyError`` when the creature is not in the engine.
        """
        tidying: list[asyncio.Task[None]] = []
        await self._remove(creature, split, subtree, tidying)
        await self.bud_copies.settle(tidying)

    def copies_left(self, creature_ids: Iterable[str]) -> list[dict[str, str]]:
        """``name``, ``folder`` and ``branch`` of the copies of projects that stay of
        these buds, which were removed."""
        return self.bud_copies.left_by(creature_ids)

    async def _remove(
        self,
        creature: CreatureRef,
        split: bool,
        subtree: bool,
        tidying: list[asyncio.Task[None]],
    ) -> None:
        """:meth:`remove_creature`; what tidies the copies of buds goes into ``tidying``."""
        cid = self._resolve_creature_id(creature)
        c = self._creatures.get(cid)
        if c is None:
            raise KeyError(self._no_creature(cid))
        ends_session = split
        # Without its session here it was only being brought back, and may come again.
        saved = ends_session and c.graph_id in self._session_stores
        copy = self.bud_copies.of(c) if saved else None
        if is_guest(c):
            split = False
            if not c.agent.left:
                c.agent.output_router.widgets.questions.cancel_all()
        ran = c.is_running
        if c.graph_id in self._restoring_stores and not self.arrivals.brings(
            c.graph_id
        ):
            # The others go on coming back without it.
            ran = True
            with c.kept_stopped():
                await c.stop()
                await self.until_restored(c)
        if subtree:
            await c.stop(requested=False)
            while below := descendants(self.get_graph(c.graph_id), cid):
                await self._remove(below[-1], split, False, tidying)
        graph = self._topology.graphs.get(c.graph_id)
        if ends_session and graph is not None and set(graph.resident_ids) == {cid}:
            for guest in graph.creature_ids - {cid}:
                self._creatures[guest].agent.left = True
                await self._remove(guest, True, False, tidying)
        old_gid = c.graph_id
        await c.stop(requested=False)
        if self._creatures.get(cid) is not c:
            # Whoever started it has taken it back.
            return
        spent = await self.money.spent(c)
        # A creature-scoped Drive orphans-and-blocks on removal,
        # a graph-scoped one unassigns / auto-assigns among the remaining
        # graph members — never a silent semantic reassignment.
        # Drive cleanup must never block the creature removal itself: the
        # repository may already be closed (Windows closes a session-backed
        # repo's sqlite connection when its store closes; a stale registry
        # entry can survive a merge/split). Treat that as quiescence and
        # continue the topology removal below.
        if self._drive_runtime is not None:
            old_graph = self._topology.graphs.get(old_gid)
            members = (
                frozenset(old_graph.resident_ids) - {cid}
                if old_graph is not None
                else frozenset()
            )
            try:
                await self._drive_runtime.on_creature_removed(
                    cid, graph_id=old_gid, graph_member_ids=members
                )
            except DriveRepositoryClosedError as exc:
                _logger.warning(
                    "Drive cleanup skipped during creature removal "
                    "(repository closed)",
                    creature_id=cid,
                    error=str(exc),
                )
        async with topology_change(
            self,
            [c.graph_id],
            lambda state: _topo.remove_creature(state, cid, split=split),
        ):
            if self._creatures.get(cid) is not c:
                return
            old_gid = c.graph_id
            self.left_running.moved(cid, old_gid)
            graph = self._topology.graphs[old_gid]
            orphans = children_of(graph, cid)
            heir = graph.parent_links.get(cid) or parent_elsewhere(self, c)
            delta = _topo.remove_creature(self._topology, cid, split=split, heir=heir)
            self._creatures.pop(cid, None)
            if (
                old_env := self._environments.get(old_gid)
            ) is not None and c.agent.session is not None:
                old_env.remove_session(c.agent.session.key, c.agent.session)
            for child in map(self._creatures.get, orphans):
                child.parent_creature_id = heir
            self.money.left(c, heir, spent)
            if is_guest(c) and not c.agent.left:
                self._dismissed_guests.add(cid)
                store = self._session_stores.get(old_gid)
                if store is not None and not getattr(store, "_closed", False):
                    store.submit(store.forget_guest, cid)
            resolver = _wiring.install_output_wiring_resolver(self)
            # Drop the environment + the graph's Drive manager if the graph went
            # away entirely (a split re-homes the manager instead).
            if old_gid not in self._topology.graphs:
                self._environments.pop(old_gid, None)
                if ends_session:
                    await _autosession.pause_emptied_session(
                        self, old_gid, record_key(c) if ran else None
                    )
                await _checkpoint.checkpoint(self, old_gid)
                _checkpoint.discard(self, old_gid)
                if self._drive_runtime is not None:
                    self._drive_runtime.registry.drop_graph(old_gid)
            self._emit(
                EngineEvent(
                    kind=EventKind.CREATURE_STOPPED,
                    creature_id=cid,
                    graph_id=old_gid,
                )
            )
            # Removing a creature can split the graph (when it was the only
            # bridge between two clusters). Run the shared bookkeeping so
            # new envs are allocated, surviving creatures are repointed at
            # their new graph_id, and session stores are coordinated.
            # ``apply_split_bookkeeping`` is a no-op for non-split deltas.
            _lifecycle.apply_split_bookkeeping(self, delta)
            for child in map(self._creatures.get, orphans):
                self._emit_parent_link(child, "handed_over")
        await resolver.rests()
        if c.is_running:
            # Input woke it while its session was being copied.
            await c.stop(requested=False)
        await _checkpoint.checkpoint_many(self, delta.new_graph_ids)
        if is_guest(c):
            c.agent.announce()
            left = self._topology.graphs.get(old_gid)
            if left is not None and len(_topo.find_components(left)) > 1:
                await self.enroll_members(old_gid)
        await self._drain_drive_topology()
        if ends_session:
            await _autosession.close_emptied_session(self, old_gid)
        if copy is not None:
            tidying.append(self.bud_copies.leave(copy))

    def capture_context(self, creature: CreatureRef) -> ContextSnapshot:
        """Capture the immutable context of a creature hosted by this engine."""
        return self._creature(creature).capture_context()

    def get_creature(self, creature_id: str) -> Creature:
        """Return the creature with the given id.  Raises ``KeyError``."""
        c = self._creatures.get(creature_id)
        if c is None:
            raise KeyError(self._no_creature(creature_id))
        return c

    def _no_creature(self, creature_id: str) -> str:
        there = ", ".join([*self._creatures][:_MOST_NAMED]) or "none"
        return f"creature {creature_id!r} not in engine; creatures there: {there}"

    def list_creatures(self) -> list[Creature]:
        """All currently-hosted creatures, those of a graph in the order they joined it."""
        joined = (cid for g in self.list_graphs() for cid in g.creature_ids)
        place = {cid: at for at, cid in enumerate(joined)}
        return sorted(
            self._creatures.values(),
            key=lambda c: place.get(c.creature_id, len(place)),
        )

    def creature_info(self, agent: Any, working_dir: Path) -> CreatureInfo | None:
        """Who ``agent`` is here, and where it works; None for no creature (blocking)."""
        return _creature_info(self, agent, working_dir)

    async def sessions_known(
        self, agent: Any, session_ids: list[str]
    ) -> dict[str, SessionInfo]:
        """What became of these sessions, as the list that ``agent`` belongs to knows."""
        return await _sessions_known(self, agent, session_ids)

    async def drives_known(self, agent: Any) -> list[DriveInfo]:
        """The Drives that the creature of ``agent`` works on, oldest first."""
        return await _drives_known(self, agent)

    def pearls_of(self, name: str, context: ToolContext) -> tuple[Any, Any | None]:
        """The pearls that ``name`` made and its agent, for the creature of ``context``.

        The agent is None when ``name`` has left. A ``ValueError`` says why the caller
        may not change them.
        """
        return _pearls_of(name, context)

    # ------------------------------------------------------------------
    # pythonic accessors
    # ------------------------------------------------------------------

    def __getitem__(self, creature_id: str) -> Creature:
        return self.get_creature(creature_id)

    def __contains__(self, creature_id: str) -> bool:
        return creature_id in self._creatures

    def __iter__(self) -> Iterator[Creature]:
        return iter(self.list_creatures())

    def __len__(self) -> int:
        return len(self._creatures)

    # ------------------------------------------------------------------
    # channel CRUD
    # ------------------------------------------------------------------

    async def add_channel(
        self,
        graph: GraphRef,
        name: str,
        description: str = "",
        *,
        direct: bool = False,
        creator: str | None = None,
        closed: bool | None = None,
        attention: "dict[str, Any] | str | None" = None,
    ) -> ChannelInfo:
        """Declare a channel inside a graph.

        ``creator`` is the id of the creature it belongs to. A closed channel
        gets new members only from its creator's line, privileged creatures and
        the user; ``None`` closes a direct channel only. ``attention`` says when its
        messages are read (:mod:`kohakuterrarium.core.config.attention`).

        Channel names are graph-unique. Graph topology channels are
        always broadcast — every listener receives every send. After
        declaration the channel exists in the graph's
        :class:`Environment.shared_channels` registry but no creature
        listens to or sends on it yet — use :meth:`connect` (or set
        listen/send via topology helpers) to wire creatures up.
        """
        gid = self._resolve_graph_id(graph)
        if (
            creator is not None
            and creator not in self.get_graph(gid).creature_ids
            and not self._recipe_identities.holds(creator)
        ):
            raise KeyError(f"creature {creator!r} is not in graph {gid!r}")
        info = _topo.add_channel(
            self._topology,
            gid,
            name,
            description=description,
            direct=direct,
            creator=creator,
            closed=closed,
            attention=channel_block(attention),
        )
        env = self._environments[gid]
        _channels.register_channel_in_environment(
            env.shared_channels, info, engine=self, graph_id=gid
        )
        self._emit_channel_change(gid, info.name)
        await _checkpoint.checkpoint(self, gid)
        return info

    async def update_channel(
        self,
        graph: GraphRef,
        name: str,
        *,
        description: str | None = None,
        closed: bool | None = None,
        attention: "dict[str, Any] | str | None" = None,
    ) -> ChannelInfo:
        """Change a channel's description, close or open it, or change when its messages
        are read; None keeps one. Of ``attention`` only the fields named are changed."""
        gid = self._resolve_graph_id(graph)
        if attention is not None:
            known = self.get_graph(gid).channels.get(name)
            before = known.attention if known is not None else None
            attention = changed_block(before, attention, time.time())
        info = _topo.update_channel(
            self._topology,
            gid,
            name,
            description=description,
            closed=closed,
            attention=attention,
        )
        live = self._environments[gid].shared_channels.get(name)
        if live is not None:
            live.description = info.description
        if attention is not None:
            await self._look_again(gid)
        self._emit_channel_change(gid, name)
        await _checkpoint.checkpoint(self, gid)
        return info

    async def _look_again(self, gid: str) -> None:
        """Follow a new rule of a channel. A creature that now waits for another turn
        to read may be the one whose word somebody waited for."""
        look_again(self, gid)
        await _wiring.install_output_wiring_resolver(self).rests()

    async def take_attention(
        self, graph: GraphRef, channels: dict[str, dict[str, Any]]
    ) -> None:
        """Take over when channels are read, where another machine of the team said it
        after this one; channels that are not here are passed over."""
        gid, changed = self._resolve_graph_id(graph), []
        known = self.get_graph(gid).channels
        for name in known.keys() & channels.keys():
            said = known[name].attention
            if (block := newer_block(said, channel_block(channels[name]))) != said:
                _topo.update_channel(self._topology, gid, name, attention=block)
                changed.append(name)
        if not changed:
            return
        await self._look_again(gid)
        for name in changed:
            self._emit_channel_change(gid, name)
        await _checkpoint.checkpoint(self, gid)

    def _emit_channel_change(self, gid: str, name: str) -> None:
        """Tell that a channel is new or was changed, with nobody wired anew."""
        self._emit(
            EngineEvent(
                kind=EventKind.TOPOLOGY_CHANGED,
                graph_id=gid,
                channel=name,
                payload={
                    "kind": "nothing",
                    "old_graph_ids": [gid],
                    "new_graph_ids": [gid],
                    "affected": [],
                },
            )
        )

    async def rename_channel(
        self, graph: GraphRef, old: str, new: str, *, team: Collection[str] = ()
    ) -> str:
        """Rename a local channel while retaining its live delivery queues.

        ``team`` are the graphs, on any machine, that rename it too; without them a
        channel shared with other machines is refused.
        """
        gid = self._resolve_graph_id(graph)
        name = rename_live_channel(self, gid, old, new, shared=bool(team))
        broadcast = getattr(self, "_broadcast_adapter", None)
        if team and broadcast is not None:
            broadcast.rename({gid, *team}, old, name)
        await _checkpoint.checkpoint(self, gid)
        return name

    def environment(self, graph: GraphRef):
        """Public handle for a graph's live :class:`Environment`.

        Raises ``KeyError`` for an unknown graph.  The previous way to
        reach a channel programmatically was ``engine._environments``
        — a private dict that every example and e2e test poked anyway.
        """
        gid = self._resolve_graph_id(graph)
        return self._environments[gid]

    def channel(self, graph: GraphRef, name: str):
        """Live channel handle (send / history) or ``None``.

        The returned object is the broadcast channel itself — scripts
        can ``await ch.send(ChannelMessage(...))`` to seed a graph or
        read ``ch.history`` to observe traffic.
        """
        return self.environment(graph).shared_channels.get(name)

    async def remove_channel(self, graph: GraphRef, name: str) -> TopologyDelta:
        """Remove a channel from a graph.

        Tears down listen triggers, drops the channel from the live
        registry and topology, and may split the graph if the channel
        was the only connectivity bridge between two components. Body
        in ``terrarium.channels.remove_channel_from_graph``.
        """
        gid = self._resolve_graph_id(graph)
        delta = await _lifecycle.remove_channel_from_graph(self, gid, name)
        # remove_channel may auto-split; snapshot every store-attached
        # graph so each one reflects its post-removal topology.
        await _checkpoint.checkpoint_many(self, delta.new_graph_ids)
        await self._drain_drive_topology()
        return delta

    async def connect(
        self,
        sender: CreatureRef,
        receiver: CreatureRef,
        *,
        channel: str | None = None,
        into: CreatureRef | None = None,
    ) -> "ConnectionResult":
        """Wire a sender → receiver link via a channel.

        When the two creatures live in different graphs, the graphs
        merge — environments union, channels are pooled, and any
        attached session stores are merged into a single store on the
        surviving graph.  ``into`` is a creature of the graph that the
        other one joins, whose name the session keeps unless a person
        named only the other.

        Body lives in ``terrarium.channels.connect_creatures``.
        """
        endpoints = _identity.resolve_and_guard_connect(self, sender, receiver)
        result = await _channels.connect_creatures(
            self, *endpoints, channel=channel, into=into
        )
        await _checkpoint.checkpoint(self, result.graph_id)
        await self._drain_drive_topology()
        return result

    async def join_channel_graph(
        self, creature: CreatureRef, graph_id: str, channel: str
    ) -> str:
        """Make the graph of a creature part of that of a channel; the graph's id."""
        graph = self.get_graph(graph_id)
        if channel not in graph.channels:
            raise KeyError(f"channel {channel!r} not in session {graph_id!r}")
        member = next(iter(graph.creature_ids))
        return await _channels.ensure_same_graph(self, member, creature, into=graph_id)

    async def disconnect(
        self,
        sender: CreatureRef,
        receiver: CreatureRef,
        *,
        channel: str | None = None,
        heard_elsewhere: Collection[str] = (),
    ) -> "DisconnectionResult":
        """Drop a sender → receiver link.  May split a graph.

        When ``channel`` is None, every sender→receiver edge is
        unwired.  Others who listen go on hearing the sender; those on
        other machines listen to ``heard_elsewhere``.  Body lives in
        ``terrarium.channel_lifecycle.disconnect_creatures``.
        """
        result = await _lifecycle.disconnect_creatures(
            self, sender, receiver, channel=channel, heard_elsewhere=heard_elsewhere
        )
        graph_ids = (
            graph.graph_id
            for graph in self.list_graphs()
            if graph.graph_id in self._session_stores
        )
        await _checkpoint.checkpoint_many(self, graph_ids)
        await self._drain_drive_topology()
        return result

    # ------------------------------------------------------------------
    # output wiring
    # ------------------------------------------------------------------

    async def wire_output(self, creature: CreatureRef, target) -> str:
        """Add a runtime ``config.output_wiring`` edge; return its id."""
        c = self._creature(creature)
        edge_id = _wiring.add_output_edge(c.agent, target)
        self._emit(
            EngineEvent(
                kind=EventKind.OUTPUT_WIRE_ADDED,
                creature_id=c.creature_id,
                graph_id=c.graph_id,
                payload={"edge_id": edge_id},
            )
        )
        await _checkpoint.checkpoint(self, c.graph_id)
        return edge_id

    async def unwire_output(self, creature: CreatureRef, edge_id: str) -> bool:
        """Remove a runtime ``config.output_wiring`` edge by id."""
        c = self._creature(creature)
        removed = _wiring.remove_output_edge(c.agent, edge_id)
        if removed:
            self._emit(
                EngineEvent(
                    kind=EventKind.OUTPUT_WIRE_REMOVED,
                    creature_id=c.creature_id,
                    graph_id=c.graph_id,
                    payload={"edge_id": edge_id},
                )
            )
            await _checkpoint.checkpoint(self, c.graph_id)
        return removed

    def list_output_wiring(self, creature: CreatureRef) -> list[dict]:
        """List output-wiring edges on a creature."""
        c = self._creature(creature)
        return _wiring.list_output_edges(c.agent)

    async def wire_output_sink(self, creature: CreatureRef, sink) -> str:
        """Attach a secondary output sink to a creature."""
        c = self._creature(creature)
        return _wiring.add_secondary_sink(c.agent, sink)

    async def unwire_output_sink(self, creature: CreatureRef, sink_id: str) -> bool:
        """Remove a secondary output sink."""
        c = self._creature(creature)
        return _wiring.remove_secondary_sink(c.agent, sink_id)

    # ------------------------------------------------------------------
    # root assignment — graph-level helper
    # ------------------------------------------------------------------

    async def assign_root(
        self,
        creature: CreatureRef,
        *,
        report_channel: str = "report_to_root",
    ) -> RootAssignment:
        """Designate ``creature`` as the privileged root of its graph.

        Group-scoped helper — operates only on the creature's current
        graph. Side effects:

        - Declares ``report_channel`` if missing.
        - Wires the root as listener on every channel in the graph.
        - Wires every other creature as sender on ``report_channel``.
        - Sets ``creature.is_privileged = True`` (elevate-only — already
          privileged creatures stay privileged).
        - Force-registers the ``group_*`` tools on the root agent.

        Body lives in :func:`terrarium.root.assign_root_to`.
        """
        result = await _root.assign_root_to(
            self, creature, report_channel=report_channel
        )
        await _checkpoint.checkpoint(self, result.graph_id)
        return result

    # ------------------------------------------------------------------
    # graphs
    # ------------------------------------------------------------------

    def get_graph(self, graph_id: str) -> GraphTopology:
        """Return the :class:`GraphTopology` for ``graph_id``."""
        g = self._topology.graphs.get(graph_id)
        if g is None:
            raise KeyError(f"graph {graph_id!r} does not exist")
        return g

    def _create_restore_graph(self, graph_id: str) -> GraphTopology:
        """Create an empty graph with a session-persisted identifier."""
        graph = _topo.create_graph(self._topology, graph_id)
        self.arrivals.reached(graph_id)
        self._environments[graph_id] = Environment(env_id=f"env_{graph_id}")
        return graph

    def successor_of(self, graph_id: str) -> str | None:
        """The running graph that one which a merge ended is part of now."""
        return _topo.successor(self._topology.went_on, graph_id)

    def list_graphs(self) -> list[GraphTopology]:
        """All currently-active graphs."""
        return list(self._topology.graphs.values())

    async def enroll_members(self, graph: GraphRef) -> str:
        """Record every current member of ``graph`` as one session member group.

        Group members stay in one graph until removed, even with no shared
        channel. Persists the graph and returns the group key.
        """
        gid = self._resolve_graph_id(graph)
        key = _topo.enroll_members(self._topology, gid)
        await _checkpoint.checkpoint(self, gid)
        return key

    # ------------------------------------------------------------------
    # recipe
    # ------------------------------------------------------------------

    async def apply_recipe(
        self,
        recipe,
        *,
        graph: GraphRef | None = None,
        pwd: str | None = None,
        works_at: str | None = None,
        package_tools_here: bool | None = None,
        llm: Any = None,
        strict: bool = True,
        start: bool = True,
        session: "bool | str | Path | SessionStore | None" = None,
        session_name: str = "",
        creature_builder=None,
        created_ids: list[str] | None = None,
        io: str = "config",
        on_applied: Callable[[GraphTopology], Awaitable[None]] | None = None,
        settings: "_engine_creature_add.CreatureSettings | None" = None,
    ) -> GraphTopology:
        """Apply a terrarium recipe into this engine.

        ``session`` follows ``add_creature`` and creates one graph store, which is
        called ``session_name`` from its first record on.
        ``works_at`` and ``package_tools_here`` are for the members that say no place of
        their own.
        ``created_ids`` collects only creatures added by this call.
        ``on_applied`` runs after the members are in place and before the
        checkpoint; if it raises, the whole application rolls back.
        ``settings`` are for each creature, which :meth:`settle` gives it: with them
        the recipe does not start any.
        """
        if works_at is not None or package_tools_here is not None:
            recipe = _recipe.team_at(recipe, works_at, package_tools_here)
        return await self.arrivals.run(
            self._apply_recipe(
                recipe,
                graph=graph,
                pwd=pwd,
                llm=llm,
                strict=strict,
                start=start,
                session=session,
                session_name=session_name,
                creature_builder=creature_builder,
                created_ids=created_ids,
                io=io,
                on_applied=on_applied,
                settings=settings,
            )
        )

    async def _apply_recipe(
        self,
        recipe: Any,
        *,
        graph: GraphRef | None,
        pwd: str | None,
        llm: Any,
        strict: bool,
        start: bool,
        session: "bool | str | Path | SessionStore | None",
        session_name: str,
        creature_builder: Any,
        created_ids: list[str] | None,
        io: str,
        on_applied: Callable[[GraphTopology], Awaitable[None]] | None,
        settings: "_engine_creature_add.CreatureSettings | None",
    ) -> GraphTopology:
        kwargs = {
            "graph": graph,
            "pwd": pwd if pwd is not None else self._pwd,
            "strict": strict,
            "start": start and settings is None,
            "creature_builder": creature_builder,
            "created_ids": created_ids,
        }
        if llm is not None:
            kwargs["llm"] = llm
        if io != "config":
            kwargs["io"] = io
        transaction = _recipe_transaction.RecipeApplyTransaction(self)
        kwargs["transaction"] = transaction
        topo = None
        minted = None

        async def open_session(graph: GraphTopology) -> None:
            nonlocal minted
            minted = await _autosession.mint_for_recipe(
                self,
                graph.graph_id,
                recipe=recipe,
                session=session,
                name=session_name,
            )

        kwargs["before_start"] = open_session
        try:
            with (
                _checkpoint.suppress(self, getattr(graph, "graph_id", graph)),
                under(self.limits_for_new()),
            ):
                topo = await _recipe.apply_recipe(self, recipe, **kwargs)
                if topo is not None:
                    for cid in transaction.created_creature_ids if settings else ():
                        _engine_creature_add.expect_settings(
                            self._creatures[cid], settings
                        )
                    previous_store = self._session_stores.get(topo.graph_id)
                    if (
                        previous_store is not None
                        and session is not False
                        and not _autosession.recipe_session_reuses_store(
                            previous_store, session
                        )
                    ):
                        transaction.stage_session_replacement(topo.graph_id)
                    minted, opened = None, minted
                    await _autosession.attach_for_recipe(
                        self, topo.graph_id, session=session, minted=opened
                    )
                    if on_applied is not None:
                        await on_applied(topo)
            if topo is not None:
                await _checkpoint.checkpoint(self, topo.graph_id)
        except BaseException:
            if minted is not None:
                await minted.discard()
            await _recipe_transaction.rollback_shielded(transaction)
            raise
        await transaction.commit()
        return topo

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------

    async def start(self, creature: CreatureRef) -> None:
        """Start a (previously-added) creature whose lifecycle was
        deferred via ``add_creature(..., start=False)``."""
        c = self._creature(creature)
        was_running = c.is_running
        await c.start()
        if c.stop_requested and not c.is_running:
            # It was stopped while it started.
            return
        if not was_running:
            self._emit(
                EngineEvent(
                    kind=EventKind.CREATURE_STARTED,
                    creature_id=c.creature_id,
                    graph_id=c.graph_id,
                )
            )
        # Re-arm Drive reconciliation behind the restoration barrier.
        if self._drive_runtime is not None:
            self._drive_runtime.schedule_reconcile(c)

    async def start_all(self, creatures: Iterable[Creature]) -> None:
        """Start creatures one after another; one that is removed meanwhile is left out.

        Raises :class:`EndedMeanwhileError` when none of them is there any more.
        """
        wanted = list(creatures)
        for creature in wanted:
            if creature.creature_id not in self:
                continue
            try:
                await self.start(creature)
            except EndedMeanwhileError:
                # Who stops it takes it away in this moment.
                continue
        if wanted and all(one.creature_id not in self for one in wanted):
            raise EndedMeanwhileError("stopped")

    async def wake(self, creature: CreatureRef) -> bool:
        """Start ``creature`` unless it is running; True when it was started.

        User input addressed to a stopped (not removed) creature goes through
        this, so the message reactivates the creature instead of being refused.
        Once the engine is shutting down nothing is started.
        """
        c = self._creature(creature)
        await self.until_restored(c)
        if c.is_running or self._shutting_down:
            return False
        await self.start(c)
        if c.stop_requested and not c.is_running:
            raise EndedMeanwhileError("stopped", f"Creature {c.name!r}")
        return True

    async def until_restored(self, creature: CreatureRef) -> None:
        """Return once the session of ``creature`` is not being resumed.

        Raises :class:`KeyError` when that failed, which took the creature away.
        """
        c = creature if isinstance(creature, Creature) else self._creature(creature)
        if c.graph_id in self._restoring_stores:
            await self._restoring_stores.until_over(c.graph_id)
            self.get_creature(c.creature_id)

    async def wake_for_rerun(self, creature: CreatureRef) -> None:
        """Start a stopped ``creature`` so its history can be edited and run again.

        Returns once its startup turn is over, which would refuse the edit;
        raises when it is stopped again before that. A creature whose history
        belongs to an external harness is left stopped.
        """
        c = self._creature(creature)
        if supports_history_edit(c.agent) and await self.wake(c):
            await c.wait_restoration_ready()
            if c.stop_requested:
                raise HistoryMutationConflictError(
                    "The agent stopped before the rerun could start",
                    code="not_running",
                )

    async def stop(self, creature: CreatureRef) -> None:
        """Stop a running creature without removing it from the graph."""
        c = self._creature(creature)
        await c.stop()
        await _wiring.install_output_wiring_resolver(self).rests()
        if self._drive_runtime is not None:
            await self._drive_runtime.on_creature_stopped(c.creature_id)

    async def stop_graph(self, graph: GraphRef) -> None:
        """Stop every creature in a graph (without removing them)."""
        gid = self._resolve_graph_id(graph)
        g = self._topology.graphs.get(gid)
        if g is None:
            return
        for cid in list(g.creature_ids):
            c = self._creatures.get(cid)
            if c is not None:
                await c.stop()
                if self._drive_runtime is not None:
                    await self._drive_runtime.on_creature_stopped(cid)

    async def shutdown(self) -> None:
        """Stop every creature in every graph.  Safe to call repeatedly.

        Called automatically by ``__aexit__``.
        """
        if self._node_jobs is not None:
            await self._node_jobs.cancel_all()
        if not self._creatures and not self._running:
            return
        self._shutting_down = True
        self.money.close()
        _elsewhere.stop_asking(self)
        # The stop loop can be cancelled mid-await; run store closure +
        # subscriber teardown in ``finally`` so a leaked writer lock (which
        # blocks any later adopt of the same file) can't outlive shutdown.
        try:
            # Run records keep what was running at shutdown, not the teardown below.
            for store in list(self._session_stores.values()):
                _run_state.mark_shutdown(store)
            # Stop claiming new Drive deliveries + drain settlements BEFORE
            # creatures stop and owned stores close.
            if self._drive_runtime is not None:
                try:
                    await self._drive_runtime.stop()
                except Exception as e:  # pragma: no cover - defensive
                    _logger.warning("drive runtime stop failed", error=str(e))
            for c in list(self._creatures.values()):
                if c.is_running:
                    try:
                        await c.stop(requested=False)
                    except Exception as e:  # pragma: no cover - defensive
                        _shutdown_log_warning(c.creature_id, str(e))
        finally:
            for graph_id in sorted(self._session_stores):
                try:
                    if self._workspace_move_stop_hook is not None:
                        await self._workspace_move_stop_hook(self, graph_id)
                except Exception:
                    _logger.warning(
                        "workspace move settlement failed",
                        graph_id=graph_id,
                        exc_info=True,
                    )
                try:
                    await _checkpoint.checkpoint(self, graph_id)
                except Exception as e:
                    _logger.warning(
                        "final graph manifest checkpoint failed",
                        graph_id=graph_id,
                        error=str(e),
                    )
            # Close every attached store — without this, files stay
            # status="running" forever (the HW4 case: 61 stuck files).
            try:
                await finish_owned(_autosession.close_attached_stores(self))
            finally:
                # Terminate live subscribers — ``async for ev in t.subscribe()``
                # used to hang forever after shutdown.
                for sub in list(self._subscribers):
                    try:
                        sub.queue.put_nowait(None)
                    except Exception:  # pragma: no cover - defensive
                        pass
                self._running = False

    # ------------------------------------------------------------------
    # observability
    # ------------------------------------------------------------------

    def subscribe(
        self, filter: EventFilter | None = None
    ) -> AsyncIterator[EngineEvent]:
        """Async-iterate engine events matching ``filter``.

        The subscriber registers IMMEDIATELY at this call (not on the
        first ``await``) — events emitted between ``subscribe()`` and
        the start of iteration are buffered, so the
        subscribe-then-trigger pattern can't lose its first event.
        Cancelling / breaking out of the iterator de-registers the
        subscriber automatically; ``shutdown()`` terminates it.

        Example::

            async with Terrarium() as t:
                async for ev in t.subscribe():
                    print(ev.kind, ev.creature_id)
        """
        sub = _observability.Subscriber(filter=filter)
        self._subscribers.append(sub)
        return _observability.subscription_iter(self, sub)

    def status(self, creature: CreatureRef | None = None) -> dict:
        """Status dict for one creature, or a roll-up if ``None``.

        The single-creature shape mirrors :meth:`Creature.get_status` —
        the same shape every API / WS endpoint reads. The roll-up
        shape (no argument) lists every creature plus graph membership.
        """
        return _observability.status(self, creature)

    # ------------------------------------------------------------------
    # session attach
    # ------------------------------------------------------------------

    async def attach_session(
        self, graph: GraphRef, store: "SessionStore | str | Path"
    ) -> None:
        """Attach a :class:`SessionStore` to a graph.

        ``store`` may also be a path — mint-mode: the engine creates the
        store there with validated meta (and closes it on shutdown).
        See ``terrarium.session_coord`` for merge/split details.
        """
        gid = self._resolve_graph_id(graph)
        previous = self._session_stores.get(gid)
        minted = None
        if isinstance(store, (str, Path)):
            if (
                previous is not None
                and not getattr(previous, "_closed", False)
                and _autosession.recipe_session_reuses_store(previous, store)
            ):
                store = previous
            else:
                # Prepare the candidate before disturbing the live writer.
                names = [
                    record_key(c) for c in self._creatures.values() if c.graph_id == gid
                ]
                present = gid in self._topology.graphs
                minted = await _autosession.open_minted(
                    coerce_fs_path(store),
                    _autosession.mint_store,
                    self,
                    gid,
                    path=store,
                    agents=names,
                )
                store = minted.store
                previous = self._session_stores.get(gid)
                if present and gid not in self._topology.graphs:
                    await minted.discard()
                    raise KeyError(f"graph {gid!r} does not exist")
        transaction = _recipe_transaction.RecipeApplyTransaction(self)
        g = self._topology.graphs.get(gid)
        if g is None:
            transaction.snapshot_existing_session(gid)
        else:
            transaction.snapshot_existing_members(gid)
        try:
            if previous is not store:
                transaction.stage_session_replacement(gid)
                if previous is not None and self._drive_runtime is not None:
                    # Claims must be released against the still-live old store.
                    await self._drive_runtime.detach_graph(gid)
            self._session_stores[gid] = store
            if minted is not None:
                self._owned_sessions.add(gid)
            if self._drive_runtime is not None:
                await self._drive_runtime.bind_graph_store(gid, store)
            if g is not None:
                env = self._environments.get(gid)
                if env is not None:
                    for channel in env.shared_channels._channels.values():
                        _channels._ensure_channel_persistence(channel, self, gid)
                for cid in g.creature_ids:
                    c = self._creatures.get(cid)
                    if c is None:
                        continue
                    if hasattr(c.agent, "attach_session_store"):
                        c.agent.attach_session_store(store)
                    elif hasattr(c.agent, "session_store"):
                        c.agent.session_store = store
                await _checkpoint.checkpoint(self, gid)
        except BaseException:
            await _recipe_transaction.rollback_shielded(transaction)
            if minted is not None:
                await minted.discard()
            raise
        else:
            await transaction.commit()
        finally:
            if previous is not store and self._drive_runtime is not None:
                for creature in self._creatures.values():
                    if creature.graph_id == gid and creature.is_running:
                        self._drive_runtime.schedule_reconcile(creature)

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    def _resolve_creature_id(self, ref: CreatureRef) -> str:
        if isinstance(ref, Creature):
            return ref.creature_id
        return ref

    def _resolve_graph_id(self, ref: GraphRef) -> str:
        if isinstance(ref, GraphTopology):
            return ref.graph_id
        return ref

    def _creature(self, ref: CreatureRef) -> Creature:
        return self.get_creature(self._resolve_creature_id(ref))

    async def checkpoint_graph(self, graph: GraphRef) -> bool:
        """Persist the current authoritative manifest for one graph."""
        return await _checkpoint.checkpoint(self, self._resolve_graph_id(graph))

    async def _drain_drive_topology(self) -> None:
        """Close the stores a merge or split replaced, then move its Drive rows."""
        await close_retired(self)
        if self._drive_runtime is not None:
            await self._drive_runtime.drain_topology()

    def _emit(self, event: EngineEvent) -> None:
        """Fan out an event to every subscriber whose filter matches."""
        if event.kind in STRUCTURE:
            _checkpoint.note_attendance(self, event.ts)
        link = getattr(self, "_broadcast_adapter", None)
        if link is not None and event.kind is not EventKind.CHANNEL_MESSAGE:
            link.listeners_changed()
        _observability.emit(self, event)


def _shutdown_log_warning(creature_id: str, error: str) -> None:
    _logger.warning(
        "creature stop failed during shutdown",
        creature_id=creature_id,
        error=error,
    )

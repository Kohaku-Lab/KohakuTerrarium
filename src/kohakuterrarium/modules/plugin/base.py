"""Plugin protocol and base class for KohakuTerrarium.

Hooks run linearly by priority; callbacks observe lifecycle events without nesting.
"""

import asyncio
import json
import re
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from kohakuterrarium.core.conversation.pinned import pin_message, unpin_message
from kohakuterrarium.core.shown_name import created_name
from kohakuterrarium.errors import PluginBlockError as PluginBlockError
from kohakuterrarium.llm.cost import add_cost, no_cost, selector_of, uncounted_for
from kohakuterrarium.llm.profiles.background import BackgroundModel
from kohakuterrarium.llm.profiles.types import ModelIdentity, model_identity_for
from kohakuterrarium.llm.room import Room, room_of
from kohakuterrarium.modules.ui_owner import UIOwnerMixin
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.plugin.creature import (
    CreatureInfo,
    DriveInfo,
    MemoryNote,
    SessionInfo,
)
from kohakuterrarium.modules.plugin.option_validation import (
    validate_plugin_options,
)
from kohakuterrarium.modules.plugin.usage import record_usage
from kohakuterrarium.session.history.conversation_log import ConversationRecord
from kohakuterrarium.session.store.records.plugin_state import (
    PLUGIN_STATE_PREFIX,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.plugin_data import plugin_data_dir
from kohakuterrarium.utils.project_key import project_key

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.core.config.types import AgentConfig
    from kohakuterrarium.modules.subagent.config import SubAgentConfig
    from kohakuterrarium.core.compact.manager import CompactManager
    from kohakuterrarium.core.controller.controller import Controller
    from kohakuterrarium.core.registry import Registry
    from kohakuterrarium.core.scratchpad import Scratchpad
    from kohakuterrarium.modules.subagent.manager import SubAgentManager
    from kohakuterrarium.modules.tool.base import BaseTool
    from kohakuterrarium.session.search.index import HistoryIndex
    from kohakuterrarium.session.store import SessionStore


logger = get_logger(__name__)


class PluginLockedError(ValueError):
    """A runtime request tried to disable or reconfigure a locked plugin."""


@dataclass(frozen=True)
class ToolVisibility:
    """Per-request tool catalog restriction contributed by a plugin.

    ``None`` means the category stays unrestricted; an empty ``frozenset``
    hides every member of that category from the current request.
    ``hidden_tools`` hides the named tools and nothing else.
    """

    allowed_tools: frozenset[str] | None = None
    allowed_subagents: frozenset[str] | None = None
    hidden_tools: frozenset[str] = frozenset()

    def is_unrestricted(self) -> bool:
        """Return True when neither tool nor sub-agent names are restricted."""
        return (
            self.allowed_tools is None
            and self.allowed_subagents is None
            and not self.hidden_tools
        )

    def allows_tool(self, name: str) -> bool:
        """Whether the tool ``name`` stays visible under this restriction."""
        if name in self.hidden_tools:
            return False
        return self.allowed_tools is None or name in self.allowed_tools


# environment key of the session state of plugins while nothing is saved
_SHARED_STATE = "plugin_session_state"


class PluginContext:
    """Expose host runtime state and safe helper operations to a loaded plugin.

    ``agent_name`` is the name the creature was created with. ``working_dir``, ``model``
    and ``session_id`` are those it has now.
    """

    def __init__(
        self,
        agent_name: str = "",
        working_dir: Path | None = None,
        session_id: str = "",
        model: str = "",
        _host_agent: Any = None,
        _plugin_name: str = "",
        _spawn_child_agent_helper: Callable[..., Any] | None = None,
    ) -> None:
        self.agent_name = agent_name
        self._working_dir = working_dir if working_dir is not None else Path.cwd()
        self._session_id = session_id
        self._model = model
        self._host_agent = _host_agent
        self._plugin_name = _plugin_name
        # A running agent brings its own, so that every context of it has one.
        self._spawn_child_agent_helper = _spawn_child_agent_helper or getattr(
            _host_agent, "spawn_for_plugin", None
        )

    def __repr__(self) -> str:
        return (
            f"PluginContext(agent_name={self.agent_name!r}, "
            f"session_id={self.session_id!r}, model={self.model!r}, "
            f"plugin={self._plugin_name!r})"
        )

    def scoped(self, plugin_name: str) -> "PluginContext":
        """This context as ``plugin_name`` has it, with the state of that plugin."""
        return PluginContext(
            agent_name=self.agent_name,
            working_dir=self._working_dir,
            session_id=self._session_id,
            model=self._model,
            _host_agent=self._host_agent,
            _plugin_name=plugin_name,
            _spawn_child_agent_helper=self._spawn_child_agent_helper,
        )

    @property
    def record_name(self) -> str:
        """The name the creature's records in its session are kept under. It differs from
        ``agent_name`` when the session had a creature of that name before."""
        host = self._host_agent
        if self.agent_name and self.agent_name == created_name(host):
            return host.config.name
        return self.agent_name

    @property
    def working_dir(self) -> Path:
        """The folder the creature works in."""
        executor = getattr(self._host_agent, "executor", None)
        now = getattr(executor, "_working_dir", None)
        return Path(now) if isinstance(now, (str, Path)) else self._working_dir

    @property
    def model(self) -> str:
        """The id of the model that the creature uses."""
        now = getattr(getattr(self._host_agent, "llm", None), "model", "")
        return now if now and isinstance(now, str) else self._model

    @property
    def session_id(self) -> str:
        """The id of the saved session, empty while nothing is saved."""
        if self._session_id or self.session_store is None:
            return self._session_id
        try:
            return str(self.session_store.session_id)
        except Exception as exc:  # noqa: BLE001 - a session that is being closed
            logger.debug("The session has no id now", error=str(exc))
            return ""

    @property
    def plugin_name(self) -> str:
        """The name of the plugin this context is of."""
        return self._plugin_name

    @property
    def host_agent(self) -> "Agent | None":
        """The Agent this plugin is attached to (``None`` pre-load)."""
        return self._host_agent

    @property
    def model_identity(self) -> ModelIdentity:
        """Read the host controller's current selection, including live switches."""
        llm = getattr(self.controller, "llm", None)
        if llm is None:
            llm = getattr(self._host_agent, "llm", None)
        if llm is None:
            return ModelIdentity(model=self.model or None)
        return model_identity_for(llm)

    @property
    def room(self) -> Room:
        """The context of the model, which tells how much a plugin may add to it."""
        llm = getattr(self.controller, "llm", None)
        return room_of(llm or getattr(self._host_agent, "llm", None))

    @property
    def session_store(self) -> "SessionStore | None":
        """SessionStore for persistent state, or ``None`` if not attached."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "session_store", None)

    @property
    def history_index(self) -> "HistoryIndex | None":
        """The search index of the session's history, when the host provides one."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "history_index", None)

    @property
    def session_memory(self) -> "HistoryIndex | None":
        """Former name of :attr:`history_index`."""
        return self.history_index

    @property
    def registry(self) -> "Registry | None":
        """Tool/sub-agent registry."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "registry", None)

    @property
    def scratchpad(self) -> "Scratchpad | None":
        """Session-scoped key/value scratchpad."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "scratchpad", None)

    @property
    def compact_manager(self) -> "CompactManager | None":
        """Auto-compact controller (may be ``None``)."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "compact_manager", None)

    @property
    def controller(self) -> "Controller | None":
        """LLM conversation loop."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "controller", None)

    @property
    def subagent_manager(self) -> "SubAgentManager | None":
        """Sub-agent lifecycle manager."""
        agent = self._host_agent
        if agent is None:
            return None
        return getattr(agent, "subagent_manager", None)

    def switch_model(self, name: str) -> str:
        """Switch the LLM model. Returns resolved model name."""
        agent = self._host_agent
        if agent is not None and hasattr(agent, "switch_model"):
            return agent.switch_model(name)
        return ""

    def add_slip(
        self,
        text: str,
        *,
        key: str | None = None,
        in_summary: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> str:
        """Give the model ``text`` with its next request, unseen by the user.

        It never starts a turn. A slip of the same ``key`` that still waits is
        replaced; ``in_summary`` lets a compaction use it; ``meta`` is kept in the
        ``slip`` event. Returns the slip's id, empty before the plugin is loaded.
        """
        if self._host_agent is None:
            return ""
        return self._host_agent.add_slip(
            text, source=self._plugin_name, key=key, in_summary=in_summary, meta=meta
        )

    def withdraw_slip(self, slip_id: str) -> bool:
        """Take back a slip that still waits; false once the model has it."""
        agent = self._host_agent
        return agent is not None and agent.withdraw_slip(slip_id)

    def inject_event(self, event: Any) -> None:
        """Queue an event: a running turn takes it at its next round, an idle
        agent wakes for it. A sub-agent reads it with its next model call."""
        if self._host_agent is not None:
            self._host_agent.post_event(event)

    async def emit(self, event: Any) -> None:
        """Emit a display-only output event through the host router."""
        agent = self._host_agent
        if agent is None:
            return
        router = getattr(agent, "output_router", None)
        if router is None:
            return
        await router.emit(event)

    async def emit_and_wait(self, event: Any, timeout_s: float | None = None) -> Any:
        """Emit an interactive output event and await its reply or timeout marker."""
        agent = self._host_agent
        if agent is None:
            raise RuntimeError("PluginContext is not attached to an agent")
        router = getattr(agent, "output_router", None)
        if router is None:
            raise RuntimeError("Agent has no output_router")
        return await router.emit_and_wait(event, timeout_s=timeout_s)

    @property
    def widgets(self) -> Any:
        """The host agent's :class:`WidgetService`, or ``None`` when unattached."""
        router = getattr(self._host_agent, "output_router", None)
        return getattr(router, "widgets", None)

    def inject_message_before_llm(self, role: str, content: str | list) -> None:
        """Put a message into the next request only, beside its newest message.

        Every ``pre_llm_call`` hook sees it. With the role ``system`` most providers
        read it as part of the system prompt, which their cache then does not know.
        """
        controller = self.controller
        if controller is None:
            return
        queue = getattr(controller, "_pending_injections", None)
        if queue is None:
            queue = []
            controller._pending_injections = queue
        queue.append({"role": role, "content": content})

    def pin_message(self, key: str, role: str, content: str | list) -> bool:
        """Pin a message right after the system prompt; compaction keeps it.

        In a conversation that is under way the model hears of the text beside its
        newest message, and it stands behind the prompt from the next build of that
        on. Replaces an existing pin with the same key. Returns False when the
        context is not bound to an agent.
        """
        agent = self._host_agent
        if agent is None:
            return False
        pin_message(agent, key, role, content)
        return True

    def unpin_message(self, key: str) -> bool:
        """Remove the pin ``key``; return whether it existed."""
        agent = self._host_agent
        return unpin_message(agent, key) if agent is not None else False

    def _state_key(self, key: str) -> str:
        if not self.agent_name:
            return f"plugin:{self._plugin_name}:{key}"
        identity = json.dumps(
            [self.record_name, self._plugin_name, key], separators=(",", ":")
        )
        return f"{PLUGIN_STATE_PREFIX}{identity}"

    @property
    def _saved_state(self) -> Any:
        """The mapping that holds plugin state, or None without a session."""
        hold = getattr(self._host_agent, "_restore_hold", None)
        if hold is not None:
            return hold
        store = self.session_store
        return None if store is None else store.state

    def get_state(self, key: str) -> Any:
        """Read creature/plugin state, falling back to an unmigrated legacy key."""
        state = self._saved_state
        if state is None:
            return None
        try:
            return state[self._state_key(key)]
        except KeyError:
            return state.get(f"plugin:{self._plugin_name}:{key}")

    def set_state(self, key: str, value: Any) -> None:
        """Write private creature/plugin state without changing legacy records."""
        self._save_state(self._state_key(key), value)

    def _save_state(self, row: str, value: Any) -> None:
        """Write one row of the saved state, if there is a session."""
        hold = getattr(self._host_agent, "_restore_hold", None)
        if hold is not None:
            hold[row] = value
        elif (store := self.session_store) is not None:
            store.state[row] = value

    @property
    def _shared_state(self) -> Any:
        """Where state of the whole session is kept; in memory without a store."""
        state = self._saved_state
        environment = getattr(self._host_agent, "environment", None)
        if state is not None or environment is None:
            return state
        held = environment.get(_SHARED_STATE)
        if held is None:
            held = {}
            environment.register(_SHARED_STATE, held)
        return held

    def get_session_state(self, key: str) -> Any:
        """Read plugin state that all creatures of the session share."""
        state = self._shared_state
        return None if state is None else state.get(f"plugin:{self._plugin_name}:{key}")

    def set_session_state(self, key: str, value: Any) -> None:
        """Write plugin state that all creatures of the session share."""
        row = f"plugin:{self._plugin_name}:{key}"
        if self._saved_state is not None:
            self._save_state(row, value)
        elif (state := self._shared_state) is not None:
            state[row] = value
        self._tell_other_machines()

    def _tell_other_machines(self) -> None:
        """Have the parts of the team on other machines ask what changed here."""
        environment = getattr(self._host_agent, "environment", None)
        host = getattr(getattr(environment, "team_notes", None), "host", None)
        if host is None:
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        host.changed()

    async def conversation(self) -> list[ConversationRecord]:
        """What happened on the creature's current branch, oldest first.

        It is read from the saved session, without any tool output; a creature
        whose session is not saved has none.
        """
        read = getattr(self._host_agent, "conversation_records", None)
        return await read() if read is not None else []

    async def memory(self) -> list[MemoryNote]:
        """The notes the creature has now, the kept and the shared ones too."""
        read = getattr(self._host_agent, "memory_notes", None)
        return await read() if read is not None else []

    async def sessions(self, session_ids: Iterable[str]) -> dict[str, SessionInfo]:
        """What became of sessions the plugin remembers, by the ids it gives.

        Ask before quoting one: what the user deleted is to be forgotten. ``unknown``
        is no deletion.
        """
        asked = dict.fromkeys(session_ids)
        ask = getattr(self._host_agent, "sessions_known", None)
        found = await ask(list(asked)) if ask is not None and asked else {}
        return {one: found.get(one) or SessionInfo(one) for one in asked}

    async def drives(self) -> list[DriveInfo]:
        """The goals and other Drives the creature works on, ended ones too."""
        read = getattr(self._host_agent, "drives_known", None)
        return await read() if read is not None else []

    @property
    def creature(self) -> CreatureInfo:
        """The creature this plugin runs in: its name, config and project."""
        describe = getattr(self._host_agent, "creature_info", None)
        if describe is not None:
            return describe()
        name, folder = self.agent_name, self.working_dir
        return CreatureInfo(name, name, project_key(folder), folder, name)

    async def cost(self) -> dict[str, float]:
        """What the creature and its sub-agents cost in this session so far, or since it
        was forked, in the shape of ``llm.cost``; in a sub-agent what this run of it cost.
        """
        read = getattr(self._host_agent, "whole_cost", None)
        return await read() if read is not None else no_cost()

    async def team_cost(self) -> dict[str, float]:
        """What the creatures it spawned cost, and those below them; nothing in a
        sub-agent."""
        total = no_cost()
        for _name, cost in await self.team_costs():
            add_cost(total, cost)
        return total

    async def team_costs(self) -> list[tuple[str, dict[str, float]]]:
        """The same by creature, each with its name; removed ones are in it."""
        team = getattr(self._host_agent, "team_money", None)
        return await team.costs() if team is not None else []

    @property
    def counted_apart(self) -> tuple[str, list[str]]:
        """The creature that this one is a bud of, empty for none, and its own buds: the
        money of neither is in :meth:`team_costs`."""
        team = getattr(self._host_agent, "team_money", None)
        return (team.bud_of(), team.buds_apart()) if team is not None else ("", [])

    @property
    def uncounted(self) -> tuple[str, str]:
        """The model of the creature and why money for it cannot be counted, see
        :func:`~kohakuterrarium.llm.cost.uncounted_for`; empty when it can."""
        llm = getattr(self._host_agent, "llm", None)
        why = uncounted_for(llm) if llm is not None else ""
        return (selector_of(llm), why) if why else ("", "")

    def tell_user(self, note: dict[str, Any]) -> None:
        """Show ``note``, of a kind in ``session.file_note``, as a line of the session."""
        manager = getattr(self._host_agent, "plugins", None)
        if manager is not None and manager.tell_note is not None:
            manager.tell_note(note, manager.get_plugin(self._plugin_name))

    def data_dir(self) -> Path:
        """A folder of the plugin's own that outlives sessions, one per account."""
        account_dir = getattr(self._host_agent, "account_dir", None)
        return plugin_data_dir(account_dir, self._plugin_name)

    def background_model(self, selector: str = "") -> BackgroundModel | None:
        """A model for the plugin's own requests.

        ``selector`` names the one the user chose, and raises when it cannot be
        used. Without it the provider of the creature gives its small model, else
        the creature's own with the least reasoning; ``None`` when there is none.
        Each call makes an instance, which the caller closes.
        """
        make = getattr(self._host_agent, "background_model", None)
        return make(selector) if make is not None else None

    def record_usage(self, role: str, usage: dict[str, int], llm: Any = None) -> None:
        """Count tokens of the plugin's own requests to ``llm`` under ``role``.

        Those of an agent of :meth:`build_agent` are counted without it.
        """
        record_usage(self._host_agent, role, usage, llm)

    async def build_agent(
        self,
        config: "AgentConfig | str | Path",
        *,
        role: str = "child",
        **how: Any,
    ) -> "Agent":
        """An agent of the plugin's own beside the creature, not started yet.

        ``how`` takes what :meth:`Agent.build` takes. What the agent is shown, calls and
        writes is recorded in the session of the creature under the plugin and ``role``,
        apart from the conversation: Debug shows it. What it uses counts for the creature
        under the name of the plugin. The caller starts and stops it.
        """
        build = getattr(self._host_agent, "build_for_plugin", None)
        if build is None:
            raise RuntimeError("An agent of its own needs a plugin of a running agent.")
        return await build(self, config, role, **how)

    def spawn_child_agent(
        self,
        config_path_or_dict: "str | dict[str, Any]",
        role: str = "child",
    ) -> "Agent":
        """Build a child agent attached to the host session under the plugin role."""
        if self._spawn_child_agent_helper is None:
            raise RuntimeError("A child agent needs a plugin of a running agent.")
        return self._spawn_child_agent_helper(self, config_path_or_dict, role)


class BasePlugin(UIOwnerMixin):
    """Provide no-op hooks, declarative gating, and runtime option handling."""

    name: str = "unnamed"
    # What its package says of it in other languages, by language.
    description_i18n: dict[str, str] = {}
    # The same of each option: its label, doc and values, by language.
    option_words: dict[str, dict[str, dict[str, Any]]] = {}
    priority: int = 50
    inherit_fork_policy: bool = False
    # Whether the user is told of every call that went on because its check failed.
    guards_calls: bool = False
    # Whether a call is refused then, and does not go on.
    refuses_unchecked: bool = False
    # Whether it starts programs or runs code; None is unknown outside KohakuTerrarium.
    runs_code: bool | None = None
    # Whether a parent's default plugins give each sub-agent an instance of its own.
    copied_to_subagents: bool = True
    # Options that the creature's own instance holds for its sub-agents too, so a copy
    # goes without them.
    kept_by_creature: frozenset[str] = frozenset()
    # The keys of its state that a bud of the creature begins without.
    not_for_buds: frozenset[str] = frozenset()
    # In a sub-agent, whether its runtime services go before those of the creature,
    # which it is given in the context.
    joins_services: bool = False
    # False while it is on only because it is on by default.
    chosen: bool = True

    # An empty applicability filter enables the plugin for every context.
    applies_to: dict[str, list[str]] = {}
    # Renderer ids whose attach or detach changes get_prompt_content.
    prompt_renderers: frozenset[str] = frozenset()
    # How lists of plugins show it: an entry of its own, not at all (``False``), or the
    # name of a group of plugins that are one entry with a switch for each.
    listed: bool | str = True
    # Its place among the switches of that entry, the lowest first.
    group_order: int = 0
    # Where the settings page has what this plugin needs: ``section`` or ``section/card``;
    # a section that a package adds is ``ext:<package>/<section>``.
    settings_at: str = ""
    # Names ``<doc_prefix>:<topic>`` that ``info`` resolves through doc_topic.
    doc_prefix: str = ""

    def __new__(cls, *args: Any, **kwargs: Any) -> "BasePlugin":
        """Make a plugin whole also when its own ``__init__`` does not call this one."""
        plugin = super().__new__(cls)
        BasePlugin.__init__(plugin)
        return plugin

    def __init__(self) -> None:
        # Compile once because applicability is evaluated for every hook.
        self._model_pattern_res: list[re.Pattern[str]] = []
        for pattern in self.applies_to.get("model_patterns", []) or []:
            try:
                self._model_pattern_res.append(re.compile(pattern))
            except re.error as exc:
                logger.warning(
                    "Plugin model_patterns regex failed to compile; skipping",
                    plugin_name=getattr(self, "name", "?"),
                    pattern=str(pattern),
                    error=str(exc),
                )
        # Runtime option mutation is validated before derived state is refreshed.
        self.options: dict[str, Any] = {}
        # Why a guard cannot check anything at all, set by whoever made it.
        self.fault: Exception | None = None
        # The note on the config that says the same.
        self.fault_note: str = ""
        # Keeps for the user that this guard failed, and gives the error that refuses.
        self.report_failure: Callable[..., PluginBlockError] | None = None

    def fork_tool_policy(self) -> Callable[..., Any]:
        """Return a validation-only pre-tool hook for one sub-agent run.

        Opted-in hooks must not mutate parent state or transform arguments.
        Stateful policies override this factory to allocate child-private state.
        Parent lifecycle and other hooks are not inherited.
        """
        return self.pre_tool_execute

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        """Return the schema used to validate and render runtime options."""
        return {}

    @classmethod
    def current_options(cls, values: dict[str, Any]) -> dict[str, Any]:
        """``values`` in today's names; override it to read an option of before."""
        return dict(values)

    def _options_dict(self) -> dict[str, Any]:
        """Return an option store even for subclasses that skip base initialization."""
        opts = getattr(self, "options", None)
        if not isinstance(opts, dict):
            opts = {}
            self.options = opts
        return opts

    def get_options(self) -> dict[str, Any]:
        """Return a copy of the current option values."""
        return dict(self._options_dict())

    def set_options(self, values: dict[str, Any]) -> dict[str, Any]:
        """Validate and merge option overrides before refreshing derived state.

        An emptied option, ``None``, is at its default again.
        """
        schema = type(self).option_schema()
        cleaned = validate_plugin_options(
            getattr(self, "name", "?"),
            self.current_options(values or {}),
            schema or {},
        )
        opts = self._options_dict()
        for key, value in cleaned.items():
            if value is None:
                value = deepcopy((schema[key] or {}).get("default"))
            opts[key] = value
        try:
            self.refresh_options()
        except Exception as e:  # pragma: no cover — defensive
            logger.warning(
                "Plugin refresh_options raised after set_options",
                plugin_name=getattr(self, "name", "?"),
                error=str(e),
                exc_info=True,
            )
        return self.get_options()

    def turned_on_by_hand(self) -> None:
        """A user switched this plugin on in a running creature, also when it was on;
        ``on_load`` follows when it was not loaded."""
        return None

    def turned_off_by_hand(self) -> None:
        """A user switched this plugin off in a running creature, also when it was off."""
        return None

    def is_kept_on_by_hand(self) -> bool:
        """Whether a creature that this one spawns has this plugin on by the user's hand
        too."""
        return False

    def standing(self) -> str:
        """What a page says beside this plugin of its state now: a key that it has
        words for, or nothing."""
        return ""

    def gaps(self) -> list[dict[str, Any]]:
        """What this plugin guards and yet cannot hold back, shown beside its switch.

        Each has ``what``, a key that pages have words for, and the ``names`` it is about.
        One with ``first`` is shown without being asked for.
        """
        return []

    def keeps_awake(self) -> bool:
        """Whether something of this plugin would be missed or lost if KT ended the
        idle process of its creature and brought the session back later.

        Its tasks and triggers count by themselves; say so for threads, programs and
        connections."""
        return False

    def refuses_disable(self) -> bool:
        """Whether a runtime request to disable this plugin must be refused."""
        return False

    def pins_working_dir(self) -> bool:
        """Whether a runtime working-directory switch must be refused."""
        return False

    def options_for_child(
        self, configured: dict[str, Any], working_dir: str, *, active: bool
    ) -> dict[str, Any] | None:
        """Options a creature spawned by this plugin's host must run it with.

        ``configured`` holds what the child's own config sets for this plugin,
        ``active`` whether that config runs it, ``working_dir`` the absolute
        directory the child works in. ``None`` passes nothing on and leaves
        the child as its config made it.
        """
        return None

    def refuses_child_workspace(self, path: str) -> str | None:
        """Why the host may not spawn a creature working in ``path``, or ``None``."""
        return None

    def lets_more_through(self, options: dict[str, Any]) -> bool:
        """Whether a plugin with ``guards_calls`` would let more calls through with all
        of ``options`` than it does now. One that cannot tell says so of every change.
        """
        return options != self.get_options()

    def refresh_options(self) -> None:
        """Re-derive internal state after validated option changes."""
        return None

    def should_apply(self, context: PluginContext) -> bool:
        """Evaluate declarative agent-name and model-pattern applicability."""
        applies_to = self.applies_to or {}
        names = applies_to.get("agent_names") or []
        if names and context.agent_name not in names:
            return False
        if self._model_pattern_res:
            model = context.model or ""
            if not any(p.search(model) for p in self._model_pattern_res):
                return False
        return True

    def get_prompt_content(self, context: PluginContext) -> str | dict[str, str] | None:
        """Return the plugin's part of the system prompt, or ``None``.

        A dict holds several parts by name, each with a heading of its own: of those
        only the ones that changed are told again.

        KT asks before each model request. When the text differs from the one the
        model has, the new one is told beside the newest message, and the prompt
        itself has it from its next build on. Return the same text while nothing
        changed; what differs with every request goes to
        ``PluginContext.inject_message_before_llm``.
        """
        return None

    def presentation_contribution(self, context: PluginContext) -> str | None:
        """Return this plugin's part of ``## Presenting your answer``, or ``None``.

        The section sits right after the base prompt and teaches the forms an
        answer can take in the attached clients (inline components, apps).
        Declare the renderers the part depends on in ``prompt_renderers``.
        """
        return None

    def doc_topics(self, context: PluginContext | None) -> list[str]:
        """Topic names ``info`` can load as ``<doc_prefix>:<topic>``."""
        return []

    def doc_topic(self, topic: str, context: PluginContext | None) -> str | None:
        """Documentation for one topic under ``doc_prefix``, or ``None`` if unknown.

        ``info("<doc_prefix>:<topic>")`` returns it, through the tool and the
        text-format ``info`` command alike. Advertise the prefix in the
        plugin's own prompt content.
        """
        return None

    def get_tool_visibility(self, context: PluginContext) -> ToolVisibility | None:
        """Return per-request tool catalog restrictions, or None for no opinion."""
        return None

    def runtime_services(self, context: Any) -> dict[str, Any]:
        """Expose optional plugin capabilities through each tool context."""
        return {}

    def contribute_commands(self) -> dict[str, Any]:
        """Return model-facing controller commands contributed by this plugin."""
        return {}

    def contribute_user_commands(self) -> dict[str, Any]:
        """Return human-facing slash commands subject to the collision policy."""
        return {}

    def contribute_tools(self) -> "list[BaseTool]":
        """Return tool instances registered while this plugin is enabled.

        Called once per plugin instance; the tools join the registry, executor
        and prompt on load or enable and leave on disable or removal. A name
        that clashes with another tool fails the load.
        """
        return []

    def contribute_subagents(self, folders: "list[Path]") -> "list[SubAgentConfig]":
        """Return sub-agents that the agent has while this plugin is enabled.

        ``folders`` are those of the project the agent works in, the root of its
        repository first and the working folder last; none when its config sets
        ``project_subagents: false``. Asked in a thread before every model request, so
        it may read files and should be quick. A sub-agent of the config or of the
        project with the same name goes first; tools the agent lacks are left out.
        """
        return []

    def contribute_termination_check(
        self,
    ) -> "Callable[[Any], Any] | None":
        """Return an optional per-turn checker whose stop vote ends the run."""
        return None

    async def on_load(self, context: PluginContext) -> None:
        """Called when plugin is loaded."""

    async def on_unload(self) -> None:
        """Called when agent shuts down."""

    def on_disable(self) -> None:
        """Notify the plugin once after a runtime disable took effect.

        A lifecycle notification, not a teardown barrier: the manager does not
        wait for cleanup started here, and a hook call already in progress may
        still be running. ``on_unload`` is not called on disable. Re-enabling
        calls ``on_load`` again, possibly before that cleanup has finished, so
        a plugin that owns resources orders its own cleanup against a later
        ``on_load`` and awaits it in ``on_unload``. Not called for a disable
        that changed nothing, nor on unload. Synchronous (an ``async def`` hook
        is not run) and must return promptly. An exception is logged and does
        not undo the disable.
        """

    async def pre_llm_call(self, messages: list[dict], **kwargs) -> list[dict] | None:
        """Optionally transform messages before a model call.

        Add text behind the newest message: what stands before older ones takes
        them out of the provider's cache whenever it changes.
        """
        return None

    async def post_llm_call(
        self, messages: list[dict], response: str, usage: dict, **kwargs
    ) -> str | None:
        """Optionally rewrite the complete response after a model call."""
        return None

    async def pre_tool_dispatch(self, call: Any, context: PluginContext) -> Any | None:
        """Rewrite or block a parsed tool call before executor submission."""
        return None

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        """Optionally transform tool arguments or block execution."""
        return None

    async def post_tool_execute(self, result: Any, **kwargs) -> Any | None:
        """Optionally transform a completed tool result."""
        return None

    async def pre_subagent_run(self, task: str, **kwargs) -> str | None:
        """Optionally transform a sub-agent task or block its run."""
        return None

    async def post_subagent_run(self, result: Any, **kwargs) -> Any | None:
        """Optionally transform a completed sub-agent result."""
        return None

    async def on_call_end(self, call: CallEnd) -> StopTurn | None:
        """Called for each finished call, refused ones included, before the next round.

        Returning ``StopTurn`` ends the turn instead of asking the model again.
        """
        return None

    async def on_request(self) -> StopTurn | None:
        """Called before each request to the model, those of sub-agents too.

        A :class:`~kohakuterrarium.modules.plugin.calls.StopTurn` ends the turn instead,
        and with it the sub-agent that was about to ask. It is asked between turns too:
        the drives of the creature rest while it would end one.
        """

    def allow_more(self) -> bool:
        """The user lets the creature go on beyond a limit that ended its turn; whether
        this plugin has such a limit and raised it."""
        return False

    def money_limit(self) -> dict[str, float] | None:
        """The limit in dollars that the creatures it spawned work under with it:
        ``hard``, as the user raised it, and ``soft``; None without one."""
        return None

    async def on_agent_start(self) -> None:
        """Called after agent.start() completes."""

    async def on_agent_stop(self) -> None:
        """Called when agent.stop() has ended the running turn, before on_unload."""

    async def on_event(self, event: Any) -> None:
        """Called on incoming trigger event. Observation only."""

    async def on_session_attach(self) -> None:
        """Called when a session store is attached while the event loop runs.

        A store attached before the loop exists is visible from ``on_load``.
        """

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        """Called when the turn ``event`` opened has finished, before it is closed.

        ``interrupted`` is true when the user cut the turn short.
        """

    async def on_interrupt(self) -> None:
        """Called when user interrupts the agent."""

    async def on_task_promoted(self, job_id: str, tool_name: str) -> None:
        """Called when a direct task is promoted to background."""

    async def on_compact_start(self, context_length: int) -> bool | None:
        """Return false to veto the current compaction cycle."""
        return None

    async def on_compact_end(self, summary: str, messages_removed: int) -> None:
        """Called after context compaction (only when not vetoed)."""

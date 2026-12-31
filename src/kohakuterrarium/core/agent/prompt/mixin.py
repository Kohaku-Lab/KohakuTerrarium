"""Compose the system prompt, send it once, and tell its later changes.

Before each model request ``settle_system_prompt`` compares what the conversation
says the model knows with what holds now. The difference becomes one slip beside the
newest message; the sent prompt and tool list stay as they are. They are built anew
when nothing was sent yet, after a compaction or a clear, for another model, for a
change the provider cannot take as an addition, and once the provider's cache is cold.
"""

import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.agent.mcp import sync_mcp_prompt_section
from kohakuterrarium.core.agent.prompt.change import (
    PromptChange,
    names_turned_off,
    section_change,
)
from kohakuterrarium.core.agent.prompt.sizes import PIN_SECTION
from kohakuterrarium.core.agent.prompt.tools import (
    add_tool_change,
    sent_schemas,
    tool_marks,
)
from kohakuterrarium.core.conversation.pinned import has_picture
from kohakuterrarium.core.conversation.sent_prompt import (
    SentPrompt,
    Told,
    drop_changes,
    forget_sent_prompt,
    section_marks,
    sent_prompt,
    told_prompt,
)
from kohakuterrarium.core.slips.model import Slip
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.cache_lifetime import UNSTATED
from kohakuterrarium.llm.message import Message
from kohakuterrarium.llm.room import ROOMY, Room, room_of
from kohakuterrarium.modules.plugin.creature import MemoryNote
from kohakuterrarium.llm.served import Served
from kohakuterrarium.prompt.aggregator import plugin_sections
from kohakuterrarium.prompt.sections import (
    MANAGED,
    PLUGIN,
    WHOLE,
    Section,
    by_heading,
    compose,
    digest,
)
from kohakuterrarium.utils.file.look import Kept
from kohakuterrarium.utils.limits import limits_of, under
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A server may be given more context meanwhile.
_ROOM_HOLDS_S = 24 * 3600.0
# How often within the life of a cache the time of a request is written down.
TIMES_KEPT = 4


def model_identity(llm: Any) -> str:
    """What a provider's cache belongs to: the kind of provider, its address, the model.

    A model with a small context has another prompt for each size of it.
    """
    base, room = getattr(llm, "base_url", "") or "", room_of(llm)
    size = f"|{room.tokens}" if room.small else ""
    return f"{type(llm).__name__}|{base}|{getattr(llm, 'model', '') or ''}{size}"


class AgentPromptMixin:
    """The system prompt of ``Agent`` and everything the model hears of it."""

    config: Any
    controller: Any
    llm: Any
    plugins: Any

    def _init_prompt_state(self) -> None:
        self._system_prompt_override: str | None = None
        self._system_prompt_appends: list[str] = []
        self._managed_prompt_sections: dict[str, str] = {}
        # Asked before each request for the section of its owner; None leaves it as it is.
        self.prompt_sources: dict[str, Callable[[], str | None]] = {}
        # By owner, what is kept in front of it beside its memory: for plugins that read
        # its notes.
        self.notes_elsewhere: dict[str, Callable[[], list[MemoryNote]]] = {}
        # What the package of the creature says of the framework's texts.
        self._package_hints = Kept()
        # What holds now, whether or not the model has read it.
        self._prompt_sections: list[Section] = []
        # The tool list of the sent prompt, by the id of that prompt.
        self._sent_schemas: tuple[str, list[ToolSchema]] = ("", [])
        # Which sent prompt the newest request carried, and when.
        self._asked: tuple[str, float] = ("", 0.0)
        # The context that the prompt was composed for.
        self._prompt_room = Room()
        # The notes about the server of the model that the user has read.
        self.told_of_model: set[Any] = set()
        # What the server of the model told of it before this turn.
        self.model_server: Served | None = None
        # What the next request tells the model.
        self._prompt_addition: Slip | None = None

    # ── what holds ───────────────────────────────────────────────

    def set_system_prompt_section(self, owner: str, content: str) -> None:
        """Set a prompt section that ``owner`` manages; an empty one removes it.

        Once the model has read the prompt it hears of the change with its next
        request, and the prompt itself has it from the next build on.
        """
        if content:
            self._managed_prompt_sections[owner] = content
        else:
            self._managed_prompt_sections.pop(owner, None)
        self.refresh_system_prompt()

    @property
    def prompt_is_replaced(self) -> bool:
        """Whether ``update_system_prompt(replace=True)`` gave it a prompt of its own."""
        return self._system_prompt_override is not None

    @property
    def prompt_additions(self) -> list[str]:
        """What ``update_system_prompt`` added to the prompt of its config."""
        return [*self._system_prompt_appends]

    def has_system_prompt_section(self, owner: str, content: str) -> bool:
        """Whether the section of ``owner`` is ``content`` already."""
        return self._managed_prompt_sections.get(owner, "") == content

    def refresh_system_prompt(self) -> None:
        """Compose what holds now, or once when ``one_prompt_refresh`` ends.

        A prompt that no request carried yet is replaced at once; for a sent one
        the model is told the difference with its next request.
        """
        if self._prompt_refresh_holds:
            self._prompt_refresh_pending = True
            self._prompt_tool_key = None
            return
        self._rebuild_system_prompt()

    def _rebuild_system_prompt(self) -> None:
        sync_mcp_prompt_section(self)
        self._prompt_sections = self._current_sections()
        self._controller_config.system_prompt = compose(self._prompt_sections)
        self._prompt_refresh_pending = False
        self._prompt_tool_key = self._visible_tool_key()
        message = self._system_message()
        if message is not None and self._sent_prompt() is None:
            self._write_system_prompt()

    def _current_sections(self) -> list[Section]:
        if self._system_prompt_override is not None:
            sections = [Section(WHOLE, self._system_prompt_override)]
        else:
            sections = self._build_prompt_sections()
        return sections + self.added_sections()

    def added_sections(self) -> list[Section]:
        """The sections that owners manage, then what ``update_system_prompt`` added."""
        managed = [
            section
            for owner, content in self._managed_prompt_sections.items()
            for section in by_heading(f"{MANAGED}{owner}", content)
        ]
        return managed + [
            Section(f"append:{index}", content)
            for index, content in enumerate(self._system_prompt_appends)
        ]

    def get_system_prompt(self) -> str:
        """The system prompt that holds now, changes the model hears of beside it included."""
        if self._prompt_sections:
            return compose(self._prompt_sections)
        message = self._system_message()
        content = message.content if message is not None else ""
        return content if isinstance(content, str) else ""

    def prompt_parts(self) -> list[Section]:
        """What stands before the conversation in a request: the prompt and the pins."""
        return self._told_sections()

    def prompt_changes(self) -> list[str]:
        """The names of the parts that the sent prompt itself does not have as they are now."""
        record = self._sent_prompt()
        if record is None:
            return []
        sections = self._told_sections()
        marks = {key: mark for key, mark, _ in record.sections}
        changed = [one.label for one in sections if marks.get(one.key) != one.digest]
        present = {one.key for one in sections}
        return changed + [
            label for key, _, label in record.sections if key not in present
        ]

    def follow_prompt_sources(self) -> None:
        """Take over the sections whose owners say something else now."""
        for owner, source in self.prompt_sources.items():
            text = source()
            if text is not None and not self.has_system_prompt_section(owner, text):
                self.set_system_prompt_section(owner, text)

    def follow_room(self) -> None:
        """Take over how much context the model has now, for its prompt and compaction."""
        room = room_of(self.llm)
        if room == self._prompt_room:
            return
        before, self._prompt_room = self._prompt_room, room
        if self.compact_manager is not None:
            self.compact_manager.follow_room(self.llm)
        if room.small or before.small:
            self.refresh_system_prompt()
        self._publish_session_info()

    def _recall_room(self, record: SentPrompt | None) -> None:
        """Take the context that a silent server told in a refusal before KT was started."""
        llm = self.llm
        if record is None or not record.room or getattr(llm, "told_window", 0):
            return
        llm.told_window = record.room
        old = time.time() - record.at > _ROOM_HOLDS_S
        if old or model_identity(llm) != record.model:
            llm.told_window = 0

    def renew_for_room(self) -> bool:
        """Build a sent prompt anew when its model turned out to have a small context."""
        before = self._prompt_room
        self.follow_room()
        if self._prompt_room == before or not self._prompt_room.small:
            return False
        self.renew_system_prompt()
        return True

    def follow_working_folder(self) -> None:
        """Compose again when the prompt tells of another folder than the present one."""
        told = getattr(self, "_prompt_folder", None)
        if told is not None and told != self.told_folder:
            self.refresh_system_prompt()

    def follow_plugin_prompts(self) -> None:
        """Compose again when a plugin's ``get_prompt_content`` gives another text now."""
        if self._system_prompt_override is not None or not self.plugins:
            return
        composed = [one for one in self._prompt_sections if one.key.startswith(PLUGIN)]
        with under(limits_of(self)):
            now = plugin_sections(self.plugins, self._prompt_plugin_context())
        if now != composed:
            self.refresh_system_prompt()

    # ── what was sent ────────────────────────────────────────────

    def _system_message(self) -> Message | None:
        conversation = getattr(getattr(self, "controller", None), "conversation", None)
        get_system = getattr(conversation, "get_system_message", None)
        return get_system() if callable(get_system) else None

    def _sent_prompt(self) -> SentPrompt | None:
        """The record of what the requests of this conversation carry."""
        conversation = getattr(getattr(self, "controller", None), "conversation", None)
        return sent_prompt(conversation) if conversation is not None else None

    def _sent_sections(self) -> list[Section]:
        """The sections a request carries, without the pins."""
        return self._prompt_sections

    def _write_system_prompt(self) -> None:
        message = self._system_message()
        prompt = compose(self._sent_sections())
        if message.content != prompt:
            self.controller.conversation.change(message, content=prompt)

    def renew_system_prompt(self) -> None:
        """Build the prompt anew for the next request; the model's context is new anyway."""
        conversation = self.controller.conversation
        forget_sent_prompt(conversation)
        self.refresh_system_prompt()

    def open_system_prompt(self) -> None:
        """Settle the prompt when it was built anew since this request was prepared.

        The request goes out next."""
        if self._sent_prompt() is None:
            self.settle_system_prompt()

    def settle_system_prompt(self) -> None:
        """Decide what the next request carries: the sent prompt and an addition, or a new one."""
        self._prompt_addition = None
        message = self._system_message()
        if message is None:
            return
        self._recall_room(self._sent_prompt())
        self.follow_room()
        self.follow_prompt_sources()
        conversation = self.controller.conversation
        now = time.time()
        record = self._sent_prompt()
        if record is not None and record.model == model_identity(self.llm):
            self._keep_sent_tools(record)
        if record is not None:
            drop_changes(conversation, record.id)
            messages = conversation.get_messages()
            change = self._change_since(
                record, told_prompt(messages, record), self._live_schemas(), now
            )
            if change is not None:
                if change:
                    self._prompt_addition = change.slip(record, self._named_off())
                self._asked = (record.id, now)
                if now - record.at > self._cache_lifetime() / TIMES_KEPT:
                    conversation.sent = record.later(now)
                return
            logger.debug("System prompt built anew", agent_name=self.config.name)
            self.renew_system_prompt()
        forget_sent_prompt(conversation)
        self._write_system_prompt()
        live = self._live_schemas()
        record = SentPrompt(
            text=digest(self._system_message().content),
            model=model_identity(self.llm),
            at=now,
            sections=section_marks(self._told_sections()),
            tools=tool_marks(live),
            native=self._native_names(),
            pins=self.controller.pinned.hold(),
            room=told if (told := getattr(self.llm, "told_window", 0)) < ROOMY else 0,
        )
        self._sent_schemas = (record.id, live)
        conversation.sent = record

    def _keep_sent_tools(self, record: SentPrompt) -> None:
        """Go on with the tools of the sent prompt, also those the model asked for."""
        names = {name for name, _ in record.tools}
        if self._sent_schemas[0] == record.id:
            if any(schema.name not in names for schema in self._live_schemas()):
                return
        # One that comes back may push out another one.
        while any([self.registry.ask_for(name) for name in names]):
            self.refresh_system_prompt()

    def _change_since(
        self, record: SentPrompt, told: Told, live: list[ToolSchema], now: float
    ) -> PromptChange | None:
        """What the model has not heard; None when the prompt has to be built anew."""
        if record.model != model_identity(self.llm):
            return None
        if record.native != self._native_names():
            return None
        pins = self.controller.pinned
        if not pins.holds:
            pins.hold(record.pins)
        if pins.other_pictures():
            return None
        if self._sent_schemas[0] != record.id:
            schemas = sent_schemas(record, told, self._registered_schemas())
            if schemas is None:
                return None
            self._sent_schemas = (record.id, schemas)
        change = section_change(self._told_sections(), record, told)
        add_tool_change(change, live, self._sent_schemas[1], told)
        if change.replaced or (change.tools and not _takes_tools(self.llm)):
            return None
        asked = self._asked[1] if self._asked[0] == record.id else record.at
        cold = now - max(asked, record.at) > self._cache_lifetime()
        return None if cold and (change or told.changes) else change

    def _told_sections(self) -> list[Section]:
        """The sections and text pins whose changes the model hears of."""
        pins = [
            Section(f"{PIN_SECTION}{key}", message.get_text_content())
            for key, message in self.controller.pinned.pinned()
            if not has_picture(message)
        ]
        return [*self._sent_sections(), *pins]

    def _named_off(self) -> set[str]:
        """The tools that a section already names as turned off."""
        if not names_turned_off(self._sent_sections()):
            return set()
        return set(self.registry.disabled_tools)

    def _cache_lifetime(self) -> float:
        lifetime = getattr(self.llm, "cache_lifetime", None)
        return lifetime() if callable(lifetime) else UNSTATED

    # ── the tools of a request ───────────────────────────────────

    def _registered_schemas(self) -> list[ToolSchema]:
        return self.controller.registered_tool_schemas()

    def _live_schemas(self) -> list[ToolSchema]:
        """The native schemas of the tools the model may call now."""
        return self.controller.live_tool_schemas()

    def _native_names(self) -> list[str]:
        """The tools that run at the provider."""
        return [tool.tool_name for tool in self.controller._get_provider_native_tools()]

    def request_tools(self) -> list[ToolSchema]:
        """The tool list of the next request: the one the conversation was sent with."""
        record = self._sent_prompt()
        if record is None or self._sent_schemas[0] != record.id:
            return self._live_schemas()
        return self._sent_schemas[1]

    def go_on_from(self, other: "AgentPromptMixin") -> None:
        """Send what ``other`` sends while the conversation is a copy of its own.

        The provider's cache of that conversation is as warm as it is for ``other``.
        """
        record = self._sent_prompt()
        if record is None or other._sent_schemas[0] != record.id:
            return
        self._sent_schemas = other._sent_schemas
        self._asked = other._asked

    def was_offered(self, name: str) -> bool:
        """Whether the model has a schema of the tool ``name``, callable or not."""
        record = self._sent_prompt()
        if record is None:
            return False
        told = told_prompt(self.controller.conversation.get_messages(), record)
        return name in told.tools or any(name == sent for sent, _ in record.tools)


def _takes_tools(llm: Any) -> bool:
    takes = getattr(llm, "takes_added_tools", None)
    return bool(takes()) if callable(takes) else False

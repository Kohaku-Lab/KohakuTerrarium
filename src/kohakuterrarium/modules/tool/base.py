"""Define tool protocols, execution context, and multimodal results."""

import inspect
from abc import abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar, Protocol, runtime_checkable

from kohakuterrarium.builtin_skills import get_builtin_tool_doc
from kohakuterrarium.llm.message import ContentPart, TextPart
from kohakuterrarium.llm.room import Room, current_room
from kohakuterrarium.modules.ui_owner import UIOwnerMixin
from kohakuterrarium.modules.tool.identity import own_schema, takes_builtin_doc
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.modules.tool.mistakes import mistake_metadata, tool_fault_text
from kohakuterrarium.llm.tools.request_replay import RequestReplay
from kohakuterrarium.modules.tool.runtime_options import validate_tool_options
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ExecutionMode(Enum):
    """Tool execution mode."""

    DIRECT = "direct"
    BACKGROUND = "background"
    STATEFUL = "stateful"


class DefaultTimeout(float):
    """A time limit nobody asked for; an asked-for limit is an ordinary number."""


class DefaultMaxOutput(int):
    """An output limit nobody asked for, in bytes; it also holds for tokens.

    An asked-for limit is an ordinary number.
    """

    def fitted(self, room: Room | None = None) -> "DefaultMaxOutput":
        """This limit for ``room``, else for that of the model that runs the tool now."""
        room = room or current_room()
        limit = room.of(self)
        if room.round is not None:
            limit = min(limit, self.of_tokens(room.round.share))
        return DefaultMaxOutput(limit)

    @classmethod
    def of_tokens(cls, tokens: int) -> "DefaultMaxOutput":
        """The limit that holds for ``tokens``."""
        return cls(tokens * int(DEFAULT_MAX_OUTPUT) // OUTPUT_TOKENS)


# The tokens that :data:`DEFAULT_MAX_OUTPUT` holds for.
OUTPUT_TOKENS = 25_000
DEFAULT_MAX_OUTPUT = DefaultMaxOutput(96 * 1024)
# Of a text file, so many lines at once, each up to so many characters.
MAX_DEFAULT_LINES = 2000
MAX_LINE_CHARS = 2000


@dataclass
class ToolConfig:
    """Configure execution limits, environment, and background notification."""

    timeout: float = DefaultTimeout(60.0)
    # Seconds after which a call without a time limit of its own moves to the
    # background; 0 keeps it in its turn, where the default limit ends it.
    background_after: float = 60.0
    max_output: int = DEFAULT_MAX_OUTPUT
    working_dir: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    notify_controller_on_background_complete: bool = True
    # Per-tool documentation tier; None defers to the creature default.
    doc_mode: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    request_replay: RequestReplay | None = None


@dataclass
class ToolContext:
    """Provide executor-injected agent and runtime state to context-aware tools."""

    agent_name: str
    session: Any
    working_dir: Path
    memory_path: Path | None = None
    environment: Any = None
    tool_format: str = "native"
    agent: Any = None
    file_read_state: Any = None
    path_guard: Any = None
    # What the conversation of the caller named: core.known_files.record.KnownFiles.
    known_files: Any = None
    # The call has no time limit: it moves to the background instead.
    open_ended: bool = False
    runtime_services: dict[str, Any] = field(default_factory=dict)
    creature_id: str = ""
    # Name of the sub-agent that makes the call; empty for the creature itself.
    subagent: str = ""
    # The job of this call, for messages about it while it runs.
    job_id: str = ""
    # a tool whose command writes to a file tells which one, so its output can be read live
    report_output_file: Callable[[Path], None] | None = None
    # and which process runs it
    report_process: Callable[[Any], None] | None = None
    # and, once its command has ended, what that left running
    report_left: Callable[[str, Any], None] | None = None
    # Of a creature that works on another computer: brings files from there and puts them
    # there (``hypha/hands.py``); None where ``working_dir`` is a folder of this one.
    hands: Any = None
    # The plugins of who makes the call.
    plugins: Any = None

    @property
    def channels(self) -> Any:
        """Backward-compatible accessor for session.channels."""
        return self.session.channels if self.session else None

    def resolve_path(self, path_str: str) -> Path:
        """Resolve relative paths against the agent directory, not process cwd.

        For a creature that works elsewhere only a copy that lies here is a path of
        this computer; any other one is refused, for it is a path of there.
        """
        if self.hands is not None:
            return self.hands.path_here(path_str, self.working_dir)
        p = coerce_fs_path(path_str)
        if not p.is_absolute():
            return (self.working_dir / p).resolve()
        return p.resolve()

    @property
    def scratchpad(self) -> Any:
        """Backward-compatible accessor for session.scratchpad."""
        return self.session.scratchpad if self.session else None

    @property
    def widgets(self) -> Any:
        """The agent's :class:`WidgetService`, or ``None`` without an output router."""
        router = getattr(self.agent, "output_router", None)
        return getattr(router, "widgets", None)


def resolve_tool_path(path_str: str, context: ToolContext | None = None) -> Path:
    """Resolve a path against agent context when one is available."""
    if context:
        return context.resolve_path(path_str)
    return coerce_fs_path(path_str).resolve()


def has_interactive_responder(router: Any) -> bool:
    """Return whether an output of a router, or somebody elsewhere, can reply."""
    if getattr(router, "answered_from_afar", False) is True:
        return True
    default = getattr(router, "default_output", None)
    if default is not None and getattr(default, "supports_interactive", True):
        return True
    return any(
        getattr(
            out, "supports_interactive", getattr(out, "on_supersede", None) is not None
        )
        for out in getattr(router, "_secondary_outputs", [])
    )


@dataclass
class ToolResult:
    """Represent text or multimodal tool output and execution status."""

    output: str | list[ContentPart] = ""
    exit_code: int | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        """Check if execution was successful."""
        return self.error is None and (self.exit_code is None or self.exit_code == 0)

    def get_text_output(self) -> str:
        """Return text output, concatenating text parts for multimodal results."""
        if isinstance(self.output, str):
            return self.output
        return "\n".join(
            part.text for part in self.output if getattr(part, "type", None) == "text"
        )

    def has_images(self) -> bool:
        """Check if result contains images."""
        if isinstance(self.output, str):
            return False
        return any(getattr(part, "type", None) == "image_url" for part in self.output)

    def is_multimodal(self) -> bool:
        """Check if result uses multimodal format."""
        return isinstance(self.output, list)


def refusal_metadata(error: Exception) -> dict[str, Any]:
    """The mark of a result whose call a plugin refused; empty for other errors."""
    return {"refused": True} if getattr(error, "refused", False) else {}


@runtime_checkable
class Tool(Protocol):
    """Define the interface required for executable controller tools."""

    @property
    def tool_name(self) -> str:
        """Tool identifier used in tool calls."""
        ...

    @property
    def description(self) -> str:
        """One-line description for system prompt aggregation."""
        ...

    @property
    def execution_mode(self) -> ExecutionMode:
        """How this tool should be executed."""
        ...

    async def execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Execute parsed arguments with optional executor context."""
        ...


def _argument_list(tool: Any) -> str:
    """The arguments of the tool's own schema as a section of its document."""
    try:
        schema = own_schema(tool)
    except Exception as exc:
        logger.debug("No schema to document", tool_name=tool.tool_name, error=str(exc))
        return ""
    required = schema.get("required") or ()
    lines = []
    for name, spec in (schema.get("properties") or {}).items():
        notes = [str(spec.get("type") or "any")]
        notes += ["required"] if name in required else []
        about = spec.get("description")
        lines.append(
            f"- `{name}` ({', '.join(notes)})" + (f": {about}" if about else "")
        )
    return "\n## Arguments\n\n" + "\n".join(lines) + "\n" if lines else ""


# What makes a class a tool.
TOOL_PARTS = "a tool has a `tool_name`, a `description` and an `_execute`"


def as_output(value: Any) -> str | list[ContentPart]:
    """A Python value as tool output: text, or parts when it has any."""
    items = list(value) if isinstance(value, (list, tuple)) else [value]
    if not any(isinstance(item, ContentPart) for item in items):
        return "" if value is None else str(value)
    return [
        item if isinstance(item, ContentPart) else TextPart(text=str(item))
        for item in items
    ]


def _as_result(tool: str, value: Any) -> Any:
    """What ``_execute`` of the class ``tool`` returned, as a result.

    TypeError when it returned nothing, or a coroutine that nobody awaited.
    """
    if value is None:
        raise TypeError(
            f"{tool}._execute returned nothing; it has to return ToolResult(output=...)"
        )
    if not hasattr(value, "output"):
        return ToolResult(output=as_output(value), exit_code=0)
    if inspect.iscoroutine(value.output):
        value.output.close()
        raise TypeError(
            f"{tool}._execute returned a coroutine as `output`; an `await` is missing"
        )
    if value.output is not None and not isinstance(value.output, (str, list)):
        value.output = as_output(value.output)
    return value


def not_a_tool(value: Any) -> str:
    """Why ``value`` cannot be used as a tool, or an empty text."""
    if isinstance(value, type):
        name = value.__name__
        return f"{name} is a class, and a tool is an instance of it: {name}()"
    if inspect.isroutine(value):
        return (
            f"{value.__name__} is a function; put `@kohakuterrarium.tool` above it to "
            "make it a tool"
        )
    if not callable(getattr(value, "execute", None)):
        return f"{type(value).__name__} is not a tool; it has to subclass BaseTool"
    try:
        lacks = "" if value.tool_name else "tool_name"
        value.description
    except NotImplementedError as exc:
        return str(exc)
    kind = type(value)
    if (
        isinstance(value, BaseTool)
        and not value.is_provider_native
        and kind._execute is BaseTool._execute
        and kind.execute is BaseTool.execute
    ):
        lacks = "_execute"
    return f"{kind.__name__} has no `{lacks}`; {TOOL_PARTS}" if lacks else ""


class BaseTool(UIOwnerMixin):
    """Provide common configuration, error handling, and documentation lookup."""

    # JSON schema of the arguments; ``get_parameters_schema()`` goes before it.
    parameters: dict[str, Any] | None = None

    needs_context: bool = False
    require_manual_read: bool = False

    # Where it runs for a creature that works on another computer: ``there``, ``here`` when
    # it needs no computer, ``here_with_files`` on copies of the files in
    # ``path_arguments``, ``off`` when it is about this computer. A tool from outside that
    # says nothing is off until the user lets the tools of packages run here.
    works: ClassVar[str] = ""

    # Whether it starts programs or runs code; None is unknown outside KohakuTerrarium.
    runs_code: bool | None = None

    # Native tools remain in inventory but must be executed by the provider,
    # never by the local runner. Unsupported explicit registrations are dropped.
    is_provider_native: bool = False
    request_replay: RequestReplay = "allow"
    provider_support: frozenset[str] = frozenset()

    @classmethod
    def provider_native_option_schema(cls) -> dict[str, dict[str, Any]]:
        """Declare UI-renderable options accepted by a provider-native tool.

        ``enum`` is reserved for provider-enforced closed sets; use suggestions
        for values that users may override. An empty schema exposes no controls.
        """
        return {}

    def shape_parameters(self, params: dict[str, Any]) -> dict[str, Any]:
        """The parameter schema as it holds now; ``params`` is shared, so copy it."""
        return params

    def runtime_option_schema(self) -> dict[str, dict[str, Any]]:
        """Declare runtime-mutable options for an ordinary local tool."""
        return {}

    # False: a call waits for the direct ones written before it in the same answer that
    # are not safe either. Calls in the background hold back nobody.
    is_concurrency_safe: bool = True

    # A call only reads, talks to the user or the group, says who hears whom there, or
    # keeps the agent's own notes; approvals may let it run without asking. ``only_reads``
    # says it of single calls.
    changes_nothing: bool = False

    # A call is itself a question that the user answers: approvals ask nothing before it.
    asks_the_user: ClassVar[bool] = False

    # Clients show what :meth:`draft` finds in a call the model still writes.
    shows_draft: ClassVar[bool] = False

    # False drops the ``run_in_background`` argument from this tool's schema.
    supports_background: bool = False

    # A call that takes long goes on in the background instead of being ended.
    moves_to_background: bool = False

    # The result is what a command printed: without a configured limit, the beginning
    # and the end of a long one, together this many bytes.
    printed_limit: ClassVar[int] = 0

    # How inline media in results is transported and shown; a result may
    # override it through ``ToolResult.metadata["media_policy"]``.
    media_policy: MediaPolicy = MediaPolicy()

    # Buckets order prompt contributions; names remain alphabetical within each bucket.
    prompt_contribution_bucket: str = "normal"

    # Argument name -> "read" | "write" for arguments holding file paths; the
    # sandbox plugin checks each declared value (a path or a list of paths).
    path_arguments: ClassVar[dict[str, str]] = {}

    # Arguments holding a URL (or a list of URLs) the tool fetches.
    url_arguments: tuple[str, ...] = ()
    # Hosts the tool contacts whatever its arguments.
    network_hosts: tuple[str, ...] = ()
    # The tool picks hosts at run time: network=deny refuses the call, an allowlist
    # cannot; check each host with runtime_services["network_policy"].check().
    network_access: bool = False

    def touches(
        self, args: dict[str, Any], context: "ToolContext | None" = None
    ) -> Iterable[tuple[str, Any]]:
        """What a call reaches that the declared arguments do not say, for the sandbox.

        Pairs of a kind and what it is about: ``("read", path)``, ``("write", path)``,
        ``("url", address)``, ``("command", argv)`` for a program that the tool starts
        on this computer by itself, and ``("program", argv)`` for one in a container or
        on another computer. ``args`` are as the model wrote them, maybe wrong.
        """
        return ()

    # False for work that has nothing to do with the working directory, as on a screen;
    # an approval then does not name the directory.
    runs_in_folder: ClassVar[bool] = True

    # A user who always allows this tool in a session allows every tool of this
    # pattern, such as ``browser_*``; empty for this tool alone.
    allowed_as: ClassVar[str] = ""

    # Widget renderer ids that must be attached for the model to see this tool.
    requires_renderers: ClassVar[frozenset[str]] = frozenset()

    # Renderers :meth:`prompt_contribution` is about: without one, it is left out.
    guidance_renderers: ClassVar[frozenset[str]] = frozenset()

    def __new__(cls, *args: Any, **kwargs: Any) -> "BaseTool":
        """Make a tool whole also when its own ``__init__`` does not call this one."""
        tool = super().__new__(cls)
        BaseTool.__init__(tool)
        return tool

    def __init__(self, config: ToolConfig | None = None):
        self.config = config or ToolConfig()
        self._manual_read = False

    def draft(self, arguments: dict[str, Any]) -> dict[str, Any] | None:
        """What to show of a call whose text ``arguments`` are still being written.

        ``text`` is what is written so far; the other keys describe it. None shows
        only the size of the call.
        """
        return None

    def has_time_limit(self, args: dict[str, Any]) -> bool:
        """Whether the call or the tool's configuration sets a time limit."""
        return (
            args.get("timeout") not in (None, "")
            or not isinstance(self.config.timeout, DefaultTimeout)
            or self.config.background_after <= 0
        )

    @property
    def output_limit(self) -> int:
        """Bytes of text that a result may hold; 0 for any number."""
        limit = self.config.max_output
        if isinstance(limit, DefaultMaxOutput):
            return DefaultMaxOutput(self.printed_limit or limit).fitted()
        return limit

    def only_reads(self, args: dict[str, Any], context: Any = None) -> bool:
        """Whether this call changes nothing, for a tool whose other calls do.

        A call that does several things only reads when each of them does.
        """
        return False

    def explained(self, args: dict[str, Any], context: Any) -> dict[str, Any]:
        """``args`` as the user reads them in the question before the call.

        For arguments that mean something to the model only: adds what they stand for
        and leaves nothing out.
        """
        return args

    def stands_for(self, args: dict[str, Any]) -> tuple[str, ...]:
        """Other tools whose work this call does too.

        What the user decided about one of them holds for the call: a question before
        it runs, or that it is turned off.
        """
        return ()

    def validate_runtime_options(
        self, values: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Validate configured runtime options without changing the tool."""
        schema = self.runtime_option_schema() or {}
        source = self.config.extra if values is None else values
        selected = {key: source[key] for key in schema if key in source}
        return validate_tool_options(self.tool_name, selected, schema)

    def refresh_runtime_options(self, options: dict[str, Any]) -> None:
        """Apply validated effective options after a runtime update."""

    @property
    @abstractmethod
    def tool_name(self) -> str:
        """Tool identifier."""
        raise NotImplementedError(self._lacks("tool_name"))

    @property
    @abstractmethod
    def description(self) -> str:
        """One-line description."""
        raise NotImplementedError(self._lacks("description"))

    @property
    def execution_mode(self) -> ExecutionMode:
        """Whether the turn waits for the result, which is the default."""
        return ExecutionMode.DIRECT

    async def execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Execute with error handling."""
        if self.is_provider_native:
            # Fail visibly if runner filtering violates the provider-native boundary.
            return ToolResult(
                error=(
                    f"Tool {self.tool_name!r} is provider-native and must be "
                    "handled by the LLM provider, not the tool runner."
                )
            )
        try:
            if self.needs_context:
                result = self._execute(args, context=context)
            else:
                result = self._execute(args)
            if inspect.isawaitable(result):
                result = await result
            return _as_result(type(self).__name__, result)
        except (Exception, SystemExit) as e:
            about = {**refusal_metadata(e), **mistake_metadata(e)}
            return ToolResult(error=tool_fault_text(e), metadata=about)

    @abstractmethod
    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Implement tool behavior while the base class handles failures."""
        raise NotImplementedError(self._lacks("_execute"))

    def _lacks(self, part: str) -> str:
        return f"{type(self).__name__} has no `{part}`; {TOOL_PARTS}"

    def get_full_documentation(self, tool_format: str = "native") -> str:
        """Return built-in documentation or a minimal generated fallback."""
        doc = get_builtin_tool_doc(self.tool_name) if takes_builtin_doc(self) else None
        if doc:
            return doc
        return f"# {self.tool_name}\n\n{self.description}\n{_argument_list(self)}"

    def prompt_contribution(self) -> str | None:
        """Return brief system-prompt guidance, leaving full reference text to info."""
        return None

    def compact_arguments(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """Shorter arguments to keep for an old call of this tool after compaction.

        ``None`` keeps the call's arguments unchanged.
        """
        return None


@dataclass
class ToolInfo:
    """Store tool metadata used for registration and prompt aggregation."""

    tool_name: str
    description: str
    execution_mode: ExecutionMode = ExecutionMode.DIRECT
    documentation: str = ""
    _tool: "Tool | None" = None

    def resolve_documentation(self) -> str:
        """Return the reference text, reading it from the tool on first need.

        Registration used to load every packaged markdown file eagerly, costing
        each agent the whole corpus at boot to serve one rare fallback.
        """
        if self.documentation:
            return self.documentation
        tool = self._tool
        if tool is None or not hasattr(tool, "get_full_documentation"):
            return ""
        return tool.get_full_documentation()  # type: ignore[attr-defined]

    @classmethod
    def from_tool(cls, tool: Tool) -> "ToolInfo":
        """Create ToolInfo from a Tool instance, deferring its documentation."""
        return cls(
            tool_name=tool.tool_name,
            description=tool.description,
            execution_mode=tool.execution_mode,
            _tool=tool,
        )

    def to_prompt_line(self) -> str:
        """Format for system prompt tool list."""
        return f"- {self.tool_name}: {self.description}"

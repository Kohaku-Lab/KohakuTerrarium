"""Agent configuration type definitions."""

import os
from dataclasses import InitVar, dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.modules.tool.doc_mode import DEFAULT_DOC_MODE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A spawn limit that does not exist.
UNLIMITED = "unlimited"


@dataclass
class InputConfig:
    """Configuration for input module."""

    type: str = "cli"  # builtin type or "custom"/"package"
    module: str | None = None  # Custom file path or package module reference.
    class_name: str | None = None  # Class instantiated from ``module``.
    prompt: str | None = None
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class SpawnConfig:
    """How many creatures may live below others; ``None`` keeps the setting of the KT.

    ``first`` is the number for a creature of the first generation and ``ratio``
    (0 to 1) what each further generation keeps of it; both hold for the line
    below this creature. ``limit`` is the number for this creature alone.
    ``first`` and ``limit`` may be ``"unlimited"``.
    """

    first: int | str | None = None
    ratio: float | None = None
    limit: int | str | None = None


@dataclass
class TriggerConfig:
    """Configuration for a trigger."""

    type: str  # builtin type (timer, idle, etc.) or "custom"/"package"
    module: str | None = None  # Custom file path or package module reference.
    class_name: str | None = None  # Class instantiated from ``module``.
    prompt: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    # Optional stable identity — used as trigger_id and as the identity key for
    # inheritance (child-wins override of a base trigger with the same name).
    name: str | None = None


@dataclass
class ToolConfigItem:
    """Configuration for a tool."""

    name: str
    type: str = "builtin"  # "builtin", "custom", or "package"
    module: str | None = None  # Custom file path or package module reference.
    class_name: str | None = None  # Class instantiated from ``module``.
    options: dict[str, Any] = field(default_factory=dict)
    # Per-tool documentation tier; None defers to the creature default.
    doc_mode: str | None = None


@dataclass
class OutputConfigItem:
    """Configuration for a single output module."""

    type: str = "stdout"  # builtin type or "custom"/"package"
    module: str | None = None  # Custom file path or package module reference.
    class_name: str | None = None  # Class instantiated from ``module``.
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class OutputConfig:
    """Configuration for output modules.

    ``controller_direct`` is accepted and not stored.
    """

    # Default output (for model "thinking" / stdout)
    type: str = "stdout"  # builtin type or "custom"/"package"
    module: str | None = None  # Custom file path or package module reference.
    class_name: str | None = None  # Class instantiated from ``module``.
    controller_direct: InitVar[bool | None] = None
    options: dict[str, Any] = field(default_factory=dict)

    # Named outputs for explicit [/output_<name>] blocks
    # Maps name -> OutputConfigItem (e.g., {"discord": OutputConfigItem(...)})
    named_outputs: dict[str, OutputConfigItem] = field(default_factory=dict)

    def __post_init__(self, controller_direct: bool | None) -> None:
        # ``true`` asks for what happens anyway.
        if controller_direct is not None and not controller_direct:
            logger.warning(
                "The output config sets controller_direct: false, which has no "
                "effect: the creature's text goes to its default output. Remove "
                "it from the config."
            )


@dataclass
class SubAgentConfigItem:
    """Configuration for a sub-agent."""

    name: str
    type: str = "builtin"  # "builtin", "custom", or "package"
    module: str | None = None  # Custom file path or package module reference.
    config_name: str | None = (
        None  # Selects among configuration objects exposed by a custom module.
    )
    # None in these three means the entry does not say.
    description: str | None = None
    tools: list[str] | None = None
    can_modify: bool | None = None
    interactive: bool = False  # Accepted with a warning; has no effect.
    options: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentConfig:
    """Complete runtime configuration for an agent."""

    name: str
    version: str = "1.0"
    # The id of the picture it starts with; empty for one at random.
    look: str = ""

    # LLM profile reference (resolves from ~/.kohakuterrarium/llm_profiles.yaml)
    llm_profile: str = (
        ""  # Profile name or selector; empty = use inline settings or default
    )
    # The user picked ``llm_profile``, so its options win over the fields below.
    llm_is_picked: bool = False

    # LLM settings (inline, backward compat; overridden by llm_profile if set)
    model: str = ""  # empty = resolve via profile system
    provider: str = ""  # optional provider disambiguator when model is set
    variation_selections: dict[str, str] = field(default_factory=dict)
    variation: str = ""  # optional shorthand; normalized into variation_selections
    auth_mode: str = ""  # empty = resolve via profile; "codex-oauth" for ChatGPT sub
    api_key_env: str = ""  # empty = resolve via profile
    # The name of the key to use of those its provider has; empty = the first one.
    key_name: str = ""
    base_url: str = ""  # empty = resolve via profile
    temperature: float | None = None  # None = that of the model
    max_tokens: int | None = None  # None = let the API decide
    # none/minimal/low/medium/high/xhigh; None = that of the model
    reasoning_effort: str | None = None
    service_tier: str | None = None  # None/priority/flex
    extra_body: dict[str, Any] = field(
        default_factory=dict
    )  # extra fields merged into API request body
    retry_policy: dict[str, Any] | None = None
    # What this creature changes of its provider's setting for a silent service.
    outage: dict[str, Any] | bool | None = None

    # System prompt (loaded from file or inline)
    system_prompt: str = "You are a helpful assistant."
    system_prompt_file: str | None = None

    # Maps a system.md template variable to a file path, agent-folder relative.
    prompt_context_files: dict[str, str] = field(default_factory=dict)

    # Default documentation tier for tools: "brief", "standard", or "full".
    # See ``modules/tool/doc_mode.py``; individual tools may override it.
    tool_doc_mode: str = DEFAULT_DOC_MODE

    # False runs every tool and sub-agent call in the foreground and withdraws
    # the ``run_in_background`` argument.
    background_jobs: bool = True

    # Prompt aggregation controls
    # Set to False if you handle tool/output instructions in your own prompt/context
    include_tools_in_prompt: bool = True  # Add tool list to system prompt
    include_hints_in_prompt: bool = (
        True  # Add framework hints (output format, function calling)
    )

    # Context management - limits LLM conversation history
    max_messages: int = 0  # Max messages to keep (0 = unlimited)
    ephemeral: bool = (
        False  # Clear conversation after each interaction (for group chat)
    )

    # Treatment of file access outside the working directory: warn | block | off.
    pwd_guard: str = "warn"

    # Another place its tools work at, as ``hypha/place.py`` reads it: ``user@host:/folder``,
    # ``container:NAME`` or a saved place. Empty for the computer it lives on.
    works_at: str = ""
    # At another place, whether tools of packages that do not say where they run may run
    # on the computer the creature lives on.
    package_tools_here: bool = False

    input: InputConfig = field(default_factory=InputConfig)
    triggers: list[TriggerConfig] = field(default_factory=list)
    tools: list[ToolConfigItem] = field(default_factory=list)
    subagents: list[SubAgentConfigItem] = field(default_factory=list)
    fork_enabled: bool = True
    # Whether it has the sub-agents that the folder it works in keeps.
    project_subagents: bool = True
    output: OutputConfig = field(default_factory=OutputConfig)

    # Provider-native tools to skip, e.g. ``["image_gen"]`` on Codex.
    disable_provider_tools: list[str] = field(default_factory=list)

    compact: dict[str, Any] | None = None

    startup_trigger: dict[str, Any] | None = None

    termination: dict[str, Any] | None = None

    # LLM-turn pool shared with budget_inherit sub-agents (None / 0 = off).
    max_iterations: int | None = None

    # Runtime default plugin packs, e.g. ``["auto-compact"]``.
    default_plugins: list[str] = field(default_factory=list)

    # "native" (provider function calling), "bracket", "xml", or a custom dict.
    tool_format: str | dict = "native"

    agent_path: Path | None = None
    # Whether a session file said all this; such a creature also finds its code where
    # that lies since it was deleted. Never packed.
    of_session: bool = False

    # ``@pkg/...`` identity of this creature, then each packaged ancestor.
    package_config_refs: list[str] = field(default_factory=list)

    # Session key for shared state isolation (None = use agent name)
    session_key: str | None = None

    mcp_servers: list[dict[str, Any]] = field(default_factory=list)

    plugins: list[dict[str, Any]] = field(default_factory=list)

    # The creature's memory; ``enabled: False`` takes its tool away.
    memory: dict[str, Any] = field(default_factory=dict)

    # Search of the session's history: ``embedding`` holds its model settings.
    history: dict[str, Any] = field(default_factory=dict)

    # Targets that receive a ``creature_output`` TriggerEvent at turn-end.
    output_wiring: list[OutputWiringEntry] = field(default_factory=list)

    # Package-shipped skills enabled by default; local skills always are.
    skills: list[str] = field(default_factory=list)

    # Byte budget for the ``## Skills`` section; overflow stays callable.
    skill_index_budget_bytes: int = 4096

    # Canonical hint key -> replacement prose ("" omits the block).
    # See ``prompt/framework_hints.py`` for keys and precedence.
    framework_hint_overrides: dict[str, str] = field(default_factory=dict)

    subagent_models: dict[str, str] = field(default_factory=dict)
    child_models: dict[str, str] = field(default_factory=dict)

    # Limits on the creatures this one spawns in a terrarium graph.
    spawn: SpawnConfig = field(default_factory=SpawnConfig)

    # Channel -> when this creature reads its messages, where not as the others do.
    attention: dict[str, dict[str, Any]] = field(default_factory=dict)

    # The servers for every creature that are among ``mcp_servers``; the creature goes on
    # following them. None for one that has only its own.
    mcp_registry: list[dict[str, Any]] | None = field(default=None, kw_only=True)

    # The settings of the model above that are only the default of a variable which
    # nobody set. What the user chose with the model goes before them.
    fallback_settings: list[str] = field(default_factory=list, kw_only=True)

    # The files, and in a recipe the creature, this was read from.
    config_place: str = field(default="", kw_only=True)
    # A sentence for each part of the config that has no effect.
    notes: list[str] = field(default_factory=list, kw_only=True)

    # MCP startup prompt listing: "compact" (bounded summary) or "full".
    mcp_tool_listing: str = "compact"

    def get_api_key(self) -> str | None:
        """Return the configured API key from the environment."""
        return os.environ.get(self.api_key_env)

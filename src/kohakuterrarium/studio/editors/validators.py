"""Pydantic mirror of ``core.config.types.AgentConfig``.

These models validate creature-save payloads at the HTTP boundary. Runtime
configuration continues to use the core dataclass system, so fields and defaults
must remain aligned with ``kohakuterrarium/core/config/types.py``.
"""

from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from kohakuterrarium.core.config.check.creature import needs_more
from kohakuterrarium.core.config.mcp_shapes import server_entries


def _server_list(value: Any) -> Any:
    return value if (listed := server_entries(value)) is None else listed


class _ConfigIn(BaseModel):
    """A mapping of a config file: other keys are kept, an empty key is not set."""

    model_config = ConfigDict(extra="allow")

    # Keys that loading refuses when they are empty.
    _null_refused: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def _without_empty_keys(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        return {
            key: value
            for key, value in data.items()
            if value is not None or key in cls._null_refused
        }


class InputConfigIn(_ConfigIn):
    type: str = "cli"
    module: str | None = None
    class_name: str | None = None
    prompt: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class TriggerConfigIn(_ConfigIn):
    """A trigger; a plain string is its type."""

    type: str
    module: str | None = None
    class_name: str | None = None
    prompt: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    name: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_type(cls, data: Any) -> Any:
        if said := needs_more(data):
            raise ValueError(f"this is {said}")
        return {"type": data} if isinstance(data, str) else data


class _NamedConfigIn(_ConfigIn):
    """A list entry; a plain string names a built-in one."""

    name: str

    @model_validator(mode="before")
    @classmethod
    def _from_name(cls, data: Any) -> Any:
        return {"name": data} if isinstance(data, str) else data


class ToolConfigItemIn(_NamedConfigIn):
    type: str = "builtin"
    module: str | None = None
    class_name: str | None = None
    doc: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class SubAgentConfigItemIn(_NamedConfigIn):
    type: str = "builtin"
    module: str | None = None
    config_name: str | None = None
    description: str | None = None
    tools: list[str] = Field(default_factory=list)
    can_modify: bool = False
    # Empty values inherit the parent model. Config parsing moves this selector
    # into ``options`` because subagent bootstrap reads it there.
    model: str = ""
    options: dict[str, Any] = Field(default_factory=dict)


class OutputConfigItemIn(_ConfigIn):
    type: str = "stdout"
    module: str | None = None
    class_name: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class OutputConfigIn(_ConfigIn):
    type: str = "stdout"
    module: str | None = None
    class_name: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    named_outputs: dict[str, OutputConfigItemIn] = Field(default_factory=dict)


class AgentConfigIn(_ConfigIn):
    """Validate a complete creature configuration submitted through Studio."""

    _null_refused: ClassVar[frozenset[str]] = frozenset(
        {"pwd_guard", "mcp_tool_listing"}
    )

    # Without a name a creature has that of its folder.
    name: str | None = None
    version: str = "1.0"
    look: str = ""
    base_config: str | None = None

    llm_profile: str = ""
    model: str = ""
    provider: str = ""
    variation_selections: dict[str, str | int] = Field(default_factory=dict)
    variation: str = ""
    auth_mode: str = ""
    api_key_env: str = ""
    base_url: str = ""
    temperature: float | None = None
    max_tokens: int | None = None
    reasoning_effort: str | None = None
    service_tier: str | None = None
    extra_body: dict[str, Any] = Field(default_factory=dict)

    system_prompt: str = "You are a helpful assistant."
    system_prompt_file: str | None = None
    prompt_context_files: dict[str, str] = Field(default_factory=dict)

    tool_doc_mode: str = "standard"
    mcp_tool_listing: Literal["compact", "full"] = "compact"
    # An unquoted ``off`` in YAML is the boolean False.
    pwd_guard: Literal["warn", "block", "off", False] = "warn"
    works_at: str = ""
    package_tools_here: bool = False
    include_tools_in_prompt: bool = True
    include_hints_in_prompt: bool = True

    max_messages: int = 0
    ephemeral: bool = False

    input: InputConfigIn = Field(default_factory=InputConfigIn)
    triggers: list[TriggerConfigIn] = Field(default_factory=list)
    tools: list[ToolConfigItemIn] = Field(default_factory=list)
    subagents: list[SubAgentConfigItemIn] = Field(default_factory=list)
    output: OutputConfigIn = Field(default_factory=OutputConfigIn)

    compact: dict[str, Any] | None = None
    startup_trigger: dict[str, Any] | None = None
    termination: dict[str, Any] | None = None
    tool_format: str | dict = "bracket"
    session_key: str | None = None
    # Also as the README of a server gives them for other programs.
    mcp_servers: Annotated[list[dict[str, Any]], BeforeValidator(_server_list)] = Field(
        default_factory=list
    )
    plugins: list[dict[str, Any] | str] = Field(default_factory=list)
    memory: dict[str, Any] | bool = Field(default_factory=dict)
    history: dict[str, Any] = Field(default_factory=dict)
    output_wiring: list[dict[str, Any] | str] = Field(default_factory=list)


def canonical_order() -> list[str]:
    """Return the canonical top-level order for creature YAML serialization."""
    return list(AgentConfigIn.model_fields.keys())

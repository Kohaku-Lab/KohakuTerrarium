"""Pydantic request/response models for the HTTP API."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

from kohakuterrarium.utils.wording.language import DEFAULT


class TerrariumCreate(BaseModel):
    """Request body for creating a terrarium."""

    config_path: str
    llm: str | None = None  # Overrides every creature's configured LLM profile.
    pwd: str | None = None  # Defaults to the account's folder, else the server's.
    name: str | None = None  # Defaults to the recipe name.
    name_suggested: bool = False  # The client made ``name``, nobody typed it.
    on_node: str | None = None  # Absence selects the Laboratory host.
    works_at: str | None = None  # Another place for the tools; see hypha/place.py.
    package_tools_here: bool | None = None  # Tools of packages go on here all the same.
    watched: bool = False  # A person sees the session and can be asked.


class TerrariumStatus(BaseModel):
    """Response model for terrarium status."""

    terrarium_id: str
    name: str
    running: bool
    creatures: dict
    channels: list


class CreatureAdd(BaseModel):
    """Request body for adding a creature to a running session.

    The creature comes from exactly one source: ``config_path`` (a path or
    ``@pkg/...`` ref) or ``config_yaml`` (an inline creature config document).
    User-added creatures always join started and privileged.
    """

    name: str
    config_path: str | None = None
    config_yaml: str | None = None
    llm: str | None = None  # The model to start with instead of the config's.
    listen_channels: list[str] = []
    send_channels: list[str] = []
    works_at: str | None = None  # Another place for the tools; see hypha/place.py.
    package_tools_here: bool | None = None  # Tools of packages go on here all the same.
    watched: bool = False  # A person sees the session and can be asked.

    @model_validator(mode="after")
    def _one_source(self) -> "CreatureAdd":
        if bool(self.config_path) == bool(self.config_yaml):
            raise ValueError("provide exactly one of config_path or config_yaml")
        return self


class RecipeApply(BaseModel):
    """Request body for merging a terrarium recipe into a running session."""

    config_path: str
    watched: bool = False  # A person sees the session and can be asked.


class TextPartPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["text"]
    text: str


class ImageUrlPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    url: str
    detail: Literal["auto", "low", "high"] = "low"


class ContentMetaPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    source_type: str | None = None
    source_name: str | None = None


class ImagePartPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["image_url"]
    image_url: ImageUrlPayload
    meta: ContentMetaPayload | None = None


class FilePayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    path: str | None = None
    name: str | None = None
    content: str | None = None
    mime: str | None = None
    data_base64: str | None = None
    encoding: Literal["utf-8", "base64"] | None = None
    is_inline: bool = False


class FilePartPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["file"]
    file: FilePayload


ContentPartPayload = TextPartPayload | ImagePartPayload | FilePartPayload


class ChannelSend(BaseModel):
    """Request body for sending a message to a channel.

    ``message_id`` is the id the message shall have; sent again with the same one,
    it counts once.
    """

    content: str | list[ContentPartPayload]
    sender: str = "human"
    reply_to: str | None = None
    message_id: str = ""


class ChannelAdd(BaseModel):
    """Request body for adding a channel to a terrarium."""

    name: str
    channel_type: str = "queue"
    description: str = ""


class ChannelUpdate(BaseModel):
    """Request body for changing a channel; a field left out stays as it is."""

    description: str | None = None
    closed: bool | None = None
    # Fields of a rule; one of null goes back to what holds without it.
    attention: dict[str, Any] | None = None


class SpawnBudget(BaseModel):
    """Request body for changing how many creatures may live below one."""

    limit: NonNegativeInt | Literal["unlimited", "default"] | None = None
    first: NonNegativeInt | Literal["unlimited", "default"] | None = None
    ratio: Annotated[float, Field(ge=0, le=1)] | Literal["default"] | None = None


class WireChannel(BaseModel):
    """Request body for wiring a creature to a channel."""

    channel: str
    direction: str  # Channel wiring accepts only the listen or send direction.
    enabled: bool = True


class AgentCreate(BaseModel):
    """Request body for creating a standalone agent."""

    config_path: str
    llm: str | None = None  # Overrides the configured LLM profile.
    pwd: str | None = None  # Defaults to the account's folder, else the server's.
    name: str | None = None  # Defaults to the creature configuration name.
    name_suggested: bool = False  # The client made ``name``, nobody typed it.
    on_node: str | None = None  # Absence selects the Laboratory host.
    works_at: str | None = None  # Another place for the tools; see hypha/place.py.
    package_tools_here: bool | None = None  # Tools of packages go on here all the same.
    watched: bool = False  # A person sees the session and can be asked.


class RenameRequest(BaseModel):
    """Request body for renaming a session or creature."""

    name: str


class LookRequest(BaseModel):
    """Request body for the picture of a creature."""

    look: str


class ModelSwitch(BaseModel):
    """Request body for switching an agent/creature's LLM model."""

    model: str  # LLM profile name rather than a provider-specific model ID.


class AgentChat(BaseModel):
    """Request body for sending a chat message to an agent."""

    message: str | None = None
    content: list[ContentPartPayload] | None = None


class PersistedMessageLocator(BaseModel):
    """Canonical identity of one persisted turn-root user message."""

    event_id: int = Field(gt=0)
    turn_index: int = Field(gt=0)
    branch_id: int = Field(gt=0)


class RegenerateRequest(BaseModel):
    """Select the turn and branch view used to regenerate a response.

    Omitting ``turn_index`` regenerates the conversation tail. A specific turn
    opens a branch there, and ``branch_view`` restores the selected subtree before
    branching from a non-latest path.
    """

    turn_index: int | None = None
    branch_view: dict[int, int] | None = None
    request_id: str | None = None
    target: PersistedMessageLocator | None = None
    on_busy: Literal["reject", "clear"] = "reject"


class BranchMutationResponse(BaseModel):
    """Completed regenerate/edit result shared by local and remote runtimes."""

    status: Literal["completed"]
    execution_error: str | None = None
    request_id: str | None = None
    turn_index: int
    branch_id: int
    parent_branch_path: list[list[int]]


class MessageEdit(BaseModel):
    """Request body for editing a user message and re-running."""

    # Text-only and multimodal edits share the same payload accepted by chat.
    content: str | list[ContentPartPayload]
    # Visible-user coordinates remain stable when hidden system or tool messages
    # change raw conversation indices.
    turn_index: int | None = None
    user_position: int | None = None
    # Restore the selected subtree before resolving edits on a non-latest branch.
    branch_view: dict[int, int] | None = None
    request_id: str | None = None
    target: PersistedMessageLocator | None = None
    on_busy: Literal["reject", "clear"] = "reject"


class SlashCommand(BaseModel):
    """Request body for executing a slash command."""

    command: str  # Command name excludes the leading slash.
    args: str = ""  # Unparsed argument text follows the command name.
    language: str = DEFAULT  # The answer is in this language.
    # The line a person typed, when its answer is to stay in the session.
    typed: str = ""


class FileWrite(BaseModel):
    """Request body for writing a file."""

    path: str
    content: str


class FileRename(BaseModel):
    """Request body for renaming/moving a file."""

    old_path: str
    new_path: str


class FileDelete(BaseModel):
    """Request body for deleting a file."""

    path: str


class PageFolderOpen(BaseModel):
    """Request body for a key to the ``folder`` of a page, which ends with a slash;
    empty for the working directory of the creature."""

    folder: str
    session: str | None = None
    creature: str | None = None


class PageFolderReach(BaseModel):
    """Request body for what else a key reads: the files ``paths``, and as many ``views``
    of its page more."""

    paths: list[str] = []
    views: int = Field(default=0, ge=0)


class FileMkdir(BaseModel):
    """Request body for creating a directory."""

    path: str


class ForkMutationPayload(BaseModel):
    """Description of the optional fork-point mutation.

    ``kind`` picks the canned mutator; ``args`` carry mutator-specific
    parameters (validated by the route handler).
    """

    kind: Literal[
        "drop_trailing",
        "edit_user_message",
        "inject_user_message",
        "inject_tool_result",
    ]
    args: dict | None = None


class ForkRequest(BaseModel):
    """Request body for ``POST /sessions/{id}/fork``.

    ``at_turn`` stands for the last event of that turn of ``agent``, in the version
    ``branch`` when it has several.
    """

    at_event_id: int | None = None
    at_turn: int | None = None
    agent: str | None = None
    branch: int | None = None
    mutate: ForkMutationPayload | None = None
    name: str | None = None


class ForkResponse(BaseModel):
    """Response body for a successful fork."""

    session_id: str
    fork_point: int
    path: str
    # What the new session is opened by.
    name: str
    # The machine it goes on at; empty for this computer.
    on_node: str = ""
    # Who was in the team at that place, or may have been, and is not in the branch,
    # for the first session does not know enough of them.
    missing: list[str] = Field(default_factory=list)
    # The machines whose files of the team are gone.
    machines_missing: list[str] = Field(default_factory=list)

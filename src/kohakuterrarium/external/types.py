"""Value types shared by ``ExternalCreature`` subclasses and their host.

The interface vocabulary is fixed: a subclass declares the subset it
implements in ``ExternalCreature.interfaces``; ``converse`` is required.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from kohakuterrarium.llm.message import FilePart, ImagePart

INTERFACES: frozenset[str] = frozenset(
    {
        "converse",
        "system_prompt",
        "tools",
        "subagents",
        "triggers",
        "steer",
        "plugin_hooks",
        "approvals",
        "interrupt",
        "resume",
        "fork",
        "model",
        "usage",
        "activity",
        "thoughts",
        "images",
        "compaction",
        "history_edit",
    }
)

REQUIRED_INTERFACES: frozenset[str] = frozenset({"converse"})

HOOKS_BY_INTERFACE: dict[str, tuple[str, ...]] = {
    "steer": ("steer",),
    "interrupt": ("interrupt_turn",),
    "resume": ("harness_state", "restore_harness"),
    "fork": ("harness_place", "fork_harness"),
    "model": ("set_model",),
    "history_edit": ("regenerate_last_response", "edit_and_rerun", "rewind_to"),
}


@dataclass(frozen=True)
class ExternalInput:
    """One input delivered to a harness turn or steer call.

    ``text`` is what the harness should read: KT's formatted event text, or the
    raw message text when the subclass declares ``triggers``. ``kind`` is the
    KT event type (``user_input``, ``channel_message``, ``trigger``, ...).
    ``images`` carry their bytes, as ``data:`` URLs. ``files`` are the files, and the
    pictures of a subclass without ``images``, that ``text`` names with their place.
    """

    text: str
    kind: str = "user_input"
    images: tuple[ImagePart, ...] = ()
    source: str = ""
    channel: str = ""
    sender: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    files: tuple[FilePart | ImagePart, ...] = ()


@dataclass(frozen=True)
class ExternalTool:
    """A KT tool or sub-agent offered to the harness as a callable."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ExternalToolResult:
    """The outcome of a KT tool or sub-agent run through the host."""

    text: str
    images: tuple[ImagePart, ...] = ()
    is_error: bool = False
    job_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HookDecision:
    """KT plugin verdict for a harness built-in tool call."""

    action: Literal["allow", "deny", "modify"]
    args: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    # The user was asked about this very call and said yes.
    agreed: bool = False

    @property
    def allowed(self) -> bool:
        return self.action != "deny"


@dataclass(frozen=True)
class ApprovalOption:
    """One choice offered by ``ExternalHost.request_approval``.

    ``kind`` is what it means for a tool call, as ACP names it: ``allow_once``,
    ``allow_always``, ``reject_once`` or ``reject_always``.
    """

    id: str
    label: str = ""
    style: str = "secondary"
    kind: str = ""


def check_interfaces(cls: type, declared: frozenset[str]) -> None:
    """Reject unknown names, a missing ``converse``, or declared hooks left unimplemented.

    Raises:
        TypeError: The class does not satisfy its declaration.
    """
    unknown = declared - INTERFACES
    if unknown:
        raise TypeError(
            f"{cls.__name__} declares unknown interfaces {sorted(unknown)}; "
            f"known: {sorted(INTERFACES)}"
        )
    missing = REQUIRED_INTERFACES - declared
    if missing:
        raise TypeError(f"{cls.__name__} must declare {sorted(missing)}")
    base = _external_base(cls)
    for interface in sorted(declared):
        for hook in HOOKS_BY_INTERFACE.get(interface, ()):
            if getattr(cls, hook, None) is getattr(base, hook, None):
                raise TypeError(
                    f"{cls.__name__} declares {interface!r} but does not "
                    f"implement {hook}()"
                )


def _external_base(cls: type) -> type:
    """The ``ExternalCreature`` class in ``cls``'s MRO."""
    for klass in cls.__mro__:
        if klass.__dict__.get("is_external_creature_base"):
            return klass
    return cls


def is_guest(creature: Any) -> bool:
    """Whether ``creature`` (or its agent) is the seat of an agent outside KT."""
    agent = getattr(creature, "agent", creature)
    return getattr(agent, "is_guest", False) is True

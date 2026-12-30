"""Typed exception hierarchy for the public Python API.

Every error the framework raises on a programmatic surface derives from
:class:`KTError`, so callers can catch one base class::

    try:
        agent = await Agent.build("@kt-biome/creatures/general")
    except kohakuterrarium.errors.KTError as e:
        ...

Many subclasses also derive from their historical built-in exception
(``FileNotFoundError``, ``ValueError``, or ``TimeoutError``), preserving
existing ``except`` handlers during migration to the typed hierarchy.

This module is the dependency root and must not import from
``kohakuterrarium``.
"""

from typing import Any


class KTError(Exception):
    """Base class for every KohakuTerrarium error."""


class InstallNotWholeError(KTError, ImportError):
    """A library that KohakuTerrarium needs is missing or does not fit.

    The message names it and the command that repairs the install.
    """


def error_text(exc: BaseException) -> str:
    """What an error says, for a person; ``str`` of a ``KeyError`` is its repr."""
    if type(exc).__str__ is KeyError.__str__ and len(exc.args) == 1:
        return str(exc.args[0])
    return str(exc)


# ---------------------------------------------------------------------------
# Request failures mapped to HTTP status codes by the API adapter.
# ---------------------------------------------------------------------------


class NotFoundError(KTError, KeyError):
    """A named session, agent, artifact, or target does not exist."""

    def __str__(self) -> str:
        # Bypass KeyError's quoted representation to preserve raw error details.
        return Exception.__str__(self)


class ArtifactDeletedError(NotFoundError):
    """The user deleted this file of a session."""


class InvalidRequestError(KTError, ValueError):
    """A request operation received unsupported arguments."""


class ConflictError(KTError):
    """The operation conflicts with existing state."""


class EndedMeanwhileError(ConflictError):
    """A start or a resume ended because its session was stopped or deleted (``how``)."""

    def __init__(self, how: str, what: str = "The session") -> None:
        super().__init__(f"{what} was {how} meanwhile")
        self.how = how


class ChannelRenameError(ConflictError):
    """A live channel rename conflicts with the session state."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

    def payload(self) -> dict[str, str]:
        return {"code": self.code, "detail": str(self)}


class WorkspaceMoveError(ConflictError):
    """A session workspace move was refused or is still in progress."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

    def payload(self) -> dict[str, str]:
        return {"code": self.code, "detail": str(self)}


class WorkspaceFileError(KTError):
    """A file of a creature or a work folder cannot be used as asked.

    ``code`` is one of ``invalid``, ``outside``, ``missing``, ``directory``,
    ``not_a_folder``, ``exists``, ``denied``, ``too_large``, ``binary``,
    ``no_space``, ``refused`` (this computer cannot read or write it now), ``failed``,
    ``remote`` (its machine cannot do this), ``away`` (its machine is not connected)
    or ``not_running``.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

    def payload(self) -> dict[str, str]:
        return {"code": self.code, "detail": str(self)}


class ComputerRefusedError(KTError, OSError):
    """This computer refused a file that KT needs, with a sentence for the user.

    ``code`` is one of ``no_space``, ``denied``, ``held``, ``read_only``,
    ``no_drive``, ``broken``, ``gone``, ``no_locks``, ``in_cloud``, ``too_long`` or
    ``bad_name``, see :mod:`kohakuterrarium.utils.file.computer`, or ``too_deep`` of a
    folder that Windows starts no program in.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class NoHomeError(KTError, OSError):
    """KT has no folder of its own to write in; ``KT_CONFIG_DIR`` names one."""


class UnansweredError(KTError, ConnectionError):
    """A ``machine`` gave no answer, so it is not known whether something was done.

    ``code`` says which question it was and why, see
    :mod:`kohakuterrarium.terrarium.service.node.unanswered`.
    """

    def __init__(self, message: str, *, code: str, machine: str) -> None:
        super().__init__(message)
        self.code = code
        self.machine = machine

    def payload(self) -> dict[str, str]:
        return {"code": self.code, "detail": str(self), "machine": self.machine}


class PluginToolConflictError(ConflictError, ValueError):
    """A plugin contributed a tool whose name is already taken."""


class HistoryMutationConflictError(ConflictError):
    """A history edit, regenerate, or rewind cannot run in the current state.

    ``code`` names the obstacle (for example ``turn_active`` or
    ``jobs_running``) so clients can explain or resolve it; ``data`` carries
    structured details such as the jobs that are still running.
    """

    def __init__(self, message: str, *, code: str, data: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = dict(data or {})

    def detail(self) -> dict:
        """Return the API ``detail`` body: code, message, and structured data."""
        return {"code": self.code, "message": str(self), **self.data}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


class ConfigError(KTError, ValueError):
    """Agent or terrarium configuration is invalid."""


class ConfigNotFoundError(ConfigError, FileNotFoundError):
    """An agent or terrarium config path or package reference was not found."""


class ClosedPathError(ConfigError, PermissionError):
    """A creature's config names a file that is not open to its account."""


# ---------------------------------------------------------------------------
# Packages
# ---------------------------------------------------------------------------


class PackageError(KTError, RuntimeError):
    """Base class for package-system errors."""


class PackageLibrariesError(PackageError):
    """A package is in place, but the Python libraries it needs could not be installed."""

    def __init__(self, message: str, *, package: str = "") -> None:
        super().__init__(message)
        self.package = package


class LibraryVersionError(PackageError):
    """A package needs a Python library in a version that this KT cannot have."""


class PackageRefError(PackageError, ValueError):
    """A package reference is malformed or escapes its package root."""


class PackageNotInstalledError(PackageError, FileNotFoundError):
    """An ``@<package>/...`` reference names a package that isn't installed."""


class PackagePathNotFoundError(PackageError, FileNotFoundError):
    """The package exists but the referenced sub-path doesn't."""


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------


class LLMError(KTError):
    """LLM provider construction or call failure."""


class ResponseStreamError(LLMError):
    """A submitted response failed or ended without confirmed completion."""

    _MESSAGES = {
        "response_unconfirmed": "The response stream ended without a completion confirmation.",
        "response_failed": "The provider reported that the response failed.",
        "response_incomplete": "The provider reported that the response is incomplete.",
    }

    # Text streamed before the failure stays in the conversation.
    keep_text = True

    def __init__(
        self, code: str = "response_unconfirmed", *, context_overflow: bool = False
    ) -> None:
        if code not in self._MESSAGES:
            raise ValueError(f"Unknown response stream outcome: {code}")
        super().__init__(self._MESSAGES[code])
        self.code = code
        # The provider refused the request for its length before any output.
        self.context_overflow = context_overflow

    @property
    def response_outcome(self) -> dict[str, str]:
        outcome = {
            "response_unconfirmed": "unknown",
            "response_failed": "failed",
            "response_incomplete": "incomplete",
        }[self.code]
        return {"code": self.code, "outcome": outcome, "retry_safety": "no_retry"}


class ForeignAnswerError(LLMError):
    """What answered at the address of a model's service is not the answer of one.

    ``body`` is what came, parsed when it was JSON; ``status_code`` the code of an
    error that the service put into an answer it called good.
    """

    def __init__(
        self, address: str, body: object = "", status_code: int | None = None
    ) -> None:
        came = " ".join(str(body).split())[:200] if body else "nothing"
        super().__init__(f"No model answered at {address}. It sent: {came}")
        self.address = address
        self.body = body
        self.status_code = status_code


class UnreadableAnswerError(LLMError):
    """A model's service sent something in its answer that is not in its format.

    ``body`` is the beginning of what it sent, without keys.
    """

    def __init__(self, address: str, body: str) -> None:
        super().__init__(
            f"The model service at {address} sent an answer that cannot be read. "
            f"It sent: {body or 'nothing'}"
        )
        self.address = address
        self.body = body


class UnusableResponseError(LLMError):
    """The provider answered with nothing the turn may use, or declined to answer.

    ``reason`` is the provider's stop reason or error code, and ``category`` the
    policy area of a declined request when the provider names one. ``declined``
    says that it was declined.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: str,
        category: str = "",
        context_overflow: bool = False,
        keep_text: bool = False,
        declined: bool = False,
    ) -> None:
        super().__init__(message)
        self.declined = declined
        self.reason = reason
        self.category = category
        # Text streamed before the end stays in the conversation.
        self.keep_text = keep_text
        # The context window was full before the model wrote an answer.
        self.context_overflow = context_overflow

    @property
    def response_outcome(self) -> dict[str, str]:
        return {
            "code": "response_unusable",
            "outcome": "unusable",
            "reason": self.reason,
            "retry_safety": "no_retry",
        }


class CutCallError(UnusableResponseError):
    """The output limit cut an answer while the model wrote a tool call.

    No call of that answer has run. ``tool`` is the name of the call, ``size`` the number
    of characters of its arguments; ``start`` and ``end`` are pieces of them.
    """

    _PIECE = 500

    def __init__(self, model: str, reason: str, tool: str, arguments: str) -> None:
        self.tool = tool
        self.size = len(arguments)
        self.start = arguments[: self._PIECE]
        self.end = arguments[self._PIECE :][-self._PIECE :]
        super().__init__(
            f"{model} reached its output limit inside a call of {tool or 'a tool'}, "
            f"after {self.size} characters of arguments.",
            reason=reason,
            keep_text=True,
        )

    @property
    def response_outcome(self) -> dict[str, Any]:
        cut = {name: getattr(self, name) for name in ("tool", "size", "start", "end")}
        return {**super().response_outcome, "cut_call": cut}


class CutThoughtError(UnusableResponseError):
    """The output limit cut an answer before its first word or call: all of it was
    thinking."""


class MediaReferenceError(LLMError):
    """Required local media could not be prepared for a provider request."""


class LLMNotConfiguredError(LLMError, ValueError):
    """No usable LLM could be resolved from the available configuration."""


class ProviderMissingError(LLMNotConfiguredError):
    """The provider of a saved model preset is gone."""


class NoModelYetError(LLMNotConfiguredError):
    """Nobody has connected a model to this KohakuTerrarium so far."""


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


class SessionError(KTError):
    """Session persistence or resume failure."""


class SessionNotResumableError(SessionError, ValueError):
    """A session cannot be resumed because its metadata is invalid or missing."""


class SessionDamagedError(SessionNotResumableError, ConflictError):
    """The file of a session is damaged.

    ``damage`` is ``repairable`` when a resume makes a session of what is left, else
    ``unreadable``.
    """

    def __init__(self, message: str, *, damage: str) -> None:
        super().__init__(message)
        self.damage = damage

    def payload(self) -> dict[str, str]:
        return {
            "code": "session_damaged",
            "detail": str(self),
            "damage": self.damage,
        }


class GraphManifestError(SessionNotResumableError):
    """A live-graph manifest is malformed or cannot be used."""

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class GraphManifestVersionError(GraphManifestError):
    """A live-graph manifest uses an unsupported schema version."""

    def __init__(self, version: object) -> None:
        super().__init__(
            f"Unsupported live-graph manifest version: {version!r}",
            field="version",
        )
        self.version = version


class GraphManifestPersistenceError(GraphManifestError):
    """A live-graph manifest could not be read or written."""

    def __init__(self, message: str, *, applied: bool = False) -> None:
        super().__init__(message)
        self.applied = applied


class SessionNotFoundError(SessionError, NotFoundError, FileNotFoundError):
    """A named session does not exist on disk or in the engine."""


class SessionLockedError(SessionError, ConflictError, RuntimeError):
    """A writer already holds the session file lock.

    A second writer is rejected because concurrent writers can overwrite
    conversation snapshots and collide on event counters. Read-only access
    does not acquire this lock.
    """

    def __init__(self, message: str, holder_pid: int | None = None) -> None:
        super().__init__(message)
        self.holder_pid = holder_pid


class HeldUpError(KTError, RuntimeError):
    """Code of a package that held up everything else in KT and was ended for it.

    It ran for ``seconds`` without an ``await``; ``place`` is the line it was at.
    """

    def __init__(self, seconds: float, place: str = "") -> None:
        at = f" at {place}" if place else ""
        super().__init__(
            f"its code ran for {seconds:.0f} s without an `await`{at}. Nothing else in "
            "KT could go on meanwhile, so KT ended it. Long work belongs behind "
            "`await`, for example `await asyncio.to_thread(function)`"
        )
        self.seconds, self.place = seconds, place


class PluginBlockError(Exception):
    """Block a tool or sub-agent call and expose the reason as its result."""

    refused = True


class GuardFailedError(PluginBlockError):
    """The guard ``plugin`` could not check a call, which is refused for that."""

    def __init__(self, plugin: str, error: str) -> None:
        super().__init__(
            f"The plugin {plugin} failed while it checked this call, so the call was "
            f"refused: {error}\nThis is a fault of {plugin} itself, not a judgement "
            "about the call. Trying again or another way round does not help until the "
            f"user repairs {plugin} or switches it off; the user sees a warning about "
            "it. Tell the user what you cannot do meanwhile. You will be told when "
            "calls go through again."
        )
        self.plugin, self.error = plugin, error


class ProjectsFileError(KTError, RuntimeError):
    """The saved projects file cannot be read; it is left untouched."""

    def __init__(self, message: str, *, path: str = "") -> None:
        super().__init__(message)
        self.path = path


# ---------------------------------------------------------------------------
# MCP
# ---------------------------------------------------------------------------


class MCPError(KTError):
    """An MCP server entry or connection failed."""


class MCPConfigError(MCPError, ConfigError):
    """An MCP server entry is invalid or names an unset environment variable."""


class MCPConnectionError(MCPError, ConnectionError):
    """An MCP server could not be reached or rejected the handshake.

    ``server``, ``url`` and ``status`` identify the failing server, its
    displayed URL (no query string or credentials) and the HTTP status.
    """

    def __init__(
        self,
        message: str,
        *,
        server: str = "",
        url: str = "",
        status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.server = server
        self.url = url
        self.status = status


class MCPCommandNotFoundError(MCPConnectionError, FileNotFoundError):
    """A stdio MCP server's command could not be started."""


class MCPToolError(MCPError):
    """A tool of an MCP server failed; the text is what the server said."""


class MCPTimeoutError(MCPConnectionError, TimeoutError):
    """An MCP server did not finish the handshake within its connect timeout."""


# ---------------------------------------------------------------------------
# Turn execution
# ---------------------------------------------------------------------------


class TurnError(KTError):
    """A turn failed because of an unrecoverable provider or tool error."""


class TurnTimeoutError(TurnError, TimeoutError):
    """A turn exceeded its ``timeout=`` budget and was cancelled."""


class FlowStoppedError(TurnError):
    """A person stopped a creature, and with it the flow it was a step of.

    Neither ``|`` nor ``*`` of :mod:`kohakuterrarium.compose` answers it.
    """


class NotDoneError(TurnError):
    """A repeated flow used up its rounds; ``last`` is what the last one returned."""

    def __init__(self, message: str, *, last: object = None) -> None:
        super().__init__(message)
        self.last = last


class AgentNotRunningError(KTError, RuntimeError):
    """An operation needed a started agent but it isn't running."""


class WrongLoopError(KTError, RuntimeError):
    """An agent was asked for a turn from another event loop than the one it runs in."""


class ShutdownIncompleteError(KTError, TimeoutError):
    """``Agent.stop`` returned before every tracked task settled cooperatively.

    ``report`` is the ``ShutdownReport`` describing forced and abandoned work.
    """

    def __init__(self, report: object) -> None:
        self.report = report
        abandoned = getattr(report, "abandoned", ())
        forced = getattr(report, "forced", False)
        stage = getattr(report, "expired_stage", None)
        super().__init__(
            "Agent shutdown did not settle"
            f" (deadline expired at {stage or 'n/a'}, forced={forced},"
            f" abandoned={list(abandoned)})"
        )


class ConversationSealedError(KTError, RuntimeError):
    """A write reached a conversation that an incomplete shutdown sealed."""


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


class RendererUnavailable(KTError, RuntimeError):
    """No attached output can render the requested widget renderer."""


# ---------------------------------------------------------------------------
# External creatures
# ---------------------------------------------------------------------------


class ExternalCreatureError(KTError):
    """Base class for failures specific to externally driven creatures."""


class ExternalCreatureUnsupportedError(
    ExternalCreatureError, ConflictError, ValueError
):
    """The operation needs an interface this external creature does not implement."""


class ExternalBackendBindingError(ExternalCreatureError, LLMNotConfiguredError):
    """A backend bound to an external creature class was used outside that binding.

    Raised when a bound backend is asked to act as a model, or when a creature
    is built with a model its class cannot run.
    """


class ModelSelectionRestrictedError(ExternalBackendBindingError):
    """A backend's ``exclusive_models`` or ``locked_creature`` flag refuses a model.

    Raised by every model switch before anything changes.
    """

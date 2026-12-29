"""Laboratory version + Hello/Welcome/Reject handshake.

The laboratory version says what a machine's laboratory can do. It is separate
from the KohakuTerrarium version: a worker fits a host whose laboratory is as new
as its own or newer.

The handshake sequence on every client connection is:

    client → host : Hello (carries auth token + client identity)
    host → client : Welcome (carries assigned client_id) on success
                    Reject (carries reason) on failure

After Welcome, both sides exchange Send / Broadcast / Heartbeat /
Control envelopes using NodeId addressing.
"""

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuvault import DataPacker

from kohakuterrarium.laboratory._internal.envelope import (
    Envelope,
    EnvelopeKind,
)

_PACKER = DataPacker("msgpack")
"""Process-wide msgpack codec for the inner payload of handshake envelopes."""


LAB_PROTOCOL_VERSION = "1.1"
"""The laboratory version of this machine, ``major.minor``.

It goes up when a worker comes to need something that older hosts lack.
"""

MESSAGE_IDS_SINCE = "1.1"
"""From this laboratory version on a worker takes a message sent twice only once."""

_SERVICES_SINCE_1_1 = frozenset(
    {"terrarium.directory", "terrarium.group", "terrarium.node", "terrarium.team"}
)

SEGMENTED_SESSIONS_SINCE = "1.1"
"""From this laboratory version on a worker reads the session files of this one."""

SHARED_PATHS_SINCE = "1.1"
"""From this laboratory version on a worker sends each branch path of a page once."""

STAYS_OFF_SINCE = "1.1"
"""From this laboratory version on a worker stays off when the user disconnects it."""

LEFT = "left"
"""Why a host refuses a paired machine that said it leaves: its pairing is over."""

HOST_NODE_ID = "_host"
"""Sentinel NodeId for the host. Both sides know this convention.

Used before a client has been assigned its own NodeId (during the
Hello handshake) and to address the host in cluster-level control
messages.
"""


class ProtocolError(ValueError):
    """Raised when an envelope or handshake payload violates the protocol."""


class BadNameError(ProtocolError):
    """Raised for a Hello under a name that no machine can have."""


class OtherHostError(Exception):
    """What answers at the address is not the host this machine was paired with."""


def is_node_name(name: str) -> bool:
    """Whether a worker may carry ``name``.

    Names beginning with an underscore belong to the framework, and an address
    with a scheme (``channel://``) is not the name of a node.
    """
    return (
        name == name.strip() != ""
        and not name.startswith("_")
        and "://" not in name
        and name.isprintable()
    )


def host_can_serve(worker: str, host: str = LAB_PROTOCOL_VERSION) -> bool:
    """Whether a host's laboratory is at least as new as a worker's."""
    try:
        return _numbers(worker) <= _numbers(host)
    except ValueError:
        return False


def stays_off(worker: str) -> bool:
    """Whether a worker of this laboratory version stays off when it is disconnected."""
    return host_can_serve(STAYS_OFF_SINCE, worker)


def may_answer(worker: str, namespace: str) -> bool:
    """Whether a worker of this laboratory version may answer a request to ``namespace``.

    One older than 1.1 says nothing when it does not have a service.
    """
    return namespace not in _SERVICES_SINCE_1_1 or not host_can_serve(worker, "1.0")


def too_old(node: str) -> str:
    """What to tell a person when a machine does not know what it is asked for."""
    where = "on the host" if node == HOST_NODE_ID else f"on machine {node!r}"
    return (
        f"KohakuTerrarium {where} is too old for this. Update it there with "
        "`kt self-update`, then start it again."
    )


def pack_heartbeat(now: float) -> bytes:
    """The payload of a heartbeat of a client whose clock says ``now``."""
    return _PACKER.pack({"now": now})


def heartbeat_time(payload: bytes) -> float | None:
    """What the clock of the client said; None for one that does not say."""
    try:
        data = _PACKER.unpack(payload, 0) if payload else None
    except (ValueError, TypeError):
        return None
    return _time_in(data) if isinstance(data, dict) else None


def _time_in(data: dict[str, Any]) -> float | None:
    now = data.get("now")
    return float(now) if isinstance(now, (int, float)) and math.isfinite(now) else None


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


LONGEST_NAME = 128
"""How many signs the name of a worker may have."""

# The same for the other texts of a Hello, and how many capabilities it may name.
_LONGEST = {
    "protocol_version": 32,
    "framework_version": 64,
    "token": 4096,
    "instance": 128,
    "machine": 128,
    "pairing": 64,
    "nonce": 128,
}
_MOST_CAPABILITIES = 64


def _text_in(data: dict[str, Any], key: str) -> str:
    """One text of a Hello, empty when it says nothing. No error repeats what it was."""
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProtocolError(f"Hello.{key} must be a string")
    if len(value) > _LONGEST[key] or not value.isprintable():
        raise ProtocolError(f"Hello.{key} is too long or has signs that no text has")
    return value


def _name_in(data: dict[str, Any]) -> str:
    name = data["client_name"]
    if not isinstance(name, str):
        raise ProtocolError("Hello.client_name must be a string")
    if len(name) > LONGEST_NAME or not name.isprintable():
        raise BadNameError(
            f"the name of a worker has at most {LONGEST_NAME} signs, all in one line"
        )
    return name


@dataclass(frozen=True)
class HelloPayload:
    """Client → host handshake payload.

    Attributes:
        protocol_version: Laboratory version of the client.
        framework_version: KohakuTerrarium version, only shown to people.
        client_name: Human-readable client identifier from
            :class:`~kohakuterrarium.laboratory.config.ClientConfig`.
        token: Shared cluster token. Validated by host's
            :class:`TokenAuth` against the configured expected token.
        capabilities: Strings the client advertises (e.g. ``["gpu"]``).
        instance: Random key of the running client process, the same on every
            connection it makes. Empty when the client sends none.
        private: Whether nobody can read the connection where it leaves the client;
            None when the client does not say.
        machine: Id of the computer of the client, the same at every start. Empty
            when the client sends none.
        now: What the clock of the client says, in seconds since 1970; None when the
            client does not say.
        again: Whether the user of that computer wants to join again after the
            client was disconnected at the host.
        pairing: Id of the pairing of a machine that has a key of its own; its
            ``token`` is empty then. Empty for one that shows a token.
        nonce: The random number the host is to sign, of a paired machine.
    """

    protocol_version: str
    framework_version: str
    client_name: str
    token: str
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    instance: str = ""
    private: bool | None = None
    machine: str = ""
    now: float | None = None
    again: bool = False
    pairing: str = ""
    nonce: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for embedding in an envelope payload."""
        paired = {"pairing": self.pairing, "nonce": self.nonce} if self.pairing else {}
        return {
            **paired,
            "protocol_version": self.protocol_version,
            "framework_version": self.framework_version,
            "client_name": self.client_name,
            "token": self.token,
            "capabilities": list(self.capabilities),
            "instance": self.instance,
            "private": self.private,
            "machine": self.machine,
            "now": self.now,
            "again": self.again,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HelloPayload":
        """Parse from a dict; raises :class:`ProtocolError` for a field that is missing,
        too long or of another type."""
        required = (
            "protocol_version",
            "framework_version",
            "client_name",
            "token",
        )
        missing = [k for k in required if k not in data]
        if missing:
            raise ProtocolError(f"Hello missing required fields: {missing}")
        name = _name_in(data)
        for key in required:
            if not isinstance(data[key], str):
                raise ProtocolError(f"Hello.{key} must be a string")
        capabilities_raw = data.get("capabilities", [])
        if not isinstance(capabilities_raw, list):
            raise ProtocolError(
                f"Hello.capabilities must be a list, got "
                f"{type(capabilities_raw).__name__}"
            )
        if len(capabilities_raw) > _MOST_CAPABILITIES or not all(
            isinstance(one, str) and len(one) <= LONGEST_NAME and one.isprintable()
            for one in capabilities_raw
        ):
            raise ProtocolError("Hello.capabilities must be a few short words")
        return cls(
            protocol_version=_text_in(data, "protocol_version"),
            framework_version=_text_in(data, "framework_version"),
            client_name=name,
            token=_text_in(data, "token"),
            capabilities=tuple(capabilities_raw),
            instance=_text_in(data, "instance"),
            private=None if data.get("private") is None else bool(data["private"]),
            machine=_text_in(data, "machine"),
            now=_time_in(data),
            again=data.get("again") is True,
            pairing=_text_in(data, "pairing"),
            nonce=_text_in(data, "nonce"),
        )


@dataclass(frozen=True)
class WelcomePayload:
    """Host → client handshake-success payload.

    Sent in response to a valid Hello.

    Attributes:
        protocol_version: Laboratory version of the host.
        framework_version: KohakuTerrarium version, only shown to people.
        host_node_id: Host's NodeId (typically :data:`HOST_NODE_ID`).
        assigned_client_id: NodeId the host has assigned to this client.
            May equal the client's requested name, or may be uniquified
            on name conflicts.
        supported_verbs: L4 verbs supported by the host.
        cluster_info: Free-form extensible metadata (other nodes,
            capabilities, etc.).
    """

    protocol_version: str
    framework_version: str
    host_node_id: str
    assigned_client_id: str
    supported_verbs: tuple[str, ...]
    cluster_info: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "framework_version": self.framework_version,
            "host_node_id": self.host_node_id,
            "assigned_client_id": self.assigned_client_id,
            "supported_verbs": list(self.supported_verbs),
            "cluster_info": dict(self.cluster_info),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WelcomePayload":
        required = (
            "protocol_version",
            "framework_version",
            "host_node_id",
            "assigned_client_id",
        )
        missing = [k for k in required if k not in data]
        if missing:
            raise ProtocolError(f"Welcome missing required fields: {missing}")
        for key in required:
            if not isinstance(data[key], str):
                raise ProtocolError(
                    f"Welcome.{key} must be a string, got "
                    f"{type(data[key]).__name__}"
                )
        verbs_raw = data.get("supported_verbs", [])
        if not isinstance(verbs_raw, list):
            raise ProtocolError(
                f"Welcome.supported_verbs must be a list, got "
                f"{type(verbs_raw).__name__}"
            )
        info_raw = data.get("cluster_info", {})
        if not isinstance(info_raw, dict):
            raise ProtocolError(
                f"Welcome.cluster_info must be a dict, got "
                f"{type(info_raw).__name__}"
            )
        return cls(
            protocol_version=data["protocol_version"],
            framework_version=data["framework_version"],
            host_node_id=data["host_node_id"],
            assigned_client_id=data["assigned_client_id"],
            supported_verbs=tuple(str(v) for v in verbs_raw),
            cluster_info=dict(info_raw),
        )


@dataclass(frozen=True)
class RejectPayload:
    """Host → client handshake-failure payload.

    Sent in response to an invalid Hello (auth failure, protocol mismatch,
    name conflict, …), and with ``"disconnected"`` or ``"removed"`` to a connected client
    that the user disconnects or removes. The connection should be closed after sending.

    Attributes:
        reason: Short, machine-readable category. Conventional values:
            ``"protocol_mismatch"``, ``"auth_failed"``, ``"invalid_name"``,
            ``"name_conflict"``, ``"blocked"``, ``"disconnected"``, ``"removed"``,
            ``"left"``.
        detail: Human-readable details for logging.
    """

    reason: str
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RejectPayload":
        if "reason" not in data:
            raise ProtocolError("Reject missing required field: reason")
        if not isinstance(data["reason"], str):
            raise ProtocolError(
                f"Reject.reason must be a string, got "
                f"{type(data['reason']).__name__}"
            )
        detail = data.get("detail", "")
        if not isinstance(detail, str):
            raise ProtocolError(
                f"Reject.detail must be a string, got " f"{type(detail).__name__}"
            )
        return cls(reason=data["reason"], detail=detail)


def build_hello(
    payload: HelloPayload,
    *,
    stream_id: int = 0,
    seq: int = 0,
) -> Envelope:
    """Build a HELLO envelope wrapping a :class:`HelloPayload`.

    ``from_node`` is the client's pre-assignment identifier (its
    configured ``client_name``); ``to_node`` is :data:`HOST_NODE_ID`.
    """
    return Envelope(
        from_node=payload.client_name,
        to_node=HOST_NODE_ID,
        kind=EnvelopeKind.HELLO,
        stream_id=stream_id,
        seq=seq,
        payload=_PACKER.pack(payload.to_dict()),
    )


def parse_hello(env: Envelope) -> HelloPayload:
    """Extract a :class:`HelloPayload` from a HELLO envelope.

    Raises :class:`ProtocolError` if the envelope is not a HELLO or if
    its payload is not a valid Hello body.
    """
    if env.kind is not EnvelopeKind.HELLO:
        raise ProtocolError(f"expected HELLO envelope, got {env.kind.value}")
    return _parse_payload(env, HelloPayload)


def build_welcome(
    payload: WelcomePayload,
    *,
    to_node: str,
    stream_id: int = 0,
    seq: int = 0,
) -> Envelope:
    """Build a WELCOME envelope wrapping a :class:`WelcomePayload`."""
    return Envelope(
        from_node=payload.host_node_id,
        to_node=to_node,
        kind=EnvelopeKind.WELCOME,
        stream_id=stream_id,
        seq=seq,
        payload=_PACKER.pack(payload.to_dict()),
    )


def parse_welcome(env: Envelope) -> WelcomePayload:
    """Extract a :class:`WelcomePayload` from a WELCOME envelope."""
    if env.kind is not EnvelopeKind.WELCOME:
        raise ProtocolError(f"expected WELCOME envelope, got {env.kind.value}")
    return _parse_payload(env, WelcomePayload)


def build_reject(
    payload: RejectPayload,
    *,
    to_node: str,
    stream_id: int = 0,
    seq: int = 0,
) -> Envelope:
    """Build a CONTROL envelope carrying a Reject payload.

    Rejects ride on CONTROL (rather than WELCOME) so an observer can
    distinguish handshake success vs failure at envelope kind alone.
    """
    body = {"control": "reject", **payload.to_dict()}
    return Envelope(
        from_node=HOST_NODE_ID,
        to_node=to_node,
        kind=EnvelopeKind.CONTROL,
        stream_id=stream_id,
        seq=seq,
        payload=_PACKER.pack(body),
    )


def parse_reject(env: Envelope) -> RejectPayload:
    """Extract a :class:`RejectPayload` from a CONTROL envelope.

    The envelope must carry a body with ``control == "reject"`` to be
    treated as a reject; otherwise raises :class:`ProtocolError`.
    """
    if env.kind is not EnvelopeKind.CONTROL:
        raise ProtocolError(f"expected CONTROL envelope, got {env.kind.value}")
    body = _decode_payload(env)
    if body.get("control") != "reject":
        raise ProtocolError(
            f"CONTROL envelope is not a reject " f"(control={body.get('control')!r})"
        )
    payload = {k: v for k, v in body.items() if k != "control"}
    return RejectPayload.from_dict(payload)


def _decode_payload(env: Envelope) -> dict[str, Any]:
    """Decode envelope.payload as msgpack; raises ProtocolError on bad input."""
    try:
        body = _PACKER.unpack(env.payload, 0)
    except (ValueError, TypeError) as exc:
        raise ProtocolError(f"envelope payload is not valid msgpack: {exc}") from exc
    if not isinstance(body, dict):
        raise ProtocolError(
            f"envelope payload must be a msgpack map, " f"got {type(body).__name__}"
        )
    return body


def _parse_payload(env: Envelope, cls):
    """Decode an envelope payload into the requested payload class."""
    return cls.from_dict(_decode_payload(env))


__all__ = [
    "BadNameError",
    "HOST_NODE_ID",
    "HelloPayload",
    "LAB_PROTOCOL_VERSION",
    "LEFT",
    "LONGEST_NAME",
    "MESSAGE_IDS_SINCE",
    "SHARED_PATHS_SINCE",
    "OtherHostError",
    "ProtocolError",
    "RejectPayload",
    "WelcomePayload",
    "build_hello",
    "build_reject",
    "build_welcome",
    "host_can_serve",
    "is_node_name",
    "parse_hello",
    "parse_reject",
    "parse_welcome",
    "stays_off",
]

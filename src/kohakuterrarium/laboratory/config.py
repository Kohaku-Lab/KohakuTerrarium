"""Immutable configuration for Laboratory hosts and clients."""

from dataclasses import dataclass, field

# How long one APP request waits for its response unless the caller says otherwise.
DEFAULT_REQUEST_TIMEOUT_SECONDS = 30.0
# Building a creature may fetch credentials and load modules first.
SPAWN_TIMEOUT = 120.0


@dataclass(frozen=True)
class HostConfig:
    """Configure host binding, authentication, liveness, and outbound buffering.

    Without a ``token`` the host listens on its own machine only.
    """

    bind_host: str = "127.0.0.1"
    bind_port: int = 8100
    token: str = ""
    heartbeat_interval_seconds: float = 5.0
    heartbeat_timeout_seconds: float = 15.0
    backpressure_buffer_size: int = 1000


@dataclass(frozen=True)
class ClientConfig:
    """Configure client identity, host connection, liveness, and reconnection.

    ``machine`` is the id of the computer, by which a host knows it under any name.
    """

    client_name: str
    host_url: str
    token: str
    machine: str = ""
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    heartbeat_interval_seconds: float = 5.0
    reconnect_initial_delay_seconds: float = 1.0
    reconnect_max_delay_seconds: float = 30.0
    backpressure_buffer_size: int = 1000

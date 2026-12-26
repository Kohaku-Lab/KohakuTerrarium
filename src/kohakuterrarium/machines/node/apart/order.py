"""What a node process is told when it starts, as one line of JSON on its stdin."""

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from kohakuterrarium.utils.limits import Limits

# Why a node process starts, which decides how it brings its sessions back.
FRESH = "fresh"
AGAIN = "again"
AFTER_CRASH = "after_crash"
# What the host writes before it closes the pipe of a process that is to end. A pipe that
# closes without it was left by a host that is gone.
END = b"end\n"


@dataclass(frozen=True)
class Rights:
    """What the creatures of a node may use, from the account they belong to.

    ``folders`` is a :attr:`FolderScope.given`, None for creatures without limits.
    """

    host_resources: bool = True
    folders: dict[str, Any] | None = None

    @classmethod
    def of(cls, host_resources: bool, limits: Limits | None) -> "Rights":
        """The rights that ``limits`` mean (requires blocking)."""
        return cls(host_resources, None if limits is None else limits.scope.given)


@dataclass(frozen=True)
class NodeOrder:
    """Where the host waits for the process, and what the process works with."""

    session_dir: str
    # Where the host listens, and what the process shows there.
    port: int = 0
    token: str = ""
    data_dir: str | None = None
    rights: Rights = field(default_factory=Rights)
    why: str = FRESH
    # Its boot in run records, and the server whose sessions it brings back.
    boot_id: str = ""
    server_key: str | None = None
    brings_back: bool = False
    # Session files that stay closed, because they ended the node again and again.
    left_out: tuple[str, ...] = ()
    # Whether creatures of other machines can belong to its teams.
    has_peers: bool = False
    log_level: str = "INFO"
    # What other KT processes call it; empty for a name of its own.
    process_name: str = ""
    # The file it logs to, in the log folder.
    log_name: str | None = None

    def to_line(self) -> bytes:
        return json.dumps(asdict(self)).encode("utf-8") + b"\n"

    @classmethod
    def from_line(cls, line: bytes | str) -> "NodeOrder":
        data = json.loads(line)
        rights = Rights(**data.pop("rights"))
        return cls(**{**data, "rights": rights, "left_out": tuple(data["left_out"])})


__all__ = ["AFTER_CRASH", "AGAIN", "END", "FRESH", "NodeOrder", "Rights"]

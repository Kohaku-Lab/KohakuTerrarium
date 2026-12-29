"""Define the structural store surface required by session helpers."""

from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.session.store.joined.names import JoinedNames
from kohakuterrarium.session.vault.library import KVault


class SessionStoreLike(Protocol):
    """Expose the tables and operations required by store helper modules."""

    meta: KVault
    state: KVault
    events: KVault
    channels: KVault
    subagents: KVault
    jobs: KVault
    conversation: KVault
    turn_rollup: KVault
    joined: JoinedNames
    path: str
    artifacts_dir: Path
    read_only: bool
    # The open store whose file this one is a copy of.
    original: Any

    def __init__(self, path: str) -> None: ...
    def flush(self) -> None: ...
    def submit(self, fn: Any, /, *args: Any, **kwargs: Any) -> Any: ...
    def load_meta(self) -> dict[str, Any]: ...

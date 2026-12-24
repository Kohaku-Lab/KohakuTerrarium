"""The rights a user command of a creature runs with."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from typing import Any

from kohakuterrarium.terrarium.service.open_folders import OpenFolders

HERE = "_host"


@dataclass(frozen=True)
class CommandAuthority:
    """Who types into a connection, as the server knows it.

    ``is_operator`` may change every Drive of the engine and is granted by the API
    server alone. The default is an ordinary local user. ``folders`` holds, by machine, where a caller limited to
    some folders may work; ``None`` is a caller without that limit.
    """

    principal: str = "user:local"
    is_operator: bool = False
    folders: Mapping[str, OpenFolders] | None = None

    def identity(self) -> dict[str, Any]:
        """Who types, without the folders."""
        return {"principal": self.principal, "is_operator": self.is_operator}

    @property
    def open_here(self) -> OpenFolders | None:
        """The folders of the machine that runs the command, ``None`` without a limit."""
        if self.folders is None:
            return None
        return self.folders.get(HERE, OpenFolders())

    def on(self, node: str) -> "CommandAuthority":
        """The same rights for a command that runs on ``node``."""
        if self.folders is None:
            return self
        there = self.folders.get(node, OpenFolders())
        return replace(self, folders={HERE: there})

    def to_body(self, node: str) -> dict[str, Any]:
        """The rights as data for ``node``; :meth:`from_body` reads it there."""
        return asdict(self.on(node))

    @classmethod
    def from_body(cls, body: Mapping[str, Any]) -> "CommandAuthority":
        """The rights in a request of the host."""
        folders = body.get("folders")
        return cls(
            principal=str(body.get("principal") or cls.principal),
            is_operator=body.get("is_operator") is True,
            folders=(
                None
                if folders is None
                else {
                    node: OpenFolders.from_body(open_there)
                    for node, open_there in folders.items()
                }
            ),
        )

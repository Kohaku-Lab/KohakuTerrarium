"""The rights a user command of a creature runs with."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CommandAuthority:
    """Who types into a connection, as the server knows it.

    ``is_operator`` is granted by the API server alone. The default is an
    ordinary local user.
    """

    principal: str = "user:local"
    is_operator: bool = False

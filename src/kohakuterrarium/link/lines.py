"""The lines a user gives to an agent outside KT so that it can join."""

from dataclasses import dataclass

from kohakuterrarium.link.client import DEFAULT_URL


@dataclass(frozen=True)
class JoinLines:
    """``join`` is for a machine with KT; ``fetch`` then ``run`` for one with only Python."""

    join: str
    fetch: str
    run: str


def join_lines(code: str, address: str) -> JoinLines:
    """``address``: where the agent reaches the server; ``join`` leaves the usual one out."""
    at = address.rstrip("/")
    named = "" if at == DEFAULT_URL else f" --at {at}"
    return JoinLines(
        join=f"kt-link join {code}{named}",
        fetch=f"curl -fsSO {at}/api/link/kt-link.py",
        run=f"python kt-link.py join {code} --at {at}",
    )

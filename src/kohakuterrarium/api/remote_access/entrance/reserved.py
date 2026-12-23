"""What a paired device may not do: the things kept for the computer itself.

One table. An entry is a method set and a path pattern; ``*`` as method set covers
every method and sockets. Everything that no entry matches is open to a paired device.
The table guards the page and the API. A terminal opened from outside runs as the user
of this computer, and nothing here limits what is typed into it.
"""

import re
from typing import NamedTuple

WRITES = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ANY = frozenset({"*"})


class Reserved(NamedTuple):
    """Requests that only this computer may make, and the subject they belong to."""

    subject: str
    methods: frozenset[str]
    path: re.Pattern[str]


def _entry(subject: str, methods: frozenset[str], path: str) -> Reserved:
    return Reserved(subject, methods, re.compile(path + r"/?"))


RESERVED: tuple[Reserved, ...] = (
    # The switch and the list of devices; a device may ask about itself and leave.
    _entry("remote_access", ANY, r"/api/remote-access(?!/self(/|$))(/.*)?"),
    # Who may log in, and with what.
    _entry("accounts", ANY, r"/api/auth/(admin|users|invitations)(/.*)?"),
    _entry("accounts", ANY, r"/api/auth/register"),
    _entry("accounts", WRITES, r"/api/auth/(me/password|tokens(/.*)?)"),
    _entry("accounts", ANY, r"/api/lab/pairing-tokens(/.*)?"),
    # A ticket is a login that also works at the port behind the entrance.
    _entry("accounts", ANY, r"/api/auth/socket-ticket"),
    # Keys, provider logins, and where requests that carry a key are sent.
    _entry("keys", WRITES, r"/api/settings/keys(/.*)?"),
    _entry("keys", WRITES, r"/api/settings/backends(/[^/]+)?"),
    _entry("keys", WRITES, r"/api/settings/mcp(/[^/]+)?"),
    _entry("keys", WRITES, r"/api/settings/codex-login(-stream)?"),
    _entry("keys", ANY, r"/api/settings/config-files(/.*)?"),
    _entry("keys", WRITES, r"/api/setup/(connect|code|detect|withdraw)"),
    _entry("keys", WRITES, r"/api/app/secret-store"),
    # The program itself.
    _entry("updates", WRITES, r"/api/app/(check|feeds/probe|rollback|settings|update)"),
    _entry("updates", ANY, r"/ws/app/update"),
    _entry("updates", WRITES, r"/api/app/(shims(/.*)?|open-session)"),
)


def reserved_subject(method: str, path: str) -> str | None:
    """The subject that keeps this request at the computer, or None when it is open.

    ``method`` is ``WS`` for a socket.
    """
    for entry in RESERVED:
        if (entry.methods is ANY or method in entry.methods) and entry.path.fullmatch(
            path
        ):
            return entry.subject
    return None


__all__ = ["RESERVED", "Reserved", "reserved_subject"]

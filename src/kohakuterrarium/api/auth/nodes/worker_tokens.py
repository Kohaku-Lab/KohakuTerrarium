"""The tokens workers connect with, and the account each belongs to.

The main token is the one of the operator, or the one this server made. Without
accounts it is the only one; with accounts it belongs to the first administrator,
and an administrator can make one for each other account.
"""

import hmac
import secrets
from pathlib import Path
from typing import Any

from kohakuterrarium.api.auth.accounts.first_admin import active_users, first_admin
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.nodes.scopes import user_data_dir
from kohakuterrarium.laboratory.host_token import save_host_token
from kohakuterrarium.utils.file.private import write_private_text

_FILE = "worker-token"


class UnknownTokenError(LookupError):
    """A token that no account has."""


class NoOwnerError(UnknownTokenError):
    """The main token, while there is no administrator whom it belongs to."""


class WorkerTokens:
    """Finds the account of a worker, and makes new tokens."""

    def __init__(self, state: Any) -> None:
        self._state = state

    @property
    def _accounts(self) -> bool:
        return self._state.auth_config.multi_user_enabled

    def account_of(self, token: str) -> User | None:
        """The account ``token`` belongs to; ``None`` on a server without accounts.

        Raises :class:`UnknownTokenError`. Reads files.
        """
        is_main = _same(token, self._state.lab_token)
        if not self._accounts:
            if is_main:
                return None
            raise UnknownTokenError
        users = active_users()
        if is_main:
            if (first := first_admin(users)) is None:
                raise NoOwnerError
            return first
        for user in users:
            if _same(token, _read(user.id)):
                return user
        raise UnknownTokenError

    def account_of_pairing(self, user_id: int | None) -> User | None:
        """The account a paired machine works for; ``None`` on a server without accounts.

        ``user_id`` is the account that let it in, ``None`` before there were accounts.
        Raises :class:`LookupError` while that account is not there. Reads files.
        """
        if self._accounts:
            return self.owner(user_id)
        if user_id is not None and user_id != getattr(first_admin(), "id", None):
            raise LookupError(f"no account {user_id} while accounts are off")
        return None

    @staticmethod
    def main_account() -> int | None:
        """The account that has what KT worked on before there were accounts; None while
        there is none. Only where there are or were accounts. Reads files."""
        return getattr(first_admin(), "id", None)

    def owner(self, user_id: int | None) -> User:
        """The active account ``user_id``, or for ``None`` the one of the main token.

        Raises :class:`LookupError`.
        """
        users = active_users()
        if user_id is None:
            found = first_admin(users)
        else:
            found = next((user for user in users if user.id == user_id), None)
        if found is None:
            raise LookupError(f"no active account {user_id or 'with the admin role'}")
        return found

    def present(self, user_id: int | None) -> str:
        """The token of an account, or the main one for ``None``; made if there is none.

        Raises :class:`LookupError`. Reads and may write files.
        """
        if self._accounts and user_id is not None:
            if self.owner(user_id) != first_admin():
                return _read(user_id) or self.renew(user_id)
        return self._state.lab_token

    def renew(self, user_id: int | None) -> str:
        """Make the token of an account, or the main one for ``None``. Writes files.

        Workers that are connected stay connected.
        """
        token = secrets.token_urlsafe(24)
        if self._accounts and user_id is not None:
            owner = self.owner(user_id)
            if owner != first_admin():
                write_private_text(_path(user_id), token + "\n")
                return token
        # Without one the kept token was not read yet: the new one takes its place.
        self._state.lab_token_made |= not self._state.lab_token
        self._state.lab_token = token
        # A token given by the operator applies again at the next start.
        if self._state.lab_token_made:
            save_host_token(token)
        return token


def _path(user_id: int) -> Path:
    return user_data_dir(user_id) / _FILE


def _read(user_id: int) -> str:
    path = _path(user_id)
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def _same(shown: str, kept: str) -> bool:
    return bool(kept) and hmac.compare_digest(shown.encode(), kept.encode())


__all__ = ["NoOwnerError", "UnknownTokenError", "WorkerTokens"]

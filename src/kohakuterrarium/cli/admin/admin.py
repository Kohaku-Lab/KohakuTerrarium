"""``kt admin`` — operator administration verbs.

All ``kt admin`` commands run locally and write to ``<config_dir>/`` (or
the auth.db) directly; they do NOT require the server to be running.
This keeps the bootstrap story simple: the operator sets up auth
secrets, creates the first admin user, then starts the server.

Verb surface:

| Verb | What |
|---|---|
| ``set-host-token``        | Generate + save host_token (32 random bytes) |
| ``set-admin-token``       | Generate + save admin_token |
| ``show-host-token``       | Print current host_token |
| ``rotate-host-token``     | Generate new, save, hint about restarting |
| ``users add``             | Interactive password prompt; sets role and kind |
| ``users list``            | Tabular list of all users |
| ``users grant``           | Promote a user to admin |
| ``users trust``           | Everything works for the account |
| ``users limit``           | Own work folder and named folders, no commands |
| ``users give``            | A copy of a session for an account |
| ``users disable``         | Set ``is_active=0`` |
| ``users reset-password``  | Prompt for a new password; the user is signed out |
| ``users delete``          | Drop the user row (cascades sessions + tokens) |
| ``invitations create``    | Generate an invite token |
| ``invitations list``      | List unused invitations |
| ``invitations revoke``    | Drop an unused invitation |
| ``migrate``               | Move shared-state UI prefs / sessions into a user dir |

Output is plain text (no rich tables) so the command is friendly for
SSH sessions / systemd journal grep / Docker exec.
"""

import argparse
import getpass
import secrets
import sys
from collections.abc import Sequence

from kohakuterrarium.api.auth.accounts import invitations as invitations_db
from kohakuterrarium.api.auth.accounts import users as users_db
from kohakuterrarium.api.auth.accounts.kinds import LIMITED, TRUSTED
from kohakuterrarium.api.auth.accounts.sessions import delete_user_sessions
from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.api.auth.config_write import (
    config_toml_path,
    write_auth_section,
)
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.api.auth.named_folders import checked_folders
from kohakuterrarium.api.auth.namespace import (
    user_config_dir,
)
from kohakuterrarium.cli.admin.give import give
from kohakuterrarium.cli.admin.migrate import migrate
from kohakuterrarium.cli.admin.qr import show_host_qr
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts, moment, table
from kohakuterrarium.utils.config_dir import to_run
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_COMMANDS = (
    "set-host-token",
    "set-admin-token",
    "show-host-token",
    "show-host-qr",
    "rotate-host-token",
    "users",
    "invitations",
    "migrate",
)


def admin_cli(args: argparse.Namespace) -> int:
    """Top-level dispatch for ``kt admin <verb>``."""
    verb = getattr(args, "admin_command", None)
    if verb is None:
        print(say("Usage: {usage}", usage="kt admin COMMAND"))
        print(say("Commands: {names}", names=", ".join(_COMMANDS)))
        return 0
    if verb == "set-host-token":
        return _set_host_token(rotate=False)
    if verb == "set-admin-token":
        return _set_admin_token()
    if verb == "show-host-token":
        return _show_host_token()
    if verb == "rotate-host-token":
        return _set_host_token(rotate=True)
    if verb == "show-host-qr":
        return show_host_qr(getattr(args, "url", ""))
    if verb == "users":
        return _dispatch_users(args)
    if verb == "invitations":
        return _dispatch_invitations(args)
    if verb == "migrate":
        _ensure_db()
        return migrate(args)
    print(say("There is no command '{name}' here.", name=verb), file=sys.stderr)
    return 2


# CLI and API token rotation share the same TOML writer.


def _write_token_or_complain(field: str, value: str) -> int:
    """Wrap ``write_auth_section`` to translate ValueError into a
    clean operator-facing error instead of a raw Python traceback.

    Returns 0 on success, 2 on operator-fixable config error so
    shell scripts can react to the bad-config case distinctly from
    the success path.
    """
    try:
        write_auth_section({field: value})
    except ValueError as e:
        lines = (
            say(
                "config.toml has values that KT cannot write back: a value above the "
                "first section, or a section inside another."
            ),
            say("Reason: {reason}", reason=e),
            say("Put them into a section of their own, then run this again."),
        )
        print("\n".join(lines), file=sys.stderr)
        return 2
    return 0


def _set_host_token(*, rotate: bool) -> int:
    """Generate and persist a host token."""
    token = secrets.token_hex(32)
    rc = _write_token_or_complain("host_token", token)
    if rc != 0:
        return rc
    if not rotate:
        _tell_saved("host_token", len(token))
        return 0
    changed = "{name} is a new one now ({count} characters)."
    print(say(changed, name="host_token", count=len(token)))
    print(say("Written to {path}", path=config_toml_path()))
    print(
        say(
            "Devices and workers with the old one are refused from then on. A server "
            "that runs uses the new one after a restart."
        )
    )
    return 0


def _tell_saved(name: str, count: int) -> None:
    print(say("{name} is saved ({count} characters).", name=name, count=count))
    print(say("Written to {path}", path=config_toml_path()))


def _set_admin_token() -> int:
    """Generate and persist an administrator token."""
    token = secrets.token_hex(32)
    rc = _write_token_or_complain("admin_token", token)
    if rc != 0:
        return rc
    _tell_saved("admin_token", len(token))
    return 0


def _show_host_token() -> int:
    """Print the host token."""
    cfg = load_auth_config()
    if not cfg.host_token:
        print(say("(host_token is not set)"))
        return 0
    print(cfg.host_token)
    return 0


def _ensure_db() -> None:
    """Apply pending migrations before any DB op.  Idempotent."""
    ensure_migrated()


def _read_password_twice(prompt: str) -> str | None:
    """Prompt twice; return the password or ``None`` if mismatched."""
    pw1 = getpass.getpass(prompt)
    pw2 = getpass.getpass(say("The same password again: "))
    if pw1 != pw2:
        print(
            say("The two passwords are not the same. Nothing was changed."),
            file=sys.stderr,
        )
        return None
    if not pw1:
        print(
            say("The password cannot be empty. Nothing was changed."), file=sys.stderr
        )
        return None
    return pw1


def _dispatch_users(args: argparse.Namespace) -> int:
    """Dispatch user administration commands."""
    cmd = args.users_command
    if cmd == "add":
        return _users_add(args.username, args.role, args.limited, args.folders)
    if cmd == "list":
        return _users_list()
    if cmd == "grant":
        return _users_set_role(args.username, "admin")
    if cmd == "demote":
        return _users_set_role(args.username, "user")
    if cmd == "trust":
        return _users_set_kind(args.username, TRUSTED)
    if cmd == "limit":
        return _users_set_kind(args.username, LIMITED, args.folders)
    if cmd == "give":
        _ensure_db()
        return give(args)
    if cmd == "disable":
        return _users_set_active(args.username, False)
    if cmd == "enable":
        return _users_set_active(args.username, True)
    if cmd == "reset-password":
        return _users_reset_password(args.username)
    if cmd == "delete":
        return _users_delete(args.username, args.yes)
    print(say("There is no command '{name}' here.", name=cmd), file=sys.stderr)
    return 2


def _kind_and_folders(limited: bool, folders: list[str]) -> tuple[str, list[str]]:
    """The kind of a new account; ``ValueError`` for folders that cannot be used."""
    if folders and not limited:
        raise ValueError("--folder needs --limited: a trusted account uses any folder")
    return (LIMITED if limited else TRUSTED), checked_folders(folders)


def _kind_text(kind: str, role: str, folders: Sequence[str]) -> str:
    """How an account or invitation is listed; an administrator has no kind."""
    if role == "admin":
        return "-"
    return f"{kind} ({', '.join(folders)})" if folders and kind == LIMITED else kind


def _users_add(
    username: str, role: str, limited: bool = False, folders: Sequence[str] = ()
) -> int:
    """Create a user after interactive password confirmation."""
    _ensure_db()
    try:
        kind, named = _kind_and_folders(limited, list(folders))
    except ValueError as e:
        print(reason(e), file=sys.stderr)
        return 1
    password = _read_password_twice(say("Password: "))
    if password is None:
        return 1
    cfg = load_auth_config()
    try:
        with connection() as conn:
            user = users_db.create_user(
                conn,
                username,
                password,
                role=role,
                kind=kind,
                folders=named,
                bcrypt_rounds=cfg.bcrypt_rounds,
            )
    except users_db.UsernameInUseError as e:
        print(reason(e), file=sys.stderr)
        return 1
    except users_db.InvalidUsernameError as e:
        print(reason(e), file=sys.stderr)
        return 1
    print(
        say(
            "The account {name} is there (id {id}, role {role}, kind {kind}).",
            name=user.username,
            id=user.id,
            role=user.role,
            kind=_kind_text(user.kind, user.role, user.folders),
        )
    )
    return 0


def _users_list() -> int:
    """List the accounts in a table."""
    _ensure_db()
    with connection() as conn:
        users = users_db.list_users(conn)
    if not users:
        print(say("There is no account yet."))
        return 0
    head = ("id", "name", "role", "can sign in", "last login", "kind")
    rows = [
        (
            u.id,
            u.username,
            u.role,
            say("yes" if u.is_active else "no"),
            moment(u.last_login_at),
            _kind_text(u.kind, u.role, u.folders),
        )
        for u in users
    ]
    print("\n".join(table(map(say, head), rows)))
    return 0


def _tell_no_account(username: str) -> None:
    print(say("There is no account {name}.", name=username), file=sys.stderr)


def _tell_signed_out(devices: int) -> None:
    one, more = "Signed out on one device.", "Signed out on {count} devices."
    print(say(one) if devices == 1 else say(more, count=devices))


def _tell_only_admin() -> None:
    only = (
        "This is the only active administrator. Make another account one first: "
        "{command}"
    )
    command = to_run("kt admin users grant NAME")
    print(say(only, command=command), file=sys.stderr)


def _users_set_role(username: str, role: str) -> int:
    """Set a user's role while preserving an active administrator."""
    _ensure_db()
    with connection() as conn:
        user = users_db.get_user_by_username(conn, username)
        if user is None:
            _tell_no_account(username)
            return 1
        # At least one active administrator must remain.
        if (
            user.role == "admin"
            and role != "admin"
            and users_db.count_admins(conn) <= 1
        ):
            _tell_only_admin()
            return 1
        users_db.set_role(conn, user.id, role)
    print(say("{name} has the role {role} now.", name=username, role=role))
    return 0


def _users_set_kind(username: str, kind: str, folders: Sequence[str] = ()) -> int:
    """Trust an account, or limit it to its own work folder and ``folders``."""
    _ensure_db()
    try:
        named = checked_folders(list(folders))
    except ValueError as e:
        print(reason(e), file=sys.stderr)
        return 1
    with connection() as conn:
        user = users_db.get_user_by_username(conn, username)
        if user is None:
            _tell_no_account(username)
            return 1
        users_db.set_kind(conn, user.id, kind)
        if kind == LIMITED:
            users_db.set_folders(conn, user.id, named)
    shown = _kind_text(kind, "user", named)
    print(say("{name} is {kind} now.", name=username, kind=shown))
    if user.role == "admin":
        print(say("This has no effect while the account is an administrator."))
    elif kind == LIMITED:
        print(
            say(
                "On a running server its creatures stop at the account's next request; "
                "their sessions stay saved."
            )
        )
    return 0


def _users_set_active(username: str, is_active: bool) -> int:
    """Enable or disable a user and revoke disabled-user sessions."""
    _ensure_db()
    with connection() as conn:
        user = users_db.get_user_by_username(conn, username)
        if user is None:
            _tell_no_account(username)
            return 1
        if user.role == "admin" and not is_active and users_db.count_admins(conn) <= 1:
            _tell_only_admin()
            return 1
        users_db.set_active(conn, user.id, is_active)
        if not is_active:
            # Revocation must take effect immediately rather than at cookie expiry.
            removed = delete_user_sessions(conn, user.id)
            if removed:
                _tell_signed_out(removed)
    now = (
        "{name} can sign in again." if is_active else "{name} cannot sign in any more."
    )
    print(say(now, name=username))
    return 0


def _users_reset_password(username: str) -> int:
    """Give a user a new password and end the logins made with the old one."""
    _ensure_db()
    with connection() as conn:
        user = users_db.get_user_by_username(conn, username)
    if user is None:
        _tell_no_account(username)
        return 1
    password = _read_password_twice(say("New password: "))
    if password is None:
        return 1
    rounds = load_auth_config().bcrypt_rounds
    with connection() as conn:
        users_db.set_password(conn, user.id, password, bcrypt_rounds=rounds)
        removed = delete_user_sessions(conn, user.id)
    if removed:
        _tell_signed_out(removed)
    print(say("{name} has a new password.", name=username))
    return 0


def _users_delete(username: str, yes: bool) -> int:
    """Delete a user while retaining their filesystem namespace."""
    _ensure_db()
    with connection() as conn:
        user = users_db.get_user_by_username(conn, username)
        if user is None:
            _tell_no_account(username)
            return 1
        if user.role == "admin" and users_db.count_admins(conn) <= 1:
            _tell_only_admin()
            return 1
    if not yes:
        confirm = input(
            say(
                "This deletes the account {name} and signs it out everywhere. Type its "
                "name to go on: ",
                name=username,
            )
        )
        if confirm.strip() != username:
            print(say("Cancelled."))
            return 1
    with connection() as conn:
        users_db.delete_user(conn, user.id)
    print(say("The account {name} is deleted.", name=username))
    # Filesystem data survives account deletion until the operator removes it.
    nspace = user_config_dir(user.id)
    if nspace.exists():
        print(
            say(
                "Its sessions and settings are still in {folder}. Delete that folder if "
                "nobody needs them.",
                folder=nspace,
            )
        )
    return 0


def _dispatch_invitations(args: argparse.Namespace) -> int:
    """Dispatch invitation administration commands."""
    cmd = args.inv_command
    if cmd == "create":
        return _invitations_create(
            args.role, args.expires_in_hours, args.limited, args.folders
        )
    if cmd == "list":
        return _invitations_list()
    if cmd == "revoke":
        return _invitations_revoke(args.invite_id)
    print(say("There is no command '{name}' here.", name=cmd), file=sys.stderr)
    return 2


def _invitations_create(
    role: str,
    expires_in_hours: int | None,
    limited: bool = False,
    folders: Sequence[str] = (),
) -> int:
    """Create and print a one-shot invitation token."""
    _ensure_db()
    try:
        kind, named = _kind_and_folders(limited, list(folders))
    except ValueError as e:
        print(reason(e), file=sys.stderr)
        return 1
    with connection() as conn:
        plaintext, invite = invitations_db.create(
            conn,
            created_by=None,
            role=role,
            kind=kind,
            folders=named,
            expires_in_hours=expires_in_hours,
        )
    shown = _kind_text(invite.kind, invite.role, invite.folders)
    made = "Invitation {id} is there (role {role}, kind {kind})."
    print(say(made, id=invite.id, role=invite.role, kind=shown))
    until = moment(invite.expires_at) if invite.expires_at else say("used up")
    print("\n".join(facts([("token", plaintext), (say("valid until"), until)])))
    print()
    print(
        say("Give the token to the person: it is good for making one account."),
    )
    return 0


def _invitations_list() -> int:
    """List unused invitations."""
    _ensure_db()
    with connection() as conn:
        unused = invitations_db.list_unused(conn)
    if not unused:
        print(say("There is no unused invitation."))
        return 0
    head = ("id", "role", "valid until", "made", "kind")
    rows = [
        (
            inv.id,
            inv.role,
            moment(inv.expires_at),
            moment(inv.created_at),
            _kind_text(inv.kind, inv.role, inv.folders),
        )
        for inv in unused
    ]
    print("\n".join(table(map(say, head), rows)))
    return 0


def _invitations_revoke(invite_id: int) -> int:
    """Revoke one unused invitation."""
    _ensure_db()
    with connection() as conn:
        ok = invitations_db.revoke(conn, invite_id)
    if not ok:
        gone = "Invitation {id} is not there, or it was used already."
        print(say(gone, id=invite_id), file=sys.stderr)
        return 1
    print(say("Invitation {id} is taken back.", id=invite_id))
    return 0


__all__ = ["admin_cli"]

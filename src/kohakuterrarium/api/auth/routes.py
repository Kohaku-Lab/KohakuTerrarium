"""Expose authentication, user, token, invitation, and admin endpoints.

Public capabilities reveal no secrets. Registration follows host policy, user routes
require an authenticated account, and administrative routes require the admin role.
Generated bearer and invitation plaintexts are returned only at creation time.
"""

import dataclasses
import platform
import secrets
from datetime import datetime
from typing import Literal

from fastapi import Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

import kohakuterrarium.api.auth.invitations as invitations_db
import kohakuterrarium.api.auth.sessions as sessions_db
import kohakuterrarium.api.auth.tokens as tokens_db
import kohakuterrarium.api.auth.users as users_db
from kohakuterrarium import __version__
from kohakuterrarium.api.auth.account_changes import account_changes
from kohakuterrarium.api.auth.account_space import account_space
from kohakuterrarium.api.auth.caller import is_at_the_computer
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.config_write import write_auth_section
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import (
    SESSION_COOKIE_NAME,
    get_auth_config,
    get_current_user,
    get_optional_user,
    holds_admin_token,
)
from kohakuterrarium.api.auth.entrance_mark import device_of
from kohakuterrarium.api.auth.first_admin import COMMAND, needs_admin
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.auth.invitations import Invitation
from kohakuterrarium.api.auth.kinds import TRUSTED, Kind
from kohakuterrarium.api.auth.login_tries import login_tries
from kohakuterrarium.api.auth.middleware import host_cookie, sends_host_token
from kohakuterrarium.api.auth.page_mark import page_of
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.named_folders import (
    FolderRefused,
    checked_folders,
    open_folders,
)
from kohakuterrarium.api.auth.open_sockets import open_sockets
from kohakuterrarium.api.auth.socket_ticket import TICKET_SECONDS
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.config_dir import for_strangers, own_home
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router()


_CAPABILITIES_SCHEMA = 1
_HOST_COOKIE_SECONDS = 30 * 24 * 3600
_HAS_ADMIN = {
    "error": "has_admin",
    "message": "this server needs no first administrator",
}


# Public authentication-policy discovery.


@router.get("/capabilities")
def capabilities(
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Advertise non-secret authentication requirements before login."""
    return {
        "schema": _CAPABILITIES_SCHEMA,
        "auth": {
            **auth_config.as_capabilities_dict(),
            # Its commands need the folder it was started with.
            **({"own_home": True} if own_home() else {}),
        },
    }


@router.get("/host")
def describe_host(
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_user),
) -> dict[str, object]:
    """Name this host to a caller with its token, and tell what the logins sent are worth.

    A browser on the host's own page also gets the cookie that loads pictures and
    downloads. The name stays hidden from anonymous callers when accounts are required.
    """
    cfg = get_auth_config(request)
    admin_token = "off"
    if cfg.admin_token_enabled:
        sent = bool(request.headers.get("x-admin-token"))
        valid = holds_admin_token(request)
        admin_token = "valid" if valid else "wrong" if sent else "missing"
    if cfg.host_token_enabled and sends_host_token(request.scope, cfg.host_token):
        name, value = host_cookie(request.scope, cfg.host_token)
        response.set_cookie(
            key=name,
            value=value,
            max_age=_HOST_COOKIE_SECONDS,
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
            path="/",
        )
    hidden = cfg.multi_user == "required" and user is None
    first_admin = _first_admin_answer(request, cfg)
    return {
        "name": "" if hidden else platform.node(),
        "version": __version__,
        "admin_token": admin_token,
        "user": _user_public(user) if user is not None else None,
        **({"first_admin": first_admin} if first_admin else {}),
    }


def _may_make_first_admin(request: Request, cfg: AuthConfig) -> bool:
    """Whether the caller sits at this computer or has a token of the server."""
    return (
        is_at_the_computer(request)
        or (cfg.admin_token_enabled and holds_admin_token(request))
        or (cfg.host_token_enabled and sends_host_token(request.scope, cfg.host_token))
    )


def _first_admin_answer(request: Request, cfg: AuthConfig) -> str:
    """``make`` or, for a caller who may not, ``ask``; empty when there is one."""
    if not needs_admin(cfg):
        return ""
    return "make" if _may_make_first_admin(request, cfg) else "ask"


# Request and response payloads.


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1)
    invitation_token: str = Field(
        default="", description="Required in invite_only mode"
    )
    client_kind: Literal["browser", "api"] = Field(
        default="browser",
        description=(
            "``browser`` (default) sets a session cookie only — fine for "
            "same-origin web frontends.  ``api`` ALSO mints a long-lived "
            "API token and returns its plaintext in the response body so "
            "cross-origin frontends, CLIs, and bundled apps can carry the "
            "credential in ``Authorization: Bearer ...`` without relying "
            "on cookies (which CORS-without-credentials blocks)."
        ),
    )


class LoginRequest(BaseModel):
    username: str
    password: str
    client_kind: Literal["browser", "api"] = Field(
        default="browser",
        description=(
            "Same semantics as on ``RegisterRequest`` — ``api`` returns "
            "an additional plaintext bearer token alongside the cookie."
        ),
    )


class FirstAdminRequest(LoginRequest):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1)


class TokenCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


class SocketTicketRequest(BaseModel):
    path: str = Field(..., pattern=r"^/(ws|api)/", max_length=4096)


class AdminUserCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1)
    role: Literal["user", "admin"] = "user"
    kind: Kind = TRUSTED
    folders: list[str] = Field(default_factory=list)


class AdminUserPatchRequest(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None
    kind: Kind | None = None
    folders: list[str] | None = None
    password: str | None = Field(default=None, min_length=1)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=1)


class InvitationCreateRequest(BaseModel):
    role: Literal["user", "admin"] = "user"
    kind: Kind = TRUSTED
    folders: list[str] = Field(default_factory=list)
    expires_in_hours: int | None = Field(default=None, ge=1, le=24 * 365)


# Authorization, serialization, and credential helpers.


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail={"error": "admin_only", "message": "admin role required"},
        )


def _named_folders(entries: list[str]) -> list[str]:
    """The folders an administrator named; 400 for one that cannot be used."""
    try:
        return checked_folders(entries)
    except FolderRefused as exc:
        detail = {"error": exc.code, "folder": exc.folder, "message": str(exc)}
        raise HTTPException(400, detail) from exc


def name_refused(exc: users_db.UserError, username: str) -> HTTPException:
    """The answer to a user name that is taken or not allowed."""
    taken = isinstance(exc, users_db.UsernameInUseError)
    detail = {
        "error": "username_taken" if taken else "username_invalid",
        "username": username.strip(),
        "message": str(exc),
    }
    return HTTPException(409 if taken else 400, detail)


def _user_public(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
        "kind": user.kind,
        "folders": list(user.folders),
    }


def _set_session_cookie(
    response: Response,
    session_id: str,
    expires_at: str,
) -> None:
    """Set an HttpOnly, SameSite-Lax session cookie and expose its expiry.

    ``Secure`` is not forced because TLS may terminate at a reverse proxy and local
    desktop deployments may use loopback HTTP.
    """
    # The root path makes the session available to every API namespace.
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        samesite="lax",
        path="/",
        expires=datetime.fromisoformat(expires_at),
    )
    # Explicit expiry metadata lets clients warn before the browser drops the cookie.
    response.headers["X-Session-Expires"] = expires_at


# Auto-minted client tokens remain distinguishable from user-named credentials.
_AUTO_API_TOKEN_NAME = "auto:web-login"


def _maybe_mint_api_token(
    conn,
    user: User,
    client_kind: str,
) -> str:
    """Mint a one-time plaintext bearer only for API-style clients.

    Existing rows cannot be reused because their plaintext is never stored. Browser
    clients rely on the same-origin session cookie instead.
    """
    if client_kind != "api":
        return ""
    plaintext, _ = tokens_db.create_token(conn, user.id, _AUTO_API_TOKEN_NAME)
    return plaintext


def start_session(
    conn, response: Response, user: User, client_kind: str, cfg: AuthConfig
) -> dict[str, object]:
    """Log ``user`` in: the cookie on ``response``, and what the answer says."""
    session_id, expires_at = sessions_db.create_session(
        conn, user.id, expire_hours=cfg.session_expire_hours
    )
    users_db.touch_last_login(conn, user.id)
    bearer = _maybe_mint_api_token(conn, user, client_kind)
    _set_session_cookie(response, session_id, expires_at)
    payload: dict[str, object] = {"user": _user_public(user), "expires_at": expires_at}
    if bearer:
        payload["token"] = bearer
    return payload


def _registration_allowed_or_raise(
    cfg: AuthConfig,
    invitation_token: str,
    conn,
) -> dict[str, object] | None:
    """Enforce self-registration policy and retain invite context for claiming.

    Open registration assigns the user role, admin-only rejects self-service, and
    invite-only defers the atomic claim until a new user ID exists.
    """
    mode = cfg.registration
    if mode == "open":
        return {"role": "user"}
    if mode == "admin_only":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "registration_admin_only",
                "message": "self-registration disabled; ask the host operator to add you",
            },
        )
    # Invite-only registration requires a token that can later be claimed.
    if not invitation_token:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "invitation_required",
                "message": "registration requires a valid invitation token",
            },
        )
    # Claiming must wait until the created user provides ``used_by``.
    return {"_invite_token": invitation_token}


# Account registration and session lifecycle.


@router.post("/register")
def register(
    req: RegisterRequest,
    response: Response,
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Create an account under registration policy and start its first session."""
    if not auth_config.multi_user_enabled:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "multi_user_disabled",
                "message": "user accounts are not enabled on this host",
            },
        )

    with connection() as conn:
        verdict = _registration_allowed_or_raise(
            auth_config, req.invitation_token, conn
        )
        invite_token = (verdict or {}).get("_invite_token", "")
        invite: Invitation | None = None
        if invite_token:
            # Validate before user creation so invalid account data does not consume
            # the invitation; the later conditional claim resolves concurrent races.
            invite = invitations_db.peek(conn, invite_token)
            if invite is None:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "invitation_invalid",
                        "message": "invitation token is invalid, expired, or already used",
                    },
                )
        try:
            user = users_db.create_user(
                conn,
                req.username,
                req.password,
                role=invite.role if invite else (verdict or {}).get("role", "user"),
                kind=invite.kind if invite else TRUSTED,
                folders=invite.folders if invite else (),
                bcrypt_rounds=auth_config.bcrypt_rounds,
            )
        except (users_db.UsernameInUseError, users_db.InvalidUsernameError) as e:
            raise name_refused(e, req.username) from e

        if invite_token:
            # Only one concurrent registration can satisfy the claim predicate.
            consumed = invitations_db.consume(conn, invite_token, used_by=user.id)
            if consumed is None:
                # Remove the unentitled account when another caller won the invitation.
                users_db.delete_user(conn, user.id)
                raise HTTPException(
                    status_code=409,
                    detail={
                        "error": "invitation_race",
                        "message": "invitation was consumed by another caller; try again",
                    },
                )

        return start_session(conn, response, user, req.client_kind, auth_config)


@router.post("/first-admin")
def make_first_admin(
    req: FirstAdminRequest,
    request: Request,
    response: Response,
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Create the first administrator and start a session; 404 once there is one.

    Only for somebody at this computer, or with the admin or host token.
    """
    if not needs_admin(auth_config):
        raise HTTPException(404, _HAS_ADMIN)
    if not _may_make_first_admin(request, auth_config):
        detail = {
            "error": "first_admin_elsewhere",
            "message": "make the first administrator on the computer of the server: "
            + ". ".join(filter(None, for_strangers(COMMAND))),
        }
        raise HTTPException(403, detail)
    with connection() as conn:
        try:
            user = users_db.create_user(
                conn,
                req.username,
                req.password,
                role="admin",
                bcrypt_rounds=auth_config.bcrypt_rounds,
                only_first_admin=True,
            )
        except (users_db.UsernameInUseError, users_db.InvalidUsernameError) as e:
            raise name_refused(e, req.username) from e
        except users_db.AdminExistsError as e:
            raise HTTPException(404, _HAS_ADMIN) from e
        answer = start_session(conn, response, user, req.client_kind, auth_config)
    account_changes(request.app).look_soon()
    return answer


@router.post("/login")
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Verify credentials and start a session.

    After several wrong passwords for a name the next try has to wait; until then
    the answer is 429 and says how long.
    """
    if not auth_config.multi_user_enabled:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "multi_user_disabled",
                "message": "user accounts are not enabled on this host",
            },
        )
    tries = login_tries(request.app)
    if wait := tries.begin(req.username):
        raise HTTPException(
            status_code=429,
            detail={
                "error": "login_wait",
                "message": "too many wrong passwords for this name; "
                f"the next try is possible in {wait} s",
                "wait_seconds": wait,
            },
            headers={"Retry-After": str(wait)},
        )
    with connection() as conn:
        try:
            user = users_db.verify_user_password(conn, req.username, req.password)
        except users_db.UserInactiveError as exc:
            tries.succeeded(req.username)
            detail = {"error": "account_off", "message": str(exc)}
            raise HTTPException(403, detail) from exc
        if user is None:
            # Return one generic credential failure so username validity is not revealed.
            raise HTTPException(
                status_code=401,
                detail={
                    "error": "invalid_credentials",
                    "message": "invalid username or password",
                    "wait_seconds": tries.seconds_left(req.username),
                },
            )
        tries.succeeded(req.username)
        return start_session(conn, response, user, req.client_kind, auth_config)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, object]:
    """End the current session, its open sockets too, and clear the cookie idempotently."""
    if session_id:
        with connection() as conn:
            sessions_db.delete_session(conn, session_id)
        open_sockets(request.app).end_login(session_id)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/me")
def me(
    response: Response,
    user: User = Depends(get_current_user),
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, object]:
    """The signed-in user; a browser's cookie then lasts as long as its session."""
    if session_id:
        with connection() as conn:
            expires_at = sessions_db.session_expiry(conn, session_id, user.id)
        if expires_at:
            _set_session_cookie(response, session_id, expires_at)
    return _user_public(user)


@router.get("/access")
def access(
    user: User | None = Depends(get_optional_user),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, object]:
    """Whether the caller's account is limited, and then the folders open to it."""
    if user is None or not paths.limited:
        return {"limited": False, "folders": []}
    return {"limited": True, "folders": open_folders(paths, user)}


@router.post("/me/password")
def change_my_password(
    req: PasswordChangeRequest,
    user: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, str]:
    with connection() as conn:
        # Possession of the current credential is required before replacement.
        verified = users_db.verify_user_password(
            conn, user.username, req.current_password
        )
        if verified is None:
            raise HTTPException(
                status_code=401,
                detail={"error": "invalid_credentials"},
            )
        users_db.set_password(
            conn, user.id, req.new_password, bcrypt_rounds=auth_config.bcrypt_rounds
        )
    return {"status": "ok"}


# Per-user API token management.


@router.get("/tokens")
def list_my_tokens(user: User = Depends(get_current_user)) -> dict[str, object]:
    with connection() as conn:
        toks = tokens_db.list_user_tokens(conn, user.id)
    return {
        "tokens": [
            {
                "id": t.id,
                "name": t.name,
                "last_used_at": t.last_used_at,
                "created_at": t.created_at,
            }
            for t in toks
        ]
    }


@router.post("/tokens")
def create_my_token(
    req: TokenCreateRequest, user: User = Depends(get_current_user)
) -> dict[str, object]:
    with connection() as conn:
        try:
            plaintext, token = tokens_db.create_token(conn, user.id, req.name)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    # Plaintext is returned only here because persistence stores only its digest.
    return {
        "token": plaintext,
        "id": token.id,
        "name": token.name,
        "created_at": token.created_at,
    }


@router.delete("/tokens/{token_id}")
def revoke_my_token(
    token_id: int, user: User = Depends(get_current_user)
) -> dict[str, object]:
    with connection() as conn:
        deleted = tokens_db.delete_token(conn, user.id, token_id)
    if not deleted:
        raise HTTPException(404, {"error": "token_not_found"})
    return {"status": "revoked", "id": token_id}


# Administrative user management.


@router.post("/socket-ticket")
def create_socket_ticket(
    req: SocketTicketRequest,
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_user),
) -> dict[str, object]:
    """A ticket that opens the WebSocket at ``path`` once, with the caller's rights."""
    response.headers["Cache-Control"] = "no-store"
    ticket = request.app.state.socket_tickets.issue(
        req.path,
        user,
        admin_token=holds_admin_token(request),
        device=device_of(request.scope),
        page=page_of(request.scope),
    )
    return {"ticket": ticket, "expires_in": TICKET_SECONDS}


@router.get("/users")
def admin_list_users(
    user: User = Depends(get_current_user),
) -> dict[str, object]:
    _require_admin(user)
    with connection() as conn:
        all_users = users_db.list_users(conn)
    return {"users": [_user_public(u) for u in all_users]}


@router.get("/users/space")
def admin_account_space(user: User = Depends(get_current_user)) -> dict[str, object]:
    """What KT keeps for each account on the disk, deleted ones included; reads every folder."""
    _require_admin(user)
    with connection() as conn:
        names = {one.id: one.username for one in users_db.list_users(conn)}
    return account_space(names)


@router.post("/users")
def admin_create_user(
    req: AdminUserCreateRequest,
    actor: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    _require_admin(actor)
    folders = _named_folders(req.folders)
    with connection() as conn:
        try:
            created = users_db.create_user(
                conn,
                req.username,
                req.password,
                role=req.role,
                kind=req.kind,
                folders=folders,
                bcrypt_rounds=auth_config.bcrypt_rounds,
            )
        except (users_db.UsernameInUseError, users_db.InvalidUsernameError) as e:
            raise name_refused(e, req.username) from e
    return {"user": _user_public(created)}


@router.patch("/users/{user_id}")
def admin_patch_user(
    user_id: int,
    req: AdminUserPatchRequest,
    request: Request,
    actor: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Change an account; its running creatures follow at once.

    Creatures of an account that becomes limited or inactive stop. Their sessions stay
    saved, and those that ran come back when it is active again. Its open connections
    end, terminals with them, and come back with the new rights. With a new password
    its browsers have to log in again.
    """
    _require_admin(actor)
    folders = _named_folders(req.folders) if req.folders is not None else None
    with connection() as conn:
        target = users_db.get_user_by_id(conn, user_id)
        if target is None:
            raise HTTPException(404, {"error": "user_not_found"})
        # At least one active administrator must remain able to manage the host.
        will_lose_admin = target.role == "admin" and (
            req.role == "user" or req.is_active is False
        )
        if will_lose_admin and users_db.count_admins(conn) <= 1:
            raise HTTPException(
                400,
                {"error": "last_admin", "message": "cannot remove last active admin"},
            )
        if req.role is not None:
            users_db.set_role(conn, user_id, req.role)
        if req.kind is not None:
            users_db.set_kind(conn, user_id, req.kind)
        if folders is not None:
            users_db.set_folders(conn, user_id, folders)
        if req.is_active is not None:
            users_db.set_active(conn, user_id, bool(req.is_active))
            if not req.is_active:
                # Disabled users must lose all existing session access immediately.
                sessions_db.delete_user_sessions(conn, user_id)
        if req.password is not None:
            rounds = auth_config.bcrypt_rounds
            users_db.set_password(conn, user_id, req.password, bcrypt_rounds=rounds)
            sessions_db.delete_user_sessions(conn, user_id)
        updated = users_db.get_user_by_id(conn, user_id)
    if updated != target or req.password is not None:
        account_changes(request.app).apply(user_id, updated)
    return {"user": _user_public(updated)}  # type: ignore[arg-type]


@router.delete("/users/{user_id}")
def admin_delete_user(
    user_id: int, request: Request, actor: User = Depends(get_current_user)
) -> dict[str, object]:
    _require_admin(actor)
    with connection() as conn:
        target = users_db.get_user_by_id(conn, user_id)
        if target is None:
            raise HTTPException(404, {"error": "user_not_found"})
        if target.role == "admin" and users_db.count_admins(conn) <= 1:
            raise HTTPException(
                400,
                {"error": "last_admin", "message": "cannot delete last active admin"},
            )
        users_db.delete_user(conn, user_id)
    account_changes(request.app).apply(user_id, None)
    return {"status": "deleted", "id": user_id}


# Administrative invitation management.


@router.post("/invitations")
def admin_create_invitation(
    req: InvitationCreateRequest, actor: User = Depends(get_current_user)
) -> dict[str, object]:
    _require_admin(actor)
    folders = _named_folders(req.folders)
    with connection() as conn:
        plaintext, invite = invitations_db.create(
            conn,
            created_by=actor.id,
            role=req.role,
            kind=req.kind,
            folders=folders,
            expires_in_hours=req.expires_in_hours,
        )
    return {
        "token": plaintext,  # The digest is the only persisted representation.
        "id": invite.id,
        "role": invite.role,
        "kind": invite.kind,
        "folders": list(invite.folders),
        "expires_at": invite.expires_at,
        "created_at": invite.created_at,
    }


@router.get("/invitations")
def admin_list_invitations(
    actor: User = Depends(get_current_user),
) -> dict[str, object]:
    _require_admin(actor)
    with connection() as conn:
        invites = invitations_db.list_unused(conn)
    return {
        "invitations": [
            {
                "id": i.id,
                "role": i.role,
                "kind": i.kind,
                "folders": list(i.folders),
                "expires_at": i.expires_at,
                "created_at": i.created_at,
                "created_by": i.created_by,
            }
            for i in invites
        ]
    }


@router.delete("/invitations/{invite_id}")
def admin_revoke_invitation(
    invite_id: int, actor: User = Depends(get_current_user)
) -> dict[str, object]:
    _require_admin(actor)
    with connection() as conn:
        ok = invitations_db.revoke(conn, invite_id)
    if not ok:
        raise HTTPException(404, {"error": "invitation_not_found_or_already_used"})
    return {"status": "revoked", "id": invite_id}


# Administrative host and admin token rotation.


def change_auth(request_app, **changes: object) -> None:
    """Persist auth settings and replace the live auth snapshot.

    CLI and API share one writer. Unsupported TOML shapes become an explicit client
    error, and the change affects the next middleware decision without a restart.
    """
    try:
        write_auth_section(changes)
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "config_toml_unsupported_shape",
                "message": (
                    "config.toml contains a TOML shape the minimal "
                    "writer cannot preserve (top-level scalar or "
                    "nested table).  Move stray top-level keys into "
                    "a [section] and try again."
                ),
                "writer_error": str(e),
            },
        ) from e
    cached = getattr(request_app.state, "auth_config", None)
    if isinstance(cached, AuthConfig):
        request_app.state.auth_config = dataclasses.replace(cached, **changes)


def _rotate_token_in_config(field: str, request_app) -> str:
    """Store a generated token as ``field`` and require it from now on."""
    new_token = secrets.token_hex(32)
    change_auth(request_app, **{field: new_token})
    return new_token


class TokenRotateResponse(BaseModel):
    """Return rotated plaintext once; later status responses expose only its tail."""

    token: str
    field: str


def _mask_tail(value: str) -> str:
    if not value:
        return ""
    return value[-6:] if len(value) > 6 else value


@router.get("/admin/token-status")
def admin_token_status(
    actor: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Return enabled flags and short token tails without exposing full secrets."""
    _require_admin(actor)
    return {
        "host_token": {
            "enabled": auth_config.host_token_enabled,
            "tail": _mask_tail(auth_config.host_token),
        },
        "admin_token": {
            "enabled": auth_config.admin_token_enabled,
            "tail": _mask_tail(auth_config.admin_token),
        },
    }


@router.post("/admin/rotate-host-token", response_model=TokenRotateResponse)
def admin_rotate_host_token(
    request: "Request",  # noqa: F821 — fastapi resolves the actual type
    actor: User = Depends(get_current_user),
) -> dict[str, str]:
    """Rotate the host token and require it on every subsequent request."""
    _require_admin(actor)
    new_token = _rotate_token_in_config("host_token", request.app)
    logger.info("auth: host_token rotated via API by admin")
    return {"token": new_token, "field": "host_token"}


@router.post("/admin/rotate-admin-token", response_model=TokenRotateResponse)
def admin_rotate_admin_token(
    request: "Request",  # noqa: F821
    actor: User = Depends(get_current_user),
) -> dict[str, str]:
    """Rotate the admin token and require it for subsequent mutations."""
    _require_admin(actor)
    new_token = _rotate_token_in_config("admin_token", request.app)
    logger.info("auth: admin_token rotated via API by admin")
    return {"token": new_token, "field": "admin_token"}


class RegistrationRequest(BaseModel):
    """How new accounts come about."""

    mode: Literal["open", "invite_only", "admin_only"]


@router.put("/admin/registration")
def admin_set_registration(
    req: RegistrationRequest,
    request: Request,
    actor: User = Depends(get_current_user),
) -> dict[str, str]:
    """Choose who may make an account, from the next request on."""
    _require_admin(actor)
    change_auth(request.app, registration=req.mode)
    logger.info("auth: registration changed", mode=req.mode)
    return {"mode": req.mode}


__all__ = ["router"]

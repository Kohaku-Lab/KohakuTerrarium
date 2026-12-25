"""Request-level helpers shared by persisted-session resume routes."""

from typing import Any
from pathlib import Path

from fastapi import HTTPException
from kohakuterrarium.errors import SessionDamagedError, SessionNotResumableError
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.repair.damage import damaged_error, is_empty_file


def canonical_resume_path(path: Path, session_dir: Path) -> Path:
    """Resolve within the request namespace before preflight or coordination."""
    try:
        found = resolve_resume_path(path, session_dir=session_dir)
        if is_empty_file(found):
            raise damaged_error(found)
        with SessionReadView(found) as view:
            if not view.has_rows("meta"):
                raise SessionNotResumableError(f"There is no session in {found.name}")
        return found
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SessionDamagedError:
        raise
    except SessionNotResumableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def resume_intent(body: Any) -> str:
    """Return a stable semantic identity for coordinator singleflight."""

    def flat(values: dict[str, str] | None) -> tuple[tuple[str, str], ...]:
        return tuple(
            sorted((str(key), str(value)) for key, value in (values or {}).items())
        )

    nested = tuple(
        sorted(
            (str(member_id), flat(replacements))
            for member_id, replacements in (
                body.member_workspace_overrides or {}
            ).items()
        )
    )
    members = tuple(
        sorted((member.sid, member.on_node) for member in (body.members or []))
    )
    return repr(
        (
            body.on_node or "_host",
            body.pwd,
            members,
            flat(body.workspace_overrides),
            nested,
            flat(body.member_pwd_overrides),
            body.image_repair_confirmation,
            flat(body.member_image_repair_confirmations),
        )
    )


def partial_dirty(exc: BaseException, failures: list[str]) -> HTTPException:
    """Build the fail-closed response used when compensation is incomplete."""
    return HTTPException(
        status_code=502,
        detail={
            "code": "partial_dirty",
            "message": str(exc),
            "rollback_failures": failures,
            "cleanup_failures": failures,
        },
    )


__all__ = ["canonical_resume_path", "partial_dirty", "resume_intent"]

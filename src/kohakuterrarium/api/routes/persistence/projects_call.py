"""How the routes over the projects file run an operation, and for whom."""

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.auth import User
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    ProjectsFileError,
)


def user_id_of(user: User | None) -> int | None:
    """Whose projects file a request means; ``None`` is the shared one."""
    return user.id if user is not None else None


def call_projects(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a projects operation, mapping its typed errors to HTTP."""
    try:
        return fn(*args, **kwargs)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ProjectsFileError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


__all__ = ["call_projects", "user_id_of"]

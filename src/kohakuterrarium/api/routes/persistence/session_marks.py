"""Pin saved sessions and put them away, for each user on their own.

Mounted at ``/api/sessions/marks``, before the routes with a session name in the URL.
"""

from typing import Annotated

from fastapi import Depends
from pydantic import BaseModel, Field, StringConstraints

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.projects_call import (
    call_projects,
    user_id_of,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.persistence.projects import mark_sessions, session_marks

router = Router()


class SessionMarksRequest(BaseModel):
    """Body of ``PUT /api/sessions/marks``; only sent flags change."""

    names: list[Annotated[str, StringConstraints(min_length=1, max_length=255)]] = (
        Field(min_length=1, max_length=10_000)
    )
    pinned: bool = False
    hidden: bool = False


@router.get("/marks")
async def get_session_marks(user: User | None = Depends(get_optional_user)):
    """The names of the sessions the user ``pinned``, and of those put away (``hidden``)."""
    marks = await run_in_persistence_executor(
        call_projects, session_marks, user_id_of(user)
    )
    return marks.to_public()


@router.put("/marks")
async def set_session_marks(
    req: SessionMarksRequest, user: User | None = Depends(get_optional_user)
):
    """Pin or put away the sessions ``names``, or undo it; answers with all marks.

    A session with parts on several machines is meant by the names of all of them.
    """
    marks = await run_in_persistence_executor(
        call_projects,
        mark_sessions,
        req.names,
        req.model_dump(exclude_unset=True, exclude={"names"}),
        user_id=user_id_of(user),
    )
    return marks.to_public()

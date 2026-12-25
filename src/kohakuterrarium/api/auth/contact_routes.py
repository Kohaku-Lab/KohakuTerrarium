"""Whom people without the rights of an administrator ask, in the administrator's words."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.dependencies import verify_admin_token
from kohakuterrarium.api.auth.routes import change_auth

router = APIRouter()


class ContactRequest(BaseModel):
    """One line, such as a name and where to reach them; empty takes it away."""

    contact: str = Field("", max_length=200)


@router.put("/contact", dependencies=[Depends(verify_admin_token)])
def set_contact(req: ContactRequest, request: Request) -> dict[str, str]:
    """Set the line that the login page and refusals show; anybody can read it."""
    words = "".join(c if c.isprintable() else " " for c in req.contact).split()
    contact = " ".join(words)
    change_auth(request.app, contact=contact)
    return {"contact": contact}


__all__ = ["router"]

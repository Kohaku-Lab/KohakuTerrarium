"""The book about the user, which all Gems of the caller's account share."""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routes.gems.gems import get_gems
from kohakuterrarium.api.routing import Router

router = Router()


class NewLineBody(BaseModel):
    """``page`` is an id; without one ``title`` names the page, which is made if needed.
    ``due`` is the day the line speaks of: ``2027-01-03``, or ``01-03`` for every year.
    """

    text: str
    page: str = ""
    title: str = ""
    due: str = ""


class LineBody(BaseModel):
    """``was`` is the text the user began with: 409 with the line as it is now when
    somebody changed it in the meantime. An empty ``due`` takes its day away."""

    text: str | None = None
    page: str | None = None
    due: str | None = None
    was: str | None = None


class PageBody(BaseModel):
    title: str


@router.get("/book")
async def read_book(gems: AccountManagers = Depends(get_gems)) -> dict[str, Any]:
    """The pages, that of who the user is first; `by` is null for what the user wrote."""
    return await gems.ask("book")


@router.post("/book/lines")
async def add_line(
    body: NewLineBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    page = body.page or body.title
    return await gems.ask("add_line", page=page, text=body.text, due=body.due)


@router.patch("/book/lines/{line_id}")
async def change_line(
    line_id: str, body: LineBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    answer = await gems.ask("change_line", line_id=line_id, **body.model_dump())
    if "newer" in answer:
        raise HTTPException(409, answer["newer"])
    return answer["line"]


@router.delete("/book/lines/{line_id}")
async def remove_line(
    line_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, str]:
    await gems.ask("remove_line", line_id=line_id)
    return {"id": line_id}


@router.post("/book/lines/{line_id}/restore")
async def restore_line(
    line_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    """Put a line back that was taken out."""
    return await gems.ask("restore_line", line_id=line_id)


@router.patch("/book/pages/{page_id}")
async def rename_page(
    page_id: str, body: PageBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, str]:
    return await gems.ask("rename_page", page_id=page_id, title=body.title)

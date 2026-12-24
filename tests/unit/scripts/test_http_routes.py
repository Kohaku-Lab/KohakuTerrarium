"""Pin what the tables of all routes say about a server."""

from fastapi import APIRouter, FastAPI, Query, WebSocket
from pydantic import BaseModel

from scripts.http_routes import first_sentence, render, routes_of


class Order(BaseModel):
    item: str
    count: int = 1


def _app() -> FastAPI:
    app, router = FastAPI(), APIRouter()

    @router.post("/api/gems/{gem_id}")
    async def order(gem_id: str, body: Order | None = None, wait: bool = Query(True)):
        """Order one ``item`` | or more. A second sentence."""

    @router.get("/api/new/things")
    async def things():
        return []

    @router.get("/api/hidden", include_in_schema=False)
    async def hidden():
        return []

    @router.websocket("/ws/gems")
    async def watch(ws: WebSocket):
        """Watch them."""

    app.include_router(router)
    return app


def test_a_page_groups_every_route_with_what_it_takes():
    page = render(routes_of(_app()), "zh-TW")
    row = "| `POST /api/gems/{gem_id}` | Order one `item` \\| or more. |"
    assert f"{row} `?wait` `{{item*, count}}` |" in page
    assert "| `WS /ws/gems` | Watch them. |  |" in page
    assert "/api/hidden" not in page
    headings = [line for line in page.split("\n") if line.startswith("## ")]
    assert headings == ["## Gems", "## WebSocket", "## `/api/new`"]


def test_a_route_without_a_docstring_has_an_empty_cell():
    assert "| `GET /api/new/things` |  |  |" in render(routes_of(_app()), "en")


def test_the_first_sentence_fits_a_cell():
    text = "Read ``<a>`` of :class:`X`, e.g. <b>,\n    on two lines.\n\n    More."
    assert first_sentence(text) == "Read `<a>` of `X`, e.g. &lt;b>, on two lines."
    assert first_sentence(None) == ""

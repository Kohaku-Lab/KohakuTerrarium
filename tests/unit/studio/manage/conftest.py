"""A manager in a real engine, and a book that notes whom it follows."""

import pytest

from kohakuterrarium.studio.manage.caller import Caller, Reach
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.persistence.session_index import close_session_index

from tests.helpers.managers.gem_life import MONDAY, new_life


class NoteBook:
    """What a manager hears from; it has no list, no chat and no user to tell."""

    def __init__(self):
        self.follows = {}
        self.hears = True

    async def post(self, address, post):
        return None

    def follow(self, session, *, always):
        self.follows[session.path] = always
        return self.hears

    def unfollow(self, session, *, ends=False):
        self.follows.pop(session.path, None)

    def saw(self, session, creatures):
        """Nothing is news to it."""


class Desk:
    """The five operations as one test calls them."""

    def __init__(self, life):
        self.life = life
        self.book = NoteBook()
        self.refused: set[str] = set()
        self.home = ""

    async def __call__(self, name, *, call_id="", **args):
        reach = Reach(
            session_dir=self.life.folder / "sessions",
            refuses=lambda path: str(path) in self.refused,
        )
        self.manage = getattr(self, "manage", None) or Manage(self.life.service, reach)
        return await self.manage.call(
            Caller("gem", "ruby", "Ruby", home=self.home),
            name,
            args,
            book=self.book,
            call_id=call_id,
            worker=str(self.life.folder / "helper"),
        )


@pytest.fixture
async def desk(tmp_path, monkeypatch):
    life, _minds = new_life(tmp_path, monkeypatch, MONDAY)
    await life.begin()
    yield Desk(life)
    await life.end()
    close_session_index()

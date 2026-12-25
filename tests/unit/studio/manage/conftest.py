"""A manager in a real engine, and a book that writes down what it is told."""

import pytest

from kohakuterrarium.studio.manage.caller import Caller, Outcome, Reach
from kohakuterrarium.studio.manage.manage import Manage
from kohakuterrarium.studio.persistence.session_index import close_session_index

from tests.helpers.managers.gem_life import MONDAY, new_life


class NoteBook:
    def __init__(self):
        self.told, self.follows, self.seen = [], {}, []
        self.hears = True

    def work(self, args, session):
        return Outcome(f"list {sorted(args)}")

    def tell(self, text, files):
        self.told.append(text)
        self.files = files
        return Outcome("told")

    async def post(self, address, post):
        if address != "#chat":
            return None
        self.told.append((address, post.text))
        self.files = post.files
        return Outcome("posted")

    def follow(self, session, *, always):
        self.follows[session.path] = always
        return self.hears

    def unfollow(self, session, *, ends=False):
        self.follows.pop(session.path, None)

    def saw(self, session, creatures):
        self.seen = creatures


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

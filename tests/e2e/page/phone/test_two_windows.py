"""E2E journey: one person, a window on the desk and one on the phone, on two machines.

Whatever one window does, the other shows without a reload: a new session on the other
machine, new names of a session and of a creature whose chat is open on the phone, a
project a saved session is dragged into, a pearl that is made, changed and deleted, a session
that is deleted while the other window has it open, and a new name of a channel that both
machines share. What is said in that channel while a window still reads it is not lost.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import re

import pytest

from tests.e2e._kt import Kt
from tests.e2e.machines.test_comes_back import _two_machines
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)

# A change that waits for the next look of the server is there within some seconds.
SHOWN = 20_000


def _creature(folder) -> str:
    folder.mkdir()
    (folder / "config.yaml").write_text(
        f"name: {folder.name}\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    return str(folder)


def _rename(place, old: str, new: str) -> None:
    """Give what is called ``old`` in ``place`` another name, as a mouse does it."""
    place.get_by_text(old, exact=True).first.dblclick()
    field = place.locator("input:visible").first
    field.fill(new)
    field.press("Enter")


class _LateHistories:
    """Keeps back what ``page`` is answered when it reads a history, until ``come``."""

    def __init__(self, page) -> None:
        self.kept: list = []
        self._late = True
        page.route(re.compile("/history.*[?]"), self._answer)

    def _answer(self, route) -> None:
        if self._late:
            self.kept.append((route, route.fetch()))
        else:
            route.continue_()

    def come(self) -> None:
        self._late = False
        for route, answer in self.kept:
            route.fulfill(response=answer)


def test_what_one_window_does_the_other_shows(tmp_path, browser):
    host = Kt(tmp_path / "host", ["Hello."] * 5)
    desk = Kt(tmp_path / "desk", ["Hello."] * 5)
    ruby, reed = _creature(host.home / "ruby"), _creature(desk.home / "reed")
    harbour = host.home / "harbour"
    harbour.mkdir()
    errors = []
    with _two_machines(host, desk) as both:
        server = both.server
        wait_until_sync(both.connected, what="the desk", timeout=90)

        def start(config: str, name: str, **where) -> dict:
            body = {"config_path": config, "name": name, "pwd": str(host.work)}
            made = server.post("/api/sessions/active/creature", {**body, **where})
            [creature] = made["creatures"]
            path = f"/api/sessions/{made['session_id']}/creatures/"
            path += creature["creature_id"]
            said = {"content": f"I am with {name}", "event_id": name}
            server.post(f"{path}/input", said)
            made["path"] = path
            return made

        def saved(words: str) -> str:
            """The name the session that says ``words`` is saved under, once it is listed."""
            found = []

            def is_listed() -> bool:
                rows = server.get("/api/sessions")["sessions"]
                found[:] = [row["name"] for row in rows if words in str(row)]
                return bool(found)

            wait_until_sync(is_listed, what=f"{words} in the list")
            return found[0]

        def window(width: int, height: int, **options):
            context = browser.new_context(
                viewport={"width": width, "height": height},
                locale="en-US",
                color_scheme="dark",
                **options,
            )
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            return page

        def at(page, place: str) -> None:
            page.goto(f"{server.url}/?open={place}")

        def shows(page, words: str) -> None:
            page.get_by_text(words).locator("visible=true").first.wait_for(
                timeout=SHOWN
            )

        def lacks(page, words: str) -> None:
            page.wait_for_function(
                "(words) => !document.body.innerText.includes(words)",
                arg=words,
                timeout=SHOWN,
            )

        alpha = start(ruby, "alpha")
        wide = window(1440, 900)
        phone = window(390, 844, has_touch=True, is_mobile=True)
        for page in (wide, phone):
            at(page, f"session/{alpha['session_id']}")
            shows(page, "I am with alpha")

        # The phone goes on writing to a creature that the desk gives another name.
        mate = {"config_path": ruby, "name": "robin"}
        server.post(f"/api/sessions/active/{alpha['session_id']}/creatures", mate)
        rail = wide.locator("[data-test=conversation-rail]")
        rail.get_by_text("robin").wait_for(timeout=SHOWN)
        # The folder of the chat, which is open, follows both.
        phone.locator("[data-test=chat-folder]:visible").tap()
        team = phone.locator("[data-test=folder-team]")
        team.get_by_text("robin").wait_for(timeout=SHOWN)
        _rename(rail, "alpha", "opal")
        team.get_by_text("opal").wait_for(timeout=SHOWN)
        phone.go_back()
        team.wait_for(state="detached", timeout=SHOWN)
        field = phone.locator("textarea:visible").last
        field.fill("Are you still there?")
        phone.get_by_role("button", name="Send message", exact=True).tap()
        shows(wide, "Are you still there?")

        # The lists of the phone: a session of the other machine, a new title, a project.
        at(phone, "history")
        shows(phone, "I am with alpha")
        beta = start(reed, "beta", on_node="desk", pwd=str(desk.work))
        shows(phone, "beta")
        old = saved("I am with beta")
        called = f"/api/sessions/{old}/title"
        server.http.put(called, json={"title": "The lighthouse"}).raise_for_status()
        shows(phone, "The lighthouse")
        gamma = start(ruby, "gamma")
        shows(phone, "gamma")
        kept = saved("I am with gamma")
        server.http.delete(f"/api/sessions/active/{gamma['session_id']}")
        project = server.post(
            "/api/projects", {"path": str(harbour), "name": "Harbour"}
        )
        shows(wide, "Harbour")
        its_row = f"[data-test='project-session-{kept}']:visible"
        if not wide.locator(its_row).count():
            here = wide.locator("[data-test=project-row]", has_not_text="desk")
            here.get_by_text(host.work.name, exact=True).click()
        into = wide.locator(f"[data-test='project-{project['id']}']")
        wide.locator(its_row).drag_to(into.locator("[data-test=project-row]"))
        into.locator("[data-test=project-name]").click()
        into.locator(its_row).wait_for(timeout=SHOWN)
        assert wide.locator(its_row).count() == 1
        row = phone.locator(f"[data-test='history-row-{kept}']")
        row.get_by_text("Harbour").first.wait_for(timeout=SHOWN)

        # A pearl on the page of all pearls.
        at(phone, "pearls")
        phone.locator("[data-test=pearls]").wait_for(timeout=SHOWN)
        plan = {"kind": "doc", "title": "Plan", "content": "Water the fern"}
        pearl = server.post(f"{alpha['path']}/pearls", plan)
        shows(phone, "Water the fern")
        [version] = pearl["pearls"][0]["versions"]
        change = {"content": "Feed the newt", "based_on": version["version_id"]}
        one = f"{alpha['path']}/pearls/{pearl['pearl_id']}"
        server.post(f"{one}/versions", change)
        shows(phone, "Feed the newt")
        server.http.delete(one).raise_for_status()
        lacks(phone, "Feed the newt")

        # The phone deletes the session that is open at the desk, whose tab goes.
        ended = f"/api/sessions/active/{beta['session_id']}"
        server.http.delete(ended).raise_for_status()
        at(wide, f"history/{old}")
        shows(wide, "I am with beta")
        shows(wide, "The lighthouse")
        at(phone, "history")
        row = phone.locator(f"[data-test='history-row-{old}']")
        row.locator("[data-test=history-more]").tap()
        # A new sheet drops what still belongs to a double tap.
        phone.wait_for_timeout(600)
        phone.locator("[data-test=history-act-delete]").tap()
        phone.get_by_role("button", name=re.compile("^Delete")).last.tap()
        shows(wide, "“The lighthouse” was deleted")
        lacks(wide, "I am with beta")

        # One that runs, with its chat open at the desk, goes in the same way.
        omega = start(ruby, "omega")
        at(wide, f"session/{omega['session_id']}")
        shows(wide, "I am with omega")
        old = saved("I am with omega")
        for path in (f"active/{omega['session_id']}", old):
            server.http.delete(f"/api/sessions/{path}").raise_for_status()
        shows(wide, "“omega” was deleted")
        lacks(wide, "I am with omega")

        # A channel of a team on both machines gets another name at the desk.
        delta = start(ruby, "delta")
        moss = start(reed, "moss", on_node="desk", pwd=str(desk.work))
        ends = [one["creatures"][0]["creature_id"] for one in (delta, moss)]
        wired = dict(zip(("sender", "receiver"), ends), channel="harbour-news")
        server.post(f"/api/sessions/topology/{delta['session_id']}/connect", wired)
        for page in (wide, phone):
            at(page, f"session/{delta['session_id']}")
        rail = wide.locator("[data-test=conversation-rail]")
        rail.get_by_text("harbour-news").wait_for(timeout=SHOWN)
        phone.locator("[data-test=chat-folder]:visible").tap()
        team.get_by_text("harbour-news").wait_for(timeout=SHOWN)
        _rename(rail, "harbour-news", "pier-news")
        team.get_by_text("pier-news").wait_for(timeout=SHOWN)
        lacks(phone, "harbour-news")
        topology = f"/api/sessions/topology/{moss['session_id']}/channels"
        there = [one["name"] for one in server.get(topology)]
        assert "pier-news" in there and "harbour-news" not in there

        # Each window opens the channel and gets what was said there late; meanwhile more
        # is said.
        def says(words: str) -> None:
            said = {"content": words, "sender": "human"}
            server.post(f"{topology}/pier-news/send", said)

        for page, words in ((wide, "The boat is in"), (phone, "The net is torn")):
            late = _LateHistories(page)
            says(f"{words} at noon")
            place = rail if page is wide else team
            place.get_by_text("pier-news").locator("visible=true").first.click()
            wait_until_sync(
                lambda: page.wait_for_timeout(50) or late.kept, what="the first read"
            )
            says(f"{words} no more")
            page.wait_for_timeout(1000)
            late.come()
            shows(page, f"{words} at noon")
            page.wait_for_timeout(500)
            shows(page, f"{words} no more")
    assert errors == []

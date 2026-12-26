"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.work.work`: which entry the list is
on while entries come and go, and what the keys offer there."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, Place
from kohakuterrarium.terminal.ktui.pages.work import work as module
from kohakuterrarium.terminal.ktui.pages.work.detail import Detail
from kohakuterrarium.terminal.ktui.pages.work.work import WorkPage
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.view.state import Job


class _Frame:
    """The list and the detail without a terminal."""

    def __init__(self, narrow=False):
        self.narrow, self.shown, self.inside = narrow, False, False
        self.at = ""

    @property
    def reading(self):
        return self.shown and (self.inside or not self.narrow)

    def show(self, inside):
        self.shown, self.inside = True, inside

    def hide(self):
        self.shown = False

    def rows(self, groups, at):
        self.at = at

    def detail(self, doc, top=True):
        pass

    def facts(self, text):
        pass


def _page(monkeypatch, listed, narrow=False, jobs=()):
    """A page over ``listed`` (group → actions), which the test changes in place."""
    view = SimpleNamespace(name="coder", jobs={j.job_id: j for j in jobs})
    view.job = lambda job_id: view.jobs.get(job_id)
    shell = SimpleNamespace(
        app=SimpleNamespace(add_document=lambda: None),
        entries={"c": SimpleNamespace(view=view)},
        engine=SimpleNamespace(drives=None),
        interactions=SimpleNamespace(
            redraw=lambda: None,
            find=lambda _id: SimpleNamespace(router=SimpleNamespace()),
        ),
        refresh=lambda: None,
        is_busy=lambda entry: False,
        chrome=SimpleNamespace(),
        forms=SimpleNamespace(is_open=False),
        left_running=SimpleNamespace(find=lambda left_id: left_id == "runs" or None),
    )
    drives = SimpleNamespace(poll=lambda on_change: None, rows=[])
    page = WorkPage(shell, drives)
    page.frame = _Frame(narrow)
    monkeypatch.setattr(
        module,
        "groups",
        lambda *_: [(g, [Entry(a, action=a) for a in v]) for g, v in listed.items()],
    )
    monkeypatch.setattr(page, "_make", lambda item: Detail(shell))
    shell.chrome.go = page.show
    return page


def test_it_opens_on_the_first_entry_and_on_a_named_one(monkeypatch):
    page = _page(monkeypatch, {"needs you": ["ask:1"], "running": ["job:c:a"]})
    page.show(Place(page="work"))
    assert page.at == "ask:1" and page.reads("ask:1")
    page.show(Place(page="work", area=DETAIL, item="job:c:a"))
    assert page.frame.at == "job:c:a" and not page.reads("ask:1")


def test_the_list_stays_on_an_entry_that_moves_and_goes_on_from_one_that_leaves(
    monkeypatch,
):
    listed = {"running": ["job:c:a", "ask:b"], "goals": ["drive:c"]}
    page = _page(monkeypatch, listed)
    page.show(Place(page="work", item="ask:b"))
    listed.update({"running": ["job:c:a"], "finished": ["ask:b"]})
    page.refresh()
    assert page.at == "ask:b", "elsewhere, and still what is read"
    listed.update({"running": ["job:c:a"], "finished": []})
    page.refresh()
    assert page.at == "drive:c", "what took its place"
    listed["goals"] = []
    page.refresh()
    assert page.at == "job:c:a", "else the last one"


@pytest.mark.parametrize("narrow", [False, True])
@pytest.mark.parametrize("ends", ["job:c:quick", "trace:c:quick", "program:runs"])
def test_a_stop_meant_for_work_that_just_ended_stops_no_other(
    monkeypatch, narrow, ends
):
    """A quick call is listed nowhere once it ended, and another one runs below it."""
    listed = {"running": [ends, "job:c:other"]}
    jobs = [Job(name, "bash", kind="tool") for name in ("quick", "other")]
    page = _page(monkeypatch, listed, narrow, jobs)
    entry, stopped = page.shell.entries["c"], []
    entry.view.job_name = lambda job_id: "bash"
    entry.agent = SimpleNamespace(_cancel_job=lambda *job: stopped.append(job))
    page.shell.app.notify = lambda *_: None
    page.show(Place(page="work", item=ends))
    assert "stop" in page.can()
    listed["running"] = ["job:c:other"]
    del entry.view.jobs["quick"]
    page.shell.left_running.find = lambda _id: None
    page.refresh()
    page.refresh()
    assert page.at == ends
    page.key("stop")
    assert not stopped
    page.key("up")
    page.key("stop")
    assert stopped == [("other", "bash")]
    page.refresh()
    page.key("down")
    assert page.at == "job:c:other", "left, so it is gone"


def test_a_form_in_the_details_place_is_not_drawn_over(monkeypatch):
    listed = {"needs you": ["ask:1"], "goals": ["job:c:c"]}
    page = _page(monkeypatch, listed)
    page.show(Place(page="work"))
    page.shell.forms.is_open = True
    drawn = []
    monkeypatch.setattr(page.frame, "detail", lambda doc, top=True: drawn.append(doc))
    listed["needs you"] = []
    page.refresh()
    page.resized()
    assert not drawn
    page.shell.forms.is_open = False
    page.resized()
    page.refresh()
    assert drawn and page.at == "job:c:c"


def test_the_arrows_stop_at_both_ends(monkeypatch):
    page = _page(monkeypatch, {"a": ["job:c:c"], "b": ["drive:d"]})
    page.show(Place(page="work"))
    seen = []
    for key in ("up", "down", "down", "up"):
        page.key(key)
        seen.append(page.at)
    assert seen == ["job:c:c", "drive:d", "drive:d", "job:c:c"]


def test_narrow_goes_in_and_comes_out_on_the_entry_it_was_moved_to(monkeypatch):
    page = _page(monkeypatch, {"a": ["job:c:c", "drive:d"]}, narrow=True)
    page.show(Place(page="work"))
    outside = page.place()
    assert page.can() == {"read", "chat"}
    page.picked(0, "job:c:c")
    assert page.frame.inside and page.place() != outside
    page.key("down")
    page.show(outside)
    assert not page.frame.inside and page.at == "drive:d"


@pytest.mark.parametrize(
    "item, background, offered",
    [
        ("job:c:a", False, {"stop", "background", "chat", "scroll"}),
        ("job:c:a", True, {"stop", "chat", "scroll"}),
        ("job:c:over", False, {"chat", "scroll"}),
        ("none:", False, {"scroll"}),
        ("program:runs", False, {"stop", "scroll"}),
        ("program:over", False, {"scroll"}),
        ("ask:1", False, {"answer", "scroll"}),
    ],
)
def test_the_keys_offer_what_the_entry_can(monkeypatch, item, background, offered):
    job = Job(job_id="a", name="bash", kind="tool", background=background)
    page = _page(monkeypatch, {"x": [item]}, jobs=[job])
    page.show(Place(page="work"))
    assert page.can() == offered


def test_from_a_call_that_waits_one_key_stops_the_job_it_waits_for(monkeypatch):
    holder = Job("bash_1", "bash", kind="tool")
    waits = Job("write_2", "write", kind="tool", waiting_for="bash[1]", holder="bash_1")
    items = {"running": ["job:c:bash_1", "job:c:write_2"]}
    page = _page(monkeypatch, items, jobs=(holder, waits))
    entry, stopped = page.shell.entries["c"], []
    entry.view.job_name = lambda job_id: entry.view.jobs[job_id].name
    entry.agent = SimpleNamespace(_cancel_job=lambda *job: stopped.append(job))
    page.shell.app.notify = lambda *_: None
    page.show(Place(page="work", item="job:c:bash_1"))
    page.key("stop_holder")
    assert "stop_holder" not in page.can() and not stopped, "it waits for nothing"
    page.key("down")
    assert "stop_holder" in page.can()
    page.key("stop_holder")
    assert stopped == [("bash_1", "bash")]
    page.key("stop")
    assert stopped[1:] == [("write_2", "write")]

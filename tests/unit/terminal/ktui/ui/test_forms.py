"""What the reader does with a block's own parts: sort, filter, open, answer, copy, time."""

import re
import threading
import time
from types import SimpleNamespace

import pytest
from kohakutui import App
from kohakutui.ui import Cell, Composer, Stack

from kohakuterrarium.builtins.kt_ui.spec import validate_spec
from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
from kohakuterrarium.terminal.ktui.ui import block
from kohakuterrarium.terminal.ktui.ui import timer
from kohakuterrarium.terminal.ktui.ui.block import (
    BlockView,
    UiContext,
    UiHost,
    WidgetLink,
)
from kohakuterrarium.terminal.ktui.ui.links import NO_BROWSER
from kohakuterrarium.terminal.ktui.ui.reply import ReplyStream


class Desk:
    """A reply on a screen, with what its blocks did to the world around them."""

    def __init__(self, app: App, web: str | None = None):
        self.app = app
        self.host = UiHost()
        self.sent: list[str] = []
        self.copied: list[str] = []
        self.opened: list[str] = []
        self.ctx = UiContext(
            self.host,
            self.sent.append,
            lambda: False,
            lambda: (1, 1),
            copy=self.copied.append,
            open=self.opened.append,
            web=lambda: web,
        )

    def write(self, source: str, chunk: int = 0) -> ReplyStream:
        cell = self.app.transcript.add(Cell(role="assistant"))
        self.reply = ReplyStream(self.app, cell, self.ctx)
        for at in range(0, len(source), chunk or len(source)):
            self.reply.feed(source[at : at + (chunk or len(source))])
        self.reply.close()
        return self.reply

    def by_keys(self) -> None:
        """Full screen, with an input that has the keys: from here on real keys reach it."""
        self.app.set_mode("fullscreen")
        self.app.transcript.update(tab_order="newest")
        composer = self.app.bottom.add(Composer())
        composer.focus()
        self.ctx.leave = composer.focus

        def pump() -> None:
            for ev in self.app.events():
                if ev.kind == "keys":
                    self.host.keys_at(ev.data.get("key"))
                elif not self.host.handle(ev) and ev.kind in ("submit", "action"):
                    self.passed.append(ev)

        self.passed: list = []
        threading.Thread(target=pump, daemon=True).start()

    def press(self, *keys: str) -> None:
        self.app.inject(*({"key": key} for key in keys))

    def until(self, test, what: str) -> None:
        deadline = time.monotonic() + 5
        while not test():
            assert time.monotonic() < deadline, (what, self.screen())
            time.sleep(0.02)

    @property
    def nodes(self) -> list[tuple]:
        """The controls, from top to bottom."""
        return list(self.host.controls)

    def use(self, at: int, kind: str, value=None) -> None:
        data = {"key": self.nodes[at]}
        event = SimpleNamespace(data=data, kind=kind, value=value)
        assert self.host.handle(event)

    def rows(self) -> list[str]:
        """The rows on screen, without the frame and the blank ones."""
        self.app.sync()
        rows = [re.sub(r"^[● ]*[│╭╰▌]?", "", row) for row in self.app.screen()]
        return [row.strip() for row in rows if row.strip("─ ")]

    def screen(self) -> str:
        return "\n".join(self.rows())


@pytest.fixture
def app():
    app = App(
        backend="test", size=(80, 40), interrupt="event", report_keys=True
    ).start()
    yield app
    app.stop()


@pytest.fixture
def desk(app):
    return Desk(app)


TABLE = """<ui title="Plans">
<table sortable filter columns={["plan", {key: "price", label: "Price", format: "currency"}]}
 rows={[["team", 29], ["free", 0], ["business", 199], ["later", null]]}/>
</ui>"""


def _names(desk: Desk) -> list[str]:
    known = ("team", "free", "business", "later")
    return [r.split()[0] for r in desk.rows() if r.split()[0] in known]


def test_a_table_sorts_up_down_and_back_and_filters(desk):
    desk.write(TABLE)
    assert _names(desk) == ["team", "free", "business", "later"]
    desk.use(1, "select", "1")
    assert _names(desk) == ["free", "team", "business", "later"], "as numbers"
    desk.use(1, "select", "1")
    assert _names(desk) == ["business", "team", "free", "later"], "no price stays last"
    desk.use(1, "select", "1")
    assert _names(desk) == ["team", "free", "business", "later"]
    desk.use(1, "select", "0")
    assert _names(desk) == ["business", "free", "later", "team"]
    desk.use(0, "change", " E ")
    desk.use(0, "change", "ee")
    assert _names(desk) == ["free"] and "1 of 4 rows · “ee”" in desk.screen()
    desk.use(0, "change", "zzz")
    assert "no rows match" in desk.screen()
    desk.use(0, "change", "199")
    desk.reply.freeze()
    assert _names(desk) == ["business"] and not desk.nodes, "it freezes as it was left"


def test_sections_open_and_close_and_a_finished_block_shows_everything(desk):
    desk.write("""<ui title="More">
<accordion title="Why"><text>because</text></accordion>
<tabs><tab label="One"><text>first</text></tab><tab label="Two"><text>second</text></tab></tabs>
<tree items={[{label: "src", children: ["main.py"]}]} open={false}/>
</ui>""")
    assert "▸ Why" in desk.screen() and "because" not in desk.screen()
    desk.use(0, "select", "x")
    assert "▾ Why" in desk.screen() and "because" in desk.screen()
    assert "second" not in desk.screen() and "main.py" not in desk.screen()
    desk.reply.freeze()
    for shown in ("because", "first", "second", "main.py"):
        assert shown in desk.screen(), shown


def test_repeated_sections_open_one_by_one_at_every_depth(desk):
    desk.write("""<ui title="Nested">
<each items="[1, 2]" as="a"><stack><each items="[1, 2]" as="b">
<accordion title="{a}.{b}"><text>inside {a}{b}</text></accordion></each></stack></each>
</ui>""")
    desk.use(0, "select", "x")
    assert [r for r in desk.rows() if "inside" in r] == ["inside 11"]


def _notes(desk: Desk) -> list[str]:
    """What the frame of each block on screen says, from top to bottom."""
    says = ("esc leaves", "ctrl+↑ to use", "tab or a click to use", "sent", "answered")
    return [s for row in desk.rows() for s in says if row.endswith(f"─ {s}")]


BLOCK = '<ui title="Pick">\n<button send="picked {0}">take {0}</button>\n</ui>\n'


def test_one_tab_reaches_the_newest_of_many_blocks_and_ctrl_up_an_older_one(desk):
    replies = [desk.write(BLOCK.format(n)) for n in range(21)]
    for older in replies[:-1]:
        older.refresh_hints(quiet=True)
    desk.by_keys()
    newest, before = "tab or a click to use", "ctrl+↑ to use"
    desk.until(lambda: _notes(desk)[-2:] == [before, newest], "how each is reached")
    desk.press("tab")
    desk.until(lambda: _notes(desk)[-2:] == [before, "esc leaves"], "the newest one")
    assert desk.host.inside == "button"
    desk.press("esc")
    desk.until(lambda: desk.host.inside == "", "esc leaves it")
    assert _notes(desk)[-1] == newest and not desk.passed, "and did nothing else"
    desk.press("ctrl+up", "up", "enter")
    desk.until(lambda: _notes(desk)[-2:] == ["esc leaves", newest], "the one before")
    desk.press("enter")
    desk.until(lambda: desk.sent == ["picked 19"], "it is that one's button")
    desk.until(lambda: desk.host.inside == "", "sending gives the keys back")


FORM = """<ui title="Report">
<state who="" what=""/>
<form send="{who}: {what}" submit="Send">
<text_input label="Who" bind="who"/><text_input label="What" bind="what"/>
</form>
</ui>"""


def test_a_form_is_filled_in_with_enter_and_is_said_once(desk):
    reply = desk.write(FORM)
    desk.by_keys()
    desk.press("tab")
    desk.until(lambda: desk.host.inside == "text", "the first field")
    who = desk.host._at
    desk.app.inject({"text": "Ada"}, {"key": "enter"})
    desk.until(lambda: desk.host._at != who, "the second field")
    desk.app.inject({"text": "it broke"}, {"key": "enter"})
    desk.until(lambda: desk.host.inside == "button", "enter goes on to the next one")
    assert not desk.sent, "and sends nothing by itself"
    desk.press("enter", "enter", "enter")
    desk.until(lambda: "✓ sent" in desk.screen(), "it says so")
    desk.until(lambda: desk.host.inside == "", "the keys are back in the input")
    assert desk.sent == ["Ada: it broke"]
    assert _notes(desk) == ["sent"] and not reply.interactive and not desk.nodes
    assert "Ada" in desk.screen() and "[ Send ]" not in desk.screen()


def test_a_button_pressed_twice_in_one_go_says_it_once(desk, monkeypatch):
    desk.write(
        '<ui title="T">\n<state n={0}/>\n<text>n is {n}</text>\n'
        '<button set={{n: n + 1}} send="more">More</button>\n</ui>'
    )
    desk.use(0, "select", "x")
    desk.use(0, "select", "x")
    assert desk.sent == ["more"] and "n is 1" in desk.screen()
    monkeypatch.setattr(block, "DOUBLED", 0.0)
    desk.use(0, "select", "x")
    assert desk.sent == ["more", "more"], "later it is a press of its own"


def test_a_form_of_a_tool_is_the_tools_to_end_and_comes_before_the_blocks(desk):
    posted = []

    def submit(message) -> str:
        posted.append((message.name, message.data))
        return "accepted"

    desk.write(BLOCK.format("this"))
    fields = [{"type": "number", "label": "N", "bind": "n"}]
    form = {"type": "form", "send": "go", "children": fields}
    holder = desk.app.live.add(Stack())
    service = SimpleNamespace(submit_message=submit)
    widget = BlockView(holder, desk.ctx, None, WidgetLink("w1", service))
    widget.show(validate_spec({"state": {"n": 2}, "root": form}), {})
    desk.host.in_front(widget, True)
    desk.by_keys()
    desk.until(lambda: "ctrl+↑ to use" in _notes(desk), "the reply is behind it")
    desk.press("tab")
    desk.until(lambda: desk.host.has_keys(widget), "tab reaches the tool's first")
    desk.use(-1, "select", "x")
    desk.use(-1, "select", "x")
    assert posted == [("go", {"n": 2})] and not desk.sent
    assert widget.interactive and "✓ sent" not in desk.screen()
    desk.host.in_front(widget, False)
    assert "ctrl+↑ to use" not in _notes(desk)


def test_a_quiz_is_answered_once_and_says_so(desk):
    reply = desk.write("""<ui title="Quiz">
<quiz question="2 + 2?" options={[{label: "three", value: "3"}, {label: "four", value: "4"}]}
 answer="4" explain="count them"/>
</ui>""")
    assert reply.interactive and "to use" in desk.screen()
    desk.use(0, "select", 0)
    screen = desk.screen()
    assert "● three" in screen and "○ four" in screen
    assert "✗ the answer is four  count them" in screen
    assert not reply.interactive and "answered" in screen and "to use" not in screen


def test_copy_and_links_reach_the_desktop_only_while_the_block_is_used(desk):
    desk.write("""<ui title="Get it">
<copy label="Install" value="pip install x"/>
<link href="https://example.com/a" label="Docs"/>
<link href="file:///etc/passwd" label="Local"/>
</ui>""")
    assert len(desk.nodes) == 2, "a file is not opened"
    desk.use(0, "select", "x")
    desk.use(1, "select", "x")
    assert desk.copied == ["pip install x"]
    assert desk.opened == ["https://example.com/a"]
    desk.reply.freeze()
    assert not desk.nodes and "pip install x" in desk.screen()
    assert "[ copy ]" not in desk.screen()


HTML = '<ui title="Map">\n<html title="City map"><p>hello</p></html>\n</ui>'


def test_an_html_view_is_offered_in_a_browser_only_when_a_server_has_it(app):
    alone = Desk(app)
    alone.write(HTML)
    assert not alone.nodes and NO_BROWSER in alone.screen()
    served = Desk(app, web="http://127.0.0.1:8001/?open=session/s1")
    served.write(HTML)
    served.use(0, "select", "x")
    assert served.opened == ["http://127.0.0.1:8001/?open=session/s1"]


def test_the_browser_gets_the_session_a_server_runs():
    session = SimpleNamespace(session_id="team 1", base_url="http://127.0.0.1:8001")
    served = SimpleNamespace(
        engine=SimpleNamespace(keeps_running=True, session=session)
    )
    page = KtuiShell._web_page(served)
    assert page == "http://127.0.0.1:8001/?open=session/team%201"
    here = SimpleNamespace(engine=SimpleNamespace(session=session))
    assert KtuiShell._web_page(here) is None


@pytest.mark.parametrize(
    ("source", "framed"),
    [
        ('<callout title="Note">x</callout>', False),
        ('<callout title="Note">x</callout>\n<progress value={3}/>', False),
        ('<ui title="T">\n<callout title="Note">x</callout>\n</ui>', True),
        ("<ui>\n<state a={1}/>\n" '<slider label="A" bind="a"/>\n</ui>', True),
    ],
)
def test_a_frame_only_where_it_says_something(desk, source, framed):
    desk.write(source, chunk=7)
    desk.app.sync()
    assert ("╭─" in "\n".join(desk.app.screen())) == framed


def test_a_chart_follows_its_data_and_keeps_its_gaps(desk):
    desk.write("""<ui title="Calc">
<state n={2} other={1}/>
<chart kind="line" title="t" labels={["a", "b", "c"]} series={[{name: "s", data: [1, null, n]}]}/>
<slider label="N" bind="n" min={0} max={9}/><slider label="O" bind="other" min={0} max={9}/>
</ui>""")

    def chart() -> str:
        return desk.screen().partition("N ")[0]

    before = chart()
    desk.use(1, "change", 5)
    assert chart() == before
    desk.use(0, "change", 7)
    after = chart()
    assert "7" in after and "7" not in before
    desk.use(0, "change", 2)
    assert chart() == before, "nothing is left of the data in between"


def test_points_stand_where_their_x_is(desk):
    desk.write("""<ui title="Points">
<chart kind="scatter" series={[{name: "s", data: [[1, 1], [2, 1], [21, 1]]}]}/>
</ui>""")
    desk.app.sync()
    row = next(r for r in desk.app.screen() if r.count("•") > 1)
    first, second, third = (m.start() for m in re.finditer("•", row))
    assert third - second > 10 * (second - first)


TIMER = '<ui title="Time">\n<timer label="Break" seconds={60} autostart/>\n</ui>'


def test_a_timer_ticks_pauses_and_stops_with_its_block(desk, monkeypatch):
    now, ticks = 100.0, []

    def call_later(seconds, tick):
        ticks.append(tick)
        return SimpleNamespace(cancel=lambda: None)

    loop = SimpleNamespace(call_later=call_later)
    monkeypatch.setattr(timer, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(
        timer, "asyncio", SimpleNamespace(get_running_loop=lambda: loop)
    )
    desk.write(TIMER, chunk=9)
    assert "01:00" in desk.screen() and "[ pause ]" in desk.screen()
    now += 1
    ticks[-1]()
    assert "00:59" in desk.screen(), "by itself"
    now += 9
    desk.use(0, "select", "toggle")
    assert "00:50" in desk.screen() and "[ start ]" in desk.screen()
    desk.use(0, "select", "toggle")
    now += 5
    desk.reply.freeze()
    assert "00:45" in desk.screen() and "[" not in desk.screen()
    now += 20
    ticks[-1]()
    assert "00:45" in desk.screen(), "it does not go on in the transcript"


def test_a_tools_widget_has_one_title_and_keeps_what_was_opened(desk):
    def spec(title: str, body: str) -> dict:
        opened = {
            "type": "accordion",
            "title": "More",
            "children": [{"type": "text", "value": body}],
        }
        return validate_spec({"title": title, "root": opened})

    link = WidgetLink("w1", SimpleNamespace())
    holder = desk.app.transcript.add(Cell(role="system"))
    block = BlockView(holder, desk.ctx, None, link)
    block.show(spec("First", "one"), {})
    desk.use(0, "select", "x")
    block.show(spec("Second", "two"), {})
    screen = desk.screen()
    assert "Second" in screen and "First" not in screen and "two" in screen
    block.title = "The tool's"
    block.draw()
    assert "The tool's" in desk.screen() and "Second" not in desk.screen()

"""Integration test for ``kohakuterrarium.browser``: a creature and a standalone component.

The comprehensive usage example for ``browser/``: a real :class:`Agent` built
from an on-disk creature config that enables the ``browser`` plugin, driven by
a ``ScriptedLLM`` that speaks native tool calls, against a loopback fixture
site, through real Chromium and the session's real filtering proxy. The LLM is
the only seam; the plugin is toggled through ``agent_toggle_plugin``, the
helper behind the Studio and HTTP plugin switches. A second workflow uses the
runtime as a library, with no plugin and no agent, the way a tool such as
``web_fetch`` would.

Skips when Playwright or its Chromium is missing; any other launch failure
fails. Every await is bounded, so a hang fails with its own message.
"""

import asyncio
import base64
import json
import re
import threading
import time
from collections import deque
from types import SimpleNamespace

import pytest

from kohakuterrarium import browser
from kohakuterrarium.browser.actions.effect import NO_FIELD, NOTHING_SEEN, SAME_TEXT
from kohakuterrarium.browser.errors import BrowserClosedError, BrowserUnavailableError
from kohakuterrarium.builtins.plugins.browser.reading import read_page_for
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.creature.modules import (
    agent_toggle_plugin,
)
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.browser.site import (
    FixtureSite,
    browsers_env,
    process_alive,
    suspend_process,
)
from tests.helpers.waiting import finish_within

pytestmark = [pytest.mark.xdist_group("browser"), pytest.mark.timeout(120)]

LIMIT_S = 30.0
EXIT_BOUND_S = 20.0
WRAP_UP = "Done."
REPORT = b"team,seats\nkohaku,5\n"
UPLOAD = b"kohaku upload payload\n"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
CONFIG = """\
name: browser_tester
system_prompt_file: system.md
controller:
  model: scripted
  tool_format: native
input:
  type: none
output:
  type: stdout
plugins:
  - name: browser
    options:
      allow_loopback: true
      allow_hosts: ["127.0.0.1:{port}", "localhost:{port}", "169.254.169.254"]
      action_timeout_s: 8
      nav_timeout_s: 15
      secrets:
        pw:
          env: KT_T_SITE_PW
          origins: ["http://127.0.0.1:{port}"]
"""
SITE_SECRET = "site-secret-7731"


class StepLLM(ScriptedLLM):
    """A ``ScriptedLLM`` speaking native tool calls: queued steps, then a wrap-up reply."""

    def __init__(self) -> None:
        super().__init__([WRAP_UP])
        self.queue: deque[NativeToolCall | list[NativeToolCall] | str] = deque()
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        self.call_count += 1
        step = self.queue.popleft() if self.queue else WRAP_UP
        if not isinstance(step, str):
            self.last_tool_calls = step if isinstance(step, list) else [step]
            yield ""
        else:
            self.last_tool_calls = []
            yield step


async def within(awaitable, what: str, limit: float = LIMIT_S):
    """Await ``awaitable``, failing the test when it takes longer than ``limit``."""
    return await finish_within(awaitable, what, limit)


class Creature:
    """Drives the agent one tool call per turn, as a model would, and reads what it saw."""

    def __init__(self, agent: Agent, llm: StepLLM) -> None:
        self.agent = agent
        self.llm = llm
        self.steps = 0
        self.parts: list[dict] = []

    def script(self, tool: str, **args) -> str:
        """Queue one native call of ``tool`` and its wrap-up; the prompt that starts it."""
        self.steps += 1
        call = NativeToolCall(f"call_{self.steps}", tool, json.dumps(args))
        self.llm.queue.extend([call, WRAP_UP])
        return f"step {self.steps}: {tool}"

    async def together(self, *calls: tuple[str, dict]) -> list[str]:
        """Run one turn with ``calls`` in one answer; the text of each result."""
        self.steps += 1
        prompt = f"step {self.steps}: {len(calls)} calls"
        answer = [
            NativeToolCall(f"call_{self.steps}_{n}", tool, json.dumps(args))
            for n, (tool, args) in enumerate(calls)
        ]
        self.llm.queue.extend([answer, WRAP_UP])
        seen = len(self.llm.call_log)
        result = await within(self.agent.run(prompt), prompt)
        assert result.ok, (prompt, result.error)
        told = [m for m in self.llm.call_log[seen + 1] if m.get("role") == "tool"]
        return [str(message["content"]) for message in told[-len(calls) :]]

    async def call(self, tool: str, **args) -> str:
        """Run one turn whose only tool call is ``tool``; the tool result the model saw."""
        prompt = self.script(tool, **args)
        seen = len(self.llm.call_log)
        result = await within(self.agent.run(prompt), prompt)
        assert result.ok, (prompt, result.error)
        follow_up = self.llm.call_log[seen + 1]
        message = next(m for m in reversed(follow_up) if m.get("role") == "tool")
        content = message["content"]
        self.parts = content if isinstance(content, list) else []
        if isinstance(content, str):
            return content
        return "\n".join(p.get("text", "") for p in content if p.get("type") == "text")


def ref_of(text: str, role: str, name: str) -> str:
    match = re.search(rf'{role} "{re.escape(name)}"[^\n]*?\[ref=(\w+)\]', text)
    assert match, f"no {role} {name!r} in:\n{text}"
    return match.group(1)


def page_line(text: str, index: int = 2) -> str:
    """Line ``index`` of a result: header, wrapper opening, then the page's own lines."""
    return text.split("\n")[index]


async def browser_pids(plugin) -> list[int]:
    """Every process of the plugin's running browser, the browser process first."""
    pids = await within(plugin.session.process_ids(), "process_ids")
    assert pids and process_alive(pids[0])
    return pids


async def survivors(pids: list[int], bound: float = EXIT_BOUND_S) -> list[int]:
    """The pids still running after waiting up to ``bound`` seconds for them to exit."""
    alive = list(pids)
    for _ in range(int(bound / 0.1)):
        alive = [pid for pid in alive if process_alive(pid)]
        if not alive:
            break
        await asyncio.sleep(0.1)
    return alive


def serve_slowly(arrived: threading.Event, release: threading.Event):
    """A route that reports its request arrived, then answers once released."""

    def route(handler) -> None:
        arrived.set()
        release.wait(LIMIT_S)
        handler.send_response(200)
        handler.send_header("Content-Length", "2")
        handler.end_headers()
        handler.wfile.write(b"ok")

    return route


def items_page(number: int):
    """Page ``number`` of three; its server is slow on page 2 and ``Next`` ends on 3."""
    more = f'<a href="/items/{number + 1}">Next</a>' if number < 3 else ""
    items = "".join(
        f'<section aria-label="Item {n}"><button onclick="fetch(\'/deleted/{number}\')">'
        "Delete</button></section>"
        for n in ((1, 2) if number == 3 else range(1, number + 3))
    )
    body = (
        f"<!doctype html><title>Items</title><h1>Page {number} of 3</h1>{items}{more}"
        "<button onclick=\"fetch('/pressed'); this.nextSibling.textContent = "
        "'Counted to ' + ++n\">Count</button><p></p><script>let n = 0</script>"
    ).encode()

    def route(handler) -> None:
        time.sleep(1.0 if number == 2 else 0)
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    return route


KEY = {"kind": "press", "key": "a"}
AT_FOCUS = {"kind": "type", "text": "hi"}
IN_FIELD = {"kind": "type", "name": "A", "text": "hi"}
# What a page does with keys, and what each action on it is told besides ``done``.
EFFECTS = [
    ("<p>Text only", [(KEY, NOTHING_SEEN), (AT_FOCUS, NO_FIELD)]),
    ("<input type=password autofocus>", [(AT_FOCUS, ""), (KEY, "")]),
    (
        "<input aria-label=A oninput=\"this.value = ''\">",
        [(IN_FIELD, SAME_TEXT), ({**IN_FIELD, "slowly": True}, SAME_TEXT)],
    ),
    # a page that took the key and answers only later
    (
        "<script>onkeydown = event => { event.preventDefault();"
        "setTimeout(() => document.body.append('late'), 3000) }</script>",
        [(KEY, ""), (AT_FOCUS, "")],
    ),
    # a game whose text never changes
    (
        "<canvas id=c></canvas><script>let x = 0; onkeydown = () => {"
        "c.getContext('2d').fillRect(x += 20, 9, 9, 9) }</script>",
        [(KEY, ""), (AT_FOCUS, "")],
    ),
    # an editor that takes the text out of a hidden field and draws it
    (
        "<canvas id=c></canvas><textarea aria-label=A oninput=\"c.getContext('2d')"
        ".fillRect(9, 9, 9, 9); this.value = ''\"></textarea>",
        [({**IN_FIELD, "slowly": True}, "")],
    ),
]


@pytest.fixture
def sites():
    """The fixture site the creature tests, and a loopback listener it must never reach."""
    site, listener = FixtureSite(), FixtureSite()
    yield site, listener
    site.close()
    listener.close()


class TestBrowserIntegration:
    """``browser/`` driven the way a creature drives it: plugin, tools, session, proxy."""

    async def test_creature_browses_a_site_end_to_end(
        self, sites, tmp_path, monkeypatch
    ):
        """navigate with page text → snapshot → batch + delta → dialog → new tab
        with its text → tab cap → upload → download → screenshot → eval → blocked
        egress → stale ref → interrupt → a list over three pages by name, two of a
        name, a repeat that runs out and one that is interrupted → blocked redirect stops its batch → a frame
        from another origin → a secret refused in that frame and typed in its own
        → a frame ref from the frame's earlier page → a hung browser killed → runtime
        disable / enable → stop, with no Chromium left behind."""
        pytest.importorskip("playwright.async_api")
        for name, value in browsers_env().items():
            monkeypatch.setenv(name, value)
        monkeypatch.setenv("KT_T_SITE_PW", SITE_SECRET)
        site, listener = sites
        arrived, release = threading.Event(), threading.Event()
        site.routes["/api/slow"] = serve_slowly(arrived, release)
        for path in ("/api/profile", "/api/delete", "/api/upload", "/api/helpful"):
            site.file(path, b"ok", "text/plain")
        site.html(
            "/leave.html",
            '<!doctype html><title>Leave</title><a href="/out">Archive copy</a>',
        )
        site.redirect("/out", listener.url("/archive"))
        site.file(
            "/report.csv",
            REPORT,
            "text/csv",
            **{"Content-Disposition": 'attachment; filename="report.csv"'},
        )
        creature_dir, work = tmp_path / "creature", tmp_path / "work"
        creature_dir.mkdir()
        work.mkdir()
        (creature_dir / "system.md").write_text("You test web apps in a browser.\n")
        (creature_dir / "config.yaml").write_text(CONFIG.format(port=site.port))
        llm = StepLLM()
        agent = await Agent.build(creature_dir, llm=llm, pwd=str(work), io="headless")
        plugin = agent.plugins.get_plugin("browser")
        creature = Creature(agent, llm)
        pids: list[int] = []
        try:
            await within(agent.start(), "agent.start")
            # Navigate: the browser launches on the first call.
            app = site.url(f"/workflow.html?probe={listener.port}")
            page = await creature.call("browser_navigate", url=app)
            if plugin.session.state != "ready":
                try:
                    await within(plugin.session.navigate(app), "direct navigate")
                except BrowserUnavailableError as exc:
                    pytest.skip(f"no Chromium for Playwright: {exc}")
                pytest.fail(f"the first navigation failed:\n{page}")
            assert page.startswith(f"[t1] {app}\n<page_content")
            assert page.split("\n")[1].startswith('<page_content id="')
            assert 'trust="untrusted"' in page.split("\n")[1]
            assert site.hits["/workflow.html"] == 1
            assert '- heading "Team settings" [level=1]' in page
            assert "- main:" in page and "- main [ref=" not in page
            assert "more lines" not in page

            # Snapshot: refs for every control the workflow uses.
            snapshot = await creature.call("browser_snapshot")
            refs = {
                name: ref_of(snapshot, role, name)
                for role, name in (
                    ("textbox", "Display name"),
                    ("combobox", "Theme"),
                    ("checkbox", "Accept terms"),
                    ("button", "Save profile"),
                    ("button", "Read notice"),
                    ("button", "Dismiss notice"),
                    ("button", "Delete account"),
                    ("link", "Open help"),
                    ("button", "Attachment"),
                    ("link", "Download report"),
                    ("button", "Load slow data"),
                    ("button", "Run probes"),
                )
            }
            assert ref_of(page, "button", "Save profile") == refs["Save profile"]

            # Another tool reads a page through the agent's shared browser; the
            # creature's tab, refs and next batch are untouched.
            tool_context = SimpleNamespace(
                runtime_services=plugin.runtime_services(None)
            )
            shared = await within(browser.agent_session(tool_context), "agent_session")
            assert shared is plugin.session
            help_page = await within(
                shared.read_page(site.url("/help.html")), "read_page"
            )
            assert (help_page.title, help_page.status) == ("Help fixture", 200)
            assert "Help centre" in help_page.text
            assert [tab.id for tab in shared._tabs] == ["t1"]
            assert site.hits["/help.html"] == 1

            # One batch fills and submits the form; the result is a delta.
            saved = await creature.call(
                "browser_act",
                actions=[
                    {"kind": "type", "ref": refs["Display name"], "text": "Grace"},
                    {"kind": "select", "ref": refs["Theme"], "values": ["Dark"]},
                    {"kind": "check", "ref": refs["Accept terms"]},
                    {"kind": "click", "ref": refs["Save profile"]},
                    {"kind": "wait", "text": "Saved profile for Grace"},
                ],
            )
            assert site.bodies["/api/profile"] == [
                b'{"name":"Grace","theme":"Dark","terms":true}'
            ]
            assert "Actions: 5 of 5 done" in saved
            assert "status: Saved profile for Grace" in saved
            assert "Page changes" in saved and "Page now" not in saved

            # A confirm dialog: pending until answered, nothing sent before.
            deleting = await creature.call(
                "browser_act",
                actions=[{"kind": "click", "ref": refs["Delete account"]}],
            )
            assert "dialog pending: confirm" in deleting.split("\n")[0]
            assert 'Dialog pending: confirm "Delete the account?"' in deleting
            blocked_by_dialog = await creature.call("browser_snapshot")
            assert "is waiting for an answer" in blocked_by_dialog
            assert "/api/delete" not in site.hits
            await creature.call(
                "browser_act",
                actions=[
                    {"kind": "dialog", "accept": True},
                    {"kind": "wait", "text": "Account deleted"},
                ],
            )
            assert site.hits["/api/delete"] == 1

            # A link that opens a new tab, then work inside that tab.
            help_page = await creature.call(
                "browser_act", actions=[{"kind": "click", "ref": refs["Open help"]}]
            )
            assert f"[t2] {site.url('/help.html')}" in help_page
            assert "Tab t2 now:" in help_page
            assert "Was this page helpful?" in help_page
            assert "origin=" not in help_page
            tabs = await creature.call("browser_tabs", action="list")
            assert "* [t2] " + site.url("/help.html") in tabs
            await creature.call(
                "browser_act",
                actions=[
                    {
                        "kind": "click",
                        "ref": ref_of(help_page, "button", "Mark helpful"),
                    },
                    {"kind": "wait", "text": "Thanks for the feedback"},
                ],
            )
            assert site.hits["/api/helpful"] == 1
            closed = await creature.call("browser_tabs", action="close", tab="t2")
            assert "Tabs (1, active t1)" in closed

            # The tab cap holds for tabs the tools open: the next one is refused.
            plugin.session._max_tabs = 2
            second = await creature.call(
                "browser_tabs", action="new", url="about:blank"
            )
            assert "[t3] about:blank" in second
            blank_snapshot = await creature.call("browser_snapshot", tab="t3")
            for result in (second, blank_snapshot):
                assert "(no accessible content)" in result
                assert "may still be loading" not in result
            refused_tab = await creature.call("browser_tabs", action="new")
            assert "the limit of 2 open tabs is reached" in refused_tab
            await creature.call("browser_tabs", action="close", tab="t3")
            plugin.session._max_tabs = 20

            # Upload a file from the working directory.
            (work / "notes.txt").write_bytes(UPLOAD)
            await creature.call(
                "browser_act",
                actions=[
                    {"kind": "upload", "ref": refs["Attachment"], "files": [0]},
                    {"kind": "wait", "text": "Uploaded notes.txt"},
                ],
                files=["notes.txt"],
            )
            assert site.bodies["/api/upload"] == [UPLOAD]

            # Download: saved under the working directory and reported.
            downloaded = await creature.call(
                "browser_act",
                actions=[{"kind": "click", "ref": refs["Download report"]}],
            )
            # One that takes longer than a step is told with a later one.
            while "Download in progress: report.csv" in downloaded:
                downloaded = await creature.call("browser_snapshot")
            saved_report = work / "browser-downloads" / "report.csv"
            assert saved_report.read_bytes() == REPORT
            assert f"Downloaded: report.csv → {saved_report}" in downloaded

            # Screenshot: the model receives the image, and the file is saved.
            shot = await creature.call("browser_screenshot", path="shots/page.png")
            png = (work / "shots" / "page.png").read_bytes()
            assert png.startswith(PNG_MAGIC)
            assert "Screenshot: 1280x800 CSS px, image/png" in shot
            images = [p for p in creature.parts if p.get("type") == "image_url"]
            assert len(images) == 1
            url = images[0]["image_url"]["url"]
            assert base64.b64decode(url.split("base64,", 1)[1]) == png

            # Script reads page state the earlier batch stored.
            evaluated = await creature.call(
                "browser_eval", expression="() => localStorage.getItem('profile')"
            )
            assert json.loads(json.loads(page_line(evaluated))) == {
                "name": "Grace",
                "theme": "Dark",
                "terms": True,
            }

            # Egress: a metadata address and an unlisted loopback port are blocked.
            probes = await creature.call(
                "browser_act",
                actions=[
                    {"kind": "click", "ref": refs["Run probes"]},
                    {"kind": "wait", "text": "Probes finished"},
                ],
            )
            assert "Blocked 2 requests:" in probes
            assert (
                "169.254.169.254:80 (address 169.254.169.254 is link-local)" in probes
            )
            assert f"127.0.0.1:{listener.port} (" in probes
            stolen = await creature.call("browser_navigate", url=listener.url("/steal"))
            assert "127.0.0.1 is not in allow_hosts" in stolen
            assert listener.total_hits() == 0

            # A ref whose element is gone fails at once, not after the timeout.
            await creature.call(
                "browser_act",
                actions=[{"kind": "click", "ref": refs["Dismiss notice"]}],
            )
            stale = await creature.call(
                "browser_act",
                actions=[{"kind": "click", "ref": refs["Read notice"]}],
            )
            ref = refs["Read notice"]
            assert f"click {ref}: failed" in stale
            assert f"ref {ref} is no longer on the page" in stale
            assert "timed out" not in stale

            # Interrupt a batch while its request is in flight; the next call works.
            prompt = creature.script(
                "browser_act",
                actions=[
                    {"kind": "click", "ref": refs["Load slow data"]},
                    {"kind": "wait", "text": "Slow data loaded"},
                ],
            )
            turn = asyncio.create_task(agent.run(prompt))
            assert await within(asyncio.to_thread(arrived.wait, LIMIT_S), "slow call")
            agent.interrupt()
            interrupted = await within(turn, "the interrupted turn")
            assert (
                interrupted.status == "interrupted" and interrupted.interrupted_by_user
            )
            llm.queue.clear()
            release.set()
            after = await creature.call("browser_snapshot", query="status")
            assert after.startswith(f"[t1] {app}\n<page_content")

            # One list goes on over three pages, the second of them slow: controls are
            # found by name, as every page numbers them anew.
            next_link = {"role": "link", "name": "Next"}
            delete = {"role": "button", "name": "Delete"}
            for number in (1, 2, 3):
                site.routes[f"/items/{number}"] = items_page(number)
                site.file(f"/deleted/{number}", b"ok", "text/plain")
            site.file("/pressed", b"ok", "text/plain")
            await creature.call("browser_navigate", url=site.url("/items/1"))
            walked = await creature.call(
                "browser_act",
                actions=[
                    {
                        "kind": "repeat",
                        "steps": [{"kind": "click", **next_link}],
                        "until": {"control_gone": next_link},
                    },
                    {"kind": "click", **delete, "nth": 2},
                    {"kind": "wait", "until": {"text": "Page 3 of 3"}, "timeout": 5},
                ],
            )
            assert '1. repeat until link "Next" gone: done — held after round 2' in (
                walked
            )
            assert "Actions: 3 of 3 done" in walked and "/items/3" in walked
            assert [site.hits[f"/items/{n}"] for n in (1, 2, 3)] == [1, 1, 1]
            assert site.hits["/deleted/3"] == 1 and "/deleted/1" not in site.hits

            # Two of a name press nothing; the refs of the answer choose one.
            unclear = await creature.call(
                "browser_act", actions=[{"kind": "click", **delete}]
            )
            first, second = re.findall(r'button "Delete" \[ref=(\w+)\] in', unclear)
            assert f"2 controls are called this ({first}, {second})" in unclear
            assert site.hits["/deleted/3"] == 1
            await creature.call(
                "browser_act", actions=[{"kind": "click", "ref": first}]
            )
            assert site.hits["/deleted/3"] == 2

            # A repeat ends after its rounds and says so; an interrupt ends it before.
            again = {"kind": "repeat", "steps": [{"kind": "click", "name": "Count"}]}
            in_vain = await creature.call(
                "browser_act",
                actions=[
                    {**again, "times": 3, "until": {"text": "Counted to 100"}},
                    {"kind": "click", **delete, "nth": 1},
                ],
            )
            assert "failed — still not so after 3 rounds" in in_vain
            assert "not executed" in in_vain and "Counted to 3" in in_vain
            assert site.hits["/deleted/3"] == 2
            prompt = creature.script("browser_act", actions=[{**again, "times": 500}])
            turn = asyncio.create_task(agent.run(prompt))
            async with asyncio.timeout(LIMIT_S):
                while site.hits["/pressed"] < 5:
                    await asyncio.sleep(0.02)
            agent.interrupt()
            assert (await within(turn, "the interrupted list")).status == "interrupted"
            llm.queue.clear()
            await creature.call("browser_snapshot")
            pressed = site.hits["/pressed"]
            await asyncio.sleep(0.5)
            assert site.hits["/pressed"] == pressed < 500

            # Keys that change nothing are told, and only they.
            for number, (body, steps) in enumerate(EFFECTS):
                site.html(
                    f"/keys/{number}", f"<!doctype html><title>Keys</title>{body}"
                )
                await creature.call("browser_navigate", url=site.url(f"/keys/{number}"))
                told = await creature.call(
                    "browser_act", actions=[action for action, _ in steps]
                )
                assert f"Actions: {len(steps)} of {len(steps)} done" in told
                for line, (_, says) in zip(told.split("\n")[2:], steps):
                    kept = [s for s in (NO_FIELD, NOTHING_SEEN, SAME_TEXT) if s in line]
                    assert kept == ([says] if says else []), (body, line)

            # A click that redirects to a forbidden host reads as a blocked navigation.
            leave = await creature.call("browser_navigate", url=site.url("/leave.html"))
            left_out = await creature.call(
                "browser_act",
                actions=[
                    {"kind": "click", "ref": ref_of(leave, "link", "Archive copy")},
                    {"kind": "wait", "seconds": 0.1},
                ],
            )
            target = f"127.0.0.1:{listener.port}"
            assert (
                f"1. click {ref_of(leave, 'link', 'Archive copy')}: failed — it led to "
                f"{target}, which the browser network policy blocked"
            ) in left_out
            assert "the page did not load" in left_out
            assert "Actions: 0 of 2 done; stopped at 1 (failed)" in left_out
            assert "2. wait 0.1 s: not executed" in left_out
            assert "Navigation blocked: " in left_out and "Navigated:" not in left_out
            assert "Blocked 1 request" not in left_out
            assert listener.total_hits() == 0

            # A frame from another origin names that origin on its line.
            inner = site.url("/frame_inner.html", host="localhost")
            site.html(
                "/framed.html",
                '<!doctype html><title>Framed</title><iframe src="/frame_inner.html">'
                f'</iframe><iframe src="{inner}"></iframe>',
            )
            framed = await creature.call(
                "browser_navigate", url=site.url("/framed.html")
            )
            body = framed.split("</page_content>")[0]
            frames = [line.strip() for line in body.splitlines() if "- iframe" in line]
            foreign = f"[origin=http://localhost:{site.port}]:"
            assert len(frames) == 2, body
            assert "origin=" not in frames[0] and frames[1].endswith(foreign), frames
            assert framed.count("origin=") == 1
            assert body.count('- button "Frame button"') == 2

            # A secret is typed only into its own origin, frame by frame.
            own, foreign_input = re.findall(
                r'textbox "Frame input"[^\n]*?\[ref=(\w+)\]', framed
            )
            assert own.startswith("f") and foreign_input.startswith("f")
            refused_secret = await creature.call(
                "browser_act",
                actions=[{"kind": "type", "ref": foreign_input, "secret": "pw"}],
            )
            assert (
                f"type {foreign_input}: failed — refused: secret pw may be typed only "
                f"into http://127.0.0.1:{site.port}; {foreign_input} is on "
                f"http://localhost:{site.port}"
            ) in refused_secret
            typed_secret = await creature.call(
                "browser_act", actions=[{"kind": "type", "ref": own, "secret": "pw"}]
            )
            assert f"1. type {own}: done — typed secret pw" in typed_secret
            assert SITE_SECRET not in refused_secret + typed_secret
            shown = await creature.call("browser_snapshot")
            assert f'[ref={own}]: "[secret:pw]"' in shown or (
                f"[ref={own}]: [secret:pw]" in shown
            ), shown
            assert SITE_SECRET not in shown
            in_frame = ref_of(framed, "button", "Frame button")
            await creature.call(
                "browser_eval",
                expression="() => { const f = document.querySelector('iframe'); "
                "f.src = f.src; }",
            )
            await asyncio.sleep(1.0)
            left_frame = await creature.call(
                "browser_act", actions=[{"kind": "click", "ref": in_frame}]
            )
            assert f"ref {in_frame} is from a page its frame has since left" in (
                left_frame
            )

            # A hung browser: the call times out and the forced kill leaves nothing.
            hung = await browser_pids(plugin)
            suspend_process(hung[0])
            stuck = await creature.call("browser_snapshot")
            assert "state was lost" in stuck, stuck
            left = await survivors(hung)
            assert left == [], f"alive after a forced kill: {left} of {hung}"
            back = await creature.call("browser_navigate", url=app)
            assert "Browser state was lost (the browser stopped responding)" in back

            # Disable at runtime: the browser exits and the tools refuse.
            pids = await browser_pids(plugin)
            await agent_toggle_plugin(agent, "browser", False)
            left = await survivors(pids)
            assert left == [], f"alive after disable: {left} of {pids}"
            assert "browser_snapshot" not in {
                schema.name for schema in agent.controller._get_native_tool_schemas()
            }
            with pytest.raises(BrowserClosedError):
                await plugin.runtime_services(None)["browser"].prepare(None)
            refused = await creature.call("browser_snapshot")
            assert "browser_snapshot' is not available to this agent now" in refused

            # Enable again: a fresh browser serves the next call.
            await agent_toggle_plugin(agent, "browser", True)
            fresh = await creature.call("browser_navigate", url=app)
            assert fresh.startswith(f"[t1] {app}\n<page_content")
            assert site.hits["/workflow.html"] == 3
            old, pids = pids, await browser_pids(plugin)
            assert set(pids).isdisjoint(old)
        finally:
            release.set()
            await within(agent.stop(), "agent.stop")
        # Stop: no Chromium process of this test survives.
        left = await survivors(pids)
        assert left == [], f"alive after stop: {left} of {pids}"
        with pytest.raises(BrowserClosedError):
            await plugin.runtime_services(None)["browser"].prepare(None)
        assert plugin.session.state == "closed"

    async def test_a_component_reads_pages_without_a_creature(
        self, sites, tmp_path, monkeypatch
    ):
        """a session with no plugin and no agent → read under an external check →
        a redirect the check refuses → a loopback URL the policy refuses → a URL
        that only downloads → ``async with`` exit, no Chromium left → the one-shot
        helper → the framework-aware read under a real sandbox: allowed, a redirect
        hop its allowlist refuses, refused under os_enforce=require → nothing
        written."""
        pytest.importorskip("playwright.async_api")
        for name, value in browsers_env().items():
            monkeypatch.setenv(name, value)
        site, listener = sites
        site.html(
            "/rendered",
            "<!doctype html><title>Loading</title><main id=app></main><script>"
            "app.innerHTML = '<h1>Rendered</h1><p>Seats: 5</p>';"
            "document.title = 'Rendered'</script>",
        )
        site.redirect("/away", listener.url("/landing"))
        site.file(
            "/report.csv",
            REPORT,
            "text/csv",
            **{"Content-Disposition": 'attachment; filename="report.csv"'},
        )
        refused = {listener.port}
        asked: list[tuple[str, int]] = []

        class Sandbox:
            """Stands in for the sandbox's ``network_policy`` runtime service."""

            def check(self, host: str, port: int) -> str | None:
                asked.append((host, port))
                return "port closed by the sandbox" if port in refused else None

        monkeypatch.chdir(tmp_path)
        options = browser.BrowserOptions(
            allow_loopback=True, action_timeout_s=8, nav_timeout_s=15
        )
        session = browser.BrowserSession(options, external_check=Sandbox().check)
        pids: list[int] = []
        async with session:
            try:
                page = await within(session.read_page(site.url("/rendered")), "read")
            except browser.BrowserUnavailableError as exc:
                pytest.skip(f"no Chromium for Playwright: {exc}")
            assert (page.url, page.status, page.title) == (
                site.url("/rendered"),
                200,
                "Rendered",
            )
            assert page.text.splitlines() == ["Rendered", "", "Seats: 5"]
            assert "<h1>Rendered</h1>" in page.html
            assert ("127.0.0.1", site.port) in asked
            pids = await within(session.process_ids(), "process_ids")
            assert pids and process_alive(pids[0])

            with pytest.raises(browser.NavigationBlockedError) as caught:
                await within(session.read_page(site.url("/away")), "blocked read")
            assert "port closed by the sandbox" in str(caught.value)
            assert listener.total_hits() == 0

            strict = browser.BrowserSession(
                browser.BrowserOptions(allow_loopback=False)
            )
            with pytest.raises(browser.NavigationBlockedError, match="loopback"):
                await strict.read_page(site.url("/rendered"))
            assert strict.state == "new"
            await strict.close()

            with pytest.raises(browser.NavigationError, match="started a download"):
                await within(session.read_page(site.url("/report.csv")), "download")
            listing = await within(session.tabs_list(), "tabs_list")
            assert [tab["tab"] for tab in listing.meta["tabs"]] == ["t1"]
        assert session.state == "closed"
        left = await survivors(pids)
        assert left == [], f"alive after async with: {left} of {pids}"

        once = await within(
            browser.read_page(
                site.url("/rendered"), options, external_check=Sandbox().check
            ),
            "one-shot read",
        )
        assert once.title == "Rendered" and not once.html_truncated
        assert site.hits["/rendered"] == 2

        # A framework tool reads through every gate the plugin applies, with the
        # real sandbox's services in its context and no browser plugin loaded.
        sandbox = SandboxPlugin(options={"network_allowlist": ["127.0.0.1"]})
        tool = ToolContext(agent_name="reader", session=None, working_dir=tmp_path)
        tool.runtime_services.update(sandbox.runtime_services(None))
        gated = await within(
            read_page_for(tool, site.url("/rendered"), options), "framework read"
        )
        assert gated.title == "Rendered" and site.hits["/rendered"] == 3
        site.redirect("/to-localhost", site.url("/rendered", host="localhost"))
        with pytest.raises(browser.NavigationBlockedError, match="not allowlisted"):
            await within(read_page_for(tool, site.url("/to-localhost"), options), "hop")
        assert site.hits["/rendered"] == 3, "the refused hop reached the site"
        sandbox.set_options({"os_enforce": "require"})
        with pytest.raises(browser.BrowserUnavailableError, match="os_enforce"):
            await within(
                read_page_for(tool, site.url("/rendered"), options), "confined"
            )
        assert site.hits["/rendered"] == 3
        assert list(tmp_path.iterdir()) == []

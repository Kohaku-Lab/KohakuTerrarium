"""Setup inside ktui: what waits, what is asked, and what leaving means."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace

import pytest

import kohakuterrarium.terminal.ktui.setup.attempt as attempt_mod
import kohakuterrarium.terminal.ktui.setup.setup as mod
import kohakuterrarium.terminal.ktui.setup.steps as steps_mod
from kohakuterrarium.terminal.ktui.shell.attach import ComposerHelper
from kohakuterrarium.terminal.ktui.setup.attempt import BY_CODE, AttemptCard
from kohakuterrarium.terminal.ktui.setup.lessons import Lessons
from kohakuterrarium.terminal.ktui.setup.steps import DEMO, Steps
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.errors import InvalidRequestError, PackageError
from kohakuterrarium.llm.deferred_provider import (
    NO_MODEL_CHOSEN,
    DeferredLLMProvider,
)
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.typed_inputs import left_waiting
from kohakuterrarium.terrarium.creature import kept_inputs
from kohakuterrarium.studio.lessons.kept import choose_way
from kohakuterrarium.studio.setup import offers, state
from kohakuterrarium.studio.setup.detect import Source, Sources
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.view import build

CODEX = Source("codex-cli", "codex", path="~/.codex/auth.json")


class _View(CreatureView):
    """The view of a creature that is not on the screen; its notices are in ``lines``."""

    def __init__(self, lines):
        nowhere = SimpleNamespace()
        super().__init__(nowhere, "c", "c", focused=False, doc=nowhere)
        self.lines = lines

    def render(self, kind, *said):
        self.lines.append(said[0])


class _Shell:
    """A shell with one creature without a model; ``answers`` are given to its panels."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.panels, self.sent, self.notices = [], [], []
        self.kept, self.lines = [], []
        self.engine = SimpleNamespace(list_creatures=list)
        llm = DeferredLLMProvider("no key. Do this.")
        self.agent = SimpleNamespace(llm=llm, session_store=None)
        self.creature = SimpleNamespace(creature_id="c", name="c", agent=self.agent)
        self.focused = self.interactions = self.app = self
        self.view = _View(self.lines)
        self.settings = self.composing = self
        self.entries = {"c": self}
        self.asked = asyncio.Queue()
        self.next_creature = self.fetching = None
        self.draft = ""
        self.left = False
        self.opened, self.dialogs, self.has_draft = [], 0, False
        self.holds = False

    async def ask(self, title, options, *, about, question_id, opened=False):
        self.notices.append(title)
        self.opened.append(opened)
        return await self.asked.get()

    async def panel(self, spec, on_open=None):
        self.panels.append(spec)
        busy = self.fetching and getattr(spec, "title", "") == self.fetching
        if busy or not self.answers:
            await asyncio.Event().wait()
        return self.answers.pop(0)

    @asynccontextmanager
    async def keys_held(self, title):
        self.holds = True
        yield
        self.holds = False

    def content(self, text, entry):
        return f"<{text}>"

    def deliver(self, entry, text, content, *, pending_id):
        self.sent.append(content)
        self.kept.append(pending_id)

    def notify(self, text, level):
        self.notices.append(text)

    def copy(self, text):
        self.copied = text

    def exit(self):
        self.left = True


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "s.kohakutr")
    yield opened
    opened.close(update_status=False)


async def _on_disk(store):
    """The messages of the creature in its session file."""
    await asyncio.gather(*(kept_inputs._running & asyncio.all_tasks()))
    return {one["id"]: one["content"] for one in left_waiting(store, "c")}


@pytest.fixture
def view(monkeypatch):
    """What setup shows: one login of another application."""
    monkeypatch.setenv("LC_ALL", "en")
    shown = build(state.load(), Sources(found=(CODEX,)), lang="en", here=None)
    shown["approvals"]["answered"] = True

    async def look(self, lang, **_):
        return shown

    monkeypatch.setattr(SetupFlow, "view", look)
    choose_way("creature")
    return shown


async def _until(task, holds):
    """Wait for what setup does; one that ended first fails with its own error."""
    while not holds():
        assert not task.done() or task.result(), "setup has ended"
        await asyncio.sleep(0.001)


async def _offered(shell):
    setup = mod.Setup(shell)
    task = asyncio.create_task(setup.first_run())
    await _until(task, lambda: shell.notices)
    return setup, task


@pytest.mark.parametrize("elsewhere", [True, False])
async def test_held_messages_go_out_once_the_offer_ends(
    view, monkeypatch, store, elsewhere
):
    monkeypatch.setattr(mod, "CHECK_SECONDS", 0.01)
    shell = _Shell()
    shell.agent.session_store = store
    setup, task = await _offered(shell)
    assert shell.notices == ["Add a provider · no key"]
    assert setup.hold(shell, "one") and setup.hold(shell, "two")
    assert setup.hold(shell, "three") and setup.forget(shell.view.unqueue_last())
    assert not setup.forget("a queued one of the creature")
    assert shell.sent == []
    kept = await _on_disk(store)
    assert list(kept.values()) == ["<one>", "<two>"] and shell.view.queued_count == 2
    if elsewhere:
        shell.agent.llm = object()
    else:
        shell.asked.put_nowait(mod.LATER)
    await asyncio.wait_for(task, 30)
    assert shell.sent == ["<one>", "<two>"] and not shell.view.queued_count
    assert shell.kept == list(kept)
    assert await _on_disk(store) == kept, "until a turn had them"
    assert not setup.hold(shell, "four")


async def test_a_held_message_stays_in_the_file_when_the_user_leaves(view, store):
    shell = _Shell()
    shell.agent.session_store = store
    setup, task = await _offered(shell)
    shell.content = lambda text, entry: [TextPart(text=text)]
    assert setup.hold(shell, "one")
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert list((await _on_disk(store)).values()) == [[{"type": "text", "text": "one"}]]
    assert shell.sent == []


async def test_the_offer_names_a_reason_only_when_a_model_was_chosen(view):
    shell = _Shell()
    shell.agent.llm = DeferredLLMProvider(f"{NO_MODEL_CHOSEN}. Use 'kt login'.")
    _, task = await _offered(shell)
    assert shell.notices == ["Add a provider"]
    task.cancel()


@pytest.mark.parametrize("begun_to_type", [False, True])
async def test_the_offer_opens_by_itself_only_at_the_very_first_start(
    view, begun_to_type
):
    state.update(begun=True)
    for first in (True, False):
        shell = _Shell()
        shell.has_draft = begun_to_type
        _, task = await _offered(shell)
        assert shell.opened == [first and not begun_to_type]
        task.cancel()


@pytest.mark.parametrize("begun_to_type", [False, True])
async def test_a_way_that_was_left_leads_back_to_the_open_list(
    view, monkeypatch, begun_to_type
):
    async def connect(self, source):
        assert shell.holds, "what is typed between its panels is no message"
        return None

    monkeypatch.setattr(Steps, "connect", connect)
    state.update(begun=True, started=True)
    shell = _Shell()
    _, task = await _offered(shell)
    shell.has_draft = begun_to_type
    shell.asked.put_nowait(CODEX.id)
    await _until(task, lambda: len(shell.opened) == 2)
    assert shell.opened == [False, not begun_to_type]
    assert not shell.holds, "a message can be written while the offer waits"
    task.cancel()


@pytest.fixture
def begin(view, monkeypatch, tmp_path):
    """Setup asks with whom to begin; ``begin.here`` is a shell of the creature named."""
    start = {"title": {"text": "Begin?"}, "options": [], "available": True}
    view["start"] = start
    view["texts"]["first_message"] = {"text": "Look around"}
    prepared = []

    async def choose(self, choice):
        prepared.append(choice)
        return f"@kt-biome/creatures/{choice}"

    def here(creature, *answers):
        shell = _Shell(*answers)
        shell.agent.config = SimpleNamespace(agent_path=tmp_path / creature)
        chrome = SimpleNamespace(channel=None)
        screen = SimpleNamespace(composer=None, focus_id="c", chrome=chrome)
        shell.composing = ComposerHelper(screen)
        return shell

    monkeypatch.setattr(SetupFlow, "choose_start", choose)
    monkeypatch.setattr(mod, "resolve_package_path", lambda ref: tmp_path / ref[-5:])
    return SimpleNamespace(here=here, prepared=prepared, start=start)


@pytest.mark.parametrize("draft", ["", "mine"])
async def test_ready_made_goes_on_here_when_this_is_its_creature(begin, draft):
    shell = begin.here("ready", "ready")
    shell.composing.set_text(draft)
    await mod.Setup(shell)._choose_start()
    assert shell.composing.drafts == {"c": draft or "Look around"} and not shell.left

    # from another creature, such as the guide of the lessons, it is offered
    shell = begin.here("guide", "ready", "start")
    await mod.Setup(shell)._choose_start()
    assert shell.left and shell.next_creature == "@kt-biome/creatures/ready"
    assert shell.draft == "Look around"


async def test_what_was_chosen_when_kt_started_is_not_asked_again(begin):
    state.update(begun=True, start="ready")
    shell = begin.here("ready")
    await mod.Setup(shell)._choose_start()
    assert begin.prepared == ["ready"] and shell.panels == []
    assert shell.composing.drafts == {"c": "Look around"}
    assert any("/setup" in told for told in shell.notices)


async def test_a_package_that_cannot_be_fetched_leaves_the_other_ways(
    begin, monkeypatch, tmp_path
):
    """While it is fetched that is said; a failure can be tried again or leads back."""
    begin.start.update(available=False, package="kt-biome")
    tried = []

    async def choose(self, choice):
        tried.append(choice)
        await asyncio.sleep(0.01)
        if choice == "ready":
            raise PackageError("no network")
        return "@/creatures/own"

    monkeypatch.setattr(SetupFlow, "choose_start", choose)
    monkeypatch.setattr(mod, "resolve_package_path", lambda ref: tmp_path)
    shell = begin.here(".", "ready", "retry", "other_way", "own")
    shell.fetching = "Fetching kt-biome..."
    await asyncio.wait_for(mod.Setup(shell)._choose_start(), 30)
    assert tried == ["ready", "ready", "own"]
    titles = [panel.title for panel in shell.panels]
    failed = "kt-biome could not be installed"
    fetched = [shell.fetching, failed]
    assert titles == ["Begin?", *fetched, *fetched, "Begin?"]
    assert "no network" in shell.panels[2].body
    assert shell.composing.drafts == {"c": "Look around"} and not shell.left


@pytest.mark.parametrize("answers", [True, False])
async def test_after_the_lessons_a_model_is_offered_where_none_answers(
    monkeypatch, answers
):
    monkeypatch.setattr(SetupFlow, "answers", lambda self: answers)

    async def creature(self):
        return "@kt-biome/creatures/general"

    monkeypatch.setattr(SetupFlow, "first_creature", creature)
    left, opened = [], []

    async def connect():
        opened.append(True)

    shell = _Shell("start" if answers else "connect")
    lessons = Lessons(shell, SetupFlow(), left.append, connect)
    await lessons._after({"texts": {"title": {"text": "Tutorial"}}})
    offered = [action["id"] for action in shell.panels[0].actions]
    assert offered == ["start" if answers else "connect", "stay"]
    assert bool(left) is answers and bool(opened) is not answers


async def test_a_step_that_fails_is_said_and_the_lesson_stays(monkeypatch):
    guide = object()
    now = {
        "id": "channel",
        "number": 3,
        "last": False,
        "done": False,
        "step": "review",
        "title": {"text": "Channels"},
        "say": {"text": "say"},
        "action": {"text": "Add reviewer"},
    }
    texts = {name: {"text": name} for name in ("next", "leave", "finish")}

    class Tutorial:
        lesson = now

        def __init__(self, service):
            pass

        def guide(self):
            return guide

        async def view(self, lang):
            lesson = {**now, "total": 5} if Tutorial.lesson else None
            return {"lesson": lesson, "texts": texts, "demo_text": None}

        async def act(self, lang):
            raise InvalidRequestError("no room")

    def leave():
        Tutorial.lesson = None

    fake = SimpleNamespace(Tutorial=Tutorial, leave=leave)
    monkeypatch.setattr("kohakuterrarium.terminal.ktui.setup.lessons.run", fake)
    shell = _Shell()
    shell.creature = guide
    talked = SimpleNamespace(get_messages=list)
    shell.agent.controller = SimpleNamespace(conversation=talked)
    for choice in ("act", "leave"):
        shell.asked.put_nowait(choice)
    lessons = Lessons(shell, SetupFlow(), None, None)
    assert await asyncio.wait_for(lessons.lead(), 30)
    assert shell.notices == ["3/5  Channels", "no room", "3/5  Channels"]
    assert shell.opened == [True, False], "chosen the first time, then waiting"


def test_the_card_of_a_creature_shows_its_folder_as_it_is():
    path = r"C:\Users\me\.kohakuterrarium\my_practice"
    shown = Lessons(_Shell(), SetupFlow(), None, None)._card(
        {"title": "guide", "lines": [path]}
    )
    assert shown.body == r"C:\\Users\\me\\.kohakuterrarium\\my\_practice"


async def test_nothing_is_offered_with_a_model_or_for_a_servers_creature(view):
    shell = _Shell()
    shell.engine.keeps_running = True
    await mod.Setup(shell).first_run()
    await mod.Setup(shell).open()
    assert shell.notices == ["This session runs in a server. Add a provider there."]
    shell = _Shell()
    shell.agent.llm = object()
    await mod.Setup(shell).first_run()
    assert shell.notices == []
    assert any(offers.STARTER in line for line in shell.lines)
    for offer in offers.recommended():
        offers.put_away(offer.package)
    shell.lines.clear()
    await mod.Setup(shell).first_run()
    assert shell.lines == [], "what was put away is not told at the next start"


async def test_what_else_was_asked_for_is_finished_or_left_before_the_beginning(
    begin, view, monkeypatch
):
    """agy is connected while two others are open: one is finished, one is left; then
    agy is asked how to begin as everybody else is."""
    rows = [
        {"id": name, "text": f"{name} is ready", "package": name, "problem": None}
        for name in ("claude-code", "kt-biome")
    ]
    view["installs"] = rows
    done = {"creature": "@kt-agy/creatures/agy", "model": "", "stays": False}
    finished = []

    async def connect(self, source):
        return {**done, "text": {"text": "Connected"}}

    async def finish(self, row):
        finished.append(row["id"])
        view["installs"] = [one for one in rows if one is not row]

    monkeypatch.setattr(Steps, "connect", connect)
    monkeypatch.setattr(Steps, "finish", finish)
    monkeypatch.setattr(mod.Setup, "missing", lambda self: "no key")
    state.update(begun=True)
    shell = begin.here("other", "claude-code", "", "ready", "start")
    task = asyncio.create_task(mod.Setup(shell).first_run())
    shell.asked.put_nowait(CODEX.id)
    await asyncio.wait_for(task, 30)
    assert finished == ["claude-code"] and begin.prepared == ["ready"]
    assert shell.left and shell.next_creature == "@kt-biome/creatures/ready"


async def test_a_picked_login_is_connected_without_another_question(view, monkeypatch):
    connected = []

    def connect(self, request, lang):
        connected.append(request.kind)

    async def run(self):
        return None

    monkeypatch.setattr(SetupFlow, "connect", connect)
    monkeypatch.setattr(AttemptCard, "run", run)
    shell = _Shell()
    _, task = await _offered(shell)
    shell.asked.put_nowait(CODEX.id)
    await _until(task, lambda: len(shell.notices) == 2)
    assert connected == ["codex-cli"] and shell.panels == []
    assert shell.notices[1] == shell.notices[0]
    task.cancel()


async def test_a_creature_of_its_own_starts_in_a_new_session(view, monkeypatch, store):
    async def connect(self, source):
        creature = "@kt-claude-code/creatures/claude"
        text = {"text": "Connected"}
        return {"creature": creature, "model": "", "stays": False, "text": text}

    monkeypatch.setattr(Steps, "connect", connect)
    shell = _Shell("start")
    shell.agent.session_store = store
    setup, task = await _offered(shell)
    setup.hold(shell, "one")
    shell.asked.put_nowait(CODEX.id)
    await asyncio.wait_for(task, 30)
    assert shell.next_creature == "@kt-claude-code/creatures/claude" and shell.left
    assert shell.sent == [] and shell.draft == "one"
    assert await _on_disk(store) == {}, "it goes along to the new session"
    following = _Shell()
    following.draft, following.agent.llm = shell.draft, object()
    following.set_text = following.notices.append
    await mod.Setup(following).first_run()
    assert following.notices == ["one"] and following.draft == ""


@pytest.mark.parametrize("path", ["list", "problem"])
async def test_the_demo_opens_in_the_practice_folder(view, monkeypatch, path):
    async def connect(self, source):
        return DEMO

    monkeypatch.setattr(Steps, "connect", connect)
    shell = _Shell()
    _, task = await _offered(shell)
    shell.asked.put_nowait(mod.LESSONS if path == "list" else CODEX.id)
    await asyncio.wait_for(task, 30)
    assert shell.left and shell.next_folder == str(practice_folder())
    assert shell.next_creature.endswith("guide")
    assert state.load().lesson == "creature"


@pytest.mark.real_llm_provider
async def test_only_an_answer_counts_as_the_first_one():
    shell = _Shell()
    shell.spawn = asyncio.ensure_future
    setup = mod.Setup(shell)
    demo = DemoProvider("en")
    setup.turn_finished(SimpleNamespace(llm=object(), _last_turn_text=[]))
    setup.turn_finished(SimpleNamespace(llm=demo, _last_turn_text=["hi"]))
    await asyncio.sleep(0.05)
    assert not state.load().first_answer
    setup.turn_finished(SimpleNamespace(llm=object(), _last_turn_text=["hi"]))
    await asyncio.gather(*asyncio.all_tasks() - {asyncio.current_task()})
    assert state.load().first_answer


class _Attempt:
    """A sign-in that shows a page and ends once the code was pasted."""

    def __init__(self):
        self.code = asyncio.get_running_loop().create_future()
        self.stopped = False

    def paste_code(self, code):
        self.code.set_result(code)

    async def events(self):
        try:
            page = {"url": "https://x", "text": {"text": "Open https://x"}}
            yield {"type": "check", "state": "running", "text": {"text": "Reading"}}
            yield {
                "type": "sign_in",
                "paste": True,
                "paste_text": {"text": "Paste"},
                **page,
            }
            yield {"type": "done", "code": await self.code}
        finally:
            self.stopped = True


@pytest.fixture
def connects(monkeypatch):
    """What the steps ask to connect; each attempt ends with the next of ``ends``."""
    made = SimpleNamespace(asked=[], ends=[])

    class Card:
        def __init__(self, *_):
            pass

        async def run(self):
            return made.ends.pop(0) if made.ends else None

    made.connect = lambda request, lang: made.asked.append(request)
    monkeypatch.setattr(steps_mod, "AttemptCard", Card)
    monkeypatch.setattr(steps_mod, "has_browser", lambda: True)
    return made


@pytest.mark.parametrize(
    ("answers", "sent"),
    [
        (["localhost:11434"], ("localhost:11434", "", "")),
        (["x.example/v1", "auto", ""], ("x.example/v1", "", "")),
        (["x.example/v1", "anthropic", " k "], ("x.example/v1", "anthropic", "k")),
        (["x.example/v1", "anthropic", None], None),
        (["x.example/v1", None], None),
    ],
)
async def test_an_address_elsewhere_is_asked_for_its_api_and_key(
    connects, answers, sent
):
    shell = _Shell(*answers)
    source = Source("address").view("en")
    assert await Steps(shell, connects, "en").connect(source) is None
    asked = [(one.base_url, one.api, one.key) for one in connects.asked]
    assert asked == ([sent] if sent else []) and shell.answers == []


async def test_an_absent_program_says_what_comes_first_and_copies_the_command():
    shell = _Shell("copy")
    source = Source(
        "program", "p", detail="absent", page="https://x", command="p login"
    )
    values = {"program": "P", "command": "p login"}
    shown = replace(source, values=values).view("en")
    assert await Steps(shell, SetupFlow(), "en").connect(shown) is None
    assert shell.panels[0].body == shown["how"] and "https://x" in shown["how"]
    assert shell.copied == "p login"


async def test_a_page_that_comes_back_by_itself_can_give_way_to_a_code(monkeypatch):
    opened = []

    class Coming(_Attempt):
        async def events(self):
            try:
                text = {"text": "Open https://x"}
                yield {"type": "sign_in", "url": "https://x", "text": text}
                yield {"type": "done", "code": await self.code}
            finally:
                self.stopped = True

    class Shell(_Shell):
        async def panel(self, spec, on_open=None):
            if not any(action["id"] == "code" for action in spec.actions):
                await asyncio.Event().wait()
            return await super().panel(spec, on_open)

    monkeypatch.setattr(attempt_mod, "has_browser", lambda: True)
    shell, attempt = Shell("code"), Coming()
    shell.open_url = opened.append
    event = await asyncio.wait_for(AttemptCard(shell, attempt, "en").run(), 30)
    assert event == BY_CODE and attempt.stopped and opened == ["https://x"]


async def test_a_sign_in_that_gives_way_begins_again_by_a_code(connects):
    connects.ends = [BY_CODE]
    source = Source("codex", "codex").view("en")
    assert await Steps(_Shell(), connects, "en").connect(source) is None
    assert [one.same_computer for one in connects.asked] == [True, False]


async def test_a_pasted_code_ends_the_sign_in_and_esc_stops_it(monkeypatch):
    monkeypatch.setattr(attempt_mod, "has_browser", lambda: False)

    class Shell(_Shell):
        async def panel(self, spec, on_open=None):
            if spec.kind == "card":
                await asyncio.Event().wait()
            return await super().panel(spec, on_open)

    # Enter alone does not end it: the address is copied once more.
    shell, attempt = Shell("", " code "), _Attempt()
    event = await asyncio.wait_for(AttemptCard(shell, attempt, "en").run(), 30)
    assert event == {"type": "done", "code": "code"} and attempt.stopped
    assert "Open https://x" in shell.panels[0].question
    assert shell.copied == "https://x"

    shell, attempt = Shell(None), _Attempt()
    assert await asyncio.wait_for(AttemptCard(shell, attempt, "en").run(), 30) is None
    assert attempt.stopped and attempt.code.cancelled()

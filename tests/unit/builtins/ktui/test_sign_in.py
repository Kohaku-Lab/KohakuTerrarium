"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.sign_in`."""

import asyncio

import pytest

import kohakuterrarium.builtins.ktui.sign_in as mod
from kohakuterrarium.builtins.ktui.config_edit import ConfigEdit
from kohakuterrarium.builtins.ktui.look import tell_look
from kohakuterrarium.llm.profiles.api_keys import get_api_key
from kohakuterrarium.llm.profiles.resolve import load_backends, load_presets
from tests.helpers.fake_model_server import fake_model_server


class _Node:
    def __init__(self):
        self.body = ""

    def update(self, body):
        self.body = body


class _Shell:
    """Dialogs answered from ``answers`` in turn; ``None`` left in the list is an esc."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked: list[object] = []
        self.said: list[tuple[str, str]] = []
        self.copied: list[str] = []
        self.left: list[asyncio.Future] = []
        self.node = _Node()
        self.app = self.forms = self
        self.config_edit = ConfigEdit(self)
        self.sign_in = mod.SignIn(self)

    def spawn(self, work):
        self.left.append(asyncio.ensure_future(work))

    def notify(self, text, level, seconds=0):
        self.said.append((text, level))

    def copy(self, text):
        self.copied.append(text)

    async def ask(self, title, fields, save=None):
        self.asked.append(title)
        answer = self.answers.pop(0)
        return answer and {f["name"]: str(f.get("value") or "") for f in fields} | (
            answer
        )

    async def panel(self, spec, on_open=None):
        self.asked.append(spec)
        if on_open is not None:
            on_open(self.node)
        answer = self.answers.pop(0) if self.answers else asyncio.Event().wait()
        return await answer if asyncio.iscoroutine(answer) else answer


# -- which provider, then its key -----------------------------------------


async def test_an_api_key_asks_which_provider_then_for_the_key():
    shell = _Shell("openai", "sk-test")
    assert await shell.sign_in.choose()
    which, key = shell.asked
    names = [item["value"] for item in which.items]
    assert names[:4] == ["openai", "anthropic", "gemini", "openrouter"]
    # what takes no key is not offered: Codex signs in in the browser
    assert not {"codex", "grok-subscription"} & set(names)
    assert "openai" in key.question and key.secret
    assert get_api_key("openai") == "sk-test"
    assert shell.said == [("openai: key saved", "success")]
    again = next(i for i in mod.provider_items() if i["value"] == "openai")
    assert again["detail"] == "has a key"


@pytest.mark.parametrize("answers", [(None,), ("openai", None), ("openai", "  ")])
async def test_leaving_either_question_saves_nothing(answers):
    shell = _Shell(*answers)
    assert not await shell.sign_in.choose()
    assert not get_api_key("openai") and shell.said == []


async def test_another_server_is_described_then_keyed_then_given_a_model():
    big = {"name": "big", "model": "big-1"}
    with fake_model_server() as fake:
        fake.key, fake.models = "sk-other", ["big-1"]
        # Typed without its /v1, and with the key of somebody else.
        typed = {"name": "mine", "base_url": fake.base_url.removesuffix("/v1")}
        shell = _Shell(mod.ANOTHER, typed, "sk-mine", big)
        assert await shell.sign_in.choose()
        await asyncio.gather(*shell.left)
        told = [text for text, level in shell.said if level == "error"]
        assert any("does not accept this key" in text for text in told)
        fake.key = "sk-mine"
        await tell_look(shell, "mine")
        assert shell.said[-1][1] == "success"
        assert load_backends()["mine"].base_url == fake.base_url
    assert get_api_key("mine") == "sk-mine"
    assert load_presets()[("mine", "big")].model == "big-1"


async def test_an_empty_answer_removes_a_stored_key():
    assert await _Shell("sk-1").sign_in.key("openai")
    shell = _Shell("")
    assert not await shell.sign_in.key("openai")
    assert "empty removes it" in shell.asked[0].question
    assert not get_api_key("openai")
    assert shell.said == [("openai: key removed", "success")]


async def test_an_unknown_provider_is_said():
    shell = _Shell()
    assert not await shell.sign_in.provider("nope")
    assert shell.said == [("unknown provider: nope", "error")]


# -- Codex ----------------------------------------------------------------


class _Login:
    """``login_async`` that publishes its addresses and waits for ``result``."""

    def __init__(self, monkeypatch, browser=True):
        self.state = "none"
        self.ways: list[str] = []
        self.result = asyncio.get_running_loop().create_future()
        monkeypatch.setattr(mod, "login_async", self)
        monkeypatch.setattr(mod, "has_browser", lambda: browser)

    async def __call__(self, on_device_code, on_browser_url, way):
        self.state = "running"
        self.ways.append(way)
        if way == "browser":
            on_browser_url("https://auth.example/authorize?x=1")
        else:
            on_device_code("https://auth.example/device", "ABCD-1234", 900)
        try:
            return await self.result
        except asyncio.CancelledError:
            self.state = "cancelled"
            raise


async def _until(check):
    for _ in range(200):
        if check():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("never happened")


@pytest.mark.parametrize("browser", [True, False])
async def test_the_card_shows_one_way_and_closes_once_signed_in(monkeypatch, browser):
    login, shell = _Login(monkeypatch, browser), _Shell()
    task = asyncio.create_task(shell.sign_in.provider("codex"))
    await _until(lambda: "auth.example" in shell.node.body)
    assert ("(https://auth.example/authorize?x=1)" in shell.node.body) == browser
    assert ("ABCD-1234" in shell.node.body) != browser
    assert ("gave you this code, cancel" in shell.node.body) != browser
    offered = [action["id"] for action in shell.asked[0].actions]
    assert offered == (["copy", "code", "cancel"] if browser else ["copy", "cancel"])
    login.result.set_result({"status": "ok"})
    assert await asyncio.wait_for(task, 5)
    assert shell.said == [("codex: signed in", "success")]


@pytest.mark.parametrize("answer", [None, "cancel"])
async def test_esc_or_cancel_ends_the_sign_in(monkeypatch, answer):
    login = _Login(monkeypatch)

    async def later():
        await _until(lambda: login.state == "running")
        return answer

    shell = _Shell(later())
    assert not await asyncio.wait_for(shell.sign_in.provider("codex"), 5)
    assert login.state == "cancelled"
    assert shell.said == [("codex: sign-in cancelled", "info")]


async def test_copying_the_address_keeps_the_card(monkeypatch):
    login = _Login(monkeypatch)

    async def copy():
        await _until(lambda: login.state == "running")
        return "copy"

    shell = _Shell(copy(), None)
    assert not await asyncio.wait_for(shell.sign_in.provider("codex"), 5)
    assert shell.copied == ["https://auth.example/authorize?x=1"]
    assert len(shell.asked) == 2


async def test_a_code_can_take_the_place_of_the_browser(monkeypatch):
    login = _Login(monkeypatch)

    async def by_code():
        await _until(lambda: login.state == "running")
        return "code"

    shell = _Shell(by_code())
    task = asyncio.create_task(shell.sign_in.provider("codex"))
    await _until(lambda: "ABCD-1234" in shell.node.body)
    assert "authorize" not in shell.node.body
    assert login.ways == ["browser", "code"]
    login.result.cancel()
    await asyncio.wait({task})


async def test_leaving_ktui_ends_the_sign_in(monkeypatch):
    login, shell = _Login(monkeypatch), _Shell()
    task = asyncio.create_task(shell.sign_in.provider("codex"))
    await _until(lambda: login.state == "running")
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
    assert login.state == "cancelled"


async def test_a_failed_sign_in_says_why(monkeypatch):
    login, shell = _Login(monkeypatch), _Shell()
    login.result.set_exception(RuntimeError("no network"))
    assert not await asyncio.wait_for(shell.sign_in.provider("codex"), 5)
    assert shell.said == [("codex: not signed in · no network", "error")]


async def test_signed_in_already_asks_before_doing_it_again(monkeypatch):
    login = _Login(monkeypatch)
    monkeypatch.setattr(mod, "get_status", lambda: {"authenticated": True})
    shell = _Shell(False)
    assert await shell.sign_in.provider("codex")
    assert login.state == "none"

"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.onboarding`."""

import asyncio
from types import SimpleNamespace

import pytest

import kohakuterrarium.builtins.ktui.onboarding as mod
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider


class _Shell:
    """A shell whose creature has no model and whose question waits for ``answer``."""

    def __init__(self):
        self.engine = SimpleNamespace()
        self.agent = SimpleNamespace(llm=DeferredLLMProvider("no key"))
        self.focused = self
        self.interactions = self
        self.settings = self
        self.sign_in = self
        self.signed_in = True
        self.app = self
        self.answer = asyncio.get_running_loop().create_future()
        self.calls: list[str] = []

    async def ask(self, title, options):
        self.calls.append(title)
        try:
            return await self.answer
        finally:
            self.calls.append("ended")

    async def provider(self, name):
        self.calls.append(f"sign in {name}")
        return self.signed_in

    async def choose(self):
        self.calls.append("which provider")
        return self.signed_in

    async def pick_model(self, entry):
        self.calls.append("pick_model")

    def notify(self, text, level):
        self.calls.append(level)


async def test_the_offer_is_a_waiting_question_and_its_answer_is_acted_on():
    shell = _Shell()
    task = asyncio.create_task(mod.first_run(shell))
    await asyncio.sleep(0.02)
    assert shell.calls == ["No model yet · no key"] and not task.done()
    shell.answer.set_result("model")
    await asyncio.wait_for(task, 5)
    assert shell.calls[1:] == ["ended", "pick_model"]


@pytest.mark.parametrize(
    "choice,asks", [("codex", "sign in codex"), ("provider", "which provider")]
)
async def test_a_model_is_picked_only_once_there_are_credentials(choice, asks):
    for signed_in, then in ((True, ["pick_model"]), (False, [])):
        shell = _Shell()
        shell.signed_in = signed_in
        shell.answer.set_result(choice)
        await asyncio.wait_for(mod.first_run(shell), 5)
        assert shell.calls[1:] == ["ended", asks, *then]


async def test_the_offer_goes_once_a_model_was_set_another_way(monkeypatch):
    monkeypatch.setattr(mod, "CHECK_SECONDS", 0.01)
    shell = _Shell()
    task = asyncio.create_task(mod.first_run(shell))
    await asyncio.sleep(0.02)
    shell.agent.llm = object()
    await asyncio.wait_for(task, 5)
    await asyncio.sleep(0)
    assert shell.calls[1:] == ["ended"]


async def test_no_offer_with_a_model_or_in_a_server():
    shell = _Shell()
    shell.agent.llm = object()
    await mod.first_run(shell)
    shell.agent.llm = DeferredLLMProvider("")
    shell.engine.keeps_running = True
    await mod.first_run(shell)
    assert shell.calls == []

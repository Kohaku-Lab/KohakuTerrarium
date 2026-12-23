"""What the Settings page and ctrl+k know of the models, read behind them."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import kohakuterrarium.builtins.ktui.models.book as book_module
from kohakuterrarium.builtins.ktui.models.book import ModelBook
from kohakuterrarium.builtins.ktui.models.sources import PresetsChanged
from kohakuterrarium.builtins.ktui.palette.sources import offers

PRESET = {"name": "p", "provider": "acme", "model": "p", "available": True}


def _row(model: str, **more) -> dict:
    preset = {"provider": "acme", "name": model, "model": model}
    return {"id": model, "name": model, "has_preset": False, "preset": preset, **more}


class _Source:
    """``now`` False: the presets are a server's, so they come later."""

    def __init__(self, agent, now=True, **lists):
        self.agent, self.now, self.lists = agent, now, lists
        self.asked: list[tuple] = []
        self.saved: list[str] = []
        self.save_error: Exception | None = None
        self.names_error: Exception | None = None

    def presets_now(self):
        return [PRESET] if self.now else None

    async def presets(self):
        return [PRESET]

    async def providers(self):
        if self.names_error:
            raise self.names_error
        return [{"name": name} for name in self.lists]

    async def offered(self, provider, **how):
        self.asked.append((provider, *[key for key, on in how.items() if on]))
        await asyncio.sleep(0)
        answer = self.lists[provider]
        if isinstance(answer, Exception):
            raise answer
        return {"models": answer}

    async def save(self, preset):
        if self.save_error:
            raise self.save_error
        self.saved.append(preset["name"])


class _Shell:
    def __init__(self):
        self.tasks: list = []
        self.app = Mock()
        self.settings = Mock(use_model=AsyncMock())
        self.panel = AsyncMock()

    def spawn(self, coro):
        self.tasks.append(coro)

    async def settle(self):
        while self.tasks:
            await self.tasks.pop(0)


@pytest.fixture
def made(monkeypatch):
    """The book, its shell, a creature and the source of its models."""

    def make(**source):
        shell, changes, agent = _Shell(), [], object()
        found = _Source(agent, **source)
        monkeypatch.setattr(book_module, "source_for", lambda agent: found)
        entry = SimpleNamespace(
            agent=agent, creature=SimpleNamespace(creature_id="solo")
        )
        return ModelBook(shell, lambda: changes.append(1)), shell, entry, found, changes

    return make


async def test_a_servers_presets_come_later_and_are_read_once(made):
    book, shell, entry, _, changes = made(now=False)
    assert book.listed(entry).presets == [] and book.listed(entry).presets == []
    assert len(shell.tasks) == 1
    await shell.settle()
    assert book.listed(entry).presets == [PRESET] and changes == [1]


async def test_the_lists_are_read_when_looked_at_and_only_once(made):
    book, shell, entry, source, _ = made(
        acme=[_row("m")], none=[], closed=ValueError("the key was refused")
    )
    book.listed(entry)
    assert not shell.tasks, "nobody looked yet"
    book.look(entry)
    book.look(entry)
    await shell.settle()
    lists = book.listed(entry).lists
    assert [r["id"] for r in lists["acme"].rows] == ["m"]
    assert lists["none"].why == "this provider lists no models"
    assert lists["closed"].why == "the key was refused"
    assert len(source.asked) == 3
    book.look(entry, again="closed")
    assert book.listed(entry).lists["acme"].rows, "the others stay meanwhile"
    await shell.settle()
    assert ("closed", "refresh") in source.asked and ("acme", "refresh") not in (
        source.asked
    )


async def test_an_older_reading_does_not_overwrite_a_newer_one(made):
    book, shell, entry, source, _ = made(acme=[_row("old")])
    book.look(entry)
    older = shell.tasks.pop()
    source.lists["acme"] = [_row("new")]
    book.look(entry, again="acme")
    await shell.settle()
    source.lists["acme"] = [_row("old")]
    await older
    assert [r["id"] for r in book.listed(entry).lists["acme"].rows] == ["new"]


async def test_names_that_cannot_be_read_say_why_until_they_can(made):
    book, shell, entry, source, _ = made(acme=[_row("m")])
    source.names_error = ValueError("server not reachable")
    book.look(entry)
    await shell.settle()
    assert book.listed(entry).no_names == "server not reachable"
    source.names_error = None
    book.forget()
    book.look(entry)
    await shell.settle()
    assert book.listed(entry).no_names == "" and "acme" in book.listed(entry).lists


async def test_using_a_listed_model_saves_it_and_switches(made):
    book, shell, entry, source, _ = made(acme=[_row("org/m")])
    book.look(entry)
    await shell.settle()
    await book.use(entry, "acme/org/m")
    assert source.saved == ["org/m"]
    shell.settings.use_model.assert_awaited_once_with(entry, "acme/org/m")


@pytest.mark.parametrize("error", [PresetsChanged(), ValueError("disk full")])
async def test_a_model_that_was_not_saved_is_not_switched_to(made, error):
    book, shell, entry, source, _ = made(acme=[_row("m")])
    book.look(entry)
    await shell.settle()
    source.save_error = error
    await book.use(entry, "acme/m")
    shell.settings.use_model.assert_not_awaited()
    assert shell.app.notify.call_count == 1
    for task in shell.tasks:
        task.close()


async def test_a_model_saved_more_than_once_asks_which(made):
    saved = _row("big", has_preset=True, preset_choices=["big-a", "big-b"], preset=None)
    book, shell, entry, source, _ = made(acme=[saved])
    book.look(entry)
    await shell.settle()
    shell.panel.return_value = None
    await book.use(entry, "acme/big")
    shell.settings.use_model.assert_not_awaited()
    shell.panel.return_value = "big-b"
    await book.use(entry, "acme/big")
    shell.settings.use_model.assert_awaited_once_with(entry, "acme/big-b")
    assert not source.saved


async def test_ctrl_k_adds_only_what_no_preset_covers(made):
    listed = [
        _row("new"),
        _row("same", has_preset=True, preset=None, preset_choices=[]),
    ]
    book, shell, entry, _, _ = made(acme=listed, closed=ValueError("refused"))
    entry.view = SimpleNamespace(name="solo")
    entry.agent = book.listed(entry).source.agent = SimpleNamespace(
        llm_identifier=lambda: "acme/p"
    )
    book.look(entry)
    await shell.settle()
    (found,) = offers(SimpleNamespace(models=book, focused=entry))
    assert found.action == "offer:acme/new" and found.kind == "model for solo"

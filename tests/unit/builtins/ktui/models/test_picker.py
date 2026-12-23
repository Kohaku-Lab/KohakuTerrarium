"""The model picker over a source that answers when the test lets it."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from kohakuterrarium.builtins.ktui.models.picker import ModelPicker
from kohakuterrarium.builtins.ktui.models.sources import PresetsChanged

PRESET = {"name": "p", "provider": "acme", "model": "p", "available": True}


def _row(model: str) -> dict:
    preset = {"provider": "acme", "name": model, "model": model}
    return {"id": model, "name": model, "has_preset": False, "preset": preset}


class _Source:
    def __init__(self, **lists):
        self.lists = lists
        self.gates = {name: asyncio.Event() for name in lists}
        self.asked: list[tuple] = []
        self.saved: list[dict] = []
        self.refuse_save = 0

    def open(self) -> "_Source":
        for gate in self.gates.values():
            gate.set()
        return self

    async def presets(self):
        return [PRESET]

    async def providers(self):
        return [{"name": name} for name in self.lists]

    async def offered(self, provider, **how):
        self.asked.append((provider, *[key for key, on in how.items() if on]))
        await self.gates[provider].wait()
        answer = self.lists[provider]
        if isinstance(answer, Exception):
            raise answer
        return answer[1] if how.get("revalidate") else answer[0]

    async def save(self, preset):
        if self.refuse_save:
            self.refuse_save -= 1
            raise PresetsChanged
        self.saved.append(preset)


class _Shell:
    """``panel`` shows a picker, lets ``acts`` look at it, and answers what they return."""

    def __init__(self, *acts):
        self.acts = list(acts)
        self.app = Mock()

    async def panel(self, spec, on_open=None):
        shown = SimpleNamespace(items=list(spec.items), spec=spec, said="")
        node = SimpleNamespace(
            append=shown.items.extend,
            update=lambda **props: setattr(shown, "said", props["placeholder"]),
        )
        on_open(node)
        return await self.acts.pop(0)(shown)


def _labels(shown, group: str) -> list[str]:
    return [item["label"] for item in shown.items if item["group"] == group]


async def _settled() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


def _picker(source, *acts) -> tuple[ModelPicker, _Shell]:
    shell = _Shell(*acts)
    return ModelPicker(shell, source, "Model", "acme/p"), shell


async def test_presets_show_at_once_and_each_list_when_it_comes():
    source = _Source(
        acme=[{"models": [_row("m1")]}],
        none=[{"models": []}],
        closed=ValueError("the key was refused"),
    )

    async def look(shown):
        assert _labels(shown, "acme") == ["p"]
        assert "3 providers" in shown.spec.placeholder
        source.gates["none"].set()
        source.gates["closed"].set()
        await _settled()
        assert _labels(shown, "none · all")[1:] == ["this provider lists no models"]
        assert _labels(shown, "closed · all")[1:] == ["the key was refused"]
        assert _labels(shown, "acme · all") == ["read this list again"]
        assert "1 provider's list" in shown.said
        source.gates["acme"].set()
        await _settled()
        assert _labels(shown, "acme · all")[1:] == ["m1"]
        assert "reading" not in shown.said
        return "acme/p"

    picker, _ = _picker(source, look)
    assert await picker.choose() == "acme/p"
    assert source.saved == []


async def test_a_listed_model_is_saved_and_named():
    source = _Source(acme=[{"models": [_row("m1")]}]).open()

    async def pick(shown):
        await _settled()
        return "offer:acme/m1"

    picker, _ = _picker(source, pick)
    assert await picker.choose() == "acme/m1"
    assert [preset["name"] for preset in source.saved] == ["m1"]


async def test_presets_changed_meanwhile_asks_again_and_saves_nothing_else():
    source = _Source(acme=[{"models": [_row("m1")]}]).open()
    source.refuse_save = 1

    async def pick(shown):
        await _settled()
        return "offer:acme/m1"

    async def leave(shown):
        return None

    picker, shell = _picker(source, pick, leave)
    assert await picker.choose() == ""
    assert "choose again" in shell.app.notify.call_args.args[0]
    assert source.saved == []


async def test_an_old_list_shows_first_and_gains_only_what_is_new():
    source = _Source(
        acme=[
            {"models": [_row("m1")], "stale": True},
            {"models": [_row("m1"), _row("m2")]},
        ]
    ).open()

    async def look(shown):
        await _settled()
        assert _labels(shown, "acme · all")[1:] == ["m1", "m2"]
        return "offer:acme/m2"

    picker, _ = _picker(source, look)
    assert await picker.choose() == "acme/m2"
    assert source.asked == [("acme",), ("acme", "revalidate")]


async def test_reading_again_opens_on_that_list_with_a_new_one():
    source = _Source(acme=[{"models": [_row("m1")]}], b=[{"models": []}]).open()

    async def again(shown):
        assert shown.spec.section is None
        return "again:acme"

    async def leave(shown):
        assert shown.spec.section == "acme · all"
        await _settled()
        return None

    picker, _ = _picker(source, again, leave)
    assert await picker.choose() == ""
    assert ("acme", "refresh") in source.asked and ("b", "refresh") not in source.asked


async def test_closing_the_picker_ends_the_reading():
    source = _Source(acme=[{"models": [_row("m1")]}])

    async def leave(shown):
        await _settled()
        return None

    picker, _ = _picker(source, leave)
    await picker.choose()
    await _settled()
    others = asyncio.all_tasks() - {asyncio.current_task()}
    assert not [t for t in others if "_read" in repr(t) or "_fill" in repr(t)]

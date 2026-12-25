"""Claude Code, Codex and Antigravity as creatures of a team."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel, ModelDiscoveryError
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.setup import as_creature, programs, state
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

ORDINARY = "@kt-biome/creatures/general"


@pytest.fixture
def world(monkeypatch):
    """Which package is there, whether it is signed in, and what its account offers."""

    class World:
        packages: set[str] = set()
        installed: list[str] = []
        signed_in = True
        offered = ("m-new",)

    world = World()
    world.packages, world.installed = set(), []

    def row(provider, name, **more):
        base = {"provider": provider, "name": name, "model": f"m-{name}"}
        return {**base, "successor": "", "background": False, **more}

    rows = [
        row("agy", "old"),
        row("agy", "new"),
        row("claude-code", "opus"),
        row("claude-code", "gone", successor="opus"),
        row("codex", "gpt"),
        row("codex", "review", background=True),
    ]

    async def install(program):
        world.installed.append(program.package)

    async def models(_provider):
        if not world.signed_in:
            raise ModelDiscoveryError("please run agy login")
        return [DiscoveredModel(id=one) for one in world.offered]

    async def fine(_program):
        return None

    monkeypatch.setattr(as_creature, "list_all", lambda: rows)
    monkeypatch.setattr(as_creature, "install", install)
    monkeypatch.setattr(as_creature, "discover_models", models)
    monkeypatch.setattr(as_creature, "check_program", fine)
    monkeypatch.setattr(as_creature, "runs_itself", lambda one: bool(one.creature))
    monkeypatch.setattr(as_creature, "lists_changed", lambda: None)
    monkeypatch.setattr(
        as_creature, "installed", lambda program: program.package in world.packages
    )
    monkeypatch.setattr(as_creature, "provider_default", lambda _provider: "")
    monkeypatch.setattr(as_creature, "provider_available", lambda _p: world.signed_in)
    monkeypatch.setattr(as_creature.login_consent, "waiting", lambda _p: False)
    monkeypatch.setattr(as_creature, "prepare_ordinary", lambda _install: ORDINARY)
    return world


async def test_a_missing_package_is_installed_and_the_account_says_the_models(world):
    before = state.load()
    ready = await as_creature.prepare("agy")
    assert world.installed == [programs.PROGRAMS["agy"].package]
    assert ready.creature == programs.PROGRAMS["agy"].creature
    assert (ready.models, ready.model) == ((("agy/new", "new"),), "agy/new")
    assert state.load() == before


async def test_models_that_are_replaced_or_for_the_background_are_not_offered(world):
    claude = await as_creature.prepare("claude-code")
    assert [name for _, name in claude.models] == ["opus"]
    codex = await as_creature.prepare("codex")
    assert codex.view() == {
        "creature": ORDINARY,
        "models": [{"id": "codex/gpt", "name": "gpt"}],
        "model": "codex/gpt",
    }


async def test_what_is_in_the_way_is_told_and_nothing_installed_without_the_right(
    world,
):
    refused = await as_creature.prepared_view("agy", "en", may_install=False)
    assert refused["problem"]["id"] == "ask_to_install"
    assert world.installed == []
    world.signed_in = False
    codex = await as_creature.prepared_view("codex", "en")
    assert [one["id"] for one in codex["problem"]["actions"]] == ["sign_in"]
    assert "problem" in await as_creature.prepared_view("agy", "en")
    with pytest.raises(NotFoundError):
        await as_creature.prepare("other")


async def test_another_machine_is_asked_for_it_as_a_job(world):
    operations.load()
    async with Terrarium() as engine:
        service = LocalTerrariumService(engine)
        asked = {"program": "codex", "lang": "en"}
        found = await service.node_call("programs.prepare", asked)
    assert found["model"] == "codex/gpt"


def test_every_program_stands_in_the_list_with_its_state(world):
    world.signed_in = False
    rows = {row["id"]: row for row in as_creature.look("en")}
    assert list(rows) == ["claude-code", "codex", "agy"]
    assert rows["codex"]["asks_sign_in"] and rows["codex"]["usable"]
    assert all(row["about"] and row["detail"] for row in rows.values())

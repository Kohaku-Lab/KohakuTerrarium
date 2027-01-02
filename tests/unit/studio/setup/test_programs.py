"""Programs with their own login: installed on request, checked, then used."""

import pytest

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel, ModelDiscoveryError
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    MarketplaceNotFoundError,
)
from kohakuterrarium.studio.setup import known_programs, programs, readiness, state
from kohakuterrarium.studio.setup.connect import attempt
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.validate import CreatureSilentError


@pytest.fixture
def world(monkeypatch):
    """The package manager and the program, as switches."""

    class World:
        installed: list[str] = []
        install_error: Exception | None = None
        doctor_error: Exception | None = None
        probe_error: Exception | None = None
        says: Exception | str = "ok"
        asked: list[str] = []

    world = World()
    world.installed, world.asked = [], []

    async def answers(creature, *, timeout):
        world.asked.append(creature)
        if isinstance(world.says, Exception):
            raise world.says
        return world.says

    def ensure(spec):
        if world.install_error:
            raise world.install_error
        world.installed.append(spec)

    def from_repo(url, name_override=None):
        world.installed.append((url, name_override))

    def doctor(_provider):
        if world.doctor_error:
            raise world.doctor_error

    async def models(_provider):
        if world.probe_error:
            raise world.probe_error
        return [DiscoveredModel(id="m")]

    monkeypatch.setattr(programs, "ensure", ensure)
    monkeypatch.setattr(programs, "install_package_spec", from_repo)
    monkeypatch.setattr(programs, "backend_doctor", doctor)
    monkeypatch.setattr(programs, "package_backend", lambda _name: object())
    monkeypatch.setattr(programs, "bound_backend", lambda _name: object())
    monkeypatch.setattr(attempt, "discover_models", models)
    monkeypatch.setattr(attempt, "creature_answers", answers)
    return world


async def _run():
    request = ConnectRequest("program", "agy")
    return [event async for event in Attempt(request).events()]


async def test_antigravity_is_installed_probed_and_becomes_the_first_creature(world):
    events = await _run()
    assert world.installed == ["@kt-agy"]
    first = events[0]["text"]["text"]
    assert "kt-agy" in first and "github.com/Kohaku-Lab/kt-agy" in first
    assert events[-1]["creature"] == "@kt-agy/creatures/agy"
    assert state.load().creature == "@kt-agy/creatures/agy"
    assert world.asked == ["@kt-agy/creatures/agy"]


@pytest.mark.parametrize(
    ("said", "name", "first"),
    [
        ("Your account is not eligible for Antigravity", "no_access", "copy_command"),
        ("Antigravity is not signed in (x)", "signed_out", "copy_command"),
        ("agy reported an agent error: broken", "refused", "retry"),
        (TimeoutError(), "no_answer", "retry"),
        ("429 RESOURCE_EXHAUSTED: Quota exceeded", "", ""),
    ],
)
async def test_a_signed_in_program_counts_only_once_its_model_answers(
    world, said, name, first
):
    world.says = said if isinstance(said, Exception) else CreatureSilentError(said)
    end = (await _run())[-1]
    if not name:
        # The login works, and its allowance comes back by itself.
        assert end["type"] == "done" and "used up" in end["text"]["text"]
        return
    problem = end["problem"]
    ways = [entry["id"] for entry in problem["actions"]]
    assert (problem["id"], ways[0]) == (name, first)
    assert "choose_model" not in ways
    assert state.load().creature == ""


@pytest.mark.parametrize("before", ["", "my-model"])
async def test_beside_a_model_the_beginning_stays_as_it_is(world, monkeypatch, before):
    monkeypatch.setattr(readiness, "begun_model", lambda: before)
    end = (await _run())[-1]
    begins = "" if before else "@kt-agy/creatures/agy"
    assert (end["creature"], end["stays"]) == (begins, bool(before))
    assert state.load().creature == begins


async def test_a_package_outside_the_marketplace_comes_from_its_repository(world):
    world.install_error = MarketplaceNotFoundError("kt-agy")
    await _run()
    assert world.installed == [("https://github.com/Kohaku-Lab/kt-agy", "kt-agy")]


async def test_a_version_that_does_not_fit_is_explained(world):
    world.install_error = IncompatibleFrameworkError("needs <3.0.0")
    problem = (await _run())[-1]["problem"]
    assert problem["id"] == "package_version" and "<3.0.0" in problem["detail"]
    assert world.installed == []


async def test_a_program_that_is_too_old_shows_how_to_update_it(world):
    world.doctor_error = RuntimeError("agy 1.4.9 is too old")
    world.doctor_error.refusal = {"kind": "program", "note": "agy 1.4.9 is too old"}
    problem = (await _run())[-1]["problem"]
    assert problem["id"] == "program_failed" and "1.4.9" in problem["detail"]
    ways = {a["id"]: a.get("command") or a.get("url") for a in problem["actions"]}
    assert ways["copy_command"] == "agy update"
    assert ways["program_page"].startswith("https://antigravity.google/")


@pytest.mark.parametrize("stage", ["doctor_error", "probe_error"])
async def test_a_signed_out_program_shows_its_sign_in_command(world, stage):
    setattr(world, stage, ModelDiscoveryError("agy: Not signed in"))
    problem = (await _run())[-1]["problem"]
    assert problem["id"] == "signed_out"
    assert problem["step"] and not problem["detail"], "it is the next step"
    assert problem["actions"][0]["command"] == "agy login"
    assert state.load().creature == ""


@pytest.mark.parametrize(
    ("version", "package", "command"),
    [
        ("1.5.27", "0.1.9", "agy acp --login"),
        ("1.5.28", "0.1.9", "agy login --no-browser"),
        # This package does not find the login of the new command.
        ("1.6.7", "0.1.8", "agy acp --login"),
        ("1.6.7", "", "agy login --no-browser"),
    ],
)
def test_on_a_phone_agy_is_signed_in_by_a_command_that_it_and_its_package_know(
    monkeypatch, version, package, command
):
    there = [{"name": "kt-agy", "version": package}] if package else []
    monkeypatch.setattr(known_programs, "list_packages", lambda: there)
    assert programs.PROGRAMS["agy"].sign_in_here(version) == command

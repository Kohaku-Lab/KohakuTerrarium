"""Claude Code, Codex and Antigravity as creatures of a team: what is here, what is missing."""

import asyncio
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.discovery.discovery import ModelDiscoveryError, discover_models
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.llm.profiles.resolve import (
    list_all,
    provider_available,
    provider_default,
)
from kohakuterrarium.studio.setup.connect.check import LOADING_SECONDS
from kohakuterrarium.studio.setup.detect.logins import find_programs
from kohakuterrarium.studio.setup.programs import (
    PROGRAMS,
    Program,
    check_program,
    install,
    installed,
    program_problem,
    runs_itself,
)
from kohakuterrarium.studio.setup.problems import SetupProblem, problem
from kohakuterrarium.studio.setup.start import prepare_ordinary
from kohakuterrarium.studio.setup.texts import text
from kohakuterrarium.utils.deferred import deferred

lists_changed = deferred(
    "kohakuterrarium.studio.catalog.packages.scan:invalidate_scan_caches"
)

CODEX = "codex"
CODEX_NAME = "Codex"


@dataclass(frozen=True)
class Prepared:
    """What a creature of a program is started with; ``models`` are ``(selector, name)``."""

    creature: str
    models: tuple[tuple[str, str], ...]
    model: str

    def view(self) -> dict[str, Any]:
        """The plain data of an answer."""
        models = [{"id": id_, "name": name} for id_, name in self.models]
        return {"creature": self.creature, "models": models, "model": self.model}


def look(lang: str) -> list[dict[str, Any]]:
    """Every program that can work in a team, with its state on this computer.

    The fields are those of a source of setup, and ``about``: what the creature is.
    One with ``asks_sign_in`` is signed in to through KT.
    """
    found = {source.provider: source.view(lang) for source in find_programs()}
    rows = [
        {
            **found[program.provider],
            "id": program.provider,
            "name": program.name,
            "detail": found[program.provider]["detail"]["text"],
            "about": text(f"creature.{program.provider}", lang, name=program.name),
            "asks_sign_in": False,
        }
        for program in PROGRAMS.values()
    ]
    rows.insert(1, _codex(lang))
    return rows


def _codex(lang: str) -> dict[str, Any]:
    known = _codex_login()
    return {
        "id": CODEX,
        "name": CODEX_NAME,
        "provider": CODEX,
        "provider_name": CODEX_NAME,
        "detail": text(f"creature.codex.{'signed_in' if known else 'sign_in'}", lang),
        "about": text("creature.codex", lang),
        "usable": True,
        "here": True,
        "installs": False,
        "package": "",
        "asks_sign_in": not known,
    }


def _codex_login() -> bool:
    return provider_available(CODEX) or login_consent.waiting(CODEX)


async def prepare(name: str, *, may_install: bool = True) -> Prepared:
    """Install and check what a creature of the program ``name`` needs.

    No model is asked, and the default model and the first creature stay.

    Raises:
        NotFoundError: KT knows no such program.
        SetupProblem: Something the user has to do first, or that failed.
    """
    if name == CODEX:
        if not await asyncio.to_thread(_codex_login):
            raise problem("no_sign_in", "sign_in", program=CODEX_NAME)
        return await _ready(CODEX, may_install)
    program = PROGRAMS.get(name)
    if program is None:
        raise NotFoundError(f"Unknown program: {name}")
    if not await asyncio.to_thread(installed, program):
        if not may_install:
            raise problem("ask_to_install", package=program.package)
        await install(program)
        await asyncio.to_thread(lists_changed)
    await check_program(program)
    if runs_itself(program):
        offered = await _offered(program)
        models = await asyncio.to_thread(_models, name, offered)
        return _with_model(program.creature, models, name)
    return await _ready(name, may_install, program.model)


async def _offered(program: Program) -> set[str]:
    """The models of the account; asking for them shows whether it is signed in."""
    try:
        found = await asyncio.wait_for(
            discover_models(program.provider), LOADING_SECONDS
        )
    except (ModelDiscoveryError, asyncio.TimeoutError) as error:
        raise program_problem(program, error) from error
    return {model.id for model in found}


async def _ready(provider: str, may_install: bool, model: str = "") -> Prepared:
    """An ordinary creature that thinks with a model of ``provider``."""
    models = await asyncio.to_thread(_models, provider)
    creature = await asyncio.to_thread(prepare_ordinary, may_install)
    return _with_model(creature, models, provider, model)


def _models(
    provider: str, offered: Collection[str] = ()
) -> tuple[tuple[str, str], ...]:
    """The presets of ``provider``, those of the account alone where it told them."""
    rows = [
        row
        for row in list_all()
        if row["provider"] == provider
        and not row["successor"]
        and not row["background"]
    ]
    told = [row for row in rows if row["model"] in offered]
    return tuple((f"{provider}/{row['name']}", row["name"]) for row in told or rows)


def _with_model(
    creature: str,
    models: tuple[tuple[str, str], ...],
    provider: str,
    wanted: str = "",
) -> Prepared:
    """``creature`` with the model to start with chosen among ``models``."""
    selectors = [selector for selector, _ in models]
    first = f"{provider}/{wanted or provider_default(provider)}"
    model = first if first in selectors else next(iter(selectors), "")
    return Prepared(creature, models, model)


async def prepared_view(
    name: str, lang: str, *, may_install: bool = True
) -> dict[str, Any]:
    """:func:`prepare` as plain data; what is in the way comes as ``problem``."""
    try:
        return (await prepare(name, may_install=may_install)).view()
    except SetupProblem as error:
        return {"problem": error.problem.view(lang)}


__all__ = ["CODEX", "Prepared", "look", "prepare", "prepared_view"]

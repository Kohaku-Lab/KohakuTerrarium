"""What is wrong with a creature or a recipe, found by building it without a model."""

import asyncio
from pathlib import Path

from kohakuterrarium.bootstrap.io import create_input, create_output
from kohakuterrarium.bootstrap.problems import finding, noting
from kohakuterrarium.bootstrap.tools import removed_tools
from kohakuterrarium.builtins.inputs import is_builtin_input
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs import is_builtin_output
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.compact.manager import compact_config
from kohakuterrarium.core.config.load import AgentConfig, load_agent_config
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.profiles.resolve import (
    resolve_controller_llm,
    unresolved_model,
)
from kohakuterrarium.package_check.fault import Faults
from kohakuterrarium.package_check.places import about_files, place_in_code, place_of
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.engine.engine import Terrarium

_NO_MODEL = "a check asks no model"


def _tell(text: str, file: Path, faults: Faults, *, minor: bool = False) -> None:
    """Note ``text``, which may begin with the file it is about, else it is ``file``."""
    files, said = about_files(text)
    faults.add(*place_of(said, files or [file]), said, minor=minor)


def _failed(error: Exception, file: Path, faults: Faults) -> None:
    """Note what kept a config from being built, in the user's own code where it was."""
    text = str(error)
    if not isinstance(error, (KTError, ValueError, OSError)):
        text = f"{type(error).__name__}: {text}"
    if place := place_in_code(error, file.parent):
        faults.add(*place, about_files(text)[1])
    else:
        _tell(text, file, faults)


def _own_io(config: AgentConfig) -> None:
    """Make the input and outputs that are no built-in ones."""
    loader = ModuleLoader(config.agent_path)
    if not is_builtin_input(config.input.type):
        create_input(config, None, loader)
    outputs = [config.output, *config.output.named_outputs.values()]
    if not all(is_builtin_output(one.type) for one in outputs):
        create_output(config, None, loader)


def _told_of(agent: Agent, problems: list[str]) -> list[tuple[str, bool]]:
    """What there is to say of a creature that was built, each with whether it is minor."""
    # What begins with "@" is about a plugin that no config names.
    own = [note for note in agent.config_notes if not note.startswith("@")]
    told = [(note, note not in problems) for note in own]
    told += [(gone, True) for gone in removed_tools(agent.config, agent.registry)]
    named = agent.config.llm_profile
    if named and resolve_controller_llm({}, llm=named) is None:
        told.append((str(unresolved_model(named)), True))
    return told


def check_creature(file: Path, faults: Faults) -> None:
    """Build the creature of the config ``file``."""
    notes: list[str] = []
    problems: list[str] = []
    try:
        config = load_agent_config(file)
        with noting(notes), finding(problems):
            agent = Agent(
                config,
                llm=DeferredLLMProvider(_NO_MODEL),
                input_module=NoneInput(),
                output_module=NoneOutput(),
                strict=False,
            )
            _own_io(config)
        compact_config(config.compact)
    except Exception as error:
        _failed(error, file, faults)
        return
    for note, minor in [*((one, False) for one in notes), *_told_of(agent, problems)]:
        _tell(note, file, faults, minor=minor)


def check_recipe(file: Path, faults: Faults) -> None:
    """Build the team of the recipe ``file``, wired as it would run."""
    problems: list[str] = []
    try:
        with finding(problems):
            asyncio.run(_build_team(file, faults, problems))
    except Exception as error:
        _failed(error, file, faults)


async def _build_team(file: Path, faults: Faults, problems: list[str]) -> None:
    recipe = load_terrarium_config(file)
    for note in recipe.notes:
        _tell(note, file, faults, minor=True)
    async with Terrarium() as engine:
        await engine.apply_recipe(
            recipe,
            llm=DeferredLLMProvider(_NO_MODEL),
            strict=False,
            start=False,
            session=False,
            io="headless",
        )
        for member in engine.list_creatures():
            place = member.agent.config.config_place or file
            for note, minor in _told_of(member.agent, problems):
                _tell(f"{place}: {note}", file, faults, minor=minor)


__all__ = ["check_creature", "check_recipe"]

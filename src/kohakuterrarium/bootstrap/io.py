"""
Create configured input and output modules with CLI or stdout fallbacks.

Bare type names resolve through installed package manifests so packaged I/O can
be referenced without repeating module and class paths.
"""

from typing import Any

from kohakuterrarium.builtins.inputs import (
    create_builtin_input,
    is_builtin_input,
    list_builtin_inputs,
)
from kohakuterrarium.builtins.outputs import (
    StdoutOutput,
    create_builtin_output,
    is_builtin_output,
    list_builtin_outputs,
)
from kohakuterrarium.bootstrap.packaged import io_from_package
from kohakuterrarium.bootstrap.problems import config_problem
from kohakuterrarium.utils.wording.config_values import (
    A_NAME,
    did_you_mean,
    is_name,
    wrong_kind,
)
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import ModuleLoader, ModuleLoadError, Part
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.input.base import BaseInputModule, InputModule
from kohakuterrarium.modules.output.base import BaseOutputModule, OutputModule
from kohakuterrarium.packages.resolve import declared_names, resolve_package_io
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

AN_INPUT = Part("input", BaseInputModule, ("get_input",))
AN_OUTPUT = Part("output", BaseOutputModule, ("write",))

CLIInput = deferred("kohakuterrarium.builtins.inputs.cli:CLIInput")


def _type_of(key: str, kind: Any) -> Any:
    """``kind`` when it can name an input or output."""
    if not is_name(kind):
        raise ConfigError(wrong_kind(f"{key}.type", kind, A_NAME))
    return kind


def _loaded(
    part: Part,
    key: str,
    entry: Any,
    options: dict[str, Any],
    loader: ModuleLoader | None,
) -> Any | None:
    """The input or output that an entry names by its file or package.

    None, and a note why, when it cannot be used.
    """
    kind, module, class_name = entry.type, entry.module, entry.class_name
    if kind not in ("custom", "package"):
        # Bare names resolve through package manifest I/O entries.
        found = resolve_package_io(kind)
        if found is None:
            ours = list_builtin_inputs if part is AN_INPUT else list_builtin_outputs
            meant = did_you_mean(kind, [*ours(), *declared_names("io")])
            return _unusable(part, f"there is no {part.kind} '{kind}'{meant}")
        kind, (module, class_name) = "package", found
    if not module or not class_name:
        return _unusable(part, f"`{key}` has no `module` or no `class`")
    if loader is None:
        return _unusable(part, "no code can be loaded here")
    try:
        return loader.load_instance(
            module, class_name, module_type=kind, options=options, part=part
        )
    except (ModuleLoadError, TypeError) as error:
        return _unusable(part, str(error))


def _unusable(part: Part, why: str) -> None:
    config_problem(
        False, f"The {part.kind} is the terminal, as its own cannot be used: {why}"
    )


def create_input(
    config: AgentConfig,
    input_override: InputModule | None,
    loader: ModuleLoader | None,
) -> InputModule:
    """Return an explicit input or resolve one with a CLI fallback."""
    if input_override:
        return input_override

    entry = io_from_package(config.input, resolve_package_io)
    input_type = _type_of("input", entry.type)
    options = {
        "prompt": entry.prompt,
        **entry.options,
    }
    # TUI input and output must attach to the same agent session.
    if input_type == "tui" and "session_key" not in options:
        options["session_key"] = config.session_key or config.name

    if is_builtin_input(input_type):
        try:
            return create_builtin_input(input_type, options)
        except Exception as e:
            _unusable(AN_INPUT, str(e))
            return CLIInput(prompt=config.input.prompt)

    made = _loaded(AN_INPUT, "input", entry, entry.options, loader)
    return CLIInput(prompt=config.input.prompt) if made is None else made


def _create_output_module(
    key: str, entry: Any, options: dict[str, Any], loader: ModuleLoader | None
) -> OutputModule:
    """Resolve one output module with a stdout fallback."""
    if is_builtin_output(entry.type):
        try:
            return create_builtin_output(entry.type, options)
        except Exception as e:
            _unusable(AN_OUTPUT, str(e))
            return StdoutOutput()
    made = _loaded(AN_OUTPUT, key, entry, options, loader)
    return StdoutOutput() if made is None else made


def create_output(
    config: AgentConfig,
    output_override: OutputModule | None,
    loader: ModuleLoader | None,
) -> tuple[OutputModule, dict[str, OutputModule]]:
    """Create the default output and each named routing target."""
    if output_override:
        default_output = output_override
    else:
        output = io_from_package(config.output, resolve_package_io)
        out_options = output.options.copy()
        _type_of("output", output.type)
        # TUI input and output must attach to the same agent session.
        if config.output.type == "tui" and "session_key" not in out_options:
            out_options["session_key"] = config.session_key or config.name
        default_output = _create_output_module("output", output, out_options, loader)

    named_outputs: dict[str, OutputModule] = {}
    for name, declared in config.output.named_outputs.items():
        output_config = io_from_package(declared, resolve_package_io)
        key = f"output.named_outputs.{name}"
        _type_of(key, output_config.type)
        output_module = _create_output_module(
            key, output_config, output_config.options.copy(), loader
        )
        named_outputs[name] = output_module
        logger.debug("Named output registered", output_name=name)

    return default_output, named_outputs

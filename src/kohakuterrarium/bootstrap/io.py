"""
Create configured input and output modules with CLI or stdout fallbacks.

Bare type names resolve through installed package manifests so packaged I/O can
be referenced without repeating module and class paths.
"""

from typing import Any

from kohakuterrarium.builtins.inputs import (
    create_builtin_input,
    is_builtin_input,
)
from kohakuterrarium.builtins.outputs import (
    StdoutOutput,
    create_builtin_output,
    is_builtin_output,
)
from kohakuterrarium.bootstrap.packaged import io_from_package
from kohakuterrarium.core.config.check.wording import A_NAME, is_name, wrong_kind
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.loader import ModuleLoader, ModuleLoadError
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.input.base import InputModule
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.packages.resolve import resolve_package_io
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CLIInput = deferred("kohakuterrarium.builtins.inputs.cli:CLIInput")


def _type_of(key: str, kind: Any) -> Any:
    """``kind`` when it can name an input or output."""
    if not is_name(kind):
        raise ConfigError(wrong_kind(f"{key}.type", kind, A_NAME))
    return kind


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
            logger.error(
                "Failed to create builtin input",
                input_type=input_type,
                error=str(e),
            )
            return CLIInput(prompt=config.input.prompt)

    if input_type in ("custom", "package"):
        if not entry.module or not entry.class_name:
            logger.warning("Custom input missing module or class, using CLI")
            return CLIInput(prompt=config.input.prompt)
        if loader is None:
            logger.warning("No module loader available for custom input, using CLI")
            return CLIInput(prompt=config.input.prompt)
        try:
            return loader.load_instance(
                module_path=entry.module,
                class_name=entry.class_name,
                module_type=input_type,
                options=entry.options,
            )
        except ModuleLoadError as e:
            logger.error("Failed to load custom input", error=str(e))
            return CLIInput(prompt=config.input.prompt)

    # Bare names resolve through package manifest I/O entries.
    package_match = resolve_package_io(input_type)
    if package_match is not None:
        module_path, class_name = package_match
        if loader is None:
            logger.warning(
                "No module loader available for packaged input, using CLI",
                input_type=input_type,
            )
            return CLIInput(prompt=config.input.prompt)
        try:
            return loader.load_instance(
                module_path=module_path,
                class_name=class_name,
                module_type="package",
                options=config.input.options,
            )
        except ModuleLoadError as e:
            logger.error(
                "Failed to load packaged input",
                input_type=input_type,
                error=str(e),
            )
            return CLIInput(prompt=config.input.prompt)

    logger.warning("Unknown input type, using CLI", input_type=input_type)
    return CLIInput(prompt=config.input.prompt)


def _create_output_module(
    output_type: str,
    module_path: str | None,
    class_name: str | None,
    options: dict[str, Any],
    loader: ModuleLoader | None,
) -> OutputModule:
    """Resolve one output module with a stdout fallback."""
    if is_builtin_output(output_type):
        try:
            return create_builtin_output(output_type, options)
        except Exception as e:
            logger.error(
                "Failed to create builtin output",
                output_type=output_type,
                error=str(e),
            )
            return StdoutOutput()

    if output_type in ("custom", "package"):
        if not module_path or not class_name:
            logger.warning("Custom output missing module or class, using stdout")
            return StdoutOutput()
        if loader is None:
            logger.warning("No module loader available for custom output, using stdout")
            return StdoutOutput()
        try:
            return loader.load_instance(
                module_path=module_path,
                class_name=class_name,
                module_type=output_type,
                options=options,
            )
        except ModuleLoadError as e:
            logger.error("Failed to load custom output", error=str(e))
            return StdoutOutput()

    # Bare names resolve through package manifest I/O entries.
    package_match = resolve_package_io(output_type)
    if package_match is not None:
        pkg_module, pkg_class = package_match
        if loader is None:
            logger.warning(
                "No module loader available for packaged output, using stdout",
                output_type=output_type,
            )
            return StdoutOutput()
        try:
            return loader.load_instance(
                module_path=pkg_module,
                class_name=pkg_class,
                module_type="package",
                options=options,
            )
        except ModuleLoadError as e:
            logger.error(
                "Failed to load packaged output",
                output_type=output_type,
                error=str(e),
            )
            return StdoutOutput()

    logger.warning("Unknown output type, using stdout", output_type=output_type)
    return StdoutOutput()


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
        _type_of("output", config.output.type)
        # TUI input and output must attach to the same agent session.
        if config.output.type == "tui" and "session_key" not in out_options:
            out_options["session_key"] = config.session_key or config.name
        default_output = _create_output_module(
            output_type=config.output.type,
            module_path=output.module,
            class_name=output.class_name,
            options=out_options,
            loader=loader,
        )

    named_outputs: dict[str, OutputModule] = {}
    for name, declared in config.output.named_outputs.items():
        output_config = io_from_package(declared, resolve_package_io)
        output_module = _create_output_module(
            output_type=_type_of(f"output.named_outputs.{name}", output_config.type),
            module_path=output_config.module,
            class_name=output_config.class_name,
            options=output_config.options.copy(),
            loader=loader,
        )
        named_outputs[name] = output_module
        logger.debug("Named output registered", output_name=name)

    return default_output, named_outputs

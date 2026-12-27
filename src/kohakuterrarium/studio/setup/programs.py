"""Connects through a program the user signed in to, by a package that runs it."""

import asyncio
import importlib
import json
import shutil
import subprocess
from dataclasses import replace

from kohakuterrarium.errors import LibraryVersionError
from kohakuterrarium.llm.profiles.backend_registry import (
    backend_doctor,
    bound_backend,
    package_backend,
)
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    MarketplaceNotFoundError,
)
from kohakuterrarium.studio.setup.kept import kept_program, signed_out
from kohakuterrarium.studio.setup.known_programs import PROGRAMS, Program
from kohakuterrarium.studio.setup.problems import (
    Problem,
    SetupProblem,
    action,
    explain,
    problem,
    program_actions,
    sign_in_actions,
    without_secrets,
)
from kohakuterrarium.utils.deferred import deferred

complete_package = deferred("kohakuterrarium.packages.install:complete_package")
ensure = deferred("kohakuterrarium.packages.install:ensure")
install_package_spec = deferred("kohakuterrarium.packages.install:install_package_spec")
lacking = deferred("kohakuterrarium.packages.libraries.restore:lacking")

_STATUS_SECONDS = 8
# A phone takes longer to start a program.
_KEPT_STATUS_SECONDS = 40


def signed_in(program: Program) -> bool | None:
    """What the program itself says about its login; None when it cannot say."""
    path = shutil.which(program.command)
    kept = kept_program(program)
    if kept is not None and not program.status:
        return kept.signed_in
    if path is None or not program.status:
        return None
    try:
        done = subprocess.run(
            [path, *program.status],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_KEPT_STATUS_SECONDS if kept else _STATUS_SECONDS,
            check=False,
            stdin=subprocess.DEVNULL,
        )
        return bool(json.loads(done.stdout).get("loggedIn"))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None


def installed(program: Program) -> bool:
    """Whether the package is there already, with every library it names."""
    root = get_package_root(program.package)
    return root is not None and not lacking(root)


async def install(program: Program) -> None:
    """Install the package through the package manager and its version checks.

    Raises:
        SetupProblem: No version fits this KT, or the installation failed.
    """
    try:
        await asyncio.to_thread(_install, program)
    except IncompatibleFrameworkError as error:
        raise problem(
            "package_version",
            "other_way",
            detail=str(error),
            package=program.package,
        ) from error
    except Exception as error:
        raise not_installed(program.package, error) from error
    importlib.invalidate_caches()


def not_installed(package: str, error: Exception) -> SetupProblem:
    """The problem of a package that could not be fetched, or whose libraries this KT
    cannot have, with what to do about it."""
    if any(isinstance(one, LibraryVersionError) for one in (error, error.__cause__)):
        values, ways = {"package": package}, (action("other_way"),)
        return SetupProblem(
            Problem("package_version", values, ways, str(error), "library")
        )
    return problem(
        "package_install",
        "retry",
        action("copy_command", command=f"kt install @{package}"),
        "other_way",
        detail=without_secrets(str(error)),
        package=package,
    )


def _install(program: Program) -> None:
    if get_package_root(program.package) is not None:
        complete_package(program.package)
        return
    try:
        ensure(f"@{program.package}")
    except MarketplaceNotFoundError:
        install_package_spec(program.repo, name_override=program.package)


async def check_program(program: Program) -> None:
    """Let the package look at the program.

    Raises:
        SetupProblem: The program is missing, too old or signed out.
    """
    try:
        if package_backend(program.provider) is None:
            raise RuntimeError(f"{program.package} provides no {program.provider}")
        await asyncio.to_thread(backend_doctor, program.provider)
    except Exception as error:
        raise program_problem(program, error) from error


# Reasons that a program tells of its account; they are no fault of the program.
_OF_THE_ACCOUNT = (
    "limit_used",
    "no_access",
    "no_credit",
    "region",
    "kept_out",
    "rate_limited",
)


def program_problem(
    program: Program, error: BaseException, *, asked: bool = False
) -> SetupProblem:
    """The problem behind a failed check of ``program``, or behind the question it was
    ``asked``."""
    model = program.name if asked else ""
    found = explain(error, provider=program.provider, model=model)
    if found.id in _OF_THE_ACCOUNT:
        return SetupProblem(_without_models(found))
    if found.id in ("signed_out", "program_failed"):
        if found.id == "signed_out":
            signed_out(program)
        return SetupProblem(found)
    texts = []
    current: BaseException | None = error
    while current is not None and len(texts) < 6:
        texts.append(str(current))
        current = current.__cause__ or current.__context__
    raw = " ".join(texts)
    if "not signed in" in raw.lower():
        signed_out(program)
        ways = sign_in_actions(program.provider, program.sign_in)
        return problem("signed_out", *ways, program=program.name)
    if asked and found.id in ("refused", "no_answer"):
        return SetupProblem(_without_models(found))
    return problem(
        "program_failed",
        *program_actions(program.provider),
        detail=without_secrets(raw),
        program=program.name,
    )


def _without_models(found: Problem) -> Problem:
    """A creature of its own begins with the model of its package."""
    ways = tuple(one for one in found.actions if one["id"] != "choose_model")
    return replace(found, actions=ways)


def runs_itself(program: Program) -> bool:
    """Whether the program is a creature of its own instead of a model."""
    return bound_backend(program.provider) is not None


__all__ = [
    "PROGRAMS",
    "Program",
    "check_program",
    "install",
    "installed",
    "program_problem",
    "runs_itself",
    "signed_in",
]

"""Connects through a program the user signed in to, by a package that runs it."""

import asyncio
import importlib
import json
import shutil
import subprocess
from dataclasses import dataclass

from kohakuterrarium.llm.profiles.backend_registry import (
    backend_doctor,
    bound_backend,
    package_backend,
)
from kohakuterrarium.packages.install import ensure, install_package_spec
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    MarketplaceNotFoundError,
)
from kohakuterrarium.studio.setup.problems import (
    SetupProblem,
    action,
    problem,
    without_secrets,
)

_STATUS_SECONDS = 8


@dataclass(frozen=True)
class Program:
    """A command line program with its own login, and the package that uses it."""

    provider: str
    name: str
    command: str
    package: str
    repo: str
    sign_in: str
    model: str = ""
    creature: str = ""
    status: tuple[str, ...] = ()


CLAUDE_CODE = Program(
    provider="claude-code",
    name="Claude Code",
    command="claude",
    package="kt-claude-code",
    repo="https://github.com/Kohaku-Lab/kt-claude-code",
    sign_in="claude auth login",
    model="claude-code-sonnet",
    status=("auth", "status", "--json"),
)
ANTIGRAVITY = Program(
    provider="agy",
    name="Google Antigravity",
    command="agy",
    package="kt-agy",
    repo="https://github.com/Kohaku-Lab/kt-agy",
    sign_in="agy acp --login",
    creature="@kt-agy/creatures/agy",
)
PROGRAMS: dict[str, Program] = {p.provider: p for p in (CLAUDE_CODE, ANTIGRAVITY)}


def signed_in(program: Program) -> bool | None:
    """What the program itself says about its login; None when it cannot say."""
    path = shutil.which(program.command)
    if path is None or not program.status:
        return None
    try:
        done = subprocess.run(
            [path, *program.status],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_STATUS_SECONDS,
            check=False,
            stdin=subprocess.DEVNULL,
        )
        return bool(json.loads(done.stdout).get("loggedIn"))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None


def installed(program: Program) -> bool:
    """Whether the package is there already."""
    return get_package_root(program.package) is not None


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
        raise problem(
            "package_install",
            "retry",
            action("copy_command", command=f"kt install @{program.package}"),
            "other_way",
            detail=without_secrets(str(error)),
            package=program.package,
        ) from error
    importlib.invalidate_caches()


def _install(program: Program) -> None:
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


def program_problem(program: Program, error: BaseException) -> SetupProblem:
    """The problem behind a failed check of ``program``."""
    texts = []
    current: BaseException | None = error
    while current is not None and len(texts) < 6:
        texts.append(str(current))
        current = current.__cause__ or current.__context__
    raw = " ".join(texts)
    command = action("copy_command", command=program.sign_in)
    if "not signed in" in raw.lower():
        return problem(
            "signed_out", command, "retry", "other_way", program=program.name
        )
    return problem(
        "program_failed",
        "retry",
        "other_way",
        detail=without_secrets(raw),
        program=program.name,
    )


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

"""``kt doctor`` — pre-flight environment + config validation.

Thin CLI wrapper over :mod:`kohakuterrarium.validate`: same checks,
raise-instead-of-warn semantics, rendered as a ✓/✗ report.  Exit code
is 0 only when no executed check failed; what is only not set up yet is
marked with – and fails nothing.  Warnings about the creature's
config and what is open are listed after the checks and change nothing about it.
"""

import asyncio
import importlib
import importlib.util
import platform
import sys

from kohakuterrarium import validate
from kohakuterrarium.cli.entry.window import installed_app, window_missing
from kohakuterrarium.cli.install.shims import shims_summary
from kohakuterrarium.cli.install.told import several_lines
from kohakuterrarium.cli.doctor.left_libraries import left_lines
from kohakuterrarium.cli.doctor.left_programs import program_lines
from kohakuterrarium.cli.doctor.open_things import open_things_lines
from kohakuterrarium.cli.validate import fault_line, summary
from kohakuterrarium.cli.doctor.speeds import speed_lines
from kohakuterrarium.cli.doctor.way_out import out_of_reach, places, way_out
from kohakuterrarium.cli.words import WORDS, say, told
from kohakuterrarium.cli.words.layout import cells
from kohakuterrarium.errors import KTError, NoModelYetError, PackageError
from kohakuterrarium.hosting.installs.version import (
    detect_install_source,
    get_package_version,
)
from kohakuterrarium.llm.profiles.backend_registry import (
    backend_doctor,
    package_backend,
)
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    resolve_controller_llm,
)
from kohakuterrarium.llm.recovery.refusal import stated_refusal
from kohakuterrarium.package_check import check, is_package
from kohakuterrarium.packages.installed.newer import look, newer_packages
from kohakuterrarium.packages.libraries.restore import bring_back
from kohakuterrarium.packages.locations import missing_links, shown_name
from kohakuterrarium.packages.resolve import link_missing, resolve_any_path
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.serving.desktop.webview_probe import (
    WINDOW,
    describe,
    native_window_available,
)
from kohakuterrarium.studio.persistence.files.moved import note_home
from kohakuterrarium.terrarium.config import is_recipe
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.platform.cpp_runtime import missing_cpp_runtime
from kohakuterrarium.utils.file.computer import cannot_lock
from kohakuterrarium.utils.file.share import on_share
from kohakuterrarium.utils.install.health import NEWER, faults
from kohakuterrarium.utils.install.words import say as say_install
from kohakuterrarium.utils.install.trouble import (
    fault_lines,
    newer_lines,
    repair_lines,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LOOK_SECONDS = 20.0
NOT_YET = "Nothing is broken. What is marked with – is not set up yet."

# Their libraries are built per system: one made for a newer system fails to load.
COMPILED_PACKAGES = (
    "bcrypt",
    "cryptography.hazmat.bindings._rust",
    "pymupdf",
    "jiter",
    "kohakuvault",
    "PIL._imaging",
    "tokenizers",
)


def _check(label: str, fn) -> tuple[bool, str]:
    """Run one check; return (ok, detail)."""
    try:
        out = fn()
        return True, say(str(out)) if out is not None else ""
    except (KTError, ValueError) as exc:
        return False, told(str(exc), WORDS, say)
    except Exception as exc:
        # An error that states what it is has a text meant for the user.
        name = "" if stated_refusal(exc) else f"{type(exc).__name__}: "
        return False, f"{name}{exc}"


def _compiled_packages() -> str:
    """Load the compiled packages that are installed; name those that cannot load."""
    broken = []
    loaded = []
    for name in COMPILED_PACKAGES:
        if importlib.util.find_spec(name.partition(".")[0]) is None:
            continue
        try:
            importlib.import_module(name)
            loaded.append(name.partition(".")[0])
        except ImportError as exc:
            broken.append(f"{name}: {exc}")
    if broken:
        raise ImportError(
            "; ".join([*broken, *filter(None, [missing_cpp_runtime(say_install)])])
        )
    return ", ".join(loaded)


def _fault_of_python() -> list[str]:
    """A line about a fault of this version of Python that keeps KT from starting."""
    if not (3, 15) <= sys.version_info < (3, 15, 2):
        return []
    text = (
        "Python {version} has a fault that can keep KT from starting now and then. "
        "Python 3.15.2 and newer do not have it."
    )
    return [say(text, version=platform.python_version())]


def _window() -> str:
    """Whether ``kt app`` opens a window here, or what it still needs."""
    if installed_app():
        return WINDOW
    return (native_window_available() and window_missing()) or describe()


def _this_kt() -> str:
    """What someone who reports a problem has to name first."""
    return ", ".join(
        (
            get_package_version(),
            detect_install_source(),
            f"Python {platform.python_version()}",
            f"{platform.system()} {platform.release()} {platform.machine()}",
        )
    )


def _installed_packages() -> str:
    """The installed packages; a link whose folder is not there is a failure."""
    try:
        note_home()
    except Exception:  # Then links are looked for where they say.
        logger.warning("the earlier place of KT is not known", exc_info=True)
    if missing := missing_links():
        raise PackageError(link_missing(*next(iter(missing.items()))))
    names = ", ".join(shown_name(p["name"]) for p in list_packages())
    return names or say("(none)")


def _package_libraries() -> None:
    """Install what the packages lack; name the packages that still lack something."""
    if failed := bring_back(again=True):
        raise PackageError("; ".join(f"{name}: {why}" for name, why in failed.items()))


def _packages_behind(ask: bool) -> list[str]:
    """A line for every installed package that is behind; ``ask`` anew who knows."""
    try:
        if ask:
            asyncio.run(asyncio.wait_for(look(), LOOK_SECONDS))
    except Exception as error:  # Nobody answers: what is known already is told.
        logger.debug("nobody told which packages are behind", error=str(error))
    return [
        f"{name}: {say(newer.sentence, version=newer.version, command=newer.command)}"
        for name, newer in newer_packages().items()
    ]


def _package_backend_type(selector: str | None) -> str:
    """The selector's backend type when a package provides it, else ``""``."""
    profile = resolve_controller_llm({}, llm=selector)
    if profile is None or package_backend(profile.backend_type) is None:
        return ""
    return profile.backend_type


def _names_package(target: str) -> bool:
    try:
        return is_package(target)
    except (KTError, ValueError, OSError):
        return False


def _names_recipe(target: str) -> bool:
    try:
        return is_recipe(resolve_any_path(target))
    except (KTError, ValueError, OSError):
        return False  # What is wrong with it is told when it is built.


def doctor_cli(
    target: str | None = None,
    *,
    llm: str | None = None,
    ping: bool = False,
) -> int:
    """Run the doctor report.

    Args:
        target: Optional folder / ``@pkg`` ref of a creature, a recipe or a
            whole package, to dry-run build with full strictness.
        llm: Optional model selector to validate (defaults to the
            configured default model).
        ping: Also make one real LLM round-trip (network).
    """
    results: list[tuple[str, bool, str]] = []
    not_yet: set[str] = set()
    warnings: list[str] = []
    in_package: list[str] = []

    def run(label: str, fn) -> bool:
        """Execute and record one doctor check."""
        ok, detail = _check(label, fn)
        results.append((label, ok, detail))
        return ok

    def _config_dir():
        """Verify that the configuration directory is writable."""
        d = config_dir()
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".kt-doctor-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        if refusal := cannot_lock(d):
            raise refusal
        return say("{path}, on a network share", path=d) if on_share(d) else d

    run("KohakuTerrarium", _this_kt)

    run(say("config dir writable"), _config_dir)

    run(say("installed packages"), _installed_packages)

    run(say("libraries of packages"), _package_libraries)

    every = faults()
    newer = [fault for fault in every if fault.kind == NEWER]
    found = [fault for fault in every if fault.kind != NEWER]
    own = say("libraries of KT")
    results.append((own, not found, "; ".join(fault_lines(found))))

    # Shim status is informational and never raises for missing installations.
    run(say("terminal shims"), shims_summary)
    run(say("desktop window"), _window)
    run(say("compiled packages"), _compiled_packages)
    run(say("way to the internet"), way_out)

    selector = llm or get_default_model() or None
    if selector or llm is None:
        name = selector or say("default")
        label = say("llm resolves ({name})", name=name)
        note = say("(not contacted: --ping makes a real request)")
        untested = "" if ping else f"  {note}"

        def _model() -> str:
            """Validate the model; a KT that has none yet lacks it, and nothing fails."""
            try:
                return validate.llm(selector) + untested
            except NoModelYetError as exc:
                not_yet.add(label)
                return told(str(exc), WORDS, say)

        resolved = run(label, _model) and label not in not_yet
        backend_type = _package_backend_type(selector) if resolved else ""
        if backend_type:
            run(
                say("backend status ({name})", name=backend_type),
                lambda: backend_doctor(backend_type) or say("no status check"),
            )

    if target:

        def _build():
            """Validate and summarize the requested creature."""
            report = validate.creature(target)
            warnings.extend(report.warnings)
            built = "{name} [model={model}, tools: {tools}, plugins: {plugins}]"
            return say(
                built,
                name=report.name,
                model=report.model_identifier,
                tools=len(report.tools),
                plugins=len(report.plugins),
            )

        def _build_team():
            """Validate and summarize the requested recipe."""
            report = asyncio.run(validate.terrarium(target))
            warnings.extend(report.warnings)
            return say(
                "{name} [creatures: {creatures}, channels: {channels}]",
                name=report.name,
                creatures=len(report.creatures),
                channels=len(report.channels),
            )

        def _package():
            """Check the requested package with all it lists."""
            checked = check(target)
            in_package.extend(fault_line(one) for one in checked.found)
            if checked.faults:
                raise PackageError(summary(checked))
            return summary(checked)

        if _names_package(target):
            run(say("package works ({name})", name=target), _package)
        elif _names_recipe(target):
            run(say("recipe builds ({name})", name=target), _build_team)
        else:
            run(say("creature builds ({name})", name=target), _build)

    if ping:
        run(
            say("llm ping ({name})", name=selector or say("default")),
            lambda: asyncio.run(validate.ping(selector)),
        )

    width = max(cells(label) for label, _ok, _d in results)
    all_ok = True
    for label, ok, detail in results:
        mark = "–" if label in not_yet else "✓" if ok else "✗"
        line = f" {mark} {label}{' ' * (width - cells(label))}"
        if detail:
            line += f"  {detail}"
        print(line)
        all_ok = all_ok and ok
    for line in _fault_of_python() + newer_lines(newer):
        print(f" ! {line}")
    for warning in warnings:
        print(f" ! {told(warning, WORDS, say)}")
    for line in in_package:
        print(f" ! {line}")
    asked = places()
    closed = out_of_reach(asked)
    for text in closed:
        first, *more = text.splitlines()
        print("\n".join([f" ! {first}", *(f"     {one}" for one in more)]))
    for line in speed_lines():
        print(f"   {line}")
    for line in _packages_behind(ask=len(closed) < len(asked)):
        print(f" ! {line}")

    for lines in (several_lines(), left_lines(), program_lines()):
        if lines:
            print("\n".join([f" ! {lines[0]}", *lines[1:]]))

    if found:
        print("\n".join(["", *repair_lines(found)]))

    print()
    print("\n".join(open_things_lines()))
    print()
    verdict = NOT_YET if not_yet else "All checks passed."
    print(say(verdict if all_ok else "Some checks FAILED — see above."))
    return 0 if all_ok else 1


def dispatch_doctor(args) -> int:
    """Dispatch parsed doctor arguments."""
    return doctor_cli(args.target, llm=args.llm, ping=args.ping)

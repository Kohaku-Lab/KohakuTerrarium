"""``kt doctor`` — pre-flight environment + config validation.

Thin CLI wrapper over :mod:`kohakuterrarium.validate`: same checks,
raise-instead-of-warn semantics, rendered as a ✓/✗ report.  Exit code
is 0 only when every executed check passed; warnings about the creature's
config and what is open are listed after the checks and change nothing about it.
"""

import asyncio
import importlib
import importlib.util

from kohakuterrarium import validate
from kohakuterrarium.cli.open_things import open_things_lines
from kohakuterrarium.cli.shims import shims_summary
from kohakuterrarium.serving.desktop.webview_probe import (
    describe as describe_native_window,
)
from kohakuterrarium.llm.profiles.backend_registry import (
    backend_doctor,
    package_backend,
)
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    resolve_controller_llm,
)
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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
        return True, str(out) if out is not None else ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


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
        raise ImportError("; ".join(broken))
    return ", ".join(loaded)


def _package_backend_type(selector: str | None) -> str:
    """The selector's backend type when a package provides it, else ``""``."""
    profile = resolve_controller_llm({}, llm=selector)
    if profile is None or package_backend(profile.backend_type) is None:
        return ""
    return profile.backend_type


def doctor_cli(
    target: str | None = None,
    *,
    llm: str | None = None,
    ping: bool = False,
) -> int:
    """Run the doctor report.

    Args:
        target: Optional creature config folder / ``@pkg`` ref to
            dry-run build with full strictness.
        llm: Optional model selector to validate (defaults to the
            configured default model).
        ping: Also make one real LLM round-trip (network).
    """
    results: list[tuple[str, bool, str]] = []
    warnings: list[str] = []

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
        return d

    run("config dir writable", _config_dir)

    run(
        "installed packages",
        lambda: ", ".join(p.get("name", "?") for p in list_packages()) or "(none)",
    )

    # Shim status is informational and never raises for missing installations.
    run("terminal shims", shims_summary)
    run("desktop window", describe_native_window)
    run("compiled packages", _compiled_packages)

    selector = llm or get_default_model() or None
    if selector or llm is None:
        untested = "" if ping else "  (not contacted: --ping makes a real request)"
        resolved = run(
            f"llm resolves ({selector or 'default'})",
            lambda: validate.llm(selector) + untested,
        )
        backend_type = _package_backend_type(selector) if resolved else ""
        if backend_type:
            run(
                f"backend status ({backend_type})",
                lambda: backend_doctor(backend_type) or "no status check",
            )

    if target:

        def _build():
            """Validate and summarize the requested creature."""
            report = validate.creature(target)
            warnings.extend(report.warnings)
            return (
                f"{report.name} [model={report.model_identifier}, "
                f"{len(report.tools)} tools, {len(report.plugins)} plugins]"
            )

        run(f"creature builds ({target})", _build)

    if ping:
        run(
            f"llm ping ({selector or 'default'})",
            lambda: asyncio.run(validate.ping(selector)),
        )

    width = max(len(label) for label, _ok, _d in results)
    all_ok = True
    for label, ok, detail in results:
        mark = "✓" if ok else "✗"
        line = f" {mark} {label.ljust(width)}"
        if detail:
            line += f"  {detail}"
        print(line)
        all_ok = all_ok and ok
    for warning in warnings:
        print(f" ! {warning}")

    print()
    print("\n".join(open_things_lines()))
    print()
    print("All checks passed." if all_ok else "Some checks FAILED — see above.")
    return 0 if all_ok else 1


def add_doctor_subparser(subparsers) -> None:
    """Register the ``doctor`` subcommand on the main parser."""
    p = subparsers.add_parser(
        "doctor",
        help="Validate your setup (config dir, packages, model, creature)",
    )
    p.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Optional creature config folder or @pkg/... ref to dry-run build",
    )
    p.add_argument(
        "--llm",
        default=None,
        help="Model selector to validate (defaults to the configured default)",
    )
    p.add_argument(
        "--ping",
        action="store_true",
        help="Also make one real (billed) LLM round-trip",
    )


def dispatch_doctor(args) -> int:
    """Dispatch parsed doctor arguments."""
    return doctor_cli(args.target, llm=args.llm, ping=args.ping)

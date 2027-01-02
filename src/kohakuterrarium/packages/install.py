"""Install / update / uninstall installed packages.

Git operations go through :mod:`kohakuterrarium.packages.git_backend`
which picks the best available implementation at call time:

    1. The native ``git`` binary via ``subprocess`` (fastest, used on
       desktop / CI where ``git`` is on ``$PATH``).
    2. The pure-Python ``dulwich`` library (slower but binary-free,
       used on **Android** Briefcase / Chaquopy where no ``git``
       binary ships in the APK).

Both backends present the same ``clone`` / ``pull`` API so the rest
of this module doesn't know which is running.
"""

import shutil
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

from kohakuterrarium.errors import PackageError, PackageLibrariesError
from kohakuterrarium.packages import copies, git_backend, sources
from kohakuterrarium.packages.installed.changes import ADDED, changed_files
from kohakuterrarium.packages.installed.needed import Needed, missing, named_in
from kohakuterrarium.packages.installed.place import put, staging, take_out
from kohakuterrarium.packages.installed.record import (
    can_update,
    read_record,
    without_login,
)
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.libraries.fitting import check_fitting
from kohakuterrarium.packages.libraries.restore import lacking
from kohakuterrarium.packages.locations import (
    _packages_dir,
    get_package_root,
    installed_name,
    is_local_project,
    is_package_name,
    remove_link,
    write_link,
)
from kohakuterrarium.packages.manifest import (
    DEP_POLICIES,
    _install_python_deps,
    renew_libraries,
    _load_manifest,
    _validate_package,
    named_libraries,
)
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.sources import (
    kind_of,
    name_in,
    unpacked,
    with_version,
)
from kohakuterrarium.utils.file.path import is_link
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.refusal import Refusal
from kohakuterrarium.utils.secrets import hide_logins

logger = get_logger(__name__)

# The sources of the packages that are installed because another one needs them.
_BRINGING: ContextVar[frozenset[str]] = ContextVar("bringing", default=frozenset())
# What Python has compiled belongs to the files it was made from.
_COMPILED = shutil.ignore_patterns("__pycache__")
# What a record says of where the package is from.
# Whoever installs or updates gets what the marketplace has now: a stored list may be so old.
_LISTED_SECONDS = 60.0
_ORIGIN = ("ref", "spec", "source_alias", "pinned", "version", "framework")


def _check_deps_policy(deps: str) -> None:
    """Reject an unknown ``deps`` policy BEFORE any clone/copy happens."""
    if deps not in DEP_POLICIES:
        raise PackageError(
            f"Unknown deps policy: {deps!r} (expected one of {DEP_POLICIES})"
        )


def _checked_name(name: str) -> str:
    """``name`` when a package can be installed under it."""
    if not is_package_name(str(name)):
        raise PackageError(f"{str(name)!r} cannot be the name of a package")
    return name


def ensure(spec: str, *, deps: str = "auto") -> str:
    """Idempotent install — return the package name, installing if needed.

    The missing primitive for scripts: ``kt.packages.ensure("@kt-biome")``
    at the top of a batch job guarantees the package is present without
    re-resolving the marketplace (or re-cloning) on every run.

    If a package with the spec's name is already installed, returns
    immediately — **no version check is performed**, even for pinned
    specs like ``@pkg@v1.2.0``. Use :func:`install_package_spec` to
    force a specific version onto an existing install.

    Args:
        spec: Anything :func:`install_package_spec` accepts —
            ``@name`` / ``@name@version`` / ``@source/name``, a git
            URL, a zip file, or a local directory path.
        deps: Dependency policy for a fresh install (``"auto"`` /
            ``"never"``); ignored when the package is already present.

    Returns:
        The installed package name (usable in ``@<name>/...`` refs).
    """
    _check_deps_policy(deps)
    name: str | None = None
    if marketplace.is_spec(spec):
        _source, name, _version = marketplace.parse_spec(spec)
        if "/" in name:
            # ``@pkg/sub/path`` parses as ``@source/name`` — for the
            # idempotency check, the candidate package is the first
            # segment. install_package_spec raises the disambiguating
            # error if it really is a path reference.
            name = spec[1:].split("/", 1)[0]
    elif kind_of(spec) == sources.FOLDER:
        folder = Path(spec).expanduser()
        name = _load_manifest(folder).get("name", folder.name)
    else:
        name = name_in(spec)

    if name and get_package_root(name) is not None:
        logger.debug("Package already installed", package=name, spec=spec)
        return name
    return install_package_spec(spec, deps=deps)


def install_package_spec(
    spec: str,
    editable: bool = False,
    name_override: str | None = None,
    *,
    deps: str = "auto",
    report: Report | None = None,
) -> str:
    """Install by spec — ``@name`` / ``@name@version`` / ``@source/name`` / git URL / zip / local path.

    Marketplace specs (``@``-prefixed) resolve through
    :func:`marketplace.resolve_sync` to a concrete git URL + the entry's
    canonical ``name`` (which is authoritative for the install id,
    regardless of the source repo's directory name) + the resolved
    version tag (which becomes the git ref the cloner checks out, so
    ``kt install @x@v1.2.0`` genuinely pins to that tag instead of
    silently grabbing default-branch HEAD).  Everything else falls
    through to :func:`install_package` unchanged.

    Editable installs of a marketplace package are unsupported — git
    clones cannot be ``-e`` linked; raise immediately rather than
    silently dropping the flag.

    ``deps`` is the Python-dependency policy (``"auto"`` / ``"never"``)
    threaded down to :func:`install_package`, as is ``report``.
    """
    _check_deps_policy(deps)
    if marketplace.is_spec(spec):
        if editable:
            raise ValueError(
                "Cannot install a marketplace spec as editable; "
                "use `kt install -e <local-path>` instead"
            )
        try:
            entry, version = marketplace.resolve_sync(spec, max_age=_LISTED_SECONDS)
        except marketplace.MarketplaceNotFoundError as exc:
            # ``@pkg/sub/path`` is a config *path reference*, not an
            # install spec — the slash makes parse_spec read it as
            # ``@source/name``.  Point the user at the right command.
            _source, name, _version = marketplace.parse_spec(spec)
            if "/" in name:
                pkg = spec[1:].split("/", 1)[0]
                raise marketplace.MarketplaceNotFoundError(
                    f"{exc} — {spec!r} looks like a package path "
                    f"reference (used in configs / kt run), not an "
                    f"install spec. To install the package, run: "
                    f"kt install @{pkg}"
                ) from exc
            raise
        url = marketplace.install_url(entry, version)
        # Prefer ``version.commit`` (immutable) over ``version.tag``
        # (mutable upstream — a tag can be force-moved).  CI on the
        # marketplace side fills in commit on PR merge; entries
        # without it fall back to the tag.
        ref = version.commit or version.tag
        logger.info(
            "Resolved marketplace spec",
            spec=spec,
            entry=entry.name,
            version=version.tag,
            ref=ref,
            url=url,
            source=entry.source_alias,
        )
        _alias, _name, requested = marketplace.parse_spec(spec)
        return install_package(
            url,
            editable=False,
            name_override=name_override or entry.name,
            ref=ref,
            deps=deps,
            report=report,
            intent={
                "spec": spec,
                "source_alias": entry.source_alias or None,
                "pinned": requested is not None,
                "version": version.tag,
                "framework": version.framework or entry.framework,
            },
        )
    return install_package(
        spec, editable=editable, name_override=name_override, deps=deps, report=report
    )


def install_package(
    source: str,
    editable: bool = False,
    name_override: str | None = None,
    ref: str | None = None,
    *,
    deps: str = "auto",
    intent: dict | None = None,
    report: Report | None = None,
) -> str:
    """Install a creature/terrarium package, and the packages it names as needed.

    Args:
        source: Git URL (``@version`` behind it pins one), zip file or local path.
        editable: If True, store a pointer to the source directory
                  instead of copying (like pip -e).
        name_override: Override package name (default: that of the repository, or from
                  kohaku.yaml or the dir name).
        ref: For git installs only — branch / tag / SHA to check out after clone.
        deps: ``"auto"`` installs the manifest's ``packages``, ``python_dependencies``
              and ``requirements.txt``; ``"never"`` skips them.
        report: Is filled with what there is to tell.

    Returns:
        Installed package name.

    Raises:
        LibraryVersionError: this KT can never have a library it needs; nothing changed.
        PackageLibrariesError: the package is in place, its Python libraries are not.
    """
    _check_deps_policy(deps)
    report = Report() if report is None else report
    # Read at call time, so that tests can move the folder.
    _packages_dir().mkdir(parents=True, exist_ok=True)
    match kind_of(source):
        case sources.GIT:
            if ref is None:
                source, ref = with_version(source)
                intent = intent or ({"pinned": True, "version": ref} if ref else None)
            name = _install_from_git(
                source, name_override, ref, intent or {}, report, deps
            )
        case sources.ZIP:
            local = Path(source).expanduser().exists()
            with unpacked(source) as folder:
                name = _copy_in(
                    folder, name_override, report, deps, "" if local else source
                )
        case sources.FOLDER if editable:
            name = _link(
                Path(source).expanduser().resolve(), name_override, report, deps
            )
        case sources.FOLDER:
            folder = Path(source).expanduser().resolve()
            name = _copy_in(folder, name_override, report, deps)
        case _:
            raise ValueError(
                f"Cannot install from: {hide_logins(source)}. Give @name for the "
                "marketplace, a git address, a folder, or a zip file."
            )
    complete_package(name, deps=deps, report=report)
    return name


def complete_package(
    name: str, *, deps: str = "auto", report: Report | None = None
) -> None:
    """Install what an installed package needs: other packages, then Python libraries."""
    report = Report() if report is None else report
    root = get_package_root(name)
    if root is None:
        raise FileNotFoundError(f"Package not installed: {name}")
    for one in missing(named_in(_load_manifest(root))):
        _bring(one, name, deps, report)
    try:
        _install_python_deps(root, deps=deps)
    except PackageError as error:
        raise PackageLibrariesError(str(error), package=name) from error


def _bring(one: Needed, name: str, deps: str, report: Report) -> None:
    """Install the package ``one`` that package ``name`` needs, and tell what became of it."""
    on_the_way = _BRINGING.get()
    if one.source in on_the_way:
        return
    if deps == "never":
        report.notes.append(
            f"{name} needs the package {one.name}, which is not installed: "
            f"kt install {hide_logins(one.source)}"
        )
        return
    called = None if marketplace.is_spec(one.source) else one.name
    token = _BRINGING.set(on_the_way | {one.source})
    try:
        install_package_spec(one.source, name_override=called, report=report)
        report.notes.append(
            f"{name} needs the package {one.name}, which is installed now too"
        )
    except PackageLibrariesError as error:
        report.notes.append(f"{one.name}: {error}")
    except Exception as error:
        logger.warning(
            "A needed package is missing", package=one.name, error=str(error)
        )
        report.notes.append(
            f"{name} needs the package {one.name}, which could not be installed: "
            f"{hide_logins(str(error))}"
        )
    finally:
        _BRINGING.reset(token)


def update_package(
    name: str, *, deps: str = "auto", report: Report | None = None
) -> str:
    """Move an installed, non-editable, git-backed package to its newest version.

    Four cases. A package the user pinned to an explicit version is refused,
    because that is what a pin means. A marketplace package installed without a
    version is re-resolved and swapped transactionally — resolution is what
    "newest" means, and ``git pull`` cannot express it against the detached
    HEAD every pinned clone leaves behind. A plain git clone is fast-forwarded.
    Editable and non-git packages are the caller's to filter.

    Files the user changed are taken along (:mod:`.installed.changes`); ``report`` says so.

    Raises FileNotFoundError when nothing by that name is installed, and
    PackageError for a refusal or a failed update; the version that is there stays.
    """
    _check_deps_policy(deps)
    if is_local_project(name):
        raise PackageError(
            "The local project is not an installed package and cannot be updated"
        )
    report = Report() if report is None else report
    name = installed_name(name) or name
    target = get_package_root(name)
    if target is None:
        raise FileNotFoundError(f"Package not installed: {name}")
    if not can_update(target):
        raise PackageError(f"Package is not a git clone: {name}")

    record = read_record(target) or {}
    spec, source = record.get("spec"), record.get("source") or name

    # A missing ``pinned`` key predates intent tracking. Those installs were
    # overwhelmingly auto-resolved, and reading them as pinned would keep the
    # long-standing "update always refuses" behaviour for every one of them.
    if record.get("pinned"):
        raise PackageError(
            f"{name} was installed at pinned version "
            f"{record.get('version') or record.get('ref')!r}. "
            f"To move it, run: kt install {f'@{name}' if spec else source}@<newversion>"
        )

    # Installs predating intent tracking record a ref but no spec. They were
    # cloned at that ref, so they sit on a detached HEAD where `git pull`
    # exits 0 and changes nothing. Re-resolve them by name instead.
    legacy = spec is None and record.get("ref") and marketplace.has_entry(name)
    if legacy or (spec and marketplace.is_spec(spec)):
        moved = _update_from_marketplace(name, record, report, deps)
        if not moved and not lacking(target):
            _require_answer(record.get("source_alias"))
            _renew(name, target, deps, report)
            return name
    # A detached HEAD cannot fast-forward. Git reports success and does
    # nothing, so refuse rather than claim an update that did not happen.
    elif not (target / ".git").exists() or git_backend.is_detached(target):
        if record.get("ref"):
            _require_answer(None)
        raise PackageError(
            f"{name} is checked out at a fixed commit, not a branch, so "
            f"`git pull` cannot advance it. Reinstall it instead: "
            f"kt install {source}"
        )
    else:
        logger.info("Updating package", package=name, path=str(target))
        try:
            _pull(target, name, report, deps)
        except PackageError:
            raise
        except RuntimeError as error:
            raise PackageError(str(error)) from error
    complete_package(name, deps=deps, report=report)
    _renew(name, target, deps, report)
    logger.info("Package updated", package=name)
    return name


def _renew(name: str, root: Path, deps: str, report: Report) -> None:
    """Bring the libraries of a package forward too; one that cannot is only told."""
    if deps == "never":
        return
    try:
        newer = renew_libraries(root)
    except PackageError as error:
        logger.warning("Libraries stay as they are", package=name, error=str(error))
        report.notes.append(
            f"No newer libraries for {name} could be fetched; those it has go on working."
        )
        return
    if newer:
        report.libraries += newer
        report.notes.append(f"Newer libraries for {name}: {', '.join(newer)}")


def _require_answer(alias: str | None) -> None:
    """Raise :class:`PackageError` when the source ``alias``, or any, was silent: what it
    offers now is not known."""
    for source, why in marketplace.unanswered_sources():
        if alias in (None, source.alias):
            host = urlsplit(source.url).hostname or source.alias
            raise PackageError(Refusal("unreached", host, said=why).plain())


def _update_from_marketplace(
    name: str, record: dict, report: Report, deps: str
) -> bool:
    """Put the version the marketplace offers in place; whether that is another one.

    Uses the recorded source alias so ``@myfork/pkg`` cannot silently
    re-resolve against the default source.
    """
    alias = record.get("source_alias")
    lookup = f"@{alias}/{name}" if alias else f"@{name}"
    try:
        entry, version = marketplace.resolve_sync(lookup, max_age=_LISTED_SECONDS)
    except marketplace.MarketplaceError as exc:
        raise PackageError(f"Could not resolve {lookup} for update: {exc}") from exc

    if version.tag and version.tag == record.get("version"):
        logger.info("Package already current", package=name, version=version.tag)
        return False

    logger.info(
        "Updating package from marketplace",
        package=name,
        from_version=record.get("version"),
        to_version=version.tag,
    )
    origin = {
        "spec": record.get("spec"),
        "source_alias": alias,
        "version": version.tag,
        "framework": version.framework or entry.framework,
    }
    url = marketplace.install_url(entry, version)
    _clone(url, name, version.commit or version.tag, origin, report, deps)
    return True


def _install_from_git(
    url: str,
    name_override: str | None,
    ref: str | None,
    intent: dict,
    report: Report,
    deps: str,
) -> str:
    """Clone a git repo into the packages directory.

    What is there already is brought to its newest version when it is a clone of the same
    address and no ``ref`` is asked for; otherwise the clone takes its place.
    """
    name = _checked_name(name_override or name_in(url))
    target = _packages_dir() / name
    if ref is None and _is_clone_of(target, url):
        logger.info("Updating package", package=name)
        _pull(target, name, report, deps)
        remove_link(name)
    else:
        logger.info("Cloning package", package=name, url=url, ref=ref or "default")
        _clone(url, name, ref, intent, report, deps)
    logger.info("Package installed", package=name, path=str(target))
    return name


def _is_clone_of(target: Path, url: str) -> bool:
    """Whether ``target`` is a clone of ``url`` that follows a branch."""
    if is_link(target) or not (target / ".git").exists():
        return False
    source = without_login(git_backend.origin(target))
    return source == without_login(url) and not git_backend.is_detached(target)


def _check_new(folder: Path, name: str, deps: str) -> None:
    """Look at a package before it is put in place; raises when it can never work here."""
    _validate_package(folder, name)
    if deps != "never":
        check_fitting(name, named_libraries(folder))


def _clone(
    url: str, name: str, ref: str | None, origin: dict, report: Report, deps: str
) -> None:
    """Clone ``url`` and put it in the place of package ``name`` once it is whole."""
    with staging(name) as new:
        copies.bring(url, new, ref)
        _check_new(new, name, deps)
        put(new, name, report, source=url, ref=ref, **origin)


def _pull(target: Path, name: str, report: Report, deps: str) -> None:
    """Fast-forward a clone, in a copy that then takes its place.

    A checkout that lies elsewhere and is only linked is the user's own: it is pulled
    where it is, and not while it has changes.
    """
    own = target.resolve().parent == _packages_dir().resolve()
    if not own or not (target / ".git").is_dir():
        if git_backend.is_dirty(target):
            raise PackageError(
                f"{name} has local modifications at {target}. `kt update` will not "
                "overwrite them. Commit or discard them first."
            )
        git_backend.pull_repo(target)
        _validate_package(target, name)
        return
    record = read_record(target) or {}
    origin = {key: record[key] for key in _ORIGIN if record.get(key)}
    source = record.get("source") or git_backend.origin(target)
    before = git_backend.head_commit(target)
    with staging(name) as new:
        shutil.copytree(target, new, symlinks=True, ignore=_COMPILED)
        for file, came in changed_files(target).items():
            if came == ADDED:
                (new / file).unlink(missing_ok=True)
        git_backend.restore(new)
        git_backend.pull_repo(new)
        if before and before == git_backend.head_commit(new):
            return
        _check_new(new, name, deps)
        put(new, name, report, source=source, **origin)


def _copy_in(
    folder: Path,
    name_override: str | None,
    report: Report,
    deps: str,
    source: str = "",
) -> str:
    """Install a copy of ``folder``; the one that is installed itself is used as it is."""
    name = _own_name(folder, name_override)
    target = _packages_dir() / name
    if target.is_dir() and not is_link(target) and target.samefile(folder):
        remove_link(name)
        _validate_package(target, name)
        logger.info("Package is in place", package=name, path=str(target))
        return name
    with staging(name) as new:
        shutil.copytree(folder, new, ignore=_COMPILED)
        _check_new(new, name, deps)
        put(new, name, report, source=source)
    logger.info("Package installed (copy)", package=name, source=str(folder))
    return name


def _link(folder: Path, name_override: str | None, report: Report, deps: str) -> str:
    """Install ``folder`` as a link to it."""
    name = _own_name(folder, name_override)
    target = _packages_dir() / name
    if target.is_dir() and not is_link(target) and target.samefile(folder):
        return _copy_in(folder, name_override, report, deps)
    _check_new(folder, name, deps)
    # A part of the installed folder is linked beside it.
    if target.resolve() not in folder.parents:
        take_out(name, report)
    write_link(name, folder)
    logger.info("Package linked (editable)", package=name, source=str(folder))
    return name


def _own_name(folder: Path, name_override: str | None) -> str:
    return _checked_name(
        name_override or _load_manifest(folder).get("name") or folder.name
    )


def uninstall_package(name: str, *, report: Report | None = None) -> bool:
    """Remove an installed package. The local project (empty name) is never removed.

    Files the user changed in it are kept elsewhere; ``report`` says where.
    """
    if is_local_project(name):
        raise PackageError(
            "The local project is not an installed package and cannot be uninstalled"
        )
    if not (name := installed_name(name)):
        return False
    unlinked = remove_link(name)
    removed = take_out(name, Report() if report is None else report) or unlinked
    if removed:
        logger.info("Package uninstalled", package=name)
    return removed

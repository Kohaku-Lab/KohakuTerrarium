"""Orchestrate first installation, updates, rollback, and reset.

Operations coordinate feed resolution, archive handling, structural validation,
and atomic active-pointer changes under a shared update lock. Public entry
points return :class:`UpdateResult` for consistent CLI, API, and splash output.
"""

import datetime as _dt
import shutil
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher._lock import LockBusy, UpdateLock
from kohakuterrarium.launcher.downloader import (
    DownloadError,
    extract_tarball,
    fetch_and_extract,
)
from kohakuterrarium.launcher.feeds import (
    FeedError,
    OtherPythonError,
    ReleaseTarget,
    newest_version,
    resolve_feed,
)
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.launcher.paths import (
    RELEASE_ARCHIVE_SUFFIXES,
    bundled_release_dir,
    lock_path,
    package_releases_dir,
    runtime_dir,
    version_dir,
    versions_dir,
)
from kohakuterrarium.launcher.pointer import left_version
from kohakuterrarium.launcher.runtimes import bring_python, is_whole_copy
from kohakuterrarium.launcher.tree_ops import (
    TreeOpError,
    clear_active_pointer,
    compile_release,
    highest_runnable,
    partial_dir_for,
    promote_partial,
    read_active_pointer,
    read_manifest,
    remove_partial,
    revert_active_pointer,
    runs_here,
    smoke_test_tree,
    sweep_stale_partials,
    write_active_pointer,
)
from kohakuterrarium.launcher.trouble import words
from kohakuterrarium.launcher.trouble.kinds import (
    OF_THE_COMPUTER,
    OF_THE_LIST,
    trouble_of,
)
from kohakuterrarium.launcher.versions import is_newer, version_key


@dataclass
class UpdateResult:
    """Describe the outcome and launch implications of an update operation.

    ``trouble`` is the sentence of ``trouble.words`` that tells a person of the ``error``.
    """

    ok: bool
    version: str | None = None
    build_id: str | None = None
    error: str | None = None
    restart_required: bool = False
    skipped_reason: str | None = None
    trouble: str = ""


def _failed(error: BaseException, text: str = "") -> UpdateResult:
    return UpdateResult(ok=False, error=text or str(error), trouble=trouble_of(error))


# Progress reporting must not change the outcome of an update operation.
ProgressCallback = Callable[[str, float, str], None]


def _noop_progress(phase: str, percent: float, message: str) -> None:
    return


def _iso_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _safe_progress(cb: ProgressCallback, phase: str, percent: float, msg: str) -> None:
    try:
        cb(phase, percent, msg)
    except Exception as e:  # pragma: no cover - callback isolation
        get_logger().debug("progress callback raised: %s", e)


# Where the bar stands when a release is unpacked, and while one is downloaded before.
UNPACKED = 95.0
DOWNLOAD_FROM = 5.0
DOWNLOADED = 60.0

MEGABYTE = 1_000_000

# How long a start waits for another one that unpacks the same package.
UNPACKED_WITHIN_SECONDS = 180.0


def _unpacking(
    version: str, cb: ProgressCallback, start: float
) -> Callable[[int, int], None]:
    """Moves the bar from ``start`` to ``UNPACKED`` as far as an archive is unpacked."""
    message = words.say(words.UNPACKING, version=version)
    shown = start - 1

    def unpacked(done: int, total: int) -> None:
        nonlocal shown
        percent = start + (UNPACKED - start) * done / max(total, 1)
        if percent - shown >= 1:
            shown = percent
            _safe_progress(cb, "extract", percent, message)

    return unpacked


def _downloading(version: str, cb: ProgressCallback) -> Callable[[int, int], None]:
    """Moves the bar from ``DOWNLOAD_FROM`` to ``DOWNLOADED``, megabyte by megabyte."""
    shown = -1

    def downloaded(done: int, total: int) -> None:
        nonlocal shown
        now = done // MEGABYTE
        if now == shown and done != total:
            return
        shown = now
        part = done / total if total else 0.5
        size = f"{now} / {total // MEGABYTE} MB" if total else f"{now} MB"
        message = words.say(words.DOWNLOADING, version=version, size=size)
        percent = DOWNLOAD_FROM + (DOWNLOADED - DOWNLOAD_FROM) * part
        _safe_progress(cb, "download", percent, message)

    return downloaded


def _unpack(tarball: Path, partial: Path, version: str, cb: ProgressCallback) -> None:
    """Unpack the release that came with the app; the bar moves with it."""
    unpacked = _unpacking(version, cb, 0.0)
    unpacked(0, 1)
    extract_tarball(tarball, partial, progress=unpacked)
    _safe_progress(cb, "smoke", UNPACKED, words.say(words.TRYING))


def _pick_bundled_tarball(root: Path | None = None) -> Path | None:
    """Return the newest-version release archive in ``root``, or in the shell's folder."""
    root = root or bundled_release_dir()
    if root is None:
        return None
    candidates = [
        p
        for p in sorted(root.glob("kohakuterrarium-*.tar.*"))
        if p.name.endswith(RELEASE_ARCHIVE_SUFFIXES)
    ]
    # Unparseable versions rank lowest; equal versions keep the name-sorted first.
    return max(
        candidates,
        key=lambda p: version_key(_bundled_version_from_filename(p)) or (),
        default=None,
    )


def bundled_version() -> str | None:
    """Return the version of the release archive shipped with the shell, if any."""
    tarball = _pick_bundled_tarball()
    return _bundled_version_from_filename(tarball) if tarball is not None else None


def _bundled_version_from_filename(tarball: Path) -> str:
    """Parse the release version from a bundled archive filename."""
    stem = tarball.name
    # Extensions are removed before splitting because platform tags contain dashes.
    for ext in RELEASE_ARCHIVE_SUFFIXES:
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    parts = stem.split("-")
    if len(parts) >= 2 and parts[0] == "kohakuterrarium":
        return parts[1]
    return "bundled"


def _install_from_bundled(progress: ProgressCallback) -> UpdateResult:
    """Validate and activate the bundled offline release archive."""
    log = get_logger()
    tarball = _pick_bundled_tarball()
    if tarball is None:
        return UpdateResult(
            ok=False, error="no bundled release tarball found in the briefcase shell"
        )
    version = _bundled_version_from_filename(tarball)
    partial = partial_dir_for(version)
    if partial.exists():
        shutil.rmtree(partial, ignore_errors=True)
    try:
        _unpack(tarball, partial, version, progress)
    except DownloadError as e:
        remove_partial(version)
        return _failed(e, f"bundled extract failed: {e}")
    try:
        smoke_test_tree(partial)
    except TreeOpError as e:
        remove_partial(version)
        return _failed(e, f"bundled smoke failed: {e}")
    try:
        final = promote_partial(version)
    except TreeOpError as e:
        remove_partial(version)
        return _failed(e)
    write_active_pointer(version, build_id="bundled")
    log.info("runner: bundled first_install promoted %s", final)
    _safe_progress(progress, "done", 100.0, words.say(words.INSTALLED, version=version))
    return UpdateResult(ok=True, version=version, build_id="bundled")


def _install_from_feed(
    cfg: _settings.AppSettings,
    progress: ProgressCallback,
    *,
    is_update: bool,
    ahead: bool = False,
    unasked: bool = False,
) -> UpdateResult:
    """Resolve and install a feed release unless an update is current.

    First installation always proceeds, and so does an update when the active release
    is for another Python, for which a pin that cannot be met is passed over. Otherwise
    an update returns a successful ``up-to-date`` result when the resolved version is
    already active, or is not newer than it unless the user pinned a version.
    ``ahead`` and ``unasked`` as :func:`run_update` takes them.
    """
    _safe_progress(progress, "resolve", 0.0, words.say(words.CHECKING))
    current = read_active_pointer()
    usable = current is not None and runs_here(version_dir(current.version))
    # What was newest some day answers no one who asks now.
    asked = is_update and usable
    try:
        try:
            target = resolve_feed(cfg, force_refresh=asked)
        except OtherPythonError:
            if usable or not cfg.pinned_version:
                raise
            other = replace(cfg, pinned_version=None)
            target = resolve_feed(other, force_refresh=asked)
    except OtherPythonError as e:
        return _failed(e)
    except FeedError as e:
        return _failed(e, f"feed resolution failed: {e}")

    if is_update and usable:
        stale = current.version == target.version or (
            not cfg.pinned_version
            and (
                not is_newer(target.version, current.version)
                or (unasked and target.version == left_version())
            )
        )
        if stale:
            _safe_progress(
                progress,
                "done",
                100.0,
                words.say(words.INSTALLED, version=current.version),
            )
            return UpdateResult(
                ok=True,
                version=target.version,
                skipped_reason="up-to-date",
            )

    return _download_smoke_swap(target, progress, ahead=ahead)


def _download_smoke_swap(
    target: ReleaseTarget, progress: ProgressCallback, *, ahead: bool = False
) -> UpdateResult:
    """Download, validate, promote, and activate a release target."""
    log = get_logger()
    partial = partial_dir_for(target.version)
    cache_dir = runtime_dir() / "downloads"
    cache_dir.mkdir(parents=True, exist_ok=True)
    tarball = cache_dir / Path(target.url).name

    try:
        fetch_and_extract(
            target.url,
            target.sha256,
            tarball,
            partial,
            progress=_downloading(target.version, progress),
            unpacking=_unpacking(target.version, progress, DOWNLOADED),
        )
    except DownloadError as e:
        remove_partial(target.version)
        if tarball.exists():
            try:
                tarball.unlink()
            except OSError:
                pass
        return _failed(e)

    _safe_progress(progress, "smoke", UNPACKED, words.say(words.TRYING))
    try:
        smoke_test_tree(partial)
    except TreeOpError as e:
        remove_partial(target.version)
        return _failed(e, f"smoke failed: {e}")

    try:
        final = promote_partial(target.version)
    except TreeOpError as e:
        remove_partial(target.version)
        return _failed(e)

    if ahead:
        compile_release(final)
    write_active_pointer(target.version, target.build_id)
    log.info("runner: promoted %s (build %s)", final, target.build_id)
    try:
        tarball.unlink()
    except OSError:
        pass
    _safe_progress(
        progress, "done", 100.0, words.say(words.INSTALLED, version=target.version)
    )
    return UpdateResult(
        ok=True,
        version=target.version,
        build_id=target.build_id,
        restart_required=True,
    )


def _first_install_locked(progress: ProgressCallback) -> UpdateResult:
    """Install the initial release while the caller holds the update lock."""
    cfg = _settings.load()
    sweep_stale_partials()
    broken = bundled_release_dir() is not None
    if broken:
        result = _install_from_bundled(progress)
        if result.ok:
            cfg.runtime.active_version = result.version
            cfg.runtime.active_build_id = result.build_id
            cfg.runtime.last_check_at = _iso_now()
            cfg.runtime.last_check_error = None
            _settings.save(cfg)
            return result
        if result.trouble in OF_THE_COMPUTER:
            return result
        get_logger().warning(
            "runner: bundled first_install failed (%s); falling through to feed",
            result.error,
        )
    result = _install_from_feed(cfg, progress, is_update=False)
    if broken and result.trouble in OF_THE_LIST:
        # an app without a release of its own to start: installing it again helps
        result.trouble = words.NO_RELEASE
    if result.ok:
        cfg.runtime.active_version = result.version
        cfg.runtime.active_build_id = result.build_id
        cfg.runtime.last_check_at = _iso_now()
        cfg.runtime.last_check_error = None
    else:
        cfg.runtime.last_check_at = _iso_now()
        cfg.runtime.last_check_error = result.error
    _settings.save(cfg)
    return result


def comes_unasked(version: str) -> bool:
    """Whether KT may move to ``version`` by itself: not to one the user went back from,
    nor past the one they pinned."""
    pinned = _settings.load().pinned_version
    return version == pinned if pinned else version != left_version()


def adopt_newer_bundle(
    progress: ProgressCallback | None = None, *, asked: bool = False
) -> UpdateResult:
    """Activate the bundled release when it is newer than the active one and
    :func:`comes_unasked`; one that the user ``asked`` for only yields to a pin.

    An active release for another Python gives way to the highest version this Python
    runs, bundled or installed.

    An installed shell carries a release; a runtime left by an earlier install
    must not hold the app on an older one.
    """
    progress = progress or _noop_progress
    tarball = _pick_bundled_tarball()
    active = read_active_pointer()
    if tarball is None or active is None:
        return UpdateResult(ok=True, skipped_reason="nothing-to-adopt")
    version = _bundled_version_from_filename(tarball)
    if not runs_here(version_dir(active.version)):
        active = highest_runnable()
        if active is not None and not is_newer(version, active.version):
            write_active_pointer(active.version, active.build_id)
    elif not comes_unasked(version) and (not asked or _settings.load().pinned_version):
        return UpdateResult(ok=True, skipped_reason="not-wanted")
    if active is not None and not is_newer(version, active.version):
        return UpdateResult(ok=True, skipped_reason="active-is-current")
    try:
        with UpdateLock(lock_path()):
            result = _install_from_bundled(progress)
            if result.ok:
                cfg = _settings.load()
                cfg.runtime.active_version = result.version
                cfg.runtime.active_build_id = result.build_id
                _settings.save(cfg)
            return result
    except LockBusy as e:
        return _failed(e, f"another update is in progress: {e}")
    except OSError as e:
        return _failed(e)


def package_release(
    package: PackageInstall,
    progress: ProgressCallback | None = None,
    *,
    fresh: bool = False,
) -> Path:
    """The release tree ``package`` runs: its own, or its archive unpacked once with a
    copy of its Python; of a KT that runs from such a copy, that one.

    ``fresh`` unpacks the archive again. Raises :class:`TreeOpError`.
    """
    if package.in_place:
        return package.release
    if package.copy is not None and not fresh:
        return package.copy
    tarball = _pick_bundled_tarball(package.packed)
    if tarball is None:
        raise TreeOpError(f"the package {package.package} brings no release")
    final = package_releases_dir() / _bundled_version_from_filename(tarball)
    if _is_ready(final) and not fresh:
        return final
    try:
        with UpdateLock(lock_path(), wait=UNPACKED_WITHIN_SECONDS):
            if fresh or not _is_ready(final):
                _unpack_package_release(
                    package, tarball, final, progress or _noop_progress
                )
    except (DownloadError, LockBusy, OSError) as e:
        raise TreeOpError(f"could not unpack the release: {e}") from e
    return final


def _is_ready(tree: Path) -> bool:
    return is_whole_copy(tree) and runs_here(tree)


def _unpack_package_release(
    package: PackageInstall, tarball: Path, final: Path, progress: ProgressCallback
) -> None:
    """Put ``tarball`` in place as ``final``, with the Python of ``package``. Versions
    before it stay until nothing runs from them (``keeping.py``)."""
    partial = final.with_name(f"{final.name}.partial")
    shutil.rmtree(partial, ignore_errors=True)
    _unpack(tarball, partial, final.name, progress)
    smoke_test_tree(partial)
    bring_python(package, partial)
    shutil.rmtree(final, ignore_errors=True)
    partial.replace(final)
    _safe_progress(
        progress, "done", 100.0, words.say(words.INSTALLED, version=final.name)
    )


def package_version(package: PackageInstall) -> str:
    """The version that the package manager has put here; empty when the package is gone."""
    if package.in_place:
        return str(read_manifest(package.release).get("version") or "")
    tarball = _pick_bundled_tarball(package.packed)
    return _bundled_version_from_filename(tarball) if tarball is not None else ""


def package_channel(cfg: _settings.AppSettings, tree: Path) -> _settings.AppSettings:
    """``cfg`` on the channel the package's release ``tree`` came from: the channel and
    pin of the settings belong to installs the launcher updates."""
    channel = read_manifest(tree).get("channel") or "stable"
    return replace(cfg, channel=channel, pinned_version=None)


def newer_than_package(
    package: PackageInstall, *, force_refresh: bool = False
) -> str | None:
    """The newest version of the package's channel when it is newer than the package.

    Raises :class:`FeedError` or :class:`TreeOpError`.
    """
    tree = package_release(package)
    cfg = package_channel(_settings.load(), tree)
    # a package brings the Python its release needs
    newest = newest_version(cfg, force_refresh=force_refresh)
    running = str(read_manifest(tree).get("version") or "")
    return newest if is_newer(newest, running) else None


def first_install(progress: ProgressCallback | None = None) -> UpdateResult:
    """Install and activate the initial release under the update lock.

    A bundled archive is preferred for offline startup; feed installation is
    used when no bundle exists or the bundled release fails validation.
    """
    progress = progress or _noop_progress
    try:
        with UpdateLock(lock_path()):
            return _first_install_locked(progress)
    except LockBusy as e:
        return _failed(e, f"another update is in progress: {e}")
    except OSError as e:
        return _failed(e)


def run_update(
    progress: ProgressCallback | None = None,
    *,
    ahead: bool = False,
    unasked: bool = False,
) -> UpdateResult:
    """Install a newer release from the active feed and persist the result.

    ``ahead`` is for a release that starts later, while the present one runs: it is
    compiled too. ``unasked`` is for one that KT starts by itself: it passes over the
    version the user went back from.
    """
    progress = progress or _noop_progress
    cfg = _settings.load()
    try:
        with UpdateLock(lock_path()):
            sweep_stale_partials()
            result = _install_from_feed(
                cfg, progress, is_update=True, ahead=ahead, unasked=unasked
            )
            cfg.runtime.last_check_at = _iso_now()
            if result.ok and result.skipped_reason is None:
                cfg.runtime.active_version = result.version
                cfg.runtime.active_build_id = result.build_id
                cfg.runtime.last_check_error = None
            elif not result.ok:
                cfg.runtime.last_check_error = result.error
            else:
                cfg.runtime.last_check_error = None
            _settings.save(cfg)
            return result
    except LockBusy as e:
        return _failed(e, f"another update is in progress: {e}")
    except OSError as e:
        return _failed(e)


def maybe_update(progress: ProgressCallback | None = None) -> UpdateResult:
    """Apply the configured launch-time update policy."""
    cfg = _settings.load()
    if cfg.update.mode == "manual":
        return UpdateResult(ok=True, skipped_reason="manual")
    if cfg.update.mode == "notify-on-launch":
        return UpdateResult(ok=True, skipped_reason="notify-only")
    return run_update(progress, unasked=True)


def rollback() -> UpdateResult:
    """Activate the most recent non-active release and require a restart; the one left
    does not come back unasked."""
    try:
        with UpdateLock(lock_path()):
            try:
                prev = revert_active_pointer()
            except TreeOpError as e:
                return _failed(e)
            cfg = _settings.load()
            cfg.runtime.active_version = prev.version
            cfg.runtime.active_build_id = prev.build_id
            cfg.runtime.last_check_at = _iso_now()
            _settings.save(cfg)
            return UpdateResult(
                ok=True,
                version=prev.version,
                build_id=prev.build_id,
                restart_required=True,
            )
    except LockBusy as e:
        return _failed(e, f"another update is in progress: {e}")
    except OSError as e:
        return _failed(e)


def reset(progress: ProgressCallback | None = None) -> UpdateResult:
    """Remove all managed releases and perform a locked initial install."""
    progress = progress or _noop_progress
    try:
        with UpdateLock(lock_path()):
            clear_active_pointer()
            root = versions_dir()
            if root.exists():
                shutil.rmtree(root, ignore_errors=True)
            return _first_install_locked(progress)
    except LockBusy as e:
        return _failed(e, f"another update is in progress: {e}")
    except OSError as e:
        return _failed(e)


def probe_only() -> UpdateResult:
    """Resolve the latest feed target without downloading or activating it."""
    if (package := package_install()) is not None:
        return _probe_package(package)
    cfg = _settings.load()
    try:
        target = resolve_feed(cfg, force_refresh=True)
    except FeedError as e:
        return _failed(e)
    current = read_active_pointer()
    skipped = "up-to-date" if current and current.version == target.version else None
    return UpdateResult(
        ok=True,
        version=target.version,
        build_id=target.build_id,
        skipped_reason=skipped,
    )


def _probe_package(package: PackageInstall) -> UpdateResult:
    try:
        newer = newer_than_package(package, force_refresh=True)
        running = str(read_manifest(package_release(package)).get("version") or "")
    except (FeedError, TreeOpError) as e:
        return _failed(e)
    return UpdateResult(
        ok=True,
        version=newer or running,
        skipped_reason=None if newer else "up-to-date",
    )


__all__ = [
    "UpdateResult",
    "ProgressCallback",
    "newer_than_package",
    "comes_unasked",
    "package_channel",
    "package_release",
    "package_version",
    "first_install",
    "run_update",
    "maybe_update",
    "rollback",
    "reset",
    "probe_only",
]

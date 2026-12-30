"""Git clone / pull backend abstraction.

Two implementations, picked at call time:

    1. **Native ``git`` binary** — fast, full feature set, the default
       when ``git`` is discoverable on ``$PATH``.  Used on desktop /
       CI / Linux server installs.

    2. **Pure-Python ``dulwich``** — pulled in as a hard dep so it's
       always available on Chaquopy Android (no system ``git``
       binary ships in the APK and one can't be shelled out to).
       Slower than native ``git`` for large repos but covers the
       creature / terrarium / plugin package sizes ``kt install``
       deals with (a few MB at most).

The public API is just two functions:

    ``clone_repo(url, target)``
    ``pull_repo(target)``

Both raise :class:`RuntimeError` on any failure.  Callers can rely on
the abstraction to handle backend selection — they don't need to know
which one ran.
"""

import io
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from kohakuterrarium.launcher import settings
from kohakuterrarium.launcher.outside.told import (
    PROXY,
    UNREACHED,
    UNTRUSTED,
    says_status,
    way_of,
    why,
)
from kohakuterrarium.packages.manifest import _force_rmtree
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.outside.refused import refusal_by
from kohakuterrarium.utils.refusal import Refusal
from kohakuterrarium.utils.secrets import hide_logins

program_environment = deferred(
    "kohakuterrarium.launcher.outside.programs:program_environment"
)
known_proxy = deferred("kohakuterrarium.launcher.outside.proxies:known_proxy")
named_file = deferred("kohakuterrarium.launcher.outside.trust:named_file")
lead_dulwich = deferred("kohakuterrarium.utils.outside.dulwich_way:lead_dulwich")
run_outside = deferred("kohakuterrarium.utils.outside.running:run_outside")
way_to = deferred("kohakuterrarium.utils.outside.running:way_to")

logger = get_logger(__name__)


def _has_native_git() -> bool:
    """True iff the system ``git`` binary is on ``$PATH`` and callable.

    We probe once and cache.  Cache invalidates on a process restart;
    a long-running daemon that gets ``git`` installed mid-session
    would still pick up the new binary on next restart, which is fine
    for an install path.
    """
    global _NATIVE_GIT_CACHE
    if _NATIVE_GIT_CACHE is not None:
        return _NATIVE_GIT_CACHE
    found = shutil.which("git") is not None
    _NATIVE_GIT_CACHE = found
    if not found:
        logger.info("Native git not found on PATH; using dulwich pure-Python backend")
    return found


_NATIVE_GIT_CACHE: bool | None = None


def clone_repo(
    url: str,
    target: Path,
    ref: str | None = None,
    slow: Callable[[], bool] | None = None,
) -> None:
    """Clone ``url`` into ``target`` directory, optionally at ``ref``.

    ``ref`` may be a branch name, tag name, or commit SHA.  When
    omitted, clones the default branch at HEAD (existing behaviour).

    Selects the native git binary when available, otherwise falls
    back to dulwich.  Both code paths raise :class:`RuntimeError` on
    failure with a one-line diagnostic message.  ``slow`` is asked
    beside a git that takes long; when true, git is ended.
    """
    if _has_native_git():
        _clone_native(url, target, ref, slow)
    else:
        _clone_dulwich(url, target, ref)


def is_dirty(target: Path) -> bool:
    """Report whether tracked files of the working tree have uncommitted changes.

    Files git does not know, such as KT's own install record, are none: a pull
    leaves them alone.

    Studio's editors write into installed package directories, so this is the
    common reason a pull would fail; asking first turns git's message into an
    actionable one.
    """
    if _has_native_git():
        try:
            out = subprocess.run(
                ["git", "-C", str(target), "status", "--porcelain", "-uno"],
                check=True,
                capture_output=True,
            )
            return bool(out.stdout.strip())
        except subprocess.CalledProcessError:
            return False
    porcelain = _import_dulwich()
    try:
        status = porcelain.status(str(target))
    except Exception:
        return False
    staged = status.staged or {}
    return bool(
        any(staged.get(k) for k in ("add", "delete", "modify")) or status.unstaged
    )


def changed_files(target: Path) -> dict[str, bool]:
    """The files that differ from the commit a checkout is at, and whether git has them.

    Empty when that cannot be told.
    """
    if _has_native_git():
        proc = subprocess.run(
            [
                *("git", "-C", str(target), "status", "--porcelain", "-z"),
                *("--no-renames", "-uall"),
            ],
            capture_output=True,
        )
        lines = proc.stdout.decode(errors="replace").split("\0")
        return {line[3:]: line[:2] != "??" for line in lines if line}
    try:
        status = _import_dulwich().status(str(target), untracked_files="all")
    except Exception:
        return {}
    staged = [name for names in (status.staged or {}).values() for name in names]
    found = {os.fsdecode(name): True for name in (*staged, *(status.unstaged or ()))}
    return {**{os.fsdecode(name): False for name in status.untracked or ()}, **found}


def restore(target: Path) -> None:
    """Undo every change in the files of a checkout; files git does not have stay."""
    if _has_native_git():
        try:
            _git("-C", str(target), "reset", "--hard")
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"Git reset failed: {_why(exc)}") from exc
        return
    _import_dulwich().reset(str(target), "hard")


def is_detached(target: Path) -> bool:
    """Report whether HEAD points at a commit rather than a branch.

    ``git clone -b <tag>`` leaves every pinned install detached, and
    ``git pull --ff-only`` there exits 0 without advancing anything.
    """
    if _has_native_git():
        proc = subprocess.run(
            ["git", "-C", str(target), "symbolic-ref", "-q", "HEAD"],
            capture_output=True,
        )
        # 0 = on a branch, 1 = detached, anything else = cannot tell.
        return proc.returncode == 1
    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            return repo.refs.follow(b"HEAD")[0][-1] == b"HEAD"
        finally:
            repo.close()
    except Exception:
        return False


def head_commit(target: Path) -> str:
    """The commit a checkout is at; empty when it cannot be told."""
    if _has_native_git():
        proc = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--verify", "-q", "HEAD"],
            capture_output=True,
        )
        return proc.stdout.decode().strip() if proc.returncode == 0 else ""
    return (_head_sha_dulwich(target) or b"").decode()


def upstream_commit(target: Path) -> str:
    """The newest commit of the branch a checkout follows, asked of where it came from.

    Empty without an answer. Nobody is asked for a login, in no terminal and no window.
    """
    if _has_native_git():
        return _upstream_native(target)
    try:
        found = _import_dulwich().ls_remote(_origin_dulwich(target))
        refs = getattr(found, "refs", found)
        return (refs.get(_branch_dulwich(target)) or b"").decode()
    except Exception:
        return ""


def contains(target: Path, commit: str) -> bool:
    """Whether a checkout is at ``commit``, or beyond it."""
    if _has_native_git():
        asked = ("merge-base", "--is-ancestor", commit, "HEAD")
        return _said("-C", str(target), *asked) is not None
    return _is_ancestor_dulwich(target, commit.encode())


def origin(target: Path) -> str:
    """The address a checkout was cloned from; empty when it cannot be read."""
    return _origin(target) if _has_native_git() else _origin_dulwich(target)


def pull_repo(target: Path) -> None:
    """Pull (fast-forward only) the existing clone at ``target``.

    Same backend-selection rule as :func:`clone_repo`.
    """
    if _has_native_git():
        _pull_native(target)
    else:
        _pull_dulwich(target)


def _why(error: Exception) -> str:
    """What went wrong, in git's own words, without the login of an address."""
    said = getattr(error, "stderr", None)
    return hide_logins(said.decode(errors="replace").strip() if said else str(error))


# ─── native git binary ────────────────────────────────────────────


def _clone_native(
    url: str,
    target: Path,
    ref: str | None = None,
    slow: Callable[[], bool] | None = None,
) -> None:
    if ref:
        # ``git clone -b <ref>`` accepts branches AND tags directly —
        # the common path for marketplace-pinned installs.  SHAs are
        # NOT accepted by ``-b`` (git refuses); fall through to a
        # second-attempt plain clone + ``git checkout <ref>`` for
        # those.
        try:
            shallow = ("clone", "--depth", "1", "-b", ref)
            _git(*shallow, url, str(target), url=url, slow=slow, new=target)
            return
        except subprocess.CalledProcessError as exc:
            if _names_no_way(exc):
                raise _failed("Git clone failed", exc, url) from exc
    # Plain clone (no ref pin, or ref was rejected by ``-b``).
    try:
        _git("clone", url, str(target), url=url, slow=slow, new=target)
    except subprocess.CalledProcessError as exc:
        raise _failed("Git clone failed", exc, url) from exc
    if ref:
        try:
            _git("-C", str(target), "checkout", ref)
        except subprocess.CalledProcessError as exc:
            # Tear down the partial checkout so a later
            # ``install_package(..., ref=...)`` doesn't see
            # ``target.exists()`` and silently fall through to a
            # pull-in-place (which would skip the requested ref
            # entirely).  Mirrors the same cleanup in the
            # ``-b <ref>`` retry above.
            _drop(target)
            raise RuntimeError(
                f"Git checkout {ref!r} failed after clone: {_why(exc)}"
            ) from exc


def _pull_native(target: Path) -> None:
    try:
        _git("-C", str(target), "pull", "--ff-only", url=_origin(target))
    except subprocess.CalledProcessError as exc:
        raise _failed("Git pull failed", exc, _origin(target)) from exc


_ANSWER_SECONDS = 10


def _said(*args: str, env: dict[str, str] | None = None) -> str | None:
    """What git answers without a word to anybody; None when it fails or takes too long."""
    # Into a file: what git started may hold a pipe open after git was ended.
    with tempfile.TemporaryFile() as answer:
        try:
            subprocess.run(
                ["git", *args],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=answer,
                stderr=subprocess.DEVNULL,
                env=env,
                timeout=_ANSWER_SECONDS,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return None
        answer.seek(0)
        return answer.read().decode(errors="replace").strip()


def _upstream_native(target: Path) -> str:
    here = ("-C", str(target))
    branch = _said(*here, "symbolic-ref", "-q", "HEAD")
    if not branch:
        return ""
    follows = f"branch.{branch.removeprefix('refs/heads/')}"
    remote = _said(*here, "config", "--get", f"{follows}.remote") or "origin"
    ref = _said(*here, "config", "--get", f"{follows}.merge") or branch
    env = {
        **_environment(_origin(target)),
        "GIT_ASKPASS": "",
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
    }
    if "GIT_SSH_COMMAND" not in env and not _said(
        *here, "config", "--get", "core.sshCommand"
    ):
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"
    own = next((by for _, by in _own_ways(_origin(target))), ())
    asked = (*own, *here, "ls-remote", remote, ref)
    answer = _said(*_named_certificates(), *asked, env=env)
    if answer is None and os.name == "nt" and not named_file():
        answer = _said(*_BY_WINDOWS, *asked, env=env)
    return answer.split()[0] if answer else ""


def _environment(url: str) -> dict[str, str]:
    """The environment for git on its way to ``url``; none goes out without one."""
    if not url.startswith(("https://", "http://")):
        return dict(os.environ)
    return program_environment(url, hurried=True)


def _git(
    *args: str,
    url: str = "",
    slow: Callable[[], bool] | None = None,
    new: Path | None = None,
) -> None:
    """Run git with English messages; it asks for a login only under :func:`asking`.

    ``url`` is the address it goes to, if any. One that the user gave in its place is
    tried first; the repository keeps the first one. ``new`` is the folder that git is
    to make: each try that fails leaves none.
    """
    for way, by in _own_ways(url):
        try:
            return _git_to(way, slow, new, *by, *args)
        except subprocess.CalledProcessError as exc:
            if not _names_no_way(exc):
                raise
    _git_to(url, slow, new, *args)


def _own_ways(url: str) -> list[tuple[str, tuple[str, str]]]:
    """The addresses that the user gave in place of ``url``, and what tells git so."""
    pairs = settings.sources().own.items() if url else ()
    return [
        (instead + url.removeprefix(start), ("-c", f"url.{instead}.insteadOf={start}"))
        for start, instead in pairs
        if url.startswith(start)
    ]


def _git_to(
    url: str, slow: Callable[[], bool] | None, new: Path | None, *args: str
) -> None:
    env = {**_environment(url), "LANGUAGE": "en"}
    quiet: dict[str, Any] = {}
    if not _MAY_ASK.get():
        env.setdefault("GIT_TERMINAL_PROMPT", "0")
        # Without the terminal of the server ssh has nowhere to ask either.
        quiet = {"stdin": subprocess.DEVNULL, "start_new_session": os.name != "nt"}
    given = {"env": env, **quiet}
    try:
        _run(["git", *_named_certificates(), *args], url, given, slow, new)
    except subprocess.CalledProcessError as exc:
        said = (exc.stderr or b"").decode(errors="replace")
        if os.name != "nt" or named_file() or why(said, url).kind != UNTRUSTED:
            raise
        _run(["git", *_BY_WINDOWS, *args], url, given, slow, new)


# The certificates that came with git may lack what those of Windows know. Like the
# library that git brings, it does not ask whether a certificate was withdrawn.
_BY_WINDOWS = (
    *("-c", "http.sslBackend=schannel"),
    *("-c", "http.schannelCheckRevoke=false"),
)


def _named_certificates() -> tuple[str, ...]:
    """The library of git on Windows that reads the file of ``SSL_CERT_FILE``."""
    use = os.name == "nt" and named_file()
    return ("-c", "http.sslBackend=openssl") if use else ()


def _run(
    command: list[str],
    url: str,
    given: dict[str, Any],
    slow: Callable[[], bool] | None,
    new: Path | None,
) -> None:
    # What was there before git is not of this try.
    of_git = new if new is not None and not new.exists() else None
    try:
        if url.startswith(("https://", "http://")):
            run_outside(command, url, _goes_elsewhere, slow=slow, **given)
        else:
            subprocess.run(command, check=True, capture_output=True, **given)
    except subprocess.CalledProcessError:
        if of_git is not None:
            _drop(of_git)
        raise


def _drop(target: Path) -> None:
    """Remove what a clone left; git on Windows removes nothing when it is ended."""
    try:
        if target.exists():
            _force_rmtree(target)
    except OSError as error:
        logger.warning(
            "A folder is left over from a clone", path=str(target), error=str(error)
        )


def _goes_elsewhere() -> bool:
    """Whether the settings of git name a proxy, or another address for this one."""
    return bool(_said("config", "--get-regexp", r"^(http\..*proxy|url\..*insteadof)$"))


_MAY_ASK: ContextVar[bool] = ContextVar("git_may_ask", default=False)


@contextmanager
def asking() -> Iterator[None]:
    """Let git ask whoever sits at this terminal for a name and a password."""
    token = _MAY_ASK.set(True)
    try:
        yield
    finally:
        _MAY_ASK.reset(token)


def _origin(target: Path) -> str:
    found = subprocess.run(
        ["git", "-C", str(target), "config", "--get", "remote.origin.url"],
        capture_output=True,
    )
    return (found.stdout or b"").decode(errors="replace").strip()


# ─── what a server refused ─────────────────────────────────────────

_NO_REPOSITORY = (
    "could not read username",
    "could not read password",
    "terminal prompts disabled",
    "authentication failed",
    "permission denied",
    "host key verification failed",
    "returned error: 401",
    "returned error: 403",
    "returned error: 404",
    "httpunauthorized",
    "notgitrepository",
    "no valid credentials",
)
# What git asks a server first.
_ASKED = "/info/refs?service=git-upload-pack"
_NOT_FOUND = re.compile(r"\brepository\b.* not found")
# What git says with curl 7.81 when anything failed after the sign-in to a proxy.
_EMPTY = "empty reply from server"
_NOT_REACHED = (
    "could not resolve host",
    "failed to connect",
    "couldn't connect",
    "connection refused",
    "connection timed out",
    "connection reset",
    _EMPTY,
    "network is unreachable",
    "operation timed out",
    "less than 1 bytes/sec",
    "connection to",
    "certificate problem",
    "connect tunnel failed",
    "max retries exceeded",
    "getaddrinfo failed",
)
# Of ``https://name@host/…`` and of ``name@host:…``; a folder has none.
_HOST = re.compile(r"(?:[a-z+]+://(?:[^@/]+@)?|[^@/:]+@)(?P<host>[^/:]+)")


def _names_no_way(exc: Exception) -> bool:
    said = _why(exc).lower()
    return any(mark in said for mark in _NOT_REACHED)


def _failed(what: str, exc: Exception, url: str) -> RuntimeError:
    """The error of a clone or a pull, with what the server of ``url`` refused first."""
    told = _why(exc) or type(exc).__name__
    said = f"{type(exc).__name__} {told}".lower()
    from_git = getattr(exc, "stderr", None)
    way = way_of(exc) or why(told if from_git else exc, url, known_proxy(url) or "")
    host = _HOST.match(hide_logins(url))
    if not host:
        return RuntimeError(f"{what}: {told}")
    service = host["host"]
    # Git does not tell what stood in the way; with a 403 a page came in its place.
    untold = _EMPTY in said or says_status(said, 403)
    if untold and url.startswith("http") and not _goes_elsewhere():
        way = way_to(f"{url.rstrip('/')}{_ASKED}") or way
    if way.kind not in (UNREACHED, PROXY):
        return RuntimeError(refusal_by(way).plain())
    if _NOT_FOUND.search(said) or any(mark in said for mark in _NO_REPOSITORY):
        refusal = Refusal("repository", service)
    elif any(mark in said for mark in _NOT_REACHED):
        return RuntimeError(refusal_by(way, "" if way.proxy else service).plain())
    else:
        return RuntimeError(f"{what}: {told}")
    return RuntimeError(f"{refusal.plain()}\n{what}: {told}")


# ─── pure-Python dulwich ──────────────────────────────────────────
#
# Dulwich is imported lazily so that:
#   * the module loads on systems where dulwich isn't installed yet
#     (only fails when actually invoked without native git);
#   * import cost is paid once per process, on first call.


def _import_dulwich():
    try:
        from dulwich import porcelain  # noqa: PLC0415  — lazy by design

        lead_dulwich()
        return porcelain
    except ImportError as exc:
        raise RuntimeError(
            "No git available — install ``git`` on PATH or "
            "``pip install dulwich`` (dulwich is a hard dep so this "
            "should never trigger in production builds)."
        ) from exc


def _clone_dulwich(url: str, target: Path, ref: str | None = None) -> None:
    porcelain = _import_dulwich()
    if target.exists() and any(target.iterdir()):
        raise RuntimeError(
            f"Git clone failed (dulwich): destination path '{target}' already exists "
            "and is not an empty directory."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    if not ref:
        try:
            # ``porcelain.clone`` returns a live ``Repo`` whose open
            # file handles into ``.git`` block ``shutil.rmtree`` /
            # ``os.replace`` on Windows.  Always close before we hand
            # control back — the caller may need to move the dir
            # (transactional install does ``os.replace`` shortly after).
            _close_returned_repo(
                porcelain.clone(url, str(target), depth=1, errstream=io.BytesIO())
            )
            return
        except Exception as exc:
            raise _failed("Git clone failed (dulwich)", exc, url) from exc

    # ``ref`` set — try branch, then tag.  Dulwich's ``porcelain.clone``
    # accepts ``branch=`` for both heads and tags (when given as a
    # full ``refs/...`` path), so we try the common cases in order.
    last_exc: Exception | None = None
    for ref_path in (ref.encode(), b"refs/tags/" + ref.encode()):
        _drop(target)
        try:
            _close_returned_repo(
                porcelain.clone(
                    url, str(target), depth=1, branch=ref_path, errstream=io.BytesIO()
                )
            )
            return
        except Exception as exc:
            if _names_no_way(exc):
                raise _failed("Git clone failed (dulwich)", exc, url) from exc
            last_exc = exc
            continue

    # Last-ditch: full (no-depth) clone + post-clone reset.  Covers
    # the SHA case which dulwich's ``branch=`` doesn't accept.
    _drop(target)
    try:
        _close_returned_repo(porcelain.clone(url, str(target), errstream=io.BytesIO()))
    except Exception as exc:
        _drop(target)
        what = f"Git clone failed (dulwich): could not resolve ref {ref!r}"
        raise _failed(what, last_exc or exc, url) from exc

    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            sha: bytes | None = None
            # Try the same prefix order as the clone retries, then raw SHA.
            for prefix in (
                b"refs/tags/",
                b"refs/heads/",
                b"refs/remotes/origin/",
                b"",
            ):
                try:
                    sha = repo.refs[prefix + ref.encode()]
                    break
                except KeyError:
                    continue
            if sha is None:
                # Raw SHA — look up directly in the object store.
                try:
                    obj = repo[ref.encode()]  # noqa: F841 — KeyError trigger
                    sha = obj.id
                except KeyError:
                    raise RuntimeError(
                        f"Git checkout {ref!r} failed (dulwich): ref not found"
                    )
            porcelain.reset(repo, "hard", sha)
        finally:
            # Release dulwich's open file handles BEFORE any cleanup
            # path runs (same Windows-handle hazard as above).
            repo.close()
    except RuntimeError:
        _drop(target)
        raise
    except Exception as exc:
        _drop(target)
        raise RuntimeError(
            f"Git checkout {ref!r} failed (dulwich): {_why(exc)}"
        ) from exc


def _close_returned_repo(maybe_repo) -> None:
    """Best-effort close of a ``Repo`` returned by dulwich porcelain.

    On Windows, leaving the cloned ``Repo`` open prevents subsequent
    ``shutil.rmtree`` / ``os.replace`` operations against the same
    target dir.  The transactional install path needs both, so every
    clone-success path explicitly closes here.
    """
    if maybe_repo is None:
        return
    close = getattr(maybe_repo, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            # Closing is best-effort — don't mask a successful clone.
            pass


def _pull_dulwich(target: Path) -> None:
    porcelain = _import_dulwich()
    if not (target / ".git").exists():
        raise RuntimeError(f"Not a git clone: {target}")
    before = _head_sha_dulwich(target)
    try:
        porcelain.pull(str(target), errstream=io.BytesIO())
    except Exception as exc:
        url = _origin_dulwich(target)
        raise _failed("Git pull failed (dulwich)", exc, url) from exc
    # ``porcelain.pull`` can merge; the native backend refuses to. Keep both
    # backends on one contract rather than diverging on Android.
    if before is not None and not _is_ancestor_dulwich(target, before):
        raise RuntimeError(
            "Git pull failed (dulwich): history diverged and a fast-forward "
            "is not possible; reinstall the package instead."
        )


def _origin_dulwich(target: Path) -> str:
    """The address a clone came from; empty when it cannot be read."""
    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            return repo.get_config().get((b"remote", b"origin"), b"url").decode()
        finally:
            repo.close()
    except Exception:
        return ""


def _branch_dulwich(target: Path) -> bytes:
    """The ref a checkout is on; empty when it cannot be read."""
    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            return repo.refs.follow(b"HEAD")[0][-1]
        finally:
            repo.close()
    except Exception:
        return b""


def _head_sha_dulwich(target: Path) -> bytes | None:
    """Return the current HEAD sha, or None when it cannot be read."""
    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            return repo.head()
        finally:
            repo.close()
    except Exception:
        return None


def _is_ancestor_dulwich(target: Path, sha: bytes) -> bool:
    """Report whether ``sha`` is reachable from the current HEAD."""
    try:
        from dulwich.repo import Repo  # noqa: PLC0415

        repo = Repo(str(target))
        try:
            walker = repo.get_walker(include=[repo.head()])
            return any(entry.commit.id == sha for entry in walker)
        finally:
            repo.close()
    except Exception:
        return True


def _reset_backend_cache_for_tests() -> None:
    """Force re-probe of the native git binary on the next call."""
    global _NATIVE_GIT_CACHE
    _NATIVE_GIT_CACHE = None

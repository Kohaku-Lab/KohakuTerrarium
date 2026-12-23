"""The cloudflared program on this computer: found, or downloaded after asking."""

import hashlib
import os
import shutil
import tarfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from kohakuterrarium.launcher.downloader import DownloadError, download_to
from kohakuterrarium.serving.tunnel.cloudflared.release import (
    RELEASE,
    ReleaseFile,
    file_for_this_computer,
)

_CHUNK = 1024 * 1024


class ProgramError(Exception):
    """The program could not be made ready; ``reason`` is a short code."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(detail or reason)
        self.reason = reason


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def installed_program() -> str | None:
    """A cloudflared on the PATH; never one in the current folder, as Windows would."""
    folders = os.environ.get("PATH", "").split(os.pathsep)
    found = (
        shutil.which(os.path.join(folder, "cloudflared"))
        for folder in folders
        if os.path.isabs(folder)
    )
    return next((path for path in found if path), None)


class CloudflaredProgram:
    """KT's own checked copy in ``folder``, or one the user installed."""

    def __init__(self, folder: Path, file: ReleaseFile | None = None) -> None:
        self._file = file or file_for_this_computer()
        suffix = ".exe" if os.name == "nt" else ""
        self._folder = folder
        self._own = folder / f"cloudflared-{RELEASE}{suffix}"

    @property
    def available(self) -> bool:
        """Whether there is a program for this computer at all."""
        return self._file is not None or self.present

    @property
    def present(self) -> bool:
        return self._own.is_file() or installed_program() is not None

    @property
    def size(self) -> int:
        """Bytes to download."""
        return self._file.size if self._file else 0

    def path(self) -> Path:
        """The program to start. KT's own copy is checked again each time."""
        if self._own.is_file() and self._file is not None:
            wanted = self._file.program_sha256 or self._file.sha256
            if _sha256(self._own) != wanted:
                self._own.unlink()
                raise ProgramError("fingerprint_wrong")
            return self._own
        found = installed_program()
        if found is None:
            raise ProgramError("program_missing")
        return Path(found)

    def download(self, progress: Callable[[int, int], None]) -> None:
        """Get the release file, check its fingerprint, and keep the program."""
        if self._file is None:
            raise ProgramError("not_supported")
        fetched = self._folder / self._file.name
        try:
            download_to(self._file.url, fetched, self._file.sha256, progress=progress)
            ready = self._unpacked(fetched) if self._file.program_sha256 else fetched
            ready.chmod(0o755)
            os.replace(ready, self._own)
        except DownloadError as exc:
            wrong = "sha256 mismatch" in str(exc)
            reason = "fingerprint_wrong" if wrong else "download_failed"
            raise ProgramError(reason, str(exc)) from exc
        except (OSError, tarfile.TarError) as exc:
            raise ProgramError("download_failed", str(exc)) from exc
        finally:
            fetched.unlink(missing_ok=True)
        self._drop_older()

    def _unpacked(self, archive: Path) -> Path:
        """The program from the archive, copied as plain bytes and checked."""
        target = archive.with_suffix(".unpacked")
        with tarfile.open(archive, "r:gz") as tar:
            member = next(
                (m for m in tar if m.name == "cloudflared" and m.isreg()), None
            )
            source = tar.extractfile(member) if member else None
            if source is None:
                raise ProgramError("fingerprint_wrong")
            with target.open("wb") as stream:
                shutil.copyfileobj(source, stream, _CHUNK)
        if _sha256(target) != self._file.program_sha256:
            target.unlink()
            raise ProgramError("fingerprint_wrong")
        return target

    def _drop_older(self) -> None:
        for path in self._folder.glob("cloudflared-*"):
            if path != self._own:
                with suppress(OSError):  # An older one may still run.
                    path.unlink()


__all__ = ["CloudflaredProgram", "ProgramError"]

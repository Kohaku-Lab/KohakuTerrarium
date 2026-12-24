"""The files a user hands to a page from their own device."""

from pathlib import Path
from tempfile import TemporaryDirectory

from kohakuterrarium.browser.downloads import safe_filename
from kohakuterrarium.browser.errors import BrowserError


class HandedFiles:
    """Puts files together that arrive in pieces, one choice of the user after another.

    A page reads a file only when it sends it, so all stay until :meth:`forget`.
    """

    def __init__(self) -> None:
        self._folder: TemporaryDirectory | None = None
        self._choices = 0
        self._paths: list[Path] = []

    def take(self, number: int, at: int, name: str, data: bytes) -> None:
        """Add ``data`` to file ``number`` of the choice, whose first ``at`` bytes are here."""
        if number == at == 0:
            self._choices += 1
            self._paths = []
        try:
            if at == 0 and number == len(self._paths):
                self._paths.append(self._place(number, name))
            elif number != len(self._paths) - 1 or at != self._paths[-1].stat().st_size:
                raise BrowserError("a file did not arrive whole; choose it again")
            with open(self._paths[-1], "ab") as file:
                file.write(data)
        except OSError as exc:
            why = exc.strerror or type(exc).__name__
            raise BrowserError(f"a file could not be kept: {why}") from exc

    def _place(self, number: int, name: str) -> Path:
        if self._folder is None:
            self._folder = TemporaryDirectory(
                prefix="kt-handed-", ignore_cleanup_errors=True
            )
        # a folder for each, as two files may have the same name
        folder = Path(self._folder.name, str(self._choices), str(number))
        folder.mkdir(parents=True)
        return folder / safe_filename(name)

    def chosen(self, sizes: list[int]) -> list[str]:
        """The paths of the choice, whose files have ``sizes`` in bytes."""
        if sizes != [path.stat().st_size for path in self._paths]:
            raise BrowserError("a file did not arrive whole; choose it again")
        return [str(path) for path in self._paths]

    def forget(self) -> None:
        folder, self._folder, self._paths = self._folder, None, []
        if folder is not None:
            folder.cleanup()

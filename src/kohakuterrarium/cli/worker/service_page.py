"""Who can open the page of an installed systemd service, and what a new install keeps."""

from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.cli.serve.config_layers import page_host_in_files
from kohakuterrarium.cli.words import say
from kohakuterrarium.utils.network.host_api import is_loopback

EVERY_NETWORK = "0.0.0.0"
_HOST = "KT_HTTP_HOST"


def _text(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _name_in(line: str) -> str:
    """The variable that a line of a settings file sets; empty for a comment."""
    name, given, _value = line.strip().partition("=")
    return name if given and not name.startswith(("#", ";")) else ""


def _settings(file: Path) -> dict[str, str]:
    lines = _text(file).splitlines()
    return {
        name: line.partition("=")[2].strip().strip("\"'")
        for line in lines
        if (name := _name_in(line))
    }


def with_kept_lines(file: Path, new: dict[str, str]) -> str:
    """The settings of ``new``, after the lines of ``file`` that they do not replace."""
    kept = [line for line in _text(file).splitlines() if _name_in(line) not in new]
    return (
        "\n".join([*kept, *(f"{name}={value}" for name, value in new.items())]) + "\n"
    )


def setting_in(env_file: Path, name: str) -> str:
    """The value of ``name`` in a settings file; empty when it sets none."""
    return _settings(env_file).get(name, "")


@dataclass(frozen=True)
class OldAddresses:
    """The addresses in the unit of a host that is installed already; empty when none."""

    page: str = ""
    port: str = ""
    workers: str = ""

    @classmethod
    def of(cls, unit_file: Path) -> "OldAddresses":
        """Those that ``unit_file`` starts the server with."""
        start = _text(unit_file).partition("\nExecStart=")[2].replace("\\\n", " ")
        words = start.partition("\n")[0].split()
        given = dict(zip(words, words[1:], strict=False))
        return cls(*(given.get(f"--{n}", "") for n in ("host", "port", "lab-bind")))

    @property
    def page_given(self) -> str:
        """The page's address if somebody chose it: KT 2.2 wrote 0.0.0.0 by itself."""
        return "" if self.page == EVERY_NETWORK else self.page


def print_how_to_open(env_file: Path) -> None:
    """Say how a page that only this computer opens is opened to others."""
    how = (
        "Only this computer can open the page. To let others in, put {line} into "
        "{file} and restart the service."
    )
    print(say(how, line=f"{_HOST}={EVERY_NETWORK}", file=env_file.as_posix()))


def print_who_gets_in(role: str, unit_file: Path, env_file: Path, home: str) -> None:
    """Say who can open the page of the service, and what decides it."""
    try:
        if not unit_file.exists():
            return
        file, address = unit_file, OldAddresses.of(unit_file).page
        if not address:
            settings = _settings(env_file)
            file, address = env_file, settings.get(_HOST, "")
            if not address:
                file, address = page_host_in_files(
                    role, {"KT_CONFIG_DIR": home, **settings}
                )
    except PermissionError:
        print(say("To see who can open the page, run this with sudo."))
        return
    if not address:
        print_how_to_open(env_file)
    elif is_loopback(address):
        closed = (
            "Only this computer can open the page: its address in {file} is {address}."
        )
        print(say(closed, file=file.as_posix(), address=address))
    else:
        opened = (
            "Other computers can open the page: its address in {file} is {address}."
        )
        print(say(opened, file=file.as_posix(), address=address))


__all__ = [
    "EVERY_NETWORK",
    "OldAddresses",
    "print_how_to_open",
    "print_who_gets_in",
    "setting_in",
    "with_kept_lines",
]

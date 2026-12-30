"""A key with which KT logs in at a server by itself: one the user has, or a new one. Its
public half gets there with one login of the user in their terminal, where ``ssh`` itself
asks for the password; KT does not see it. Everything here blocks."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.hypha.lines.ssh import (
    command,
    environment,
    identity_files,
    no_window,
    program,
)
from kohakuterrarium.hypha.place import Place

_PUBLIC = re.compile(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-[\w-]+) ([A-Za-z0-9+/=]+)")
# What a new key may be, the best first, by a part of the name that ``ssh`` looks for.
_KINDS = ("ed25519", "ecdsa", "rsa")
_NO_KINDS = ("_sk", "dsa", "xmss")
_MAKE_S = 60.0
# Adds a line to the list of keys unless it is there; no single quote may be in it.
_ADD = (
    'umask 077; d="$HOME/.ssh"; f="$d/authorized_keys"; '
    'mkdir -p "$d" && touch "$f" || exit 3; '
    'grep -qF "{blob}" "$f" || {{ [ -z "$(tail -c 1 "$f")" ] || echo >> "$f"; '
    'echo "{kind} {blob} kohakuterrarium" >> "$f"; }} || exit 3; '
    "if command -v restorecon > /dev/null 2>&1; "
    'then restorecon -F "$d" "$f" > /dev/null 2>&1; fi; exit 0'
)
NOT_WRITTEN = 3


@dataclass(frozen=True)
class OwnKey:
    """A key in ``file``; ``public`` is its public half, empty while it is to be made."""

    file: Path
    public: str = ""


def key_for(place: Place) -> OwnKey | None:
    """The key to log in with at ``place``: the first that ``ssh`` shows there and that
    opens without a passphrase, else a new one where none is. None when every file that
    ``ssh`` would look at is taken by a key that does not open."""
    files = identity_files(*place.ssh_target())
    for file in files:
        if file.is_file() and (public := _public_half(file)):
            return OwnKey(file, public)
    free = [one for one in files if _kind_of(one) and not _is_taken(one)]
    free.sort(key=lambda one: _KINDS.index(_kind_of(one)))
    return OwnKey(free[0]) if free else None


def make(key: OwnKey) -> OwnKey:
    """Make the new ``key``. Raises ``OSError`` when that does not work."""
    key.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    kind = _kind_of(key.file)
    made = _keygen("-q", "-t", kind, "-N", "", "-f", str(key.file))
    if made.returncode == 0 and (public := _public_half(key.file)):
        return OwnKey(key.file, public)
    said = made.stderr.decode("utf-8", "replace").strip()
    raise OSError(said or f"ssh-keygen made no key at {key.file}")


def give(place: Place, key: OwnKey, *, only_password: bool = False) -> int:
    """Log in once in this terminal and add ``key`` to the keys of the user there; what
    ``ssh`` returned: 0, :data:`NOT_WRITTEN`, or another number without a login.

    ``only_password`` shows no key, for a server that counts too many of them.
    """
    kind, blob = key.public.split(" ")
    options = {"BatchMode": "no"}
    if only_password:
        options["PubkeyAuthentication"] = "no"
    line = command(place, extra=options)
    run = f"sh -c '{_ADD.format(kind=kind, blob=blob)}'"
    return subprocess.call([*line, run], env=environment())


def _kind_of(file: Path) -> str:
    """The kind of key to make in ``file``; empty where none belongs."""
    name = file.name
    if kind := next((one for one in _KINDS if name == f"id_{one}"), ""):
        return kind
    is_usual = name.startswith("id_") and any(name.endswith(o) for o in _NO_KINDS)
    # A name out of the user's own settings.
    return "" if is_usual else _KINDS[0]


def _is_taken(file: Path) -> bool:
    return os.path.lexists(file) or os.path.lexists(f"{file}.pub")


def _public_half(file: Path) -> str:
    """The public half of a key that opens without a passphrase, else nothing."""
    told = _keygen("-y", "-P", "", "-f", str(file))
    found = _PUBLIC.match(told.stdout.decode("utf-8", "replace"))
    return found[0] if told.returncode == 0 and found else ""


def _keygen(*words: str) -> subprocess.CompletedProcess[bytes]:
    beside = Path(program()).with_name(
        "ssh-keygen.exe" if os.name == "nt" else "ssh-keygen"
    )
    own = str(beside) if beside.is_file() else shutil.which("ssh-keygen")
    if own is None:
        raise FileNotFoundError("there is no ssh-keygen beside ssh")
    return subprocess.run(
        [own, *words],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=_MAKE_S,
        env=environment(),
        creationflags=no_window(),
    )


__all__ = ["NOT_WRITTEN", "OwnKey", "give", "key_for", "make"]

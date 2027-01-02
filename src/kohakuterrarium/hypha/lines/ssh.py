"""A line through the user's own ``ssh``, with the keys and settings it has."""

import os
import re
import shutil
import subprocess
from functools import partial
from pathlib import Path

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.line import START, broke_off
from kohakuterrarium.hypha.lines.program import ProgramLine
from kohakuterrarium.hypha.place import Place
from kohakuterrarium.hypha.received import word

# An SSH config other than that of the user, as ``ssh -F`` takes it.
CONFIG_ENV = "KT_SSH_CONFIG"
_OPTIONS = {
    "BatchMode": "yes",
    "ClearAllForwardings": "yes",
    "RemoteCommand": "none",
    "PermitLocalCommand": "no",
    "RequestTTY": "no",
    "ServerAliveInterval": "15",
    "ServerAliveCountMax": "4",
    "ConnectTimeout": "15",
    "UpdateHostKeys": "no",
}
# What ``ssh`` needs of KT's environment; keys that KT holds are not among it.
_KEPT = (
    "PATH HOME USER LOGNAME SHELL LANG SSH_AUTH_SOCK SYSTEMROOT SYSTEMDRIVE WINDIR "
    "COMSPEC PATHEXT PROGRAMDATA PROGRAMFILES USERPROFILE USERNAME USERDOMAIN "
    "HOMEDRIVE HOMEPATH APPDATA LOCALAPPDATA TEMP TMP TMPDIR XDG_RUNTIME_DIR"
).split()
# How ``ssh`` names the entry of a server whose key is another one than before.
_CHANGED = re.compile(r"Host key for (\S+) has changed")
_UNUSED = re.compile(r"^Load key .+$", re.M)
_TAKES = re.compile(r"Permission denied \(([a-z,-]{1,200})\)")
# What may stand in a command that people paste: an entry of ``known_hosts``, and a file.
_ENTRY = re.compile(r"[\w.:%-]+|\[[\w.:%-]+\]:\d{1,5}")
_FILE = re.compile(r"[\w.:/~ ()@+-]+")
_REASONS = (
    ("HOST IDENTIFICATION HAS CHANGED", "host_changed"),
    ("Host key verification failed", "host_unknown"),
    ("agent refused operation", "locked"),
    ("incorrect passphrase", "locked"),
    # A server that has just started and lets nobody in yet.
    ("pam_nologin", "no_answer"),
    ("Permission denied", "login"),
    ("Too many authentication failures", "login"),
    ("Could not resolve hostname", "no_name"),
    ("Connection refused", "no_answer"),
    ("timed out", "no_answer"),
    ("No route to host", "no_answer"),
    ("Network is unreachable", "no_answer"),
)
_SAID = {
    "host_changed": "{host} shows another key than before. Either it was set up anew, or "
    "somebody stands between and could read everything. Ask whoever runs it. Only if the "
    "new key is right, {remove} and try again",
    "host_unknown": "This computer has not met {host} yet. Type the command below once "
    "in a terminal, compare its fingerprint and say yes",
    "locked": "Your key for {host} is locked. Type the command below in a terminal, or "
    "add the key to your SSH agent",
    "login": "{host} does not let you in with a key. KT asks for no password: put your "
    "key there with the command below",
    "no_name": "There is no computer with the name {host}",
    "no_answer": "{host} does not answer",
}


def program() -> str:
    """The ``ssh`` to use: on Windows that of Windows, which knows its agent."""
    own = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32/OpenSSH/ssh.exe")
    if os.name == "nt" and own.is_file():
        return str(own)
    found = shutil.which("ssh")
    if found is None:
        raise LineError("There is no ssh on the computer KT runs on", "no_ssh")
    return found


def command(place: Place, *, extra: dict[str, str] | None = None) -> list[str]:
    """The ``ssh`` that logs in at ``place``, without what it runs there."""
    target, port = place.ssh_target()
    line = [program(), "-T", "-a", "-x", *_config()]
    for name, value in {**_OPTIONS, **(extra or {})}.items():
        line += ["-o", f"{name}={value}"]
    if port:
        line += ["-p", port]
    return [*line, "--", target]


def environment() -> dict[str, str]:
    """The environment of ``ssh``, so that none of KT's keys can go along."""
    return {k: v for k, v in os.environ.items() if k.upper() in _KEPT}


def explain(place: Place, said: str) -> LineError:
    """What ``ssh`` wrote, as a reason with the one command that helps (blocking).

    The server writes into ``said`` too, so no word of it gets into the command.
    """
    code = next((code for sign, code in _REASONS if sign in said), "closed")
    target, port = place.ssh_target()
    host = host_of(place)
    typed = f"ssh {f'-p {port} ' if port else ''}{target}"
    if code == "closed":
        return broke_off(host, said)
    remove = "remove the old one with the command below"
    if code == "host_changed" and not (typed := _removal(said, target, port)):
        remove = "take the line of this server out of your known_hosts file"
    elif code == "login" and os.name != "nt":
        typed = typed.replace("ssh ", "ssh-copy-id ", 1)
    do = "" if code in ("no_name", "no_answer") else typed
    facts = {"host": host}
    if code == "login" and (unused := _UNUSED.search(said)):
        # Why ssh did not even show a key, such as one that others may read.
        facts["detail"] = word(unused[0])
    if code == "login" and (ways := _TAKES.findall(said)):
        # What the server still wanted when it had seen the keys, by the names of SSH.
        facts["wants"] = ways[-1]
    sentence = _SAID[code].format(host=host, remove=remove)
    return LineError(sentence, code, do=do, **facts)


def _removal(said: str, target: str, port: str) -> str:
    """The command that forgets the former key of a server, or of one on the way to it.

    ``said`` only chooses which of them it is. Empty when a name of the user's own
    settings has signs that a shell takes for something else.
    """
    known = settings(target, port)
    on_the_way = [
        settings(*_hop(one)) for one in known.get("proxyjump", "").split(",") if one
    ]
    changed = _CHANGED.search(said)
    every = [one for one in (known, *on_the_way) if one]
    chosen = next((one for one in every if changed and entry_of(one) == changed[1]), {})
    chosen = chosen or known or {"hostname": target.rpartition("@")[2], "port": port}
    file, entry = known_hosts_of(chosen), entry_of(chosen)
    if file is None:
        return ""
    away = file != Path.home() / ".ssh" / "known_hosts"
    if not _ENTRY.fullmatch(entry) or away and not _FILE.fullmatch(file.as_posix()):
        return ""
    where = f'-f "{file.as_posix()}" ' if away else ""
    return f'ssh-keygen {where}-R "{entry}"'


def _hop(text: str) -> tuple[str, str]:
    """Login and port of one server on the way."""
    text = text.strip().removeprefix("ssh://")
    target, _, port = text.rpartition(":")
    # A bare IPv6 address has colons of its own.
    if not port.isdigit() or not target or ":" in target and not target.endswith("]"):
        return text, ""
    return target, port


def settings(target: str, port: str = "") -> dict[str, str]:
    """What the user's ``ssh`` makes of a login, without going there (blocking); empty
    when it does not say."""
    return dict(_settings(target, port))


def identity_files(target: str, port: str = "") -> list[Path]:
    """The files in which ``ssh`` looks for a key to show at a login, also those that are
    not there (blocking)."""
    named = [value for name, value in _settings(target, port) if name == "identityfile"]
    return [Path(one.strip('"')).expanduser() for one in named if one != "none"]


def _settings(target: str, port: str) -> list[tuple[str, str]]:
    line = [program(), *_config(), *(["-p", port] if port else []), "-G", "--", target]
    try:
        told = subprocess.run(
            line,
            capture_output=True,
            timeout=20,
            env=environment(),
            creationflags=no_window(),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    rows = map(str.strip, told.stdout.decode("utf-8", "replace").splitlines())
    split = (row.partition(" ") for row in rows)
    return [(name, value) for name, _, value in split if value]


def entry_of(known: dict[str, str]) -> str:
    """The name under which ``known_hosts`` has the server of these settings."""
    if alias := known.get("hostkeyalias"):
        return alias
    host, port = known.get("hostname", ""), known.get("port", "")
    return f"[{host}]:{port}" if port not in ("", "22") else host


def known_hosts_of(known: dict[str, str]) -> Path | None:
    """The file into which the user's ``ssh`` writes the servers it knows; None when it
    keeps no list, or when its settings do not tell which of several files it is."""
    named = known.get("userknownhostsfile", "").strip()
    usual = Path.home() / ".ssh" / "known_hosts"
    # ``ssh`` of Windows writes both kinds of slash into one path.
    said, own = os.path.normcase(f"{named} "), os.path.normcase(f"{usual} ")
    if not named or said.startswith(own):
        return usual
    if named == "none":
        return None
    # The names of several files stand in one line, and a name may have spaces.
    words = named.split(" ")
    every = [Path(" ".join(words[:n])).expanduser() for n in range(1, len(words) + 1)]
    if (there := next((one for one in every if one.is_file()), None)) is not None:
        return there
    return every[0] if len(every) == 1 and not every[0].exists() else None


def _config() -> list[str]:
    config = os.environ.get(CONFIG_ENV)
    return ["-F", config] if config else []


def host_of(place: Place) -> str:
    """The server of a login, as the user wrote it."""
    return place.ssh_target()[0].rpartition("@")[2]


def no_window() -> int:
    """How a program starts on Windows without a console of its own."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def through(place: Place, node: str, port_there: str) -> dict[str, str]:
    """The options that lead to the computer ``node`` behind the server of ``place``, with
    its login and known key (blocking). ``port_there`` is where ssh listens on it, empty
    when that is not known."""
    hop = [program(), "-a", "-x", *_config()]
    for name in ("BatchMode", "ConnectTimeout", "UpdateHostKeys"):
        hop += ["-o", f"{name}={_OPTIONS[name]}"]
    target, port = place.ssh_target()
    if port:
        hop += ["-p", port]
    words = [one.replace("%", "%%") for one in hop] + ["-W", "[%h]:%p", "--", target]
    line = " ".join(f'"{one}"' if " " in one else one for one in words)
    found = {"HostName": node, "ProxyCommand": line}
    if port_there.isdecimal():
        found["Port"] = port_there
    if entry := entry_of(settings(target, port)):
        found["HostKeyAlias"] = entry
    return found


async def open_ssh(
    place: Place, run: str = START, *, extra: dict[str, str] | None = None
) -> ProgramLine:
    """Log in and start ``run`` there with ``sh``; ``extra`` are more options of ssh."""
    return await ProgramLine.start(
        [*command(place, extra=extra), f"sh -c '{run}'"],
        partial(explain, place),
        environment(),
    )


__all__ = [
    "CONFIG_ENV",
    "entry_of",
    "explain",
    "host_of",
    "identity_files",
    "known_hosts_of",
    "no_window",
    "open_ssh",
    "program",
    "settings",
    "through",
]

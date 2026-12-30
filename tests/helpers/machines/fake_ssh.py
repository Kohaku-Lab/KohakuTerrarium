"""Stands in for ``ssh`` and the server behind it: a home folder of this computer.

What it is asked to run there runs here, with the environment of that server alone, as
the leader of a group of processes, so that a test can pull the line. It knows the keys
of servers as ``ssh`` does, with the options that KT gives it.
"""

import base64
import hashlib
import os
import signal
import sys
from contextlib import suppress
from pathlib import Path

from tests.e2e._kt import Kt

KEY = base64.b64encode(b"the key of the stand-in server").decode()
FINGERPRINT = "ssh-ed25519 SHA256:" + base64.b64encode(
    hashlib.sha256(base64.b64decode(KEY)).digest()
).decode().rstrip("=")

_SSH = """#!{python}
import os, sys
from pathlib import Path

ROOT, KEY, SHOWN = Path({root!r}), {key!r}, {shown!r}
said = dict(o.split("=", 1) for f, o in zip(sys.argv, sys.argv[1:]) if f == "-o")
target = sys.argv[sys.argv.index("--") + 1]
user, _, host = target.rpartition("@")
if "-G" in sys.argv:
    sys.exit(print(f"user {{user}}\\nhostname {{host}}\\nport 22\\n"
                   f"userknownhostsfile {{ROOT / 'known_hosts'}}"))
def ends(text):
    print(text, file=sys.stderr)
    sys.exit(255)
if (ROOT / "off").exists():
    ends(f"ssh: connect to host {{host}} port 22: Connection refused")
if "-v" in sys.argv:
    print(f"debug1: Authenticating to {{host}}:22 as '{{user}}'\\n"
          f"debug1: Server host key: {{SHOWN}}", file=sys.stderr)
known = Path(said.get("UserKnownHostsFile", str(ROOT / "known_hosts")).strip('"'))
if not known.is_file() or KEY not in known.read_text():
    if said.get("StrictHostKeyChecking") != "accept-new":
        ends("Host key verification failed.")
    known.write_text(f"{{host}} ssh-ed25519 {{KEY}}\\n")
os.setsid()
(ROOT / "lines" / str(os.getpid())).touch()
os.chdir({home!r})
os.execve("/bin/sh", ["sh", "-c", sys.argv[-1]], {env!r})
"""


class FakeServer:
    """A server at ``dev@box`` with a KT of its user; ``kt`` is that KT and its home."""

    def __init__(self, folder: Path, kt: Kt) -> None:
        self.folder, self.kt = folder, kt
        self._lines = folder / "lines"
        self._lines.mkdir(parents=True)
        own = kt.home / ".local" / "bin"
        own.mkdir(parents=True)
        # Its users put their programs on the path in the shell of a login only.
        (kt.home / ".profile").write_text('PATH="$HOME/.local/bin:$PATH"\n')
        for name in ("KT_TEST_LLM_SCRIPT", "PYTHONPATH"):
            value = kt.env[name]
            with (own / "kt").open("a") as program:
                program.write("" if program.tell() else "#!/bin/sh\n")
                program.write(f'export {name}="{value}"\n')
        with (own / "kt").open("a") as program:
            program.write(f'exec "{sys.executable}" -m kohakuterrarium "$@"\n')
        (own / "kt").chmod(0o755)
        python = str(Path(sys.executable).parent)
        env = {
            "HOME": str(kt.home),
            "SHELL": "/bin/sh",
            "PATH": os.pathsep.join((python, "/usr/bin", "/bin")),
            "LANG": "C.UTF-8",
        }
        ssh = folder / "ssh"
        ssh.write_text(
            _SSH.format(
                python=sys.executable,
                root=str(folder),
                key=KEY,
                shown=FINGERPRINT,
                home=str(kt.home),
                env=env,
            )
        )
        ssh.chmod(0o755)

    def lead(self, host: Kt) -> None:
        """Have ``host`` find this ``ssh``."""
        host.env["PATH"] = os.pathsep.join((str(self.folder), host.env["PATH"]))

    @property
    def workers(self) -> Path:
        return self.kt.home / ".local/share/kohakuterrarium/workers"

    def cut(self) -> None:
        """Pull every line that is open; what runs there by itself goes on."""
        for line in self._lines.iterdir():
            with suppress(ProcessLookupError):
                os.killpg(int(line.name), signal.SIGKILL)
            line.unlink()

    def turn(self, *, on: bool) -> None:
        """Let logins in, or not any more."""
        off = self.folder / "off"
        off.unlink(missing_ok=True) if on else off.touch()


__all__ = ["FINGERPRINT", "FakeServer"]

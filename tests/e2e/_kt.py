"""Real ``kt`` processes with a home of their own and a scripted model."""

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing, suppress
from pathlib import Path

import httpx
import psutil

import kohakuterrarium
from tests.e2e._words import ask, started, telling
from tests.helpers.network.ports import OWN_CONNECTIONS, free_port
from tests.helpers.sessions.session_formats import store_whole
from tests.helpers.waiting import wait_until_sync

START_LIMIT = 90.0
# The source under test, whatever else this Python has installed.
SOURCE = Path(kohakuterrarium.__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parents[2]


def wait_until_free(path: Path) -> None:
    """Return once the processes that had ``path`` open are gone, their writes included."""

    def is_free() -> bool:
        try:
            # Windows renames no file that is open.
            for file in path.parent.glob(f"{path.name}*"):
                file.rename(file)
            with closing(sqlite3.connect(path)) as db:
                return not db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
        except (sqlite3.OperationalError, OSError):
            return False

    wait_until_sync(is_free, what=f"{path} to be free", timeout=30)


PACKAGES = ("kt-biome", "kt-claude-code", "kt-agy")
KNOWS_KT = {"kt.lessons.new": False} | {f"kt.offer.away.{p}": True for p in PACKAGES}


class Kt:
    """The ``kt`` command of one user on one machine; ``script`` is what the model says.

    Without a script it has no key and no model: the test gives it a provider of its own.
    What its processes print is in ``logs``, by default in its home. ``program`` is a ``kt``
    that was built and installed, in place of the source under test.
    """

    def __init__(
        self,
        home: Path,
        script: list | None,
        logs: Path | None = None,
        program: Path | None = None,
    ) -> None:
        self.home = home
        self.logs = logs
        self.work = home / "work"
        self.work.mkdir(parents=True)
        self._logs = 0
        # The module that is the ``kt`` command.
        self.command = "kohakuterrarium"
        self.program = program
        # A key and a default model, as after the first-run setup; the key is of nobody.
        # Who has them knows KT: no lesson opens by itself, no package is recommended.
        (home / "kt").mkdir()
        if script is not None:
            (home / "kt" / "api_keys.yaml").write_text("openai: not-a-key\n")
            (home / "kt" / "ui_prefs.json").write_text(json.dumps(KNOWS_KT))
        answers = home / "script.json"
        answers.write_text(json.dumps({"script": script}), encoding="utf-8")
        kept = {
            name: value
            for name, value in os.environ.items()
            if not name.endswith(("_KEY", "_TOKEN", "_SECRET"))
        }
        self.env = {
            **kept,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "KT_CONFIG_DIR": str(home / "kt"),
            "KT_SESSION_DIR": str(home / "sessions"),
            "KT_TEST_LLM_SCRIPT": str(answers),
            "PYTHONPATH": os.pathsep.join((str(SOURCE), str(TESTS))),
            "PYTHONIOENCODING": "utf-8",
            "NO_COLOR": "1",
        }
        if script is None:
            del self.env["KT_TEST_LLM_SCRIPT"]
        if program is not None:
            # It brings its own Python and modules.
            del self.env["PYTHONPATH"]

    def argv(self, *args: str) -> list[str]:
        """The command line of ``kt`` with ``args``."""
        if self.program is not None:
            return [str(self.program), *args]
        return [sys.executable, "-m", self.command, *args]

    def move(self, home: Path) -> None:
        """Take everything to another home folder, once nothing of this runs.

        The process with the creatures outlives a killed server for a moment, and what
        it saves then would make the old folder again.
        """
        wait_until_sync(
            lambda: not self._processes(), what="the last process", timeout=30
        )
        old, self.home, self.work = str(self.home), home, home / "work"

        def is_moved() -> bool:
            try:
                Path(old).rename(home)
            except PermissionError:
                # Windows moves no folder in which a process that is ending still works.
                return False
            return True

        wait_until_sync(is_moved, what=f"{old} to be free", timeout=30)
        self.env = {
            name: value.replace(old, str(home)) for name, value in self.env.items()
        }

    def _processes(self) -> list[int]:
        """What still runs of this KT, also what a server left behind."""
        found = []
        for process in psutil.process_iter():
            try:
                if process.environ().get("KT_CONFIG_DIR") == self.env["KT_CONFIG_DIR"]:
                    found.append(process.pid)
            except psutil.Error:
                continue
        return found

    def runs(self) -> bool:
        """Whether anything of this KT still runs."""
        return bool(self._processes())

    def power_off(self) -> None:
        """End everything of this KT in one moment, what its creatures started too."""
        found = set()
        for pid in self._processes():
            with suppress(psutil.NoSuchProcess):
                process = psutil.Process(pid)
                found |= {process, *process.children(recursive=True)}
        for process in found:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                continue
        psutil.wait_procs(found, 20)

    def run(
        self, *args: str, limit: float = 120, lines: str = ""
    ) -> subprocess.CompletedProcess:
        """Run one command to its end, without a terminal; ``lines`` are its input."""
        return subprocess.run(
            self.argv(*args),
            env=self.env,
            cwd=self.work,
            input=lines,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=limit,
        )

    def next_log(self) -> Path:
        self._logs += 1
        return (self.logs or self.home) / f"process-{self._logs}.log"

    def start(self, *args: str) -> "Running":
        """Start a command that stays."""
        return Running(self, args, self.next_log())

    def serve(self, *args: str, port: int | None = None) -> "Server":
        """Start ``kt serve`` in the foreground and wait until it answers."""
        return Server(self, ("serve", "start", "-f", *args), port or free_port())

    def web(self) -> "Server":
        """Start ``kt web`` and wait until it answers."""
        return Server(self, ("web",), free_port())

    def sessions(self, ending: str) -> list[Path]:
        """The session files with this ending, copies of other machines included."""
        found = self.home.rglob(f"*{ending}")
        return sorted(path for path in found if path.is_file())

    def back_to_format_3(self) -> list[Path]:
        """Rewrite what is saved as a KT before format 4 left it; nothing may run."""
        files = self.sessions(".kohakutr")
        for path in files:
            wait_until_free(path)
            store_whole(path)
        return files


class Running:
    """A process of :class:`Kt` that ends when its test does."""

    def __init__(self, kt: Kt, args: tuple[str, ...], log: Path) -> None:
        self.log = log
        name = " ".join((kt.command, *args[:2]))
        with open(log, "w", encoding="utf-8") as out:
            self.process = subprocess.Popen(
                kt.argv(*args),
                env=kt.env if kt.program else telling(log, kt.env),
                cwd=kt.work,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        started(self.process, name, log)

    def said(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")

    def kill(self) -> None:
        """End it at once, as a power cut does."""
        self.process.kill()
        self.process.wait(30)

    def __enter__(self):
        return self

    def __exit__(self, kind, *_exc) -> None:
        if kind is not None:
            ask(self.process)
        self.kill()


class Server(Running):
    """A running server of ``kt`` and a client of its API."""

    def __init__(self, kt: Kt, args: tuple[str, ...], port: int) -> None:
        super().__init__(
            kt,
            (*args, "--port", str(port)),
            kt.next_log(),
        )
        self.port = port
        self._model = "scripted" if "KT_TEST_LLM_SCRIPT" in kt.env else None
        self.url = f"http://127.0.0.1:{port}"
        self.http = httpx.Client(base_url=self.url, timeout=60, limits=OWN_CONNECTIONS)
        try:
            wait_until_sync(self._answers, what=" ".join(args), timeout=START_LIMIT)
        except BaseException:
            ask(self.process)
            self.kill()
            raise

    def _answers(self) -> bool:
        assert self.process.poll() is None, f"the server ended:\n{self.said()[-3000:]}"
        try:
            return self.http.get("/healthz").json().get("model") == self._model
        except httpx.HTTPError:
            return False

    def get(self, path: str, **params):
        answer = self.http.get(path, params=params)
        answer.raise_for_status()
        return answer.json()

    def post(self, path: str, body: dict):
        answer = self.http.post(path, json=body)
        answer.raise_for_status()
        return answer.json()

    def __exit__(self, *exc) -> None:
        super().__exit__(*exc)
        self.http.close()

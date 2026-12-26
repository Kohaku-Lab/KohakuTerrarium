"""The process beside KT in which a model hears, started when it is needed."""

import asyncio
import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.voice.service import VoiceError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.interpreter import python_command

logger = get_logger(__name__)

_EAR = Path(__file__).with_name("ear.py")
# A model takes 1 to 2 GB: it is given back when nobody speaks for so long.
IDLE_S = 300.0
# Half a minute of sound takes the largest model on a slow processor far less.
_LIMIT_S = 600.0


class Ears:
    """One process for this KT. It ends with KT, also when that is killed."""

    def __init__(self, idle_s: float = IDLE_S) -> None:
        self._process: subprocess.Popen | None = None
        self._engine: Path | None = None
        self._idle_s = idle_s
        self._ending: threading.Timer | None = None
        # One recording at a time; asked from threads.
        self._turn = threading.Lock()

    async def hear(
        self, engine: Path, model: Path, samples: Any, words: list[str], language: str
    ) -> str:
        """What the model at ``model`` hears in ``samples`` (32 bit, -1 to 1)."""
        asked = {
            "model": str(model),
            "words": words,
            "language": language,
            "samples": len(samples),
        }
        return await asyncio.to_thread(self._ask, engine, asked, samples.tobytes())

    def _ask(self, engine: Path, asked: dict[str, Any], sound: bytes) -> str:
        with self._turn:
            self._stay()
            try:
                process = self._running(engine)
                hangs = threading.Timer(_LIMIT_S, process.kill)
                hangs.daemon = True
                hangs.start()
                process.stdin.write(json.dumps(asked).encode("utf-8") + b"\n")
                process.stdin.write(sound)
                process.stdin.flush()
                line = process.stdout.readline()
                hangs.cancel()
            except OSError as exc:
                self._end()
                raise VoiceError(f"the model for speech did not start: {exc}") from exc
            if not line:
                code = self._end()
                raise VoiceError(f"the model for speech ended by itself (code {code})")
            self._leave_later()
        answer = json.loads(line)
        if "error" in answer:
            raise VoiceError(f"the model for speech failed: {answer['error'][:300]}")
        return str(answer["text"]).strip()

    def _running(self, engine: Path) -> subprocess.Popen:
        there = self._process
        if there is not None and there.poll() is None and self._engine == engine:
            return there
        self._end()
        logger.info("a model for speech starts", engine=engine.name)
        self._process = subprocess.Popen(
            [*python_command(), str(_EAR), str(engine)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        self._engine = engine
        return self._process

    def _stay(self) -> None:
        if self._ending is not None:
            self._ending.cancel()
            self._ending = None

    def _leave_later(self) -> None:
        self._ending = threading.Timer(self._idle_s, self.end)
        self._ending.daemon = True
        self._ending.start()

    def end(self) -> None:
        """Give the memory back, unless somebody speaks right now."""
        if self._turn.acquire(blocking=False):
            try:
                self._stay()
                self._end()
            finally:
                self._turn.release()

    def _end(self) -> int | None:
        process, self._process = self._process, None
        if process is None:
            return None
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                # What was not written yet has no reader any more.
                pass
        try:
            return process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            return process.wait()


EARS = Ears()

__all__ = ["EARS", "Ears"]

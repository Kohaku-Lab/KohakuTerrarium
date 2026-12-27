"""The engine and the models of this computer: which are there, fetching and deleting them."""

import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.llm.voice.local.catalog import BY_ID, LocalModel
from kohakuterrarium.llm.voice.local.wheels import NATIVE, PYTHON, VERSION
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fetching.errors import FetchError, UnreachableError
from kohakuterrarium.utils.fetching.files import continue_file
from kohakuterrarium.utils.fetching.once import Report, SetUp
from kohakuterrarium.utils.fetching.wheels import fetched, system
from kohakuterrarium.utils.file.atomic import move_to

READY, FETCHING, ABSENT = "ready", "fetching", "absent"
# Left free on the disk, in bytes.
_SPARE = 500_000_000
_SAID = "the program that runs it"
# The one that a mirror has as well.
_WHISPER = "whisper-large-v3-turbo"


@dataclass(frozen=True)
class ModelState:
    """What a settings page shows of one model; ``done`` are the bytes that are there."""

    model: LocalModel
    status: str
    done: int = 0
    fault: str = ""


class VoicePlace:
    """What was fetched to hear on this computer; one for the process."""

    def __init__(self) -> None:
        self._works: dict[str, SetUp] = {}
        self._done: dict[str, int] = {}
        self._engine_work = SetUp()

    @property
    def folder(self) -> Path:
        return config_path() / "voice"

    @property
    def engine(self) -> Path:
        """The folder that Python finds the engine in."""
        return self.folder / f"transcribe-{VERSION}"

    @property
    def runs_here(self) -> bool:
        """Whether there is an engine for this kind of computer."""
        return system() in NATIVE

    def file(self, model: LocalModel) -> Path:
        return self.folder / "models" / model.file

    def has(self, model: LocalModel) -> bool:
        """Whether ``model`` can hear now."""
        return self.runs_here and self.file(model).is_file() and self.engine.is_dir()

    def state(self, model: LocalModel) -> ModelState:
        work = self._works.get(model.id)
        if work is not None and work.running:
            return ModelState(model, FETCHING, self._done.get(model.id, 0))
        if self.has(model):
            return ModelState(model, READY, model.size)
        part = self.file(model).with_name(f"{model.file}.part")
        done = part.stat().st_size if part.is_file() else 0
        return ModelState(model, ABSENT, done, work.fault if work else "")

    async def fetch(self, name: str) -> None:
        """Fetch a model, and the engine when it is not there; one that broke off goes on."""
        model = _known(name)

        async def work(_note: Report) -> None:
            if not self.runs_here:
                raise FetchError("no model for speech runs on this kind of computer")
            await asyncio.to_thread(self._check_room, model)
            await self._engine_work.run(self._fetch_engine, lambda stage: None)
            if self.file(model).is_file():
                return
            self.file(model).parent.mkdir(parents=True, exist_ok=True)
            try:
                await continue_file(
                    model.url,
                    self.file(model),
                    model.sha256,
                    lambda done: self._done.__setitem__(model.id, done),
                )
            except UnreachableError as error:
                if model.id == _WHISPER:
                    raise
                raise UnreachableError(
                    f"{error}\n{model.name} is only at Hugging Face. Whisper large v3 "
                    "turbo also comes from another place, and a service hears without a "
                    "model here: kt config voice"
                ) from error

        self._done.pop(name, None)
        await self._works.setdefault(name, SetUp()).run(work, lambda stage: None)

    def stop(self, name: str) -> None:
        """Break off the download; what is there stays for the next time."""
        if work := self._works.get(_known(name).id):
            work.stop()

    def remove(self, name: str) -> None:
        """Delete a model, and the engine with the last one; blocks."""
        model = _known(name)
        self.stop(name)
        self._works.pop(name, None)
        file = self.file(model)
        for one in (file, file.with_name(f"{file.name}.part")):
            one.unlink(missing_ok=True)
        if not any(self.file(one).is_file() for one in BY_ID.values()):
            shutil.rmtree(self.engine, ignore_errors=True)

    def _check_room(self, model: LocalModel) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(self.folder).free
        needs = model.size - self.state(model).done + _SPARE
        if free < needs:
            raise FetchError(
                f"the disk has {free // 1_000_000} MB left, and it needs "
                f"{needs // 1_000_000} MB"
            )

    async def _fetch_engine(self, note: Report) -> None:
        if self.engine.is_dir():
            return
        native = await fetched(NATIVE[system()], self.folder, note, _SAID)
        python = await fetched(PYTHON, self.folder, note, _SAID)
        await asyncio.to_thread(self._put_engine, native, python)

    def _put_engine(self, native: Path, python: Path) -> None:
        """Both packages into one folder, which gets its name when it is whole."""
        for part in list(python.iterdir()):
            move_to(part, native / part.name)
        shutil.rmtree(python, ignore_errors=True)
        move_to(native, self.engine)
        for old in self.folder.glob("transcribe-*"):
            if old != self.engine:
                shutil.rmtree(old, ignore_errors=True)


def _known(name: str) -> LocalModel:
    if name not in BY_ID:
        raise FetchError(f"There is no model {name!r} for this computer")
    return BY_ID[name]


PLACE = VoicePlace()

__all__ = [
    "ABSENT",
    "FETCHING",
    "PLACE",
    "READY",
    "ModelState",
    "VoicePlace",
]

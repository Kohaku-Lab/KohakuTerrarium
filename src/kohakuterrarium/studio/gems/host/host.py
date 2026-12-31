"""All Gems of one engine: found on disk, let live, made and removed."""

import asyncio
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.llm.profiles.compaction.length import USUAL_LENGTH, split_length
from kohakuterrarium.looks import own_looks, pick
from kohakuterrarium.looks.made import MadeLooks, looks_folder
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.gems.host.choice import check_model
from kohakuterrarium.studio.gems.book.store import UserBook
from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.record.folder import (
    GemFolder,
)
from kohakuterrarium.studio.gems.record.model import Gem, GemState, keeper_of
from kohakuterrarium.studio.gems.record.refusals import (
    ELSEWHERE,
    NEEDS_NAME,
    NO_GEM,
    TAKEN,
    TAKEN_BY_OTHERS,
)
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import projects
from kohakuterrarium.studio.sessions.live.tracking import keep, release
from kohakuterrarium.utils.file.lock import FileLockBusy
from kohakuterrarium.utils.gitview.process import GitViewError
from kohakuterrarium.utils.gitview.repo import find_repo
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock

logger = get_logger(__name__)

ABOUT = ("name", "creature", "model", "look", "purpose", "looks_after")
NAME_CHARS = 60
# Addresses beside those of the single Gems.
NO_IDS = frozenset({"book", "options"})
# All of them wake when a server starts; each session that loads takes the loop.
LOAD_AT_ONCE = 2


def _in_git(folder: str) -> bool:
    try:
        return find_repo(Path(folder)) is not None
    except (GitViewError, OSError):
        return False


class GemHost:
    """Lets the Gems of one account live in its engine."""

    kind = "gems"

    def __init__(self, service: Any, reach: Reach, clock: Clock | None = None) -> None:
        self.engine = as_engine(service)
        self.service = service
        self._reach = reach
        self._clock = clock or Clock()
        self._root = gems_folder(reach.session_dir)
        # Where saved Gems are found; a new one goes to the first.
        self._roots = [gems_folder(folder) for folder in reach.session_dirs]
        self._made = MadeLooks([looks_folder(path) for path in reach.session_dirs])
        self.book = UserBook(self._root)
        self._living: dict[str, LivingGem] = {}
        self._elsewhere: dict[str, Gem] = {}
        self._broken: set[Path] = set()
        self._lock = asyncio.Lock()
        self._loading = asyncio.Semaphore(LOAD_AT_ONCE)

    async def start(self) -> None:
        letters.register(self.engine, self)
        self.engine.looks_taken = self._looks
        self.engine.look_chosen = self._look_chosen
        try:
            await asyncio.to_thread(self.book.tidy, self.now())
        except (ConflictError, OSError) as exc:
            logger.warning("The book about the user cannot be read", error=str(exc))
        await self.tend()

    async def tend(self) -> None:
        """Let every saved Gem live that does not live yet, and give those that live what
        they waited for."""
        async with self._lock:
            saved = await asyncio.to_thread(self._saved)
            for gem in self._elsewhere.values():
                release(gem.state.session_path)
            self._elsewhere = {}
            for path in saved:
                if path not in {gem.folder.path for gem in self._living.values()}:
                    self._wake_up(path)
        for living in self.living():
            await living.session.remember()

    async def stop(self) -> None:
        """End every life in this process; another one may go on with them."""
        letters.unregister(self.engine, self)
        self.engine.looks_taken = tuple
        self.engine.look_chosen = lambda _id, _look: None
        async with self._lock:
            living, self._living = list(self._living.values()), {}
            for gem in living:
                try:
                    await gem.stop()
                except Exception:  # noqa: BLE001 - it lives on elsewhere all the same
                    logger.exception("A Gems did not stop well", gem=gem.name)
                gem.folder.lock.release()

    def _saved(self) -> list[Path]:
        return [path for root in self._roots for path in saved_gems(root)]

    def _wake_up(self, path: Path) -> LivingGem | None:
        folder = GemFolder(path)
        gem = folder.load()
        if gem is None:
            return self._not_read(path)
        try:
            folder.lock.acquire()
        except FileLockBusy:
            self._elsewhere[gem.id] = gem
            if gem.state.session_path:
                keep(gem.state.session_path, keeper_of(gem))
            return None
        self._elsewhere.pop(gem.id, None)
        # The one that held the lock may have written until it let go.
        gem = folder.load()
        if gem is None:
            folder.lock.release()
            return self._not_read(path)
        if not self._has_look(gem.look):
            gem.look = pick([], self._looks())
        if gem.id in self._living or gem.id in NO_IDS:
            gem.id = self._free_id(gem.id)
        try:
            living = LivingGem(
                self.service,
                folder,
                gem,
                self._reach,
                self._clock,
                self._loading,
                self.book,
            )
        except OSError:
            folder.lock.release()
            return self._not_read(path)
        self._living[gem.id] = living
        try:
            living.session.claim()
            living.start()
        except OSError as exc:
            # The next look tries it again.
            del self._living[gem.id]
            folder.lock.release()
            logger.warning("A Gems cannot begin now", gem=gem.name, error=str(exc))
            return None
        logger.info("A Gems lives", gem=gem.name)
        return living

    def _not_read(self, path: Path) -> None:
        """Say it once; :meth:`tend` tries again."""
        if path not in self._broken:
            self._broken.add(path)
            logger.error("The file of a Gems cannot be read", path=str(path))

    # Asking

    def living(self) -> list[LivingGem]:
        return list(self._living.values())

    @property
    def user_id(self) -> int | None:
        return self._reach.user_id

    def now(self) -> float:
        return self._clock.now()

    def everyone(self) -> list[LivingGem]:
        """The same: one is there whenever KT is."""
        return self.living()

    def asks(self) -> list[str]:
        """None: a Gems asks in its session."""
        return []

    def elsewhere(self) -> list[Gem]:
        """Gems that another process lets live."""
        return list(self._elsewhere.values())

    def get(self, gem_id: str) -> LivingGem:
        """A living Gem by its id, else by its name."""
        if gem_id in self._living:
            return self._living[gem_id]
        if gem_id in self._elsewhere:
            raise ConflictError(ELSEWHERE)
        name = gem_id.casefold()
        for gem in self._living.values():
            if gem.name.casefold() == name:
                return gem
        if name in self._names_elsewhere():
            raise ConflictError(ELSEWHERE)
        raise NotFoundError(NO_GEM.format(name=gem_id))

    def _names_elsewhere(self) -> set[str]:
        return {gem.name.casefold() for gem in self._elsewhere.values()}

    # Changing

    async def create(self, values: dict[str, Any]) -> LivingGem:
        """A new Gem; it wakes at once."""
        gem = Gem(id="", name="")
        # Another KT may have made one of this name since.
        await self.tend()
        async with self._lock:
            self._described(gem, values)()
            if gem.model:
                gem.model, length = await asyncio.to_thread(split_length, gem.model)
                if length and gem.settings.compact_at == USUAL_LENGTH:
                    gem.settings.compact_at = length
                await check_model(gem.model, starts=True)
            gem.id = self._free_id(gem.name)
            gem.state = GemState(created=self._clock.now())
            folder = GemFolder(self._root / gem.id)
            await asyncio.to_thread(folder.save, gem)
            living = self._wake_up(folder.path)
        if living is None:
            raise ConflictError(ELSEWHERE)
        return living

    async def change(self, gem_id: str, values: dict[str, Any]) -> LivingGem:
        """Change what the user has set, all of it or nothing.

        It holds from the next wake on, another model from the next turn on, and another
        length of its conversation at once.
        """
        living = self.get(gem_id)
        rest = {key: value for key, value in values.items() if key != "model"}
        self._described(living.gem, values)
        if values.get("model") is not None:
            await living.session.model.choose(values["model"].strip())
        self._change(living, rest)
        if "compact_at" in (values.get("settings") or {}):
            await living.session.model.change_length()
        return living

    def _change(self, living: LivingGem, values: dict[str, Any]) -> None:
        living.change(self._described(living.gem, values))
        living.session.dress()

    async def remove_look(self, look: str) -> dict[str, str]:
        """Remove a look the user made; each Gems that had it gets one of KT's own.

        Returns the new look of these by the id of the Gems.
        """
        await asyncio.to_thread(self._made.remove, look)
        changed = {}
        for living in self.living():
            if living.gem.look == look:
                other = pick([], self._looks())
                self._change(living, {"look": other})
                changed[living.gem.id] = other
        return changed

    async def remove(self, gem_id: str) -> None:
        """Remove a Gem with its list and diary; every session stays."""
        if gem_id in self._elsewhere:
            # The process that let it live may have ended since.
            await self.tend()
        living = self.get(gem_id)
        async with self._lock:
            await living.stop()
            try:
                await living.session.leave()
            except Exception:  # noqa: BLE001 - the Gem goes all the same
                logger.exception("The session of a Gems was not unloaded")
            await living.places.delete()
            living.folder.lock.release()
            await asyncio.to_thread(living.folder.delete)
            self._living.pop(living.gem.id, None)

    def _described(self, gem: Gem, values: dict[str, Any]) -> Callable[[], None]:
        """Check what the user says about a Gem; the call that takes it over."""
        about = {key: values[key] for key in ABOUT if values.get(key) is not None}
        for key, value in about.items():
            if key == "looks_after":
                about[key] = self._places(value)
            elif not isinstance(value, str):
                raise InvalidRequestError(f"{key!r} is text")
            else:
                about[key] = value.strip()
        name = about.get("name", gem.name)
        if not name or len(name) > NAME_CHARS:
            raise InvalidRequestError(NEEDS_NAME.format(most=NAME_CHARS))
        for living in self._living.values():
            if living.gem is not gem and living.name.casefold() == name.casefold():
                raise ConflictError(TAKEN.format(name=name))
        if name.casefold() in self._names_elsewhere():
            raise ConflictError(TAKEN.format(name=name))
        if name.casefold() != gem.name.casefold() and name.casefold() in {
            taken.casefold() for taken in letters.names(self.engine)
        }:
            raise ConflictError(TAKEN_BY_OTHERS.format(name=name))
        if about.get("creature") and self._reach.refuses(about["creature"]):
            raise InvalidRequestError(f"{about['creature']!r} cannot be used")
        if about.get("look"):
            self._made.check(about["look"])
        settings = GemSettings.from_dict(gem.settings.to_dict())
        settings.change(values.get("settings") or {})

        def take_over() -> None:
            if gem.name and name != gem.name:
                former = [
                    one for one in gem.state.former_names if one not in (name, gem.name)
                ]
                gem.state.former_names = [*former, gem.name]
            for key, value in about.items():
                setattr(gem, key, value)
            gem.settings = settings

        return take_over

    def _has_look(self, look: str) -> bool:
        return look in own_looks() or self._made.has(look)

    def _look_chosen(self, creature_id: str, look: str) -> None:
        """Keep the look the user chose for the creature of a Gems as that of the Gems."""
        for living in self.living():
            if living.gem.state.creature_id == creature_id:
                self._change(living, {"look": look})

    def _looks(self) -> list[str]:
        return [living.gem.look for living in self._living.values()]

    def _places(self, value: Any) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise InvalidRequestError("'looks_after' is a list of folders")
        for place in value:
            folder = Path(place)
            if self._reach.refuses(place) or not (
                folder.is_absolute() and folder.is_dir()
            ):
                raise InvalidRequestError(f"There is no folder {place!r}")
        return list(dict.fromkeys(value))

    def looks_after_git(self) -> bool:
        """Whether a project of this machine is in a Git repository (requires blocking)."""
        rows = projects(self._reach)
        return any(_in_git(row["path"]) for row in rows if row["node"] is None)

    def _free_id(self, name: str) -> str:
        """A short id for a folder name, from the name where it has Latin letters."""
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "gem"
        taken = {path.name.lower() for root in self._roots for path in root.glob("*")}
        taken |= {gem_id.lower() for gem_id in self._living} | NO_IDS
        number, gem_id = 1, base
        while gem_id in taken:
            number += 1
            gem_id = f"{base}-{number}"
        return gem_id


__all__ = ["GemHost"]

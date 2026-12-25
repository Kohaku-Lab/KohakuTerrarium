"""One creature becomes a team, and a team one creature again; the trial goes on.

The files of who was there first do not change with it. Whoever leaves keeps its files in
the workspace.
"""

import asyncio
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.studio.editors.utils_paths import free_name, sanitize_name
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace, creature_texts
from kohakuterrarium.studio.editors.workspace.manifest import list_creature
from kohakuterrarium.studio.raising.files import files_of
from kohakuterrarium.studio.raising.generations import START, Generations
from kohakuterrarium.studio.raising.record import ONE_AGAIN, TEAMS, Raised, is_team
from kohakuterrarium.studio.raising.sessions.looking import Looking
from kohakuterrarium.studio.raising.sessions.place import Place
from kohakuterrarium.studio.raising.team.generations import generations_of
from kohakuterrarium.studio.raising.team.recipe import (
    NAMES,
    add_entry,
    change,
    drop_entry,
    new_recipe,
    recipe_file,
)
from kohakuterrarium.utils.file.atomic import remove_file

# The channel of a team whose first member has none yet.
CHANNEL = "team"


class Growing(Looking):
    """Who is in it."""

    async def show_teams(self) -> None:
        """The page shows teams, so the keeper may make one."""
        place, record = await self.place(), await self.record()
        if not record.grows:
            record.grows = True
            await asyncio.to_thread(place.records.save)

    async def add_creature(
        self,
        name: str,
        description: str = "",
        uses: str = "",
        channels: Iterable[str] = (),
    ) -> None:
        """Raise one creature more; a single one becomes a team with it.

        ``uses`` is a creature of the workspace or a reference such as
        ``@package/creatures/name``; without it an empty one is made. It listens and
        writes in ``channels``, or where the first member does. A creature that became a
        team gets the new one there.
        """
        place = await self.place()
        name = _named(name)
        async with place.lock:
            self.folder = await asyncio.to_thread(self._grown, await self.record())
            ref = await asyncio.to_thread(self._ref_of, name, uses)
            if not self.files.team:
                await self._become_team(place)
            record = await self.record()
            await asyncio.to_thread(self._add, name, ref, description, list(channels))
            await self._belong_here(record)
            await asyncio.to_thread(place.records.save)

    def _grown(self, record: Raised) -> Path:
        """The folder of the team this creature became and is still in, else its own."""
        team = Path(record.went_into)
        if self.files.team or not is_team(team):
            return self.folder
        known = files_of(team, self.workspace).members()
        return team if self.folder in [one.folder for one in known] else self.folder

    def _ref_of(self, name: str, uses: str) -> str:
        """How the recipe names the config of a new member, "" for one to be made."""
        if self.files.team:
            names = {one.name for one in self.files.members()}
        else:
            names = {self.files.config_of().name}
        if name in names:
            raise ConflictError(f"There is a creature {name} in it already")
        folder = Path(self.workspace) / "creatures" / name
        if not uses:
            if folder.exists():
                raise ConflictError(
                    f"The workspace has a creature {name} already: say that it uses that "
                    "one, or choose another name"
                )
            return ""
        if uses.startswith("@"):
            try:
                resolve_package_path(uses)
            except (FileNotFoundError, ValueError) as exc:
                raise InvalidRequestError(str(exc)) from exc
            return uses
        folder = folder.with_name(_named(uses.strip("/").removeprefix("creatures/")))
        if not folder.is_dir():
            raise InvalidRequestError(f"The workspace has no creature {folder.name}")
        # Seen from any folder of `terrariums/`.
        return f"../../creatures/{folder.name}"

    def _add(self, name: str, ref: str, description: str, channels: list[str]) -> None:
        if not ref:
            workspace = LocalWorkspace.open(self.workspace)
            workspace.scaffold_creature(
                name, None, starter="blank", description=description
            )
            ref = f"../../creatures/{name}"
        entry = {"name": name, "base_config": ref}

        def step(body: dict[str, Any]) -> None:
            add_entry(body, entry, channels or _channels_of_first(body))

        change(self.folder, step)

    async def _become_team(self, place: Place) -> None:
        """Have what is raised be the team of the one creature it was."""
        records, alone = place.records, self.folder
        await self._keep_now(records.of(alone))
        await self._end_pair(place)

        def write() -> tuple[Path, str, str]:
            rows, name = self._generations.rows(), self.files.config_of().name
            teams = Path(self.workspace) / TEAMS

            def taken(name: str) -> bool:
                before = records.of(teams / name).went_into
                mine = before and Path(before) == alone
                there = (teams / name).exists()
                return there and (recipe_file(teams / name).is_file() or not mine)

            team = teams / free_name(alone.name, taken)
            first = {
                "name": name,
                "base_config": Path(os.path.relpath(alone, team)).as_posix(),
                "privileged": True,
            }
            about = str(creature_texts(alone)[0].get("description") or "")
            new_recipe(team, team.name, about, first)
            generations_of(team).keep(START)
            list_creature(Path(self.workspace), team.name, kind=TEAMS)
            return team, name, rows[-1].id if rows else ""

        heard = records.of(alone).heard
        team, name, at = await asyncio.to_thread(write)
        record = records.become(alone, team)
        record.grown_from, record.grown_at = str(alone), at
        record.heard_by = {name: heard}
        self.folder = team
        self._looked_at(place)

    async def remove_creature(self, name: str) -> None:
        """Take a member out of the team; its files stay in the workspace.

        When only the creature is left from which the team grew, that one is raised
        alone again.
        """
        place, record = await self.place(), await self.record()
        self._needs_team()
        async with place.lock:
            members = await asyncio.to_thread(self.files.members)
            left = [one for one in members if one.name != name]
            if members and not left:
                raise InvalidRequestError(f"{name} is the only creature in it")
            await asyncio.to_thread(
                change, self.folder, lambda body: drop_entry(body, name)
            )
            alone = Path(record.grown_from) if record.grown_from else None
            if alone is not None and [one.folder for one in left] == [alone]:
                await self._become_one(place, alone, "")
            await asyncio.to_thread(place.records.save)

    async def back_to_one(self, as_before: bool = True) -> None:
        """Raise only the creature again from which the team grew.

        With ``as_before`` its files are those from then; what they are now is a
        generation of it.
        """
        place, record = await self.place(), await self.record()
        self._needs_team()
        self._keeper_rests(record)
        alone = Path(record.grown_from) if record.grown_from else None
        if alone is None or not await asyncio.to_thread(alone.is_dir):
            raise InvalidRequestError("The team has not grown from one creature")
        async with place.lock:
            await self._become_one(place, alone, record.grown_at if as_before else "")
            record = await self.record()
            record.went_back = ONE_AGAIN
            record.asked_for = ""
            await asyncio.to_thread(place.records.save)

    async def _become_one(self, place: Place, alone: Path, back_to: str) -> None:
        records, record = place.records, await self.record()
        await self._keep_now(record)
        await self._end_pair(place)
        # What it had by itself while it was in the team.
        await self._end_pair(place, alone)
        for path in (records.of(alone).trial, records.of(alone).keeper):
            await self.end(path)

        def write() -> str:
            names = [one.name for one in self.files.members() if one.folder == alone]
            generations = Generations(alone)
            state = generations.of_state(generations.state())
            if back_to and (state is None or state.id != back_to):
                generations.go_back(back_to)
            for name in NAMES:
                remove_file(self.folder / name)
            list_creature(
                Path(self.workspace), self.folder.name, listed=False, kind=TEAMS
            )
            return names[0] if names else ""

        heard, name = record.heard_by, await asyncio.to_thread(write)
        record = records.become(self.folder, alone)
        record.heard = heard.get(name, 0)
        self.folder = alone
        self._looked_at(place)
        await self._belong_here(record)

    def _needs_team(self) -> None:
        if not self.files.team:
            raise InvalidRequestError("It is one creature and no team")


def _named(name: str) -> str:
    try:
        return sanitize_name(name.strip())
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc


def _channels_of_first(body: dict[str, Any]) -> list[str]:
    """The channels the first member writes in, or the one a new team gets."""
    first = next(iter(body.get("creatures") or ()), {})
    talks = (first.get("channels") or {}).get("can_send") or ()
    declared = body.get("channels")
    known = [one for one in talks if isinstance(declared, dict) and one in declared]
    return known or [CHANNEL]


__all__ = ["Growing"]

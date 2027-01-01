"""Where the model picker reads its lists and saves a choice: this machine's configuration,
or the server a session runs in."""

import asyncio
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.llm.profiles.access import row_selectable, selectable_entries
from kohakuterrarium.llm.profiles.resolve import PresetAlreadyExists
from kohakuterrarium.llm.profiles.resolve import list_all as list_all_presets
from kohakuterrarium.studio.identity.llm.backends import list_backends
from kohakuterrarium.studio.identity.llm.catalog import provider_models
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record
from kohakuterrarium.terminal.ktui.models.offers import offer_selector, save_request
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.proxies import RemoteAgent

# a provider's list can take as long as the provider does
LIST_SECONDS = 90


CHANGED = "the saved models changed meanwhile: choose again"


class PresetsChanged(Exception):
    """The presets changed since the list was read: the choice has to be made again."""


class ModelSource(Protocol):
    agent: Any

    def presets_now(self) -> list[dict[str, Any]] | None: ...

    async def presets(self) -> list[dict[str, Any]]: ...

    async def providers(self) -> list[dict[str, Any]]: ...

    async def offered(self, provider: str, **how: bool) -> dict[str, Any]: ...

    async def save(self, preset: dict[str, Any]) -> None: ...


def _can_list(backend: dict[str, Any]) -> bool:
    return bool(backend.get("model_discovery") and backend.get("available"))


class LocalModels:
    """This machine's presets and providers, as far as ``agent`` may use them (None: all)."""

    def __init__(self, agent: Any = None):
        self.agent = agent

    def presets_now(self) -> list[dict[str, Any]]:
        return selectable_entries(self.agent, list_all_presets())

    async def presets(self) -> list[dict[str, Any]]:
        return selectable_entries(self.agent, await asyncio.to_thread(list_all_presets))

    async def providers(self) -> list[dict[str, Any]]:
        backends = await asyncio.to_thread(list_backends)
        return selectable_entries(self.agent, [b for b in backends if _can_list(b)])

    async def offered(self, provider: str, **how: bool) -> dict[str, Any]:
        return await provider_models(provider, **how)

    async def save(self, preset: dict[str, Any]) -> None:
        try:
            await asyncio.to_thread(lambda: save_profile_record(**preset))
        except PresetAlreadyExists as exc:
            raise PresetsChanged(str(exc)) from exc


class ServerModels:
    """The presets and providers of the server ``agent`` runs in."""

    def __init__(self, agent: "RemoteAgent"):
        self.agent = agent
        self.session = agent.session

    def presets_now(self) -> None:
        """They are the server's: only :meth:`presets` has them."""
        return None

    def _usable(self, rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        return [row for row in rows or [] if row_selectable(row, self.agent.access)]

    async def presets(self) -> list[dict[str, Any]]:
        return self._usable(await self.session.get("/api/settings/models"))

    async def providers(self) -> list[dict[str, Any]]:
        body = await self.session.get("/api/settings/backends") or {}
        return self._usable([b for b in body.get("backends") or [] if _can_list(b)])

    async def offered(self, provider: str, **how: bool) -> dict[str, Any]:
        return await self.session.post(
            f"/api/settings/backends/{named(provider)}/models",
            timeout=LIST_SECONDS,
            params={key: "true" for key, on in how.items() if on},
        )

    async def save(self, preset: dict[str, Any]) -> None:
        try:
            await self.session.post("/api/settings/profiles", preset)
        except RemoteError as exc:
            if exc.status == 409:
                raise PresetsChanged(exc.detail) from exc
            raise


async def take(
    source: ModelSource, provider: str, row: dict[str, Any], answer: Any = None
) -> str:
    """Saves what a listed model needs before it can be used; its ``/model`` argument."""
    preset = save_request(row)
    if preset is not None:
        await source.save(preset)
    return offer_selector(provider, row, answer)


def source_for(agent: Any) -> ModelSource:
    """The lists for ``agent``'s models: the server's for a creature that runs in one."""
    return ServerModels(agent) if hasattr(agent, "access") else LocalModels(agent)

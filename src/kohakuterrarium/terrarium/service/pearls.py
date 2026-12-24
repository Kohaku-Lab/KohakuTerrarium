"""Pearl operations across local, remote and multi-node services."""

import base64
from typing import Any, Protocol

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.utils.deferred import deferred

creature_pearls = deferred("kohakuterrarium.terrarium.creature.pearls:creature_pearls")
make_pearl = deferred("kohakuterrarium.terrarium.creature.pearls:make_pearl")
delete_pearl = deferred("kohakuterrarium.terrarium.creature.pearls:delete_pearl")
pearl_content = deferred("kohakuterrarium.terrarium.creature.pearls:pearl_content")
pearl_version = deferred("kohakuterrarium.terrarium.creature.pearls:pearl_version")
report_page_errors = deferred(
    "kohakuterrarium.terrarium.creature.pearls:report_page_errors"
)
restore_pearl = deferred("kohakuterrarium.terrarium.creature.pearls:restore_pearl")
save_pearl = deferred("kohakuterrarium.terrarium.creature.pearls:save_pearl")


def pack_pearl_content(found: dict[str, Any]) -> dict[str, Any]:
    """``read_pearl_content``'s answer in a form the link can carry."""
    content = base64.b64encode(found["content"]).decode("ascii")
    return {"content_b64": content, "media_type": found["media_type"]}


class PearlServiceProtocol(Protocol):
    async def list_pearls(
        self, creature_id: str, *, branch_view: dict | None = None
    ) -> dict[str, Any]: ...

    async def read_pearl_version(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]: ...

    async def read_pearl_content(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]: ...

    async def restore_pearl(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]: ...

    async def save_pearl(
        self,
        creature_id: str,
        *,
        pearl_id: str,
        based_on: str,
        content: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]: ...

    async def report_page_errors(
        self,
        creature_id: str,
        *,
        pearl_id: str,
        version_id: str,
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]: ...

    async def make_pearl(
        self,
        creature_id: str,
        *,
        kind: str,
        title: str,
        content: str | None = None,
        artifact: str | None = None,
    ) -> dict[str, Any]: ...

    async def delete_pearl(
        self, creature_id: str, *, pearl_id: str, version_id: str = ""
    ) -> dict[str, Any]: ...


class LocalPearlServiceMixin:
    def _pearl_source(self, creature_id: str, *, required: bool = True):
        creature = self._engine.get_creature(creature_id)
        store = getattr(
            creature.agent, "session_store", None
        ) or self._engine._session_stores.get(creature.graph_id)
        if store is None and required:
            raise NotFoundError("This creature has no session.")
        return creature, store

    async def list_pearls(
        self, creature_id: str, *, branch_view: dict | None = None
    ) -> dict[str, Any]:
        creature, store = self._pearl_source(creature_id, required=False)
        return await creature_pearls(creature, store, branch_view)

    async def read_pearl_version(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        return await pearl_version(
            *self._pearl_source(creature_id), pearl_id, version_id
        )

    async def read_pearl_content(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        return await pearl_content(
            *self._pearl_source(creature_id), pearl_id, version_id
        )

    async def restore_pearl(
        self, creature_id: str, *, pearl_id: str, version_id: str
    ) -> dict[str, Any]:
        return await restore_pearl(
            *self._pearl_source(creature_id), pearl_id, version_id
        )

    async def save_pearl(
        self,
        creature_id: str,
        *,
        pearl_id: str,
        based_on: str,
        content: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        return await save_pearl(
            *self._pearl_source(creature_id), pearl_id, based_on, content, title
        )

    async def report_page_errors(
        self,
        creature_id: str,
        *,
        pearl_id: str,
        version_id: str,
        errors: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return await report_page_errors(
            *self._pearl_source(creature_id), pearl_id, version_id, errors
        )

    async def make_pearl(
        self,
        creature_id: str,
        *,
        kind: str,
        title: str,
        content: str | None = None,
        artifact: str | None = None,
    ) -> dict[str, Any]:
        return await make_pearl(
            *self._pearl_source(creature_id), kind, title, content, artifact
        )

    async def delete_pearl(
        self, creature_id: str, *, pearl_id: str, version_id: str = ""
    ) -> dict[str, Any]:
        source = self._pearl_source(creature_id)
        return await delete_pearl(*source, pearl_id, version_id)


class RemotePearlServiceMixin:
    async def list_pearls(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("list_pearls", creature_id, kwargs)

    async def read_pearl_version(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("read_pearl_version", creature_id, kwargs)

    async def read_pearl_content(self, creature_id: str, **kwargs) -> dict[str, Any]:
        found = await self._pearl_request("read_pearl_content", creature_id, kwargs)
        return {
            "content": base64.b64decode(found["content_b64"], validate=True),
            "media_type": found["media_type"],
        }

    async def restore_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("restore_pearl", creature_id, kwargs)

    async def save_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("save_pearl", creature_id, kwargs)

    async def report_page_errors(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("report_page_errors", creature_id, kwargs)

    async def make_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("make_pearl", creature_id, kwargs)

    async def delete_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._pearl_request("delete_pearl", creature_id, kwargs)

    async def _pearl_request(self, verb: str, creature_id: str, kwargs: dict) -> dict:
        return await self._checked_req(verb, {"creature_id": creature_id, **kwargs})


class MultiNodePearlServiceMixin:
    async def list_pearls(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.list_pearls(creature_id, **kwargs)
        )

    async def read_pearl_version(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.read_pearl_version(creature_id, **kwargs)
        )

    async def read_pearl_content(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.read_pearl_content(creature_id, **kwargs)
        )

    async def restore_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.restore_pearl(creature_id, **kwargs)
        )

    async def save_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.save_pearl(creature_id, **kwargs)
        )

    async def report_page_errors(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.report_page_errors(creature_id, **kwargs)
        )

    async def make_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.make_pearl(creature_id, **kwargs)
        )

    async def delete_pearl(self, creature_id: str, **kwargs) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.delete_pearl(creature_id, **kwargs)
        )

"""Remote and multi-node history paging delegation."""

from typing import Any

from kohakuterrarium.session.history.page_paths import share_page_paths
from kohakuterrarium.session.history.records import history_detail
from kohakuterrarium.terrarium.channels.answers import put_answers, take_answers
from kohakuterrarium.terrarium.multi_node.channels import cluster_members_for
from kohakuterrarium.terrarium.service.history import channel_list_page


class RemoteHistoryServiceMixin:
    async def chat_history_page(
        self, creature_id: str, *, shared_paths: bool = False, **kwargs
    ) -> dict:
        # A node of another version answers with full paths; they are shared here.
        page = await self._history_request(
            "chat_history_page", {"creature_id": creature_id, **kwargs}
        )
        if shared_paths and page["history_page"]["stream"] == "events":
            return share_page_paths(page)
        return page

    async def chat_history_detail(self, creature_id: str, **kwargs) -> dict:
        return await self._history_request(
            "chat_history_detail", {"creature_id": creature_id, **kwargs}
        )

    async def channel_history_page(self, graph_id: str, name: str, **kwargs) -> dict:
        return await self._history_request(
            "channel_history_page", {"graph_id": graph_id, "name": name, **kwargs}
        )

    async def channel_history_detail(self, graph_id: str, name: str, **kwargs) -> dict:
        return await self._history_request(
            "channel_history_detail", {"graph_id": graph_id, "name": name, **kwargs}
        )


class MultiNodeHistoryServiceMixin:
    async def chat_history_detail(self, creature_id: str, **kwargs) -> dict:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.chat_history_detail(creature_id, **kwargs)
        )

    async def channel_history_page(self, graph_id: str, name: str, **kwargs) -> dict:
        home = await self._only_home(graph_id)
        if home is not None:
            return await home.channel_history_page(graph_id, name, **kwargs)
        messages = await self.channel_history(graph_id, name, recorded=True)
        # A page names each record by what is stored of it, which this is not.
        answers = take_answers(messages)
        page = channel_list_page(messages, graph_id, name, **kwargs)
        put_answers(page["messages"], answers)
        return page

    async def _only_home(self, graph_id: str) -> Any:
        """The service of a graph that lives on one machine; None for a cluster."""
        if cluster_members_for(self, graph_id):
            return None
        return self.service_for(await self._resolve_graph_home(graph_id))

    async def channel_history_detail(self, graph_id: str, name: str, **kwargs) -> dict:
        home = await self._only_home(graph_id)
        if home is not None:
            return await home.channel_history_detail(graph_id, name, **kwargs)
        messages = await self.channel_history(graph_id, name, recorded=True)
        take_answers(messages)
        return history_detail(
            None, f"ch:{name}", session_id=graph_id, channel_messages=messages, **kwargs
        )

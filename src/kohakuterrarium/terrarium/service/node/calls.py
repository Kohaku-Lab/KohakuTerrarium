"""``node_call``, ``node_stream`` and jobs on the local, remote and multi-node service.

A caller names the creature, the graph or the node the call belongs to. On one
machine the call is a plain function call; a multi-node service finds the node.
"""

from collections.abc import AsyncIterator, Collection
from functools import partial
from typing import Any, Protocol

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.soon import ask_soon
from kohakuterrarium.terrarium.service.limited import addressed
from kohakuterrarium.terrarium.service.node.jobs import (
    MAX_WAIT_SECONDS,
    job_result,
    jobs_of,
)
from kohakuterrarium.terrarium.service.node.link import (
    pack_value,
    unpack_value,
)
from kohakuterrarium.terrarium.service.node.registry import operation, stream_handler
from kohakuterrarium.terrarium.service.node.remote import RemoteNodeStream, ask_node
from kohakuterrarium.terrarium.service.node.stream import LocalNodeStream, NodeStream
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)

STREAM_START_SECONDS = 60.0


class NodeCallsProtocol(Protocol):
    async def node_call(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Run the operation ``name`` and return its answer; a long one runs as a job."""
        ...

    async def node_stream(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
    ) -> NodeStream: ...

    async def start_job(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        about: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Start a long operation; the answer carries its ``job_id`` at once."""
        ...

    async def read_job(
        self, job_id: str, *, seen: int = 0, wait: float = 0.0
    ) -> dict[str, Any]:
        """The state of a job, at the latest after ``wait`` seconds without news."""
        ...

    async def cancel_job(self, job_id: str) -> dict[str, Any]: ...

    async def node_call_each(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        nodes: Collection[str] | None = None,
        timeout: float = 5.0,
        soon: bool = False,
    ) -> dict[str, Any]:
        """Ask every node, or ``nodes``; the answers by node, without the nodes that
        gave none. With ``soon``, for what is only read, a late node is there with what
        it said last."""
        ...


async def follow_job(
    service: NodeCallsProtocol, started: dict[str, Any]
) -> AsyncIterator[dict[str, Any]]:
    """Every new state of a job, the finished one last."""
    state = started
    while True:
        yield state
        if state["state"] != "running":
            return
        state = await service.read_job(
            state["job_id"], seen=state["version"], wait=MAX_WAIT_SECONDS
        )


async def finish_job(service: NodeCallsProtocol, started: dict[str, Any]) -> Any:
    """Wait for a job and return its result; leaving early does not stop the job."""
    state = started
    async for state in follow_job(service, started):
        pass
    return job_result(state)


async def hear_job(
    service: NodeCallsProtocol, started: dict[str, Any]
) -> dict[str, Any]:
    """The finished state of a job; the phases it tells of are passed on until then."""
    state = started
    async for state in follow_job(service, started):
        if state["progress"]:
            report_progress(**state["progress"])
    return state


def _split_job_id(job_id: str) -> tuple[str, str]:
    node, _, number = job_id.rpartition(".")
    if not node or not number:
        raise NotFoundError(f"job {job_id!r} not found")
    return node, number


class OwnJobsMixin:
    """The jobs that run in this process, kept by ``_jobs_owner``."""

    @property
    def _jobs_owner(self) -> Any:
        """What the jobs live as long as."""
        return self

    async def start_job(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        about: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        self._check_node(node)
        found = operation(name)
        if not found.job:
            raise InvalidRequestError(f"{name!r} does not run as a job")
        job = jobs_of(self._jobs_owner).start(self, found, dict(args or {}), about)
        return self._job_state(job)

    async def read_job(
        self, job_id: str, *, seen: int = 0, wait: float = 0.0
    ) -> dict[str, Any]:
        job = self._job(job_id)
        await job.wait(seen, min(wait, MAX_WAIT_SECONDS))
        return self._job_state(job)

    async def cancel_job(self, job_id: str) -> dict[str, Any]:
        job = self._job(job_id)
        return self._job_state(await jobs_of(self._jobs_owner).cancel(job.job_id))

    def _job(self, job_id: str):
        node, number = _split_job_id(job_id)
        self._check_node(node)
        return jobs_of(self._jobs_owner).get(number)

    def _job_state(self, job: Any, *, with_result: bool = True) -> dict[str, Any]:
        state = job.snapshot(with_result=with_result)
        return {**state, "job_id": f"{self.node_id}.{job.job_id}"}

    def _check_node(self, node: str | None) -> None:
        if node is not None and node != self.node_id:
            raise NotFoundError(f"node {node!r} is not connected")


class LocalNodeCallsMixin(OwnJobsMixin):
    """Runs operations on this service's own engine."""

    @property
    def _jobs_owner(self) -> Any:
        return self._engine

    @property
    def files_node(self) -> str | None:
        """The node that writes to this machine's session folder: this one."""
        return self._node_id

    async def node_call(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        self._check_node(node)
        found = operation(name)
        if found.job:
            return await finish_job(self, await self.start_job(name, args))
        return await found.run(self, **(args or {}))

    async def node_stream(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
    ) -> NodeStream:
        self._check_node(node)
        return await LocalNodeStream.open(stream_handler(name), self, dict(args or {}))

    async def node_call_each(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        nodes: Collection[str] | None = None,
        timeout: float = 5.0,
        soon: bool = False,
    ) -> dict[str, Any]:
        return {self._node_id: await self.node_call(name, args)}

    async def list_jobs_of_node(self) -> list[dict[str, Any]]:
        return [
            self._job_state(job, with_result=False)
            for job in jobs_of(self._engine).list()
        ]


class RemoteNodeCallsMixin:
    """Sends calls to one node over its link."""

    files_node: str | None = None

    async def node_call_each(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        nodes: Collection[str] | None = None,
        timeout: float = 5.0,
        soon: bool = False,
    ) -> dict[str, Any]:
        answer = await self.node_call(name, args, timeout=timeout)
        return {self._target_node: answer}

    async def node_call(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        reply = await self._node_request(
            "call", {"name": name, **_packed(args, creature)}, timeout=timeout
        )
        if "job" in reply:
            return await finish_job(self, self.named(reply["job"]))
        return unpack_value(reply["result"])

    async def node_stream(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
    ) -> NodeStream:
        return await RemoteNodeStream.open(
            self._sender,
            self._demux,
            self._target_node,
            {"name": name, **_packed(args, creature)},
            timeout=STREAM_START_SECONDS,
        )

    async def start_job(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        about: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        body = {"name": name, "about": about or {}, **_packed(args, creature)}
        return self.named((await self._node_request("job_start", body))["job"])

    async def read_job(
        self, job_id: str, *, seen: int = 0, wait: float = 0.0
    ) -> dict[str, Any]:
        body = {"number": _split_job_id(job_id)[1], "seen": seen, "wait": wait}
        return self.named((await self._node_request("job_read", body))["job"])

    async def cancel_job(self, job_id: str) -> dict[str, Any]:
        body = {"number": _split_job_id(job_id)[1]}
        return self.named((await self._node_request("job_cancel", body))["job"])

    async def list_jobs_of_node(self) -> list[dict[str, Any]]:
        reply = await self._node_request("job_list", {})
        return [self.named(job) for job in reply["jobs"]]

    def named(self, job: dict[str, Any]) -> dict[str, Any]:
        """The job with the name this side knows the node by."""
        number = job["job_id"].rpartition(".")[2]
        named = {**job, "job_id": f"{self._target_node}.{number}"}
        if "result" in named:
            named["result"] = unpack_value(named["result"])
        return named

    async def _node_request(
        self, kind: str, body: dict[str, Any], *, timeout: float | None = None
    ) -> dict[str, Any]:
        kind, body = addressed(self._target_node, kind, body)
        within = self._timeout if timeout is None else timeout
        return await ask_node(self._sender, self._target_node, kind, body, within)


class NodeLink(RemoteNodeCallsMixin):
    """Calls and jobs of one node, for code that has only the link to it."""

    def __init__(self, sender: Any, node: str, *, timeout: float = 30.0) -> None:
        self._sender = sender
        self._target_node = node
        self._timeout = timeout


def _packed(args: dict[str, Any] | None, creature: str | None) -> dict[str, Any]:
    return {"args": pack_value(dict(args or {})), "creature": creature}


class MultiNodeCallsMixin:
    """Finds the node a call belongs to and passes the call on."""

    @property
    def files_node(self) -> str | None:
        """The node that writes to this machine's session folder, if one does."""
        return self.node_id if self.node_id in self._remotes else None

    async def node_call_each(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        nodes: Collection[str] | None = None,
        timeout: float = 5.0,
        soon: bool = False,
    ) -> dict[str, Any]:
        asked = {
            node: partial(self.node_call, name, args, node=node, timeout=timeout)
            for node in self._remotes
            if nodes is None or node in nodes
        }
        if soon:
            what = (name, repr(args))
            answers = await ask_soon(self, [(n, what, ask) for n, ask in asked.items()])
        else:
            answers = await ask_each((node, ask()) for node, ask in asked.items())
        for node, answer in answers:
            if isinstance(answer, BaseException):
                logger.debug("node did not answer", node=node, error=str(answer))
        return {
            node: answer
            for node, answer in answers
            if not isinstance(answer, BaseException)
        }

    async def node_call(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        return await self._at_node(
            lambda service: service.node_call(
                name, args, creature=creature, timeout=timeout
            ),
            creature=creature,
            graph=graph,
            node=node,
        )

    async def node_stream(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
    ) -> NodeStream:
        return await self._at_node(
            lambda service: service.node_stream(name, args, creature=creature),
            creature=creature,
            graph=graph,
            node=node,
        )

    async def start_job(
        self,
        name: str,
        args: dict[str, Any] | None = None,
        *,
        creature: str | None = None,
        graph: str | None = None,
        node: str | None = None,
        about: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return await self._at_node(
            lambda service: service.start_job(
                name, args, creature=creature, about=about
            ),
            creature=creature,
            graph=graph,
            node=node,
        )

    async def read_job(
        self, job_id: str, *, seen: int = 0, wait: float = 0.0
    ) -> dict[str, Any]:
        node = _split_job_id(job_id)[0]
        return await self._named_node(node).read_job(job_id, seen=seen, wait=wait)

    async def cancel_job(self, job_id: str) -> dict[str, Any]:
        node = _split_job_id(job_id)[0]
        return await self._named_node(node).cancel_job(job_id)

    def _named_node(self, node: str) -> Any:
        found = self._remotes.get(node)
        if found is None:
            raise NotFoundError(f"node {node!r} is not connected")
        return found

    async def _at_node(
        self,
        call: Any,
        *,
        creature: str | None,
        graph: str | None,
        node: str | None,
    ) -> Any:
        if node is not None:
            return await call(self._named_node(node))
        if creature is not None:
            return await self._route_per_creature(creature, call)
        if graph is not None:
            return await call(self.service_for(await self._resolve_graph_home(graph)))
        raise InvalidRequestError("the call names no creature, graph or node")


__all__ = [
    "LocalNodeCallsMixin",
    "MultiNodeCallsMixin",
    "NodeCallsProtocol",
    "NodeLink",
    "RemoteNodeCallsMixin",
    "finish_job",
    "follow_job",
    "hear_job",
]

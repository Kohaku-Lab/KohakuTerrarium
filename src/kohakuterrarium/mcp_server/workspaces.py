"""Persistent registrations and lazily loaded, independently owned runtimes."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from kohakuterrarium.mcp_server.config import GlobalToolsConfig, MCPToolsConfig
from kohakuterrarium.mcp_server.registry import WorkspaceRegistry
from kohakuterrarium.mcp_server.runtime import ToolRuntime


class WorkspacePool:
    """Route each admitted call to one registration's immutable execution binding."""

    def __init__(
        self,
        config: GlobalToolsConfig,
        registry: WorkspaceRegistry,
        *,
        llm_factory=None,
    ):
        self.config = config.model_copy(deep=True)
        self.registry = registry
        self.llm_factory = llm_factory
        self.instance_id = uuid.uuid4().hex
        self._runtimes = {}
        self._loaders = {}
        self._locks = {}
        self._calls = {}
        self._requests = set()
        self._errors = {}
        self._draining = set()
        self._closed = False
        self._gone: set[str] = set()

    async def __aenter__(self):
        self.registry.read()
        return self

    async def __aexit__(self, *_):
        self._closed = True
        tasks = set(self._requests)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        runtimes = list(self._runtimes.items())
        self._draining.update(key for key, _ in runtimes)
        results = await asyncio.gather(
            *(runtime.close() for _, runtime in runtimes),
            return_exceptions=True,
        )
        for (key, _), result in zip(runtimes, results):
            if not isinstance(result, BaseException):
                self._runtimes.pop(key, None)
                self._draining.discard(key)
        for result in results:
            if isinstance(result, BaseException):
                raise result

    def _entry(self, name):
        entry = self.registry.read().get(name)
        if entry is None:
            raise ValueError(
                "Unknown workspace; call workspaces to discover registered names"
            )
        return entry

    def list(self):
        return [
            {
                **entry.model_dump(),
                "state": (
                    "draining"
                    if entry.registration_id in self._draining
                    else (
                        "ready"
                        if entry.registration_id in self._runtimes
                        else (
                            "unavailable"
                            if entry.registration_id in self._errors
                            else "unloaded"
                        )
                    )
                ),
                "error": self._errors.get(entry.registration_id),
            }
            for entry in self.registry.read().values()
        ]

    @asynccontextmanager
    async def use(self, name: str, caller: str = ""):
        """The runtime of a folder for one call; ``caller`` says whose call it is."""
        task = asyncio.current_task()
        self._requests.add(task)
        try:
            async with self._use(name) as runtime:
                if caller in self._gone:
                    raise ValueError("This client was removed")
                yield runtime
        finally:
            self._requests.discard(task)

    @asynccontextmanager
    async def _use(self, name: str):
        entry = self._entry(name)
        key = entry.registration_id
        if self._closed or key in self._draining:
            raise ValueError("Workspace is stopping")
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            if self._closed or key in self._draining:
                raise ValueError("Workspace is stopping")
            if self._entry(name).registration_id != key:
                raise ValueError(
                    "Workspace registration changed; rediscover workspaces"
                )
            if key not in self._runtimes:
                try:
                    config = MCPToolsConfig(
                        **self.config.model_dump(), workspace=Path(entry.path)
                    )
                    runtime = ToolRuntime(config, llm_factory=self.llm_factory)
                    self._loaders[key] = asyncio.current_task()
                    try:
                        await runtime.__aenter__()
                    except BaseException:
                        try:
                            await runtime.close()
                        except BaseException:
                            self._runtimes[key] = runtime
                            self._draining.add(key)
                            raise
                        raise
                    finally:
                        self._loaders.pop(key, None)
                    self._runtimes[key] = runtime
                    self._errors.pop(key, None)
                except Exception as exc:
                    self._errors[key] = str(exc)
                    raise
            runtime = self._runtimes[key]
            task = asyncio.current_task()
            self._calls.setdefault(key, set()).add(task)
        try:
            yield runtime
        finally:
            self._calls[key].discard(task)

    async def end_caller(self, caller: str) -> None:
        """End what a client runs in any folder, for one that never comes back."""
        self._gone.add(caller)
        await asyncio.gather(
            *(runtime.end_caller(caller) for runtime in self._runtimes.values())
        )

    async def remove(self, name: str, *, force: bool = False):
        entry = self._entry(name)
        key = entry.registration_id
        loader = self._loaders.get(key)
        if loader is not None and not force:
            raise ValueError("Workspace is busy loading; retry or use --force")
        if force:
            already_draining = key in self._draining
            self._draining.add(key)
            if loader is not None and not loader.done() and not already_draining:
                loader.cancel()
        async with self._locks.setdefault(key, asyncio.Lock()):
            runtime = self._runtimes.get(key)
            calls = set(self._calls.get(key, ()))
            busy = calls or (runtime and runtime.is_busy)
            if busy and not force:
                raise ValueError(
                    "Workspace is busy; finish jobs and close sessions, or use --force"
                )
            self._draining.add(key)
            try:
                for task in calls:
                    task.cancel()
                await asyncio.gather(*calls, return_exceptions=True)
                if runtime:
                    await runtime.close()
                    self._runtimes.pop(key, None)
                self.registry.remove(name, key)
                self._errors.pop(key, None)
            except BaseException:
                raise
            else:
                self._draining.discard(key)

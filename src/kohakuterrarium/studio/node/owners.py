"""UI owners that live on a creature: read their state, call them, follow their pushes."""

import json
from functools import partial
from typing import Any

from kohakuterrarium.modules.ui_owner import (
    OwnerEventBus,
    OwnerHasNoUIError,
    UICallContext,
    bind_publisher,
    has_ui,
    owner_call,
    owner_state,
    parse_owner,
    resolve_runtime_owner,
)
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

BUS = OwnerEventBus()


def _caller(service: LocalTerrariumService, context: dict[str, Any]) -> UICallContext:
    """The caller a request describes, with where its data is on this machine."""
    return UICallContext(**{**context, "account_dir": service.engine.data_dir})


def _find(service: LocalTerrariumService, context: UICallContext) -> tuple[Any, tuple]:
    """The live owner a caller means, bound to :data:`BUS`, and its key there."""
    kind, name = parse_owner(context.owner)
    agent = service.engine.get_creature(context.creature_id).agent
    instance = resolve_runtime_owner(agent, kind, name)
    if not has_ui(instance):
        raise OwnerHasNoUIError(f"{context.owner} exposes no UI interface")
    key = (id(service.engine), kind, name, context.creature_id)
    bind_publisher(instance, partial(BUS.publish, key))
    return instance, key


def as_plain_data(value: Any) -> Any:
    """What a plugin gives, as a route would answer it."""
    # Loaded late: a node process starts without the web framework.
    from fastapi.encoders import jsonable_encoder

    return jsonable_encoder(value)


@node_op("owners.state")
async def read_state(service: LocalTerrariumService, *, context: dict[str, Any]) -> Any:
    """The ``ui_state()`` of an owner."""
    caller = _caller(service, context)
    instance, _ = _find(service, caller)
    return as_plain_data(await owner_state(instance, caller))


@node_op("owners.call")
async def call(
    service: LocalTerrariumService,
    *,
    context: dict[str, Any],
    action: str,
    args: dict[str, Any],
) -> Any:
    """Run the ``ui_call(action, args)`` of an owner."""
    caller = _caller(service, context)
    instance, _ = _find(service, caller)
    return as_plain_data(await owner_call(instance, action, args, caller))


@node_stream("owners.events")
async def follow(
    service: LocalTerrariumService, port: NodePort, *, context: dict[str, Any]
) -> None:
    """Send the pushes of an owner as ``{"event", "data"}`` until the caller leaves."""
    caller = _caller(service, context)
    instance, key = _find(service, caller)
    # Reading the state once lets the owner refuse this subscriber.
    await owner_state(instance, caller)

    def deliver(event: str, data: Any) -> None:
        plain = json.loads(json.dumps(data, default=str))
        port.put_nowait({"event": event, "data": plain})

    token = BUS.subscribe(key, deliver)
    try:
        port.ready()
        while True:
            await port.receive()
    finally:
        BUS.unsubscribe(key, token)


__all__ = ["BUS", "as_plain_data", "call", "follow", "read_state"]

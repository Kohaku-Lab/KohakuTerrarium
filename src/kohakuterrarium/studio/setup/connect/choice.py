"""What a screen's answers mean: a picked source, or a way out of a problem."""

from dataclasses import replace
from typing import Any

from kohakuterrarium.studio.setup.connect.request import ConnectRequest

# actions that open a page, and actions that only say something
PAGES = ("key_page", "billing_page", "program_page")
INFORM = ("set_proxy", "certificate", "pull_model", "copy_command")


def request_for(
    source: dict[str, Any],
    *,
    value: str = "",
    key: str = "",
    api: str = "",
    same_computer: bool = False,
) -> ConnectRequest:
    """The request for a source the user picked.

    ``value`` is the typed key or address; ``key`` and ``api`` go with an address.
    """
    match source["kind"]:
        case "key":
            return ConnectRequest("key", key=value)
        case "address":
            return ConnectRequest("server", base_url=value, key=key, api=api)
        case "server":
            return ConnectRequest(
                "server", source["provider"], base_url=source["base_url"]
            )
    return ConnectRequest(
        source["kind"], source["provider"], same_computer=same_computer
    )


def finishing(row: dict[str, Any], *, same_computer: bool = False) -> ConnectRequest:
    """What goes on with ``row``, a program among what KT installs, until a model answers."""
    return ConnectRequest(
        kind="program", provider=row["id"], same_computer=same_computer
    )


def described(source: dict[str, Any]) -> str:
    """What picking ``source`` does, in one text for a list."""
    detail = source["detail"]["text"]
    between = "" if detail.endswith("。") else " "
    if source.get("usable"):
        if not source["installs"]:
            return f"{detail}{between}{source['terms']}"
        stop = ". " if between else "。"
        return f"{detail}{between}{source['button']}{stop}{source['terms']}"
    return f"{detail}{between}{source['note']}" if source.get("note") else detail


def changed(
    request: ConnectRequest,
    action: str,
    value: str = "",
    given: dict[str, Any] | None = None,
) -> ConnectRequest:
    """The next request after an action of a problem; ``value`` is its answer, and
    ``given`` the fields that the action, or the list of models, sets."""
    return replace(_answered(request, action, value), **(given or {}))


def _answered(request: ConnectRequest, action: str, value: str) -> ConnectRequest:
    match action:
        case "edit_key":
            kind = "server" if request.kind == "server" else "key"
            return replace(request, kind=kind, key=value)
        case "edit_address":
            return replace(request, base_url=value, provider="")
        case "choose_model":
            return replace(request, model=value)
        case "choose_provider":
            return replace(request, provider=value)
    return request


__all__ = ["INFORM", "PAGES", "changed", "described", "finishing", "request_for"]

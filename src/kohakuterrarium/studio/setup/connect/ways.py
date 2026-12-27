"""What leads on from a failure, for the way the user came."""

from dataclasses import replace
from typing import Any

from kohakuterrarium.llm.profiles import companies as providers, login_consent
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.problems import (
    Problem,
    SetupProblem,
    action,
    explain,
    problem,
)

BROWSER, CODE, PASTE = "browser", "code", "paste"
# The page is shown again, and the person copies the address at which it ends.
_BY_BROWSER = action("by_browser", set={"way": PASTE})
# How the login that another application keeps is renewed.
_COMMANDS = {
    login_consent.GROK_CLI: "grok login",
    login_consent.OPENCODE: "opencode auth login",
}
# An answer to the exchange that says more than that the sign-in failed.
_SAYS_WHY = ("region", "kept_out", "no_access", "rate_limited", "service_down")


def sign_in_problem(failed: Exception, provider: str, way: str) -> SetupProblem:
    """Why the sign-in with ``provider`` by ``way`` gave no login, and what helps."""
    name = providers.info(provider).name
    kind = getattr(failed, "kind", "")
    if isinstance(failed, TimeoutError):
        if way == CODE:
            others = [_BY_BROWSER] if provider == "codex" else []
            return problem("code_expired", "new_code", *others, "other_way")
        return _failed("late", name, "retry")
    if kind in ("unreachable", "refused"):
        found = explain(failed, provider=provider, signed_in=True)
        if found.id == "unreachable" and way != CODE:
            return SetupProblem(_past_the_browser(found))
        if kind == "unreachable" or found.id in _SAYS_WHY:
            return SetupProblem(found)
        failure = _failed(kind, name, "retry").problem
        return SetupProblem(replace(failure, said=found.said))
    if kind == "no_access":
        ways = (action("new_code", says="other_account"), "other_way")
        said = getattr(failed, "detail", "")
        found = problem("no_access", *ways, provider=name).problem
        return SetupProblem(replace(found, said=said))
    if kind == "code_off":
        return _failed(kind, name, _BY_BROWSER)
    if not isinstance(failed, SignInFailed):
        return SetupProblem(explain(failed, provider=provider))
    return _failed(kind, name, "retry", detail=failed.detail)


def _failed(kind: str, name: str, first: Any, *, detail: str = "") -> SetupProblem:
    return problem(
        "sign_in_failed",
        first,
        "other_way",
        cause=f"cause_{kind}",
        detail=detail,
        provider=name,
    )


def _past_the_browser(found: Problem) -> Problem:
    """The browser of the person reached the service and KT did not."""
    if found.values.get("proxy"):
        return found
    first = [entry for entry in found.actions if entry["id"] == "set_proxy"]
    rest = [entry for entry in found.actions if entry["id"] != "set_proxy"]
    return replace(found, cause="cause_browser", actions=(*first, *rest))


def fitted(
    found: Problem,
    request: ConnectRequest,
    *,
    signed_in: bool = False,
    models: list[str] | None = None,
) -> Problem:
    """``found`` with the actions of who sent ``request``.

    ``signed_in`` is a sign-in that this attempt has, so the next one asks for none;
    ``models`` are the names to choose from.
    """
    actions: list[dict[str, Any]] = []
    for entry in found.actions:
        match entry["id"]:
            case "edit_address" if request.kind == "key":
                # KT knows where the company answers.
                continue
            case "new_code":
                actions += _sign_in(entry, request)
                continue
            case "choose_model" if "models" not in entry:
                if models:
                    entry = {**entry, "models": models}
                else:
                    entry = {**entry, "says": "type_model"}
            case "edit_key" if found.id == "key_rejected":
                actions.append(entry)
                actions += _other_company(request)
                continue
        goes_on = signed_in and entry["id"] in ("retry", "choose_model")
        actions.append(kept(entry) if goes_on else entry)
    return replace(found, actions=tuple(actions))


def kept(entry: dict[str, Any]) -> dict[str, Any]:
    """``entry`` with the sign-in that is there already."""
    return {**entry, "set": {**entry.get("set", {}), "signed_in": True}}


def _sign_in(entry: dict[str, Any], request: ConnectRequest) -> list[dict[str, Any]]:
    """How to sign in again where the login of ``request`` comes from."""
    if command := _COMMANDS.get(request.kind):
        return [action("copy_command", command=command), action("retry")]
    if request.kind == login_consent.CODEX_CLI:
        return [{**entry, "set": {"kind": "codex", "provider": "codex"}}]
    return [{**entry, "set": {"signed_in": False}}]


def _other_company(request: ConnectRequest) -> list[dict[str, Any]]:
    """The companies to choose from for a key that does not tell whose it is."""
    if request.base_url or providers.provider_of_key(request.key.strip()):
        return []
    names = [
        {"id": name, "name": providers.info(name).name}
        for name in providers.KEY_PROVIDERS
        if name != request.provider
    ]
    return [action("choose_provider", says="other_company", providers=names)]


__all__ = [
    "BROWSER",
    "CODE",
    "PASTE",
    "fitted",
    "kept",
    "sign_in_problem",
]

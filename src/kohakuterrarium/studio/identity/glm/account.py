"""GLM Coding Plan account: what is left of its quota, and its reset cards.

Asks the service of the key itself, Zhipu (``open.bigmodel.cn``) or Z.ai
(``api.z.ai``), as its usage page does; no request goes to a model. The service
answers a refusal with HTTP 200 too, so the body decides.

The ``transport`` of each function is for tests.
"""

import math
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.plan_windows import Window
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.outside.clients import async_client

httpx = deferred_module("httpx")

HOSTS = ("open.bigmodel.cn", "api.z.ai")
# Where the keys of a Coding Plan are used; the other addresses take any key.
_PLAN_PATHS = ("/api/anthropic", "/api/coding/")

QUOTA_PATH = "/api/monitor/usage/quota/limit"
CARDS_PATH = "/api/biz/customer-package-reset/list"
USE_PATH = "/api/biz/customer-package-reset/use"

QUOTA_TIMEOUT = 5.0
CARDS_TIMEOUT = 5.0
USE_TIMEOUT = 20.0

_HOURS, _WEEKS = 3, 6
_FIVE_HOURS, _WEEK = 300, 10080
_NO_PLAN = "1113"
_TEAM = {"type": "2"}
_BEIJING = timezone(timedelta(hours=8))

# kind of a card -> (its list in the answer, how ``use`` names it)
KINDS = {"five_hour": ("fiveHourResets", "FIVE_HOUR"), "week": ("weekResets", "WEEK")}


class GlmRefusedError(KTError):
    """The service refused a request, in its own words."""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ResetCard:
    """A card that refills the quota of a ``kind``: ``five_hour``, or ``week`` for both.

    ``expires_at`` is None when the service does not say it.
    """

    kind: str
    record_id: int | str
    grant_type: str
    expires_at: float | None = None

    @property
    def id(self) -> str:
        return f"{self.kind}:{self.grant_type}:{self.record_id}"

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "expires_at": self.expires_at}


def root_of(base_url: str) -> str:
    """Where the account of a Coding Plan is asked; empty when ``base_url`` is of none."""
    address = urlsplit((base_url or "").strip())
    path = address.path.rstrip("/") + "/"
    if address.scheme != "https" or address.hostname not in HOSTS:
        return ""
    if not any(path.startswith(one.rstrip("/") + "/") for one in _PLAN_PATHS):
        return ""
    return f"https://{address.hostname}"


async def fetch_windows(
    root: str, key: str, *, transport: "httpx.AsyncBaseTransport | None" = None
) -> tuple[list[Window], bool]:
    """The limits of the plan of ``key``, and whether it is the plan of a team.

    None at all when the key has no plan. Raises :class:`GlmRefusedError`.
    """
    async with async_client(transport=transport, timeout=QUOTA_TIMEOUT) as client:
        ask = {"url": root + QUOTA_PATH, "headers": _headers(key)}
        refused = None
        try:
            own = _windows(_data(await client.get(**ask)))
        except GlmRefusedError as error:
            own, refused = [], error
        if own:
            return own, False
        try:
            team = _windows(_data(await client.get(**ask, params=_TEAM)))
        except (GlmRefusedError, httpx.HTTPError):
            team = []
    if refused is not None and refused.code != _NO_PLAN and not team:
        raise refused
    return team, bool(team)


async def list_cards(
    root: str, key: str, *, transport: "httpx.AsyncBaseTransport | None" = None
) -> list[ResetCard]:
    """The cards that can be used now, the one that expires first at the front."""
    async with async_client(transport=transport, timeout=CARDS_TIMEOUT) as client:
        answer = await client.get(
            root + CARDS_PATH,
            headers=_headers(key),
            params={"targetType": "PERSONAL"},
        )
    data = _data(answer)
    now = time.time()
    cards = [
        card
        for kind, (listed, _) in KINDS.items()
        for entry in _list(data.get(listed))
        if (card := _card(kind, entry)) is not None
        and (card.expires_at is None or card.expires_at > now)
    ]
    return sorted(cards, key=lambda card: card.expires_at or math.inf)


async def use_card(
    root: str,
    key: str,
    card: ResetCard,
    *,
    transport: "httpx.AsyncBaseTransport | None" = None,
) -> None:
    """Use up ``card``, which nothing gives back.

    Raises :class:`GlmRefusedError` when the service did not take it. After any other
    error but a failed connection the card may be used all the same.
    """
    body = {
        "targetType": "PERSONAL",
        "resetType": KINDS[card.kind][1],
        "recordId": card.record_id,
        "grantType": card.grant_type,
        "requestId": str(uuid.uuid4()),
    }
    async with async_client(transport=transport, timeout=USE_TIMEOUT) as client:
        answer = await client.post(root + USE_PATH, headers=_headers(key), json=body)
    told = _body(answer)
    if told.get("success") is not True and str(told.get("code")) != "200":
        raise ValueError("the answer does not say that the card was used")


def _headers(key: str) -> dict[str, str]:
    # The bare key: these addresses do not take it as a bearer token.
    return {"Authorization": key, "Accept": "application/json"}


def _body(answer: "httpx.Response") -> dict[str, Any]:
    """What was answered. Raises :class:`GlmRefusedError` for a refusal, and what
    ``httpx`` or the reading of JSON raises for anything unclear."""
    if answer.status_code >= 500:
        answer.raise_for_status()
    try:
        body = answer.json()
    except ValueError:
        answer.raise_for_status()
        raise
    if not isinstance(body, dict):
        raise ValueError("the answer is no object")
    fault = body.get("error") if isinstance(body.get("error"), dict) else {}
    code = str(body.get("code") or fault.get("code") or "")
    good = body.get("success") is not False and code in ("", "0", "200") and not fault
    if not good or answer.status_code >= 400:
        said = body.get("msg") or body.get("message") or fault.get("message")
        raise GlmRefusedError(str(said or f"HTTP {answer.status_code}"), code)
    return body


def _data(answer: "httpx.Response") -> dict[str, Any]:
    data = _body(answer).get("data")
    return data if isinstance(data, dict) else {}


def _windows(data: dict[str, Any]) -> list[Window]:
    found = []
    for limit in _list(data.get("limits")):
        # A TIME_LIMIT counts calls of tools and stops no model; a whole of 0 is no limit.
        if limit.get("type") == "TIME_LIMIT" or limit.get("usage") == 0:
            continue
        used = _used(limit)
        if used is None:
            continue
        resets = _number(limit.get("nextResetTime"))
        found.append(
            Window("", used, resets / 1000 if resets else None, _minutes(limit))
        )
    return found


def _used(limit: dict[str, Any]) -> float | None:
    percent = _number(limit.get("percentage"))
    if percent is not None:
        return max(0.0, percent)
    whole, spent = _number(limit.get("usage")), _number(limit.get("currentValue"))
    if not whole or spent is None:
        return None
    return max(0.0, 100 * spent / whole)


def _minutes(limit: dict[str, Any]) -> float | None:
    match limit.get("unit"):
        case 3:
            hours = _number(limit.get("number"))
            return hours * 60 if hours else _FIVE_HOURS
        case 6:
            return _WEEK
    return None


def _card(kind: str, entry: dict[str, Any]) -> ResetCard | None:
    record = entry.get("recordId")
    if entry.get("available") is not True or isinstance(record, bool):
        return None
    if not isinstance(record, (int, str)) or record == "":
        return None
    grant = str(entry.get("grantType") or "DIRECT")
    return ResetCard(kind, record, grant, _time(entry.get("expireTime")))


def _time(value: Any) -> float | None:
    """A time as the service gives it: text of Beijing, or seconds or milliseconds."""
    if isinstance(value, str):
        try:
            when = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
        return (when if when.tzinfo else when.replace(tzinfo=_BEIJING)).timestamp()
    number = _number(value)
    if not number:
        return None
    return number / 1000 if number > 1e12 else number


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def _list(value: Any) -> list[dict[str, Any]]:
    return (
        [one for one in value if isinstance(one, dict)]
        if isinstance(value, list)
        else []
    )


__all__ = [
    "GlmRefusedError",
    "ResetCard",
    "fetch_windows",
    "list_cards",
    "root_of",
    "use_card",
]

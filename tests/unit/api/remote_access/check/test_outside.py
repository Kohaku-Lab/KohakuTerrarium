"""KT's own attempt to get in: only the gate's signed refusal counts as closed."""

import httpx
import pytest

from kohakuterrarium.api.remote_access.check.outside import try_to_get_in
from kohakuterrarium.api.remote_access.entrance.gate import CHECK_HEADER, PROOF_HEADER

ORIGIN = "https://kt.example"


def _proof(check: str) -> str:
    return f"signed {check}"


def _refusal(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        401, headers={PROOF_HEADER: _proof(request.headers[CHECK_HEADER])}
    )


async def _try(answer):
    asked = []

    def handle(request):
        asked.append(request)
        return answer(request)

    outcome = await try_to_get_in(ORIGIN, _proof, httpx.MockTransport(handle))
    return outcome, asked


async def test_every_attempt_refused_by_the_gate_is_blocked():
    outcome, asked = await _try(_refusal)
    assert outcome == "blocked"
    assert [r.url.path for r in asked] == [
        "/",
        "/api/sessions/active",
        "/api/settings/keys",
        "/ws/runtime/graph",
    ]
    assert asked[2].headers["x-forwarded-for"] == "127.0.0.1"
    assert asked[3].headers["upgrade"] == "websocket"
    checks = {r.headers[CHECK_HEADER] for r in asked}
    assert len(checks) == len(asked)


@pytest.mark.parametrize(
    "path", ["/", "/api/sessions/active", "/api/settings/keys", "/ws/runtime/graph"]
)
@pytest.mark.parametrize("status", [101, 200, 204, 302])
async def test_one_open_door_is_open(path, status):
    outcome, _ = await _try(
        lambda r: httpx.Response(status) if r.url.path == path else _refusal(r)
    )
    assert outcome == "open"


LOGIN = "https://team.cloudflareaccess.com/cdn-cgi/access/login/kt.example?kid=1"


@pytest.mark.parametrize(
    "location, outcome",
    [
        (LOGIN, "blocked"),
        (LOGIN.replace("https:", "http:"), "open"),
        (
            LOGIN.replace("team.cloudflareaccess.com", "cloudflareaccess.com.evil"),
            "open",
        ),
        ("https://team.cloudflareaccess.com/elsewhere", "open"),
        ("https://kt.example/start", "open"),
    ],
)
async def test_the_login_of_cloudflare_access_keeps_a_stranger_out(location, outcome):
    """Its application may leave the agents' paths and the rest to the gate."""

    def answer(request):
        if request.url.path == "/":
            return _refusal(request)
        return httpx.Response(302, headers={"Location": location})

    assert (await _try(answer))[0] == outcome


@pytest.mark.parametrize("status", [401, 403, 404, 502, 530])
async def test_a_refusal_nobody_signed_proves_nothing(status):
    outcome, _ = await _try(lambda r: httpx.Response(status))
    assert outcome == "unreachable"
    forged = {PROOF_HEADER: "signed something else"}
    outcome, _ = await _try(lambda r: httpx.Response(status, headers=forged))
    assert outcome == "unreachable"


async def test_no_answer_is_unreachable_and_a_later_open_door_still_counts():
    def down(request):
        raise httpx.ConnectError("no route")

    assert (await _try(down))[0] == "unreachable"

    def half(request):
        if request.url.path == "/ws/runtime/graph":
            return httpx.Response(101)
        raise httpx.ConnectError("no route")

    assert (await _try(half))[0] == "open"

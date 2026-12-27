"""Which answers of a public address mean that it leads to this KT."""

import httpx
import pytest

from kohakuterrarium.api.remote_access.entrance.gate import CHECK_HEADER, PROOF_HEADER
from kohakuterrarium.api.remote_access.reached import leads_here

LOGIN = "https://team.cloudflareaccess.com/cdn-cgi/access/login/kt.example?kid=1"
FACTS = "https://kt.example/.well-known/cloudflare-access-protected-resource/"


def _proof(check: str) -> str:
    return f"signed {check}"


def _signed(request):
    signed = _proof(request.headers[CHECK_HEADER])
    return httpx.Response(401, headers={PROOF_HEADER: signed})


def _login(location=LOGIN):
    return lambda _: httpx.Response(302, headers={"Location": location})


def _managed(facts=FACTS):
    said = 'Bearer realm="OAuth", error="invalid_token", '
    said += f'error_description="Missing or invalid access token", resource_metadata="{facts}"'
    return lambda _: httpx.Response(401, headers={"WWW-Authenticate": said})


def _other(status, **headers):
    return lambda _: httpx.Response(status, headers=headers)


def _down(_):
    raise httpx.ConnectError("no route")


@pytest.mark.parametrize(
    "answer, here",
    [
        (_signed, True),
        # A login that the user put in front of their own domain.
        (_login(), True),
        (_managed(), True),
        (_login("https://kt.example/start"), False),
        (_login("/cdn-cgi/access/login/kt.example"), False),
        (_login("https://team.cloudflareaccess.com/elsewhere"), False),
        (_login(LOGIN.replace("https:", "http:")), False),
        (_login(LOGIN.replace("access.com", "access.com.evil.example")), False),
        (_login(LOGIN.replace("team.", "evil-")), False),
        (_login("https://[broken"), False),
        # The sign-in of another server says nothing about this one.
        (_managed(FACTS.replace("kt.example", "other.example")), False),
        (_managed("https://kt.example/.well-known/other"), False),
        # Somebody else answers, or the company of the tunnel does.
        *((_other(status), False) for status in (200, 204, 401, 403, 404, 502, 530)),
        (_other(401, **{PROOF_HEADER: "signed something else"}), False),
        (_down, False),
    ],
)
async def test_only_the_gate_or_its_login_counts_as_here(answer, here):
    transport = httpx.MockTransport(answer)
    assert await leads_here("https://kt.example", _proof, transport) is here

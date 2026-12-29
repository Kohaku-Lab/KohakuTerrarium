"""The local address a browser comes back to: what it accepts and what it answers."""

import asyncio
import time

import pytest

from kohakuterrarium.llm.sign_in.callback import Callback
from kohakuterrarium.llm.sign_in.failure import NoCallbackPort, SignInFailed
from tests.helpers.logins.fake_codex_issuer import occupied, visit
from tests.helpers.network.ports import free_port, free_ports


class _SignIn:
    """A sign-in that runs; ``back`` is where the browser goes afterwards."""

    def __init__(self, *, ports=(0,), seconds=20.0):
        self.events: list[str] = []
        self.hold = asyncio.Event()
        self.hold.set()
        self.error: Exception | None = None
        self._back = asyncio.get_running_loop().create_future()
        callback = Callback("Service", "the-state", ports=ports)
        self.task = asyncio.create_task(
            callback.complete(self._show, self._exchange, seconds)
        )

    async def _show(self, back):
        self._back.set_result(back)

    async def _exchange(self, code, back):
        self.events.append(f"exchange {code}")
        await self.hold.wait()
        if self.error:
            raise self.error
        self.events.append("saved")
        return f"login of {code}"

    async def visit(self, query, language="en"):
        back = await asyncio.wait_for(asyncio.shield(self._back), 30)
        result = await asyncio.to_thread(visit, f"{back}{query}", language)
        self.events.append(f"page {result[0]}")
        return result


async def test_the_success_page_comes_only_after_the_exchange():
    sign_in = _SignIn()
    sign_in.hold.clear()
    browser = asyncio.create_task(sign_in.visit("?code=c&state=the-state", "de"))
    while not sign_in.events:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    assert not browser.done()
    sign_in.hold.set()
    status, html = await browser
    assert status == 200 and "Du bist angemeldet" in html
    assert await asyncio.wait_for(sign_in.task, 30) == "login of c"
    assert sign_in.events == ["exchange c", "saved", "page 200"]


async def test_a_failed_exchange_gives_a_failure_page():
    sign_in = _SignIn()
    sign_in.error = SignInFailed("refused", "HTTP 400: used", service="Service")
    status, html = await sign_in.visit("?code=c&state=the-state")
    assert status == 400
    assert "You are signed in" not in html
    assert "Service did not accept the sign-in." in html and "HTTP 400: used" in html
    with pytest.raises(SignInFailed, match="did not accept.*HTTP 400: used"):
        await asyncio.wait_for(sign_in.task, 30)


@pytest.mark.parametrize(
    "query, kind, said",
    [
        ("error=access_denied&error_description=No+thanks", "denied", "No thanks"),
        ("error=access_denied&code=c", "denied", "access_denied"),
        ("error=access_denied&error_description=missing_codex_entitlement",)
        + ("no_access", "may not use Service"),
        ("", "no_code", "incomplete"),
    ],
)
async def test_an_answer_without_a_login_ends_the_sign_in(query, kind, said):
    sign_in = _SignIn()
    status, html = await sign_in.visit(f"?state=the-state&{query}")
    assert status == 400 and said in html and "The sign-in did not work" in html
    with pytest.raises(SignInFailed) as failed:
        await asyncio.wait_for(sign_in.task, 30)
    assert failed.value.kind == kind
    assert not any(event.startswith("exchange") for event in sign_in.events)


async def test_an_answer_of_another_sign_in_changes_nothing():
    sign_in = _SignIn()
    for query in ("?code=c&state=other", "?code=c", "?error=denied&state=", ""):
        status, html = await sign_in.visit(query)
        assert status == 400 and "from an earlier sign-in" in html
    assert (await sign_in.visit("/favicon.ico"))[0] == 404
    assert not sign_in.task.done()
    # ChatGPT may append to the state
    status, _ = await sign_in.visit("?code=mine&state=the-state.onboarding=x")
    assert status == 200
    assert await asyncio.wait_for(sign_in.task, 30) == "login of mine"


async def test_a_page_loaded_twice_is_exchanged_once():
    sign_in = _SignIn()
    sign_in.hold.clear()
    pages = [
        asyncio.create_task(sign_in.visit("?code=c&state=the-state")) for _ in range(2)
    ]
    await asyncio.sleep(0.2)
    sign_in.hold.set()
    assert [status for status, _ in await asyncio.gather(*pages)] == [200, 200]
    await asyncio.wait_for(sign_in.task, 30)
    assert sign_in.events.count("exchange c") == 1


@pytest.mark.parametrize(("error", "status"), [("", 200), ("used", 400)])
async def test_a_page_loaded_again_after_the_end_says_the_same(error, status):
    """Until the next sign-in, which gets the port."""
    port = free_port()
    sign_in = _SignIn(ports=(port,))
    if error:
        sign_in.error = SignInFailed("refused", error, service="Service")
    first = await sign_in.visit("?code=c&state=the-state")
    await asyncio.gather(sign_in.task, return_exceptions=True)
    assert first[0] == status
    assert await sign_in.visit("?code=c&state=the-state") == first
    assert sign_in.events.count("exchange c") == 1
    following = _SignIn(ports=(port,))
    assert (await following.visit("?code=n&state=the-state"))[0] == 200
    assert await asyncio.wait_for(following.task, 30) == "login of n"


async def test_a_connection_opened_ahead_does_not_hold_up_the_end():
    port = free_port()
    sign_in = _SignIn(ports=(port,))
    await asyncio.sleep(0)
    async with asyncio.timeout(30):
        while True:
            try:
                _, idle = await asyncio.open_connection("127.0.0.1", port)
                break
            except OSError:
                await asyncio.sleep(0.01)
    await sign_in.visit("?code=c&state=the-state")
    begun = time.monotonic()
    await sign_in.task
    assert time.monotonic() - begun < 10
    idle.close()


async def test_cancelling_frees_the_port():
    port = free_port()
    sign_in = _SignIn(ports=(port,))
    assert (await sign_in.visit("/other"))[0] == 404
    sign_in.task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(sign_in.task, 30)
    with occupied(port):
        pass


async def test_the_next_port_takes_over_and_none_left_is_said():
    ports = free_ports(2)
    first = _SignIn(ports=ports)
    await first.visit("/other")
    second = _SignIn(ports=ports)
    await second.visit("?code=c&state=the-state")
    assert await asyncio.wait_for(second.task, 30) == "login of c"
    third = _SignIn(ports=ports[:1])
    with pytest.raises(NoCallbackPort):
        await asyncio.wait_for(third.task, 30)
    assert not third._back.done()
    first.task.cancel()
    await asyncio.gather(first.task, return_exceptions=True)


async def test_nobody_coming_back_ends_it():
    sign_in = _SignIn(seconds=0.05)
    with pytest.raises(TimeoutError, match="Nobody finished"):
        await sign_in.task

"""How a tool reaches the browser of its agent."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.browser.access import BROWSER_SERVICE, agent_session
from kohakuterrarium.browser.errors import BrowserUnavailableError


class Access:
    """A published access point whose gates refuse."""

    session = None

    async def prepare(self, context):
        raise BrowserUnavailableError("the sandbox refuses the browser")


@pytest.mark.parametrize(
    "services",
    [None, {}, {"network_policy": object()}, {BROWSER_SERVICE: "not a service"}],
    ids=["none", "empty", "others", "something_else"],
)
async def test_no_published_browser_reads_as_none(services):
    assert await agent_session(SimpleNamespace(runtime_services=services)) is None


async def test_a_refusal_of_the_gates_is_raised_not_swallowed():
    context = SimpleNamespace(runtime_services={BROWSER_SERVICE: Access()})
    with pytest.raises(BrowserUnavailableError, match="sandbox refuses"):
        await agent_session(context)

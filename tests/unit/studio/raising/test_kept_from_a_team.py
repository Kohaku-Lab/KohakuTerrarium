"""A creature of a team on two machines is kept as one of the user's own."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.node.sessions.here import ask_here
from tests.helpers.machines.host_and_worker import host_and_worker


@pytest.mark.timeout(60)
async def test_one_that_runs_here_is_kept_and_one_elsewhere_says_why_not(
    tmp_path, monkeypatch
):
    """Fault: the session has the id of another part, and nothing was found under it."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        far = await one.service.add_creature(AgentConfig(name="far"), on_node="w1")
        lead = await one.service.add_creature(AgentConfig(name="lead"))
        await one.service.connect(far.creature_id, lead.creature_id, channel="plan")
        (tmp_path / "own").mkdir()
        where = {"session_id": far.graph_id, "workspace": str(tmp_path / "own")}
        made = await ask_here(
            one.service, "raising.creature_from", creature_id=lead.creature_id, **where
        )
        assert (tmp_path / "own" / "creatures" / made["name"] / "config.yaml").exists()
        with pytest.raises(NotFoundError, match="another machine"):
            await ask_here(
                one.service,
                "raising.creature_from",
                creature_id=far.creature_id,
                **where,
            )

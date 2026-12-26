"""Which saved run of a sub-agent a reader gets."""

from contextlib import closing
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.service.subagent_conversations import (
    read_subagent_conversation,
)

FIRST, SECOND, OTHER = (f"agent_explore_{end * 8}" for end in "123")


@pytest.mark.parametrize(
    "jobs, which, run",
    [
        ([FIRST, SECOND], {"job_id": FIRST}, 0),
        # A line of an older chat has the name alone.
        ([FIRST, SECOND], {"name": "explore"}, 1),
        # A run saved by an older KT does not say of which job it is.
        ([None], {"job_id": OTHER}, 0),
        ([None, None], {"job_id": OTHER}, None),
    ],
)
def test_a_saved_run_is_the_one_that_was_meant(tmp_path, jobs, which, run):
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        store.init_meta("s", "agent", "", "", ["ann"])
        for number, job in enumerate(jobs):
            said = [{"role": "assistant", "content": f"answer {number}"}]
            meta = {"turns": 1, **({"job_id": job} if job else {})}
            assert store.next_subagent_run("ann", "explore") == number
            store.save_subagent("ann", "explore", number, meta, said)
        agent = SimpleNamespace(config=SimpleNamespace(name="ann"), session_store=store)
        if run is None:
            with pytest.raises(ConflictError):
                read_subagent_conversation(agent, "s", "ann", **which)
            return
        shown = read_subagent_conversation(agent, "s", "ann", **which)
        assert [one["content"] for one in shown["messages"]] == [f"answer {run}"]

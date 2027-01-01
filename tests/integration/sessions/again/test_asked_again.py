"""What a session that is open must ask again at each step, and never knows by heart."""

import json
from pathlib import Path

from kohakuterrarium.core.config.secrets.given import give
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.own.parts import OWN_PARTS, sealed_in
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.config_dir import OWN_SESSIONS, config_path

WORD = "Sesame-Open-Now"


def _member(name: str) -> AgentConfig:
    return AgentConfig(
        name=name,
        system_prompt="You keep the door.",
        mcp_servers=[
            {"name": "door", "command": "no-such-program", "args": ["--say", WORD]}
        ],
    )


async def _joins(engine: Terrarium, name: str, graph: str | None = None) -> str:
    made = await engine.add_creature(
        _member(name), graph=graph, llm=ScriptedLLM(), io="headless"
    )
    return made.graph_id


async def test_a_session_hears_of_a_new_secret_and_of_a_new_key(tmp_path: Path):
    """A team is saved, the user says that a word of its configs is a secret, and another
    KT of this home makes the key anew: with the next member the session has neither the
    word nor only seals of the former key."""
    engine = Terrarium(session_dir=tmp_path / "sessions")
    try:
        graph = await _joins(engine, "ann")
        meta = engine._session_stores[graph].meta
        assert WORD in json.dumps(meta[MANIFEST_KEY])

        give("DOOR", WORD)
        await _joins(engine, "bob", graph)
        assert len(meta[MANIFEST_KEY]["creatures"]) == 2
        assert WORD not in json.dumps(meta[MANIFEST_KEY])

        known = sealed_in(meta[OWN_PARTS])
        assert known
        own = config_path() / OWN_SESSIONS
        said = json.loads(own.read_text(encoding="utf-8"))
        own.write_text(json.dumps({**said, "key": "ab" * 32}), encoding="utf-8")
        assert not sealed_in(meta[OWN_PARTS])
        await _joins(engine, "cid", graph)
        assert sealed_in(meta[OWN_PARTS]) & known
    finally:
        await engine.shutdown()

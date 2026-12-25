"""SessionReader over the file that a run of a real engine left behind."""

import shutil

import pytest

from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.session.search.former_index import write_former_index


async def test_a_finished_run_is_read_back_and_searched(tmp_path):
    config = tmp_path / "creature"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: reader-agent\ninput:\n  type: none\noutput:\n  type: none\n",
        encoding="utf-8",
    )
    path = tmp_path / "run.kohakutr"
    async with Terrarium(pwd=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            str(config),
            llm=ScriptedLLM(["First reply about score.json.", "Second reply."]),
            io="headless",
            session=str(path),
        )
        await creature.run("grade the notebook")
        await creature.run("now summarize")

    former = tmp_path / "former.kohakutr"
    shutil.copyfile(path, former)
    write_former_index(former, {"reader-agent": ["score.json"]})
    with SessionReader(former) as reader:
        assert any("score.json" in hit.content for hit in reader.search("score.json"))

    with SessionReader(path) as reader:
        before = dict(reader.meta)
        assert (before["config_type"], before["status"]) == ("agent", "paused")
        assert reader.agents == ["reader-agent"]
        assert [(turn.user_text, turn.assistant_text) for turn in reader.turns()] == [
            ("grade the notebook", "First reply about score.json."),
            ("now summarize", "Second reply."),
        ]
        assert any(event["type"] == "user_input" for event in reader.events())
        assert reader.conversation()[-1]["content"] == "Second reply."
        assert reader.search("score.json") == [], "nothing is indexed yet"
        assert reader.index() > 0
        hits = reader.search("score.json")
        assert any("score.json" in hit.content and hit.source_ref for hit in hits)

    with SessionReader(path) as reader:
        assert reader.meta == before, "reading is no use of the session"


def test_a_missing_file_is_told(tmp_path):
    with pytest.raises(FileNotFoundError):
        SessionReader(tmp_path / "ghost.kohakutr")

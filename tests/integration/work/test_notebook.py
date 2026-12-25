"""A creature starts a notebook, goes on in it, and does not make one by mistake."""

import json

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


def _edit(path: str, **edit: str) -> ScriptEntry:
    return ScriptEntry(calls=[("notebook_edit", {"path": path, **edit})])


async def test_a_creature_makes_a_notebook_and_goes_on_in_it(tmp_path) -> None:
    folder, work = tmp_path / "creature", tmp_path / "work"
    folder.mkdir()
    work.mkdir()
    config = {
        "name": "analyst",
        "system_prompt": "You keep notebooks.",
        "tools": [{"name": "notebook_read"}, {"name": "notebook_edit"}],
    }
    (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")
    squares = "for n in range(1, 6):\n    print(n * n)"
    llm = ScriptedLLM(
        [
            _edit(
                "notes/demo.ipynb",
                edit_mode="insert",
                cell_type="code",
                new_source=squares,
            ),
            _edit(
                "notes/demo.ipynb",
                edit_mode="insert",
                cell_type="markdown",
                insert_location="beginning",
                new_source="# Squares",
            ),
            _edit("demo.ipynb", cell_id="cell-0", new_source="lost"),
            "Done.",
        ]
    )
    agent = await Agent.build(folder, llm=llm, pwd=str(work), io="headless")
    await agent.start()
    try:
        await agent.run("create a notebook with the squares of 1 to 5")
    finally:
        await agent.stop()

    notebook = json.loads((work / "notes/demo.ipynb").read_text(encoding="utf-8"))
    assert (notebook["nbformat"], notebook["nbformat_minor"]) == (4, 5)
    assert [(cell["cell_type"], cell["source"]) for cell in notebook["cells"]] == [
        ("markdown", "# Squares"),
        ("code", squares),
    ]
    assert len({cell["id"] for cell in notebook["cells"]}) == 2
    assert not (work / "demo.ipynb").exists()

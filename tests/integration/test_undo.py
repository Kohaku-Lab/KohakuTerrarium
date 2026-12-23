"""The user takes back what a creature changed in files, over HTTP."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file.change import CannotTakeBack, take_back, text_change

_CONFIG = """\
name: coder
system_prompt: "You write code."
tool_format: bracket
input: {type: none}
output: {type: stdout}
tools:
  - {name: read, type: builtin}
  - {name: write, type: builtin}
  - {name: multi_edit, type: builtin}
subagents:
  - name: helper
    type: custom
    description: Helps.
    tools: [read, multi_edit]
    max_turns: 4
"""
_CART = "".join(f"line {n}\n" for n in range(1, 21))


def _edit(path: str, *pairs: tuple[str, str]) -> str:
    edits = json.dumps([{"old": old, "new": new} for old, new in pairs])
    return f"[/multi_edit]\n@@path={path}\n@@edits={edits}\n[multi_edit/]"


_SCRIPT = [
    "[/read]\n@@path=cart.py\n[read/]",
    _edit("cart.py", ("line 3\n", "LINE 3\n"), ("line 15\n", ""))
    + "\n[/write]\n@@path=new.py\nfresh\n[write/]",
    "[/helper]\nchange line 9\n[helper/]",
    "[/read]\n@@path=cart.py\n[read/]",
    _edit("cart.py", ("line 9\n", "LINE 9\nLINE 9b\n")),
    "helped",
    "all done",
    "I see",
    "and again",
]


class _User:
    """What the page does: reads the conversation, sends undo requests."""

    def __init__(self, client: TestClient, config: Path, pwd: Path) -> None:
        self.client = client
        body = {"config_path": str(config), "pwd": str(pwd)}
        started = client.post("/api/sessions/active/agents", json=body).json()
        self.use(started["session_id"])

    def use(self, session: str) -> None:
        self.session = session
        self.base = f"/api/sessions/{self.session}/creatures/coder"

    def say(self, text: str) -> None:
        answer = self.client.post(f"{self.base}/chat", json={"message": text})
        assert answer.status_code == 200, answer.text

    def changes(self) -> list[dict]:
        events = self.client.get(f"{self.base}/history").json()["events"]
        return [
            {**event["change"], "by": event.get("subagent", "")}
            for event in events
            if event.get("change")
        ]

    def undo(self, *changes: dict, **more) -> dict:
        answer = self.client.post(
            f"{self.base}/undo", json={"changes": list(changes), **more}
        )
        assert answer.status_code == 200, answer.text
        return answer.json()

    def undone(self) -> list[str]:
        return self.client.get(f"{self.base}/undone").json()["undone"]


def test_the_user_takes_back_what_a_creature_changed(tmp_path, monkeypatch) -> None:
    config, work, sessions = (tmp_path / n for n in ("coder", "work", "sessions"))
    for folder in (config, work, sessions):
        folder.mkdir()
    (config / "config.yaml").write_text(_CONFIG, encoding="utf-8")
    cart = work / "cart.py"
    # A file with Windows line endings keeps them.
    cart.write_bytes(_CART.replace("\n", "\r\n").encode())
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    llm = ScriptedLLM(_SCRIPT)
    for place in (bootstrap_llm, agent_init):
        monkeypatch.setattr(place, "create_llm_provider", lambda *a, **k: llm)
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with TestClient(create_app()) as client:
            _undo_story(_User(client, config, work), llm, cart)
    finally:
        set_service(None)


def _undo_story(user: _User, llm: ScriptedLLM, cart: Path) -> None:
    user.say("change it")
    edited, made, helped = user.changes()
    assert [len(edited["hunks"]), helped["by"]] == [2, "helper"]
    # The session holds the changed lines, never the file.
    assert "line 8" not in json.dumps(edited) and "fresh" not in json.dumps(made)
    new = cart.with_name("new.py")

    # The user writes above and below, then takes back one of two places.
    text = cart.read_bytes().decode()
    text = "mine\r\n" + text.replace("line 20", "line 20, mine")
    cart.write_bytes(text.encode())
    answer = user.undo({**edited, "only": [0]})
    assert answer["done"] == [f"{edited['id']}:0"] == user.undone()
    text = text.replace("LINE 3", "line 3")
    assert cart.read_bytes().decode() == text

    # The helper's lines were changed by the user since: refused, all else goes back.
    cart.write_bytes(text.replace("LINE 9b", "LINE 9 of mine").encode())
    answer = user.undo({**edited, "only": [1]}, made, helped)
    assert [r["reason"] for r in answer["refused"]] == ["changed"]
    text = text.replace("line 16\r\n", "line 15\r\nline 16\r\n")
    assert cart.read_bytes().decode() == text.replace("LINE 9b", "LINE 9 of mine")
    assert not new.exists()

    # An unsaved text of the editor is changed along, and never written.
    cart.write_bytes(text.encode())
    typed = text.replace("\r\n", "\n") + "typed\n"
    answer = user.undo(helped, texts={str(cart): typed})
    typed = typed.replace("LINE 9\nLINE 9b\n", "line 9\n")
    assert answer["texts"] == {str(cart): typed}
    text = text.replace("LINE 9\r\nLINE 9b\r\n", "line 9\r\n")
    assert cart.read_bytes().decode() == text
    # Where only the unsaved text differs, neither is touched.
    answer = user.undo(helped, again=True, texts={str(cart): "other\n"})
    assert [r["reason"] for r in answer["refused"]] == ["unsaved"]
    assert cart.read_bytes().decode() == text

    # One place made again before the creature heard of it is no news.
    user.undo({**edited, "only": [0]}, again=True)
    text = text.replace("line 3\r\n", "LINE 3\r\n")
    assert cart.read_bytes().decode() == text
    before = user.undone()
    assert f"{edited['id']}:0" not in before and len(before) == 3

    # The session is closed and opened again; the creature reads of it once.
    name = user.client.get("/api/sessions?refresh=true").json()["sessions"][0]["name"]
    user.client.delete(f"/api/sessions/active/{user.session}")
    user.use(user.client.post(f"/api/sessions/{name}/resume").json()["instance_id"])
    assert user.undone() == before
    user.say("what happened?")
    told = [m["content"] for m in llm.call_log[-1] if "[undo]" in str(m["content"])]
    assert len(told) == 1
    for said in ("+line 15", "sub-agent helper", "-LINE 9b", "new.py"):
        assert said in str(told)
    assert "LINE 3" not in str(told).split("[undo]")[1]

    made["made"]["text"] = "fresh"
    user.undo(made, again=True)
    assert new.read_text().strip() == "fresh"


@pytest.mark.parametrize(
    ("before", "after", "text", "expected"),
    [
        pytest.param("a\nb", "a\nb\nc\n", "a\nb\nc\n", "a\nb", id="no last newline"),
        pytest.param("", "x\n", "x\n", "", id="was empty"),
        pytest.param("a\nx\nb\n", "a\nb\n", "a\nb\n", "a\nx\nb\n", id="lines gone"),
        pytest.param("a\nx\nb\n", "a\nb\n", "a\nn\nb\n", "changed", id="gap filled"),
        pytest.param(
            "a\n}\nb\n", "a\n]\nb\n", "q\n]\nw\n", "changed", id="same line elsewhere"
        ),
        pytest.param(
            "k\nk\nk\nx\nk\nk\nk\n",
            "k\nk\nk\ny\nk\nk\nk\n",
            "m\n" + "k\nk\nk\ny\nk\nk\nk\n" * 2,
            "unclear",
            id="stands there twice",
        ),
        pytest.param("a\n", "b\n", None, "missing", id="file gone"),
    ],
)
def test_lines_go_back_only_where_they_were(before, after, text, expected) -> None:
    change = text_change("f", before, after)
    try:
        assert take_back(text, change, 0) == expected
    except CannotTakeBack as problem:
        assert problem.reason == expected


def test_of_a_very_large_change_no_text_is_kept() -> None:
    change = text_change("f", "a\n" * 200_000, "b\n" * 200_000)
    assert len(json.dumps(change)) < 200
    with pytest.raises(CannotTakeBack, match="lost"):
        take_back("b\n" * 200_000, change, 0)

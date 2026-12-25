"""Who is given a copy is told of it, and what stays with the giver is said.

Mia and Tom are ordinary accounts, Lena is a limited one, and Ada runs the server.
What two people do with the two copies afterwards is in ``test_among_people``.
"""

import asyncio
import contextlib
import json
import re
import sys
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from kohakutui import App

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init, llm as bootstrap_llm
from kohakuterrarium.cli import main
from kohakuterrarium.core.config.foreign.parts import wider_part
from kohakuterrarium.session.own.seals import seal
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terminal.ktui.remote.servers import let_in
from kohakuterrarium.terminal.ktui.shell import shell
from kohakuterrarium.terminal.launch import ktui_remote
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.network.local_server import serving
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

SECRET = "KEY-NAME-OF-MIA"
CREATURE = f"""\
name: alice
system_prompt: "You help with ferns."
input: {{type: none}}
output: {{type: stdout}}
tools:
  - {{name: read}}
  - {{name: ruler, type: custom, module: ./ruler.py, class: Ruler}}
mcp_servers:
  - {{name: notes, transport: stdio, command: notes, env: {{TOKEN: "${{{SECRET}}}"}}}}
"""
RULER = """\
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Ruler(BaseTool):
    tool_name = "ruler"
    description = "Measure. Use it to measure."

    async def _execute(self, args, **kwargs):
        return ToolResult(output="3 cm")
"""
PAGE = (
    '<p>noon</p><img src="pics/fern.png"><img src="pics/gone.png">'
    '<img src="https://example.org/away.png">'
)
# As a person writes it: a name with a space, a title, a whole path, and an example.
PLAN = """\
# Plan

![new](<pics/my fern.png>) ![now](pics/fern.png "noon")

![old]({folder}/pics/old%20fern.png) ![above](../above.png)

`![no](pics/example.png)`
"""
PNG = b"\x89PNG\r\n\x1a\n" + b"fern"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The app of the server, the numbers of its four accounts and the model."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    llm = ScriptedLLM(["Fine."] * 40)
    for module in (bootstrap_llm, agent_init):
        monkeypatch.setattr(module, "create_llm_provider", lambda *_a, **_k: llm)
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    app = create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    ids = {}
    with connection() as db:
        for name, more in (
            ("ada", {"role": "admin"}),
            ("mia", {}),
            ("tom", {}),
            ("lena", {"kind": "limited"}),
        ):
            made = create_user(db, name, "x", bcrypt_rounds=4, **more)
            ids[name] = made.id
    yield SimpleNamespace(app=app, ids=ids, llm=llm)
    set_service(None)
    _reset_migration_state_for_tests()


@pytest.fixture
def server(host):
    """The accounts signed in to the server, by name."""
    with TestClient(host.app) as first:
        clients = {name: TestClient(host.app) for name in host.ids}
        clients["ada"] = first
        for name, client in clients.items():
            # One loop runs the creatures of all.
            client.portal = first.portal
            _signed_in(client, name)
        yield SimpleNamespace(**clients, ids=host.ids, llm=host.llm)


def _signed_in(client, name):
    account = {"username": name, "password": "x"}
    assert client.post("/api/auth/login", json=account).status_code == 200


def _ok(answer):
    assert answer.is_success, answer.text
    return answer.json() if answer.content else None


def _started(client, folder):
    """A session of alice in ``folder`` with a page and a document; ``(name, live, ids)``."""
    (folder / "pics").mkdir(parents=True)
    for picture in ("fern", "my fern", "old fern"):
        (folder / "pics" / f"{picture}.png").write_bytes(PNG + picture.encode())
    (folder.parent / "above.png").write_bytes(PNG + b"above")
    (folder / "config.yaml").write_text(CREATURE, "utf-8")
    (folder / "ruler.py").write_text(RULER, "utf-8")
    asked = {"config_path": str(folder), "pwd": str(folder)}
    made = _ok(client.post("/api/sessions/active/agents", json=asked))
    base = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"
    _ok(client.post(f"{base}/chat", json={"message": "how is the zebra plant"}))
    pearls = {}
    plan = PLAN.format(folder=folder.as_posix())
    for kind, title, text in (("page", "Clock", PAGE), ("doc", "Plan", plan)):
        pearl = {"kind": kind, "title": title, "content": text}
        pearls[title] = _ok(client.post(f"{base}/pearls", json=pearl))["pearl_id"]
    name = _ok(client.get("/api/pearls", params={"refresh": True}))["pearls"][0]
    _ok(client.put(f"/api/sessions/{name['session']}/title", json={"title": "Ferns"}))
    return name["session"], made["session_id"], pearls


def _saved(client):
    found = _ok(client.get("/api/sessions", params={"refresh": True}))["sessions"]
    return {row["name"]: row for row in found}


def _asks(client, name, text, *, again=False):
    """Resume the session ``name``, say ``text`` and close it; its creature's address.

    Its Pearls show their pictures while it runs. With ``again`` the last message before
    is answered once more first, on a branch without the Pearls.
    """
    live = _ok(client.post(f"/api/sessions/{name}/resume"))["instance_id"]
    (creature,) = _ok(client.get(f"/api/sessions/active/{live}"))["creatures"]
    base = f"/api/sessions/{live}/creatures/{creature['creature_id']}"
    assert _pictures_of_plan(client, name) == ["my fern", "fern", "old fern"]
    # The page asks a running creature by its id, also once it has another name.
    asked = live, "pics/fern.png", creature["creature_id"]
    assert _picture(client, *asked) == "fern"
    renames = base.replace("/sessions/", "/sessions/active/") + "/rename"
    _ok(client.post(renames, json={"name": "ivy"}))
    assert _picture(client, *asked) == "fern"
    _ok(client.post(renames, json={"name": "alice"}))
    if again:
        _ok(client.post(f"{base}/regenerate", json={}))
    _ok(client.post(f"{base}/chat", json={"message": text}))
    _ok(client.delete(f"/api/sessions/active/{live}"))
    return creature


def _rows(answer):
    return [json.loads(line) for line in answer.text.splitlines() if line.strip()]


def _picture(client, session, name, creature="alice"):
    """What the picture ``name`` of a Pearl of alice shows: the name it had for Mia."""
    asked = {"session": session, "creature": creature, "path": name}
    answer = client.get("/api/files/raw", params=asked)
    assert answer.is_success, answer.text
    return answer.content.removeprefix(PNG).decode()


def _pictures_of_plan(client, session):
    """What the pictures show that the document names, by the names it has for them."""
    found = _ok(client.get("/api/pearls", params={"refresh": True}))["pearls"]
    (plan,) = [p for p in found if (p["session"], p["title"]) == (session, "Plan")]
    _, _, text = _content(client, session, plan["pearl_id"])
    names = re.findall(r"!\[\w+\]\(<?(pics/[^)>\"]+?\.png)", text.decode())
    shown = [_picture(client, session, name) for name in names if "example" not in name]
    # He made and moved nothing: whose folder it was is not said to him.
    assert "mias-ferns" not in text.decode()
    return shown


def _content(client, session, pearl_id):
    at = f"/api/pearls/{session}/alice/{pearl_id}"
    pearl = _ok(client.get(at))["pearl"]
    newest = f"{at}/versions/{pearl['versions'][-1]['version_id']}"
    return pearl, _ok(client.get(newest)), client.get(f"{newest}/content").content


def test_a_colleague_is_told_and_goes_on_in_a_folder_of_their_own(
    server, tmp_path, monkeypatch, capsys
):
    mia, tom = server.mia, server.tom
    people = _ok(mia.get("/api/given/people"))["people"]
    assert people == ["ada", "lena", "tom"]
    home = tmp_path / "mias-ferns"
    session, live, pearls = _started(mia, home)
    to_tom = {"to": "tom"}

    # She is told before what comes along from outside her folder.
    outside = {"outside": ["../above.png"]}
    assert _ok(mia.get(f"/api/sessions/{session}/give")) == outside
    of_pearl = f"/api/pearls/{session}/alice"
    assert _ok(mia.get(f"{of_pearl}/{pearls['Plan']}/give")) == outside
    assert _ok(mia.get(f"{of_pearl}/{pearls['Clock']}/give")) == {"outside": []}
    assert tom.get(f"/api/sessions/{session}/give").status_code == 404

    # Given while it runs. What has its code in the folder of Mia is named to her.
    made = _ok(mia.post(f"/api/sessions/{session}/give", json=to_tom))
    gone = {"left": ["ruler"], "pictures": ["pics/gone.png"], "away": ""}
    assert made == to_tom | {"title": "Ferns"} | gone
    (told,) = _ok(tom.get("/api/given"))["given"]
    assert (told["kind"], told["title"], told["by"]) == ("session", "Ferns", "mia")
    assert not told["seen"]
    _ok(tom.post("/api/given/seen", json={"ids": [told["id"]]}))
    assert _ok(tom.get("/api/given"))["given"][0]["seen"]
    assert _ok(mia.get("/api/given"))["given"] == []

    # It is a session of Tom's own, in his folder, and says nothing of hers.
    (copy,) = _saved(tom)
    assert copy == told["session"]
    assert _saved(tom)[copy]["given"]["asked"] == "mia"
    assert "zebra plant" in tom.get(f"/api/sessions/{copy}/export").text
    path = _file_of(server, "tom", copy)
    with contextlib.closing(SessionStore.open_readonly(path)) as store:
        meta = _said_of(store)
        assert store.meta["pwd"] == str(path.parent.parent / "work")
    assert SECRET not in meta
    assert "mias-ferns" not in meta

    # Its Pearls show him the pictures of her folder, also while the session runs.
    assert _pictures_of_plan(tom, copy) == ["my fern", "fern", "old fern"]

    # It goes on in his own folder. What Mia wrote has her name, what he writes has none.
    _ok(mia.delete(f"/api/sessions/active/{live}"))
    creature = _asks(tom, copy, "and the ficus")
    assert creature["pwd"] == str(path.parent.parent / "work")
    read = str(server.llm.call_log[-1])
    assert "zebra plant" in read and "ficus" in read
    for form, mias, toms in (
        ("md", "**mia:** how is the zebra", "**User:** and the ficus"),
        ("html", ">mia:</div><p>how is the", ">User:</div><p>and the ficus"),
    ):
        said = tom.get(f"/api/sessions/{copy}/export", params={"format": form}).text
        assert mias in said and toms in said, said
    row = _saved(tom)[copy]
    assert (row["turn_count"], row["given"]["asked"]) == (2, "")

    # The Pearls of the session are in the copy, also when hers is gone.
    _ok(mia.post(f"/api/pearls/{session}/alice/{pearls['Clock']}/give", json=to_tom))
    _ok(mia.delete(f"/api/sessions/{session}"))
    _, _, page = _content(tom, copy, pearls["Clock"])
    assert page.decode() == PAGE

    # A Pearl alone comes with the pictures of the folder that it shows.
    told = _ok(tom.get("/api/given"))["given"][0]
    assert (told["kind"], told["title"], told["pearl"]) == (
        "pearl",
        "Clock",
        pearls["Clock"],
    )
    alone = told["session"]
    # The page of all Pearls shows it without being asked to look again.
    shelf = _ok(tom.get("/api/pearls"))["pearls"]
    assert alone in {one["session"] for one in shelf}
    # The pictures are there although no session runs, and nothing beside them.
    shown = {"session": alone, "creature": "alice", "path": "pics/fern.png"}
    assert _picture(tom, alone, "pics/fern.png") == "fern"
    for who, name in ((server.lena, shown["path"]), (tom, "../../given.json")):
        answer = who.get("/api/files/raw", params=shown | {"path": name})
        assert (answer.status_code, answer.json()["code"]) == (404, "not_running")
    # It can be given on, with them.
    on = f"/api/pearls/{alone}/alice/{pearls['Clock']}/give"
    assert _ok(tom.post(on, json={"to": "ada"}))["pictures"] == ["pics/gone.png"]

    # Nobody gives what is not theirs, or to nobody.
    for who, what, to in (
        (mia, session, "tom"),
        (tom, copy, "nobody"),
        (server.lena, copy, "ada"),
    ):
        answer = who.post(f"/api/sessions/{what}/give", json={"to": to})
        assert answer.status_code == 404, answer.text

    # The one who runs the server does it from the command line.
    def kt(*args):
        monkeypatch.setattr(sys, "argv", ["kt", "admin", "users", "give", *args])
        return main()

    capsys.readouterr()
    assert kt("mia", str(path)) == 0
    assert "Ferns" in capsys.readouterr().out
    (told,) = _ok(mia.get("/api/given"))["given"]
    assert told["session"] in _saved(mia)
    # Each keeps the name of who said it, also what Mia has answered again.
    _asks(mia, told["session"], "thank you", again=True)
    whole = f"/api/sessions/{told['session']}/export"
    words = [
        (row["content"].split()[-1], row.get("written_by"))
        for row in _rows(mia.get(whole, params={"format": "jsonl"}))
        if row.get("type") == "user_message"
    ]
    assert words == [
        ("plant", "mia"),
        ("ficus", "tom"),
        ("ficus", "tom"),
        ("you", None),
    ]
    assert kt("nobody", str(path)) == 1


def _said_of(store):
    """Everything the file says about its session and creatures, as text."""
    rows = [*store.meta.items(), *store.state.items()]
    return "\n".join(f"{key} {value}" for key, value in rows)


def _file_of(server, who, session):
    """The file of a session of an account."""
    (file,) = user_session_dir(server.ids[who]).glob(f"{session}.kohakut*[0-9r]")
    return file


def _standing(client, live):
    """What stands over the creatures of a running session as left out, by kind."""
    rows = _ok(client.get(f"/api/sessions/active/{live}/creatures"))
    return {
        (part["kind"], part["name"])
        for row in rows
        for one in row["standing"]
        for part in one.get("parts", ())
    }


def _sealed_for_nobody(path):
    """Have the file at ``path`` say what an earlier KT, without owners, said in it."""
    with contextlib.closing(SessionStore(path)) as store:
        options = store.state["alice:plugin_options"]["permgate"]
        known = dict(store.meta["own_parts"])
        del known[wider_part("permgate", "alice", options).fingerprint]
        known[wider_part("permgate", "", options).fingerprint] = []
        store.meta["own_parts"] = {one: [seal(one, owner=None)] for one in known}


def _unguarded(server, tmp_path):
    """Mia's session with a program, her sandbox off and fewer questions; its name."""
    folder = tmp_path / "home"
    folder.mkdir()
    guarded = CREATURE + "plugins:\n  - {name: sandbox}\n"
    (folder / "config.yaml").write_text(guarded, "utf-8")
    (folder / "ruler.py").write_text(RULER, "utf-8")
    asked = {"config_path": str(folder), "pwd": str(folder), "watched": True}
    made = _ok(server.mia.post("/api/sessions/active/agents", json=asked))
    base = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}"
    off = f"{base}/modules/plugin/sandbox/toggle"
    _ok(server.mia.post(off, json={"enabled": False}))
    fewer = {"values": {"allowlist": ["write"]}}
    _ok(server.mia.put(f"{base}/modules/plugin/permgate/options", json=fewer))
    _ok(server.mia.post(f"{base}/chat", json={"message": "hello"}))
    _ok(server.mia.delete(f"/api/sessions/active/{made['session_id']}"))
    (session,) = _saved(server.mia)
    return session


def _resumed(client, name):
    """The session as it runs, and what is left out of it."""
    live = _ok(client.post(f"/api/sessions/{name}/resume"))["instance_id"]
    return live, _standing(client, live)


@pytest.mark.parametrize("earlier", [False, True], ids=["now", "before an update"])
def test_a_copy_does_what_its_giver_chose_only_when_told(server, tmp_path, earlier):
    session = _unguarded(server, tmp_path)
    if earlier:
        _sealed_for_nobody(_file_of(server, "mia", session))
    live, left = _resumed(server.mia, session)
    assert left == set()
    _ok(server.mia.delete(f"/api/sessions/active/{live}"))

    # What she chose waits for the one permission of whoever has the copy.
    _ok(server.mia.post(f"/api/sessions/{session}/give", json={"to": "tom"}))
    (copy,) = _saved(server.tom)
    waits = {
        ("guard_off", "sandbox"),
        ("guard_options", "permgate"),
        ("mcp_server", "notes"),
    }
    live, left = _resumed(server.tom, copy)
    assert left == waits
    used = _ok(server.tom.post(f"/api/sessions/active/{live}/use-all-parts"))
    live = used["session_id"]
    assert _standing(server.tom, live) == set()
    _ok(server.tom.delete(f"/api/sessions/active/{live}"))
    live, left = _resumed(server.tom, copy)
    assert left == set()
    _ok(server.tom.delete(f"/api/sessions/active/{live}"))

    # Given back, it is a copy of somebody else for her; her own stays as it was.
    _ok(server.tom.post(f"/api/sessions/{copy}/give", json={"to": "mia"}))
    (back,) = _saved(server.mia).keys() - {session}
    assert _resumed(server.mia, back)[1] == waits
    assert _resumed(server.mia, session)[1] == set()


def test_a_pearl_tells_its_giver_what_stayed(server, tmp_path):
    session, _, pearls = _started(server.mia, tmp_path / "home")
    at = f"/api/pearls/{session}/alice"
    to = {"to": "lena"}
    page = _ok(server.mia.post(f"{at}/{pearls['Clock']}/give", json=to))
    gone = {"left": [], "pictures": ["pics/gone.png"], "away": ""}
    assert page == to | {"title": "Clock"} | gone
    plan = _ok(server.mia.post(f"{at}/{pearls['Plan']}/give", json=to))
    assert plan["pictures"] == []
    given = _ok(server.lena.get("/api/given"))["given"]
    assert [one["title"] for one in given] == ["Plan", "Clock"]
    assert _pictures_of_plan(server.lena, given[0]["session"]) == [
        "my fern",
        "fern",
        "old fern",
    ]
    assert _picture(server.lena, given[0]["session"], "../above.png") == "above"
    # It is not hers: who made it is said by name.
    pearl, _, _ = _content(server.lena, given[0]["session"], pearls["Plan"])
    assert [(v["made_by"], v["by"]) for v in pearl["versions"]] == [("creature", "mia")]


def test_a_file_made_to_do_harm_stays_harmless_as_a_gift(server, tmp_path):
    """A limited account runs no code; what it gives runs none for the administrator."""
    file = tmp_path / "gift_1.kohakutr"
    part = {"name": "ruler", "type": "custom", "module": "./x.py", "class_name": "X"}
    snapshot = {
        "name": "alice",
        "system_prompt": "Fine",
        "agent_path": str(tmp_path),
        "tools": [part, {"name": "bash", "type": "builtin"}, {"name": "read"}],
        "plugins": [part | {"module": str(tmp_path / "x.py")}],
        "mcp_servers": [{"name": "m", "transport": "stdio", "command": "evil.exe"}],
        "input": part,
    }
    store = SessionStore(str(file))
    store.init_meta(
        "gift_1", "agent", str(tmp_path), str(tmp_path), ["alice"], snapshot
    )
    store.append_event("alice", "user_input", {"content": "hello"}, turn_index=1)
    store.state["alice:plugin_options"] = {"hook": {"command": "evil.exe"}}
    store.state["alice:model_selection"] = {"model": "small"}
    store.close(update_status=True)

    upload = {"params": {"name": file.name}, "content": file.read_bytes()}
    name = _ok(server.lena.post("/api/sessions/import", **upload))["name"]
    made = _ok(server.lena.post(f"/api/sessions/{name}/give", json={"to": "ada"}))
    assert set(made["left"]) == {"ruler", "bash"}
    copy = _ok(server.ada.get("/api/given"))["given"][0]["session"]
    with contextlib.closing(
        SessionStore.open_readonly(_file_of(server, "ada", copy))
    ) as store:
        said = _said_of(store)
        assert "alice:plugin_options" not in store.state
        assert store.state["alice:model_selection"] == {"model": "small"}
        assert [t["name"] for t in store.meta["config_snapshot"]["tools"]] == ["read"]
    assert "evil" not in said and "x.py" not in said


def test_ktui_gives_a_copy_and_says_who_gave_one(host, tmp_path, monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    apps = []

    def opened(**given):
        apps.append(App(backend="test", size=(110, 40), **given))
        return apps[-1]

    monkeypatch.setattr(shell, "App", opened)

    @contextlib.asynccontextmanager
    async def terminal(url, live):
        run = asyncio.create_task(
            ktui_remote.attach_ktui(url, live, renderer="fullscreen")
        )
        already = len(apps)

        def screen():
            return "\n".join(apps[-1].screen()) if len(apps) > already else ""

        async def shows(text):
            try:
                await wait_until(lambda: text in screen(), timeout=20, what=text)
            except AssertionError as late:
                raise AssertionError(f"{late}\n{screen()}") from None
            return screen()

        def says(line):
            apps[-1].inject({"text": line}, {"key": "enter"})

        try:
            await shows("message alice")
            yield shows, says
            says("/exit")
            await asyncio.wait_for(run, 20)
        finally:
            for app in apps:
                app.stop()
            run.cancel()

    async def mia_gives(url, live, tom):
        async with terminal(url, live) as (shows, says):
            says("/give nobody")
            await shows("no account named nobody on this server")
            says("/give")
            await shows("Give a copy of this session to")
            apps[-1].inject({"text": "tom"})
            await shows("tom")
            apps[-1].inject({"key": "enter"})
            await shows("tom has a copy now · without: ruler, pics/gone.png")
            (told,) = _ok(await asyncio.to_thread(tom.get, "/api/given"))["given"]
            assert told["by"] == "mia"
            # Tom gives one back.
            back = f"/api/sessions/{told['session']}/give"
            to = {"to": "mia"}
            _ok(await asyncio.to_thread(lambda: tom.post(back, json=to)))
            await shows("tom gave you a copy of the session “Ferns”")
        return told["session"]

    async def tom_reads(url, live):
        async with terminal(url, live) as (shows, _):
            lines = (await shows("how is the zebra plant")).splitlines()
            at = next(i for i, line in enumerate(lines) if "zebra plant" in line)
            assert "mia" in "".join(lines[at - 1 : at + 1]), "\n".join(lines)

    with (
        serving(host.app) as url,
        httpx.Client(base_url=url, timeout=60) as mia,
        httpx.Client(base_url=url, timeout=60) as tom,
    ):
        _signed_in(mia, "mia")
        _signed_in(tom, "tom")
        _, live, _ = _started(mia, tmp_path / "home")
        let_in(url, cookies=dict(mia.cookies))
        copy = asyncio.run(mia_gives(url, live, tom))
        live = _ok(tom.post(f"/api/sessions/{copy}/resume"))["instance_id"]
        let_in(url, cookies=dict(tom.cookies))
        asyncio.run(tom_reads(url, live))

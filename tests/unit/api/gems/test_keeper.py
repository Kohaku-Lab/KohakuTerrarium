"""``api/gems/keeper.py`` and the ``/api/gems`` routes of a server that runs."""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import pytest
from fastapi.testclient import TestClient

import kohakuterrarium.api.managers.keeper as keeper_module
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes, user_is_admin
from kohakuterrarium.api.auth.host_paths import creature_limits
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user, set_folders
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.gems.keeper import GemKeeper
from kohakuterrarium.looks import own_looks
from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.studio.gems.host import session
from kohakuterrarium.studio.gems.ops import hosts
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.manage.catalog import OWN_KIND
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.session_index import close_session_index
from tests.helpers.managers.earlier import ship_memory
from tests.helpers.managers.gem_life import CREATURE
from tests.helpers.packages.look_files import EXAMPLE, drawing

GEMS = "/api/gems"
LOOKS = "/api/looks"
RUBY = {"kind": "gem", "id": "ruby"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "config" / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "jewel").mkdir()
    text = CREATURE.format(name="jewel")
    (tmp_path / "jewel" / "config.yaml").write_text(text, encoding="utf-8")
    set_service(None)
    yield tmp_path
    set_service(None)
    close_session_index()


def _until(check, seconds=20):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "it does not happen"
        time.sleep(0.05)
    return found


def _wakes(client, gem="ruby"):
    entries = client.get(f"{GEMS}/{gem}/diary").json()["entries"]
    idle = client.get(f"{GEMS}/{gem}").json()["state"] != "working"
    return entries if entries and idle else None


def _reasons(client, name):
    """Why the session of a Gems does not run, by the list and by its own page."""
    [row] = [
        row
        for row in client.get("/api/sessions?refresh=true").json()["sessions"]
        if row["name"] == name
    ]
    page = client.get(f"/api/sessions/{row['name']}/history").json()
    return {row["stop_reason"], page["stop_reason"]}


def _keepers(client):
    """Who keeps the open conversations, the same as History says."""
    opened = []

    def named():
        opened[:] = client.get("/api/sessions/open").json()
        return all(row["saved_name"] for row in opened)

    _until(named)
    saved = client.get("/api/sessions?refresh=true").json()["sessions"]
    names = {row["saved_name"]: row["kept_by"] for row in opened}
    assert names == {row["name"]: row["kept_by"] for row in saved}
    running = client.get("/api/projects").json()
    count = sum(p["running_count"] for p in running["projects"])
    count += (running.get("unassigned") or {}).get("running_count", 0)
    assert count == sum(row["is_live"] and not row["kept_by"] for row in opened)
    return sorted(names.values(), key=bool)


def test_a_gem_over_http_and_after_a_restart(folder, monkeypatch):
    with TestClient(create_app()) as client:
        keeper = client.app.state.gem_keeper
        assert client.get(GEMS).json() == [] and not keeper.has_any()
        # Unknown until it has looked; then nobody is there.
        assert GemKeeper(client.app).may_have_any()
        _until(lambda: not keeper.may_have_any())
        offer = client.get(f"{GEMS}/options").json()
        assert offer["defaults"]["rhythm"] == "day" and offer["everywhere"] is True
        assert offer["git"] is False
        (folder / "notes").mkdir()
        client.post("/api/projects", json={"path": str(folder / "notes")})
        assert client.get(f"{GEMS}/options").json()["git"] is False
        for part in ("objects", "refs"):
            (folder / "site" / ".git" / part).mkdir(parents=True)
        (folder / "site" / ".git" / "HEAD").write_text("ref: refs/heads/main")
        client.post("/api/projects", json={"path": str(folder / "site")})
        assert client.get(f"{GEMS}/options").json()["git"] is True
        assert client.post(GEMS, json={"name": ""}).status_code == 400
        body = {"name": "Ruby", "creature": str(folder / "jewel")}
        made = client.post(GEMS, json=body).json()
        assert (made["id"], made["settings"]["rhythm"]) == ("ruby", "day")
        (first,) = _until(lambda: _wakes(client))
        assert first["reasons"] == ["your first wake-up"]
        assert client.post(GEMS, json=body).status_code == 409

        change = {"purpose": "tidy", "settings": {"rhythm": "steady"}}
        shown = client.patch(f"{GEMS}/ruby", json=change).json()
        assert (shown["purpose"], shown["settings"]["rhythm"]) == ("tidy", "steady")

        work = f"{GEMS}/ruby/work"
        added = client.post(work, json={"what": "mail", "wake": "daily 08:30"}).json()
        assert (added["id"], added["wake_text"]) == ("g1", "daily 08:30")
        assert client.post(work, json={"what": "x", "wake": "soon"}).status_code == 400
        done = client.patch(f"{work}/g1", json={"wake": "", "note": "n"}).json()
        assert (done["wake_text"], done["note"]) == ("", "n")
        assert client.delete(f"{work}/g1").json() == {"status": "removed"}
        assert client.get(work).json() == []

        lines = f"{GEMS}/book/lines"
        line = client.post(lines, json={"title": "Mum", "text": "Birthday"}).json()
        its = f"{lines}/{line['id']}"
        for due in ("2027-01-03", "01-03", ""):
            assert client.patch(its, json={"due": due}).json()["due"] == due
        assert client.patch(its, json={"due": "soon"}).status_code == 400

        opened = client.post(f"{GEMS}/ruby/open").json()
        rows = client.get("/api/sessions/active").json()
        assert opened["session_id"] in [row["session_id"] for row in rows]
        # It is marked as kept where conversations are listed, running or saved.
        config = str(folder / "jewel")
        mine = client.post(
            "/api/sessions/active/creature", json={"config_path": config}
        )
        assert mine.status_code == 200, mine.text
        assert _keepers(client) == [None, RUBY]
        listed = client.get("/api/sessions").json()["sessions"]
        [its] = [row["name"] for row in listed if row["kept_by"] == RUBY]
        assert client.post(f"{GEMS}/ruby/rest").json()["state"] == "resting"
        ended = client.post(f"{GEMS}/ruby/rest", json={"end": True}).json()
        assert ended["state"] == "waiting"
        client.post(f"{GEMS}/ruby/wake")
        _until(lambda: len(_wakes(client) or ()) == 2)
        assert client.get(f"{GEMS}/ruby/results").json() == []
        assert client.post(f"{GEMS}/ruby/results/r1/opened").status_code == 404
        assert client.get(f"{GEMS}/opal").status_code == 404

        # The user gives it a picture of their own; what is wrong with a file is said.
        draft = client.post(f"{LOOKS}/drafts", content=EXAMPLE.read_bytes()).json()
        assert draft["missing"] == [] and not draft["unused"]
        idle = f"{LOOKS}/drafts/{draft['id']}/idle"
        bad = client.put(idle, params={"name": "x.gif"}, content=b"no picture").json()
        assert bad["parts"]["idle"]["file"] == "x.gif"
        assert bad["parts"]["idle"]["fault"]["code"] == "not_picture"
        assert "idle" not in client.delete(idle).json()["parts"]
        kept = client.post(LOOKS, json={"draft": draft["id"], "name": "Kitty"}).json()
        assert set(kept["loops"]) == {"work", "wait", "sleep"}
        assert client.get(LOOKS).json()["looks"] == [kept]
        picture = client.get(f"{LOOKS}/{kept['id']}/work.webp")
        assert picture.headers["content-type"] == "image/webp"
        assert picture.headers["x-content-type-options"] == "nosniff"
        unknown = client.patch(f"{GEMS}/ruby", json={"look": "own-cat"})
        assert unknown.status_code == 400 and "own-kitty (Kitty)" in unknown.text
        worn = client.patch(f"{GEMS}/ruby", json={"look": kept["id"]}).json()
        assert worn["look"] == "own-kitty"

    set_service(None)
    opens = threading.Event()

    async def slowly(*args, **options):
        while not opens.is_set():
            await asyncio.sleep(0.01)
        return await resume_session(*args, **options)

    monkeypatch.setattr(session, "resume_session", slowly)
    looks, tend = threading.Event(), GemKeeper.tend

    async def later(self):
        while not looks.is_set():
            await asyncio.sleep(0.01)
        await tend(self)

    monkeypatch.setattr(GemKeeper, "tend", later)
    with TestClient(create_app()) as client:
        keeper = client.app.state.gem_keeper
        # The user reads that it comes back, from the start on until it is there.
        assert _reasons(client, its) == {"coming"}
        looks.set()
        assert _until(keeper.has_any)
        assert _reasons(client, its) == {"coming"}
        opens.set()
        _until(lambda: _reasons(client, its) == {None})
        (row,) = client.get(GEMS).json()
        assert row["purpose"] == "tidy" and row["error"] == ""
        assert _keepers(client) == [None, RUBY]
        assert client.post(f"{GEMS}/ruby/open").json()["session_id"]
        # Without its picture it wears one of KT's own.
        assert row["look"] == "own-kitty"
        changed = client.delete(f"{LOOKS}/own-kitty").json()["gems"]
        assert changed["ruby"] in own_looks()
        assert client.get(f"{GEMS}/ruby").json()["look"] == changed["ruby"]
        assert client.get(LOOKS).json()["looks"] == []
        assert client.delete(f"{LOOKS}/own-kitty").status_code == 404
        assert client.delete(f"{GEMS}/ruby").json() == {"status": "removed"}
        assert not keeper.has_any()
        assert client.get(GEMS).json() == []
        # What it leaves behind is a session like any other.
        saved = client.get("/api/sessions?refresh=true").json()["sessions"]
        assert [row["kept_by"] for row in saved] == [None, None]


@pytest.fixture
def accounts(folder):
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        for name in ("ann", "ben"):
            create_user(conn, name, "x", bcrypt_rounds=4)
    yield folder
    _reset_migration_state_for_tests()


def _headers(user_id):
    with connection() as conn:
        token, _row = create_token(conn, user_id, "test")
    return {"Authorization": f"Bearer {token}"}


def test_every_account_has_its_own_gems(accounts, monkeypatch):
    ann, ben = _headers(1), _headers(2)
    app = create_app()
    with TestClient(app) as client:
        app.state.scopes = Scopes(max_active=4, admin_resolver=user_is_admin)
        app.state.auth_config = AuthConfig(multi_user="optional", bcrypt_rounds=4)
        assert client.get(GEMS).status_code == 401
        assert client.post(GEMS, json={"name": "X"}).status_code == 401
        made = client.post(GEMS, json={"name": "Ruby"}, headers=ann)
        assert made.status_code == 200, made.text
        assert [g["name"] for g in client.get(GEMS, headers=ann).json()] == ["Ruby"]
        assert client.get(GEMS, headers=ben).json() == []
        assert client.get(f"{GEMS}/ruby", headers=ben).status_code == 404
        # So it is with the pictures they made, also while one is being made.
        assert client.get(LOOKS).status_code == 401
        still = f"{LOOKS}/drafts/{{}}/still"
        draft = client.post(f"{LOOKS}/drafts", headers=ann).json()["id"]
        put = client.put(still.format(draft), content=drawing(), headers=ann)
        assert put.json()["missing"] == []
        theirs = client.put(still.format(draft), content=drawing(), headers=ben)
        assert theirs.status_code == 404
        assert client.get(f"{LOOKS}/{draft}/still.webp", headers=ann).is_success
        seen = client.get(f"{LOOKS}/{draft}/still.webp", headers=ben)
        assert seen.status_code == 404
        folder = accounts / "config" / "users" / "1" / "gems"
        assert [path.name for path in folder.iterdir()] == ["ruby"]
        body = {"name": "Opal", "looks_after": [str(folder)]}
        refused = client.post(GEMS, json=body, headers=ben)
        assert refused.status_code == 403
        _until(lambda: client.get(f"{GEMS}/ruby/diary", headers=ann).json()["entries"])
        _the_book_of_one_is_not_that_of_another(client, ann, ben)


def _the_book_of_one_is_not_that_of_another(client, ann, ben):
    """What the page does with the book about its user; ``was`` guards the newer words."""
    book = f"{GEMS}/book"
    assert client.get(book, headers=ann).json() == {"pages": []}
    new = {"title": "Mum", "text": "Likes orchids"}
    line = client.post(f"{book}/lines", json=new, headers=ann).json()
    here = {"page": "portrait", "text": "Call me Ann"}
    client.post(f"{book}/lines", json=here, headers=ann)
    pages = client.get(book, headers=ann).json()["pages"]
    assert [page["id"] for page in pages] == ["portrait", "p1"]
    assert pages[0]["title"] and pages[1]["lines"] == [line]
    assert (line["by"], line["from"]) == (None, None)
    assert client.get(book, headers=ben).json() == {"pages": []}

    one = f"{book}/lines/{line['id']}"
    said = {"text": "Likes tulips", "was": "Likes orchids"}
    assert client.patch(one, json=said, headers=ann).json()["earlier"] is True
    late = client.patch(one, json=said | {"text": "Likes roses"}, headers=ann)
    assert late.status_code == 409
    assert late.json()["detail"]["text"] == "Likes tulips"
    assert client.patch(one, json=said, headers=ben).status_code == 404
    assert client.patch(one, json={"text": " "}, headers=ann).status_code == 400

    assert client.delete(one, headers=ann).json() == {"id": line["id"]}
    assert len(client.get(book, headers=ann).json()["pages"]) == 1
    assert client.delete(one, headers=ann).status_code == 404
    back = client.post(f"{one}/restore", headers=ann).json()
    assert back["text"] == "Likes tulips"
    renamed = client.patch(f"{book}/pages/p1", json={"title": "Mama"}, headers=ann)
    assert renamed.json() == {"id": "p1", "title": "Mama"}
    # A Gems that is called like an address gets another one.
    made = client.post(GEMS, json={"name": "Book"}, headers=ann).json()
    assert made["id"] == "book-2"


def _disk_full(_folder, _gem):
    raise OSError("No space left on device")


@pytest.mark.parametrize("change", ["accounts off", "opened again", "not saved"])
def test_a_gem_is_not_kept_by_what_ended(accounts, monkeypatch, change):
    """Fault: a page asked while the creatures of its account were ended, and the Gems
    came back where everything ended; or it could not write its file as it ended and
    began. It held that file: until KT was started again it "lives in another KT"."""
    late, goes_on, asked = [], threading.Event(), []
    facts, evict = keeper_module.server_facts, Scopes.evict_all_async

    def facts_late(*args):
        if late:
            asked.append(late.pop())
            assert goes_on.wait(20)
        return facts(*args)

    async def evict_late(scopes):
        # The Gems have ended, and what runs the creatures has not.
        goes_on.set()
        end = time.monotonic() + 20
        while not question.done() and time.monotonic() < end:
            await asyncio.sleep(0.01)
        return await evict(scopes)

    monkeypatch.setattr(keeper_module, "server_facts", facts_late)
    app, ada = create_app(), {"username": "ada", "password": "right"}
    app.state.auth_config = AuthConfig(bcrypt_rounds=4)
    local = TestClient(app, base_url="http://127.0.0.1:8001")
    with local as client, ThreadPoolExecutor(1) as page:
        assert client.post(GEMS, json={"name": "Ruby"}).is_success
        _until(lambda: _wakes(client))
        assert client.post("/api/auth/accounts/on", json=ada).is_success
        assert _until(lambda: _wakes(client))
        if change == "not saved":
            with monkeypatch.context() as full:
                full.setattr(GemFolder, "save", _disk_full)
                assert client.post("/api/auth/accounts/off").is_success
                diary = client.get(f"{GEMS}/ruby/diary")
                assert diary.status_code == 200, diary.text
            # It goes on by itself once there is room.
            assert client.post(f"{GEMS}/ruby/wake").is_success
            _until(lambda: len(_wakes(client) or ()) == 2)
            return
        monkeypatch.setattr(Scopes, "evict_all_async", evict_late)
        late.append("the page asks")
        question = page.submit(client.get, GEMS)
        _until(lambda: asked)
        if change == "accounts off":
            assert client.post("/api/auth/accounts/off").is_success
        else:
            client.portal.call(app.state.account_mode.reopen, lambda: None)
        monkeypatch.setattr(Scopes, "evict_all_async", evict)
        assert [row["name"] for row in question.result(20).json()] == ["Ruby"]
        diary = client.get(f"{GEMS}/ruby/diary")
        assert diary.status_code == 200, diary.text


def test_the_gem_of_a_limited_account_stays_in_its_folders(accounts):
    with connection() as conn:
        create_user(conn, "cat", "x", bcrypt_rounds=4, kind="limited")
    cat, app = _headers(3), create_app()
    outside = accounts / "elsewhere"
    outside.mkdir()
    with TestClient(app) as client:
        app.state.scopes = Scopes(
            max_active=4,
            admin_resolver=user_is_admin,
            limits_resolver=partial(creature_limits, app),
        )
        app.state.auth_config = AuthConfig(multi_user="optional", bcrypt_rounds=4)
        body = {"name": "Agate", "looks_after": [str(outside)]}
        refused = client.post(GEMS, json=body, headers=cat)
        assert refused.status_code == 400 and "no folder" in refused.text
        assert client.get(GEMS, headers=cat).json() == []
        assert client.post(GEMS, json={"name": "Agate"}, headers=cat).status_code == 200
        entries = _until(
            lambda: client.get(f"{GEMS}/agate/diary", headers=cat).json()["entries"]
        )
        assert entries[0]["outcome"] == "done", entries[0]["error"]
        engine = app.state.scopes.peek(3).engine
        host = hosts._places[engine].host
        (gem,) = host.living()
        agent = gem.session.creature.agent
        assert agent.limits is not None
        offer = client.get(f"{GEMS}/options", headers=cat).json()
        assert offer["everywhere"] is False
        assert f"keeps their things in: {host._reach.folder}." in gem.desk.prompt()
        assert agent.registry.get_tool("bash") is None
        assert agent.registry.get_tool("kt_look") is not None
        assert host._reach.refuses(str(outside))
        # What KT itself ships for a Gem can be read, never changed.
        scope = agent.limits.scope
        assert not scope.refusal(OWN_KIND / "config.yaml")
        assert scope.refusal(OWN_KIND / "config.yaml", "write")
        assert scope.refusal(OWN_KIND.parent / "view.py")
        # Its administrator opens the folder: it holds without a restart.
        with connection() as conn:
            set_folders(conn, 3, [str(outside)])
        client.get(GEMS, headers=cat)
        assert not host._reach.refuses(str(outside))


def test_what_remembers_is_installed_only_when_it_is_chosen(accounts, monkeypatch):
    ship_memory(accounts, monkeypatch)
    with connection() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = 1")
    ann, ben, app = _headers(1), _headers(2), create_app()

    def has(who):
        return client.get(f"{GEMS}/options", headers=who).json()["memory"]

    with TestClient(app) as client:
        app.state.scopes = Scopes(max_active=4, admin_resolver=user_is_admin)
        app.state.auth_config = AuthConfig(multi_user="optional", bcrypt_rounds=4)
        chosen = {"settings": {"remembers": True}}
        client.post(GEMS, json={"name": "Jade"}, headers=ann)
        # One who may not change this KT gets the Gems and installs nothing.
        theirs = client.post(GEMS, json={"name": "Opal"} | chosen, headers=ben)
        assert theirs.status_code == 200 and theirs.json()["settings"]["remembers"]
        assert get_package_root("kt-biome") is None and has(ben) == "missing"
        client.patch(f"{GEMS}/jade", json=chosen, headers=ann)
        _until(lambda: has(ann) == "ready")
        # What it runs on is a small model of the same service, where there is one.
        for model, small in (
            ("anthropic/claude-opus-5.6", "anthropic/claude-haiku-5.5"),
            ("anthropic/claude-haiku-5.5", ""),
            ("grok-subscription/no-such-model", ""),
        ):
            address = f"{GEMS}/options/memory-model"
            told = client.get(address, params={"model": model}, headers=ben).json()
            assert told == {"model": small or model, "why": "small" if small else "own"}

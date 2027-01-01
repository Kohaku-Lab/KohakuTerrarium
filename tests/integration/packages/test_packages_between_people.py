"""A package goes from the one who made it to others: every way to get it, its next
versions, what it needs, and its end while somebody still works with it."""

import asyncio
import sys
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import httpx
import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.api.app import create_app
from kohakuterrarium.errors import ConfigNotFoundError, PackageNotInstalledError
from kohakuterrarium.launcher import settings as launcher_settings
from kohakuterrarium.packages import locations
from kohakuterrarium.packages.installed import newer
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.terminal.ktui.keys.stack import Place
from kohakuterrarium.terminal.ktui.pages.settings.sections import PACKAGES
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.async_utils import end_tasks
from tests.helpers.packages.git_tree import Tree
from tests.helpers.terminal.kt_here import kt_here
from tests.helpers.terminal.ktui_settings import hosted
from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.packages.market import announce, offers

BOB = "@plants/creatures/bob"
CONFIG = "creatures/bob/config.yaml"
TOOL = """
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Water(BaseTool):
    tool_name = "water"
    description = "Water a plant."

    async def _execute(self, args, **kwargs):
        return ToolResult(output=f"{args['plant']} has {amount} ml")
"""
SHOP = {
    "kohaku.yaml": "name: plants\nversion: 1.0.0\n",
    CONFIG: (
        "name: bob\nbase_config: '@pots/creatures/potter'\ntools:\n"
        "  - {name: water, type: package}\n"
    ),
}
POTS = {
    "kohaku.yaml": "name: pots\nversion: 1.0.0\n",
    "creatures/potter/config.yaml": "name: potter\nsystem_prompt: You make pots.\n",
}


def _tool(amount: int) -> str:
    return TOOL.replace("{amount}", str(amount))


def _manifest(version: str, pots: str, framework: str = "") -> str:
    return (
        f"name: plants\nversion: {version}\nframework: '{framework}'\n"
        "creatures: [{name: bob, description: Looks after plants.}]\n"
        "tools: [{name: water, module: plantkit.water, class: Water}]\n"
        f"packages: [{{name: pots, from: '{pots}'}}]\n"
    )


def _forget_code() -> None:
    for name in [name for name in sys.modules if name.split(".")[0] == "plantkit"]:
        del sys.modules[name]


@pytest.fixture
def friend(tmp_path, monkeypatch):
    """Two repositories of a friend: ``plants`` in one called plant-shop, and ``pots``."""
    monkeypatch.setattr(sys, "path", [*sys.path])
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    _forget_code()
    pots = Tree(tmp_path / "friend" / "pottery")
    for name, text in POTS.items():
        pots.write(name, text)
    pots.commit()
    plants = Tree(tmp_path / "friend" / "plant-shop")
    plants.write("kohaku.yaml", _manifest("1.0.0", pots.root.as_uri()))
    plants.write(CONFIG, SHOP[CONFIG])
    plants.write("plantkit/water.py", _tool(100))
    plants.commit()
    plants.git("tag", "v1.0.0")
    yield plants
    _forget_code()


@pytest.fixture
async def ask():
    """``ask(method, path, status, **json)`` to a KT, as its page does."""
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http:

        async def call(method: str, path: str, status: int = 200, **body):
            sent = {"content": body["content"]} if "content" in body else {"json": body}
            answer = await http.request(method, f"/api{path}", **sent)
            assert answer.status_code == status, answer.text
            return answer.json()

        yield call


async def _waters(creature, model) -> str:
    """What the model reads after it asked for its tool."""
    await creature.run("The fern, please.", timeout=30)
    return [m["content"] for m in model.last_messages if m["role"] == "tool"][-1]


def _model() -> ScriptedLLM:
    turn = [ScriptEntry(calls=[("water", {"plant": "fern"})]), "Done."]
    return ScriptedLLM(turn * 3)


async def test_a_package_from_its_install_to_its_end(
    friend, ask, tmp_path, monkeypatch, capsys
):
    """From the marketplace with the package it needs, two updates of a config the user
    edited, and its end while a creature of it runs."""
    listed = []

    def publish(tag: str, framework: str = ">=2") -> None:
        listed.insert(0, {"tag": tag, "framework": framework})
        entry = {"name": "plants", "repo": friend.root.as_uri(), "versions": listed}
        announce(tmp_path, [entry])

    with offers(tmp_path, []) as address:
        monkeypatch.setenv("KT_MARKETPLACE_SOURCES", address)
        monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "0")
        publish("v1.0.0", "<2.0.0")
        done = await ask("POST", "/catalog/marketplace/install", spec="@plants")
        brought, untried = (note["text"] for note in done["notes"])
        assert done["complete"] and "pots" in brought and "<2.0.0" in untried
        assert all(len(note["said"]) == 5 for note in done["notes"])
        root = locations.get_package_root("plants")

        async with Terrarium() as engine:
            model = _model()
            bob = await engine.add_creature(BOB, llm=model, io="headless")
            assert "fern has 100 ml" in await _waters(bob, model)
            assert "You make pots." in bob.agent.config.system_prompt

            # The user edits its config; the friend changes only the tool.
            mine = SHOP[CONFIG] + "max_iterations: 7\n"
            (root / CONFIG).write_text(mine, "utf-8")
            pots = (tmp_path / "friend" / "pottery").as_uri()
            friend.write("kohaku.yaml", _manifest("1.1.0", pots, ">=2"))
            friend.write("plantkit/water.py", _tool(200))
            friend.commit()
            friend.git("tag", "v1.1.0")
            publish("v1.1.0")
            done = await ask("POST", "/registry/plants/update")
            [stays] = (note["text"] for note in done["notes"])
            assert done["status"] == "ok" and CONFIG in stays
            assert (root / CONFIG).read_text("utf-8") == mine
            rows = {row["name"]: row for row in await ask("GET", "/studio/packages")}
            assert sorted(rows) == ["plants", "pots"]
            assert rows["plants"]["version"] == "1.1.0" and rows["plants"]["updates"]

            # Now the friend changes the same config.
            friend.write(CONFIG, SHOP[CONFIG] + "max_iterations: 3\n")
            friend.commit()
            friend.git("tag", "v1.2.0")
            publish("v1.2.0")
            done = await ask("POST", "/registry/plants/update")
            [aside] = (note["text"] for note in done["notes"])
            kept = Path(aside.partition("is kept in ")[2])
            assert (kept / CONFIG).read_text("utf-8") == mine
            assert "max_iterations: 3" in (root / CONFIG).read_text("utf-8")
            assert (await ask("POST", "/registry/plants/update"))["status"] == "newest"

            # The creature goes on with what it has; no new one starts.
            done = await ask("POST", "/registry/uninstall", name="plants")
            assert done["notes"] == [] and not root.exists()
            assert "fern has 100 ml" in await _waters(bob, model)
            with pytest.raises(PackageNotInstalledError):
                await engine.add_creature(BOB, llm=_model(), io="headless")
    # What it brought is still there, and removed by its own name.
    kt = kt_here(monkeypatch, capsys)
    told = await asyncio.to_thread(kt, "uninstall", "pots")
    assert "pots" in told
    assert await ask("GET", "/studio/packages") == []


PROVIDER = (
    "name: echoes\nversion: {version}\nllm_backends:\n"
    "  - {{name: echo, module: echoes, class: Echo, credentials: external}}\n"
)


async def test_a_package_that_is_behind_says_so(
    friend, ask, tmp_path, monkeypatch, capsys
):
    """One of the marketplace at an old version, one from git and a linked folder; then
    nobody can be asked."""
    echoes = Tree(tmp_path / "friend" / "echoes")
    for version in ("0.3.2", "0.4.8"):
        echoes.write("kohaku.yaml", PROVIDER.format(version=version))
        echoes.commit()
        echoes.git("tag", f"v{version}")
    garden = tmp_path / "garden"
    garden.mkdir()
    (garden / "kohaku.yaml").write_text("name: garden\nversion: 1.0.0\n", "utf-8")
    repo = {"repo": echoes.root.as_uri()}
    listed = [
        {"name": "echoes", "versions": [{"tag": "v0.4.8"}, {"tag": "v0.3.2"}], **repo},
        {"name": "garden", "versions": [{"tag": "v2.0.0"}], **repo},
    ]
    kt = kt_here(monkeypatch, capsys)

    async def install(spec: str, **more) -> None:
        await ask("POST", "/catalog/marketplace/install", spec=spec, **more)

    async def behind() -> dict:
        rows = await ask("GET", "/studio/packages")
        return {row["name"]: row["newer"] for row in rows if row["newer"]}

    with offers(tmp_path, listed) as address:
        monkeypatch.setenv("KT_MARKETPLACE_SOURCES", address)
        await install("@echoes@v0.3.2")
        await install(friend.root.as_uri())
        await asyncio.to_thread(kt, "install", "-e", str(garden))
        friend.commit()
        assert await newer.look() > newer.HOUR
        assert await behind() == {
            "echoes": {"version": "0.4.8", "linked": False},
            "garden": {"version": "2.0.0", "linked": True},
            "plant-shop": {"version": "", "linked": False},
        }
        rows = (await ask("GET", "/settings/backends"))["backends"]
        [echo] = [row for row in rows if row["name"] == "echo"]
        assert echo["newer"] == {
            "installed": "0.3.2",
            "version": "0.4.8",
            "linked": False,
        }
        assert not echo["model_discovery"]
        told = await asyncio.to_thread(kt, "list")
        assert "kt install @echoes" in told and "kt update plant-shop" in told
        assert "2.0.0" in told and "@garden" not in told

        await install("@echoes")
        await ask("POST", "/registry/plant-shop/update")
        assert list(await behind()) == ["garden"]
        # Within a day nobody is asked again.
        friend.commit()
        await newer.look()
        assert list(await behind()) == ["garden"]
        monkeypatch.setattr(newer, "DAY", 0.0)
        monkeypatch.setattr(newer, "HOUR", 0.0)
        await newer.look()
        assert list(await behind()) == ["garden", "plant-shop"]
    # Offline: what is known stays, and nothing else is said.
    friend.root.rename(tmp_path / "away")
    monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "0")
    await newer.look()
    assert list(await behind()) == ["garden", "plant-shop"]


async def test_a_kt_that_looks_for_nothing_by_itself_asks_when_a_list_is_opened(
    friend, ask, tmp_path, monkeypatch
):
    """The daily look stays away; the packages in ktui and the Library ask; switched on
    again it looks by itself."""
    monkeypatch.setenv("KT_MARKETPLACE_SOURCES", "http://127.0.0.1:9/none.yaml")
    for pause in ("DAY", "HOUR", "AFTER_START"):
        monkeypatch.setattr(newer, pause, 0.0)
    await ask("POST", "/catalog/marketplace/install", spec=friend.root.as_uri())

    def choose(mode: str) -> None:
        chosen = launcher_settings.load()
        chosen.update.mode = mode
        launcher_settings.save(chosen)

    async def kt_runs() -> None:
        looked = asyncio.Event()

        async def tell() -> None:
            looked.set()

        running = asyncio.create_task(newer.keep_looking(tell))
        await asyncio.wait_for(looked.wait(), 30)
        await end_tasks(running)

    async def behind() -> bool:
        rows = {row["name"]: row for row in await ask("GET", "/studio/packages")}
        return bool(rows["plant-shop"]["newer"])

    async def up_to_date_again() -> None:
        await ask("POST", "/registry/plant-shop/update")
        assert not await behind()
        friend.commit()

    friend.commit()
    choose("manual")
    await kt_runs()
    assert not await behind()

    engine, shell = await hosted(tmp_path)
    shell.page.show(Place(page="settings", item=PACKAGES))
    await shell.settle()
    assert await behind()
    rows = shell.page.read(PACKAGES).rows
    assert any("kt update plant-shop" in row.detail for row in rows)
    await engine.shutdown()

    await up_to_date_again()
    assert await ask("POST", "/studio/packages/look") == {"news": True}
    assert await behind()

    await up_to_date_again()
    choose("notify-on-launch")
    await kt_runs()
    assert await behind()


OLD_TOOL = "from kohakuterrarium.builtins.tools.search_memory import SearchMemoryTool\n"
NO_LOGIN = """
from kohakuterrarium.modules.trigger.base import BaseTrigger


class Post(BaseTrigger):
    async def _on_start(self):
        raise RuntimeError("No login for the post office")

    async def wait_for_trigger(self):
        return None
"""


async def test_old_packages_after_a_step_to_a_new_kt(
    friend, ask, tmp_path, monkeypatch, capsys
):
    """The first look asks although the list is new; the creature starts without what is
    gone and names the package; one press updates; then nobody answers."""
    whole = SHOP[CONFIG]
    friend.write(CONFIG, f"{whole}subagents: [plan]\n")
    friend.write("plantkit/water.py", OLD_TOOL + _tool(100))
    friend.commit()
    friend.git("tag", "-f", "v1.0.0")
    versions = [{"tag": "v1.0.0"}]
    entry = {"name": "plants", "repo": friend.root.as_uri(), "versions": versions}
    monkeypatch.setattr(marketplace, "running_version", lambda: "2.9.0")

    async def behind() -> list:
        return (await ask("GET", "/registry/newer"))["packages"]

    with offers(tmp_path, [entry]) as address:
        monkeypatch.setenv("KT_MARKETPLACE_SOURCES", address)
        await ask("POST", "/catalog/marketplace/install", spec="@plants")
        await newer.look()
        friend.write("kohaku.yaml", _manifest("1.1.0", (friend.root).as_uri()))
        friend.write(CONFIG, whole)
        friend.write("plantkit/water.py", _tool(200))
        friend.commit()
        friend.git("tag", "v1.1.0")
        versions.insert(0, {"tag": "v1.1.0"})
        announce(tmp_path, [entry])
        await newer.look()
        assert await behind() == []
        monkeypatch.setattr(marketplace, "running_version", lambda: "3.0.0")
        await newer.look()
        assert await behind() == [{"name": "plants", "version": "1.1.0"}]
        assert "plants 1.1.0" in newer.to_tell()
        assert newer.to_tell() == ""

        async with Terrarium() as engine:
            bob = await engine.add_creature(
                BOB, llm=ScriptedLLM(["Hello."]), io="headless", strict=True
            )
            assert (await bob.run("Hello?", timeout=30)).text == "Hello."
            notes = bob.get_status()["config_notes"]
        assert [note["package"] for note in notes] == ["plants", "plants"], notes
        for note in notes:
            assert "plants 1.0.0" in note["text"] and len(note["said"]) == 5
        [(name, new)] = newer.updates_for([note["text"] for note in notes]).items()
        assert (name, new.command) == ("plants", "kt update plants")

        done = await ask("POST", "/registry/update-all")
        assert (done["ok"], done["updated"]) == (True, 1)
        assert "Updated: plants" in [line["text"] for line in done["lines"]]
        assert await behind() == []
    # Offline: it is not called the newest, for nobody knows.
    monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "0")
    done = await ask("POST", "/registry/update-all")
    assert not done["ok"]
    assert "127.0.0.1 cannot be reached" in done["lines"][0]["text"]


TEAM = """terrarium:
  name: shop
  creatures:
    - {name: keeper, base_config: "@pots/creatures/potter"}
    - {name: bob, base_config: "@plants/creatures/bob"}
"""


async def test_the_page_hears_why_the_code_of_a_package_does_not_start(friend, ask):
    """Started, added, in a team, as a recipe and out of a saved session; what ran goes
    on without it, and all of them work once the package does."""
    post = "  - {name: post, type: package, module: plantkit.post, class: Post}\n"
    friend.write("plantkit/post.py", NO_LOGIN.replace("raise RuntimeError", "print"))
    friend.write(CONFIG, f"name: bob\ntriggers:\n{post}")
    friend.write("terrariums/shop/terrarium.yaml", TEAM)
    friend.commit()
    await ask(
        "POST", "/catalog/marketplace/install", spec=friend.root.as_uri(), name="plants"
    )
    shop, starts = "@plants/terrariums/shop", "/sessions/active/creature"
    saved = await ask("POST", starts, config_path=BOB)
    [row] = saved["creatures"]
    chat = f"/sessions/{saved['session_id']}/creatures/{row['creature_id']}/chat"
    await ask("POST", chat, message="Hello?")
    await ask("POST", f"/sessions/active/{saved['session_id']}/end")
    [kept] = (await ask("GET", "/sessions"))["sessions"]
    calm = (await ask("POST", starts, config_path="@pots/creatures/potter"))[
        "session_id"
    ]
    asked = [
        (starts, {"config_path": BOB}),
        (f"/sessions/active/{calm}/creatures", {"name": "guest", "config_path": BOB}),
        ("/sessions/active/terrarium", {"config_path": shop}),
        (f"/sessions/active/{calm}/recipes", {"config_path": shop}),
        (f"/persistence/resume/{kept['name']}/resume", {}),
    ]
    friend.write("plantkit/post.py", NO_LOGIN)
    friend.commit()
    await ask("POST", "/registry/plants/update")
    _forget_code()
    for path, body in asked:
        said = await ask("POST", path, 500, **body)
        assert said["detail"] == "plants 1.0.0: No login for the post office", path
        [left] = await ask("GET", "/sessions/active")
        [_potter] = await ask("GET", f"/sessions/active/{calm}/creatures")
        assert left["session_id"] == calm, path
    friend.write("plantkit/post.py", NO_LOGIN.replace("raise RuntimeError", "print"))
    friend.commit()
    await ask("POST", "/registry/plants/update")
    _forget_code()
    for path, body in asked:
        await ask("POST", path, **body)


@pytest.mark.parametrize(
    "way", ["git", "tag", "folder", "zip", "uploaded zip", "zip on the web"]
)
async def test_every_way_to_get_it(friend, ask, tmp_path, way):
    folder, archive = friend.root, tmp_path / "plant-shop-main.zip"
    with zipfile.ZipFile(archive, "w") as packed:
        for file in folder.rglob("*"):
            inside = file.relative_to(folder)
            if file.is_file() and inside.parts[0] != ".git":
                packed.write(file, f"plant-shop-main/{inside.as_posix()}")
    server = LocalHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    )
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    source = {
        "git": folder.as_uri(),
        "tag": f"{folder.as_uri()}@v1.0.0",
        "folder": str(folder),
        "zip": str(archive),
        "zip on the web": f"http://127.0.0.1:{server.server_port}/{archive.name}",
    }.get(way)
    try:
        if source is None:
            path = f"/catalog/marketplace/install-file?filename={archive.name}"
            done = await ask("POST", path, content=archive.read_bytes())
        else:
            done = await ask("POST", "/catalog/marketplace/install", spec=source)
    finally:
        server.shutdown()
        server.server_close()
    assert done["complete"] and "pots" in done["notes"][0]["text"]
    # Whatever the repository or the file is called, the package answers to its name.
    async with Terrarium() as engine:
        model = _model()
        bob = await engine.add_creature(BOB, llm=model, io="headless")
        assert "fern has 100 ml" in await _waters(bob, model)
    named = "plants" if way not in ("git", "tag") else "plant-shop"
    assert done["name"] == named
    status = {"git": "newest", "tag": None}.get(way, "skipped")
    updated = await ask("POST", "/registry/plants/update", 200 if status else 500)
    assert updated.get("status") == status
    await ask("POST", "/registry/uninstall", name="plants")
    assert locations.get_package_root(named) is None


async def test_what_it_needs_and_does_not_get(
    friend, ask, tmp_path, monkeypatch, capsys
):
    """A Python library nobody has and a package that is gone: it is installed all the
    same, says what is missing, and gets it later."""
    monkeypatch.setenv("PIP_NO_INDEX", "1")
    monkeypatch.setenv("UV_NO_INDEX", "1")
    pots = tmp_path / "friend" / "pottery"
    pots.rename(tmp_path / "away")
    library = "kt-test-no-such-library"
    manifest = _manifest("1.0.0", pots.as_uri())
    friend.write("kohaku.yaml", f"{manifest}python_dependencies: [{library}]\n")
    friend.commit()
    done = await ask(
        "POST", "/catalog/marketplace/install", spec=friend.root.as_uri(), name="plants"
    )
    texts = [note["text"] for note in done["notes"]]
    assert not done["complete"] and len(texts) == 2
    assert library in texts[0] and "pots" in texts[1]
    [row] = await ask("GET", "/studio/packages")
    assert (row["name"], row["lacks"], row["needs"]) == ("plants", [library], ["pots"])
    async with Terrarium() as engine:
        with pytest.raises(ConfigNotFoundError) as refused:
            await engine.add_creature(BOB, llm=_model(), io="headless")
    assert str(refused.value).endswith(f"kt install {pots.as_uri()}")

    kt = kt_here(monkeypatch, capsys)
    told = await asyncio.to_thread(kt, "update", "plants", ends=1)
    assert library in told
    (tmp_path / "away").rename(pots)
    done = await ask("POST", "/registry/plants/update")
    assert not done["complete"] and locations.get_package_root("pots") is not None
    # A version without the library is all there.
    friend.write("kohaku.yaml", _manifest("1.0.1", pots.as_uri()))
    friend.commit()
    done = await ask("POST", "/registry/plants/update")
    assert done["complete"] and done["notes"] == []

    # KT itself works with no such version: the update says so, and the old one stays.
    text = _manifest("1.0.2", pots.as_uri())
    friend.write("kohaku.yaml", f"{text}python_dependencies: ['httpx<0.1']\n")
    friend.commit()
    failed = await ask("POST", "/registry/plants/update", 500)
    assert failed["detail"].startswith("plants needs httpx<0.1") and failed["said"]
    [row] = [r for r in await ask("GET", "/studio/packages") if r["name"] == "plants"]
    assert (row["version"], row["lacks"]) == ("1.0.1", [])
    source = {"spec": friend.root.as_uri(), "name": "again"}
    failed = await ask("POST", "/catalog/marketplace/install", 500, **source)
    assert "httpx<0.1" in failed["detail"]
    assert locations.get_package_root("again") is None

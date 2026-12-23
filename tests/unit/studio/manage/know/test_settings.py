"""``studio/manage/know/settings``: every group of settings, with its value now."""

import re
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.api.app import create_app
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.studio.identity.llm.backends import save_backend_record
from kohakuterrarium.studio.identity.mcp.servers import save_servers
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.look import know
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.know.settings.show import ENTRIES, show, visible
from kohakuterrarium.utils import log_files

FRONTEND = Path(kohakuterrarium.__file__).parents[1] / "kohakuterrarium-frontend/src"
SECTIONS = FRONTEND / "features/settings/builtinSections.js"
CARD = re.compile(r'(?<!:)\bdata-place="([^"]+)"')
IDS = [entry.id for entry in ENTRIES]

# What changes a setting, and the entry that tells of it; None is no setting but a step
# of one. A new route has to be named here, and a new setting gets an entry.
ROUTES = {
    "/api/settings/backends": "own-providers",
    "/api/settings/codex-login": "subscriptions",
    "/api/settings/codex-login-stream": "subscriptions",
    "/api/settings/codex-reset-consume": "usage",
    "/api/settings/computer": "computer-places",
    "/api/settings/config-files": "config-files",
    "/api/settings/default-model": "models",
    "/api/settings/compact-model": "compaction-model",
    "/api/settings/drives": "drives",
    "/api/settings/keys": "keys",
    "/api/settings/logs": "logs",
    "/api/settings/mcp": "mcp",
    "/api/settings/module-defaults": "modules",
    "/api/settings/node": "node",
    "/api/settings/profiles": "models",
    "/api/settings/session-summary": "session-summary",
    "/api/settings/spawn": "spawn",
    "/api/settings/ui-prefs": "look",
    "/api/app/check": "version",
    "/api/app/feeds": "updates",
    "/api/app/open-session": None,
    "/api/app/rollback": "version",
    "/api/app/secret-store": "tray",
    "/api/app/settings": "updates",
    "/api/app/shims": "tray",
    "/api/app/update": "version",
    "/api/audit/ask": "audit",
    "/api/audit/forget": "audit",
    "/api/lab/clients": "machines",
    "/api/lab/pairing-tokens": "machines",
    "/api/node/restart": "node",
    "/api/node/start": "node",
    "/api/remote-access/close": "ways",
    "/api/remote-access/code": "ways",
    "/api/remote-access/devices": "devices",
    "/api/remote-access/open": "ways",
    "/api/remote-access/pages": "public-requests",
    "/api/remote-access/public": "public-requests",
    "/api/remote-access/requests": "devices",
    "/api/remote-access/self": "devices",
    "/api/remote-access/ways": "ways",
    "/api/setup/answered": None,
    "/api/setup/approvals": "approvals",
    "/api/setup/code": None,
    "/api/setup/connect": "first-model",
    "/api/setup/detect": "first-model",
    "/api/setup/dismiss": None,
    "/api/setup/reopen": "first-model",
    "/api/setup/start": None,
    "/api/setup/tutorial": "learn",
    "/api/setup/withdraw": "first-model",
}
WRITES = {"post", "put", "patch", "delete"}


class _Node:
    """The operations of the node that belong to other modules."""

    node_id = "_host"

    async def node_call(self, name, args, *, node):
        if name == "computer.settings":
            place = {"id": "wsl", "chosen": False, "status": "missing", "detail": "x"}
            return {"known": [place]}
        return [{"title": "Open door", "meaning": "Close it.", "level": "others"}]


def _here(tmp_path, *, user_id=None, **server):
    folder = tmp_path / "sessions"
    folder.mkdir(exist_ok=True)
    reach = Reach(session_dir=folder, user_id=user_id, server=lambda: server)
    return Here(_Node(), reach)


def test_every_section_and_card_of_the_page_has_an_entry():
    sections = set(
        re.findall(r'^    id: "([a-z-]+)"', SECTIONS.read_text("utf-8"), re.M)
    )
    in_page = {
        tuple(entry.page.split("/")[1:]): entry
        for entry in ENTRIES
        if entry.page.startswith("settings/")
    }
    assert sections == {section for section, _ in in_page}
    drawn: dict[str, str] = {}
    for folder in ("features/settings", "features/setup/settings"):
        for file in (FRONTEND / folder).rglob("*.vue"):
            for card in CARD.findall(file.read_text("utf-8")):
                assert card not in drawn, f"{card}: in {file.name} and {drawn[card]}"
                drawn[card] = file.name
    claimed = [
        card for (_, first), entry in in_page.items() for card in (first, *entry.cards)
    ]
    assert sorted(drawn) == sorted(claimed)


def test_every_card_in_a_section_can_be_pointed_at():
    """A group of rows in a settings section is a card, unless it is a part of one."""
    parts = {"ModelEditor.vue", "VariationEditor.vue", "DetailsGroup.vue"}
    for file in (FRONTEND / "features/settings").rglob("*.vue"):
        if file.name in parts:
            continue
        for tag in re.findall(r"<SettingsGroup\b[^>]*>", file.read_text("utf-8")):
            assert "data-place=" in tag, f"{file.name}: {tag}"


def test_every_route_that_changes_a_setting_has_an_entry():
    areas = {"/".join(route.split("/")[:3]) for route in ROUTES}
    found = {
        "/".join(path.split("/")[:4])
        for path, operations in create_app().openapi()["paths"].items()
        if "/".join(path.split("/")[:3]) in areas and WRITES & set(operations)
    }
    assert found == set(ROUTES)
    assert {entry for entry in ROUTES.values() if entry} <= set(IDS)


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
def test_every_entry_has_a_guide_that_says_where_it_is_set(language):
    assert len(IDS) == len(set(IDS))
    for page in {entry.guide for entry in ENTRIES}:
        assert guide.where_to_set(language, page).count("\n") >= 2, page


async def test_the_list_tells_every_value_and_the_way_to_it(tmp_path):
    save_prefs({"theme": "dark", "kt-locale": "zh-TW"})
    log_files.save_settings({"keep_days": 9})
    text = await show(_here(tmp_path))
    lines = {line.split(":")[0]: line for line in text.splitlines()[2:]}
    assert list(lines) == IDS
    assert "Now: theme dark, language zh-TW (/?open=settings/appearance/look)" in (
        lines["look"]
    )
    assert "deleted after 9 days" in lines["logs"]
    assert "1 of them to other people" in lines["audit"]
    unknown = {name for name, line in lines.items() if "not known from here" in line}
    assert unknown == {
        "account",
        "machines",
        "ways",
        "devices",
        "public-requests",
        "logins",
        "server",
    }


async def test_what_only_the_server_knows(tmp_path):
    here = _here(
        tmp_path,
        runs_host=True,
        address="http://127.0.0.1:9",
        accounts={
            "on": True,
            "name": "ann",
            "mode": "required",
            "registration": "invite",
            "count": 2,
            "host_token": True,
            "admin_token": False,
        },
        machines={
            "takes": True,
            "connected": [{"name": "attic", "version": "3.0", "private": False}],
            "away": ["cellar"],
        },
        remote={
            "state": "open",
            "way": "home",
            "address": "http://10.0.0.2:8443",
            "devices": ["phone"],
            "public": False,
        },
        logins=[{"title": "No login", "meaning": "m", "level": "others"}],
    )
    text = await show(here)
    assert "ann, administrator" in text and "not known" not in text
    assert "this computer and attic; away: cellar" in text
    assert "open over home network, address http://10.0.0.2:8443" in text
    assert (
        "accounts required (2; new ones: invite), host token set, admin token not"
        in (text)
    )
    machines = await show(here, "machines")
    assert "attic: connected, KT 3.0, connection not encrypted" in machines
    assert "(/?open=settings/sites/machines)" in machines
    assert "No login: m" in await show(here, "audit")


async def test_a_page_the_user_does_not_have_gets_no_address(tmp_path):
    here = _here(
        tmp_path,
        machines={"takes": False, "connected": [], "away": []},
        accounts={"on": False, "name": ""},
    )
    for name in ("machines", "server"):
        assert "/?open=" not in await show(here, name)


async def test_a_user_of_an_account_sees_only_their_own(tmp_path):
    here = _here(
        tmp_path,
        user_id=2,
        runs_host=False,
        accounts={"on": True, "name": "bob"},
        machines={"takes": False, "connected": [], "away": []},
    )
    text = await show(here)
    hidden = {entry.id for entry in ENTRIES if entry.host}
    assert {"keys", "models", "mcp", "ways", "logins", "audit"} <= hidden
    assert not hidden & {line.split(":")[0] for line in text.splitlines()}
    assert "bob, user" in text and text.endswith("belong to whoever runs it.")
    with pytest.raises(NotFoundError):
        await show(here, "keys")
    # Without a word of the server an account is taken for an ordinary one.
    assert visible(_here(tmp_path, user_id=2)) == visible(here)


async def test_a_page_of_the_guide_ends_with_what_is_set_now(tmp_path):
    here = _here(tmp_path)
    save_prefs({"kt-locale": "en"})
    log_files.save_settings({"keep_days": 9})
    for name, search in (
        ("settings", ""),
        ("guides/settings.md", ""),
        ("", "log files"),
    ):
        text = await know(here.service, here.reach, "guide", name, search)
        _, _, now = text.partition("## In this KT now")
        assert "Now: deleted after 9 days. [logs](/?open=settings/software/logs)" in now
    found = await know(here.service, here.reach, "guide", "", "log files")
    assert "(from guide/settings):\n| To do | Web page" in found
    assert "([words](/?open=guide/settings) opens this page" in await know(
        here.service, here.reach, "guide", "settings", ""
    )
    # What the question itself names comes too, also when another page fits it better.
    asked = await know(here.service, here.reach, "guide", "", "second computer")
    assert "[look]" not in asked and "on which creatures of this KT run too" in asked
    assert "the creatures stay here" in asked
    asked = await know(here.service, here.reach, "guide", "", "change the language")
    assert "[look](/?open=settings/appearance/look)" in asked
    asked = await know(here.service, here.reach, "guide", "", "make a creature")
    assert asked.count(" Now: ") < 8, "a word that fits everything adds nothing"
    cost = await know(here.service, here.reach, "guide", "cost", "")
    assert "Now: default none" in cost.partition("## In this KT now")[2]
    for name in ("concepts", "concepts/foundations/what-is-an-agent"):
        assert "In this KT now" not in await know(
            here.service, here.reach, "guide", name, ""
        )
    # An account hears nothing of what it does not have.
    bob = _here(tmp_path, user_id=2, runs_host=False)
    text = await know(bob.service, bob.reach, "guide", "asking-before-changes", "")
    assert "In this KT now" not in text


def test_every_page_a_setting_matters_in_exists():
    for entry in ENTRIES:
        for page in entry.matters_in:
            assert guide.find("en", page).name == page


async def test_one_entry_a_section_and_a_search(tmp_path):
    here = _here(tmp_path)
    one = await show(here, "approvals")
    assert "[words](/?open=settings/setup/approvals)" in one
    assert "from guide/asking-before-changes" in one and "| " in one
    section = await show(here, "providers")
    assert "keys: " in section and "own-providers: " in section
    found = await show(here, search="turn a tool off")
    assert [line.split(":")[0] for line in found.splitlines()[2:]] == ["modules"]
    assert "No setting fits" in await show(here, search="zebra")
    with pytest.raises(NotFoundError, match="there are: account"):
        await show(here, "nothing")


async def test_nothing_secret_is_ever_told(tmp_path):
    secret = "sk-Zebra4711Quagga"
    save_api_key("openai", secret)
    save_backend_record(
        name="mine",
        backend_type="openai",
        base_url=f"https://me:{secret}@models.example:8443/v1?key={secret}",
        api_key_env="",
    )
    save_servers(
        [
            {
                "name": "files",
                "transport": "http",
                "url": f"https://{secret}@mcp.example/{secret}?token={secret}",
                "env": {"TOKEN": secret},
                "headers": {"Authorization": f"Bearer {secret}"},
                "args": ["--token", secret],
            }
        ]
    )
    here = _here(tmp_path)
    told = [await show(here), *[await show(here, name) for name in IDS]]
    text = "\n".join(told)
    assert "mine at models.example:8443" in text
    assert "files: http at mcp.example, 2 variables or headers set" in text
    assert "set for openai" in text
    for at in range(len(secret) - 5):
        assert secret[at : at + 6] not in text


async def test_a_value_that_cannot_be_read_hides_no_other(tmp_path, monkeypatch):
    def broken():
        raise OSError("disk")

    monkeypatch.setattr(log_files, "load_settings", broken)
    text = await show(_here(tmp_path))
    assert len(text.splitlines()) == len(IDS) + 2
    assert re.search(r"^logs: .*not known from here", text, re.M)

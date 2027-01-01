"""``studio/manage/know/settings``: every group of settings, with its value now."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

import kohakuterrarium
from kohakuterrarium.api.app import create_app
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.hosting.running_server import RunningServer
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.studio.identity.llm.backends import save_backend_record
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record
from kohakuterrarium.studio.identity.mcp.servers import load_servers, save_servers
from kohakuterrarium.studio.identity.ui_prefs import (
    load_prefs,
    save_prefs,
    set_everywhere,
)
from kohakuterrarium.packages import locations
from kohakuterrarium.studio.manage.adjust import adjust
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.hosts import _Place
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.look import know
from kohakuterrarium.studio.manage.know.settings.entry import ACCESS, Here
from kohakuterrarium.studio.manage.know.settings.show import ENTRIES, show, visible
from kohakuterrarium.studio.manage.point.controls import controls
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.file.scope import FolderScope
from tests.helpers.system.login_starts import use_system

FRONTEND = Path(kohakuterrarium.__file__).parents[1] / "kohakuterrarium-frontend/src"
SECTIONS = (
    FRONTEND / "features/settings/builtinSections.js",
    FRONTEND / "features/setup/section.js",
)
CHANGED = FRONTEND / "state/settings/changedText.js"
# Their values are named by what the user calls them: a plugin, a package, a server.
NAMED_BY_THINGS = {
    *("modules", "packages", "mcp", "marketplaces", "drives", "creatures", "gems"),
    "service-outage",
}
# A card whose place is given by the script of its component.
GIVEN = {
    "package-providers": FRONTEND / "features/settings/providers/ProvidersSection.vue"
}
PLACES = FRONTEND / "features/places/places.js"
ROW = re.compile(r'<SettingsRow\b(?:[^>"]|"[^"]*")*?\s:?title="([^"]+)"')
TEXT = re.compile(r"t\([`']([^`']+)[`']")
# Rows of the settings page that ``kt_set`` does not change, by the text on them, and the
# entry that tells of them. A new row is named here, or ``changedText.js`` has its value.
TOLD_ROWS = {
    "recentlyDeleted.": "recently-deleted",
    "studioDelete.room": "recently-deleted",
    "appPlace.list": "ways",
    "atHand.": "at-hand",
    "browser.logins": "computer-places",
    "browser.program": "computer-places",
    "computer.new.": "computer-places",
    "computer.place.": "computer-places",
    "converter.row": "computer-places",
    "density.layout": "display",
    "density.room": "display",
    "enter.title": "display",
    "files.where.": "folders",
    "phoneFolders.row": "folders",
    "joined.": "machines-joined",
    "joining.": "machines-join",
    "lesson.": "lessons",
    "looks.shown": "pictures",
    "people.": "people",
    "phone.": "at-hand",
    "phonePrograms.title": "version",
    "providers.name.codex": "subscriptions",
    "remote.agents.": "agents",
    "remote.ask.waits": "devices",
    "remote.pages.": "public-requests",
    "remote.public.": "public-requests",
    "remote.self.title": "devices",
    "remote.way.": "ways",
    "settings.desktop.backendTitle": "tray",
    "settings.desktop.diagnosticsTitle": "tray",
    "settings.desktop.keychainTitle": "tray",
    "settings.desktop.runtimeTitle": "tray",
    "settings.desktop.stayTitle": "tray",
    "settings.desktop.terminalTitle": "tray",
    "settings.desktop.updateTitle": "tray",
    "settings.models.": "models",
    "settings.node.restart": "node",
    "settings.people.row": "disk-space",
    "settings.prefs.inAppIndicators": "notifications",
    "settings.push.": "notifications",
    "setup.practice": "learn",
    "shell.stats.savedSessions": "disk-space",
    "software.help": "details",
    "software.keep.": "updates",
    "textSize.place.": "text-size",
    "voiceModel.talkButton": "voice",
}
CARD = re.compile(r'(?<!:)\bdata-place="([^"]+)"')
IDS = [entry.id for entry in ENTRIES]

# What changes a setting, and the entry that tells of it; None is no setting but a step
# of one. A new route has to be named here, and a new setting gets an entry.
ROUTES = {
    "/api/settings/attention": "attention",
    "/api/settings/backends": "own-providers",
    "/api/settings/codex-login": "subscriptions",
    "/api/settings/codex-login-stream": "subscriptions",
    "/api/settings/codex-reset-consume": "usage",
    "/api/settings/browser": "computer-places",
    "/api/settings/computer": "computer-places",
    "/api/settings/config-files": "config-files",
    "/api/settings/default-model": "models",
    "/api/settings/compact-idle": "compaction-model",
    "/api/settings/compact-model": "compaction-model",
    "/api/settings/drives": "drives",
    "/api/settings/keys": "keys",
    "/api/settings/downloads": "downloads",
    "/api/settings/logs": "logs",
    "/api/settings/mcp": "mcp",
    "/api/settings/media": "computer-places",
    "/api/settings/module-defaults": "modules",
    "/api/settings/pictures": "picture-model",
    "/api/settings/voice": "voice-model",
    "/api/settings/node": "node",
    "/api/settings/profiles": "models",
    "/api/settings/session-summary": "session-summary",
    "/api/settings/spawn": "spawn",
    "/api/settings/ui-prefs": "look",
    "/api/app/at-login": "at-login",
    "/api/app/check": "version",
    "/api/app/feeds": "updates",
    "/api/app/old-copies": "left-files",
    "/api/app/open-session": None,
    "/api/app/restart": "version",
    "/api/app/rollback": "version",
    "/api/app/secret-store": "tray",
    "/api/app/settings": "updates",
    "/api/app/shims": "tray",
    "/api/app/update": "version",
    "/api/audit/ask": "audit",
    "/api/audit/forget": "audit",
    "/api/lab/clients": "machines",
    "/api/lab/joined": "machines-joined",
    "/api/lab/joining": "machines-join",
    "/api/lab/pairing-tokens": "machines-join",
    "/api/lab/ssh": "machines-ssh",
    "/api/node/restart": "node",
    "/api/node/start": "node",
    "/api/remote-access/agents": "agents",
    "/api/remote-access/close": "ways",
    "/api/remote-access/code": "ways",
    "/api/remote-access/devices": "devices",
    "/api/remote-access/machines": "machines-afar",
    "/api/remote-access/mine": "ways",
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
    "/api/setup/installs": "packages",
    "/api/setup/offers": "packages",
    "/api/setup/quiet": None,
    "/api/setup/reopen": "first-model",
    "/api/setup/start": None,
    "/api/setup/tutorial": "learn",
    "/api/setup/withdraw": "first-model",
}
WRITES = {"post", "put", "patch", "delete"}


class _Node:
    """The operations of the node that belong to other modules."""

    node_id = "_host"

    @property
    def engine(self):
        return self

    def list_creatures(self):
        return []

    def list_graphs(self):
        return []

    async def node_call(self, name, args, *, node):
        if name == "browser.settings":
            program = {"status": "can_set_up", "uses": ""}
            return {"open": False, "program": program, "logins": {"used": True}}
        if name == "computer.settings":
            place = {"id": "wsl", "chosen": False, "status": "missing", "detail": "x"}
            return {"known": [place]}
        return [{"title": "Open door", "meaning": "Close it.", "level": "others"}]


@pytest.fixture(autouse=True)
def starts_at_login(monkeypatch):
    return use_system(monkeypatch, "darwin")


def _here(tmp_path, *, user_id=None, **server):
    folder = tmp_path / "sessions"
    folder.mkdir(exist_ok=True)
    own = RunningServer(tmp_path / "home", ["--port", "9000"], "lab-Zebra4711")
    reach = Reach(
        session_dir=folder,
        user_id=user_id,
        server=lambda: server,
        own_server=lambda: own,
    )
    return Here(_Node(), reach)


def test_every_section_and_card_of_the_page_has_an_entry():
    sections = {
        section
        for file in SECTIONS
        for section in re.findall(
            r'^    id: "([a-z-]+)"', file.read_text("utf-8"), re.M
        )
    }
    in_page = {
        tuple(entry.page.split("/")[1:]): entry
        for entry in ENTRIES
        if entry.page.startswith("settings/")
    }
    assert sections == {section for section, _ in in_page}
    drawn: dict[str, str] = {}
    folders = "features/settings", "features/setup", "features/accounts/people"
    folders += ("features/converter",)
    for folder in folders:
        for file in (FRONTEND / folder).rglob("*.vue"):
            for card in CARD.findall(file.read_text("utf-8")):
                assert card not in drawn, f"{card}: in {file.name} and {drawn[card]}"
                drawn[card] = file.name
    claimed = [
        card for (_, first), entry in in_page.items() for card in (first, *entry.cards)
    ]
    for card, file in GIVEN.items():
        assert f'"{card}"' in file.read_text("utf-8")
    assert sorted([*drawn, *GIVEN]) == sorted(claimed)


def test_every_card_in_a_section_can_be_pointed_at():
    """A group of rows in a settings section is a card, unless it is a part of one."""
    parts = {"ModelEditor.vue", "VariationEditor.vue", "DetailsGroup.vue"}
    for file in (FRONTEND / "features/settings").rglob("*.vue"):
        if file.name in parts:
            continue
        for tag in re.findall(r"<SettingsGroup\b[^>]*>", file.read_text("utf-8")):
            assert "data-place=" in tag, f"{file.name}: {tag}"


def test_every_row_of_the_page_is_changed_or_told_of():
    """A switch added to a card that is there already is not missed."""
    changed = set(re.findall(r'": "([\w.]+)",$', CHANGED.read_text("utf-8"), re.M))
    found = set()
    folders = "features/settings", "features/setup", "features/accounts/people"
    folders += ("features/converter",)
    for folder in folders:
        for file in (FRONTEND / folder).rglob("*.vue"):
            for title in ROW.findall(file.read_text("utf-8")):
                found.update(TEXT.findall(title)[:1])
    assert len(found) > 40
    told = {row: [k for k in TOLD_ROWS if row.startswith(k)] for row in found - changed}
    assert not [row for row, by in told.items() if not by]
    assert {k for by in told.values() for k in by} == set(TOLD_ROWS)
    assert set(TOLD_ROWS.values()) <= set(IDS)


def test_every_page_a_link_can_open_is_told_of():
    """A new page of the rail gets an entry, or a control that leads to it."""
    listed = PLACES.read_text("utf-8").partition("const PLACES = {")[2]
    pages = set(re.findall(r"^  (\w+): ", listed.partition("\n}\n")[0], re.M))
    told = {entry.page.split("/")[0] for entry in ENTRIES if entry.page}
    told |= {control.place.split("/")[0] for control in controls().values()}
    # One pearl belongs to the page of all, `talk` is a conversation by its saved name, and
    # `tabs` are the addresses of older versions.
    assert pages == told | {"guide", "pearl", "tabs", "talk"}
    rail = (FRONTEND / "features/shell/rail/RailNav.vue").read_text("utf-8")
    assert set(re.findall(r'\{ id: "(\w+)", label', rail)) <= pages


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
    for page in {page for entry in ENTRIES for page in entry.matters_in}:
        assert guide.find(language, page).name == page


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
        "people",
        "machines",
        "machines-join",
        "machines-afar",
        "agents",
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
            "switch": {
                "state": "waiting",
                "reason": "port_in_use",
                "detail": "",
                "given": False,
                "address": None,
                "creatures": 3,
            },
        },
        remote={
            "state": "open",
            "way": "home",
            "address": "http://10.0.0.2:8443",
            "devices": ["phone"],
            "public": False,
            "agents": {
                "state": "open",
                "way": "ngrok",
                "address": "https://a.example/agents/mcp",
                "names": ["ChatGPT"],
                "folders": ["/work/site"],
            },
            "machines": {
                "state": "open",
                "address": "https://b.example",
                "names": ["laptop"],
            },
        },
        logins=[{"title": "No login", "meaning": "m", "level": "others"}],
    )
    text = await show(here)
    assert "ann, administrator" in text and "not known" not in text
    assert "this computer and attic; away: cellar" in text
    assert "open over home network, address http://10.0.0.2:8443" in text
    agents = await show(here, "agents")
    assert "https://a.example/agents/mcp; ChatGPT" in agents
    assert "folder: /work/site" in agents
    assert (
        "accounts required (2; new ones: invite), host token set, admin token not"
        in (text)
    )
    assert "open, address https://b.example; paired: laptop" in text
    machines = await show(here, "machines")
    assert "attic: connected, KT 3.0, connection not encrypted" in machines
    assert "(/?open=settings/sites/machines)" in machines
    switch = await show(here, "machines-join")
    assert "(/?open=settings/sites/machines-join)" in switch
    assert "nobody can join now: another program uses its port" in switch
    assert "machine.switch" in switch and "machines now: 3" in switch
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
        assert "Now: deleted after 9 days. [logs](/?open=settings/storage/logs)" in now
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


async def test_one_entry_a_section_and_a_search(tmp_path):
    here = _here(tmp_path)
    one = await show(here, "approvals")
    assert "[words](/?open=settings/runtime/approvals)" in one
    assert "from guide/asking-before-changes" in one and "| " in one
    section = await show(here, "providers")
    assert "keys: " in section and "own-providers: " in section
    found = await show(here, search="turn a tool off")
    assert [line.split(":")[0] for line in found.splitlines()[2:]] == ["modules"]
    assert "\nkeys: " in await show(here, search="OpenRouter")
    assert "No setting fits" in await show(here, search="zebra")
    videos = tmp_path / "sessions" / "big.artifacts" / "videos"
    videos.mkdir(parents=True)
    (videos / "a.mp4").write_bytes(b"0" * 3_000_000)
    space = await show(here, "sessions")
    assert "3.0 MB. Largest: big 3.0 MB" in space and "copies kept here" not in space
    # The copy of a session that runs on another machine lies in a folder of its own.
    (tmp_path / "sessions" / MIRROR_FOLDER).mkdir()
    (tmp_path / "sessions" / MIRROR_FOLDER / "far.kohakutr").write_bytes(b"0" * 10**6)
    space = await show(here, "sessions")
    assert "4.0 MB. Largest: big 3.0 MB, far 1.0 MB" in space
    assert "copies kept here" in space
    with pytest.raises(NotFoundError, match="there are: account"):
        await show(here, "nothing")


async def test_models_that_can_be_used_have_their_price_and_the_others_a_count(
    tmp_path,
):
    save_api_key("openai", "k")
    here = _here(tmp_path)
    text = await show(here, "models")
    assert "gpt-6-luna $0.1/$0.5" in text
    assert "claude-" not in text and "no key for anthropic" in text
    assert "claude-" in await show(here, "models/anthropic")
    assert "[@reasoning=" in await show(here, "models/openai")
    with pytest.raises(NotFoundError, match="there are: .*anthropic"):
        await show(here, "models/nobody")


def test_every_entry_says_whether_a_manager_changes_it():
    for entry in ENTRIES:
        assert (entry.write is None) == bool(entry.by_user), entry.id
    # Keys, logins, who gets in, and the files that hold them: only the user.
    assert {e.id for e in ENTRIES if e.by_user == ACCESS} == {
        *("account", "logins", "subscriptions", "keys", "first-model", "config-files"),
        *("own-providers", "package-providers", "chat-apps", "outside-agents"),
        *("ways", "devices", "agents", "public-requests", "audit"),
        *("machines", "machines-join", "machines-afar", "machines-joined", "people"),
        "machines-ssh",
    }


def test_the_page_has_words_for_every_value_a_manager_changes(tmp_path):
    here = _here(tmp_path)
    labels = re.findall(
        r'^  "([a-z_-]+\.[a-z_.-]+)": "[\w.]+",$', CHANGED.read_text("utf-8"), re.M
    )
    # A Gem has rare settings without a label; a label without its value is an error.
    of_gems = {one for one in labels if one.startswith("gems.")}
    values = {
        *next(e for e in ENTRIES if e.id == "gems").write.takes(here),
        *GemSettings().to_dict(),
    }
    assert of_gems <= {f"gems.{name}" for name in values}
    assert sorted(set(labels) - of_gems) == sorted(
        f"{entry.id}.{name}"
        for entry in ENTRIES
        if entry.write and entry.id not in NAMED_BY_THINGS
        for name in entry.write.takes(here)
    )


# A value each writer takes, and one that it refuses.
CHANGES = {
    "look": ({"theme": "Light", "language": "de"}, {"theme": "pink"}),
    "display": ({"zoom": "120%", "text_size": "larger"}, {"zoom": 9}),
    "notifications": ({"sound": "on"}, {"sound": "maybe"}),
    "spawn": ({"first": 4, "ratio": 0.25}, {"ratio": "x"}),
    "attention": ({"mode": "everyone", "messages": 4}, {"mode": "nobody"}),
    "image-context": ({"count": 7}, {"count": 0}),
    "session-summary": ({"source": "off"}, {"source": "tea"}),
    "service-outage": (
        {"acme": {"tries": 0, "first_wait": 60}},
        {"acme": {"tries": -1}},
    ),
    "models": (None, {"default": "no/such"}),
    "compaction-model": (
        {"model": "acme/cheap", "when_idle": "on"},
        {"when_idle": "perhaps"},
    ),
    "picture-model": (
        {"model": "gemini/gemini-nano-banana-3", "last_pictures": 3},
        {"last_pictures": 40},
    ),
    "voice-model": ({"model": "openai/gpt-transcribe"}, {"model": "nobody/x"}),
    "voice": ({"words": ["Karyo"], "read": "never", "pause": 2.5}, {"pause": 9}),
    "modules": ({"name": "permgate", "on": False}, {"name": "nothing", "on": True}),
    "mcp": ({"add": {"name": "files", "command": "srv"}}, {"add": {"name": "x"}}),
    "packages": (None, {"remove": "nothing"}),
    "approvals": ({"ask": False}, {"ask": "perhaps"}),
    "logs": ({"keep_days": 3}, {"keep_days": 1.5}),
    "open-file": ({"tell": "off"}, {"tell": "sometimes"}),
    "pictures": ({"faces": "off", "size": "none", "moves": "off"}, {"size": "huge"}),
    "tray": (
        {"tray": "on", "keep_awake": "never", "shortcut": "Ctrl+Alt+K"},
        {"keep_awake": "always"},
    ),
    "node": ({"process": "same"}, {"process": "elsewhere"}),
    "updates": (
        {"at_start": "manual", "stay_on": "3.0.1", "source": "https://mirror.example"},
        {"source": "http://mirror.example"},
    ),
    "downloads": (
        {"kind": "china", "own": ["https://github.com/=https://mirror.example/"]},
        {"own": ["http://github.com/"]},
    ),
    "computer-places": (
        {"browser": "on", "places": ["linux.docker"], "network": "off"},
        {"places": ["the moon"]},
    ),
    "at-login": ({"start_at_login": "on"}, {"start_at_login": "perhaps"}),
    "drives": (
        {"name": "goal", "on": "off", "runtime": {"retry": {"max_attempts": 9}}},
        {"name": "goal", "runtime": {"speed": 1}},
    ),
    "marketplaces": ({"add": "https://shelf.example/registry.yaml"}, {"remove": "x"}),
    "creatures": ({"creature": "@tmp", "model": "acme/cheap"}, {"creature": "nobody"}),
    "gems": (None, {"gem": "nobody", "purpose": "x"}),
}


async def test_a_change_tells_the_old_value_and_the_call_it_gives_undoes_it(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("KT_NODE_PROCESS", raising=False)
    here = _here(tmp_path)
    assert set(CHANGES) == {entry.id for entry in ENTRIES if entry.write}
    approvals.choose(True)
    save_prefs({"kt-locale": "en"})
    save_backend_record(
        name="acme",
        backend_type="openai",
        base_url="https://acme.example/v1",
        api_key_env="",
    )
    save_profile_record("cheap", "acme-small", "acme")
    folder = tmp_path / "scribe"
    folder.mkdir()
    (folder / "config.yaml").write_text("name: scribe\n", "utf-8")

    async def change(name, values):
        if (values or {}).get("creature") == "@tmp":
            values = {**values, "creature": str(folder)}
        args = {"setting": name, "values": values}
        return await adjust(here.service, here.reach, args)

    async def seen(name):
        one = f"creatures/{folder}" if name == "creatures" else name
        return await show(_here(tmp_path), one)

    for name, (good, bad) in CHANGES.items():
        with pytest.raises((InvalidRequestError, NotFoundError, ValueError)):
            await change(name, bad)
        with pytest.raises(InvalidRequestError, match="'values' is an object"):
            await change(name, None)
        if good is None:
            continue
        before = await seen(name)
        done = await change(name, good)
        assert done.did["do"] == "set" and done.did["setting"] == name
        assert (
            " → " in done.did["text"] and done.did["text"].split("; ")[0] in done.text
        )
        assert done.did["page"]
        assert [
            f"{c['name']}: {c['was']} → {c['now']}" for c in done.did["changes"]
        ] == (done.did["text"].split("; "))
        assert (await change(name, good)).did is None, "it is so already"
        assert await seen(name) != before, name
        for back in re.findall(
            r"^Back: kt_set\(.*, values=(\{.*\})\)$", done.text, re.M
        ):
            await change(name, json.loads(back))
        assert await seen(name) == before, name


async def test_of_a_section_with_two_groups_it_has_to_say_which(tmp_path):
    here = _here(tmp_path)
    with pytest.raises(InvalidRequestError, match="look, display"):
        await adjust(here.service, here.reach, {"setting": "appearance"})


async def test_a_kt_that_cannot_start_at_login_says_so(tmp_path):
    """The desktop app starts itself, and ``ktui`` has no server."""
    here = _here(tmp_path)
    here = Here(here.service, replace(here.reach, own_server=lambda: None))
    told = await show(here, "at-login")
    assert "not possible in this KT" in told and "/?open=" not in told
    change = {"setting": "at-login", "values": {"start_at_login": "on"}}
    with pytest.raises(InvalidRequestError, match="setting 'tray'"):
        await adjust(here.service, here.reach, change)


async def test_an_account_changes_what_its_page_changes(tmp_path):
    bob = _here(tmp_path, user_id=2, runs_host=False, changes_host=False)
    look = {"setting": "look", "values": {"theme": "light"}}
    assert (await adjust(bob.service, bob.reach, look)).did
    assert load_prefs(2)["theme"] == "light" and load_prefs()["theme"] == "system"
    with pytest.raises(NotFoundError):
        await adjust(bob.service, bob.reach, {"setting": "logs", "values": {}})
    # One who runs it, where the page asks for the admin token.
    owner = _here(tmp_path, runs_host=True, changes_host=False)
    assert "[kt_set]" not in _line(await show(owner), "logs")
    assert "[kt_set]" in _line(await show(owner), "look")
    kept = {"setting": "logs", "values": {"keep_days": 1}}
    refused = await adjust(owner.service, owner.reach, kept)
    assert refused.did is None and "admin token" in refused.text
    assert log_files.load_settings().keep_days != 1


def _line(text, name):
    return next(x for x in text.splitlines() if x.startswith(f"{name}: "))


async def test_what_a_browser_chose_is_no_order_for_the_others(tmp_path):
    save_prefs({"theme": "dark"})
    assert not set_everywhere(load_prefs())
    here = _here(tmp_path)
    change = {"setting": "look", "values": {"theme": "light"}}
    await adjust(here.service, here.reach, change)
    first = set_everywhere(load_prefs())
    assert list(first) == ["theme"]
    save_prefs({"theme": "dark"})
    assert set_everywhere(load_prefs()) == first
    await adjust(here.service, here.reach, change)
    assert set_everywhere(load_prefs())["theme"] > first["theme"]


async def test_a_key_given_to_an_mcp_server_is_not_repeated(tmp_path):
    here, secret = _here(tmp_path), "sk-Zebra4711Quagga"
    server = {"name": "s", "command": f"srv --key {secret}", "env": {"K": secret}}
    args = {"setting": "mcp", "values": {"add": server}}
    done = await adjust(here.service, here.reach, args)
    assert load_servers()[0]["env"] == {"K": secret}
    server["connect_timeout"] = secret
    with pytest.raises(InvalidRequestError) as wrong:
        await adjust(here.service, here.reach, args)
    gone = {"setting": "mcp", "values": {"remove": "s"}}
    removed = await adjust(here.service, here.reach, gone)
    told = f"{done.text}{done.did}{wrong.value}{removed.text}{removed.did}"
    assert secret not in told and "1 variables or headers set" in told


async def test_a_creature_is_changed_in_its_file_and_a_key_in_it_is_not_told(
    tmp_path, monkeypatch
):
    here, secret = _here(tmp_path), "sk-Zebra4711Quagga"
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    file = tmp_path / "packages" / "crew" / "creatures" / "scribe" / "config.yaml"
    file.parent.mkdir(parents=True)
    file.write_text(
        "name: scribe  # mine\ncontroller:\n  llm: a/b\n  max_tokens: 5\n"
        f"mcp_servers:\n  - name: x\n    env: {{K: {secret}}}\n",
        "utf-8",
    )
    name = str(file.parent)

    async def change(**values):
        args = {"setting": "creatures", "values": {"creature": name, **values}}
        return await adjust(here.service, here.reach, args)

    done = await change(config={"controller": {"max_tokens": 9}}, description="Writes.")
    assert "controller.max_tokens: 5 → 9" in done.text
    assert "description: not there → Writes." in done.text
    assert done.text.count("installed package crew") == 1
    text = file.read_text("utf-8")
    assert "# mine" in text and "llm: a/b" in text and secret in text
    gone = await change(config={"mcp_servers": None})
    assert secret not in file.read_text("utf-8")
    assert "Back:" not in gone.text and "held a key" in gone.text
    with pytest.raises(InvalidRequestError, match="may hold a key") as wrong:
        await change(config={"controller": {"api_key": secret}})
    told = done.text + gone.text + str(gone.did) + str(wrong.value)
    assert secret not in told + await show(here, f"creatures/{name}")


async def test_a_user_of_an_account_changes_only_creatures_of_their_own(tmp_path):
    for name in ("own", "shared"):
        (tmp_path / name / "scribe").mkdir(parents=True)
        (tmp_path / name / "scribe" / "config.yaml").write_text("name: s\n", "utf-8")
    scope = FolderScope([tmp_path / "own"], readable=[tmp_path / "shared"])
    account = {
        "session_dir": str(tmp_path),
        "user_id": 2,
        "folders": scope.given,
    }
    reach = await _Place().reach(account)

    async def describe(name):
        values = {"creature": str(tmp_path / name / "scribe"), "description": "x"}
        await adjust(_Node(), reach, {"setting": "creatures", "values": values})

    await describe("own")
    with pytest.raises(InvalidRequestError, match="for everybody"):
        await describe("shared")
    told = [
        (tmp_path / n / "scribe" / "config.yaml").read_text() for n in ("own", "shared")
    ]
    assert "description: x" in told[0] and told[1] == "name: s\n"


async def test_an_address_with_a_key_in_it_is_not_told(tmp_path):
    here, secret = _here(tmp_path), "sk-Zebra4711Quagga"
    feed = {"source": f"https://mirror.example/?key={secret}"}
    shelf = {"add": f"https://me:{secret}@shelf.example/r.yaml"}
    told = ""
    for setting, values in (
        ("updates", feed),
        ("updates", {"source": "github"}),
        ("marketplaces", shelf),
        ("marketplaces", {"remove": "shelf.example"}),
    ):
        args = {"setting": setting, "values": values}
        done = await adjust(here.service, here.reach, args)
        told += f"{done.text}{done.did}{await show(here, setting)}"
    assert "mirror.example" in told and "shelf.example" in told
    assert secret not in told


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

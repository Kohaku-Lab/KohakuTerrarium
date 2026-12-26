"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.palette.sources`."""

from collections import Counter
from types import SimpleNamespace

import pytest

import kohakuterrarium.terminal.ktui.palette.sources as sources
from kohakuterrarium.terminal.ktui.palette.rank import found
from kohakuterrarium.terminal.ktui.settings.kept import Kept
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.settings.settings import Settings
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from kohakuterrarium.utils.wording.language import LANGUAGES, prefer

PRESETS = [
    {"name": "gpt-6-luna", "provider": "openai", "model": "gpt-6-luna"},
    {"name": "no-key", "provider": "other", "available": False},
]


def _shell(mode="fullscreen"):
    """Two creatures in one graph, with a direct channel each as a recipe makes them."""

    def entry(name, *jobs):
        view = SimpleNamespace(
            name=name,
            unread=2 if name == "lead" else 0,
            usage=SimpleNamespace(model="openai/gpt-6-luna"),
            jobs={j.job_id: j for j in jobs},
            traces=SimpleNamespace(items={}),
            outage=None,
        )
        agent = SimpleNamespace(
            llm_identifier=lambda: "openai/gpt-6-luna",
            input=SimpleNamespace(_user_commands={}),
        )
        creature = SimpleNamespace(creature_id=f"id-{name}", graph_id="g")
        return SimpleNamespace(view=view, agent=agent, creature=creature)

    job = Job("j1", "bash", kind="tool", started=0.0)
    entries = {"id-coder": entry("coder", job), "id-lead": entry("lead")}
    graph = SimpleNamespace(
        creature_ids=set(entries),
        channels={
            "coder": ChannelInfo("coder", "Direct channel to coder", direct=True),
            "lead": ChannelInfo("lead", "Direct channel to lead", direct=True),
            "review": ChannelInfo("review", "what to look at"),
        },
    )
    asked = [
        SimpleNamespace(id=i, title=t, body="b", view=entries["id-coder"].view)
        for i, t in (("q1", "Allow tool: bash?"), ("q2", "Allow tool: edit?"))
    ]
    module = {"type": "plugin", "name": "repeat_guard", "enabled": True}
    modules = SimpleNamespace(loaded={"id-coder": [module, {**module, "type": "tool"}]})
    listed = SimpleNamespace(presets=PRESETS, lists={})
    shell = SimpleNamespace(
        mode=mode,
        config=KtuiConfig(),
        models=SimpleNamespace(listed=lambda entry: listed, called=str),
        engine=SimpleNamespace(get_graph=lambda gid: graph),
        entries=entries,
        focus_id="id-coder",
        multi=True,
        focused=entries["id-coder"],
        is_busy=lambda e: e.view.name == "lead",
        interactions=SimpleNamespace(items=asked),
        chrome=SimpleNamespace(
            channel=None,
            page="chat",
            pages=SimpleNamespace(settings=SimpleNamespace(modules=modules)),
        ),
    )
    shell.kept, shell.settings = Kept(shell), Settings(shell)
    return shell


def test_the_order_with_no_words():
    kinds = []
    for entry in sources.entries(_shell()):
        if not kinds or kinds[-1] != entry.kind:
            kinds.append(entry.kind)
    assert kinds == [
        "needs you · coder",
        "creature",
        "running",
        "channel",
        "creature",
        "channel",
        "new session",
        "creature",
        "command",
        "model for coder",
        "plugin",
        "settings",
        "page",
        "on the web page",
        "documentation",
    ]


def test_what_waits_comes_oldest_first_and_only_opens():
    first, second = sources.waiting(_shell())
    assert (first.action, second.action) == ("waiting:q1", "waiting:q2")


def test_direct_channels_never_appear():
    shell = _shell()
    assert [e.name for e in sources.channels(shell)] == ["#review"]
    actions = [e.action for e in sources.entries(shell)]
    assert "channel:coder" not in actions and "channel:lead" not in actions


def test_the_conversation_on_screen_is_left_out():
    shell = _shell()
    (lead,) = sources.creatures(shell)
    assert lead.name == "lead" and lead.about.startswith("working · 2 new")
    shell.chrome.channel = SimpleNamespace(name="review")
    assert [e.name for e in sources.creatures(shell)] == ["coder", "lead"]
    assert sources.channels(shell) == []


def test_models_that_cannot_be_used_are_left_out():
    (model,) = sources.models(_shell())
    assert model.action == "model:openai/gpt-6-luna"
    assert model.about.startswith("in use") and model.kind == "model for coder"


def test_a_command_that_needs_more_is_filled_in_not_run():
    actions = {e.name: e.action for e in sources.commands(_shell())}
    assert actions["/focus"] == "fill:focus" and actions["/theme"] == "command:theme"


def test_inline_has_no_pages():
    listed = sources.entries(_shell(mode="inline"))
    assert not [e for e in listed if e.action.startswith("page:")]
    actions = [e.action for e in listed]
    assert "settings:providers" in actions and "settings:behaviour" in actions


@pytest.mark.parametrize(
    ("mode", "name", "action"),
    [
        ("fullscreen", "Log files", "settings:KT itself/logs:"),
        ("fullscreen", "Language", "settings:look/language"),
        ("fullscreen", "Layout", "settings:look/pick:renderer"),
        ("inline", "Language", "settings:display/set:language"),
    ],
)
def test_a_setting_is_gone_to_by_its_own_name(mode, name, action):
    [found] = [e for e in sources.entries(_shell(mode=mode)) if e.name == name]
    assert found.action == action


@pytest.fixture
def spoken():
    yield prefer
    prefer(None)


@pytest.mark.parametrize("mode", ["fullscreen", "inline"])
@pytest.mark.parametrize("language", LANGUAGES)
def test_no_two_entries_have_one_name_in_any_language(language, mode, spoken):
    """Nobody can tell what two of one name do; each leads to a place of its own."""
    spoken(language)
    shell = _shell(mode)
    shell.draws = SimpleNamespace(words=lambda entry: "as in Settings")
    screens = {"type": "plugin", "name": "browser", "group": "screens"}
    shell.chrome.pages.settings.modules.loaded["id-coder"].append(screens)
    listed = sources.entries(shell)
    actions = {entry.action for entry in listed}
    assert {"draws:id-coder", "plugins:screens", "web:settings/computer"} <= actions
    assert [
        n for n, times in Counter(e.name for e in listed).items() if times > 1
    ] == []
    assert len(actions) == len(listed)


@pytest.mark.parametrize(("language", "word"), [("en", "model"), ("zh-TW", "模型")])
def test_the_model_of_the_creature_on_screen_is_found_first(language, word, spoken):
    spoken(language)
    shell = _shell()
    shell.draws = SimpleNamespace(words=lambda entry: "as in Settings")
    listed = sources.entries(shell)
    assert found(listed, word)[0].action == "settings:model"
    # as the web page calls what draws
    draws = {e.action for e in found(listed, say("Model for pictures"))}
    assert draws == {"draws:id-coder", "settings:models/model:pictures"}


def test_a_source_that_fails_leaves_the_others():
    shell = _shell()
    shell.models.listed = lambda entry: 1 / 0
    kinds = {e.kind for e in sources.entries(shell)}
    assert "plugin" in kinds and "model for coder" not in kinds


def test_an_agent_outside_kt_says_whether_it_waits():
    shell = _shell()
    shell.entries["id-lead"].creature.guest = {"waiting": True, "last_seen": 0}
    (lead,) = sources.creatures(shell)
    assert (lead.icon, lead.about) == (
        "◇",
        "waits for messages · 2 new · outside KT",
    )

"""Mistakes in the files of a creature or a recipe: which file and key is named."""

import re

import pytest

from kohakuterrarium.bootstrap.triggers import create_trigger
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.words import LANGUAGES, in_all_languages
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger import TimerTrigger
from kohakuterrarium.terrarium.config import load_terrarium_config
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

BUILDS_ON_BASE = "base_config: ./base\n"


def _creature(folder, own, base=None):
    """A creature folder; ``base`` is the config of the one it builds on."""
    (folder / "config.yaml").write_text(own, encoding="utf-8")
    if base is not None:
        (folder / "base").mkdir()
        (folder / "base" / "config.yaml").write_text(base, encoding="utf-8")
    return folder


def _said_everywhere(english, *kept):
    """``english`` in every language keeps ``kept`` and leaves no English words behind."""
    said = in_all_languages(english)
    assert set(said) == set(LANGUAGES), english
    for language, text in said.items():
        assert all(one in text for one in kept), text
        prose = re.sub(r"`[^`]*`|'[^']*'|\{.*\}", "", text.replace(kept[0], ""))
        if language != "de":
            assert not re.search(r"[a-z]{2,} [a-z]{2,}", prose), text


# What is written, and the key the sentence must name.
UNREADABLE = [
    ("tools: 5", "tools"),
    ("tools: {read: {}}", "tools"),
    ("tools: [read, 5]", "tools[1]"),
    ("tools: [read, ]\nsubagents: [null]", "subagents[0]"),
    ("triggers: timer", "triggers"),
    ("triggers: [timer, 7]", "triggers[1]"),
    ("triggers: [channel]", "channel"),
    ("triggers: [custom]", "module"),
    ("triggers: [{type: channel, channel: [a]}]", "channel"),
    ("plugins: [[budget]]", "plugins[0]"),
    ("input: cli", "input"),
    ("output: stdout", "output"),
    ("output: {named_outputs: {log: file}}", "output.named_outputs.log"),
    ("output: {type: [stdout]}", "output.type"),
    ("controller: my-model", "controller"),
    ("mcp_servers: 5", "mcp_servers"),
    ("memory: on it", "memory"),
    ("termination: 5", "termination"),
    ("termination: {max_turns: many}", "termination.max_turns"),
    ("system_prompt: [a, b]", "system_prompt"),
    ("system_prompt_file: [a.md]", "system_prompt_file"),
    ("prompt_context_files: {rules: 5}", "prompt_context_files.rules"),
    ("base_config: [a]", "base_config"),
    ("max_messages: few", "max_messages"),
    ("temperature: hot", "temperature"),
    ("controller: {temperature: hot}", "controller.temperature"),
    ("controller: {llm: 5}", "controller.llm"),
    ("controller: {extra_body: [a]}", "controller.extra_body"),
    ("compact: 5", "compact"),
    ("compact: {target: half}", "compact.target"),
    ("tool_format: {begin: x}", "tool_format.begin"),
    ("output_wiring: [{with_content: true}]", "output_wiring[0]"),
    ("mcp_tool_listing: verbose", "mcp_tool_listing"),
    ("subagent_models: []", "subagent_models"),
    ("subagent_models: {1: fast}", "subagent_models"),
    ("child_models: {worker: {}}", "child_models"),
    ("child_models: {default: ' '}", "child_models"),
    ("child_models: {worker: fast, ' worker ': slow}", "child_models"),
    ("spawn: 3", "spawn"),
    ("spawn: {depth: 2}", "depth"),
    ("spawn: {limit: -1}", "spawn.limit"),
    ("spawn: {first: true}", "spawn.first"),
    ("spawn: {first: 1.5}", "spawn.first"),
    ("spawn: {ratio: 1.5}", "spawn.ratio"),
    ("spawn: {ratio: true}", "spawn.ratio"),
    ("- tools", "the file"),
    ("name: x\ntools: [read", "line 2"),
]


@pytest.mark.parametrize(("text", "key"), UNREADABLE, ids=lambda one: str(one)[:40])
def test_an_unreadable_part_is_named_with_its_file(tmp_path, text, key):
    folder = _creature(tmp_path, text)
    with pytest.raises(ConfigError) as told:
        Agent(load_agent_config(folder), llm=ScriptedLLM(["ok"]))
    said = str(told.value)
    assert said.startswith(str(folder / "config.yaml")) and key in said
    named = [key] if " " not in key else []
    _said_everywhere(said, str(folder / "config.yaml"), *named)


@pytest.mark.parametrize(
    ("own", "base", "file"),
    [
        ("tools: [read]\n", "tools: [bash, 5]\n", "base/config.yaml"),
        ("tools: [read, 5]\n", "tools: [bash]\n", "config.yaml"),
        ("", "base_config: 5\n", "base/config.yaml"),
        ("", "- tools\n", "base/config.yaml"),
        ("no_inherit: 5\n", "tools: [bash]\n", "config.yaml"),
    ],
)
def test_the_file_with_the_mistake_is_named(tmp_path, own, base, file):
    folder = _creature(tmp_path, BUILDS_ON_BASE + own, base)
    with pytest.raises(ConfigError) as told:
        load_agent_config(folder)
    assert str(told.value).startswith(f"{folder / file}: ")


def test_a_limit_of_the_base_is_told_with_the_file_of_the_base(tmp_path):
    folder = _creature(tmp_path, BUILDS_ON_BASE, "termination: {max_turns: many}\n")
    with pytest.raises(ConfigError) as told:
        Agent(load_agent_config(folder), llm=ScriptedLLM(["ok"]))
    assert str(folder / "base" / "config.yaml") in str(told.value)


def test_a_mistake_in_the_base_that_the_creature_replaces_does_no_harm(tmp_path):
    own = BUILDS_ON_BASE + "output: {type: none}\nno_inherit: [tools]\n"
    base = "output: stdout\ntools: [[a]]\ntriggers: [timer]\n"
    config = load_agent_config(_creature(tmp_path, own, base))
    assert (config.output.type, config.tools) == ("none", [])
    assert [t.type for t in config.triggers] == ["timer"]


def _plain(folder):
    (folder / "plain").mkdir()
    return _creature(folder / "plain", "name: plain\n")


def test_an_empty_block_counts_as_not_written(tmp_path):
    empty = """controller:
input:
output: {named_outputs: }
triggers:
tools:
subagents:
plugins:
compact: {threshold: }
termination: {max_turns: }
system_prompt:
max_messages:
output_wiring:
subagent_models:
skill_index_budget_bytes:
"""
    config = load_agent_config(_creature(tmp_path, empty))
    plain = load_agent_config(_plain(tmp_path))
    for key in ("tools", "triggers", "subagents", "system_prompt", "max_messages"):
        assert getattr(config, key) == getattr(plain, key)
    assert config.skill_index_budget_bytes == plain.skill_index_budget_bytes
    Agent(config, llm=ScriptedLLM(["ok"]))


def test_a_trigger_may_be_a_name_alone(tmp_path):
    config = load_agent_config(_creature(tmp_path, "triggers: [timer, context]\n"))
    timer, context = (
        create_trigger(entry, None, None, strict=True) for entry in config.triggers
    )
    assert isinstance(timer, TimerTrigger) and type(context) is not type(timer)


def test_a_trigger_class_says_which_option_it_needs(tmp_path):
    (tmp_path / "own.py").write_text(
        "from kohakuterrarium.modules.trigger import TimerTrigger\n"
        "class Feed(TimerTrigger):\n"
        "    def __init__(self, url):\n"
        "        super().__init__()\n",
        encoding="utf-8",
    )
    entry = "{type: custom, module: ./own.py, class: Feed%s}"
    folder = _creature(tmp_path, f"triggers: [{entry % ''}]\n")
    with pytest.raises(ConfigError, match="`url`"):
        Agent(load_agent_config(folder), llm=ScriptedLLM(["ok"]))
    # It has no place for a prompt, and none is given.
    _creature(tmp_path, f"triggers: [{entry % ', url: here'}]\n")
    Agent(load_agent_config(folder), llm=ScriptedLLM(["ok"]))


@pytest.mark.parametrize(
    ("text", "key", "meant"),
    [
        ("trigers: [timer]", "trigers", "triggers"),
        ("controller: {temprature: 1}", "controller.temprature", "temperature"),
        ("compact: {treshold: 0.5}", "compact.treshold", "threshold"),
        (
            "triggers: [{type: timer, intervall: 5}]",
            "triggers[0].intervall",
            "interval",
        ),
        ("triggers: [{type: channel}]", "triggers[0]", "channel"),
        (
            "triggers: [{type: timer, name: tick}, {type: context, name: tick}]",
            "name",
            "tick",
        ),
        ("mcp_servers: [files]", "mcp_servers[0]", "command"),
        ("mcp_servers: [{name: post, enabled: true}]", "mcp_servers[0]", "post"),
        ("mcp_servers: [{name: a, enabled: maybe}]", "mcp_servers[0].enabled", "on"),
        ("system_prompt_file: gone.md", "system_prompt_file", "gone.md"),
        ("plugins: {budget: {}}", "plugins", "[budget]"),
        *(
            (text, key, "sanitize_orphan_tool_calls")
            for text, key in (
                ("sanitize_orphan_tool_calls: true", "sanitize_orphan_tool_calls"),
                (
                    "controller: {sanitize_orphan_tool_calls: false}",
                    "controller.sanitize_orphan_tool_calls",
                ),
            )
        ),
        ("tools: [{name: read, doc: a.md}]", "tools[0].doc", "prompts/tools/read.md"),
        (
            "plugins: [{name: sandbox, options: {env: filtered, tmp: private}}]",
            "plugins[0]",
            "env, tmp",
        ),
    ],
)
def test_what_has_no_effect_is_noted_and_loads(tmp_path, text, key, meant):
    folder = _creature(tmp_path, text)
    [note] = load_agent_config(folder).notes
    assert note.startswith(str(folder / "config.yaml"))
    assert f"`{key}`" in note and meant in note
    _said_everywhere(note, str(folder / "config.yaml"), key, meant)


def test_a_creature_that_runs_all_the_same_names_what_it_cannot_use(tmp_path):
    text = """trigers: [timer]
look: blue
tools: [reed]
plugins: [gone, {name: lost, type: custom, module: lost.py, class: Lost}]
subagents: [{name: explore, temperature: 1}, nobody]
"""
    config = load_agent_config(_creature(tmp_path, text))
    notes = Agent(config, llm=ScriptedLLM(["ok"]), strict=False).config_notes
    for name in ("trigers", "blue", "reed", "gone", "lost", "explore", "nobody"):
        [note] = [one for one in notes if f"{name}'" in one or f"`{name}`" in one]
        _said_everywhere(note, name)


def test_a_limit_that_is_switched_off_or_replaced_does_no_harm(tmp_path):
    text = "compact: {enabled: false, target: half}\ntemperature: hot\n"
    text += "controller: {temperature: 0.2}\n"
    assert load_agent_config(_creature(tmp_path, text)).temperature == 0.2


def test_known_and_unlike_keys_get_no_note(tmp_path):
    text = "tools: [read]\nmy_own_notes: 5\ninput: {type: cli, exit_commands: [bye]}\n"
    assert load_agent_config(_creature(tmp_path, text)).notes == []


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("- a", ["the file"]),
        ("terrarium: 5", ["terrarium"]),
        ("terrarium: {creatures: 5}", ["creatures"]),
        ("terrarium: {creatures: {a: {}}}", ["creatures"]),
        ("terrarium: {creatures: [a]}", ["creatures[0]"]),
        ("terrarium: {creatures: [{base_config: ./a}]}", ["creatures[0]", "name"]),
        ("terrarium: {creatures: [{name: a, channels: [b]}]}", ["'a'", "channels"]),
        (
            "terrarium: {creatures: [{name: a, channels: {listen: 5}}]}",
            ["'a'", "channels.listen"],
        ),
        ("terrarium: {channels: [tasks]}", ["channels"]),
        ("terrarium: {root: lead}", ["root"]),
        ("terrarium: {max_creatures: many}", ["max_creatures"]),
        ("terrarium: {creatures: [", ["line 1"]),
        ("terrarium: {creatures: [{name: a, parent: [b]}]}", ["'a'", "parent"]),
        ("terrarium: {creatures: [{name: a, generation: 0}]}", ["'a'", "generation"]),
        (
            "terrarium: {creatures: [{name: a, parent: b}, {name: b, parent: a}]}",
            ["parent", "a -> b -> a"],
        ),
        ("terrarium: {channels: {t: {creator: [a]}}}", ["channels.t.creator"]),
        ("terrarium: {channels: {t: {closed: perhaps}}}", ["channels.t.closed"]),
    ],
)
def test_a_mistake_in_a_recipe_is_named_with_its_file(tmp_path, text, names):
    path = tmp_path / "terrarium.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError) as told:
        load_terrarium_config(path)
    said = str(told.value)
    assert said.startswith(str(path)) and all(name in said for name in names)
    _said_everywhere(said, str(path))


def test_empty_blocks_and_slips_of_a_recipe_load(tmp_path):
    path = tmp_path / "terrarium.yaml"
    path.write_text(
        "terrarium:\n  creatures:\n    - name: a\n      channels: {listen: }\n"
        "    - name: b\n      channels: {send: [tasks]}\n  channels:\n  chanels: {}\n",
        encoding="utf-8",
    )
    recipe = load_terrarium_config(path)
    assert [c.listen_channels for c in recipe.creatures] == [[], []]
    assert recipe.channels == []
    slip, send = recipe.notes
    assert "`channels`" in slip and "`can_send`" in send


MEMBER = "{name: %s, tool_format: bracket, input: {type: none}, output: {type: none}%s}"


def _recipe(folder, first, second="", more=""):
    path = folder / "terrarium.yaml"
    path.write_text(
        f"terrarium:\n  creatures:\n    - {MEMBER % ('ann', first)}\n"
        f"    - {MEMBER % ('ben', second)}\n  channels: {{tasks: To do}}\n{more}",
        encoding="utf-8",
    )
    return path


# What a member of the team asks for, and what the sentence must name.
@pytest.mark.parametrize(
    ("first", "named"),
    [
        ("channels: {listen: [taks]}", ["`creatures.ann.channels.listen`", "taks"]),
        ("channels: {can_send: [news]}", ["`creatures.ann.channels.can_send`", "news"]),
        ("output_wiring: [bem]", ["ann", "bem"]),
        ("output_wiring: [{to: nobody}]", ["ann", "nobody"]),
        ("output_wiring: [root]", ["ann", "root"]),
        ("parent: bem", ["`creatures.ann.parent`", "bem"]),
        ("parent: nobody", ["`creatures.ann.parent`", "nobody"]),
    ],
)
async def test_what_a_recipe_connects_to_nothing_is_noted_and_runs(
    tmp_path, first, named
):
    path = _recipe(tmp_path, f", {first}")
    async with Terrarium() as engine:
        await engine.apply_recipe(path, llm=ScriptedLLM(["ok"]), start=False)
        told = [
            note
            for creature in engine.list_creatures()
            for note in creature.get_status()["config_notes"]
        ]
        [note] = told
        assert note["of_recipe"] and note["text"].startswith(str(path))
        assert note["said"]["zh-TW"] != note["text"]
        assert all(name in note["text"] for name in named)
        _said_everywhere(note["text"], str(path), *named)


async def test_what_a_recipe_connects_well_gets_no_note(tmp_path):
    """Channels nobody declares but every team has, and wires to creatures of it."""
    path = _recipe(
        tmp_path,
        ", channels: {listen: [tasks, ben], can_send: [report_to_root, ben]},"
        " output_wiring: [ben, root]",
        ", channels: {listen: [tasks]}, output_wiring: [{to: ann}]",
        "  root: {tool_format: bracket, input: {type: none}, output: {type: none}}\n",
    )
    async with Terrarium() as engine:
        llm = ScriptedLLM(["ok"])
        graph = await engine.apply_recipe(path, llm=llm, start=False)
        assert [c.config_notes for c in engine.list_creatures()] == [[], [], []]

        # A recipe that joins the session may use what is there already.
        late = tmp_path / "late"
        late.mkdir()
        text = "terrarium:\n  creatures:\n    - %s\n"
        own = ", channels: {listen: [tasks]}, output_wiring: [ann, rooot]"
        (late / "terrarium.yaml").write_text(text % (MEMBER % ("eve", own)), "utf-8")
        await engine.apply_recipe(late, graph=graph, llm=llm, start=False)
        [note] = engine.get_creature("eve").config_notes
        _said_everywhere(note, str(late), "eve", "rooot", "root")


def test_another_name_for_the_root_is_noted(tmp_path):
    path = _recipe(tmp_path, "", "", "  root: {name: boss}\n")
    [note] = load_terrarium_config(path).notes
    assert "`root.name`" in note
    _said_everywhere(note, str(path))


async def test_a_name_that_two_members_have_is_told_everywhere(tmp_path):
    path = _recipe(tmp_path, "")
    path.write_text(path.read_text("utf-8").replace("name: ann", "name: ben"), "utf-8")
    async with Terrarium() as engine:
        with pytest.raises(ValueError) as told:
            await engine.apply_recipe(path, start=False)
    _said_everywhere(str(told.value), "ben")

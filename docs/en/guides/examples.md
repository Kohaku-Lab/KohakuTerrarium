---
title: Examples
summary: "Creatures, teams, plugins, packages, scripts and Python programs to run and to copy from, with what each one shows."
tags:
  - guides
  - examples
---

# Examples

Run one, then copy it: the folder [`examples/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples) of the
repository has creatures, teams, plugins, packages, shell scripts and Python programs, each small and showing one thing.

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
```

## `examples/agent-apps/`: standalone creatures

Single-creature configs. Run with:

```bash
kt run examples/agent-apps/<name>
```

| Agent | Pattern | What it shows |
|---|---|---|
| `bounded_agent` | Inheriting | `swe` of `kt-biome` with a limit of its own: `max_iterations`, shared with its sub-agents |
| `discord_bot` | Group-chat bot | Custom Discord input, output, tools and a plugin that owns a trigger; needs `discord.py`, see its README |
| `planner_agent` | Plan-execute-reflect | Sub-agents that plan, work and review |
| `monitor_agent` | Trigger-driven | `input: none`, a timer, and a custom tool that sends alerts |
| `conversational` | Streaming ASR/TTS | Custom input and output; runs in the console, Whisper is one block of the config away |
| `rp_agent` | Roleplay | A character in a file of its own, startup trigger, memory that later sessions have too |
| `compact_test` | Compaction stress | Small context + auto-compact, for validating the compaction path |
| `web_tester` | Browser QA | The `browser` plugin limited to `localhost`, checking a local web app; see [Browser](browser.md) |

They run on your default model; `--llm NAME` picks another one. `bounded_agent` builds on `kt-biome` (`kt install @kt-biome`).

Related guides: [Creatures](creatures.md), [Configuration](configuration.md).

## `examples/terrariums/`: multi-agent configs

```bash
kt ui examples/terrariums/<name>
```

| Terrarium | Topology | Creatures |
|---|---|---|
| `living_graph` | Grows and shrinks | `root`, and what it spawns for a job |
| `another_machine` | Over two computers | `root` here, one creature on the other machine |
| `hand_in` | Loop, then your yes | writer, checker |
| `novel_terrarium` | Pipeline with feedback | brainstorm → planner → writer |
| `code_review_team` | Loop with gate | developer, reviewer, tester |
| `research_assistant` | Star with coordinator | coordinator + searcher + analyst |
| `pair_programming` | Two in turn | driver, navigator |
| `auto_research` | Endless loop | ideator → coder → runner → analyzer |

Related guide: [Terrariums](terrariums.md).

## `examples/plugins/`: plugin hooks

One example per hook category. Use these as a reference when writing your own.

| Plugin | Hooks | Level |
|---|---|---|
| `hello_plugin` | `on_load`, `on_agent_start/stop` | beginner |
| `tool_timer` | `pre/post_tool_execute`, state | beginner |
| `tool_guard` | `pre_tool_execute`, `PluginBlockError` | intermediate |
| `prompt_injector` | `get_prompt_content`, `pre_llm_call` (message mutation) | intermediate |
| `response_logger` | `post_llm_call`, `on_event`, `on_interrupt` | intermediate |
| `budget_enforcer` | `pre/post_llm_call`, `on_call_end` with `StopTurn`, state | advanced |
| `subagent_tracker` | `pre/post_subagent_run`, `on_task_promoted` | advanced |
| `webhook_notifier` | `on_turn_end`, `on_interrupt`, `on_compact_start/end` | intermediate |
| `turn_journal` | `on_turn_end`, `background_model`, `data_dir` | advanced |

`json_tools`, beside them, is a pair of tools of its own: how a tool finds its files, asks the sandbox and
keeps to the read-before-write rule.

Related guide: [Plugins](plugins.md). See `examples/plugins/README.md` for what each kind of hook may do.

## `examples/packages/`: installable extensions

Packages combine Python backend modules and dashboard UI without modifying creature
configurations. Install them on the backend hosting your dashboard; see each
package's README for setup and multi-user enablement details.

| Package | Pattern | What it shows |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | Package-owned settings + application overlay | User-scoped sprite library, Codex V1/V2 import, active session awareness, interactive drag/hover/click animations |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | Overlay with its own settings | A Live2D companion that follows the work of a session |

`examples/ui-extensions/poll-block` is a small package with one block of its own in the chat, a poll.

Related guides: [Packages](packages.md), [UI extensions](ui-extensions.md).

## `examples/code/`: Python embedding

Scripts that embed the framework with your code as the orchestrator. Each uses a different slice of the compose algebra or the `Studio` / `Terrarium` / `Creature` / `Agent` API.

| Script | Pattern | Features used |
|---|---|---|
| `programmatic_chat.py` | Agent as library | `Agent.build()`, `run()` → `TurnResult`, `run_stream()` |
| `custom_tools.py` | Function tools from code | `@kt.tool`, `tools=[...]`, `add_tool`, `SessionReader` |
| `batch_grading.py` | Batch over work folders | one shared engine, creature per folder, `TurnResult` |
| `terrarium_recipe.py` | Terrarium recipe from code | `Terrarium.from_recipe()`, channels, engine events |
| `team_web_service.py` | A team behind your own web page | one engine, `attach()`, `wire_output()`, `remove_creature()`, FastAPI |
| `terrarium_hotplug.py` | Dynamic topology | `Terrarium.add_creature()`, `connect()`, `disconnect()` |
| `discord_adventure_bot.py` | Bot-owned interaction | shared engine, dynamic creation, game state |
| `debate_arena.py` | Multi-agent turn-taking | `agent()`, `>>`, `async for`, persistent agents |
| `task_orchestrator.py` | Dynamic agent topology | `factory()`, `.returns()`, `.each()` |
| `ensemble_voting.py` | Redundancy through diversity | `&`, `>>` auto-wrap, `\|`, `*`, `.trace()` |
| `review_loop.py` | Write → review → revise | `.until()`, `.returns()`, persistent `agent()` |
| `smart_router.py` | Classify and dispatch | `>> {dict}` routing, `.returns(Literal)`, `factory()`, `\|` fallback |
| `pipeline_transforms.py` | Data-extraction pipeline | `.returns()`, `.each()`, `.trace()`, agents + functions |
| `terrarium_flow.py` | Creatures of a terrarium in a fixed order | `step()`, `.until()`, `.stream()` |

Related guides: [Programmatic Usage](programmatic-usage.md), [Flows in Python](composition.md).

## `examples/scripts/`: `kt run` in scripts

A commit message from a change, a report every night, a folder of files, a review in CI, and
Python that reads the answer as JSON. The [list](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/scripts/README.md) says what
each file does; the guide is [KT in scripts](scripts.md).

## `examples/deployment/`: servers

Compose files for [Docker](deployment-docker.md), one container or a host with workers, and an nginx
configuration for a [reverse proxy](deployment-reverse-proxy.md).

## Reading order for new readers

1. **Run something.** `kt run examples/agent-apps/bounded_agent` to feel how a creature works.
2. **Inherit from it.** Copy the folder, tweak `config.yaml`, run again.
3. **Add a plugin.** Copy `examples/plugins/tool_timer.py` into a folder `plugins/` beside your creature's config, and add the `plugins:` entry printed at its top.
4. **Go Python.** Open `examples/code/programmatic_chat.py` and run it.
5. **Compose.** Try `examples/code/review_loop.py` for the compose algebra in action.
6. **Go multi-agent.** Run `examples/terrariums/code_review_team` and watch the channel traffic.

## See also

- [Getting Started](getting-started.md): environment setup.
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome): the showcase package; examples share many of its patterns.
- [Tutorials](../tutorials/README.md): guided walk-throughs that pair with these examples.

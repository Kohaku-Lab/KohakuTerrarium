# Examples

## Agent Apps (`agent-apps/`)

Single-agent configurations demonstrating different architecture patterns.
Each is a complete creature config runnable with `kt run`.

```bash
kt run examples/agent-apps/<name>
```

| Agent | Pattern | Key Feature |
|-------|---------|-------------|
| [discord_bot](agent-apps/discord_bot/README.md) | Group chat bot | Custom Discord input, output, tools and a plugin with a trigger; needs `discord.py` |
| planner_agent | Plan-execute-reflect | Sub-agents that plan, work and review |
| monitor_agent | Trigger-driven monitoring | No user input, a timer, a custom alert tool |
| conversational | Streaming ASR/TTS | Custom input and output; runs in the console, Whisper optional |
| rp_agent | Character roleplay | Character in a file of its own, startup trigger, lasting memory |
| compact_test | Compaction stress test | Auto-compact with small context |
| web_tester | Browser QA | `browser` plugin limited to localhost, native tool calls |
| bounded_agent | Inheriting | `kt-biome`'s `swe` with a limit of its own, `max_iterations` |

They run on your default model; `--llm NAME` picks another one. Those with a
`base_config` need `kt install @kt-biome`.

## Terrariums (`terrariums/`)

Multi-agent configurations demonstrating creature coordination.

```bash
kt ui examples/terrariums/<name>
```

All but `novel_terrarium` need `kt install @kt-biome`.

| Terrarium | Topology | Creatures |
|-----------|----------|-----------|
| living_graph | Grows and shrinks | root spawns what a job needs |
| another_machine | Over two computers | root here, one creature on the other machine |
| hand_in | Loop, then you | writer, checker, your yes |
| novel_terrarium | Pipeline with feedback loop | brainstorm → planner → writer |
| code_review_team | Loop with gate (review → approve/reject) | developer, reviewer, tester |
| research_assistant | Star with coordinator | coordinator, searcher, analyst |
| pair_programming | Two in turn (draft → review) | driver, navigator |
| auto_research | Endless loop (experiment → evaluate) | ideator, coder, runner, analyzer |

## Plugins (`plugins/`)

Educational plugin examples, one kind of hook after the other.
See [`plugins/README.md`](plugins/README.md) for what each kind may do.

| Plugin | Hooks | Difficulty |
|--------|-------|------------|
| hello_plugin | Lifecycle: `on_load`, `on_agent_start/stop` | Beginner |
| tool_timer | `pre/post_tool_execute`, state persistence | Beginner |
| tool_guard | `pre_tool_execute`, `PluginBlockError` (blocking) | Intermediate |
| prompt_injector | `get_prompt_content`, `pre_llm_call` (message modification) | Intermediate |
| response_logger | `post_llm_call`, `on_event`, `on_interrupt`, `on_compact_end` | Intermediate |
| budget_enforcer | `post_llm_call`, `on_call_end` (stopping), `pre_llm_call` (blocking), state | Advanced |
| subagent_tracker | `pre/post_subagent_run`, `on_task_promoted` | Advanced |
| webhook_notifier | `on_turn_end`, `on_interrupt`, `on_compact_start/end` | Intermediate |
| turn_journal | `on_turn_end`, `background_model`, `data_dir` | Advanced |
| [json_tools](plugins/json_tools/README.md) | Two custom tools, not a plugin | Intermediate |

## Packages (`packages/`)

Installable extensions combining backend modules with dashboard UI:

| Package | UI | Features |
|---------|----|----------|
| [Virtual pets](packages/virtual_pet/README.md) | Settings + session-aware application overlay | User library, Codex V1/V2 import, active session work cues, hover jumps, click waves, and directional drag animations |
| [Live2D pets](packages/live2d_pet/README.md) | Overlay with its own settings | A Live2D companion that follows the work of a session |

## Blocks in the chat (`ui-extensions/`)

[poll-block](ui-extensions/poll-block/README.md) teaches the model a block of its own
and draws it in the web page as buttons.

## Deployment (`deployment/`)

Compose files and an nginx template, see [deployment/README.md](deployment/README.md).

## Scripts (`scripts/`)

`kt run` in shell scripts, cron, the Task Scheduler, a GitHub Action and Python, laid out to be
copied into a repository, see [scripts/README.md](scripts/README.md).

## Code (`code/`)

Programmatic usage: embedding agents in your own applications.

The key distinction from config-based usage: **your program is the
orchestrator, agents are workers you invoke.** The agent doesn't run
itself; you control when, what, and how it processes.

Two complementary surfaces:

```python
# Direct: typed turns on an agent or engine-hosted creature
from pathlib import Path

from kohakuterrarium import Agent, Terrarium

agent = await Agent.build("@kt-biome/creatures/general")
await agent.start()
result = await agent.run("summarize ./notes.md", timeout=300)
print(result.status, result.text, result.usage)

workdir = Path("submissions/ada")
workdir.mkdir(parents=True, exist_ok=True)
async with Terrarium() as engine:
    worker = await engine.add_creature(
        "@kt-biome/creatures/swe", llm="default",
        pwd=workdir, session=workdir / "run.kohakutr",
    )
    result = await worker.run("Fix the failing test.")
```

```python
# Compose: pipeline operators over agents and plain callables
from kohakuterrarium.compose import agent, factory

expert = factory("@kt-biome/creatures/swe")
generalist = factory("@kt-biome/creatures/general")
reviewer = factory("@kt-biome/creatures/general", llm="default")
task = "Write a label for the fern."

async with await agent("@kt-biome/creatures/swe") as swe:
    result = await (swe >> str.strip >> reviewer)(task)

# Operators: >> (sequence), & (parallel), | (fallback), * (retry)
safe = (expert * 2) | generalist
results = await (expert & generalist)(task)

label = await (generalist >> reviewer).until(lambda t: "APPROVED" in t, limit=5)(task)
reports = await (generalist.returns(list[str]) >> expert.each(limit=8))("Which files are here?")
```

| Script | Pattern | Key API |
|--------|---------|---------|
| programmatic_chat | Agent as library (baseline) | `Agent.build`, `run` → TurnResult, `run_stream` |
| batch_grading | N work folders, one engine | `add_creature(llm=, pwd=, session=)`, `TurnResult` |
| custom_tools | Tools from plain functions | `@kt.tool`, `add_creature(tools=)`, `SessionReader` |
| terrarium_recipe | Run a terrarium from code | `Terrarium.from_recipe`, `engine.channel`, `subscribe` |
| terrarium_flow | Creatures of a terrarium in a fixed order | `step()`, `.until()`, `.stream()` |
| team_web_service | A team behind your own web page | `attach()`, `wire_output`, `remove_creature`, FastAPI |
| terrarium_hotplug | Live graph merge / split | `add_creature`, `connect` / `disconnect`, events |
| discord_adventure_bot | Bot-owned interaction | shared engine, dynamic NPC creatures, game state |
| debate_arena | Multi-agent turn-taking | `agent()`, `>>`, `async for`, `async with` |
| task_orchestrator | Dynamic agent topology | `factory()`, `.returns()`, `.each()` |
| ensemble_voting | Redundancy through diversity | `&` (parallel), `>>` auto-wrap, `\|` fallback, `*` retry, `.trace()` |
| review_loop | Write → review → revise cycle | `.until()`, `.returns()`, persistent `agent()` |
| smart_router | Classify → route to specialist | `>> dict` routing, `.returns(Literal)`, `\|` fallback |
| pipeline_transforms | Data extraction pipeline | `.returns()`, `.each()`, `.trace()`, mix agents + functions |

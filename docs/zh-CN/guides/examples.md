---
title: 示例
summary: KT 附了哪些可以直接运行的示例，各自教你什么，先看哪一个。
tags:
 - guides
 - examples
---

# 示例

`examples/` 里的东西都能直接运行：单只的生物、生态瓶、插件、可以安装的包，还有使用 KT 的 Python 程序。找一个和你想做的最像的，复制下来改。

有些示例刻意做得和一般的 Agent 很不一样，原因见[适用范围](../concepts/boundaries.md)。

<a id="examplesagent-apps独立生物"></a>

## `examples/agent-apps/`：单只的生物

每个文件夹是一只生物。运行方式：

```bash
kt run examples/agent-apps/<name>
```

| 生物 | 做法 | 看得到什么 |
|---|---|---|
| `bounded_agent` | 继承 | `kt-biome` 的 `swe` 加上自己的上限：`max_iterations`，和它的子代理共用 |
| `discord_bot` | 群组聊天机器人 | 自定义的 Discord 输入、输出、工具，以及自己带触发器的插件；需要 `discord.py`，见它的 README |
| `planner_agent` | 计划、执行、检讨 | 分别负责计划、执行和审查的子代理 |
| `monitor_agent` | 由触发器叫醒 | `input: none`、计时器，以及发出警报的自定义工具 |
| `conversational` | 用说的对话 | 自定义的输入与输出；在终端里就能运行，换一段配置就改用 Whisper 听写 |
| `rp_agent` | 角色扮演 | 角色写在自己的文件里、一启动就开口的触发器、下次的会话也还在的记忆 |
| `compact_test` | 测试压缩 | 上下文很小又会自动压缩，很快就能看到压缩是怎么进行的 |
| `web_tester` | 在浏览器里测试 | `browser` 插件只准连到 `localhost`，检查你电脑上的网页应用；见[浏览器](browser.md) |

它们使用你的默认模型；`--llm NAME` 可以改用别的。`bounded_agent` 是从 `kt-biome` 的生物改来的，要先执行 `kt install @kt-biome`。

相关指南：[做一只生物](creatures.md)、[配置文件](configuration.md)。

<a id="examplesterrariums多代理生态瓶设置"></a>

## `examples/terrariums/`：一起工作的生物

```bash
kt-ui examples/terrariums/<name>
```

| 生态瓶 | 怎么合作 | 生物 |
|---|---|---|
| `living_graph` | 工作需要时多生几只，做完就让它们离开 | `root`，和它为工作生出的生物 |
| `another_machine` | 一只在这台电脑，另一只在别台 | `root`，和它在那台生出的一只 |
| `hand_in` | 反复修改，最后由你决定要不要 | writer、checker |
| `novel_terrarium` | 一个接一个，最后一只可以把意见送回开头 | brainstorm → planner → writer |
| `code_review_team` | 反复修改，通过审查才结束 | developer、reviewer、tester |
| `research_assistant` | 一只分配工作，其他的向它汇报 | coordinator、searcher、analyst |
| `pair_programming` | 两只轮流 | driver、navigator |
| `auto_research` | 一直循环，直到你停下它 | ideator → coder → runner → analyzer |

相关指南：[生态瓶](terrariums.md)。

<a id="examplesplugins插件-hooks"></a>

## `examples/plugins/`：插件

每一类 hook 都有一个示例，写自己的插件时可以照着做。

| 插件 | 用到的 hook | 难度 |
|---|---|---|
| `hello_plugin` | `on_load`、`on_agent_start/stop` | 入门 |
| `tool_timer` | `pre/post_tool_execute`、状态 | 入门 |
| `tool_guard` | `pre_tool_execute`、`PluginBlockError` | 中等 |
| `prompt_injector` | `get_prompt_content`、`pre_llm_call`（修改消息） | 中等 |
| `response_logger` | `post_llm_call`、`on_event`、`on_interrupt` | 中等 |
| `budget_enforcer` | `pre/post_llm_call`、`on_call_end` 搭配 `StopTurn`、状态 | 进阶 |
| `subagent_tracker` | `pre/post_subagent_run`、`on_task_promoted` | 进阶 |
| `webhook_notifier` | `on_turn_end`、`on_interrupt`、`on_compact_start/end` | 中等 |
| `turn_journal` | `on_turn_end`、`background_model`、`data_dir` | 进阶 |

相关指南：[插件](plugins.md)。每一类 hook 可以做什么，写在 `examples/plugins/README.md`。

## `examples/packages/`：可安装的扩展

这些包有 Python 的部分，也有网页界面的部分，不用改任何生物的配置。装在提供网页界面的那台电脑上；怎么安装、有多个用户时怎么启用，见各包的 README。

| 包 | 做法 | 看得到什么 |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | 有自己的设置页，浮在整个界面上 | 每个用户有自己的图库、可以导入 Codex V1/V2 的宠物、知道你在看哪个会话、拖动、滑过和点击时会动 |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | 有自己的设置，浮在整个界面上 | 跟着会话的进度动作的 Live2D 伙伴 |

相关指南：[包](packages.md)、[UI 扩展](ui-extensions.md)。

<a id="examplescodepython-嵌入"></a>

## `examples/code/`：在 Python 里使用 KT

在这些程序里，由你的代码决定谁做什么。每一个用到的部分都不同：有的用[组合](composition.md)的运算符，有的直接用 `Studio`、`Terrarium`、`Creature` 或 `Agent`。

| 程序 | 做法 | 用到的功能 |
|---|---|---|
| `programmatic_chat.py` | 把 Agent 当库用 | `Agent.build()`、`run()` → `TurnResult`、`run_stream()` |
| `custom_tools.py` | 把函数变成工具 | `@kt.tool`、`tools=[...]`、`add_tool`、`SessionReader` |
| `batch_grading.py` | 一次处理很多文件夹 | 共用一个引擎、每个文件夹一只生物、`TurnResult` |
| `terrarium_recipe.py` | 从代码启动生态瓶配方 | `Terrarium.from_recipe()`、频道、引擎事件 |
| `team_web_service.py` | 你的网页后面是一个团队 | 一个引擎、`attach()`、`wire_output()`、`remove_creature()`、FastAPI |
| `terrarium_hotplug.py` | 运行中加入生物、改变连线 | `Terrarium.add_creature()`、`connect()`、`disconnect()` |
| `discord_adventure_bot.py` | 由机器人主导互动 | 共用引擎、需要时才创建生物、游戏状态 |
| `debate_arena.py` | 几只 Agent 轮流发言 | `agent()`、`>>`、`async for`、一直记得对话的 Agent |
| `task_orchestrator.py` | 运行时才决定要哪些 Agent | `factory()`、`.returns()`、`.each()` |
| `ensemble_voting.py` | 问好几只，挑最好的答案 | `&`、`>>` 自动包装、`\|`、`*`、`.trace()` |
| `review_loop.py` | 编写 → 审查 → 修订 | `.until()`、`.returns()`、一直记得对话的 `agent()` |
| `smart_router.py` | 先分类，再交给适合的 Agent | `>> {dict}` 分派、`.returns(Literal)`、`factory()`、`\|` 失败时的备选 |
| `pipeline_transforms.py` | 一步一步取出数据 | `.returns()`、`.each()`、`.trace()`、Agent 和函数混用 |
| `terrarium_flow.py` | 生态瓶里的生物按固定顺序轮流 | `step()`、`.until()`、`.stream()` |

相关指南：[从 Python 使用](programmatic-usage.md)、[组合](composition.md)。

## `examples/scripts/`：在脚本里用 `kt run`

从变更写出提交信息、每晚一份报告、一整个文件夹的文件、在 CI 里审查，还有把回答当 JSON 读的 Python。
每个文件做什么，看[列表](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/scripts/README.md)；指南是[脚本里的 KT](scripts.md)。

<a id="新读者建议阅读顺序"></a>

## 第一次看，按这个顺序

1. **先运行一个。** `kt run examples/agent-apps/bounded_agent`，看看生物怎么工作。
2. **改成你的。** 复制那个文件夹，改 `config.yaml`，再运行一次。
3. **加一个插件。** 把 `examples/plugins/tool_timer.py` 复制到生物配置文件旁边的 `plugins/` 文件夹，再把文件开头写的 `plugins:` 那一段加进配置文件。
4. **换成 Python。** 打开 `examples/code/programmatic_chat.py` 看一看，再运行它。
5. **把 Agent 组合起来。** `examples/code/review_loop.py` 用运算符把写作和审查接在一起。
6. **让几只生物合作。** 运行 `examples/terrariums/code_review_team`，看它们在频道里说什么。

<a id="另请参阅"></a>

## 延伸阅读

- [快速开始](getting-started.md)：安装 KT、连接模型。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：官方包，很多示例的做法和它一样。
- [教程](../tutorials/README.md)：一步一步带你做，可以和这些示例一起看。
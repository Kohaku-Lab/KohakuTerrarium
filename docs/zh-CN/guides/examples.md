---
title: 示例
summary: 快速浏览随附的示例生物、生态瓶与代码，了解应该先看哪些内容，以及原因。
tags:
 - guides
 - examples
---

# 示例

适合想找可执行代码与设置来学习的读者。

`examples/` 目录依类型整理可执行内容：独立代理设置、生态瓶设置、插件实作，以及将框架嵌入其中的 Python 脚本。每个目录都示范了一种你可以直接复制或继承的模式。

概念阅读指引：[boundaries 概念](../concepts/boundaries.md)，示例刻意涵盖系统边界情况。

## `examples/agent-apps/`：独立生物

单一生物设置。执行方式：

```bash
kt run examples/agent-apps/<name>
```

| Agent | 模式 | 示范内容 |
|---|---|---|
| `swe_agent` | 程式开发代理 | 偏重工具使用的生物，接近 `kt-biome/creatures/swe` |
| `bounded_agent` | 轮数预算 | `max_iterations`，由生物与它的子代理共用 |
| `discord_bot` | 群组聊天机器人 | 自定义 Discord I/O、短暂型、原生工具调用 |
| `planner_agent` | 规划－执行－反思 | 记忆状态机 + 评审子代理 |
| `monitor_agent` | 触发器驱动 | `input: none` + 计时器触发器，没有用户介入 |
| `conversational` | 串流 ASR/TTS | Whisper 输入、TTS 输出、记忆 |
| `rp_agent` | 角色扮演 | 以记忆为优先的设计、启动触发器、角色提示词 |
| `compact_test` | 压缩压力测试 | 小型上下文 + 自动压缩，用来验证压缩流程 |
| `web_tester` | 浏览器 QA | 把 `browser` 插件限定在 `localhost`，检查本地网页应用；见[浏览器](browser.md) |

它们使用你的默认模型；`--llm NAME` 可以改用别的。`swe_agent`、`bounded_agent` 和 `compact_test` 以 `kt-biome` 为基础（`kt install @kt-biome`）。

相关指南：[生物指南](creatures.md)、[配置指南](configuration.md)。

## `examples/terrariums/`：多代理生态瓶设置

```bash
kt run examples/terrariums/<name> --mode tui
```

| 生态瓶 | 拓扑 | 生物 |
|---|---|---|
| `novel_terrarium` | 带回馈的管线 | brainstorm → planner → writer |
| `code_review_team` | 带关卡的回圈 | developer、reviewer、tester |
| `research_assistant` | 星状加协调者 | coordinator + searcher + analyst |
| `pair_programming` | 两只轮流 | driver、navigator |
| `auto_research` | 不停的循环 | ideator → coder → runner → analyzer |

相关指南：[生态瓶指南](terrariums.md)。

## `examples/plugins/`：插件 hooks

每个 hook 类别各有一个示例。编写自己的插件时，可把它们当成参考。

| Plugin | Hooks | 等级 |
|---|---|---|
| `hello_plugin` | `on_load`、`on_agent_start/stop` | 初学 |
| `tool_timer` | `pre/post_tool_execute`、state | 初学 |
| `tool_guard` | `pre_tool_execute`、`PluginBlockError` | 进阶入门 |
| `prompt_injector` | `get_prompt_content`、`pre_llm_call`（提示词与消息） | 进阶入门 |
| `response_logger` | `post_llm_call`、`on_event`、`on_interrupt` | 进阶入门 |
| `budget_enforcer` | `pre/post_llm_call` 搭配阻挡与 state | 进阶 |
| `subagent_tracker` | `pre/post_subagent_run`、`on_task_promoted` | 进阶 |
| `webhook_notifier` | Fire-and-forget 回呼、`inject_event`、`switch_model` | 进阶 |
| `turn_journal` | `on_turn_end`、`background_model`、`data_dir` | 进阶 |

相关指南：[插件指南](plugins.md)。完整逐字段说明请见 `examples/plugins/README.md`。

## `examples/packages/`：可安装的扩展

包把 Python 后端模块与网页界面的 UI 结合起来，不需要修改生物设置。请装在提供你网页界面的后端上；安装与多用户启用的细节见各包的 README。

| 包 | 模式 | 展示什么 |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | 包自己的设置页 + 应用浮层 | 以用户为范围的图集库、导入 Codex V1/V2、知道当前的会话、可拖拽 / 悬停 / 点击的动画 |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | 有自己设置的浮层 | 跟着会话动作的 Live2D 伙伴 |

相关指南：[包](packages.md)、[UI 扩展](ui-extensions.md)。

## `examples/code/`：Python 嵌入

这些脚本示范如何把框架嵌入你的程式中，并由你的代码担任协调者。每个示例都使用 compose algebra 的不同片段，或 `Terrarium` / `Creature` / `Studio` / 底层 `Agent` API。

| Script | 模式 | 使用的功能 |
|---|---|---|
| `programmatic_chat.py` | 把 Agent 当库用 | `Agent.build()`、`run()` → `TurnResult`、`run_stream()` |
| `custom_tools.py` | 用代码定义函数工具 | `@kt.tool`、`tools=[...]`、`add_tool`、`SessionReader` |
| `batch_grading.py` | 对工作文件夹做批处理 | 一个共享引擎、每个文件夹一只生物、`TurnResult` |
| `terrarium_solo.py` | 引擎里的单只生物 | `Terrarium.with_creature()`、`Creature.chat()` |
| `terrarium_recipe.py` | 用代码应用生态瓶配方 | `Terrarium.from_recipe()`、频道、引擎事件 |
| `terrarium_hotplug.py` | 动态拓扑 | `Terrarium.add_creature()`、`connect()`、`disconnect()` |
| `discord_adventure_bot.py` | 由 Bot 掌握交互流程 | `agent()`、动态创建、游戏状态 |
| `debate_arena.py` | 多 Agent 轮流交互 | `agent()`、`>>`、`async for`、持久 Agent |
| `task_orchestrator.py` | 动态 Agent 拓扑 | `factory()`、`.returns()`、`.each()` |
| `ensemble_voting.py` | 以多样性实现冗余 | `&`、`>>` 自动包装、`\|`、`*`、`.trace()` |
| `review_loop.py` | 编写 → 审查 → 修订 | `.until()`、`.returns()`、持久 `agent()` |
| `smart_router.py` | 分类并派发 | `>> {dict}` 路由、`.returns(Literal)`、`factory()`、`\|` 回退 |
| `pipeline_transforms.py` | 数据提取流水线 | `.returns()`、`.each()`、`.trace()`、Agent + 函数 |
| `terrarium_flow.py` | 生态瓶里的生物按固定顺序轮流 | `step()`、`.until()`、`.stream()` |

相关指南：[程序化使用指南](programmatic-usage.md)、[组合代数指南](composition.md)。

## 新读者建议阅读顺序

1. **先运行一个**。 `kt run examples/agent-apps/swe_agent`，先感受生物如何工作。
2. **再从它继承**。 复制目录、调整 `config.yaml`，然后重新执行。
3. **加入插件**。 把 `examples/plugins/tool_timer.py` 复制到生物配置文件旁的 `plugins/` 文件夹，再加上该文件开头印出的 `plugins:` 条目。
4. **进入 Python**。 打开 `examples/code/programmatic_chat.py` 并执行它。
5. **试试组合**。 用 `examples/code/review_loop.py` 看 compose algebra 如何工作。
6. **改为运行多代理**。 执行 `examples/terrariums/code_review_team`，观察频道流量。

## 另请参阅

- [快速开始指南](getting-started.md)：环境设置。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：演示包；许多示例与它共用相同模式。
- [开发指南教程](../tutorials/README.md)：与这些示例搭配的引导式教学。
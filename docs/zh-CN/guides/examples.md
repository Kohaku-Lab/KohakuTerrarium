---
title: 示例
summary: "可以直接运行、也可以抄走的生物、团队、插件、扩展包、脚本和 Python 程序，每个演示什么。"
tags:
  - guides
  - examples
---

# 示例

先跑一个，再抄走：仓库里的 [`examples/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples) 文件夹有生物、团队、插件、扩展包、shell 脚本和 Python 程序，每个都很小，只演示一件事。

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
```

<a id="examplesagent-apps独立生物"></a>

## `examples/agent-apps/`：单只生物

每个配置是一只生物。这样运行：

```bash
kt run examples/agent-apps/<name>
```

| Agent | 模式 | 演示什么 |
|---|---|---|
| `bounded_agent` | 继承 | `kt-biome` 的 `swe` 加上自己的限制：`max_iterations`，和它的子代理共用 |
| `discord_bot` | 群聊机器人 | 自定义的 Discord 输入、输出、工具，以及一个自带触发器的插件；需要 `discord.py`，见它的 README |
| `planner_agent` | 规划—执行—复盘 | 分别做规划、干活和审查的子代理 |
| `monitor_agent` | 触发器驱动 | `input: none`、一个定时器，外加一个发告警的自定义工具 |
| `conversational` | 流式语音识别与合成 | 自定义输入输出；在终端里就能跑，改一段配置即可接上 Whisper |
| `rp_agent` | 角色扮演 | 角色单独写在一个文件里、启动触发器、以后的对话也能用到的记忆 |
| `compact_test` | 压缩压力测试 | 上下文很小并开启自动压缩，用来验证压缩流程 |
| `web_tester` | 浏览器测试 | `browser` 插件限定只能访问 `localhost`，检查本地网页应用；见[浏览器](browser.md) |

它们用你的默认模型，`--llm NAME` 可以换一个。`bounded_agent` 建在 `kt-biome` 之上（要先 `kt install @kt-biome`）。

相关指南：[做一只生物](creatures.md)、[配置文件](configuration.md)。

<a id="examplesterrariums多代理生态瓶设置"></a>

## `examples/terrariums/`：多只生物的配置

```bash
kt ui examples/terrariums/<name>
```

| 生态瓶 | 结构 | 生物 |
|---|---|---|
| `living_graph` | 工作需要时多生几只，做完就让它们离开 | `root`，和它为工作生出的生物 |
| `another_machine` | 一只在这台电脑，另一只在别台 | `root`，和它在那台生出的一只 |
| `hand_in` | 反复修改，最后由你决定要不要 | writer、checker |
| `novel_terrarium` | 带反馈的流水线 | brainstorm → planner → writer |
| `code_review_team` | 带审查关卡的循环 | developer、reviewer、tester |
| `research_assistant` | 以协调者为中心的星形 | coordinator + searcher + analyst |
| `pair_programming` | 两只轮流 | driver、navigator |
| `auto_research` | 无限循环 | ideator → coder → runner → analyzer |

相关指南：[生态瓶](terrariums.md)。

<a id="examplesplugins插件-hooks"></a>

## `examples/plugins/`：插件 hook

每一类 hook 一个示例，写自己的插件时照着参考。

| 插件 | 用到的 hook | 难度 |
|---|---|---|
| `hello_plugin` | `on_load`、`on_agent_start/stop` | 入门 |
| `tool_timer` | `pre/post_tool_execute`、状态 | 入门 |
| `tool_guard` | `pre_tool_execute`、`PluginBlockError` | 中级 |
| `prompt_injector` | `get_prompt_content`、`pre_llm_call`（改消息） | 中级 |
| `response_logger` | `post_llm_call`、`on_event`、`on_interrupt` | 中级 |
| `budget_enforcer` | `pre/post_llm_call`、`on_call_end` 配 `StopTurn`、状态 | 高级 |
| `subagent_tracker` | `pre/post_subagent_run`、`on_task_promoted` | 高级 |
| `webhook_notifier` | `on_turn_end`、`on_interrupt`、`on_compact_start/end` | 中级 |
| `turn_journal` | `on_turn_end`、`background_model`、`data_dir` | 高级 |

旁边的 `json_tools` 是一对自成一组的工具：工具怎么找到它要的文件、怎么问沙箱、怎么遵守“先读后写”的规则。

相关指南：[插件](plugins.md)。每类 hook 能做什么，见 `examples/plugins/README.md`。

## `examples/packages/`：可安装的扩展

这些扩展包把 Python 后端模块和面板界面打在一起，不用改任何生物的配置。装在承载面板的后端上；安装步骤和多用户环境下怎么启用，见各扩展包的 README。

| 扩展包 | 模式 | 演示什么 |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | 扩展包自己的设置页 + 盖在应用上的浮层 | 按用户隔离的精灵图库、导入 Codex V1/V2、知道当前是哪个对话、拖动/悬停/点击的动画 |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | 带自己设置的浮层 | 跟着对话里的工作进展做动作的 Live2D 伙伴 |

`examples/ui-extensions/poll-block` 是一个小扩展包，给聊天加了一种自己的内容块：投票。

相关指南：[扩展包](packages.md)、[UI 扩展](ui-extensions.md)。

<a id="examplescodepython-嵌入"></a>

## `examples/code/`：在 Python 里嵌入

这些脚本把框架嵌进程序，由你的代码做编排。每个脚本用到组合代数，或 `Studio` / `Terrarium` / `Creature` / `Agent` API 的不同部分。

| 脚本 | 模式 | 用到的功能 |
|---|---|---|
| `programmatic_chat.py` | 把 Agent 当库用 | `Agent.build()`、`run()` → `TurnResult`、`run_stream()` |
| `custom_tools.py` | 用代码写函数工具 | `@kt.tool`、`tools=[...]`、`add_tool`、`SessionReader` |
| `batch_grading.py` | 批量处理多个工作目录 | 一个共享引擎、每个目录一只生物、`TurnResult` |
| `terrarium_recipe.py` | 用代码加载生态瓶配方 | `Terrarium.from_recipe()`、频道、引擎事件 |
| `team_web_service.py` | 你自己的网页背后是一个团队 | 一个引擎、`attach()`、`wire_output()`、`remove_creature()`、FastAPI |
| `terrarium_hotplug.py` | 动态拓扑 | `Terrarium.add_creature()`、`connect()`、`disconnect()` |
| `discord_adventure_bot.py` | 由机器人掌控的互动 | 共享引擎、动态创建、游戏状态 |
| `debate_arena.py` | 多只 Agent 轮流发言 | `agent()`、`>>`、`async for`、常驻的 Agent |
| `task_orchestrator.py` | 动态的 Agent 拓扑 | `factory()`、`.returns()`、`.each()` |
| `ensemble_voting.py` | 靠多样性做冗余 | `&`、`>>` 自动包装、`\|`、`*`、`.trace()` |
| `review_loop.py` | 写作 → 审查 → 修改 | `.until()`、`.returns()`、常驻的 `agent()` |
| `smart_router.py` | 先分类再分派 | `>> {dict}` 路由、`.returns(Literal)`、`factory()`、`\|` 兜底 |
| `pipeline_transforms.py` | 数据抽取流水线 | `.returns()`、`.each()`、`.trace()`、Agent 和函数混用 |
| `terrarium_flow.py` | 让生态瓶里的生物按固定顺序执行 | `step()`、`.until()`、`.stream()` |

相关指南：[从 Python 使用](programmatic-usage.md)、[用 Python 编排流程](composition.md)。

## `examples/scripts/`：在脚本里用 `kt run`

根据改动生成提交说明、每晚出一份报告、处理一整个文件夹的文件、在 CI 里做审查，以及用 Python 把回答当 JSON 读。每个文件做什么见[列表](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/scripts/README.md)；指南是[在脚本里用 KT](scripts.md)。

## `examples/deployment/`：服务器

[Docker](deployment-docker.md) 的 compose 文件（单个容器，或一台主机带几个 worker），以及[反向代理](deployment-reverse-proxy.md)用的 nginx 配置。

<a id="新读者建议阅读顺序"></a>

## 新手按这个顺序看

1. **先跑起来。** `kt run examples/agent-apps/bounded_agent`，感受一下生物怎么干活。
2. **继承它。** 复制这个文件夹，改改 `config.yaml`，再跑一次。
3. **加插件。** 把 `examples/plugins/tool_timer.py` 复制到你生物配置旁边的 `plugins/` 文件夹，再把文件开头打印出来的 `plugins:` 条目加进配置。
4. **改用 Python。** 打开 `examples/code/programmatic_chat.py`，运行它。
5. **组合起来。** 试试 `examples/code/review_loop.py`，看组合代数怎么用。
6. **上多只生物。** 运行 `examples/terrariums/code_review_team`，看频道里的消息往来。

<a id="另请参阅"></a>

## 延伸阅读

- [快速开始](getting-started.md)：配好环境。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：官方示范扩展包，示例里的很多写法和它一致。
- [教程](../tutorials/README.md)：和这些示例配套的分步讲解。

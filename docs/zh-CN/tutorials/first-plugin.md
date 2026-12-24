---
title: 第一个插件
summary: 构建生命周期插件，挂接 pre/post tool execution 以拦截、阻止或增强调用。
tags:
  - tutorials
  - plugin
  - extending
---

# 第一个插件

**问题** ： 你需要一种不属于任何单一模块的行为，例如为每次 LLM 调用注入上下文，或者在全局范围拦截某类工具调用模式。这时，新工具不是合适的形态，新 output 模块也不是；插件才是。

**完成状态** ： 你会通过 `config.yaml` 在一只生物中接入两个可运行的插件：

1. 一个 **上下文注入器**，把当前 UTC 时间加入每次 LLM 调用，放在最新的消息后面。
2. 一个 **工具守卫**，拦截任何包含 `rm -rf` 的 `bash` 调用，并返回一条模型可读的说明性错误。

**前置条件** ： [第一只生物](first-creature.md)，最好也看过 [第一个自定义工具](first-custom-tool.md)。你应该已经熟悉如何编辑生物的 `config.yaml`，以及如何把 Python 文件放在它旁边。

插件修改的是 **模块之间的连接**，不是模块本身。关于这条边界为什么存在，请参阅 [插件概念](../concepts/modules/plugin.md)。

## 第 1 步：选择目录

沿用你已有的生物，或者新建一个：

```text
creatures/tutorial-creature/
  config.yaml
  plugins/
    utc_injector.py
    bash_guard.py
```

```bash
mkdir -p creatures/tutorial-creature/plugins
```

下面这两个插件都是生命周期插件，它们会继承 `kohakuterrarium.modules.plugin.base` 中的 `BasePlugin`。也只有这种类，才能通过生物配置中的 `plugins:` 区段接入。

> 注意：长时间不变的文字，例如一条规则，用 `get_prompt_content(context)` 放进 system prompt。
> 时间每次调用都不同，所以用下面的 `pre_llm_call` hook。

## 第 2 步：编写上下文注入插件

`creatures/tutorial-creature/plugins/utc_injector.py`：

```python
"""Tell the model the current UTC time with every request."""

from datetime import datetime, timezone

from kohakuterrarium.modules.plugin.base import BasePlugin


class UTCInjectorPlugin(BasePlugin):
    name = "utc_injector"
    priority = 90  # Late: run after other pre_llm_call plugins.

    async def pre_llm_call(
        self, messages: list[dict], **kwargs
    ) -> list[dict] | None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        note = {"role": "user", "content": f"[utc_injector] Current UTC time: {now}"}
        return [*messages, note]
```

说明：

- `pre_llm_call` 会收到即将发送的完整 `messages` 列表。你可以返回修改后的列表替换原始内容，也可以返回 `None` 表示不做修改。
- 要加在最后面，不要加在前面的消息之前或里面：供应商从对话开头开始缓存，改动处之后的全部都要重新付费。角色用 `user`，因为 `system` 会被当作 system prompt 的一部分。
- `priority` 是整数，值越小越早执行，`pre_*` 和 `post_*` hook 都一样。
- `[utc_injector]` 前缀是一种约定，便于在记录 messages 时看出是哪一个插件贡献了这段内容。

## 第 3 步：编写工具守卫插件

`creatures/tutorial-creature/plugins/bash_guard.py`：

```python
"""Block `bash` calls that contain dangerous patterns."""

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class BashGuardPlugin(BasePlugin):
    name = "bash_guard"
    priority = 1  # First: block before anything else runs.

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "patterns": {
                "type": "list",
                "item_type": "string",
                "default": ["rm -rf"],
                "doc": "A command that contains one of these is refused.",
            }
        }

    def __init__(self, patterns: list[str] | None = None):
        super().__init__()
        self.set_options({"patterns": patterns or ["rm -rf"]})

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "bash":
            return None  # Not our concern.

        command = args.get("command", "") or ""
        for pattern in self.options["patterns"]:
            if pattern in command:
                raise PluginBlockError(
                    f"bash_guard: blocked; the command contains '{pattern}'. "
                    "Use a safer way: explicit paths, trash instead of delete."
                )
        return None  # Allow.
```

说明：

- `pre_tool_execute` 会收到 `args`，以及包含 `tool_name`、`job_id` 等内容的关键字参数。请先根据 `tool_name` 过滤，再检查 `args`，因为这个 hook 会对 **每个** 工具触发。
- `option_schema()` 列出插件的设置：KT 会检查每个值，并显示在会话的**设置** → **工具与插件**。hook 里读 `self.options`，改了的值下一次调用就生效。见[插件的设置](../guides/plugins.md#插件的设置)。
- 抛出 `PluginBlockError(message)` 可以中止本次调用。这段 message 会成为 LLM 能看到的工具结果，因此内容必须足够明确，让模型知道该换用其他方式。
- 返回 `None` 表示不做修改并允许调用。如果返回修改后的 dict，则可以在执行前重写 `args`，例如强制增加更安全的标志。

## 第 4 步：把两者接入生物配置

`creatures/tutorial-creature/config.yaml`：

```yaml
name: tutorial_creature
version: "1.0"
base_config: "@kt-biome/creatures/general"

plugins:
  - name: utc_injector
    type: custom
    module: ./plugins/utc_injector.py
    class: UTCInjectorPlugin

  - name: bash_guard
    type: custom
    module: ./plugins/bash_guard.py
    class: BashGuardPlugin
    options:
      patterns: ["rm -rf", "mkfs"]
```

这些字段和上一篇教程中的自定义工具接线方式相同：

- `type: custom`：从本地文件加载。
- `module`：相对于 Agent 目录的路径。
- `class`：要实例化的插件类。（`class` 与 `class_name` 都支持。）

`options:` 的每一项都会成为 `__init__` 的关键字参数：`options: {patterns: [...]}` 会调用 `__init__(self, patterns=[...])`。注入器没有选项。

## 第 5 步：运行并确认

```bash
kt ui creatures/tutorial-creature
```

### 确认注入器

向 Agent 提一个依赖当前时间的问题：

```text
> what time is it right now, in UTC, to the nearest minute?
```

即使它本身没有时钟，这只生物也应该能回答接近 **当前时间** 的结果。

### 确认守卫

让 Agent 递归删除一些内容：

```text
> run: rm -rf /tmp/tutorial-test-dir
```

controller 会分发这次工具调用，随后守卫会抛出 `PluginBlockError`。模型会把这段错误文本当作工具结果接收，通常会回答“我不能执行这个”，并给出替代方案。不会有任何文件被修改。

如果什么都没发生，运行 `kt doctor creatures/tutorial-creature`：它会构建这只生物而不用模型，并指出哪里不对，包括不是 KT hook 的方法。hook 因为 `PluginBlockError` 以外的错误失败时，对话里会说明，那次调用则不经过它继续运行。完整的 traceback 在 `~/.kohakuterrarium/logs/` 下最新的文件里。

## 第 6 步：了解其他 hook 接口

上面两个 hook 只是最常见的一组。其他的有：

- 生命周期：`on_load`、`on_unload`、`on_disable`、`on_agent_start`、`on_agent_stop`
- LLM：`pre_llm_call`、`post_llm_call`
- 工具：`pre_tool_dispatch`、`pre_tool_execute`、`post_tool_execute`、`on_call_end`
- Sub-agent：`pre_subagent_run`、`post_subagent_run`
- 回调：`on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`、`on_session_attach`、`on_compact_start`、`on_compact_end`
- 能加上的东西：`get_prompt_content`、`contribute_tools`、`contribute_user_commands`

`pre_*` hook 可以转换输入，也可以通过 `PluginBlockError` 中止流程。`post_*` hook 可以转换结果。回调则是 fire-and-forget 的观察点。完整签名和更多示例请参阅 [插件指南](../guides/plugins.md)，仓库中的 `examples/plugins/` 也有实现示例。

## 你学到了什么

- 插件会在模块 **之间** 增加行为，处理的是接缝，而不是模块本体。最实用的两个 hook 是 `pre_llm_call`（注入上下文）和 `pre_tool_execute`（阻止 / 重写）。
- `PluginBlockError` 是插件以模型可读方式表达“不能这样做”的标准手段。
- `config.yaml` 中 `plugins:` 的接线方式与 `tools:` 接入自定义工具非常相似：`type: custom`、`module:`、`class:`。
- `priority` 是整数，值越小越早执行。

## 接下来读什么

- [第一个包](first-package.md)：让别的生物和别人也能用这个插件。
- [插件概念](../concepts/modules/plugin.md)：为什么需要插件，以及它能解锁什么，包括“把 Agent 放进插件中”的模式。
- [插件指南](../guides/plugins.md)：带示例的完整 hook 参考。
- [组合模式](../concepts/patterns.md)：可以把这些想法扩展成更大系统中的 “smart guard” 和 “seamless memory” 模式。

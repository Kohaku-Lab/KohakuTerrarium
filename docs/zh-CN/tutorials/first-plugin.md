---
title: 第一个插件
summary: 写一个生命周期插件，挂在工具执行前后，用来拦调用或往里添内容。
tags:
  - tutorials
  - plugin
  - extending
---

# 第一个插件

**问题：** 你想要的行为不归任何一个模块管：比如每次调模型都塞一段上下文，或者不管在哪，凡是某种模式的工具调用都拦下。写个新工具不对路，写个新输出模块也不对路，该写的是插件。

**做完之后：** 两个能用的插件，通过 `config.yaml` 挂到一只生物上：

1. **上下文注入器**：每次调模型时，把当前 UTC 时间加在最新那条消息后面。
2. **工具守卫**：凡是带 `rm -rf` 的 `bash` 调用都拦下，并给模型一条读得懂的错误说明。

**前提：** 看过[第一只生物](first-creature.md)，最好也看过[第一个自定义工具](first-custom-tool.md)：你应该能熟练地改生物的 `config.yaml`，在它旁边放 Python 文件。

插件改的是**模块之间的连接**，不是模块本身。为什么这样划分，见[插件这个概念](../concepts/modules/plugin.md)。

<a id="第-1-步选择目录"></a>

## 第 1 步：选一个文件夹

用现成的生物，或者新建一只：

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

下面两个都是生命周期插件：它们继承 `kohakuterrarium.modules.plugin.base` 里的 `BasePlugin`。生物配置的 `plugins:` 段接入的就是这个类。

> 注意：长时间不变的文字，比如一条规则，应该写在 `get_prompt_content(context)` 里，它会把内容放进系统提示词。时间每次调用都不一样，所以像下面这样用 `pre_llm_call` hook。

<a id="第-2-步编写上下文注入插件"></a>

## 第 2 步：写上下文注入插件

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

- `pre_llm_call` 拿到的是即将发出去的完整 `messages` 列表。返回改过的列表就替换掉它，返回 `None` 就是不动。
- 只往末尾加，别插到前面，也别改前面的消息：供应商是从对话开头起做缓存的，改动处之后的内容都得重新付费。角色用 `user`，因为 `system` 会被当作系统提示词的一部分。这条说明只属于这一次请求；之后还要让模型看到的文字，用 [`add_slip`](../reference/plugin-hooks.md)。
- `priority` 是整数。`pre_*` 和 `post_*` hook 都是数小的先跑。
- `[utc_injector]` 前缀是个习惯写法，看消息日志时能认出哪段是哪个插件加的。

<a id="第-3-步编写工具守卫插件"></a>

## 第 3 步：写工具守卫插件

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

- `pre_tool_execute` 收到 `args` 和一些关键字参数，其中有 `tool_name` 和 `job_id`。**每个**工具调用都会触发这个 hook，所以先按 `tool_name` 过滤，再看参数。
- `option_schema()` 声明插件有哪些设置：KT 检查每个值，并显示在对话的**设置** → **工具与插件**里。hook 里读 `self.options`，改过的值下一次调用就生效。见[插件的设置](../guides/plugins.md#插件的设置)。
- 抛出 `PluginBlockError(message)` 就中止这次调用。这段 message 会成为模型看到的工具结果，所以要写得足够清楚，让模型能换个做法。
- 返回 `None` 表示原样放行。返回一个改过的 dict，就会在执行前改写参数（比如强行换成更安全的选项）。

<a id="第-4-步把两者接入生物配置"></a>

## 第 4 步：把两个插件接进生物配置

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

字段和上一篇教程接自定义工具时一样：

- `type: custom`：从本地文件加载。
- `module`：相对于 Agent 文件夹的路径。
- `class`：要实例化的插件类（写 `class` 或 `class_name` 都行）。

`options:` 里的每一项都作为关键字参数传给 `__init__`：`options: {patterns: [...]}` 就是调用 `__init__(self, patterns=[...])`。注入器没有参数。

## 第 5 步：运行并确认

```bash
kt ui creatures/tutorial-creature
```

<a id="确认注入器"></a>

### 确认注入器

问它一个要知道当前时间才答得上来的问题：

```text
> what time is it right now, in UTC, to the nearest minute?
```

这只生物本身没有时钟，但应该能答出和*现在*很接近的时间。

<a id="确认守卫"></a>

### 确认守卫

让它递归删除点东西：

```text
> run: rm -rf /tmp/tutorial-test-dir
```

控制器派发这个工具调用，守卫抛出 `PluginBlockError`，模型把错误文字当成工具结果收到，通常会回一句“这个我不能执行”并建议别的办法。没有任何文件被动过。

如果什么反应都没有，运行 `kt doctor creatures/tutorial-creature`：它不用模型就能把生物构建出来，指出哪里不对，包括写了一个 KT 并没有的 hook 方法。hook 抛出 `PluginBlockError` 以外的错误时，对话里会提示出来，那次调用照常进行，当它没挂过。traceback 在 `~/.kohakuterrarium/logs/` 下最新的文件里。

<a id="第-6-步了解其他-hook-接口"></a>

## 第 6 步：认识其余的 hook

上面用的两个只是最常见的一对。其他的有：

- 生命周期：`on_load`、`on_unload`、`on_disable`、`on_agent_start`、`on_agent_stop`
- LLM：`pre_llm_call`、`post_llm_call`
- 工具：`pre_tool_dispatch`、`pre_tool_execute`、`post_tool_execute`、`on_call_end`
- 子代理：`pre_subagent_run`、`post_subagent_run`
- 回调：`on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`、`on_session_attach`、`on_compact_start`、`on_compact_end`
- 插件能添加的东西：`get_prompt_content`、`contribute_tools`、`contribute_user_commands`

`pre_*` hook 可以改输入，或抛出 `PluginBlockError` 中止；`post_*` hook 可以改结果；回调只是旁观，发出通知就不管了。完整签名和更多例子见[插件指南](../guides/plugins.md)，能直接跑的样例在仓库的 `examples/plugins/`。

## 你学到了什么

- 插件是在模块**之间**加行为：管的是接缝，不是积木本身。最有用的两个 hook 是 `pre_llm_call`（注入上下文）和 `pre_tool_execute`（拦截 / 改写）。
- `PluginBlockError` 是插件说“不行”的方式，模型读得到，也能据此调整。
- `config.yaml` 里 `plugins:` 接插件的写法，和 `tools:` 接自定义工具一样：`type: custom`、`module:`、`class:`。
- priority 是整数，数小的先跑。

## 接下来读什么

- [第一个扩展包](first-package.md)：把插件交给别的生物和别人用。
- [插件概念](../concepts/modules/plugin.md)：插件为什么存在、能做成什么事，包括在插件里放一个 Agent 的用法。
- [插件指南](../guides/plugins.md)：完整的 hook 参考，带例子。
- [用法模式](../concepts/patterns.md)：“聪明守卫”和“无感记忆”这两种模式，把这里的思路做大。

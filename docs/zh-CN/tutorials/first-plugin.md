---
title: 第一个插件
summary: 写两个插件：一个在每次问模型前加上时间，一个拦下危险的命令。
tags:
  - tutorials
  - plugin
  - extending
---

# 第一个插件

**问题：** 有些事不属于任何一个模块，例如每次问模型前都加上一段内容，或拦下某一种工具调用。写新的工具或输出模块都不对，这种事要用插件。

做完之后，一只生物的 `config.yaml` 里会有两个能用的插件：

1. **报时**：每次问模型时，把现在的 UTC 时间放在最新的消息后面。
2. **守卫**：拦下任何带有 `rm -rf` 的 `bash` 调用，并告诉模型为什么。

**先决条件：** [第一只生物](first-creature.md)，最好也看过[第一个自定义工具](first-custom-tool.md)：你会改生物的 `config.yaml`，也知道怎么把 Python 文件放在它旁边。

插件改的是**模块和模块之间**发生的事，不是模块本身。为什么这样分，看[插件](../concepts/modules/plugin.md)。

<a id="第-1-步选择目录"></a>

## 第 1 步：选一个文件夹

用你已经有的生物，或建一只新的：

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

两个插件都继承 `kohakuterrarium.modules.plugin.base` 里的 `BasePlugin`，再写进配置文件的 `plugins:`。

> 很久都不变的文字，例如一条规则，用 `get_prompt_content(context)` 放进系统提示词。
> 时间每次调用都不同，所以用下面的 `pre_llm_call` hook。

<a id="第-2-步编写上下文注入插件"></a>

## 第 2 步：编写报时插件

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

- `pre_llm_call` 收到马上要发出的整串 `messages`。返回改过的列表就会换成它；返回 `None` 表示不改。
- 请加在最后面，不要动前面的消息：供应商的缓存从对话开头算起，改了哪里，从那里开始的全部都要重新计费。角色用 `user`，因为 `system` 会被当成系统提示词的一部分。这段文字只属于这一次请求；之后也要让模型看到的，用 [`add_slip`](../reference/plugin-hooks.md)。
- `priority` 是整数，小的先运行；`pre_*` 和 `post_*` 都一样。
- 开头写上 `[utc_injector]` 是习惯：之后看记录，就知道哪一段是哪个插件加的。

<a id="第-3-步编写工具守卫插件"></a>

## 第 3 步：编写守卫插件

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

- `pre_tool_execute` 收到 `args`，以及 `tool_name`、`job_id` 等关键字参数。**每个**工具调用前都会经过这里，所以先看 `tool_name`，再检查 `args`。
- `option_schema()` 列出插件的设置：KT 会检查每个值，并显示在会话的**设置** → **工具与插件**。hook 里读 `self.options`，改了的值下一次调用就生效。见[插件的设置](../guides/plugins.md#插件的设置)。
- 抛出 `PluginBlockError(message)` 就拦下这次调用，模型会把 message 当成工具的结果读到。所以要写清楚为什么，它才知道换个做法。
- 返回 `None` 就照原样运行；返回改过的 dict，工具就用新的参数运行，例如加上比较安全的选项。

<a id="第-4-步把两者接入生物配置"></a>

## 第 4 步：把两个插件写进配置文件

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

写法和自定义工具一样：

- `type: custom`：从你的文件加载。
- `module`：文件的路径，从生物的文件夹算起。
- `class`：插件类的名称（写 `class_name` 也可以）。

`options:` 里的每一项都会成为 `__init__` 的参数：`options: {patterns: [...]}` 就是 `__init__(self, patterns=[...])`。报时插件没有选项。

## 第 5 步：运行并确认

```bash
kt ui creatures/tutorial-creature
```

<a id="确认注入器"></a>

### 看它知不知道时间

问一个要知道现在几点才答得出来的问题：

```text
> what time is it right now, in UTC, to the nearest minute?
```

它自己没有时钟，但会答出和*现在*差不多的时间。

<a id="确认守卫"></a>

### 看守卫有没有拦下

请它删掉整个文件夹：

```text
> run: rm -rf /tmp/tutorial-test-dir
```

它会调用工具，守卫抛出 `PluginBlockError`，模型把那段话当成结果读到，多半会说它不能这样做，再提别的办法。文件都没有动到。

什么都没发生的话，运行 `kt doctor creatures/tutorial-creature`：它不用模型就能建立这只生物，并说出哪里不对，例如写了 KT 没有的 hook。hook 自己出错（不是 `PluginBlockError`）时，对话里会写出来，那次调用会照常运行。完整的 traceback 在 `~/.kohakuterrarium/logs/` 下面最新的文件里。

<a id="第-6-步了解其他-hook-接口"></a>

## 第 6 步：还有哪些 hook

上面两个最常用。其他的有：

- 生命周期：`on_load`、`on_unload`、`on_disable`、`on_agent_start`、`on_agent_stop`
- LLM：`pre_llm_call`、`post_llm_call`
- 工具：`pre_tool_dispatch`、`pre_tool_execute`、`post_tool_execute`、`on_call_end`
- 子代理：`pre_subagent_run`、`post_subagent_run`
- 回调：`on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`、`on_session_attach`、`on_compact_start`、`on_compact_end`
- 能加上的东西：`get_prompt_content`、`contribute_tools`、`contribute_user_commands`

`pre_*` 可以改内容，或用 `PluginBlockError` 拦下；`post_*` 可以改结果；`on_*` 只是通知，改不了什么。每一个的参数和更多例子在[插件](../guides/plugins.md)，能直接运行的在仓库的 `examples/plugins/`。

## 你学到了什么

- 插件管的是模块**之间**的事。最常用的是 `pre_llm_call`（加内容）和 `pre_tool_execute`（拦下或改参数）。
- 要说“不行”就抛出 `PluginBlockError`，模型读得到原因。
- `config.yaml` 里 `plugins:` 的写法和自定义工具一样：`type: custom`、`module:`、`class:`。
- `priority` 小的先运行。

## 接下来读什么

- [第一个包](first-package.md)：让别的生物和别人也能用这个插件。
- [插件](../concepts/modules/plugin.md)：为什么要有插件，以及能拿它做什么，例如在插件里放一只 Agent。
- [插件指南](../guides/plugins.md)：每一个 hook，都有例子。
- [用法模式](../concepts/patterns.md)：用同样的办法做更大的东西，例如会自己判断的守卫。

---
title: 第一个自定义工具
summary: 写一个 Python 工具，注册它，再接进生物的配置。
tags:
  - tutorials
  - tool
  - extending
---

# 第一个自定义工具

**问题：** 你的 Agent 缺一项能力，内置工具里没有。你想给它一个 LLM 能调用的新函数。

**做完之后：** 生物文件夹里有一个 `BaseTool` 子类，在 `config.yaml` 里接好，运行时加载，LLM 需要时就调用它。

**前提：** 看过[第一只生物](first-creature.md)，有一个属于你自己的生物文件夹。

这里的示例工具 `wordcount` 很简单，数一数字符串里有几个词。重点是工具长什么样，不是它里面的逻辑。工具除了简单函数还*能*是什么，见[工具](../concepts/modules/tool.md)。

<a id="第-1-步选择目录"></a>

## 第 1 步：选一个文件夹

建一个生物文件夹来放这个工具，这里叫 `creatures/tutorial-creature/`。工具源码和配置放在一起：

```text
creatures/tutorial-creature/
  config.yaml
  prompts/
    system.md
  tools/
    wordcount.py
```

建目录：

```bash
mkdir -p creatures/tutorial-creature/prompts
mkdir -p creatures/tutorial-creature/tools
```

## 第 2 步：写工具

`creatures/tutorial-creature/tools/wordcount.py`：

```python
"""Word count tool: counts words in a given text."""

from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
)


class WordCountTool(BaseTool):
    """Count the words in a string."""

    changes_nothing = True

    @property
    def tool_name(self) -> str:
        return "wordcount"

    @property
    def description(self) -> str:
        # One line: what the model reads when it decides whether to call this.
        return "Count the words in a given piece of text."

    @property
    def execution_mode(self) -> ExecutionMode:
        # Pure, fast, in-memory: direct mode. See Step 5.
        return ExecutionMode.DIRECT

    # The JSON schema the LLM sees for args.
    parameters = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "The text to count words in.",
            }
        },
        "required": ["text"],
    }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        text = args.get("text", "")
        count = len(text.split())
        return ToolResult(
            output=f"{count} words",
            metadata={"count": count},
        )
```

要点：

- 继承 `BaseTool`，实现 `tool_name`、`description` 和 `_execute`。`BaseTool` 上公开的 `execute` 包装已经做好了 try/except，出异常时返回 `ToolResult(error=...)`。
- `parameters` 是一个兼容 JSON Schema 的 dict，控制器用它生成 LLM 看到的工具 schema。
- `_execute` 是 async 的，返回 `ToolResult`。`output` 可以是字符串；多模态结果则用一组 `ContentPart`。
- `changes_nothing = True` 表示这个工具只读取或计算。不写的话，KT 每次调用前都会[先问你](../guides/asking-before-changes.md)。
- 工具如果需要工作目录、对话或记忆，在类上设 `needs_context = True`，并让 `_execute` 接收 `context` 关键字参数。完整的 `ToolContext` 接口见[工具](../concepts/modules/tool.md)。

## 第 3 步：接进生物配置

`creatures/tutorial-creature/config.yaml`：

```yaml
name: tutorial_creature
version: "1.0"
base_config: "@kt-biome/creatures/general"

system_prompt_file: prompts/system.md

tools:
  - name: wordcount
    type: custom
    module: ./tools/wordcount.py
    class: WordCountTool
```

各字段的作用：

- `type: custom`：从本地 Python 文件加载（另外两种是 `builtin` 和 `package`）。
- `module`：`.py` 文件的路径，相对于 Agent 文件夹（`creatures/tutorial-creature/`）解析。
- `class`：那个模块里的类。

`tools:` 是在继承来的列表上追加，所以 `general` 原有的工具全都保留，另外多出一个 `wordcount`。

`creatures/tutorial-creature/prompts/system.md`：

```markdown
# Tutorial Creature

You are a helpful assistant for text experiments. When a user asks
about word counts, prefer the `wordcount` tool.
```

## 第 4 步：跑起来试试

```bash
kt ui creatures/tutorial-creature
```

给它发：

```text
> Count the words in "hello world foo bar"
```

控制器应该带着 `text="hello world foo bar"` 调用 `wordcount`，并把结果（`4 words`）呈现出来。退出时，`kt` 照常打印继续对话的提示。想稳定复现触发过程，就开一个新对话（只跑一次、不留记录，加 `--no-session`）。

## 第 5 步：选对执行模式

工具有三种执行模式：

| 模式 | 什么时候用 | 内置例子 |
|---|---|---|
| `DIRECT` | 快、纯计算、这一轮内就能做完。结果等到手了才发起下一次 LLM 调用。 | `wordcount`、`read`、`grep` |
| `BACKGROUND` | 耗时长（几秒以上）。返回一个任务句柄，结果稍后以事件送到，LLM 可以接着干别的。 | `bash`（长命令）、子代理 |
| `STATEFUL` | 多轮交互。工具交出一步，Agent 做出反应，工具再交出下一步。 | 带状态的向导、REPL |

`DIRECT` 是默认值，所以示例里不写 `execution_mode` 也行。要跑几分钟的工具写明 `BACKGROUND`。KT 2.x 里默认是 `BACKGROUND`：还要支持 2.x 的扩展包，每个工具都把模式写出来。

执行流水线见[工具：我们怎么实现它](../concepts/modules/tool.md#我们怎么实现它)。一次回答里的调用在回答写完时一起启动，并行执行。用文字格式的 `tool_format` 时，每个调用在它的块结束时就启动。

## 第 6 步：用 ScriptedLLM 测试（可选）

单元测试里，可以用一个结果确定的 LLM 来驱动控制器。`kohakuterrarium.testing` 包提供了这些辅助工具：

```python
import asyncio

from kohakuterrarium import Agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.testing.llm import ScriptedLLM


async def test_wordcount() -> None:
    config = load_agent_config("creatures/tutorial-creature")
    config.tool_format = "bracket"
    llm = ScriptedLLM([
        '[/wordcount]{"text": "one two three"}[wordcount/]',
        "Done: 3 words.",
    ])
    agent = await Agent.build(config, llm=llm, io="headless")
    await agent.start()
    try:
        result = await agent.run("count words in 'one two three'")
    finally:
        await agent.stop()
    assert [call.kind for call in result.tool_calls] == ["tool_start", "tool_done"]
    assert result.text.endswith("Done: 3 words.")


asyncio.run(test_wordcount())
```

脚本回复是纯文本，所以测试把 `tool_format` 设成 `bracket`：这样工具调用就是 `[/name]{json}[name/]` 形式的文本。生物本身仍用默认的 `native`。

`OutputRecorder`、`EventRecorder` 和 `TestAgentBuilder` 见 `src/kohakuterrarium/testing/`。

## 你学到了什么

- 工具是一个 `BaseTool` 子类，带 `tool_name`、`description`、`parameters` 和 `_execute`。
- `config.yaml` 里的 `tools:` 用 `type: custom`、`module:`、`class:` 把它接上。
- 执行模式很重要：快而纯的活用 `DIRECT`，耗时的活用 `BACKGROUND`。
- 有了 `ScriptedLLM`，测试能把整个流程确定性地跑一遍。

## 接下来读什么

- [工具](../concepts/modules/tool.md)：工具还*能*是什么（消息总线、状态句柄、Agent 包装器等）。
- [自定义模块指南](../guides/custom-modules.md)：工具、子代理、触发器和输出放在一起讲。
- [第一个插件](first-plugin.md)：你想要的行为发生在模块之间的接缝上、而不在某个模块内部时看它。

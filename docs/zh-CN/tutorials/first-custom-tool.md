---
title: 第一个自定义工具
summary: 写一个 Python 工具，接到生物的配置文件，让模型能调用它。
tags:
  - tutorials
  - tool
  - extending
---

# 第一个自定义工具

**问题：** 你的 Agent 要做一件内置工具做不到的事，所以你想给它一个能调用的新函数。

做完之后，你的生物文件夹里会有一个自己写的工具（`BaseTool` 的子类）；在 `config.yaml` 里写上它，模型需要时就会调用。

**先决条件：** [第一只生物](first-creature.md)。你已经有一个自己的生物文件夹。

例子是很简单的 `wordcount`，数一段文字有几个词。要看的是工具长什么样子，不是它做了什么。工具还*能*做哪些事，看[工具](../concepts/modules/tool.md)。

<a id="第-1-步选择目录"></a>

## 第 1 步：选一个文件夹

建一只生物文件夹 `creatures/tutorial-creature/`，工具的代码和配置文件放在一起：

```text
creatures/tutorial-creature/
  config.yaml
  prompts/
    system.md
  tools/
    wordcount.py
```

创建文件夹：

```bash
mkdir -p creatures/tutorial-creature/prompts
mkdir -p creatures/tutorial-creature/tools
```

## 第 2 步：编写工具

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

重点：

- 继承 `BaseTool`，写好 `tool_name`、`description` 和 `_execute`。外面调用的是 `BaseTool` 的 `execute`：它已经包好 try/except，出错时会返回 `ToolResult(error=...)`。
- `parameters` 是符合 JSON Schema 的 dict，模型靠它知道要填哪些参数。
- `_execute` 是 async，返回 `ToolResult`。`output` 是一段文字；要带图片之类的内容时，给一串 `ContentPart`。
- `changes_nothing = True` 表示工具只读取或计算。没写的话，KT 每次执行前都会[先问你](../guides/asking-before-changes.md)。
- 工具要用到工作文件夹、会话或记忆时，在类上写 `needs_context = True`，`_execute` 就会收到 `context`。它有哪些内容，看[工具](../concepts/modules/tool.md)。

## 第 3 步：把它接入生物配置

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

每个字段的意思：

- `type: custom`：从你的 Python 文件加载（另外两种是 `builtin` 和 `package`）。
- `module`：`.py` 文件的路径，从生物的文件夹（`creatures/tutorial-creature/`）算起。
- `class`：文件里那个类的名称。

`tools:` 会加在继承来的列表后面，所以 `general` 原本的工具都还在，只是多了 `wordcount`。

`creatures/tutorial-creature/prompts/system.md`：

```markdown
# Tutorial Creature

You are a helpful assistant for text experiments. When a user asks
about word counts, prefer the `wordcount` tool.
```

## 第 4 步：运行并试用

```bash
kt ui creatures/tutorial-creature
```

对它说：

```text
> Count the words in "hello world foo bar"
```

它会用 `text="hello world foo bar"` 调用 `wordcount`，然后显示结果（`4 words`）。离开时和平常一样会写出恢复用的命令。要重复试的话，每次都开新的会话；只想试一次、不留下记录，加上 `--no-session`。

## 第 5 步：选择正确的执行模式

工具有三种执行模式，差别在模型等不等结果：

| 模式 | 何时使用 | 内置示例 |
|---|---|---|
| `DIRECT` | 很快就有结果。模型等到结果出来才继续。 | `wordcount`、`read`、`grep` |
| `BACKGROUND` | 要跑一段时间。模型先拿到任务的代号继续做别的，结果稍后以事件送来。 | 跑很久的 `bash`、子代理 |
| `STATEFUL` | 要来回好几次：工具交出一部分，Agent 回应，工具再接着做。 | 一步一步问的向导、REPL |

默认是 `DIRECT`，所以示例也可以不写 `execution_mode`。要跑好几分钟的工具请写 `BACKGROUND`。包如果还要能在 KT 2.x 上用，请在每个工具里写明模式：那里的默认是 `BACKGROUND`。

模型一写完调用，工具就开始跑，不用等整段回答结束；好几个 `DIRECT` 工具会同时跑。细节在[工具：我们怎么实现它](../concepts/modules/tool.md#我们怎么实现它)。

## 第 6 步：使用 ScriptedLLM 测试它（可选）

单元测试里可以换成照脚本说话的模型，每次结果都一样。`kohakuterrarium.testing` 已经准备好需要的东西：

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

脚本的回复是纯文本，所以测试把 `tool_format` 设为 `bracket`：工具调用就是 `[/name]{json}[name/]` 这种文本。生物本身仍使用默认的 `native`。

另外还有 `OutputRecorder`、`EventRecorder` 和 `TestAgentBuilder`，都在 `src/kohakuterrarium/testing/`。

## 你学到了什么

- 工具就是 `BaseTool` 的子类，要有 `tool_name`、`description`、`parameters` 和 `_execute`。
- 在 `config.yaml` 的 `tools:` 里写 `type: custom`、`module:` 和 `class:`，生物就有了它。
- 很快做完的用 `DIRECT`，要跑很久的用 `BACKGROUND`。
- 测试时用 `ScriptedLLM`，从头到尾每次都一样。

## 接下来读什么

- [工具](../concepts/modules/tool.md)：工具还能是什么，例如发消息、保存状态，或包住另一只 Agent。
- [自定义模块](../guides/custom-modules.md)：工具、子代理、触发器和输出一起看。
- [第一个插件](first-plugin.md)：想改的事发生在模块和模块之间，而不是某一个模块里面。

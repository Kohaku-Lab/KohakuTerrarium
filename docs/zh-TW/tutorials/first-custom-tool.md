---
title: 第一個自訂工具
summary: 寫一個 Python 工具，接到生物的設定檔，讓模型能呼叫它。
tags:
  - tutorials
  - tool
  - extending
---

# 第一個自訂工具

**問題：** 你的 agent 要做一件內建工具做不到的事，所以你想給它一個能呼叫的新函式。

做完之後，你的生物資料夾裡會有一個自己寫的工具（`BaseTool` 的子類別）；在 `config.yaml` 裡寫上它，模型需要時就會呼叫。

**先決條件：** [第一隻生物](first-creature.md)。你已經有一個自己的生物資料夾。

例子是很簡單的 `wordcount`，數一段文字有幾個字。要看的是工具長什麼樣子，不是它做了什麼。工具還*能*做哪些事，看[工具](../concepts/modules/tool.md)。

## 步驟 1：選一個資料夾

建一隻生物資料夾 `creatures/tutorial-creature/`，工具的程式碼和設定檔放在一起：

```text
creatures/tutorial-creature/
  config.yaml
  prompts/
    system.md
  tools/
    wordcount.py
```

建立資料夾：

```bash
mkdir -p creatures/tutorial-creature/prompts
mkdir -p creatures/tutorial-creature/tools
```

## 步驟 2：撰寫工具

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

重點：

- 繼承 `BaseTool`，寫好 `tool_name`、`description` 和 `_execute`。外面呼叫的是 `BaseTool` 的 `execute`：它已經包好 try/except，出錯時會回傳 `ToolResult(error=...)`。
- `parameters` 是符合 JSON Schema 的 dict，模型靠它知道要填哪些參數。
- `_execute` 是 async，回傳 `ToolResult`。`output` 是一段文字；要帶圖片之類的內容時，給一串 `ContentPart`。
- `changes_nothing = True` 表示工具只讀取或計算。沒寫的話，KT 每次執行前都會[先問你](../guides/asking-before-changes.md)。
- 工具要用到工作資料夾、對話或記憶時，在類別上寫 `needs_context = True`，`_execute` 就會收到 `context`。它有哪些內容，看[工具](../concepts/modules/tool.md)。

## 步驟 3：把它接進生物設定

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

每個欄位的意思：

- `type: custom`：從你的 Python 檔案載入（另外兩種是 `builtin` 和 `package`）。
- `module`：`.py` 檔案的路徑，從生物的資料夾（`creatures/tutorial-creature/`）算起。
- `class`：檔案裡那個類別的名稱。

`tools:` 會加在繼承來的清單後面，所以 `general` 原本的工具都還在，只是多了 `wordcount`。

`creatures/tutorial-creature/prompts/system.md`：

```markdown
# Tutorial Creature

You are a helpful assistant for text experiments. When a user asks
about word counts, prefer the `wordcount` tool.
```

## 步驟 4：執行並試用

```bash
kt ui creatures/tutorial-creature
```

對它說：

```text
> Count the words in "hello world foo bar"
```

它會用 `text="hello world foo bar"` 呼叫 `wordcount`，然後顯示結果（`4 words`）。離開時和平常一樣會寫出恢復用的指令。要重複試的話，每次都開新對話；只想試一次、不留下紀錄，加上 `--no-session`。

## 步驟 5：選對執行模式

工具有三種執行模式，差別在模型等不等結果：

| 模式 | 何時使用 | 內建範例 |
|---|---|---|
| `DIRECT` | 很快就有結果。模型等到結果出來才繼續。 | `wordcount`、`read`、`grep` |
| `BACKGROUND` | 要跑一段時間。模型先拿到工作的代號繼續做別的，結果稍後以事件送來。 | 跑很久的 `bash`、sub-agent |
| `STATEFUL` | 要來回好幾次：工具交出一部分，agent 回應，工具再接著做。 | 一步一步問的精靈、REPL |

預設是 `DIRECT`，所以範例也可以不寫 `execution_mode`。要跑好幾分鐘的工具請寫 `BACKGROUND`。套件如果還要能在 KT 2.x 上用，請在每個工具裡寫明模式：那裡的預設是 `BACKGROUND`。

一個回覆裡的呼叫，在回覆完整時一起開始、同時跑。用文字的 `tool_format` 時，每個呼叫在它那一段結束時就開始。細節在[工具：怎麼實作的](../concepts/modules/tool.md#怎麼實作的)。

## 步驟 6：用 ScriptedLLM 測試它（選用）

單元測試裡可以換成照腳本說話的模型，每次結果都一樣。`kohakuterrarium.testing` 已經準備好需要的東西：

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

腳本的回覆是純文字，所以測試把 `tool_format` 設為 `bracket`：工具呼叫就是 `[/name]{json}[name/]` 這種文字。生物本身仍使用預設的 `native`。

另外還有 `OutputRecorder`、`EventRecorder` 和 `TestAgentBuilder`，都在 `src/kohakuterrarium/testing/`。

## 你學到了什麼

- 工具就是 `BaseTool` 的子類別，要有 `tool_name`、`description`、`parameters` 和 `_execute`。
- 在 `config.yaml` 的 `tools:` 裡寫 `type: custom`、`module:` 和 `class:`，生物就有了它。
- 很快做完的用 `DIRECT`，要跑很久的用 `BACKGROUND`。
- 測試時用 `ScriptedLLM`，從頭到尾每次都一樣。

## 接下來讀什麼

- [工具](../concepts/modules/tool.md)：工具還能是什麼，例如送訊息、保存狀態，或包住另一隻 agent。
- [自訂模組](../guides/custom-modules.md)：工具、sub-agent、觸發器和輸出一起看。
- [第一個外掛](first-plugin.md)：想改的事發生在模組和模組之間，而不是某一個模組裡面。
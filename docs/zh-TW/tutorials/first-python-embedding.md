---
title: 第一次從 Python 使用
summary: 在自己的 Python 程式裡跑 agent：問一輪、給它工具、存下工作階段再恢復。
tags:
  - tutorials
  - python
  - embedding
---

# 第一次從 Python 使用

**問題：** 你想在自己的 Python 程式裡用一隻生物：
交工作給它、看它在做什麼、留下紀錄、之後再接著做。

做完之後，你會有一支短短的腳本：用 `Agent.build` 建立 agent，用
`run` 和 `run_stream` 一輪一輪地問，用 `@kt.tool` 給它自己的工具，
讓 `Terrarium` 執行生物並存下工作階段，用 `SessionReader`
讀回來，最後恢復它。

**先備知識：** Python 3.12 以上，看得懂 `async` 和 `await`。

在這裡，agent 是一個 Python 物件，不是一份設定檔。
設定檔只寫著它該是什麼樣子；`Agent.build(...)` 照著做出來，交給你。
為什麼這樣，看
[agent-as-python-object](../concepts/python-native/agent-as-python-object.md)。

## 步驟 1：安裝

目標：你的程式能 `import kohakuterrarium`，並且有一個會回答的模型。

在你的程式使用的 Python 環境裡：

```bash
pip install kohakuterrarium
kt setup                 # 連接一個模型
kt install @kt-biome     # 下面用到的生物
```

用一行指令安裝的那一份有自己的環境，你的程式 `import` 不到。

要改 KohakuTerrarium 本身，就改裝原始碼：在 repo 根目錄執行
`uv pip install -e ".[dev]"`。

<a id="步驟-2一個-agent一個輪次"></a>

## 步驟 2：一隻 agent、一輪

目標：建立一隻 agent，問它一次，拿到結果。

`demo.py`：

```python
import asyncio

from kohakuterrarium import Agent


async def main() -> None:
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        result = await agent.run(
            "In one sentence, what is a creature in KohakuTerrarium?",
            timeout=300,
        )
        print(result.text)
        print(f"[status={result.status} {result.duration_s:.1f}s]")
    finally:
        await agent.stop()


asyncio.run(main())
```

執行：

```bash
python demo.py
```

三件事：

1. `Agent.build` 和 CLI 一樣認得 `@kt-biome/...`。
   哪裡沒設定好，它馬上**丟出錯誤**（`kt.errors.ConfigNotFoundError`、
   `LLMNotConfiguredError` 等），不會跑了半天卻什麼都沒有。
2. `run()` 回傳 `TurnResult`：`status` (`"ok"` / `"error"` /
   `"timeout"` / `"interrupted"`)、`text`、`error`、`tool_calls`、
   `usage`、`duration_s`。失敗的輪次預設拋 `kt.errors.TurnError`；
   寫 `raise_on_error=False` 就不丟，由你自己看 `result.status`。
3. 時間到了，`timeout=` 會真的停下這一輪，不會在背後繼續花 Token。

<a id="步驟-3串流這個輪次"></a>

## 步驟 3：邊產生邊顯示

目標：文字一出來就顯示，也看得到它在用什麼工具。

```python
import asyncio

from kohakuterrarium import Agent, Activity, TextChunk, TurnEnded


async def main() -> None:
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        async for event in agent.run_stream("Plan a tropical terrarium."):
            if isinstance(event, TextChunk):
                print(event.text, end="", flush=True)
            elif isinstance(event, Activity) and event.kind.startswith("tool_"):
                print(f"\n[{event.kind}] {event.metadata['tool_name']}")
            elif isinstance(event, TurnEnded):
                print(f"\n[done: {event.result.status}]")
    finally:
        await agent.stop()


asyncio.run(main())
```

`run_stream` 會依序給你三種東西：`TextChunk`、`Activity` 和 `TurnEnded`。
途中不會丟出錯誤：出錯時會收到
`Activity(kind="processing_error")`，最後的結果裡也有。其他種類的
`Activity` 說的是子代理、Token 用量等等。

## 步驟 4：用普通函式給它一個工具

目標：不改設定檔，直接把你的函式交給它用。

```python
import asyncio

import kohakuterrarium as kt

INVENTORY = {"moss": 12, "fern": 3}


@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    count = INVENTORY.get(item.lower())
    return f"{item}: {count} in stock" if count is not None else f"{item}: not found"


async def main() -> None:
    agent = await kt.Agent.build(
        "@kt-biome/creatures/general",
        tools=[check_stock],
        io="headless",
    )
    await agent.start()
    try:
        result = await agent.run("Do we have ferns in stock?")
        print(result.text)
        used = [t.metadata["tool_name"] for t in result.tool_calls if t.kind == "tool_start"]
        print(f"[tools used: {used}]")
    finally:
        await agent.stop()


asyncio.run(main())
```

`@kt.tool` 從型別註記得知參數，從 docstring 拿說明。
一般函式在執行緒裡跑，async 函式直接 await。執行中的 agent
也能再加東西（`agent.add_tool(...)`、`await agent.add_plugin(...)`），
模型下一次就看得到。

<a id="步驟-5托管進引擎帶一個-session-檔"></a>

## 步驟 5：交給引擎執行，並存下工作階段

目標：生物有自己的工作資料夾，工作階段存成一個檔案，
之後能恢復。你不用自己開檔和關檔。

先在腳本旁邊建一個資料夾 `workdir`，放一個檔案進去。

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium


async def main() -> None:
    Path("workdir").mkdir(exist_ok=True)
    async with Terrarium() as engine:
        clerk = await engine.add_creature(
            "@kt-biome/creatures/general",
            pwd="workdir",                        # 這隻生物的工作目錄
            session="runs/clerk.kohakutr",        # 自動建立，也自動關閉
            io="headless",                        # 答案由程式印出
        )
        result = await clerk.run("Summarize the files in this directory.")
        print(result.text)


asyncio.run(main())
```

同一個引擎能同時執行很多隻生物
([`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py)
裡的[批次模式](../guides/programmatic-usage.md#標準批次模式)
用 semaphore 限制數量，每個交件資料夾一隻)。離開
`async with` 時，生物都會停下，引擎開的工作階段
檔案也會關好。寫 `Terrarium(session_dir="runs/")`，每張圖就會自己存一份。

## 步驟 6：把工作階段讀回來

目標：看看當時做了什麼，而不改到檔案。

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/clerk.kohakutr") as r:
    print(r.meta["session_id"], r.meta["status"])
    for turn in r.turns():
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"- {turn.user_text[:40]!r} -> {turn.assistant_text[:60]!r} {tools}")
```

`SessionReader` 只讀不寫（用 `SessionStore.open_readonly` 開檔），
所以看過之後，`last_active` 和 `status` 都不會變。

## 步驟 7：恢復它

目標：在新的程序裡接著聊。

```python
import asyncio

from kohakuterrarium import Terrarium


async def main() -> None:
    async with await Terrarium.resume("runs/clerk.kohakutr", io="headless") as engine:
        clerk = engine.list_creatures()[0]
        result = await clerk.run("Continue where you left off.")
        print(result.text)


asyncio.run(main())
```

`Terrarium.resume` 照檔案裡存的樣子把生物、設定和頻道建回來，
再放回那段對話。引擎已經在跑別的圖時，改用
`engine.adopt_session(...)`。

## 你學到了什麼

- `Agent.build` 建立 agent；沒設定好就丟出
  `kt.errors.*`，不會裝作沒事。
- `run()` 回傳 `TurnResult`；`run_stream()` 一邊跑一邊給你事件；
  `timeout=` 會真的停下來。
- `@kt.tool` 把一般函式變成工具，用 `tools=` 或
  `add_tool` 交給 agent。
- `Terrarium` 執行生物，每隻有自己的 `pwd`，`session=` 存下工作階段；
  `SessionReader` 把它讀回來；`Terrarium.resume`
  接著做下去。

## 接下來讀什麼

- [從 Python 使用](../guides/programmatic-usage.md)：按你要做的事來查，
  包括引擎事件、執行中增減生物與檢查設定。
- [組合代數](../guides/composition.md)：用 `>>`、`&`、`|`、
  `*` 把好幾步串成一條。
- [工作階段](../guides/sessions.md)：`.kohakutr` 檔案的一切。
- [Python API 參考](../reference/python.md)：每個方法的簽章。

---
title: 從 Python 使用
summary: 在你自己的 Python 程式裡使用 Agent、生態瓶和生物：每一輪拿到什麼、什麼時候報錯、對話怎麼存。
tags:
  - guides
  - python
  - embedding
---

# 從 Python 使用

這一頁給想把 agent 放進自己 Python 程式的人。

設定檔只是描述生物；執行起來之後，它是一個 async 的 Python 物件。用起來有三個特點：

1. **每一輪都有清楚的結果。** `run()` 回傳 `TurnResult`（狀態、文字、工具呼叫、用量、時間）；`run_stream()` 邊跑邊給你一個個事件。
2. **出錯就報錯。** 建立 agent 和每一輪失敗時，都會丟出 `kt.errors.*` 的例外。模型連不上就是一個例外，不會給你一個空的回答。
3. **對話由引擎存。** 只要加一個參數（`session=`，或 `Terrarium(session_dir=...)`）。

完整的寫法見[Python API](../reference/python.md)。

<a id="入口"></a>

## 從哪裡開始

| 介面 | 什麼時候用 |
|---|---|
| `Agent` | 一個 agent、不需要引擎功能。`await Agent.build(...)` 之後 `run` / `run_stream`。 |
| `Terrarium` | 引擎。每隻生物可以有自己的工作資料夾和工作階段檔案，用頻道連起來，執行中隨時加入或移除。只要超過一隻 agent，或想把對話存下來，就用它。 |
| `Creature` | 引擎裡正在執行的 agent：`run`、`run_stream`、`attach`、`get_status`。`add_creature` 和 `with_creature` 會回傳它。 |
| `Studio` | 引擎上面的管理功能：生物目錄、存下的工作階段、編輯器。見 [Studio](studio.md)。 |
| `compose` | 請求範圍的 pipeline (`>>`、`&`、`\|`、`*`)，見[組合](composition.md)。 |

頂層 import：`from kohakuterrarium import Agent, Terrarium,
Creature, TurnResult, TextChunk, Activity, TurnEnded, SessionReader,
tool, errors, validate`。

## 一個 agent、一個輪次

```python
import asyncio
from kohakuterrarium import Agent, TextChunk, TurnEnded

async def main():
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        # 緩衝式：一個 TurnResult，帶 status / text / usage。
        result = await agent.run("What is a terrarium?", timeout=300)
        print(result.text)
        if result.usage:
            print(f"[{result.usage.get('total_tokens', '?')} tokens]")

        # 串流式：事件發生時即時拿到。
        async for event in agent.run_stream("How would you build one?"):
            if isinstance(event, TextChunk):
                print(event.text, end="", flush=True)
            elif isinstance(event, TurnEnded):
                print(f"\n[turn status: {event.result.status}]")
    finally:
        await agent.stop()

asyncio.run(main())
```

(完整腳本：[`examples/code/programmatic_chat.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/programmatic_chat.py)。)

`Agent.build` 接受設定資料夾路徑、`@pkg/...` 套件參照，或一個
已載入的 `AgentConfig`。它回傳的 agent **尚未啟動**：
`async with agent:` 會啟動它並在最後停止；也可以自己成對呼叫
`await agent.start()` 與 `await agent.stop()`。

`agent.run_forever()` 是自主主迴圈 (由輸入模組 + 觸發器
驅動 agent，直到輸入結束)，`kt run` 走的就是它。
腳本幾乎都該改用 `run` / `run_stream`。

<a id="並行的請求與取消"></a>

## 同時好幾個請求，以及取消

對同一隻 agent 同時呼叫 `run()`、`run_event()`、`run_stream()` 時，會依先後順序一輪一輪做，各有各的結果，共用同一段對話。使用者輸入和背景工作的結果還是照平常的方式合併。

取消呼叫它的 task，只會取消那一個請求。還在排隊的就不會執行；正在做的會停下模型和前景的工作，收拾好之後再丟出取消。已經放到背景的工作不受影響。取消請求不會丟掉排在後面的驅力事件，也不算使用者按了停止；要那樣做請用 `agent.interrupt()`。

逾時或取消時，最多再等十秒收拾。模型或輸出需要更久的話，agent 會一直忙到真的結束，後面的請求繼續等。已經做了的事和已經存下的內容不會還原。

不想把串流讀完時，要自己關閉它。關閉 `creature.attach()` 的觀察者，只是不再看，不影響生物。

```python
from contextlib import aclosing

from kohakuterrarium import Activity

agent = await Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()

async with aclosing(agent.run_stream("Inspect the project.")) as events:
    async for event in events:
        if isinstance(event, Activity) and event.kind == "tool_start":
            break  # aclosing 會撤回這個串流的請求
```

## 什麼會拋錯、什麼時候拋

程式化介面預設嚴格：

- **建構** (`Agent.build`、`engine.add_creature`)：設定不存在或
  套件未安裝拋 `kt.errors.ConfigNotFoundError`，模型解析不出來或根本沒有模型時拋
  `LLMNotConfiguredError`，不認識的工具 / 壞掉的外掛也會拋錯。
  互動式前端會傳 `strict=False` 改成降級處理。
- **輪次**：失敗拋 `TurnError`、逾時拋 `TurnTimeoutError`。 `timeout=` 真的會**中斷**輪次 (不會放任一個還在燒的 LLM 呼叫不管)。傳 `raise_on_error=False` 可以永遠拿回 `TurnResult`，自己依 `result.status` (`"ok"` / `"error"` / `"timeout"` / `"interrupted"` / `"stopped"`) 分支，適合一次跑很多個的情況。
- `run_stream` 迭代中永遠不拋錯：錯誤以
  `Activity(kind="processing_error")` 事件出現，並寫進最後的
  `TurnEnded(result)`。

```python
from kohakuterrarium import errors

try:
    result = await agent.run("Grade this submission.", timeout=1800)
except errors.TurnTimeoutError:
    print("over budget; turn was interrupted")
except errors.TurnError as e:
    print(f"turn failed: {e}")
```

跑長任務之前先用
[`kt.validate`](../reference/python.md#validate) 驗證環境：
`validate.config`、`validate.llm`、`validate.creature` (完整 dry-run
建構)、`await validate.ping` (一次真實來回)。CLI 的對應是 `kt doctor`。

## 帶上你自己的工具、外掛與 LLM

`@kt.tool` 把普通函式變成 agent 工具：schema 從型別註記來，
描述從 docstring 來。同步函式跑在執行緒裡；async 函式直接 await。

```python
import kohakuterrarium as kt
from kohakuterrarium.modules.plugin.base import BasePlugin

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

class Trace(BasePlugin):
    name = "trace"

    async def post_tool_execute(self, result, **kwargs):
        print("done:", kwargs["tool_name"])

agent = await kt.Agent.build(
    "@kt-biome/creatures/general",
    llm="default",                 # 你的預設模型，或模型名稱；打錯會在這裡拋出
    tools=[check_stock],           # 實例，一開始就在提示詞裡
    plugins=[Trace()],
)
```

建構之後也可以擴充一個活著的 agent，模型從下一次請求起
就知道每一項改變：

```python
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig

@kt.tool
def order(item: str) -> str:
    """Order one more unit of an item."""
    return f"{item}: ordered"

agent.add_tool(order)
await agent.add_plugin(BudgetPlugin(turn_budget=[40, 60]))     # 啟動之後加入，on_load 也會執行
agent.add_subagent(SubAgentConfig(
    name="buyer",
    description="Compare the suppliers of an item.",
    system_prompt="Compare the suppliers and answer in one table.",
    tools=["web_search"],
))
```

`llm=` 在所有地方都接受四種形狀 (`Agent.build`、
`engine.add_creature`、`compose.agent`)：

- `None`：從設定解析；
- 選擇器字串：profile / preset 名稱、`provider/model[@variations]`，
  或代表你的預設模型的 `default`；
- 一個 `LLMProfile` 實例；
- 一個供應商實例，例如測試用的 `ScriptedLLM`。

`io=` 決定設定裡的 I/O 啟動多少：`"config"` (依宣告)、
`"none"` (停用輸入)、`"headless"` (停用輸入且靜音預設輸出；
批次任務的預設，N 個並行 agent 才不會在你的 console 上交錯輸出)。自己印出
`result.text` 的腳本請用 `"headless"`。
在 recipe 裡，`"config"` 不啟動讀終端機的輸入。

## 引擎：`Terrarium`

每個程序一個引擎，托管所有生物；獨立 agent 就是一張單生物圖。
需要每隻生物獨立的工作資料夾、工作階段檔、頻道或執行期拓樸時，
就拿出引擎。

### 標準批次模式

一個共用引擎、每個工作資料夾一隻生物，各自有自己的
`pwd` 和工作階段檔
([`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py))：

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium

PROMPT = "Grade this submission."

async def grade_one(engine, folder, gate):
    async with gate:
        creature = await engine.add_creature(
            "@kt-biome/creatures/general",
            llm="default",
            pwd=folder,                                   # 不用全域的 os.chdir
            session=folder / "scoring_session.kohakutr",  # 之後可以恢復
            io="headless",
        )
        try:
            return folder.name, await creature.run(
                PROMPT, timeout=1800, raise_on_error=False
            )
        finally:
            await engine.remove_creature(creature)

async def main():
    folders = [one for one in Path("submissions").glob("*") if one.is_dir()]
    gate = asyncio.Semaphore(8)
    async with Terrarium() as engine:
        results = await asyncio.gather(*(grade_one(engine, d, gate) for d in folders))
    for name, r in results:
        print(name, r.status, r.duration_s, (r.usage or {}).get("total_tokens"))

asyncio.run(main())
```

### 配方

```python
from kohakuterrarium import Terrarium

async with await Terrarium.from_recipe(
    "@kt-biome/terrariums/swe_team", io="headless"
) as engine:
    swe = engine["swe"]
    result = await swe.run("Fix the off-by-one in pagination.py")
    print(result.text)
```

配方描述的是「加入這些生物、宣告這些頻道、接好這些 listen/send
邊」。`from_recipe` 會把所有生物放進同一張圖並啟動；`io="headless"`
讓它們自己的輸出不印到主控台。加 `session=` (或用 `session_dir=`
建引擎) 就能持久化整張圖，加 `llm=` 則為所有成員選擇模型。

### 熱插拔與拓樸

拓樸可以在執行期變動。跨圖的 `connect()` 會自動合併兩張圖
(環境取聯集、工作階段儲存合併)；`disconnect()` /
`remove_creature()` 可能觸發自動分割。圖層的所有頻道都是廣播：
每個監聽者都收到每一則訊息。

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")

    result = await engine.connect(a, b, channel="a_to_b")
    # result.delta_kind == "merge"：一張圖、一個環境

    d = await engine.disconnect(a, b, channel="a_to_b")
    # d.delta_kind == "split"：又變回兩張圖，歷史各複製一份
```

(完整腳本：[`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。)

引擎為圖的即時狀態提供公開存取器，不用去戳私有 dict：

```python
from kohakuterrarium.core.channel import ChannelMessage

graph_id = engine.list_graphs()[0].graph_id
env = engine.environment(graph_id)          # 即時的 Environment
tasks = engine.channel(graph_id, "tasks")   # 即時的廣播頻道，或 None
if tasks is not None:
    await tasks.send(ChannelMessage(sender="user", content="Fix the bug"))
```

### 觀察引擎事件

引擎匯流排承載**結構**事件 (生物加入 / 啟動 / 停止、拓樸變化、
頻道訊息、接線)；各生物的文字與工具活動走輪次介面
(`run_stream` / `attach`)。

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(
        EventFilter(kinds={EventKind.TOPOLOGY_CHANGED, EventKind.CREATURE_STARTED})
    ):
        print(ev.kind.value, ev.creature_id, ev.payload)
```

訂閱者在 `subscribe()` 呼叫當下就完成註冊，第一次 `await` 之前
發出的事件會被緩衝：「先訂閱、再觸發」這個寫法不會弄丟
第一個事件。`engine.shutdown()` 會終結所有活著的訂閱者。

## `Creature`：運行中的 handle

`Creature` 鏡射 agent 的輪次介面，再加上引擎側的脈絡：

- `await creature.run(content, timeout=..., raise_on_error=...)` → `TurnResult`
- `creature.run_stream(content)` → 有型別的事件
- `creature.attach()`：**非破壞性觀察者**：一個 async context
  manager，串流這隻生物發出的每個型別化事件，包括帶外的輪次
  (觸發器、頻道訊息)。可多消費者；預設輸出與工作階段儲存
  仍照常收到一切。
- `await creature.chat(message)`：純文字語法糖；新程式碼請用
  有型別的驅動方法。
- `creature.status`：`"not_started"` / `"idle"` / `"busy"` /
  `"stopped"` / `"error"`；`creature.get_status()` 拿完整 dict。

```python
async def listen(creature):
    async with creature.attach() as stream:
        async for ev in stream:
            print(ev)          # 工具開始、文字、錯誤：全部
```

## 放在你自己的網頁服務後面

`kt serve` 是帶著 KT 自己網頁的伺服器。要把一組生物放在你自己的網頁或 API 後面，就讓引擎跟著你的服務啟動，並給每位訪客一組生物：

```python
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from kohakuterrarium import Terrarium, TextChunk

@asynccontextmanager
async def lifespan(app):
    async with Terrarium() as engine:        # 整個服務共用一個引擎
        app.state.engine = engine
        yield

app = FastAPI(lifespan=lifespan)

@app.websocket("/team")
async def talk(socket: WebSocket):
    await socket.accept()
    engine = socket.app.state.engine
    graph = await engine.apply_recipe("@shop/terrariums/counter", io="headless")
    team = [engine[cid] for cid in graph.creature_ids]
    clerk = next(member for member in team if member.name == "clerk")
    tasks = {asyncio.create_task(show(member, socket)) for member in team}
    try:
        async for text in socket.iter_text():
            tasks.add(asyncio.create_task(clerk.run(text, raise_on_error=False)))
    finally:
        for task in tasks:
            task.cancel()
        for member in team:
            await engine.remove_creature(member)

async def show(member, socket):
    async with member.attach() as events:    # 被別的生物叫醒時也收得到
        async for event in events:
            if isinstance(event, TextChunk):
                await socket.send_json({"who": member.name, "text": event.text})
```

`examples/code/team_web_service.py` 是附上網頁、可以直接執行的完整版本。

- **名稱。** 同一份配方在一個引擎裡用兩次，會得到 `clerk` 和像 `clerk_2` 這樣的 id，所以 `engine["clerk"]` 只是第一個。從 `graph.creature_ids` 取得成員，或留著 `add_creature` 回傳的 handle。
- **一輪什麼時候結束。** `attach()` 在每一輪前後會收到 `processing_start` 和 `processing_end`，失敗時收到 `processing_error`。`TurnEnded` 只來自 `run_stream()`，它只串流你自己的那次請求。
- **一個 event loop。** 引擎和生物都在啟動它們的 loop 裡執行。別的執行緒（Flask、工作佇列）裡要用 `asyncio.run_coroutine_threadsafe(creature.run(text), loop).result()`；在那裡用 `asyncio.run()` 會拋 `WrongLoopError`。
- **多個程序。** 網頁伺服器的每個 worker 程序都會有自己的引擎：只開一個，或讓同一位訪客總是到同一個。
- **誰可以說話。** KT 在這裡不會問對方是誰。登入由你的服務負責，有 `bash` 的生物則以執行你服務的那個使用者身分工作。
- **停止。** 還開著的頁面會讓 uvicorn 一直等；啟動時加上 `--timeout-graceful-shutdown 5`。

## 從程式碼操作工作階段

持久化由引擎持有，一個關鍵字參數就能打開：

```python
# 自動存檔：每張圖自動得到 runs/<graph_id>.kohakutr。
engine = Terrarium(session_dir="runs/")

# 或逐個生物指定：檔案路徑、True（預設資料夾）、False（不存），或一個 store。
for student in (42, 43):
    await engine.add_creature("@kt-biome/creatures/general",
                              session=f"runs/student-{student}.kohakutr")
await engine.shutdown()        # 一個檔案同時只能由一個引擎開著

# 之後：恢復到新的引擎，或恢復到正在執行的引擎。
engine2 = await Terrarium.resume("runs/student-42.kohakutr")
graph_id = await engine2.adopt_session("runs/student-43.kohakutr")
```

`engine.shutdown()` 會關閉它建立的每個 store。已完成的檔案用
`SessionReader` 讀 (meta、事件、重組的輪次、搜尋)，見
[工作階段](sessions.md)。

## 測試你的整合

直接注入 `ScriptedLLM`，不需要 monkeypatch：

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
assert agent.llm.call_count == 1
await agent.stop()
```

`engine.add_creature(path, llm=ScriptedLLM([...]))` 用法相同。

<a id="乾淨地收尾"></a>

## 用完怎麼關

- `Agent`：用 `async with`，或用 `try/finally` 讓 `start()` / `stop()` 成對。
- `Terrarium`：用 `async with`：離開時跑 `shutdown()`，停止所有
  生物，並關閉引擎建立的每個工作階段儲存。
- `agent.interrupt()` / `creature.agent.interrupt()` 可以從任何
  asyncio task 取消進行中的輪次 (非阻塞)。

## 疑難排解

- **`await agent.run_forever()` 一直不返回。** 那是自主主迴圈；
  要等輸入模組關閉或終止條件觸發才會退出。一次性互動請用
  `run` / `run_stream`。
- **第一次呼叫就 `TurnError: turn failed`。** 供應商呼叫失敗了：
  先跑 `kt.validate.llm("<selector>")` 和
  `await kt.validate.ping(...)`，再懷疑自己的程式碼。
- **熱插拔進來的生物永遠收不到訊息。** 要用
  `engine.connect(sender, receiver, channel=...)`；光是
  `add_creature` 只會給它一張沒有任何入站頻道的單生物圖。
- **同一個 agent 同時跑兩個 `run()`。** 輪次在 agent 的
  processing lock 上序列化；第二個 `run` 會等第一個。要平行就用
  多隻生物 (批次模式)。
- **答案出現兩次。** 設定裡的輸出印了一次，你的 `print(result.text)` 又印了一次。傳 `io="headless"`。
- **好幾隻 agent 同時印，終端機一團亂。** 傳 `io="headless"` 靜音設定裡的預設 stdout 輸出；文字改從 `run` / `run_stream` / 工作階段儲存拿。

- **`TypeError: 'coroutine' object does not support the asynchronous context
  manager protocol`。** 少了一個 `await`：`async with await
  Terrarium.from_recipe(...)`、`agent = await Agent.build(...)`。
- **`object async_generator can't be used in 'await' expression`。** `run_stream`
  用 `async for` 讀，`run` 用 `await`。

## 另見

- [組合](composition.md)：請求範圍的 pipeline。
- [工作階段](sessions.md)：持久化、恢復、`SessionReader`。
- [套件](packages.md)：`@pkg/...` 參照與 `packages.ensure`。
- [Python API](../reference/python.md)：完整的寫法。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：每種模式的可執行
  腳本 (`batch_grading.py` 是批次任務的標準範例)。

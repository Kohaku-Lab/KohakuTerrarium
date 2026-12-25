---
title: 組合代數
summary: 在 Python 裡用四個運算子把 agent 和函式串起來：接著做、同時做、失敗換另一個、重試。
tags:
  - guides
  - python
  - composition
---

# 組合

這一頁給想在 Python 裡讓好幾隻 agent 一起工作、又不需要一個生態瓶的人。

agent 和 async 函式都可以當成積木。四個運算子 `>>`、`&`、`|`、`*` 分別是接著做、同時做、失敗時換另一個、重試。結果還是一塊積木（`BaseRunnable`），可以繼續接下去。

概念入門：[組合代數](../concepts/python-native/composition-algebra.md)、[agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

迴圈由你的程式控制時，用這一頁的做法，例如 writer 和 reviewer 來回直到通過、同時問好幾隻，或先試便宜的再試貴的。要好幾隻生物用頻道一直合作時，用[生態瓶](terrariums.md)。

## 運算子

| 運算子 | 意義 |
|---|---|
| `a >> b` | 序列：`b(a(x))`。自動攤平。右邊放 dict 會變成 `Router`。 |
| `a & b` | 平行：兩邊並行執行，回傳結果的 **tuple**。有一邊失敗時，會先停下另一邊，再丟出例外。 |
| `a \| b` | Fallback：`a` 拋錯時，用原始輸入跑 `b`。`b` 也失敗時，`a` 的例外會以 `__cause__` 鏈上去。 |
| `a * N` | 重試：遇到例外最多嘗試 `N` 次 (立即重試、不延遲)。 |

優先順序遵循 Python 的運算子：`*` 綁最緊，再來是 `>>`、
然後 `&`、最後 `|`。所以 `a >> b & c` 是 `(a >> b) & c`、
`a & b | c` 是 `(a & b) | c`。不確定就加括號。

組合子與方法：

- `Pure(fn)` / `pure(fn)`：包裝普通的同步或非同步 callable。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：像 `* N`
  但帶指數退避：第一次失敗後睡 `backoff` 秒，每次加倍，
  上限 `max_backoff`。
- `.map(fn)`：後置轉換輸出 (`self >> pure(fn)`)。
- `.contramap(fn)`：前置轉換輸入 (`pure(fn) >> self`)。
- `.fails_when(pred)`：輸出符合 predicate 時拋 `ValueError`
  (可以跟 `|` 組合)。
- `.each(limit=None)`：清單裡每一項都跑一次，同時最多 `limit` 個；
  依原本的順序回傳 list。
- `.until(done, limit=None)`：一直重複，每次的輸出就是下一次的輸入，
  直到 `done(輸出)` 成立。跑滿 `limit` 輪還沒好就拋 `NotDoneError`，
  它的 `last` 是最後一次的輸出。
- `first(a, b, ...)`：同時問，誰先答好就用誰，其他的停下。
- `.within(seconds)`：超過時間就停下並拋 `TurnTimeoutError`。
  等人回答問題的時間不算。
- `.returns(type)`：把生物的答案讀成 pydantic 模型或其他型別，而不是文字。
- `.trace(x)` / `.stream(x)`：跑完時，或邊跑邊拿到每一步的紀錄。
- `pipeline.iterate(initial_input)`：async iterator，把每次輸出
  回灌成下一次輸入；`it.feed(value)` 可覆寫下一次輸入。

## `agent`、`factory` 與 `step`

前兩個會為 pipeline 生出一隻生物，吃同樣的關鍵字參數：

<!-- kt-docs: not run: the arguments, not a call -->
```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`：`AgentConfig`、檔案系統路徑，或
  `@pkg/creatures/<name>` 參照。
- `engine`：放進哪一個共用的 `Terrarium`。不寫時，每一塊各有自己的引擎，用完一起關掉。給它一個共用的引擎，就不必每次都等引擎啟動；這時關掉積木只會移除它的生物，你的引擎不受影響。
- `pwd`：生物的工作資料夾 (不動全域 chdir)。
- `llm`：profile 名稱、`LLMProfile` 或供應商實例，文法同
  `Agent.build` / `Terrarium.add_creature`。
- `io`：`"none"` (預設) 不啟動設定裡的輸入，`"headless"` 連輸出也靜音，
  `"config"` 兩者都啟動。

`agent(...)` 是**持久的**：立即啟動、對話跨呼叫累積、必須關閉
(用 `async with`)。`factory(...)` 是**逐呼叫的**：每次呼叫一個
全新的 agent，沒有狀態殘留，也不用管生命週期。

```python
from kohakuterrarium.compose import agent, factory

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    r1 = await swe("Read the repo.")
    r2 = await swe("Now fix the auth bug.")   # 同一段對話

coder = factory("@kt-biome/creatures/swe")
r1 = await coder("Task 1")                    # 全新的生物
r2 = await coder("Task 2")                    # 又一個全新的生物
```

建構是嚴格的：壞路徑拋 `ConfigNotFoundError`、未安裝的套件拋
`PackageNotInstalledError`、壞的 `llm` 選擇器拋
`LLMNotConfiguredError`，在 `agent()` / 第一次呼叫 `factory`
的當下就拋，而不是之後變成一個空回覆。

第三個 `step(creature)` 用的是已經住在生態瓶裡的生物。它保有自己的對話、
對話和在生態瓶裡的位置，pipeline 只決定什麼時候問它：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.compose import step

async with Terrarium(session_dir="sessions") as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    draft = step(engine["swe"]) >> step(engine["reviewer"])
    print(await draft("Fix the off-by-one in pagination.py."))
```

這個團隊的兩隻生物存在同一段對話裡，之後可以在網頁、ktui 或用
`kt resume` 打開。pipeline 本身不會存下來：再跑一次就是從第一步開始。

一步就是生物的一個 turn。生物留在背景跑的工作，下一步不會等。

## Writer ↔ reviewer 迴圈

重複跑一條雙 agent 的 pipeline，直到 reviewer 通過：

```python
import asyncio
from kohakuterrarium.compose import agent
from kohakuterrarium.core.config.types import AgentConfig

def make(name, prompt):
    return AgentConfig(name=name, system_prompt=prompt)

async def main():
    async with await agent(make("writer", "You are a writer.")) as writer, \
               await agent(make("reviewer", "Strict reviewer. Say APPROVED when good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer
        done = pipeline.until(lambda feedback: "APPROVED" in feedback, limit=5)
        print(await done("Write a haiku about coding."))

asyncio.run(main())
```

`.until()` 把輸出回灌成下一次輸入。每一輪還想多做點事時，用 `.iterate()` 把同樣的迴圈交給 `async for`：

```python
from kohakuterrarium.compose import factory

writer = factory(make("writer", "You are a writer."))
reviewer = factory(make("reviewer", "Strict reviewer. Say APPROVED when good."))

async for feedback in (writer >> reviewer).iterate("Write a haiku about coding."):
    print(f"Reviewer: {feedback[:120]}")
    if "APPROVED" in feedback:
        break
```

## 清單裡每一項都做

```python
from pydantic import BaseModel
from kohakuterrarium.compose import factory

class Files(BaseModel):
    names: list[str]

def ask(what):
    return lambda text: f"{what}\n\n{text}"

creature = factory("@kt-biome/creatures/general", io="headless")

find = ask("Which files should be checked?") >> creature.returns(Files) >> (lambda found: found.names)
check = ask("Find the mistakes in this file.") >> creature
short = ask("Sum this up in three points.") >> creature

audit = find >> check.within(300).each(limit=8) >> "\n\n".join >> short
print(await audit("src/"))
```

第一隻生物用清單回答，接著同時最多八隻各看一個檔案，最後一隻讀所有答案。
有一項失敗時，其他的會停下，整步算失敗；想略過它繼續，寫成
`(check | (lambda name: "沒有檢查")).each()`。`(check * 2).each()` 只重試失敗的那一項。

`.returns()` 會告訴生物答案要用什麼格式。格式不對時，會連同原因請同一隻生物重答，
總共最多三次 (`tries=`)。除了模型，也可以用 `list[str]` 或
`Literal["bug", "wish"]` 這類型別，後者很適合用在 route。

## 平行 ensemble + 挑最好的

三個 agent 平行跑，留最長的答案：

```python
from kohakuterrarium.compose import factory

fast = factory(make("fast", "Answer concisely."))
deep = factory(make("deep", "Answer thoroughly."))
creative = factory(make("creative", "Answer imaginatively."))

ensemble = (fast & deep & creative) >> (lambda results: max(results, key=len))
best = await ensemble("What is recursion?")
```

三隻同時執行，所以等的是最慢的那一隻，不是三隻加起來。結果是一個 tuple，照你寫的順序。有一隻失敗時，會先停下其他的，再丟出例外，不會有 agent 在後面繼續花錢。

只要有一個好答案就行時，問兩個模型（名稱見 `kt model list`），用最先答好的：

```python
from kohakuterrarium.compose import first

config = make("brief", "Answer in one sentence.")
quick = first(factory(config, llm="anthropic/claude-haiku-5.5"), factory(config, llm="openai/gpt-6-luna"))
answer = await quick("What is recursion?")
```

## 重試 + fallback 鏈

昂貴的專家試兩次，然後退回便宜的通才：

```python
expert = factory(make("expert", "Explain in depth."), llm="anthropic/claude-opus-5.6")
generalist = factory(make("generalist", "Explain simply."), llm="anthropic/claude-haiku-5.5")

safe = (expert * 2) | generalist
result = await safe("Explain JSON-RPC.")
```

嘗試之間帶退避：

```python
safe = expert.retry(3, backoff=2.0, max_backoff=30.0) | generalist
```

搭配錯誤判定的 fallback：

```python
cheap = fast.fails_when(lambda r: len(r) < 50)
pipeline = cheap | deep            # fast 回覆少於 50 字元就試 deep
```

整條鏈都失敗時，你接到的例外會以 `__cause__` 帶著最初的失敗，
除錯時保留原始錯誤。

## route

`>>` 右邊放 dict 會變成 `Router`：

```python
from typing import Literal

from kohakuterrarium.compose import pure

kind = ask("Code, math or prose?") >> creature.returns(Literal["code", "math", "prose"])

async def classify(task):
    return await kind(task), task

router = pure(classify) >> {
    "code": factory(make("coder", "You write code.")),
    "math": factory(make("solver", "You solve problems step by step.")),
    "_default": generalist,       # 可省略；接住其餘的
}
print(await router("Write a function that reverses a string."))
```

Router 用上游輸出決定分支：2-tuple `(key, payload)` 會把
`payload` route 到名為 `key` 的分支；其他值則同時當 key 和
payload。沒有符合的分支、也沒有 `_default` 時，拋 `KeyError`。

## 看看發生了什麼

```python
trace = await audit.trace("src/")
print(trace.value, trace.tokens)
print(trace)                       # 每一步一行

for at in trace.steps:             # 函式和生物都在，依開始的順序
    print(at.name, at.input, at.output, at.error, at.turns)
```

pipeline 失敗時 `trace` 不會拋錯：`trace.ok` 是 false，`trace.error` 是原因，
讀 `trace.value` 才會拋出來，走到那裡為止的每一步都在紀錄裡。`at.turns` 是每個
turn 的 `TurnResult`，有工具、圖片和 token。

`stream` 邊跑邊給同樣的內容，用的是 `run_stream` 的事件：

```python
from kohakuterrarium import TextChunk
from kohakuterrarium.compose import FlowEnded, StepEvent

async for event in audit.stream("src/"):
    match event:
        case StepEvent(at, TextChunk(text)):
            print(at.name, text)
        case FlowEnded(trace):
            print(trace.value)
```

要提早離開迴圈時，用 `contextlib.aclosing` 包起來，生物就會馬上停下。

## 下一隻生物讀到什麼

- **文字**照原樣。**好幾個答案** (`&` 的 tuple、`.each()` 的 list) 變成分段的文字。
  **模型、dataclass 和 dict** 變成 JSON。你自己的函式拿到的是原本的值，所以要用清單組出
  文字時先接起來，就像上面的 `"\n\n".join`。
- **斜線指令**只在你自己交進去的內容裡有效：`await swe("/clear")` 會清空對話。
  前面的步驟寫出同樣的字，就只是字。

## 有人停下一隻生物時

停止按鈕呼叫的是 `creature.agent.interrupt()`；這時整條 pipeline 會以 `FlowStoppedError` 停下。
`|` 不會換人，`*` 不會重試，同時在做的其他生物也會停。

## 混用 agent 與函式

普通 callable 會自動包成 `Pure`：

```python
from pathlib import Path

async def save_review(text):
    Path("review.md").write_text(text, encoding="utf-8")
    return text

pipeline = (
    writer
    >> str.strip                      # 對輸出套用一般函式
    >> (lambda t: f"Review:\n{t}")    # lambda
    >> reviewer
    >> save_review                    # 你自己的 async 函式
)
print(await pipeline("Write a haiku about coding."))
```

同步、非同步的 callable 都行；async 會自動 await。

## 什麼時候改用生態瓶

選生態瓶，當：

- 生物需要*持續*執行，按自己的節奏對訊息做出反應。
- 你需要熱插拔生物或外部可觀測性。
- 多隻生物共享工作空間 （記憶、頻道），需要 `Environment` 隔離。

選組合，當：

- 你的應用程式才是 orchestrator，按需呼叫 agent。
- Pipeline 是短命的 (請求範圍，不是長駐)。
- 你想要原生的 Python 控制流 (`for`、`if`、`try`、`gather`)。

兩者可以混搭：`step()` 用的是執行中生態瓶裡的生物；給 `agent()` /
`factory()` 傳 `engine=`，它們的生物就會加進同一個引擎。

## 疑難排解

- **持久的 `agent()` 關閉後重用會拋錯。** 它是 async context
  manager，所有呼叫都放在 `async with` 裡。
- **Pipeline 意外回傳 tuple。** 你某處用了 `&`；結果就是 tuple。
  加 `>> (lambda results: ...)` 收斂。
- **`each() needs a list of items`。** 前一步回傳的是文字或模型。用
  `.returns(list[str])`，或用函式把清單拿出來。
- **重試沒有重試。** `* N` 是由例外觸發的；agent 這一步的 turn
  失敗時會拋 `TurnError`。用
  `.fails_when(pred)` 把長得不對的成功轉成例外。
- **步驟之間型別不合。** 每一步的輸出就是下一步的輸入。插一個
  `pure` 函式 (或 lambda) 來轉接。

## 另見

- [從 Python 使用](programmatic-usage.md)：底層的 `Agent` / `Terrarium` / `Creature` API。
- [概念 / 組合代數](../concepts/python-native/composition-algebra.md)：設計理路。
- [參考 / Python API](../reference/python.md#compose)：匯出符號與運算子簽名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：`review_loop.py`、`ensemble_voting.py`、`debate_arena.py`、`smart_router.py`、`pipeline_transforms.py`、`terrarium_flow.py`。

---
title: 用 Python 寫流程
summary: "像寫算式一樣把生物和函式接起來：接著做、同時做、失敗換一個、重做、每一項都做一次、做到滿意為止，答案可以是有型別的物件，還能限時，並記下每一步花了多少。"
tags:
  - guides
  - python
  - composition
---

# 用 Python 寫流程

工作怎麼從一隻生物傳到下一隻，一行 Python 就寫完：

```python
from kohakuterrarium.compose import factory

creature = factory("@kt-biome/creatures/general", io="headless")
find = creature.returns(list[str])
check = (lambda file: f"Find the mistakes in {file}.") >> creature

report = find >> check.each(limit=8) >> "\n\n".join | (lambda task: "Nothing was checked.")
print(await report("List the Python files in src/."))
```

`>>` 是接著做，`&` 是同時做，`|` 是失敗換一個，`*` 是再來一次。生物和你自己寫的函式都能當步驟，答案可以是有型別的物件，跑完還看得到每一步做了什麼、花了多少。結果還是一塊積木（`BaseRunnable`），可以再接下去。

概念入門：[組合代數](../concepts/python-native/composition-algebra.md)、[agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

迴圈由你的程式控制時用這一頁的做法，例如 writer 和 reviewer 來回到通過、同時問好幾隻，或先試便宜的再試貴的。要幾隻生物透過頻道一直合作，用[生態瓶](terrariums.md)。

## 運算子

| 運算子 | 意思 |
|---|---|
| `a >> b` | 接著做：`b(a(x))`。自動攤平。右邊放 dict 變成 `Router`。 |
| `a & b` | 平行：兩邊同時跑，回傳結果的 **tuple**。一邊失敗時先停另一邊，再丟例外。 |
| `a \| b` | 備援：`a` 丟例外時用原本的輸入跑 `b`。`b` 也失敗時，`a` 的例外以 `__cause__` 串上去。 |
| `a * N` | 重試：遇到例外最多試 `N` 次（立刻重試、不延遲）。 |

優先順序照 Python 運算子：`*` 綁最緊，再來 `>>`、然後 `&`、最後 `|`。所以 `a >> b & c` 是 `(a >> b) & c`，`a & b | c` 是 `(a & b) | c`。不確定就加括號。

組合子和方法：

- `Pure(fn)` / `pure(fn)`：包一般的同步或非同步 callable。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：像 `* N` 但有指數退避：第一次失敗後等 `backoff` 秒，每次加倍，最多 `max_backoff`。
- `.map(fn)`：轉換輸出（`self >> pure(fn)`）。
- `.contramap(fn)`：先轉換輸入（`pure(fn) >> self`）。
- `.fails_when(pred)`：輸出符合條件時丟 `ValueError`（可以和 `|` 組合）。
- `.each(limit=None)`：清單裡每一項跑一次，同時最多 `limit` 個；按原順序回傳 list。
- `.until(done, limit=None)`：一直重複，每次輸出就是下次輸入，直到 `done(輸出)` 成立。跑滿 `limit` 輪還沒好就丟 `NotDoneError`，它的 `last` 是最後一次輸出。
- `first(a, b, ...)`：同時問，誰先答好就用誰，其他停下。
- `.within(seconds)`：超時就停下並丟 `TurnTimeoutError`。等人回答的時間不算。
- `.returns(type)`：把生物的答案讀成 pydantic 模型或其他型別，不是文字。
- `.trace(x)` / `.stream(x)`：跑完時、或邊跑邊拿到每一步的紀錄。
- `pipeline.iterate(initial_input)`：async iterator，把每次輸出當成下次輸入；`it.feed(value)` 可覆蓋下次輸入。

## `agent`、`factory` 和 `step`

前兩個替 pipeline 生出一隻生物，吃一樣的關鍵字參數：

<!-- kt-docs: not run: the arguments, not a call -->
```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`：`AgentConfig`、檔案路徑，或 `@pkg/creatures/<name>`。
- `engine`：放進哪個共用的 `Terrarium`。不寫時每塊有自己的引擎，用完一起關。給共用引擎就不用每次等引擎啟動；這時關掉積木只移除它的生物，你的引擎不受影響。
- `pwd`：生物的工作資料夾（不動全域 chdir）。
- `llm`：profile 名稱、`LLMProfile` 或供應商實例，寫法同 `Agent.build` / `Terrarium.add_creature`。
- `io`：`"none"`（預設）不啟動設定裡的輸入，`"headless"` 連輸出也關掉，`"config"` 兩個都啟動。

`agent(...)` 是**持久的**：馬上啟動、對話跨呼叫累積、一定要關（用 `async with`）。`factory(...)` 是**每次呼叫一隻**：全新的 agent，沒有殘留狀態，不用管生命週期。

```python
from kohakuterrarium.compose import agent, factory

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    r1 = await swe("Read the repo.")
    r2 = await swe("Now fix the auth bug.")   # 同一段對話

coder = factory("@kt-biome/creatures/swe")
r1 = await coder("Task 1")                    # 全新的生物
r2 = await coder("Task 2")                    # 又一個全新的生物
```

建構是嚴格的：路徑錯丟 `ConfigNotFoundError`、套件沒裝丟 `PackageNotInstalledError`、`llm` 選擇器錯丟 `LLMNotConfiguredError`，在 `agent()` / 第一次呼叫 `factory` 時就丟，不會之後變成一個空回覆。

第三個 `step(creature)` 用已經住在生態瓶裡的生物。它保有自己的對話和在生態瓶裡的位置，pipeline 只決定什麼時候問它：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.compose import step

async with Terrarium(session_dir="sessions") as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    draft = step(engine["swe"]) >> step(engine["reviewer"])
    print(await draft("Fix the off-by-one in pagination.py."))
```

這個團隊的兩隻生物存在同一段對話，之後能在網頁、ktui 或用 `kt resume` 打開。pipeline 本身不會存：再跑一次從第一步開始。

一步是生物的一輪。生物留在背景跑的工作，下一步不會等。

## Writer ↔ reviewer 迴圈

重複跑一條兩隻 agent 的 pipeline，直到 reviewer 通過：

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

`.until()` 把輸出當下次輸入。每一輪還想多做點事時，用 `.iterate()` 把同樣的迴圈交給 `async for`：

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

第一隻生物用清單回答，接著同時最多八隻各看一個檔案，最後一隻讀全部答案。一項失敗時其他的停下、整步算失敗；想略過它繼續，寫 `(check | (lambda name: "沒有檢查")).each()`。`(check * 2).each()` 只重試失敗那一項。

`.returns()` 告訴生物答案要什麼格式。格式不對時附上原因請同一隻重答，最多三次（`tries=`）。除了模型，也能用 `list[str]` 或 `Literal["bug", "wish"]` 這種型別，後者很適合做 route。

## 平行跑、挑最好的

三個 agent 平行跑，留最長的答案：

```python
from kohakuterrarium.compose import factory

fast = factory(make("fast", "Answer concisely."))
deep = factory(make("deep", "Answer thoroughly."))
creative = factory(make("creative", "Answer imaginatively."))

ensemble = (fast & deep & creative) >> (lambda results: max(results, key=len))
best = await ensemble("What is recursion?")
```

三隻同時跑，所以等的是最慢那隻，不是加起來。結果是 tuple，照你寫的順序。一隻失敗時先停其他的再丟例外，不會有 agent 在背後繼續花錢。

只要有一個好答案就行時，問兩個模型（名稱見 `kt model list`），用最先答好的：

```python
from kohakuterrarium.compose import first

config = make("brief", "Answer in one sentence.")
quick = first(factory(config, llm="anthropic/claude-haiku-5.5"), factory(config, llm="openai/gpt-6-luna"))
answer = await quick("What is recursion?")
```

## 重試加備援

貴的專家試兩次，再退回便宜的通才：

```python
expert = factory(make("expert", "Explain in depth."), llm="anthropic/claude-opus-5.6")
generalist = factory(make("generalist", "Explain simply."), llm="anthropic/claude-haiku-5.5")

safe = (expert * 2) | generalist
result = await safe("Explain JSON-RPC.")
```

兩次之間加退避：

```python
safe = expert.retry(3, backoff=2.0, max_backoff=30.0) | generalist
```

搭配錯誤判定的備援：

```python
cheap = fast.fails_when(lambda r: len(r) < 50)
pipeline = cheap | deep            # fast 回覆少於 50 字元就試 deep
```

整條都失敗時，接到的例外用 `__cause__` 帶著最初的失敗，除錯時原始錯誤還在。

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

Router 用上游輸出決定分支：2-tuple `(key, payload)` 會把 `payload` 送到叫 `key` 的分支；其他值同時當 key 和 payload。沒有符合的分支、也沒有 `_default` 時丟 `KeyError`。

## 看看發生了什麼

```python
trace = await audit.trace("src/")
print(trace.value, trace.tokens)
print(trace)                       # 每一步一行

for at in trace.steps:             # 函式和生物都在，依開始的順序
    print(at.name, at.input, at.output, at.error, at.turns)
```

pipeline 失敗時 `trace` 不丟例外：`trace.ok` 是 false，`trace.error` 是原因，讀 `trace.value` 才丟出來，走到那裡為止的每一步都在紀錄裡。`at.turns` 是每一輪的 `TurnResult`，有工具、圖片和 token。

`stream` 邊跑邊給一樣的內容，用的是 `run_stream` 的事件：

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

好幾隻生物同時在跑時，文字會交錯著送來，而同一隻生物跑兩次，`at.name` 又一模一樣。要分辨是哪一次，就用 `is` 比對 `at`：同一次執行的所有事件帶的都是同一個 `at` 物件，`trace.steps` 裡放的也是它。那一次拿到的輸入看 `at.input`。

想提早離開迴圈就用 `contextlib.aclosing` 包起來，生物會馬上停。

## 下一隻生物讀到什麼

- **文字**照原樣。**好幾個答案**（`&` 的 tuple、`.each()` 的 list）變成分段的文字。**模型、dataclass 和 dict** 變 JSON。你自己的函式拿到原本的值，所以要用清單組文字時先接起來，像上面的 `"\n\n".join`。
- **斜線指令**只在你自己交進去的內容有效：`await swe("/clear")` 清空對話。前面步驟寫出同樣的字只是字。

## 有人停下一隻生物時

停止按鈕呼叫的是 `creature.agent.interrupt()`；這時整條 pipeline 以 `FlowStoppedError` 停下。`|` 不換人、`*` 不重試，同時在做的其他生物也停。

## 混用 agent 與函式

一般 callable 自動包成 `Pure`：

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

這些情況用生態瓶：

- 生物要*一直*跑，按自己的節奏回應訊息。
- 你要熱插拔生物，或從外面觀察。
- 幾隻生物共用工作空間（記憶、頻道），需要 `Environment` 隔離。

這些情況用組合：

- 你的應用程式才是指揮者，需要時叫 agent。
- pipeline 是短命的（跟一個請求一樣長，不常駐）。
- 你要原生 Python 控制流（`for`、`if`、`try`、`gather`）。

兩者可以混搭：`step()` 用的是執行中生態瓶裡的生物；給 `agent()` / `factory()` 傳 `engine=`，它們的生物就會加進同一個引擎。

## 疑難排解

- **持久的 `agent()` 關掉後再用會丟例外。** 它是 async context manager，所有呼叫放在 `async with` 裡。
- **pipeline 意外回傳 tuple。** 某處用了 `&`；結果就是 tuple。加 `>> (lambda results: ...)` 收斂。
- **`each() needs a list of items`。** 前一步回的是文字或模型。用 `.returns(list[str])`，或用函式把清單拿出來。
- **重試沒有重試。** `* N` 由例外觸發；agent 這一步的輪失敗時丟 `TurnError`。用 `.fails_when(pred)` 把樣子不對的成功轉成例外。
- **步驟之間型別不合。** 每一步的輸出是下一步輸入。插一個 `pure` 函式（或 lambda）轉接。

## 延伸閱讀

- [從 Python 使用](programmatic-usage.md)：底層的 `Agent` / `Terrarium` / `Creature` API。
- [概念：組合代數](../concepts/python-native/composition-algebra.md)：設計想法。
- [參考：Python API](../reference/python.md#compose)：匯出的符號和運算子簽名。
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)：`review_loop.py`、`ensemble_voting.py`、`debate_arena.py`、`smart_router.py`、`pipeline_transforms.py`、`terrarium_flow.py`。

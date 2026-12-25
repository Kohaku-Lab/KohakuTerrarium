---
title: 組合代數
summary: 四個操作子與一組 combinators，把 agents 與 async callables 當成可組合單元。
tags:
  - concepts
  - python
  - composition
---

# 組合代數

## 它是什麼

一旦 agent 變成 Python value，你就會想把它們接起來。**組合代數（compose algebra）** 是一小組操作子與 combinators，用來把 agents（以及任何 async callable）視為可組合的單元：

- `a >> b`：串接（`a` 的輸出變成 `b` 的輸入）
- `a & b`：平行（兩者一起跑，回傳 tuple `(result_a, result_b)`）
- `a | b`：後備（如果 `a` 丟例外，就改試 `b`）
- `a * N`：重試（總共最多試 `N` 次）
- `pipeline.iterate(start)`：一次又一次跑整條 pipeline，每次的輸出就是下一次的輸入；用 `async for` 跑，由你決定何時結束

其他的都用名字，不用符號：`.each()` 做清單裡的每一項、`.until()` 做到好為止、`first()` 用最先答好的、`.within()` 限制時間、`.returns()` 要求固定格式的答案，`.trace()` / `.stream()` 看每一步做了什麼。

所有結果都會回傳一個 `BaseRunnable`，所以你可以繼續往下組。

## 為什麼需要它

生物內部的控制器本來就是一個迴圈。但有時候你想要的是一個 *在生物外面* 的迴圈，例如 writer ↔ reviewer 一直來回直到核准、平行 ensemble 挑出最佳答案、跨供應商做 retry-with-fallback。這些事情用裸的 `asyncio.gather` 和 `try/except` 當然做得到，但會把呼叫端程式碼弄得很雜。

這些運算子只是包在 asyncio 外面的語法糖，沒有新的執行方式；只是讓「把兩隻 agent 接起來」讀起來像把兩個數字相加。

## 有哪些運算

協定就是 async 的 `BaseRunnable.run(input) -> Any`，實作它的東西都能組合。

運算子分別是：

- `__rshift__`：把兩側包進 `Sequence`（會自動攤平巢狀 sequence；如果右側是 dict，則會變成 `Router`）
- `__and__`：包進 `Product`；`run(x)` 會對所有分支做 `asyncio.gather`，並把 `x` 廣播成共同輸入；第一個失敗會取消其他分支
- `__or__`：包進 `Fallback`；發生例外時就往下掉
- `__mul__`：包進 `Retry`；總共最多跑 N 次，直到沒有例外

agent 這一步的 turn 失敗時會丟出例外：供應商出錯（在供應商自己重試之後）、被外掛結束，或生物正在暫停。只講到一半的答案不會往下傳。取消整條 pipeline 時，進行中的模型呼叫也會停下。有人停下一隻生物，整條 pipeline 就停：這不是要由 `|` 或 `*` 處理的失敗。

一步交給下一隻生物的是文字，不會是指令：好幾個答案變成分段的文字，資料變成 JSON，開頭的 `/` 沒有特別意義。

再加上一些 combinators：

- `Pure(fn)`：包住一個同步或非同步 callable；它會收到輸入。
- `Router(routes)`：輸入 `(key, payload)` 時，用 `payload` 跑名為 `key` 的分支；其他輸入則同時當成兩者。
- `.map(fn)`：轉換輸出。
- `.contramap(fn)`：轉換輸入。
- `.fails_when(pred)`：當 predicate 命中時丟出例外；搭配 `|` 很有用。

agent factories：

- `agent(config)`：把持久型 agent 包成 runnable。對話 context 會跨呼叫累積。
- `factory(config)`：每次呼叫都新建 agent。每次 invocation 都新建一隻 agent；不保留持久狀態。
- `step(creature)`：已經住在生態瓶裡的生物。它保有自己的對話和紀錄，pipeline 只決定現在輪到誰。

Pipeline 不會被翻譯成頻道。頻道是廣播，聽到的生物自己決定做什麼，所以表達不了「等兩個都好」或「失敗就問另一隻」。

## 怎麼實作的

`compose/core.py` 放的是基礎協定與 combinator classes。`compose/agent.py` 把 agent 包成 runnable，`compose/form.py` 把答案讀成型別，`compose/record.py` 記下一次執行的紀錄。

agent-factory wrappers 會處理生命週期樣板：進入／離開時 start / stop 底層的生物，每次呼叫跑一個 `Creature.run` 的 turn。

## 一個真實範例

```python
import asyncio
from kohakuterrarium.compose import agent, factory
from kohakuterrarium.core.config.types import AgentConfig

def make_agent(name, prompt):
    return AgentConfig(name=name, system_prompt=prompt)

async def main():
    async with await agent(make_agent("writer", "You are a writer.")) as writer, \
               await agent(make_agent("reviewer", "You are a strict reviewer. Say APPROVED if good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer

        async for feedback in pipeline.iterate("Write a haiku about coding"):
            print(f"Reviewer: {feedback[:100]}")
            if "APPROVED" in feedback:
                break

    fast = factory(make_agent("fast", "Answer concisely."))
    deep = factory(make_agent("deep", "Answer thoroughly."))
    safe = (fast & deep) >> (lambda results: max(results, key=len))
    safe_with_retry = (safe * 2) | fast
    print(await safe_with_retry("What is recursion?"))

asyncio.run(main())
```

兩隻 agent、持久對話、回饋迴圈、帶有 fallback 與 retry 的平行 ensemble，全部都在一般 Python 裡完成。

## 所以你可以做什麼

- **Review loops。** `(writer >> reviewer).until(approved, limit=5)`，不需要再寫新的 orchestration code。
- **Ensembles。** `(fast & deep) >> pick_best`：平行跑兩隻 agent，再把結果合併。
- **Fallback chains。** 先試便宜的供應商；失敗再退到更強的。
- **暫時性錯誤的重試。** 任何 runnable 都可以用 `* N` 包起來。
- **處理一份清單。** `find >> check.each(limit=8) >> report`：每一項都會做到，只有最後的答案回來。

## 不用硬用它

組合代數可有可無。大部分嵌進程式的情況，生物設定加上 `Studio`、`Terrarium` 或直接呼叫 `Creature.chat()` 就夠了。這些運算子是給你*真的*想直接用 Python 串個小 pipeline、又不想管一張長期存在的生態瓶圖時用的。

現況：這套代數很好用，但還在改，運算子有哪些以後可能依回饋增減。內部 pipeline 可以放心用；正式環境請當成剛穩定的版本。

## 延伸閱讀

- [agent 作為 Python 物件](agent-as-python-object.md)：這份內容建立其上的基礎。
- [用法模式](../patterns.md)：混合組合代數與嵌入式 agent 的用法。
- [組合代數](../../guides/composition.md)：任務導向的使用方式。
- [Python API：kohakuterrarium.compose](../../reference/python.md)：完整 API。

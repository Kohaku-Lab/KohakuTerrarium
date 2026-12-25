---
title: agent 作為 Python 物件
summary: 為什麼每個 agent 都是 Python 物件、這樣會解鎖什麼能力，以及嵌入式使用和執行 CLI 有何不同。
tags:
  - concepts
  - python
  - embedding
---

# agent 作為 Python 物件

## 它是什麼

在 KohakuTerrarium 裡，agent 不是一份設定檔，設定檔只是描述它。你在程式裡主要拿到的是一隻執行中的 `Creature`：一個由 `Terrarium` 引擎管理的 async Python 物件。sub-agent 是同一套 agent runtime 在父生物裡面的巢狀實例。`Studio` 是引擎上面的管理層，管生物目錄、身分、進行中的對話、保存、attach 和編輯器。更底層的 `kohakuterrarium.core.agent.Agent` 仍然可以用，需要細部控制事件和輸出時用它。

所有東西都可以被呼叫、被 await、被組合。

## 為什麼這很重要

大多數 agent 系統只給你兩層：

1. 設定層（YAML、JSON），描述「這隻 agent」。
2. 執行環境（通常是伺服器或命令列），讀設定、產生行為。

你想在上面做的事，通常又得放到第三層：另一個 process、另一個 container、另一套外掛系統。一件本來呼叫個函式就能做的事，要繞很多圈。

KohakuTerrarium 把這幾層合在一起：直接 `import kohakuterrarium`、讀設定、啟動生物、呼叫它，它發出的事件隨你處理。agent 就是一個 Python 的值，值可以放進別的值裡。

## 寫起來長什麼樣子

應用程式從引擎給的 `Creature` 開始就好。它屬於某張圖，也能串流聊天：

```python
from kohakuterrarium import Terrarium

engine, creature = await Terrarium.with_creature(
    "@kt-biome/creatures/swe", io="headless"
)
try:
    async for chunk in creature.chat("What does this do?"):
        print(chunk, end="")
finally:
    await engine.shutdown()
```

生態瓶配方也是一樣的寫法：

```python
from kohakuterrarium import Terrarium

async with await Terrarium.from_recipe("@kt-biome/terrariums/swe_team") as engine:
    swe = engine["swe"]
    async for chunk in swe.chat("Fix the auth bug."):
        print(chunk, end="")
```

還需要目錄、設定、對話和保存這些管理功能時，用 `Studio`：

```python
from kohakuterrarium import Studio

async with Studio() as studio:
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print(session.session_id)
```

要直接注入事件、自訂輸出處理或做其他底層控制時，才用 `Agent`：

```python
from kohakuterrarium.core.agent import Agent

agent = Agent.from_path("@kt-biome/creatures/swe")
agent.set_output_handler(lambda text: print(text, end=""), replace_default=True)

await agent.start()
await agent.inject_input("Explain what this codebase does.")
await agent.stop()
```

## 所以你可以做什麼

好處不只是「agent 是 Python」，而是「agent 是 Python、模組也是 Python，所以你可以把 agent 放進任何模組裡」。幾個具體做法：

### Plugin 裡放 agent（智慧護欄）

寫一個 `pre_tool_execute` 外掛，裡面跑一隻小的 agent 判斷這次工具呼叫可不可以。外層生物的對話保持乾淨，護欄的推理留在它自己的 context 裡。

### Plugin 裡放 agent（無縫記憶）

一個 `pre_llm_call` 外掛先跑一隻很小的檢索 agent，搜尋對話的事件 log（或外部向量資料庫），挑出相關的過去內容，加進給 LLM 的訊息。在外層生物看來，只是記性自然變好了。

### 觸發器裡放 agent（自適應觀察者）

不寫 `timer: 60s`，而是寫一個自訂觸發器，在 `wait_for_trigger()` 裡每次跑一隻小 agent。它看目前的狀況，決定要不要叫醒外層生物。這樣會留意周遭的行為，不用靠固定規則。

### 工具裡放 agent（context 分開的專家）

寫一個工具，呼叫時開一隻全新的 agent 去做事。LLM 呼叫它的方式和其他工具一模一樣，但實作上它是一整套子系統。需要完全分開的子系統（不同模型、工具、提示詞）時很好用。

### 輸出模組裡放 agent（分信員）

寫一個輸出模組，專門決定每一段文字送到哪裡。規則簡單用 switch 就好；判斷很細的話，放一隻 agent 讀串流來決定。

## 這些都不是特技

[用法模式](../patterns.md)用最小的範例把這些做法一個個寫出來。這一頁只是要講清楚：*它們都不是什麼特殊技巧*，只是「agent 就是一般的 Python 值」自然的結果。

## 不用硬用它

建生物不一定要寫 Python，大部分情況一份設定檔就夠了。但如果設定檔撞到牆、你開始想「在 agent 做事的某一步裡，再放一隻會判斷的 agent」，Python 這層早就在那裡了，不用另外發明外掛系統。

## 延伸閱讀

- [組合代數](composition-algebra.md)：在 Python 裡串 pipeline 用的運算子。
- [用法模式](../patterns.md)：這些能力組出來的用法。
- [guides/programmatic-usage.md](../../guides/programmatic-usage.md)：這一頁的任務導向版本。
- [reference/python.md](../../reference/python.md)：簽章與 API 索引。

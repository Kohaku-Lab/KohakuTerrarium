---
title: 範例
summary: 快速瀏覽隨附的範例生物、生態瓶與程式碼，了解應該先看哪些內容，以及原因。
tags:
  - guides
  - examples
---

# 範例

適合想找可執行程式碼與設定來學習的讀者。

`examples/` 目錄依類型整理可執行內容：獨立 agent 設定、生態瓶設定、外掛實作，以及將框架嵌入其中的 Python 腳本。每個資料夾都示範了一種你可以直接複製或繼承的模式。

概念導讀：[boundaries](../concepts/boundaries.md)，範例刻意涵蓋系統邊界情況。

## `examples/agent-apps/`：獨立生物

單一生物設定。執行方式：

```bash
kt run examples/agent-apps/<name>
```

| Agent | 模式 | 示範內容 |
|---|---|---|
| `bounded_agent` | 繼承 | `kt-biome` 的 `swe` 加上自己的上限：`max_iterations`，和它的子代理共用 |
| `discord_bot` | 群組聊天機器人 | 自訂的 Discord 輸入、輸出、工具，以及自己帶觸發器的外掛；需要 `discord.py`，見它的 README |
| `planner_agent` | 規劃－執行－反思 | 負責規劃、執行、審查的子代理 |
| `monitor_agent` | 觸發器驅動 | `input: none`、計時器，以及發出警報的自訂工具 |
| `conversational` | 串流 ASR/TTS | 自訂輸入與輸出；在終端機就能跑，換一段設定就用 Whisper |
| `rp_agent` | 角色扮演 | 角色寫在自己的檔案裡、啟動觸發器、之後的工作階段也記得的記憶 |
| `compact_test` | 壓縮壓力測試 | 小型上下文 + 自動壓縮，用來驗證壓縮流程 |
| `web_tester` | 瀏覽器 QA | `browser` 外掛限定只連 `localhost`，用來檢查本機網頁應用程式；見[瀏覽器](browser.md) |

它們使用你的預設模型；`--llm NAME` 可以改用別的。`bounded_agent` 以 `kt-biome` 為基礎（`kt install @kt-biome`）。

相關指南：[生物](creatures.md)、[Configuration](configuration.md)。

## `examples/terrariums/`：多代理生態瓶設定

```bash
kt-ui examples/terrariums/<name>
```

| 生態瓶 | 拓樸 | 生物 |
|---|---|---|
| `living_graph` | 會長大，也會縮小 | `root`，和它為工作生出的生物 |
| `another_machine` | 跨兩台電腦 | `root` 在這台，另一隻在那台 |
| `hand_in` | 迴圈，最後由你同意 | writer、checker |
| `novel_terrarium` | 帶回饋的管線 | brainstorm → planner → writer |
| `code_review_team` | 帶關卡的迴圈 | developer、reviewer、tester |
| `research_assistant` | 星狀加協調者 | coordinator + searcher + analyst |
| `pair_programming` | 兩隻輪流 | driver、navigator |
| `auto_research` | 不停的迴圈 | ideator → coder → runner → analyzer |

相關指南：[生態瓶](terrariums.md)。

## `examples/plugins/`：外掛 hooks

每個 hook 類別各有一個範例。撰寫自己的外掛時，可把它們當成參考。

| 外掛 | Hooks | 等級 |
|---|---|---|
| `hello_plugin` | `on_load`、`on_agent_start/stop` | 初學 |
| `tool_timer` | `pre/post_tool_execute`、state | 初學 |
| `tool_guard` | `pre_tool_execute`、`PluginBlockError` | 進階入門 |
| `prompt_injector` | `get_prompt_content`、`pre_llm_call`（訊息變更） | 進階入門 |
| `response_logger` | `post_llm_call`、`on_event`、`on_interrupt` | 進階入門 |
| `budget_enforcer` | `pre/post_llm_call`、`on_call_end` 搭配 `StopTurn`、state | 進階 |
| `subagent_tracker` | `pre/post_subagent_run`、`on_task_promoted` | 進階 |
| `webhook_notifier` | `on_turn_end`、`on_interrupt`、`on_compact_start/end` | 進階入門 |
| `turn_journal` | `on_turn_end`、`background_model`、`data_dir` | 進階 |

相關指南：[外掛](plugins.md)。每一類 hook 能做什麼，見 `examples/plugins/README.md`。

## `examples/packages/`：可安裝的擴充

套件把 Python 後端模組與網頁介面的 UI 結合起來，不需要修改生物設定。請裝在提供你網頁介面的後端上；安裝與多使用者啟用的細節見各套件的 README。

| 套件 | 模式 | 展示什麼 |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | 套件自己的設定頁 + 應用程式浮層 | 以使用者為範圍的圖集庫、匯入 Codex V1/V2、知道目前的工作階段、可拖曳 / 懸停 / 點擊的動畫 |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | 有自己設定的浮層 | 跟著工作階段動作的 Live2D 夥伴 |

相關指南：[套件](packages.md)、[UI 擴充](ui-extensions.md)。

## `examples/code/`：Python 嵌入

這些腳本示範如何把框架嵌入你的程式中，並由你的程式碼擔任協調者。每個範例都使用 compose algebra 的不同片段，或 `Terrarium` / `Creature` / `Studio` / 底層 `Agent` API。

| Script | 模式 | 使用的功能 |
|---|---|---|
| `programmatic_chat.py` | 把 agent 當函式庫用 | `Agent.build()`、`run()` → `TurnResult`、`run_stream()` |
| `custom_tools.py` | 用程式碼做函式工具 | `@kt.tool`、`tools=[...]`、`add_tool`、`SessionReader` |
| `batch_grading.py` | 對工作資料夾做批次 | 一個共用引擎、每個資料夾一隻生物、`TurnResult` |
| `terrarium_recipe.py` | 用程式碼跑生態瓶配方 | `Terrarium.from_recipe()`、頻道、引擎事件 |
| `team_web_service.py` | 自己的網頁後面的一組生物 | 一個引擎、`attach()`、`wire_output()`、`remove_creature()`、FastAPI |
| `terrarium_hotplug.py` | 動態拓樸 | `Terrarium.add_creature()`、`connect()`、`disconnect()` |
| `discord_adventure_bot.py` | 由 Bot 擁有互動流程 | 共用引擎、動態建立、遊戲狀態 |
| `debate_arena.py` | 多代理輪流互動 | `agent()`、`>>`、`async for`、持久 agent |
| `task_orchestrator.py` | 動態 agent 拓樸 | `factory()`、`.returns()`、`.each()` |
| `ensemble_voting.py` | 以多樣性實現冗餘 | `&`、`>>` 自動包裝、`\|`、`*`、`.trace()` |
| `review_loop.py` | 撰寫 → 審查 → 修訂 | `.until()`、`.returns()`、持久 `agent()` |
| `smart_router.py` | 分類並派送 | `>> {dict}` 路由、`.returns(Literal)`、`factory()`、`\|` 後備 |
| `pipeline_transforms.py` | 資料擷取管線 | `.returns()`、`.each()`、`.trace()`、agent + 函式 |
| `terrarium_flow.py` | 生態瓶裡的生物照固定順序輪流 | `step()`、`.until()`、`.stream()` |

相關指南：[Programmatic Usage](programmatic-usage.md)、[Composition](composition.md)。

## 新讀者建議閱讀順序

1. **先跑一個。** `kt run examples/agent-apps/bounded_agent`：先感受生物如何運作。
2. **再從它繼承。** 複製資料夾、調整 `config.yaml`，然後重新執行。
3. **加入外掛。** 把 `examples/plugins/tool_timer.py` 複製到生物設定檔旁的 `plugins/` 資料夾，再加上該檔案開頭印出的 `plugins:` 項目。
4. **進入 Python。** 打開 `examples/code/programmatic_chat.py` 並執行它。
5. **試試組合。** 用 `examples/code/review_loop.py` 看 compose algebra 如何運作。
6. **改跑多代理。** 執行 `examples/terrariums/code_review_team`，觀察頻道流量。

## 另請參閱

- [Getting Started](getting-started.md)：環境設定。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：展示用套件；許多範例與它共用相同模式。
- [Tutorials](../tutorials/README.md)：與這些範例搭配的引導式教學。
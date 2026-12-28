---
title: 範例
summary: KT 附了哪些可以直接執行的範例，各自教你什麼，先看哪一個。
tags:
  - guides
  - examples
---

# 範例

跑一個，然後抄它：repository 的 [`examples/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples) 資料夾裡有生物、團隊、外掛、套件、shell 腳本和 Python 程式，每個都小小的，只示範一件事。

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
```

<a id="examplesagent-apps獨立生物"></a>

## `examples/agent-apps/`：單隻的生物

每個資料夾是一隻生物。執行方式：

```bash
kt run examples/agent-apps/<name>
```

| 生物 | 做法 | 看得到什麼 |
|---|---|---|
| `bounded_agent` | 繼承 | `kt-biome` 的 `swe` 加上自己的上限：`max_iterations`，和它的 sub-agent 共用 |
| `discord_bot` | 群組聊天機器人 | 自訂的 Discord 輸入、輸出、工具，以及自己帶觸發器的外掛；需要 `discord.py`，見它的 README |
| `planner_agent` | 計劃、執行、檢討 | 分別負責計劃、執行和審查的 sub-agent |
| `monitor_agent` | 由觸發器叫醒 | `input: none`、計時器，以及發出警報的自訂工具 |
| `conversational` | 用說的對話 | 自訂的輸入與輸出；在終端機就能執行，換一段設定就改用 Whisper 聽寫 |
| `rp_agent` | 角色扮演 | 角色寫在自己的檔案裡、一啟動就開口的觸發器、下次的對話也還在的記憶 |
| `compact_test` | 測試壓縮 | context 很小又會自動壓縮，很快就能看到壓縮是怎麼進行的 |
| `web_tester` | 在瀏覽器裡測試 | `browser` 外掛只准連到 `localhost`，檢查你電腦上的網頁應用程式；見[瀏覽器](browser.md) |

它們使用你的預設模型；`--llm NAME` 可以改用別的。`bounded_agent` 是從 `kt-biome` 的生物改來的，要先執行 `kt install @kt-biome`。

相關指南：[做一隻生物](creatures.md)、[設定檔](configuration.md)。

<a id="examplesterrariums多代理生態瓶設定"></a>

## `examples/terrariums/`：一起工作的生物

```bash
kt ui examples/terrariums/<name>
```

| 生態瓶 | 怎麼合作 | 生物 |
|---|---|---|
| `living_graph` | 工作需要時多生幾隻，做完就讓它們離開 | `root`，和它為工作生出的生物 |
| `another_machine` | 一隻在這台電腦，另一隻在別台 | `root`，和它在那台生出的一隻 |
| `hand_in` | 反覆修改，最後由你決定要不要 | writer、checker |
| `novel_terrarium` | 一個接一個，最後一隻可以把意見送回開頭 | brainstorm → planner → writer |
| `code_review_team` | 反覆修改，通過審查才結束 | developer、reviewer、tester |
| `research_assistant` | 一隻分配工作，其他的向它回報 | coordinator、searcher、analyst |
| `pair_programming` | 兩隻輪流 | driver、navigator |
| `auto_research` | 一直循環，直到你停下它 | ideator → coder → runner → analyzer |

相關指南：[生態瓶](terrariums.md)。

<a id="examplesplugins外掛-hooks"></a>

## `examples/plugins/`：外掛

每一類 hook 都有一個範例，寫自己的外掛時可以照著做。

| 外掛 | 用到的 hook | 難度 |
|---|---|---|
| `hello_plugin` | `on_load`、`on_agent_start/stop` | 入門 |
| `tool_timer` | `pre/post_tool_execute`、狀態 | 入門 |
| `tool_guard` | `pre_tool_execute`、`PluginBlockError` | 中等 |
| `prompt_injector` | `get_prompt_content`、`pre_llm_call`（修改訊息） | 中等 |
| `response_logger` | `post_llm_call`、`on_event`、`on_interrupt` | 中等 |
| `budget_enforcer` | `pre/post_llm_call`、`on_call_end` 搭配 `StopTurn`、狀態 | 進階 |
| `subagent_tracker` | `pre/post_subagent_run`、`on_task_promoted` | 進階 |
| `webhook_notifier` | `on_turn_end`、`on_interrupt`、`on_compact_start/end` | 中等 |
| `turn_journal` | `on_turn_end`、`background_model`、`data_dir` | 進階 |

旁邊的 `json_tools` 是一對自己寫的工具：工具怎麼找到自己的檔案、怎麼問沙盒、怎麼守先讀再寫的規矩。

相關指南：[外掛](plugins.md)。每一類 hook 可以做什麼，寫在 `examples/plugins/README.md`。

## `examples/packages/`：可安裝的擴充

這些套件有 Python 的部分，也有網頁介面的部分，不用改任何生物的設定。裝在提供網頁介面的那台電腦上；怎麼安裝、有多個使用者時怎麼啟用，見各套件的 README。

| 套件 | 做法 | 看得到什麼 |
|---|---|---|
| [Virtual pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) | 有自己的設定頁，浮在整個介面上 | 每個使用者有自己的圖庫、可以匯入 Codex V1/V2 的寵物、知道你在看哪段對話、拖曳、滑過和點擊時會動 |
| [Live2D pets](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/live2d_pet/README.md) | 有自己的設定，浮在整個介面上 | 跟著對話的進度動作的 Live2D 夥伴 |

`examples/ui-extensions/poll-block` 是一個小套件，在聊天裡加一個自己的區塊：投票。

相關指南：[套件](packages.md)、[UI 擴充](ui-extensions.md)。

<a id="examplescodepython-嵌入"></a>

## `examples/code/`：在 Python 裡使用 KT

在這些程式裡，由你的程式碼決定誰做什麼。每一個用到的部分都不同：有的用[流程](composition.md)的運算子，有的直接用 `Studio`、`Terrarium`、`Creature` 或 `Agent`。

| 程式 | 做法 | 用到的功能 |
|---|---|---|
| `programmatic_chat.py` | 把 agent 當函式庫用 | `Agent.build()`、`run()` → `TurnResult`、`run_stream()` |
| `custom_tools.py` | 把函式變成工具 | `@kt.tool`、`tools=[...]`、`add_tool`、`SessionReader` |
| `batch_grading.py` | 一次處理很多資料夾 | 共用一個引擎、每個資料夾一隻生物、`TurnResult` |
| `terrarium_recipe.py` | 從程式碼啟動生態瓶配方 | `Terrarium.from_recipe()`、頻道、引擎事件 |
| `team_web_service.py` | 你的網頁後面是一個團隊 | 一個引擎、`attach()`、`wire_output()`、`remove_creature()`、FastAPI |
| `terrarium_hotplug.py` | 執行中加入生物、改變連線 | `Terrarium.add_creature()`、`connect()`、`disconnect()` |
| `discord_adventure_bot.py` | 由機器人主導互動 | 共用引擎、需要時才建立生物、遊戲狀態 |
| `debate_arena.py` | 幾隻 agent 輪流發言 | `agent()`、`>>`、`async for`、一直記得對話的 agent |
| `task_orchestrator.py` | 執行時才決定要哪些 agent | `factory()`、`.returns()`、`.each()` |
| `ensemble_voting.py` | 問好幾隻，挑最好的答案 | `&`、`>>` 自動包裝、`\|`、`*`、`.trace()` |
| `review_loop.py` | 撰寫 → 審查 → 修訂 | `.until()`、`.returns()`、一直記得對話的 `agent()` |
| `smart_router.py` | 先分類，再交給適合的 agent | `>> {dict}` 分派、`.returns(Literal)`、`factory()`、`\|` 失敗時的備案 |
| `pipeline_transforms.py` | 一步一步取出資料 | `.returns()`、`.each()`、`.trace()`、agent 和函式混用 |
| `terrarium_flow.py` | 生態瓶裡的生物照固定順序輪流 | `step()`、`.until()`、`.stream()` |

相關指南：[從 Python 使用](programmatic-usage.md)、[用 Python 寫流程](composition.md)。

## `examples/scripts/`：在腳本裡用 `kt run`

從變更寫出提交訊息、每晚一份報告、一整個資料夾的檔案、在 CI 裡審查，還有把回答當 JSON 讀的 Python。每個檔案做什麼，看[清單](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/scripts/README.md)；指南是[腳本裡的 KT](scripts.md)。

## `examples/deployment/`：伺服器

[Docker](deployment-docker.md) 用的 compose 檔（單一容器，或一個主機加幾個 worker），以及[反向代理](deployment-reverse-proxy.md)用的 nginx 設定。

<a id="新讀者建議閱讀順序"></a>

## 第一次看，照這個順序

1. **先執行一個。** `kt run examples/agent-apps/bounded_agent`，看看生物怎麼工作。
2. **改成你的。** 複製那個資料夾，改 `config.yaml`，再執行一次。
3. **加一個外掛。** 把 `examples/plugins/tool_timer.py` 複製到生物設定檔旁邊的 `plugins/` 資料夾，再把檔案開頭寫的 `plugins:` 那一段加進設定檔。
4. **換成 Python。** 打開 `examples/code/programmatic_chat.py` 看一看，再執行它。
5. **把 agent 組合起來。** `examples/code/review_loop.py` 用運算子把寫作和審查接在一起。
6. **讓幾隻生物合作。** 執行 `examples/terrariums/code_review_team`，看它們在頻道裡說什麼。

<a id="另請參閱"></a>

## 延伸閱讀

- [快速開始](getting-started.md)：安裝 KT、加入供應商。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：官方套件，很多範例的做法和它一樣。
- [教學](../tutorials/README.md)：一步一步帶你做，可以和這些範例一起看。
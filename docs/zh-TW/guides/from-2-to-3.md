---
title: 從 2.2 到 3.0
summary: 為 KohakuTerrarium 2.2 寫的套件、外掛、工具、生物或 Python 程式，作者要改什麼。
tags:
  - guides
  - migration
  - packages
---

# 從 2.2 到 3.0

給為 2.2 寫過東西的作者。2.2.7 的文件教過的每個匯入都還能用；模組換了位置的，日誌會寫一次新位置（見 [3.0 的模組位置](../reference/module-layout-3.0.md)）。`BaseTool` 和 `BasePlugin` 的方法也都還在。大多數套件只要改 `kohaku.yaml` 的一行。

從 2.2 以前的版本來的話，請先讀 [2.2 的模組位置](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/module-layout-2.2.md)（英文）。

## 從這裡開始

```bash
kt validate ./my-pack
```

它不需要金鑰，也不會呼叫模型。2.2 的套件會得到這樣的內容：

```text
kohaku.yaml:3: 提醒：field-kit 的作者還沒有用 KohakuTerrarium 3.0.0 試過 0.4.0（作者寫的是 >=2.2.0,<3.0.0）。
creatures/scout/config.yaml:8: 提醒：`show_card` 已經沒有了，會略過
creatures/scout/config.yaml:12: 提醒：子代理「helper」設了 interactive，但沒有作用：它就是一般的子代理。請從設定移除 interactive 和 context_mode。
field-kit [creatures: 1]：沒有錯誤
```

「提醒：」不會讓套件停下來。沒有這兩個字的行才是要修的錯誤。接著用 3.0 跑你自己的測試。

## 套件

試過 3.0 之後，把它寫進範圍：

```yaml
# 之前
framework: ">=2.2.0,<3.0.0"
# 之後：一個套件支援 2.2 和 3.0
framework: ">=2.2.0,<4.0.0"
```

`pyproject.toml` 裡 `kohakuterrarium` 的上限也一樣。

## 生物

| 設定裡寫的 | 在 3.0 | 要做什麼 |
|---|---|---|
| `ask_user` | 載入 `ask` | 不用改 |
| `search_memory` | 載入 `search_history` | 不用改 |
| `show_app`、`canvas_image` | 載入 `canvas` | 不用改 |
| `show_card` | 略過 | 移除；要讓使用者選擇，用 `ask` |
| 子代理 `response` | 略過 | 移除；由生物自己回答 |
| 子代理的 `interactive`、`context_mode`、`output_to`、`output_module` | 沒有作用 | 移除；結果交給上層 |

```yaml
# 之前
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
  - { name: show_card, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
    interactive: true
    output_to: external
```

```yaml
# 之後，2.2 和 3.0 都能用
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
```

保留舊的工具名稱，同一份設定就能在兩個版本使用。簡寫 `- read` 需要 3.0：2.2.7 只讀得懂 `{ name: read, type: builtin }`。

生物不再為頻道的每則訊息開一個回合。有 `@名字` 或回覆是給它的、只有它在聽，或使用者在頻道裡
寫話時，它立刻讀；其他的稍後一起讀。團隊需要每則訊息都讓所有生物開回合的話，在頻道加一行：

```yaml
channels:
  review: { description: 要看的修改, attention: everyone }
```

2.2 會忽略這一行。見[頻道訊息什麼時候讀](../reference/configuration.md#頻道訊息什麼時候讀)。

## 外掛或工具

改了名字的工具，在生物裡用的是新名字，設定寫舊名字時也一樣。比對名稱的程式碼要兩個都認得：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
if kwargs.get("tool_name") == "search_memory":
    return {**args, "k": 5}
# 之後
if kwargs.get("tool_name") in ("search_memory", "search_history"):
    return {**args, "k": 5}
```

有些文件從沒提過的輔助函式已經沒有了：

| 沒有了 | 改用 |
|---|---|
| `utils.async_utils`：`run_with_timeout`、`to_thread`、`gather_with_concurrency`、`first_result`、`retry_async`、`collect_async_iterator`、`AsyncQueue` | `asyncio.wait_for`、`asyncio.to_thread`、`asyncio.Semaphore` 和 `asyncio.wait`，或自己寫幾行 |
| `utils.logging`：`suppress_logging`、`restore_logging`、`disable_colors` | 標準的 `logging` 模組 |
| `modules.subagent`：`InteractiveSubAgent`、`InteractiveOutput`、`ContextUpdate` | 沒有：子代理向上層回答 |
| `llm.codex.auth.oauth_login` | 沒有；測試裡替換它時，給 `monkeypatch.setattr` 加上 `raising=False` |

工具、外掛、觸發器或子代理的程式碼如果匯入了已經不在的東西，就會被略過，生物照常啟動。訊息會說明程式碼用到了什麼；在 3.0 有新名稱的，也會一併寫出。`kt validate` 會把它列為錯誤。

有兩件事不會出錯，但行為不同：

- 你的程式碼放進 `context.session.scratchpad` 的東西，用名稱仍然找得到，但模型列出筆記時不再看得到它。請在工具的回答裡說出名稱。
- `pre_llm_call` 如果在靠近開頭的地方放入會變的文字，例如在系統提示詞後面放時間，仍然能用，但供應商每次都要重新讀整段對話。請把它加在最後一則訊息。

測試如果期待內建的 `explore` 或 `critic` 是 `max_turns == 14`，會失敗：它們沒有固定的輪數。

## 套件的頁面（`ui.api`）

在 3.0，生物有自己的程序，除非設定改成別的。router 用了 `current_engine`，或它的模組匯入 `LocalTerrariumService` 時，也會在那個程序裡執行，所以 2.2 接觸引擎的兩種寫法都還能用。請用比較短的那種：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
@router.get("/bots")
async def bots(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    return [c.name for c in service.engine.list_creatures()]
```

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之後，2.2 和 3.0 都能用
@router.get("/bots")
async def bots(engine=Depends(current_engine)):
    return [c.name for c in engine.list_creatures()]
```

`ui.handler` 留在伺服器裡。這樣的 router 和 handler 不再共享記憶體：一邊存在變數裡的東西，另一邊看不到。兩者需要彼此時，把接觸生物的部分移到 [`ui.node`](ui-extensions.md#在生物身邊執行的程式碼uinode)，它只有 3.0 才有。

## Python 程式

2.2.7 有十二個不需要 Discord 機器人的範例程式，在 3.0 用同樣的呼叫都能跑，其中一個要先做這裡的第一項修改：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
alice = await engine.add_creature("@kt-biome/creatures/general")
bob = await engine.add_creature("@kt-biome/creatures/general")
await engine.connect(alice, bob, channel="a_to_b")   # GraphNameConflictError
# 之後，2.2 和 3.0 都能用
alice = await engine.add_creature("@kt-biome/creatures/general", name="alice", io="headless")
bob = await engine.add_creature("@kt-biome/creatures/general", name="bob", io="headless")
await engine.connect(alice, bob, channel="a_to_b")
```

- 同一個圖裡的兩個生物要有不同的名字，2.2 也是這樣。
- 有 `io="headless"` 時，生物不會讀終端機。沒有它，程式在 2.2.7 可能跑完了也不會結束。
- `Terrarium.resume` 接續從別台電腦來的工作階段檔案時，不會使用[只有檔案提到的](sessions.md#從別處來的工作階段)工具、程式和位址。`use_all_parts=True`（只有 3.0 有）就會使用。

透過 HTTP 使用伺服器的程式，2.2 的 REST 路由都還在，只少了列出可安裝套件的兩個（`registry/remote` 和 `catalog/registry`）；這些套件現在在 `GET /api/catalog/marketplace/packages`。

## 一個套件支援 2.2 和 3.0

1. 設定裡保留舊的工具名稱，每一項都用完整寫法。
2. 程式碼比對名稱時，兩個都要認得。
3. 寫 `framework: ">=2.2.0,<4.0.0"`。
4. 用兩個版本各跑一次你的測試，各在自己的虛擬環境裡，再用 3.0 跑 `kt validate`。2.2 沒有這個指令，請在那裡用 `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")` 把生物建立一次。

套件需要只有 3.0 才有的東西時，發佈一個寫 `>=3.0.0,<4.0.0` 的新版本，並保留最後一個給 2.2 的版本標籤。`kt install @your-package` 會選範圍包含目前 KohakuTerrarium 的最新版本。

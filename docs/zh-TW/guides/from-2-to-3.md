---
title: 從 2.2 到 3.0
summary: 寫過 KohakuTerrarium 2.2 的套件、外掛、工具、生物或 Python 程式，要改哪些地方。
tags:
  - guides
  - migration
  - packages
---

# 從 2.2 到 3.0

給寫過 2.2 東西的人。2.2.7 文件教過的每個 import 都還能用；模組換了位置的，log 會寫一次新位置（見 [3.0 的模組位置](../reference/module-layout-3.0.md)）。`BaseTool` 和 `BasePlugin` 的方法也都還在。大部分套件只要改 `kohaku.yaml` 一行。

從 2.2 更早的版本過來的話，請先讀 [2.2 的模組位置](../reference/module-layout-2.2.md)。

## 從這裡開始

```bash
kt validate ./my-pack
```

不需要金鑰，也不會呼叫模型。2.2 的套件會看到像這樣的結果：

```text
kohaku.yaml:3: 提醒：field-kit 的作者還沒有用 KohakuTerrarium 3.0.0 試過 0.4.0（作者寫的是 >=2.2.0,<3.0.0）。
creatures/scout/config.yaml:8: 提醒：`show_card` 已經沒有了，會略過
creatures/scout/config.yaml:12: 提醒：sub-agent「helper」設了 interactive，但沒有作用：它就是一般的 sub-agent。請從設定移除 interactive 和 context_mode。
field-kit [creatures: 1]：沒有錯誤
```

「提醒：」不會讓套件停下來。沒有這兩個字的行才是要修的錯誤。接著用 3.0 跑你自己的測試。

## 套件

用 3.0 試過後，把它寫進版本範圍：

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
| `show_card` | 略過 | 移除；要讓使用者選擇就用 `ask` |
| sub-agent `response` | 略過 | 移除；生物自己回答 |
| sub-agent 的 `interactive`、`context_mode`、`output_to`、`output_module` | 沒有作用 | 移除；結果交給叫它的生物 |
| kt-biome 的 `cost_tracker`，設了 `budget_usd: 5` | 上限改由外掛 `budget` 繼續負責，生物會告訴你 | 在 `budget` 下寫 `cost_budget: {soft: 4, hard: 5}`，移除 `cost_tracker` |
| `memory: {path: X}` | `memory_read` 與 `memory_write` 用的是 `X`；2.2 一律用設定檔旁邊的 `memory` | 把 `memory` 裡的檔案搬到 `X`，或拿掉 `path` |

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

工具名稱保留舊的，同一份設定兩個版本都能用。簡寫 `- read` 要 3.0 才行：2.2.7 至少要寫 `{ name: read }`。

生物不再為頻道的每則訊息開一輪。有 `@名字` 或回覆是給它的、只有它在聽，或使用者在它最近講過話的頻道裡講話時，它馬上讀；其他的晚點一起讀。團隊需要每則訊息都讓所有生物開一輪的話，在頻道加一行：

```yaml
channels:
  review: { description: 要看的修改, attention: everyone }
```

2.2 會忽略這一行。見[頻道訊息什麼時候讀](../reference/configuration.md#頻道訊息什麼時候讀)。

## 外掛或工具

改名的工具，生物裡用的是新名字，設定寫舊名字也一樣。程式裡比對名稱的地方兩個都要認：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
if kwargs.get("tool_name") == "search_memory":
    return {**args, "k": 5}
# 之後
if kwargs.get("tool_name") in ("search_memory", "search_history"):
    return {**args, "k": 5}
```

有些輔助函式拿掉了，2.2 的指南和參考頁都沒提過它們：

| 拿掉的 | 改用 |
|---|---|
| `utils.async_utils`：`run_with_timeout`、`to_thread`、`gather_with_concurrency`、`first_result`、`retry_async`、`collect_async_iterator`、`AsyncQueue` | `asyncio.wait_for`、`asyncio.to_thread`、`asyncio.Semaphore` 和 `asyncio.wait`，或自己寫幾行 |
| `utils.logging`：`suppress_logging`、`restore_logging`、`disable_colors` | 標準的 `logging` 模組 |
| `modules.subagent`：`InteractiveSubAgent`、`InteractiveOutput`、`ContextUpdate` | 沒有替代：sub-agent 回答給叫它的生物 |
| `llm.codex.auth.oauth_login` | `llm.codex.sign_in.flow.oauth_login`，參數都要寫名稱；測試裡要換掉舊的那個時，給 `monkeypatch.setattr` 加 `raising=False` |
| `core.conversation.sanitize` | 沒有替代：請求裡的每個工具呼叫本來就會有回答 |
| controller 的 `push_event` 和 `push_event_sync` | 外掛裡用 `context.inject_event(event)`，2.2 和 3.0 都能用；其他地方用 `agent.post_event(event)` |

工具、外掛、觸發器或 sub-agent 的程式如果 import 了已經不在的東西，會被略過，生物照樣啟動。訊息會寫程式用到了什麼；3.0 有新名字的也一起寫。`kt validate` 把它列成錯誤。

對話裡的訊息放進去之後就不會再變。直接設定它的 `content` 或其他欄位會出錯，錯誤訊息會寫該怎麼做。`change` 會傳回新的訊息：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
message.content = "shorter"
controller.push_event_sync(event)
# 之後
conversation.change(message, content="shorter")
agent.post_event(event)  # 外掛裡用 context.inject_event(event)
```

Hook 拿到的訊息和 2.2 一樣，是自己的一份字典，這裡不用改。

有三件事不會出錯，但行為不一樣：

- 沒寫 `execution_mode` 的工具類別會直接執行，那一輪會等它的結果；在 2.2 是在背景執行。要跑好幾分鐘的工具，請寫 `execution_mode = ExecutionMode.BACKGROUND`。用 `@kohakuterrarium.tool` 寫的函式，在 2.2 就是直接執行。
- 外掛呼叫 `context.inject_event(event)` 時，閒著的生物會醒來，開始一輪。在 2.2，事件會等到下一輪才被讀到。
- 你的程式放進 `context.session.scratchpad` 的東西，用名稱還是找得到，但模型列出筆記時看不到了。請在工具的回答裡講出名稱。

`pre_llm_call` 如果在靠前面的地方放會變的文字（例如系統提示詞後面放時間），跟 2.2 一樣能用，但供應商每次都要重讀整段對話。請加在最後一則訊息上。

測試裡如果預期內建的 `explore` 或 `critic` 是 `max_turns == 14`，會失敗：它們沒有固定輪數。

## 套件的頁面（`ui.api`）

3.0 裡生物有自己的 process，除非設定改掉。router 用了 `current_engine`，或它的模組 import `LocalTerrariumService` 時，也會在那個 process 裡跑，所以 2.2 兩種碰引擎的寫法都還能用。請用比較短的那種：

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

`ui.handler` 留在伺服器裡。這樣一來 router 和 handler 不再共用記憶體：一邊存在變數裡的東西另一邊看不到。兩邊需要互通時，把碰生物的那部分搬到 [`ui.node`](ui-extensions.md#在生物身邊執行的程式碼uinode)，這是 3.0 才有的。

## Python 程式

2.2.7 裡十二個不需要 Discord 機器人的範例程式，用到的呼叫在 3.0 全都還在，其中一個要做這裡第一項修改：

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

- 同一張圖裡兩隻生物名字要不一樣，2.2 也是。
- 加 `io="headless"` 生物才不會讀終端機。沒加的話，2.2.7 的程式可能跑完了也不結束。
- `Terrarium.resume` 接著做另一台電腦帶來的紀錄檔時，不會用[只有檔案提到的](sessions.md#從別處來的對話)工具、程式和位址。`use_all_parts=True`（3.0 才有）就會用。

用 HTTP 呼叫伺服器的程式：2.2 的 REST route 都還在，只少了列出可安裝套件的兩個（`registry/remote` 和 `catalog/registry`）；那些套件現在在 `GET /api/catalog/marketplace/packages`。

## 用 pip 更新之後

KT 3.0 用的是 `pymupdf` 1.x。2.2 沒有給 `pymupdf` 設版本上限，而 `pymupdf` 2.x 會多帶大約 60 MB 的函式庫，KT 用不到。更新時 `pymupdf` 會退回 1.x，那些函式庫則留在原地，所以 pip 會說：

```text
pymupdf4llm 2.3 requires pymupdf==2.3, but you have pymupdf 1.28.2 which is incompatible.
```

這對 KT 沒有影響：讀 PDF、畫 SVG、瀏覽器裡的 PDF 頁面，都跟全新安裝一樣。`kt doctor` 會列出留下了什麼，並給你移除的指令。

| 安裝方式 | 留下什麼 |
|---|---|
| `pip`、`uv pip`、`pipx` | 大約 60 MB，執行 `kt doctor` 給的指令就會清掉 |
| `uv tool` | 沒有 |
| 桌面 app、一行安裝 | 沒有，每個版本都有自己的資料夾 |

如果同一個環境裡有你自己的程式在用 `pymupdf4llm`，請裝搭配 `pymupdf` 1.x 的版本：`pip install "pymupdf4llm<2"`。需要 `pymupdf` 2.x 的程式，請放在另外的環境。

## 要讓別的電腦連的伺服器

在 2.2，`kt host`、`kt-aio` 和 `python -m kohakuterrarium.api.main` 會直接把網頁開放給這台電腦接到的所有網路，不管你有沒有要求。在 3.0，你自己開放之前，網頁只有這台電腦打得開。worker 照舊連得上。

| 怎麼啟動的 | 更新之後 | 要改的話 |
|---|---|---|
| `kohakuterrarium-all.service` | 只有這台電腦打得開網頁 | 開放：把 `KT_HTTP_HOST=0.0.0.0` 寫進 `/etc/kohakuterrarium/all.env`，再重新啟動服務 |
| 你自己的 unit 或腳本，用 `kt host` 或 `api.main` 而沒有 `--host` | 只有這台電腦打得開網頁 | 開放：加上 `--host 0.0.0.0` |
| `kohakuterrarium-host.service` | 跟以前一樣開放，因為 unit 檔裡寫了位址 | 只留給這台電腦：再跑一次 `sudo kt service install --host`，然後重新啟動服務 |
| 用 `-p 8001:8001` 的 container | 跟以前一樣開放 | 只留給這台電腦：`-p 127.0.0.1:8001:8001` |

`sudo kt service status --all`（或 `--host`）會說誰打得開網頁。再跑一次 `kt service install --host` 時，token 和資料夾都照舊，worker 一樣連得上；加上 `--http-host 0.0.0.0`，網頁就繼續開放。

沒有登入時，連得到網頁的人都能在這台電腦上執行指令。開放之前，先設[登入](authentication.md)。

## 一個套件支援 2.2 和 3.0

1. 設定裡保留舊工具名稱，每一項都用完整寫法。
2. 程式比對名稱時兩個都要認。
3. 寫 `framework: ">=2.2.0,<4.0.0"`。
4. 兩個版本各跑一次你的測試，各在自己的虛擬環境，再用 3.0 跑 `kt validate`。2.2 沒有檢查套件的指令：`kt doctor <資料夾>` 可以用你設好的模型建一隻生物；沒有模型的話，用 `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")` 把生物建一次。

套件需要只有 3.0 才有的東西時，發一個寫 `>=3.0.0,<4.0.0` 的新版本，保留最後一個給 2.2 的版本 tag。`kt install @your-package` 會挑版本範圍包含目前 KohakuTerrarium 的最新版。

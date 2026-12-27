---
title: 在別處工作的生物
summary: 生物留在這裡時，它的工具怎麼在另一個地方執行，以及新增工具或讀取工作資料夾時要注意什麼。
tags:
  - dev
  - tools
---

# 在別處工作的生物

設了 `works_at` 的生物住在這個行程裡，[在另一台電腦上工作](../guides/work-elsewhere.md)。程式碼裡叫 `hypha/`，取自真菌伸到遠處的菌絲。使用者不會看到這個字。

## 想法

KT 自己的工具是純 Python，所以同樣的類別就在那邊執行：KT 開一條連線到那邊的一個 Python，把需要的原始碼送進它的記憶體，之後每次呼叫是去一則、回一則訊息。工具沒有第二份，那邊也沒有東西要安裝或更新：每條連線都帶著開啟它的那個 KT 的程式碼。

```
executor ── hands.run_of(tool) ──► 這裡 │ 這裡，帶檔案過來 │ 那邊 │ 拒絕
                                                              │
                          pool：每個地點一個 Lead ── Link ── Line ══ ssh │ docker exec │ WebSocket
                                                                              │
                                             there/boot.py ► there/hand.py ► there/calls.py ► 工具
```

## 什麼在哪裡執行

由工具類別的 `works` 決定（`hypha/works.py`），各個字的意思見[自訂模組](../guides/custom-modules.md)。KT 自己的類別一定會寫。外來的工具沒寫就不能用，除非設了 `package_tools_here`。套件的類別如果繼承 KT 的工具，不會因此得到那個字。

`JobExecutor` 在所有外掛 hook 之後才問 `hands`，sub-agent 也一樣。沒有地點時 `hands` 是 `None`，其他生物的代價就只有這一次比較。它是欄位而不是外掛，因為失敗的 hook 會被略過，指令就會在這台電腦上執行。

**沒有連線就不執行。** 一次呼叫會嘗試連線一次，最多 20 秒，連不上就失敗。執行到一半斷線的呼叫也會失敗，並說明不知道做到哪裡。沒有任何東西會退回這台電腦執行。

## 工作資料夾

`executor._working_dir` 指向 `<config>/hypha/places` 底下 KT 自己的一個空資料夾。沒考慮到這件事的程式碼在裡面什麼都找不到，不會誤拿這裡同名的檔案。那邊的資料夾是文字：`hands.folder`。所以：

- 要把資料夾顯示給人看時，有 `hands` 就讀 `hands.folder`。
- 要打開生物的檔案時，用 `hands` 的 `brought`、`fetch`、`put`、`ask`。
- 網頁需要的東西走 `studio/node/at_place/`：生物的 `files_node` 是像 `at:_host/dev@vps.example` 的文字，網頁把它拆成 `place` 和 `node` 送出，操作在生物住的地方執行。

`hands.project` 放著 KT 為了提示詞而讀的專案內容的副本（context 檔案、技能、專案的 sub-agent）。

## 回來的東西

**回來的是資料，不是 KT 的結果。** 那台電腦可能被別人控制，所以它送來的東西不會照原樣使用。KT 問的每個問題在 `received.py` 都有一個形狀；`Link.ask` 只取形狀寫明的欄位，照各自的上限做出新的答案，其他一律丟掉。沒有形狀的問題不會問出去。以工具結果來說，留下的是：文字、結束代碼、錯誤、本身帶著內容的圖片、檔案的改動、截短的資訊。`hands._result` 再用這些做出新的 `ToolResult`。

- **那邊的路徑永遠只是文字。** 這裡不會照著它開啟、寫入或刪除檔案。改動帶著它發生的地點（`change["at"]`），只有生物還在那裡工作時才能復原。
- **要開啟路徑，先問它在哪一台電腦上。** 執行中的生物看 `agent.hands`；在這裡執行的工具呼叫 `context.resolve_path`，遇到那邊的路徑會拒絕；已儲存的對話由 `studio/persistence/resume/folders.require_here` 擋下。查不出在哪台電腦上的路徑一律拒絕，不會在這裡試著開啟。
- **生物以前提到的檔案，還是算在當時那台電腦上。** 對話的 `worked_elsewhere` 記著哪些生物曾在別的地點工作。這樣的生物回到這裡工作後，只有它工作資料夾裡的檔案算是這裡的；已經離開對話的，一個都不算。
- **專案只有給模型讀的文字會過來**：`hypha/there/project.py` 列出的檔名，以及技能和 sub-agent 的 `.md`（`project.is_readable`）。KT 會匯入或執行的檔案都不會。
- **沒有人會往代表那個地點的資料夾上面找。** `config_dir.stands_for_place` 判斷是不是這種資料夾；從工作資料夾往上走的程式碼（`project_root`、`project_folders`、kt-biome 的規則檔）到這裡就停。
- **伺服器說的話不會進入要使用者貼上的指令。** `hypha/lines/ssh.py` 只用地點本身和這裡的 `ssh -G` 說的內容組成指令。金鑰先比對，才存下來（`known_host.py`）。
- **檔名和類型由這裡決定**：副本的檔名由 `safe_name` 產生，放在以雜湊命名的資料夾；網頁顯示的檔案類型依檔名判斷，不採用那邊說的類型。

新的問題要在 `ANSWERS`、`FRAMES` 或 `TOLD` 加上形狀；忘了的話，第一次使用就會出現 `KeyError`。

## 連線

`Line` 是兩條位元組串流。`hypha/lines/ssh.py` 啟動使用者自己的 `ssh`，不問問題，也不轉送 agent、連接埠或 X；`hypha/lines/docker.py` 啟動 `docker exec`；`hypha/lines/called.py` 接收連過來的電腦的 WebSocket。`hypha/lines/python.py` 在那邊找 Python 3.10 以上的版本，找不到就帶一份過去，用雜湊檢查，放在 `~/.cache/kohakuterrarium`。

每個 frame 是一段 JSON 開頭，後面接位元組（`frames.py`）。KT 可以要求那邊做任何事；那邊只能向 KT 要可以送過去的模組原始碼（`code.py`）。它送來的東西不會被當成請求，不能決定這裡寫到哪個路徑，大小也有限制。

在同一個地點工作的生物共用一條連線，最後一隻離開後再保持一分鐘。任一邊太久沒有聲音，另一邊就放棄：KT 等 45 秒，那邊等 60 秒，並結束還在為呼叫執行的程式。之後只要還有生物在那裡工作，`pool.Lead` 就會自己重新連線（`WAITS_S`），除非原因在 `FOR_THE_USER` 裡，等再久也沒用。這段期間狀態是 `again`，不再嘗試時是 `lost`。已經結束的指令所留下的程式不會被動到。

按停止後，這裡立刻返回，之後才通知那邊結束程式。會寫入那邊檔案的動作都經過 `hypha/there/state.alone`，同一個檔案一次只有一個在寫：工具、送過去的檔案、網頁和復原都一樣。

## 生物不能藉此得到什麼

- **沙盒禁止連網時**，生物不能開出在別的地點工作的幫手，除非自己就在那裡工作（`terrarium/tools/spawn/at_place.py`）；沙盒的主機清單也算在內。
- **地點不再開放給某個帳號後**，原本在那裡工作的生物還是會回來，但沒有那邊的工具，也不會改用這裡的，並且會說明原因（`Hands.closed`，理由 `not_open`）。不能再選那個地點。
- **以程式執行的 MCP 伺服器**一律不啟動，不管設定怎麼寫。

## 自己連過來的電腦

`/hand/<code>` 給出一個 shell 腳本，裡面有 `hypha/calling/caller.py`；腳本再對同一個入口開 WebSocket（`api/places/door.py`），這個入口在登入之前。這個碼五分鐘內能用一次；斷線的電腦用一把只存在兩邊記憶體裡的 token 回來，token 放在 header，不在網址裡。電腦只借給產生那一行的帳號，別的帳號用不到。它會報上自己 machine id 的雜湊，所以同名的第二台電腦會得到另一個名字（`callers.json`）。從外面使用 KT 的入口只放行這些路徑，不會因此開放 KT 的其他路徑。

## 改東西時要看什麼

| 你加了 | 接著 |
|---|---|
| 內建工具 | 寫 `works`。清單裡有工具沒寫時，測試會失敗 |
| 檔案工具、`bash` 或 `python` 開頭的 import | 它會送過去，所以要能在 Python 3.10 只用標準函式庫執行，而且每條新連線都會變慢 |
| 讀取 `_working_dir` 的程式碼 | 先看有沒有 `hands` |
| 呼叫前的詢問 | 要寫出地點：`permgate` 的卡片和 `ask` 裡的 `at` |

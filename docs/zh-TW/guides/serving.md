---
title: 用伺服器提供 KT
summary: 用 `kt web`、`kt app` 或 `kt serve` 打開網頁介面和 API，以及伺服器停住、結束時怎麼辦。
tags:
  - guides
  - serving
  - http
---

# 用伺服器提供 KT

這一頁說明怎麼打開網頁介面、桌面視窗，或讓 KT 一直在背景執行。

有三個指令：`kt web` 在終端機裡執行伺服器，`kt app` 開一個桌面視窗，`kt serve` 讓伺服器在背景執行。頁面和功能都一樣，差別只在什麼時候結束。

想在自己的程式裡使用生物，不需要伺服器，見[agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列 |
|---|---|---|
| 啟動、停止、查看伺服器 | | `kt serve start`、`stop`、`restart`、`status` |
| 選擇位址與連接埠 | | `kt serve start` 與 `kt web` 的 `--host`、`--port` |
| 看紀錄 | 工作階段的 **除錯** 頁 | `kt serve logs` |
| 登入時自動啟動 | 設定 → **啟動** → **登入時啟動**，用手機也可以 | `kt serve at-login on` |
| 開機時自動啟動 (Linux) | | `kt service install` |
| 從其他裝置使用 | 設定 → **手機與遠端** | `kt serve tunnel` |
| [讓生物在伺服器裡執行，而不是自己的程序](#讓生物在自己的程序裡執行) | 設定 → **行為** → **進階** → **生物在哪裡執行** | `kt config node set process same` |
| 有自己的程序時：重新啟動生物，頁面不受影響 | 設定 → **行為** → **重新啟動生物** | |

## 我該用哪一個？

| 指令 | 什麼時候結束 | 適合 |
|---|---|---|
| `kt web` | 按 Ctrl+C，或關掉終端機 | 在這台電腦的瀏覽器裡用，網址是 `http://127.0.0.1:8001`。 |
| `kt app` | 關掉視窗時，除非裡面住著 [Gems](gems.md) | 想把 KT 當成應用程式，而不是瀏覽器分頁。 |
| `kt serve` | 執行 `kt serve stop` 時；關掉終端機不影響 | 要一直執行的生物、用 SSH 連的機器、伺服器。 |

三者的功能完全相同。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 預設只有這台電腦能用（`127.0.0.1`），連接埠是 `8001`，被佔用時用下一個空著的。
- 這台電腦上已經有你的 KT 在執行時，`kt web` 會說出它在哪裡並打開它的頁面，不會再開第二個。
  想在旁邊再開一個，用 `kt web --port 8002`；加上 `--host` 或 `--dev` 也會另開一個。沒有終端機時（例如當成服務），一定會啟動伺服器。
- `--dev` 是開發前端時用的，不需要先建置頁面；另外執行 `npm run dev --prefix src/kohakuterrarium-frontend`，改了就會更新。[從其他裝置使用](use-from-outside.md)時看到的是上一次建置的頁面，所以開放之前先建置一次。
- 在終端機裡會說出網頁在哪裡、誰連得到、日誌在哪裡；加上 `--log-level` 則改為直接顯示日誌。
- 按 Ctrl+C 結束，結束前會先儲存工作階段。

從原始碼執行時，要先建置網頁，`kt web` 才能啟動：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

用 PyPI 安裝的已經包含頁面，不用這一步。

## `kt app`

```bash
kt app
kt app --port 8002
```

它會打開桌面視窗，終端機可以繼續使用。視窗用 `pywebview` 畫出，用 pip 或原始碼安裝時要加上 `desktop`：`pip install "kohakuterrarium[desktop]"`。

關閉視窗後，伺服器也會一起停止。裡面住著 Gems 時，KT 會在沒有視窗的情況下繼續執行，見[桌面應用程式](desktop-app.md#kt-app-和-gems)。

## `kt serve`

```bash
kt serve start                  # 在背景執行
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # 是否在執行、位址、程序編號
kt serve logs --follow          # 一直看新的日誌
kt serve logs --lines 200
kt serve stop                   # 先收尾再結束，30 秒後強制結束
kt serve stop --timeout 60       # 給它更多時間
kt serve restart                # 停止，再用同樣的選項啟動
kt serve at-login on            # 登入時自動啟動；預設關閉
```

`stop` 和 `restart` 會先讓伺服器儲存工作階段，並結束正在做的事。有生物在工作時，指令會寫出是哪些。超過 `--timeout` 的秒數就強制結束。下次啟動時，原本在執行的工作階段會回來，做到一半的生物會繼續做完。如果不是這樣正常結束的，例如當掉或停電，那一輪會[等你決定](sessions.md)。

它的狀態寫在這些檔案裡（設定了 `KT_CONFIG_DIR` 時在那個資料夾；`--home-dir` 只移動伺服器的資料，不移動它們）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # 程序識別、url、host、port、started_at、git commit、version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

伺服器當掉或電腦重新開機之後，這些檔案可能還在。`kt serve status` 會說上一個伺服器沒有收尾就結束了，`kt serve start`、`stop` 和 `restart` 會清掉它們。

這時同一個程序編號可能已經是別的程式了。`kt serve` 會比對程序的啟動時間，不會結束別的程式。分不出來時，`status` 顯示 `unknown`，其他指令不動那個程序，只印出它的編號和手動結束它的指令。

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

這樣改前端時頁面會馬上更新，關掉終端機後伺服器也還在。

<a id="什麼時候適合用-daemon"></a>

## 什麼時候用 `kt serve`

- SSH 常常斷線：用 `kt serve start` 執行，再用 `ssh -L 8001:localhost:8001` 連回來。
- 在遠端機器上，不想一直開著一個終端機。
- 要長時間執行的生物，不該因為終端機關掉就停下。
- 好幾個人要用同一個 KT。先設定[登入](authentication.md)，再加上 `--host 0.0.0.0`。

<a id="api-本身"></a>

## API

三個指令提供的 API 都一樣：

- REST：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket：聊天、頻道和日誌的即時內容

完整的清單見 [HTTP API 參考](../reference/http.md)。

## 伺服器停止回應時

伺服器裡的所有工作階段共用同一個事件迴圈，所以一段卡住的程式碼會讓所有工作階段一起停住。伺服器（`kt web`、`kt serve`、`kt app`、其他機器上的 worker）會看著自己的迴圈，超過 500 毫秒沒有回應，就在 `~/.kohakuterrarium/logs/` 的日誌和 stderr（`kt serve logs`）寫一筆警告：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：卡在哪裡，最後一項是正在執行的程式碼。
- `held_by`：正在執行的是套件的哪個工具、外掛、觸發器、輸入或輸出；都不是時寫 `unknown`。
- `busy_threads`：其他正在執行的執行緒，它們很忙時會拖慢迴圈。
- `gc_pause_ms`：這段時間裡最長的一次垃圾回收。
- `stalls_not_logged`：上一筆之後還有幾次停頓沒有寫下來。

一直沒有恢復時，每 10 秒再寫一筆；恢復時寫 `Event loop responds again` 和總共停了多久。`Event loop did not respond for a while` 表示連負責看的執行緒也停住了：可能是垃圾回收、一直不放手的 C 程式碼，或電腦睡眠過。這時造成停頓的程式碼可能已經執行完了。

裡面只有檔名、行號、函式名稱、執行緒名稱和時間，沒有訊息、參數或金鑰。回報伺服器卡住的問題時，請附上這些紀錄。

套件的程式碼一直不把迴圈交回來時，KT 會結束它，讓其他工作階段繼續：一直在執行的，60 秒後；停在同一個呼叫裡的（例如 `time.sleep`），10 分鐘後。那次呼叫會失敗，錯誤裡寫著是哪一行；生物會繼續工作。永遠不返回的系統呼叫無法結束，只能在這裡指出來。`KT_LOOP_END_SECONDS` 設定那 60 秒（等待中的呼叫是它的十倍），`0` 則什麼都不結束。`kt run` 與 `kt resume` 也一樣。

`KT_LOOP_STALL_MS` 設定超過多久才算（`0` 是關閉），`KT_LOOP_STALL_LOG_SECONDS` 設定兩筆之間至少隔多久。這項檢查大約用掉一個 CPU 核心的 0.1%。

## 讓生物在自己的程序裡執行

伺服器只管頁面，每個帳號的生物在旁邊的另一個程序裡執行。想全部放在伺服器裡，設定 [`node.process: same`](../reference/configuration.md#節點程序-nodejson)。分開執行時：

- **它很忙。** 生物讓程序卡住超過 3 秒時，頁面顯示忙碌，列表上是最後知道的內容；你的訊息會等那一步做完才讀。70 秒後（比 `KT_LOOP_END_SECONDS` 多 10 秒），每個頁面上方會有一條提示，說明從幾點起沒有回應，並提供**重新啟動生物**：這會結束那一步，那一輪等你決定。終端介面在輸入框上方說明，按 `alt+n` 重新啟動；`kt web` 的終端機也會說，`kt serve logs` 裡有一筆紀錄。KT 不會自己這麼做，因為那一步可能還在做。
- **它結束了。** KT 會重新啟動它，打開原來的工作階段。做到一半的那一輪會標出來，按**繼續**或傳一則訊息才會接著做。在那之前它列在**等你決定**裡，一個團隊一列，按那裡的**繼續**會讓團隊的生物都接著做；不管有幾個工作階段，通知只有一則。排在後面的訊息會送出。生物正在執行的指令會跟著結束；已經做完的指令留下來的程式會繼續執行。整個伺服器被強制結束時也一樣，再次啟動後就是這樣。當時還在啟動的工作階段，會用原來的設定再啟動；如果連生物都還沒開始建立，就什麼都不留下。
- **同一個工作階段連續三次讓它結束。** 那個工作階段會先關著，等你自己打開，還在排隊的訊息標示為**未傳送**；其他的照常回來。
- **十分鐘內結束三次，又找不出是哪個工作階段。** KT 會先停下，10 分鐘後再試，之後一小時試一次，直到它能好好執行十分鐘。頁面會寫出下次什麼時候試，按**重新啟動**就馬上試。存下的工作階段都還在列表裡。伺服器的日誌會寫出每次結束時它在做什麼，例如正在打開哪個工作階段或哪隻 Gems。
- **你重新啟動它**：設定 → **行為** → **重新啟動生物**。頁面不受影響，正在工作的生物會自己接著做。

有[帳號](authentication.md)時，某個帳號的程序 15 分鐘沒有人用就會結束（[`idle_minutes`](../reference/configuration.md#節點程序-nodejson)），把記憶體空出來。那個人再打開頁面時會重新啟動，工作階段和之前一樣。有下面任何一項時不會結束：

- 這個帳號打開的頁面、終端機或連著的機器
- 正在工作的生物、還在執行的工作、等待中的訊息或壓縮
- Gems（休息中的也算），或受邀管理 KT 的外部 agent
- 進行中、等待中或受阻的驅力
- 觸發器，例如計時器（只有頻道的不算），或套件提供的輸入，例如聊天軟體
- 打開的瀏覽器、連著的 MCP 伺服器，或套件啟動的工作
- 沒有存成檔案的工作階段
- 用 `keeps_awake()` 說自己還需要執行的外掛

伺服器和這個程序各寫一個日誌，都在 `~/.kohakuterrarium/logs/`；程序的結束碼寫在伺服器的那一個裡。工作階段的**除錯**頁把兩個依時間合在一起，也可以只看其中一個。舊的日誌[在 30 天後刪除](../reference/configuration.md#記錄檔-logsjson)。

## 疑難排解

- **`kt web` 說找不到 `web_dist`。** 先照上面建置網頁，或用 `kt web --dev`，並另外執行 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 說上一個伺服器沒有收尾就結束了。** 它當掉了、被強制結束，或電腦重新開機。再執行一次 `kt serve start` 就好，舊的檔案會清掉。
- **`kt serve status` 說無法確定伺服器是否在執行。** 記下的程序編號有程式在用，但分不出是不是 KT。照印出的說明做：是 KT 就手動結束它，不是就刪除 `~/.kohakuterrarium/run/web.json`。
- **連接埠 8001 被佔用。** `kt web` 和 `kt serve` 會用下一個空著的，並印出網址。要自己選就用 `--port`。
- **`kt web` 沒有打開瀏覽器。** 它只印出網址，請自己打開。
- **從另一台電腦連不上。** 預設只有這台電腦能用。先設定[登入](authentication.md)，再用 `--host 0.0.0.0` 重新啟動。啟動時會列出其他裝置可用的位址；沒有設定登入時會警告：連得到的人都能在這台電腦上執行指令。
- **`kt app` 沒有打開視窗。** 缺少 `pywebview` 時，終端機會寫出安裝它的指令；其他原因寫在 `~/.kohakuterrarium/app.log`。也可以先用 `kt web`，它不需要視窗。

## 延伸閱讀

- [網頁的版面](frontend-layout.md)：每個頁面有什麼，以及可以在聊天旁邊打開的內容。
- [HTTP API 參考](../reference/http.md)：REST 和 WebSocket 的所有位址。
- [命令列參考](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的選項。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：接下來的計畫。

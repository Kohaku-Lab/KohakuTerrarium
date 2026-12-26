---
title: 用伺服器提供 KT
summary: 用 `kt web`、`kt app` 或 `kt serve` 打開網頁和 API，以及伺服器停住、結束時怎麼辦。
tags:
  - guides
  - serving
  - http
---

# 用伺服器提供 KT

這一頁講怎麼打開網頁、桌面視窗，或讓 KT 一直在背景跑。

三個指令：`kt web` 在終端機裡跑伺服器，`kt app` 開桌面視窗，`kt serve` 讓伺服器在背景跑。頁面和功能一樣，差在什麼時候結束。

想在自己的程式裡用生物的話不需要伺服器，見 [agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列 |
|---|---|---|
| 啟動、停止、查看伺服器 | | `kt serve start`、`stop`、`restart`、`status` |
| 選位址和連接埠 | | `kt serve start` 和 `kt web` 的 `--host`、`--port` |
| 看 log | 對話的**除錯**頁 | `kt serve logs` |
| 登入時自動啟動 | 設定 → **啟動** → **登入時啟動**，用手機也行 | `kt serve at-login on` |
| 開機時自動啟動（Linux） | | `kt service install` |
| 從其他裝置用 | 設定 → **手機與遠端** | `kt serve tunnel` |
| [讓生物在伺服器裡跑，而不是自己的 process](#讓生物在自己的-process-裡執行) | 設定 → **行為** → **進階** → **生物在哪裡執行** | `kt config node set process same` |
| 只重新啟動生物，頁面不受影響 | 設定 → **行為** → **重新啟動生物**（那裡會寫出會中斷什麼） | |

## 我該用哪一個？

| 指令 | 什麼時候結束 | 適合 |
|---|---|---|
| `kt web` | 按 Ctrl+C，或關掉終端機 | 在這台電腦的瀏覽器裡用，網址 `http://127.0.0.1:8001`。 |
| `kt app` | 關掉視窗時（裡面住著 [Gems](gems.md) 除外） | 想把 KT 當應用程式而不是瀏覽器分頁。 |
| `kt serve` | 跑 `kt serve stop` 時；關終端機不影響 | 要一直跑的生物、用 SSH 連的電腦、伺服器。 |

三者功能完全一樣。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 預設只有這台電腦能用（`127.0.0.1`），連接埠 `8001`，被占用時用下一個空的。
- 這台電腦上已經有你的 KT 在跑時，`kt web` 會告訴你在哪、打開它的頁面，不再開第二個。想在旁邊再開一個，用 `kt web --port 8002`；加 `--host` 或 `--dev` 也會另開一個。沒有終端機時（例如當成服務）一定會啟動伺服器。
- `--dev` 是開發前端用的，不用先建置頁面；另外跑 `npm run dev --prefix src/kohakuterrarium-frontend`，改了就更新。[從其他裝置使用](use-from-outside.md)看到的是上次建置的頁面，所以開放前先建置一次。
- 在終端機裡會說網頁在哪、誰連得到、log 在哪；加 `--log-level` 改為直接顯示 log。
- 按 Ctrl+C 結束，結束前先存對話。

從原始碼跑時要先建置網頁，`kt web` 才能啟動：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

PyPI 裝的已經包含頁面，不用這一步。

## `kt app`

```bash
kt app
kt app --port 8002
```

它打開桌面視窗，終端機可以繼續用。視窗用 `pywebview` 畫，用 pip 或原始碼裝的要加 `desktop`：`pip install "kohakuterrarium[desktop]"`。

關掉視窗伺服器也一起停。裡面住著 Gems 時，KT 在沒有視窗的情況下繼續跑，見[桌面應用程式](desktop-app.md#kt-app-和-gems)。

## `kt serve`

```bash
kt serve start                  # 在背景執行
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # 是否在執行、位址、程序編號
kt serve logs --follow          # 持續看新的 log
kt serve logs --lines 200
kt serve stop                   # 先收尾再結束，30 秒後強制結束
kt serve stop --timeout 60       # 給它更多時間
kt serve restart                # 停止，再用同樣的選項啟動
kt serve at-login on            # 登入時自動啟動；預設關閉
```

`stop` 和 `restart` 先讓伺服器存對話、結束手上的事。有生物在工作時指令會寫是哪些。超過 `--timeout` 秒就強制結束。下次啟動時原本在跑的對話會回來，做到一半的生物接著做完。不是這樣正常結束的（當掉、停電），那一輪[等你決定](sessions.md)。

它的狀態寫在這些檔案（有設 `KT_CONFIG_DIR` 時在那個資料夾；`--home-dir` 只移動伺服器資料，不移動它們）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # 程序識別、url、host、port、started_at、git commit、version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

伺服器當掉或電腦重開機後這些檔案可能還在。`kt serve status` 會說上一個伺服器沒收尾就結束了，`kt serve start`、`stop`、`restart` 會清掉。

這時同一個 PID 可能已經是別的程式。`kt serve` 比對啟動時間，不會結束別的程式。分不出來時 `status` 顯示 `unknown`，其他指令不動它，只印出 PID 和手動結束的指令。

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

這樣改前端頁面馬上更新，關掉終端機伺服器也還在。

<a id="什麼時候適合用-daemon"></a>

## 什麼時候用 `kt serve`

- SSH 常斷線：`kt serve start`，再用 `ssh -L 8001:localhost:8001` 連回來。
- 在遠端電腦上，不想一直開著終端機。
- 要長時間跑的生物，不該因為終端機關掉就停。
- 好幾個人要用同一個 KT。先設[登入](authentication.md)，再加 `--host 0.0.0.0`。

<a id="api-本身"></a>

## API

三個指令提供的 API 一樣：

- REST：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket：聊天、頻道和 log 的即時內容

完整清單看 [HTTP API 參考](../reference/http.md)。

## 伺服器停止回應時

伺服器裡所有對話共用同一個 event loop，一段卡住的程式會讓所有對話一起停。伺服器（`kt web`、`kt serve`、`kt app`、其他電腦上的 worker）盯著自己的 loop，超過 500 毫秒沒回應，就在 `~/.kohakuterrarium/logs/` 的 log 和 stderr（`kt serve logs`）寫一筆警告：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：卡在哪，最後一項是正在跑的程式。
- `held_by`：正在跑的是套件的哪個工具、外掛、觸發器、輸入或輸出；都不是就寫 `unknown`。
- `busy_threads`：其他正在跑的 thread，它們很忙時會拖慢 loop。
- `gc_pause_ms`：這段時間最長的一次垃圾回收。
- `stalls_not_logged`：上一筆之後還有幾次停頓沒寫。

一直沒恢復時每 10 秒再寫一筆；恢復時寫 `Event loop responds again` 和總共停多久。`Event loop did not respond for a while` 表示連盯著的 thread 也停了：可能是垃圾回收、一直不放手的 C 程式，或電腦睡眠過。這時造成停頓的程式可能已經跑完。

裡面只有檔名、行號、函式名、thread 名和時間，沒有訊息、參數或金鑰。回報伺服器卡住時請附上這些紀錄。

套件的程式一直不把 loop 交回來時，KT 會結束它讓其他對話繼續：一直在跑的 60 秒後；停在同一個呼叫裡的（例如 `time.sleep`）10 分鐘後。那次呼叫失敗，錯誤裡寫是哪一行；生物繼續工作。永遠不返回的系統呼叫結束不了，只能在這裡指出。`KT_LOOP_END_SECONDS` 設那 60 秒（等待中的呼叫是十倍），`0` 是什麼都不結束。`kt run` 和 `kt resume` 也一樣。

`KT_LOOP_STALL_MS` 設超過多久才算（`0` 關閉），`KT_LOOP_STALL_LOG_SECONDS` 設兩筆之間至少隔多久。這項檢查大約用掉一個 CPU 核心的 0.1%。

## 讓生物在自己的 process 裡執行

伺服器只管頁面，每個帳號的生物在旁邊另一個 process 跑。想全放在伺服器裡，設 [`node.process: same`](../reference/configuration.md#節點-process-nodejson)。分開跑時：

- **它很忙。** 生物讓 process 卡超過 3 秒時，頁面顯示忙碌，清單上是最後知道的內容；你的訊息等那一步做完才讀。70 秒後（比 `KT_LOOP_END_SECONDS` 多 10 秒），每個頁面上面出現一條提示，說從幾點起沒回應，並給**重新啟動生物**：它結束那一步，那一輪等你決定。終端機介面在輸入框上面說明，按 `alt+n` 重啟；`kt web` 的終端機也會說，`kt serve logs` 有紀錄。KT 不會自己做，因為那一步可能還在跑。
- **它結束了。** KT 重啟它、打開原本的對話。做到一半的那一輪會標出來，按**繼續**或傳訊息才接著做。在那之前它列在**等你決定**，一個團隊一列，按那裡的**繼續**讓團隊的生物都接著做；不管幾段對話，通知只有一則。排隊的訊息送出。生物正在跑的指令跟著結束；已經跑完的指令留下的程式繼續跑。整個伺服器被強制結束時也一樣，再啟動後就是這樣。當時還在啟動的對話用原本設定再啟動；連生物都還沒建的話什麼都不留。
- **同一段對話連三次讓它結束。** 那段對話先關著等你自己打開，排隊的訊息標**未傳送**；其他照常回來。
- **十分鐘內結束三次，又找不出是哪段對話。** KT 先停下，10 分鐘後再試，之後一小時一次，直到能好好跑十分鐘。頁面寫下次什麼時候試，按**重新啟動**馬上試。存下的對話都還在清單。伺服器 log 寫每次結束時它在做什麼，例如正在打開哪段對話或哪隻 Gems。
- **你重啟它**：設定 → **行為** → **重新啟動生物**。頁面不受影響，工作中的生物自己接著做。
- **套件更新了**，而 process 已經載入過舊版程式：等到[重新啟動不會弄丟任何東西](packages.md#執行中的-kt-什麼時候用新版)時，它會自己重新啟動。

有[帳號](authentication.md)時，某帳號的 process 15 分鐘沒人用就結束（[`idle_minutes`](../reference/configuration.md#節點-process-nodejson)），把記憶體讓出來。那個人再打開頁面時重啟，對話照舊。下面任一項成立時不結束：

- 這個帳號開著的頁面、終端機或連著的電腦
- 工作中的生物、還在跑的 job、等待中的訊息或壓縮
- Gems（休息中的也算），或受邀管理 KT 的外部 agent
- 進行中、等待中或受阻的 Drive
- 觸發器，例如計時器（只有頻道的不算），或套件給的輸入，例如聊天軟體
- 開著的瀏覽器、連著的 MCP 伺服器，或套件啟動的工作
- 沒存成檔案的對話
- 用 `keeps_awake()` 說自己還要跑的外掛

伺服器和這個 process 各寫一個 log，都在 `~/.kohakuterrarium/logs/`；process 的 exit code 寫在伺服器那個。對話的**除錯**頁把兩個按時間合在一起，也能只看一個。舊 log [30 天後刪除](../reference/configuration.md#記錄檔-logsjson)。

## 疑難排解

- **`kt web` 說找不到 `web_dist`。** 照上面建置網頁，或用 `kt web --dev` 並另外跑 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 說上一個伺服器沒收尾就結束了。** 它當掉、被強制結束，或電腦重開機過。再跑一次 `kt serve start` 就好，舊檔案會清掉。
- **`kt serve status` 說無法確定伺服器是否在跑。** 記下的 PID 有程式在用，但分不出是不是 KT。照印出的說明做：是 KT 就手動結束，不是就刪 `~/.kohakuterrarium/run/web.json`。
- **連接埠 8001 被占用。** `kt web` 和 `kt serve` 用下一個空的並印網址。自己選就用 `--port`。
- **`kt web` 沒打開瀏覽器。** 它只印網址，自己開。
- **網頁說瀏覽器版本太舊。** 需要 Chrome 或 Edge 97、Firefox 104、Safari 16.4（iPhone 和 iPad 是 iOS 16.4）以上。網頁還打得開時會有「還是試試看」，但有些地方不能用。
- **從另一台電腦連不上。** 預設只有本機能用。先設[登入](authentication.md)，再用 `--host 0.0.0.0` 重啟。啟動時列出其他裝置可用的位址；沒設登入會警告：連得到的人都能在這台電腦上跑指令。
- **`kt app` 沒開視窗。** 缺 `pywebview` 時終端機寫安裝指令；其他原因寫在 `~/.kohakuterrarium/app.log`。也可以先用 `kt web`，它不需要視窗。

## 延伸閱讀

- [前端版面](frontend-layout.md)：每個頁面有什麼，以及可以在聊天旁打開的內容。
- [HTTP API 參考](../reference/http.md)：REST 和 WebSocket 的所有位址。
- [命令列參考](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的選項。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：接下來的計畫。

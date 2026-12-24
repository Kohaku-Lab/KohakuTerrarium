---
title: Serving
summary: `kt serve` 提供 HTTP API + WebSocket + Web dashboard，另外還有 `kt app` 提供原生桌面版。
tags:
  - guides
  - serving
  - http
---

# Serving

給想執行 KohakuTerrarium Web UI、桌面 app，或長時間常駐 daemon 的讀者。

共有三個指令：`kt web`（前景 Web 伺服器）、`kt app`（透過 pywebview 開桌面視窗）、`kt serve`（分離式 daemon）。它們共用同一個 FastAPI 後端與 Vue 前端；差別在生命週期與傳輸方式。

概念先讀：[agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)，serving 這層本質上只是核心 runtime 的另一個 consumer。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列 |
|---|---|---|
| 啟動、停止、查看伺服器 | | `kt serve start`、`stop`、`restart`、`status` |
| 選擇位址與連接埠 | | `kt serve start` 與 `kt web` 的 `--host`、`--port` |
| 看紀錄 | 工作階段的 **除錯** 頁 | `kt serve logs` |
| 登入時自動啟動 | 設定 → **啟動** → **登入時啟動**，用手機也可以 | `kt serve at-login on` |
| 開機時自動啟動 (Linux) | | `kt service install` |
| 從其他裝置使用 | 設定 → **在外面使用** | `kt serve tunnel` |
| [讓生物在伺服器裡執行，而不是自己的程序](#讓生物在自己的程序裡執行) | 設定 → **生物執行** → **生物在哪裡執行** | `kt config node set process same` |
| 有自己的程序時：重新啟動生物，頁面不受影響 | 設定 → **生物執行** → **重新啟動生物** | |

## 我該用哪一個？

| Surface | Lifecycle | 使用時機 |
|---|---|---|
| `kt web` | 前景執行；Ctrl+C 即結束 | 你想在本機瀏覽器打開 `http://127.0.0.1:8001`。 |
| `kt app` | 自己的視窗；關閉就結束，除非裡面住著 [Gems](gems.md) | 想把 KT 當成應用程式，而不是瀏覽器分頁。 |
| `kt serve` | 分離式 daemon；關掉終端機後仍存活 | 長時間運作的 agent、SSH 工作、遠端主機、持久化流程。 |

三者都使用相同的 API 與前端。請依生命週期需求選擇。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 預設 host 是 `127.0.0.1`，port 是 `8001`（被佔用時用下一個空著的）。
- `--dev` 不需要先 build 前端；HMR 請另外執行 `npm run dev --prefix src/kohakuterrarium-frontend`。[從其他裝置使用](use-from-outside.md)時，看到的是最後一次 build 的頁面，所以開放之前先 build 一次。
- 會一直跑到你按 Ctrl+C。

從原始碼執行時，要先 build 好網頁，`kt web` 才能啟動：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

若是從 PyPI 安裝，通常已經內含 build 好的資產。

## `kt app`

```bash
kt app
kt app --port 8002
```

它會打開桌面視窗，帶著自己的伺服器，終端機可以繼續使用。視窗由 `pywebview` 畫出；用 pip 或原始碼安裝時，它在 `desktop` 這個 extra 裡：`pip install "kohakuterrarium[desktop]"`。

關閉視窗後，伺服器也會一起停止。裡面住著 Gems 時，KT 會在沒有視窗的情況下繼續執行，見[桌面應用程式](desktop-app.md#kt-app-與-gems)。

## `kt serve`

```bash
kt serve start                  # 分離式 daemon
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # 是否在執行、位址、行程編號
kt serve logs --follow          # 持續 tail daemon log
kt serve logs --lines 200
kt serve stop                   # 有序結束，30 秒後強制結束
kt serve stop --timeout 60       # 給它更多時間
kt serve restart                # 先 stop，再用同樣的選項 start
kt serve at-login on            # 登入時自動啟動；預設關閉
```

`stop` 與 `restart` 會讓伺服器儲存工作階段，並結束它們正在執行的東西。有生物在工作時，指令會寫出它們的名字。超過 `--timeout` 秒，伺服器不管在做什麼都會被結束。原本在執行的工作階段會在下次啟動時回來，回合進行到一半的生物會繼續做完。

狀態檔（設定了 `KT_CONFIG_DIR` 時位於該目錄下；`--home-dir` 只移動伺服器的資料，不移動這些檔案）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # 程序識別、url、host、port、started_at、git commit、version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

如果這些檔案是已經結束的 server 留下的 (例如當機或重新開機之後)，`kt serve status` 會說上一個伺服器沒有收尾就結束了。`kt serve start`、`stop` 與 `restart` 會清理它們。

這時系統可能已經把舊的 process id 分配給別的程式。`kt serve` 會比對程序的建立時間，不會結束不是自己 server 的程式。無法判斷時，`status` 會回報 `unknown`，`stop`、`start` 與 `restart` 則不動那個程序，只印出它的 id 與手動結束它的指令。

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

前端 HMR 會打到 daemon API，而 daemon 又能在終端機關閉後繼續存活；兩者就能同時兼得。

## 什麼時候適合用 daemon

- SSH session 常常斷線：用 `kt serve start` 跑著，再透過 `ssh -L 8001:localhost:8001` 重連。
- 遠端機器上，你不想一直保留一個開著的終端機。
- 長期監控型 agent，不該因為終端機消失就被殺掉。
- 多個使用者要連同一個實例（請先開啟登入，見[身份驗證](authentication.md)，再綁 `--host 0.0.0.0`）。

## API 本身

三種 surface 暴露的都是同一個 FastAPI app：

- REST endpoints：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket endpoints：用於串流聊天、觀察頻道、tail log

完整端點列表請看：[參考 / HTTP API](../reference/http.md)。

## 伺服器停止回應時

伺服器裡的所有工作階段共用一個事件迴圈，所以一段不讓出控制權的程式碼會卡住所有工作階段。伺服器行程（`kt web`、`kt serve`、`kt app`、lab worker）會監看自己的事件迴圈。迴圈超過 500 毫秒沒有回應時，會向該行程在 `~/.kohakuterrarium/logs/` 裡自己的記錄檔和伺服器的 stderr（`kt serve logs`）寫一筆警告：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：迴圈卡在哪裡，最後一項是正在執行的程式碼。
- `busy_threads`：其他正在執行的執行緒。它們大量使用 CPU 時會拖慢迴圈。
- `gc_pause_ms`：停頓期間最長的一次垃圾回收。
- `stalls_not_logged`：上一筆記錄之後沒有記錄的停頓次數。

持續的停頓每 10 秒再記錄一次，`Event loop responds again` 給出總時長。`Event loop did not respond for a while` 表示監看執行緒也被停住了：垃圾回收、一直佔用直譯器鎖的 C 程式碼呼叫，或者機器曾經休眠。此時造成停頓的程式碼可能已經執行完了。

記錄只包含檔名、行號、函式名稱、執行緒名稱和時長，不包含訊息、參數或金鑰。回報伺服器卡死的問題時，請附上這些記錄。

`KT_LOOP_STALL_MS` 設定門檻（`0` 表示關閉），`KT_LOOP_STALL_LOG_SECONDS` 設定兩筆記錄之間的最短間隔。監看約使用一個 CPU 核心的 0.2%。

## 讓生物在自己的程序裡執行

伺服器只負責頁面，每個帳號的生物在旁邊的一個程序裡執行；設定 [`node.process: same`](../reference/configuration.md#節點程序-nodejson) 則全部放在伺服器裡：

- **它很忙。** 生物卡住程序超過 3 秒時顯示為忙碌。列表顯示最後知道的內容，訊息在那一步做完後才讀。
- **它結束了。** KT 會重新啟動它並開啟它的工作階段。被中斷的回合會標出來，只有按下**繼續**（或傳送訊息）才會接著做。排在它後面的訊息會送出。還在啟動的工作階段會帶著啟動時的設定回來；如果啟動還沒進行到生物那一步，就什麼都不留下。
- **同一個工作階段在工作、啟動或開啟時它連續結束三次。** 那個工作階段保持關閉，直到你開啟它，還在排隊的訊息那時標示為**未傳送**；其他的會回來。
- **十分鐘內結束三次，而找不到這樣的工作階段。** 它會停下來，KT 在 10 分鐘後再啟動它，之後隔一小時，接著每小時一次，直到它能執行滿十分鐘。頁面會寫出下次再試的時間；按**重新啟動**就立刻再試。已保存的工作階段仍在列表裡，伺服器的紀錄檔會寫出程序每次結束時在做什麼，例如正在帶回哪個工作階段或哪個 Gems。
- **你重新啟動它**：設定 → 生物執行 → 重新啟動生物。頁面不受影響，正在工作的生物會自己接著做，和伺服器重新啟動之後一樣。

有[帳號](authentication.md)時，帳號的程序 15 分鐘沒有人需要就會結束（[`idle_minutes`](../reference/configuration.md#節點程序-nodejson)），把記憶體讓出來。帳號的下一個頁面或請求會再啟動它，工作階段和之前一樣。只要裡面有事在進行，或有什麼可能自己醒來，它就不會結束：

- 這個帳號開啟的頁面、終端機或已連線的機器
- 正在工作的生物、還在執行的工作、等待中的訊息或上下文壓縮
- Gems（休息中的也算），或受邀的 KT 外部 agent
- 進行中、等待中或受阻的 Drive
- 觸發器，例如計時器（只有頻道不算），或套件提供的輸入，例如聊天軟體
- 開啟的瀏覽器、已連線的 MCP 伺服器，或套件啟動的工作
- 沒有保存的工作階段
- 用 `keeps_awake()` 表示需要的外掛

伺服器和這個程序各寫一個記錄檔，位於 `~/.kohakuterrarium/logs/`；程序結束時的結束碼在伺服器的那個裡。日誌檢視（工作階段的除錯頁）依時間一起顯示兩者，也可以只看其中一個。舊的記錄檔[在 30 天後刪除](../reference/configuration.md#記錄檔-logsjson)。

## 疑難排解

- **`kt web` 說找不到 `web_dist`。** 請先做上面的 build，或用 `kt web --dev` 並另外執行 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 說上一個伺服器沒有收尾就結束了。** 它來不及清理 (當機、`kill -9`、重新開機)。再跑一次 `kt serve start`，它會刪除舊檔案。
- **`kt serve status` 說無法確定伺服器是否在執行。** 記錄的 process id 正在使用中，但 `kt serve` 無法判斷那是不是它的 server。照印出的訊息處理：是 server 就手動結束它，不是就刪除 `~/.kohakuterrarium/run/web.json`。
- **port 8001 被佔用。** `kt web` 與 `kt serve` 會用下一個空著的 port，並印出網址。要自己選就用 `--port`。
- **`kt web` 沒有自動開瀏覽器。** 它只會印出 URL，請自己打開。
- **從另一台主機連不到 daemon。** 你綁的是 `127.0.0.1`。請先設定登入（見[身份驗證](authentication.md)），再用 `--host 0.0.0.0` 重啟。啟動訊息會列出其他裝置可用的位址；未設定登入時會警告：能連到伺服器的任何人都能在這台電腦上執行命令。
- **`kt app` 沒有打開視窗。** `~/.kohakuterrarium/app.log` 寫著原因。缺少 `pywebview` 時執行 `pip install "kohakuterrarium[desktop]"`，或改用 `kt web`。

## 延伸閱讀

- [前端版面](frontend-layout.md)：工作階段的各個頁面，以及可以在聊天旁邊打開的內容。
- [參考 / HTTP API](../reference/http.md)：REST + WebSocket 端點。
- [參考 / CLI](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的旗標。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：規劃中的 daemon 驅動工作流程。

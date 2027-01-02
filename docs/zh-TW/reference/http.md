---
title: HTTP API
summary: kt serve 的 REST 和 WebSocket，以及請求和回應長什麼樣子。
tags:
  - reference
  - http
  - api
---

# HTTP 與 WebSocket API

套件內建 FastAPI server (`kt web`、`kt serve`、`python -m kohakuterrarium.api.main`) 怎麼從程式使用：對話、回答的內容與聊天協定。所有 route 的清單在[另一頁](http-routes.md)。這個 API 是 Vue SPA 的後端，任何想從 process 外控制 agent 與生態瓶的 client 都可以用它。

對話怎麼儲存，見[對話持久化](../concepts/impl-notes/session-persistence.md)。怎麼用，見[從 Python 使用](../guides/programmatic-usage.md)和[認識介面](../guides/interface.md)。

## Server 設定

- 預設 host：不管怎麼啟動都是 `127.0.0.1`。`--host 0.0.0.0` 開放給所有網路介面，沒有設定登入時啟動會警告。
- 預設 port：`8001` (`kt web` 底下被佔用會自動遞增)。
- 覆寫：`python -m kohakuterrarium.api.main --host 0.0.0.0 --port 8080 [--reload]`。
- `KT_SESSION_DIR` 覆寫預設對話目錄。
- CORS header 允許任何來源、方法和 header。伺服器沒有登入保護時，別的網站的網頁發來的請求一樣會被拒絕，除非那個網頁[被放行](../guides/authentication.md#其他網站的網頁)。
- 預設不需要登入：能連到這個 server 的人都可以在它的電腦上執行指令。請看 [登入與 token](../guides/authentication.md)。
- schema 裡的版本就是 KT 的版本。沒有 `/v1/` URL prefix。
- FastAPI auto-docs：`/docs` (Swagger UI)、`/redoc` (ReDoc)。

當 `create_app(static_dir=Path)` 收到有效的 SPA build 目錄時：

- `/assets/*`：網頁的檔案，名稱裡有雜湊值。
- `/{path}`：SPA fallback，對任何未比對的路徑送 `index.html`。
- `/api/*` 與 WebSocket route 優先。

## Response 慣例

- 狀態碼：`200` 成功、`400` 輸入錯誤、`404` 資源不存在、`409` 衝突、`500` server error。複製對話、建立生物或模組時是 `201`，關閉工作區時是 `204`。
- `404` 帶有標頭 `X-KT-Unknown-Route: <版本>` 時，表示這個版本的 KT 沒有這條 route；沒有這個標頭的 `404` 說的是要找的東西不存在。
- Studio 的 route 在最後開啟的工作區裡工作（`POST /api/studio/workspace/open`），每個帳號一個。標頭 `X-KT-Folder`（百分號編碼的路徑）只為該次請求指定另一個，因此多個視窗可以各用各的工作區。
- Payload 除非另註明，都是 JSON。
- 錯誤 body 是 `{"detail": "<message>"}`。Studio 層拋出型別化的 `kohakuterrarium.errors` 例外；`api/app.py` 裡的單一 adapter 負責對應 (`NotFoundError` → 404、`ConflictError` → 409、`InvalidRequestError`/`ValueError` → 400、其他 `KTError` → 500)。
- 該做事的電腦沒有回應時，body 是 `{"code", "detail", "machine"}`，沒有人知道事情做了沒有：`machine_lost` (`502`，它離線了)、`machine_slow` (`504`，太久沒有回應，可能還會完成)。`machine_starting` (`503`) 表示什麼都還沒做。啟動時的 code 是 `start_cut_off` 與 `start_slow`，生物加入對話時是 `add_cut_off` 與 `add_slow`。`machine` 為 `_host` 時，是這台電腦上執行生物的 process；KT 會自己重新啟動它。它一再結束而停下時，返回 `503` 和 `{"code": "node_stopped", "detail", "time"}`，`time` 是下次再試的時間。
- 啟動、恢復、結束與匯入對話可能需要一段時間。這些 route 接受 `wait=false`：回答會是 `202` 和一個 `operation` id，之後用同一個請求加上 `operation=<id>` 讀取進度，完成時讀到結果。不寫時，請求會等到完成。
- 設定了管理 token 時，修改設定、套件、電腦或這份安裝的 route 需要 `X-Admin-Token` 標頭；見[登入與 token](../guides/authentication.md)。

---

## 一次對話，一步一步來

不需要 client 程式庫。以下是一次完整對話用到的 route；其他全部列在 [HTTP route](http-routes.md)。

```bash
KT=http://127.0.0.1:8001
post() { curl -s -X POST "$KT$1" -H 'Content-Type: application/json' -d "$2"; }

# 可以啟動什麼：每隻生物的名稱、路徑與說明
curl -s $KT/api/catalog/creatures-scan

# 在一個資料夾裡啟動一隻；回答裡有 session_id
post /api/sessions/active/creature \
  '{"config_path": "@kt-biome/creatures/general", "pwd": "/home/me/project"}'

# 提問並等待回答：{"response": "..."}
post /api/sessions/$SESSION/creatures/general/chat '{"message": "What is in this folder?"}'

# 讀取發生過的事，包含工具呼叫
curl -s "$KT/api/sessions/$SESSION/creatures/general/history?limit=50"

# 停止它；它仍然保存著
curl -s -X DELETE $KT/api/sessions/active/$SESSION

# 之後：打開的對話與它們的 saved_name，然後接著做其中一個
curl -s $KT/api/sessions/open
post /api/sessions/$SAVED_NAME/resume '{}'
```

- 想在回答寫出來的同時看到它，或回答問題與核准，請用[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat)，不要用 `chat`。
- 有登入時，用 `Authorization: Bearer <token>` 送出主機 token；帳號有自己的 token。見[登入與 token](../guides/authentication.md)。

第二隻生物加入對話，再用一個頻道連接兩者：

```bash
post /api/sessions/active/$SESSION/creatures \
  '{"name": "reviewer", "config_path": "@kt-biome/creatures/researcher"}'
post /api/sessions/topology/$SESSION/channels '{"name": "review"}'
post /api/sessions/topology/$SESSION/creatures/general/wire \
  '{"channel": "review", "direction": "send"}'
post /api/sessions/topology/$SESSION/creatures/reviewer/wire \
  '{"channel": "review", "direction": "listen"}'
post /api/sessions/topology/$SESSION/channels/review/send '{"content": "Look at the last change."}'
```

---

## 執行中的對話

一段對話就是一張關係圖：一隻生物，或整個生態瓶，從設定或配方啟動。`{creature_id}` 可以寫生物的 id 或名稱。

### 啟動、列出與結束

| 方法 + 路徑 | 用途 |
|---|---|
| `POST /api/sessions/active/creature` | 啟動一隻生物。內容：[`SessionStart`](#sessionstart)。返回對話，並帶 `status: "running"`。負責啟動的電腦沒有回應時，code 為 `start_cut_off` 或 `start_slow`（見 [Response 慣例](#response-慣例)）：如果啟動了，電腦回來或做完後它就會出現在清單裡。 |
| `POST /api/sessions/active/terrarium` | 啟動一份配方，內容相同。 |
| `GET /api/sessions/active` | 所有執行中的對話：`[{"session_id", "name", "running", "creatures", "node_id", "machines", "last_known", "parts_away"}]`，其中 `creatures` 是數量，`machines` 是對話所在的所有電腦。回答得慢、沒有回答或離線的電腦不會讓其他人等：它的對話以最後已知的狀態列出，`last_known` 寫出那台電腦，離線的電腦也寫在 `parts_away` 裡。標頭 `X-KT-Unanswered-Nodes` 寫出沒有回答的電腦。 |
| `GET /api/sessions/active/{session_id}` | 一段對話，用它的 id，或其中一隻生物的 id。 |
| `DELETE /api/sessions/active/{session_id}` | 停止對話。它仍然保存著，可以恢復。 |
| `POST /api/sessions/active/{session_id}/end` | 結束對話：停止它，並從打開的對話中移除。 |
| `POST /api/sessions/open/{conversation_id}/end` | 同上，用於可能沒有在執行的對話；不會為此恢復它。 |
| `GET /api/sessions/active/{session_id}/creatures` | 對話在所有電腦上的生物。電腦離線的生物帶有 `away_since`（從 epoch 起的秒數，不知道時為 0）和 `held`：電腦回來後會對它做什麼（`stop`、`kill`、`pause` 或空）。對話沒能在自己的電腦上恢復的生物帶有 `return_failed`：`{error, again_at, path}`，`again_at` 是從 epoch 起的秒數，不會自動再試時為 `null`。圖以及 `GET /api/sessions` 的各列和 `parts` 也有它。 |
| `POST /api/sessions/active/{session_id}/creatures` | 加入一隻生物。內容：[`CreatureAdd`](#creatureadd)。沒有回應時與啟動相同，code 為 `add_cut_off` 或 `add_slow`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | 重新命名生物：`{name}`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/look` | 替生物換形象：`{look}`，KT 內建形象的 id，或 `GET /api/looks` 裡的一個。沒有這個形象時回 400，並列出有哪些。 |
| `POST /api/sessions/active/{session_id}/recipes` | 把一份配方加到執行中的對話：`{config_path}`。 |
| `GET /api/sessions/restore-state` | 伺服器重新啟動後恢復了哪些對話，哪些沒有成功。`rows` 中帶有 `failed`（原因；`said` 是頁面各語言的說法）的沒能恢復，`title` 是對話的名字；屬於其他電腦的還有 `node_id`、生物的 `names` 和 `again_at`。 |
| `POST /api/sessions/restore-state/retry`、`POST /api/sessions/restore-state/dismiss` | 再試一次其中一個，或不再列出它：`{path}`。 |

對話的內容是 `{"session_id", "name", "生物", "頻道", "created_at", "config_path", "pwd", "pwd_exists", "has_root", "home_node"}`。`home_node` 是跑它的電腦，`_host` 表示伺服器自己。

### 生物在哪裡工作

[生物的工具](../guides/work-elsewhere.md)工作的地點。開了帳號時，每個帳號有自己的清單。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET /api/places` | `{places, callers, image}`：存過的地點、自己連過來的電腦，以及新容器用的映像檔。 |
| `POST /api/places`, `DELETE /api/places/{name}` | 儲存地點：`{name, text, for_accounts?, made_here?}`；網址參數 `was` 是要改的那一筆。從清單拿掉；加 `clean=true` 會先清掉 KT 在那邊留下的東西。 |
| `POST /api/places/check` | 地點有沒有回應：送 `{text}`，得到 `{ok: true, about, ms}`，或帶 `code` 的 `{ok: false, reason}`。這台電腦第一次連的伺服器，`reason.key` 是它的指紋。 |
| `POST /api/places/know-host` | 接受那個指紋：送 `{text, key}`，回應和 `check` 一樣。如果伺服器這時顯示的金鑰不同，或和以前的不同，就會拒絕。 |
| `GET \| POST /api/places/containers` | 這台電腦的容器；用 `{image?}` 做一個新的，是一件背景工作。 |
| `POST /api/places/calls`, `GET /api/places/calls/{code}`, `DELETE /api/places/callers/{name}` | 給要自己連過來的電腦貼上的那一行（`{name?, address?}`，`address` 是那台電腦連得到的 KT 網址）；它用過了沒有；中斷這樣的電腦。 |
| `GET /api/places/package-tools` | 某個 config（`config_path`）裡，要打開 `package_tools_here` 才能在別處用的工具。 |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/place` | 讓執行中的生物去某個地點工作：`{works_at, folder?, package_tools_here?}`；`works_at` 留空就回到這裡。`POST …/place/again` 重新連線。 |

### 頻道與接線

`{topology}` 代表 `/api/sessions/topology/{session_id}`，`{wiring}` 代表 `/api/sessions/wiring/{session_id}/creatures/{creature_id}`。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET {topology}/channels` | 對話的頻道。`attention` 是為它設定的[訊息什麼時候讀](configuration.md#頻道訊息什麼時候讀)，沒有就是 `null`；`members` 用生物的 id。`attendance` 依時間列出誰加入和離開：`{creature_id, name, ts, joined}`。 |
| `POST {topology}/channels` | 加入一個。內容：[`ChannelAdd`](#channeladd)。 |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | 讀取一個；修改 `description`、`closed` 或 `attention`；移除。移除或切斷可能把對話分成兩個。 |
| `POST {topology}/channels/{channel}/rename` | 重新命名：`{name}`，團隊的每台電腦上都會改，離線的電腦回來後再改。名字已被其他頻道或生物使用時回傳 409 `name_taken`。 |
| `POST {topology}/channels/{channel}/send` | 送出訊息。內容：[`ChannelSend`](#channelsend)。返回 `{"message_id", "status": "sent"}`。`held_for` 是目前離線、回來後會收到的電腦，`not_delivered_to` 是沒有送達的。 |
| `POST {topology}/creatures/{creature_id}/wire` | 讓生物收聽頻道，或在頻道上發言。內容：[`WireChannel`](#wirechannel)。 |
| `DELETE {topology}/creatures/{creature_id}/wire` | 取消它，內容相同。頻道上的其他生物照舊；沒有其他東西把它留在對話裡的生物，會在自己的對話裡繼續。 |
| `POST {topology}/connect` | 連接兩隻生物：`{sender, receiver, channel?}`。來自兩個對話的生物會讓它們合成一個，名稱沿用接收方的對話；使用者取的名稱優先於 KT 自動取的。如果團隊裡有電腦暫時還收不到某個頻道，這裡的回應，以及接上頻道、合併對話的回應，都會在 `not_heard_yet` 列出那個頻道的名稱；KT 會自己繼續重試。 |
| `POST {topology}/disconnect` | 接收的一方不再聽到傳送的一方，內容相同。還有其他生物在收聽的頻道，傳送的一方會留著。 |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | 把兩個對話合成一個。查詢參數：`channel`，要使用的現有頻道；再給 `creature`（對話 b 的一隻生物）和 `direction`（`send` 或 `listen`），就只把這隻生物接到對話 a 的頻道上，而且只接這一個方向。不給 `creature` 時，兩個對話各取一隻生物相連。返回 `{"session_id", "merged"}`。 |
| `GET \| POST {wiring}/outputs` | 生物的[輸出接線](../guides/terrariums.md#輸出接線)，或新增一條：`{to, with_content?, prompt?, prompt_format?, allow_self_trigger?}`。 |
| `DELETE {wiring}/outputs/{edge_id}` | 移除一條接線。 |
| `GET {wiring}/sinks`、`DELETE {wiring}/sinks/{sink_id}` | 接在生物上的其他輸出。列表永遠是空的。 |

### 和生物說話

在下面幾張表裡，`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat) 會串流，這些 route 不會。

| 方法 + 路徑 | 用途 |
|---|---|
| `POST {creature}/chat` | 送出訊息並等待完整的回答。內容：[`AgentChat`](#agentchat)。返回 `{"response"}`。 |
| `POST /api/sessions/{session_id}/task` | 交付一件任務給使用者會對話的那隻生物，等它和它的團隊做完。逐行回傳 JSON：`news`、`ping`，最後是帶有 `answer` 與 `status` 的 `done`。生物所在的電腦離線時（`news`：`away`、`back`），回答會等它回來。關閉連線就收回任務。 |
| `POST {creature}/input` | 交出訊息，不等回答：`{content, event_id, branch_view?, answers?}`。`answers` 是在這則訊息之前給的回答，也就是 `ui_reply` 與 `widget_msg` 訊框，會先於訊息生效。生物的電腦離線時，回答裡會有 `waiting`。 |
| `POST {creature}/input/answers` | 只交出對問題的回答，不帶訊息，生物的電腦離線時也可以：`{answers}`，訊框與上面相同。`waiting` 列出正在等電腦的回答：`{event_id, action_id, values, machine, ...}`。 |
| `GET {creature}/input`、`GET /api/sessions/{session_id}/input` | 正在等電腦回來的內容，一隻生物的或整個對話的：`inputs` 是訊息，`answers` 是對問題的回答。 |
| `DELETE {creature}/input/{event_id}` | 收回一則。已經送出時 `withdrawn` 是 false。 |
| `DELETE {creature}/input/answers/{event_id}` | 收回正在等待的、對問題 `event_id` 的回答。 |
| `POST {creature}/command` | 執行 [slash 指令](builtins.md#使用者命令)。內容：[`SlashCommand`](#slashcommand)。 |
| `GET {creature}/command-inventory` | 這隻生物有的指令與 skill，描述也有其他語言（`description_i18n`）。 |
| `POST {creature}/interrupt` | 停止目前這一輪，生物仍在。寫上 `{"send_now": true}` 表示這一輪讓給使用者的訊息，模型會知道哪些請求被中斷；把 `true` 換成一則排隊訊息的 `event_id`，只送出那一則，其他繼續排隊。返回 `{"status": "interrupted"}`。 |
| `POST {creature}/start`、`POST {creature}/stop` | 啟動或停止生物本身。 |

### 重新回答、修改、退回

#### `POST {creature}/regenerate`

用目前的模型與設定重新回答，成為新的分支。新的回答從舊回答的起點開始：問題、中途加入這一輪的訊息，以及這一輪較早的回答都會保留。`turn_index` 或 `target` 可以指定較早的一輪；它之後的各輪不在新的分支裡。這一輪結束時返回 `{"status": "completed", "turn_index", "branch_id", "parent_branch_path", "execution_error", "request_id"}`。

#### `POST {creature}/messages/{msg_idx}/edit`

修改使用者的一則訊息並重新回答，成為新的分支。內容：[`MessageEdit`](#messageedit)。

- `on_busy: "reject"`（預設）在一輪、壓縮、排隊的輸入或背景作業進行中時返回 409。`on_busy: "clear"`（網頁介面使用）會停止正在執行的一輪、進行中的壓縮，以及被取代的各輪的作業，然後在排隊的輸入之前回答。較早各輪的作業會繼續。
- 這段期間到達的輸入會在之後的一輪執行。
- 被拒絕的修改返回 409，內容是 `detail: {"code", "message"}`。
- 回答和 `regenerate` 相同，以上規則也適用於它。`capabilities` 寫著 `history_edit: false` 的生物（例如外部 harness）兩者都不能用。`become_two: false` 表示它不能[分化成兩隻](../guides/become-two.md)。

#### `POST {creature}/messages/{msg_idx}/rewind`

在一則訊息處截斷對話，不重新回答。返回 `{"status": "rewound"}`。

### 讀取發生過的事

| 方法 + 路徑 | 用途 |
|---|---|
| `GET {creature}/history` | 歷史的一頁。`{creature_id}` 可以是 `ch:<channel>`。查詢參數：`limit`、`before`、`after`、`stream`、`history_id`、`since_event_id`；`shared_paths=true` 讓每條分支路徑只送一次。紀錄檔無法寫入時 `saving` 為 false。一次要求整份記錄會被拒絕。 |
| `GET {creature}/calls/{job_id}` | 一次呼叫的全部內容：`{name, args, output, error, cut}`。工具省略了內容時，`cut` 是 `{left_out, path, here}`；`here` 為真時，用 `?at=0` 分段讀完整輸出的檔案，每段是 `{text, next, size}`。`inside`（呼叫的 id）指的是這個 job 的 sub-agent 裡的呼叫。存下來的對話用 `/api/sessions/{session_name}/calls/{job_id}?agent=`。 |
| `GET {creature}/history/detail` | 頁面裡只有預覽的值：`stream`、`ref`、`history_id`。 |
| `GET {creature}/events/{event_id}` | 一個事件的完整內容，例如工具的全部輸出。 |
| `GET {creature}/branches` | 每一輪的分支：`{"turns": [{"turn_index", "branches", "latest_branch"}]}`。 |
| `GET {creature}/subagents/conversation` | sub-agent 的對話，執行中的或已保存的：`job_id`，或 `name` 與 `run`。 |
| `POST {creature}/subagents/{name}/send` | 寫訊息給執行中的 sub-agent：`{content, job_id?}`。 |
| `GET {creature}/jobs` | 執行中的作業。 |
| `POST {creature}/tasks/{job_id}/stop` | 停止一個作業。 |
| `GET /api/sessions/{id}/left-running` | 指令結束後還在執行的程式，例如測試用的伺服器：`id`、`node`、`command`、`creature`、`since`，生物是否還在（`here`）、對話是否開著（`open`）。對話已關閉的會出現在每一份清單，先前的 KT 留下的也一樣。 |
| `POST /api/sessions/{id}/left-running/{left_id}/end?node=` | 停掉其中一個。 |
| `POST {creature}/promote/{job_id}` | 讓執行中的呼叫改到背景繼續。 |
| `POST {creature}/shell-lines` | 在生物的資料夾、它所在的電腦上執行使用者的一行 shell 指令：`{id, line}`，`id` 由你自己取，同一個 `id` 再來一次不會重跑。傳回 `machine` 與 `folder`。受限的帳號不能用，下面兩個也是。 |
| `GET {creature}/shell-lines/{id}?after=` | 從第 `after` 個字元起的輸出：`{start, text, cursor, running}`，結束時還有 `code`、`stopped` 或 `error`。會等幾秒，看有沒有新的內容。十分鐘沒有人來問的指令會被結束。 |
| `DELETE {creature}/shell-lines/{id}` | 結束它和它啟動的一切。 |

### 執行中生物的設定

| 方法 + 路徑 | 用途 |
|---|---|
| `POST {creature}/model` | 切換模型：`{model}`。 |
| `GET \| PUT {creature}/pictures` | [畫圖用的模型](#get-apisettingspictures)：`{model, last_pictures}`；`null` 表示照設定檔或「設定」，沒寫的不變。傳回 `{has}`；有這個工具的生物另有 `model`、`name`、`works`、`whose`（`here`、`creature`、`settings`、`nobody`）、`last_pictures`、`last_whose` 和 `references`。 |
| `GET \| PUT {creature}/working-dir` | 工作資料夾：`{path, with_unused}`。 `with_unused` 讓旁邊在同一資料夾、還沒開始工作的生物一起換。 |
| `GET {creature}/plugins`、`POST {creature}/plugins/{plugin_name}/toggle` | 外掛，以及打開或關閉其中一個：`{enabled}`。[模組](#執行中生物的模組)同時涵蓋外掛與工具。 |
| `GET \| PUT {creature}/native-tool-options` | 由供應商執行的工具的選項：`{tool, values}`。 |
| `GET {creature}/triggers` | 作用中的觸發器：`trigger_id`、`trigger_type`、`running`、`created_at`、`prompt`、`next_at`（秒）和 `time`：觸發的時間，寫法和設定檔相同；不看時鐘的是 `null`。 |
| `POST {creature}/triggers` | [定時提醒](../guides/creatures.md#定時提醒)：`{prompt, every_minutes \| hourly_at \| daily_at, days}` · `{prompt, what, which, between, days}`。回傳 `{id, when, at, prompt}`。 |
| `PUT \| DELETE {creature}/triggers/{trigger_id}` | 換掉其中一個的時間或內容（內容格式相同），或移除它。 |
| `GET {creature}/system-prompt` | 模型實際收到的系統提示詞：`{"text"}`。 |
| `GET {creature}/env` | 它的電腦的 `{"pwd", "env"}`，不含看起來像憑證的值。受限帳號不能使用。 |
| `GET \| PATCH {creature}/scratchpad` | [記憶](#get--put-apisessionssession_idcreaturescreature_idmemory)，格式是 `{key: value}`；`null` 刪除一個鍵。 |

---

## 首次設定

從畫面加入供應商。沒有帳號時，打開伺服器的人就能設定；有帳號時需要管理員身分或管理 token。`lang` 為 `en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。

| route | 作用 |
|---|---|
| `GET /api/setup` | 設定畫面要顯示的內容；模型已經能回答、第一次設定還有問題沒問完時 `fresh` 為真，開始頁還要問「你想怎麼開始？」時 `beginning` 為真，`logins` 列出 KT 正在讀取的其他應用程式的登入，`practice` 是練習資料夾，`lessons_over` 表示使用者已經上完課。無權設定的人只會得到 `{audience: "guest", reason, needed, texts}`，`reason` 為 `not_ready`、`admin_first`、`admin_token` 或 `sign_in`，不含任何主機資訊。不需登入就可以讀取。 |
| `POST /api/setup/detect` | 在主機上尋找登入、key 與模型伺服器，再回傳同樣的內容。 |
| `POST /api/setup/connect` | 檢查一個選擇，模型回答之後才儲存。內容：`{kind, provider?, key?, base_url?, model?, api?, same_computer?, signed_in?, way?}`。指定另一個應用程式的登入，就是允許 KT 讀取它。以 JSON 行串流：`attempt`、`ping`、`notice`、`check`、`sign_in`、`note`，最後是 `models`、`problem` 或 `done`。`problem` 的每個動作和 `models` 都用 `set` 帶著下一次請求的欄位：`signed_in` 沿用已有的登入，`way` 是 `browser`、`code` 或 `paste`。`problem` 的 `said` 是服務的回覆。`done` 的 `model` 是回答的模型；原本就有能用的預設模型或起始生物時，兩者都保持原樣，`stays` 為 true；`creature` 是新的起始生物。關閉連線後會繼續；新的嘗試會取代它。內容裡的 `after` 是前一次的 `attempt`，沿用它的 key。 |
| `GET /api/setup/connect`、`DELETE /api/setup/connect` | 從頭讀取現有嘗試的同樣內容；沒有時回傳 404。`DELETE` 停止它，或收起它的結果；帶 `?attempt=` 時只處理那一個。`GET /api/setup` 的 `attempt` 是 `{id, request}`（不含 key）或 null。 |
| `POST /api/setup/code` | 交出登入頁面顯示的代碼，或它最後停在的網址：`{attempt, code}`。 |
| `POST /api/setup/approvals` | 生物改東西之前是否先詢問：`{choice}` 為 `ask`、`free`，或 `later`（維持原樣）。`free` 對正在執行的生物也生效。 |
| `POST /api/setup/start` | 準備第一隻生物：`{choice}` 為 `ready` 或 `own`；不填就用設定時連接的那隻。回傳 `{creature, folder, message, waits}`；`waits` 是還在為它安裝的套件，沒有時是空字串。 |
| `GET /api/setup/installs`、`POST`、`DELETE /api/setup/installs/{name}` | KT 替使用者安裝、還沒連接好的東西，`GET /api/setup` 裡也有：`{installs}`，每個是 `{id, name, package, state, stage, done, total, hidden, signing_in, signs_in_here, command, text, fault, problem}`。`state` 是 `installing`、`waiting`、`failed`、`sign_in` 或 `ready`；`name` 是 `/api/programs` 裡的程式或 `kt-biome`。`POST` 安裝或繼續，`DELETE` 停止。不需要開著頁面，重新啟動後會繼續。旁邊的 `starter` 是 `kt-biome` 目前的推薦內容。 |
| `POST /api/setup/quiet` | 從開始頁拿掉一行：`{about}` 是 `begin`（你想怎麼開始）或某個安裝的 `id`。 |
| `GET /api/setup/offers` | `{offers}`：KT 推薦、這裡還沒裝、在這台主機上用得到，而且這位使用者沒有收起的套件，每個是 `{package, program, kind, state, title, detail, button, ...}`。`kind` 是 `starter` 或 `program`，`program` 這時是它在 `/api/programs` 的 id；`state` 是 `missing`，套件隨 KT 附上時是 `ready`。 |
| `POST /api/setup/offers/{package}` | 安裝其中一個：`{offer, problem}`，其中一個是 null。 |
| `DELETE /api/setup/offers/{package}` | 不再向這位使用者提起它。 |
| `GET /api/setup/tutorial` | 練習用的對話與目前這一課：`{available, session_id, creature_id, demo, lesson, after, texts}`。 |
| `POST /api/setup/tutorial` | 教學的一步：`{action, demo?, lesson?}`。`start` 開啟練習的對話，`act` 做這一課的動作，`done` 標記 `lesson` 完成，`next` 到下一課，`leave` 結束（之後開始下一段對話時，練習的對話會結束，那次回應裡的 `put_away` 是它的 id；重新啟動後也不會再回來，但留在歷史裡），`remove` 刪除練習資料夾。回傳同樣的內容；`act` 之後 `todo` 是 `{session_id, send, open, card}`：要送給生物的訊息，或要顯示的東西，`card` 為 `{title, lines}`。 |
| `POST /api/setup/answered` | 第一個問題已得到回答。 |
| `POST /api/setup/dismiss`、`POST /api/setup/reopen` | 停止或重新提供設定。 |
| `GET /api/programs` | 可以當生物的 Claude Code、Codex 和 Antigravity，每個是 `{id, name, detail, about, usable, asks_sign_in, installs, package, page, command, terms, button}`：在不在那台電腦上、有沒有登入。查詢參數：`lang`、`node`（一台已連接的電腦）。 |
| `POST /api/programs/{program}/prepare` | 缺少套件時安裝，檢查程式，並回傳啟動它的生物所需的 `{creature, models: [{id, name}], model}`；要使用者先做的事以 `{problem}` 回傳，和首次設定相同。`program` 是 `claude-code`、`codex` 或 `agy`。不會問任何模型。查詢參數：`lang`、`node`。 |
| `GET`、`POST`、`DELETE /api/programs/{program}/kept`、`POST .../kept/stop` | 在手機的 KT App 裡，用於 `claude-code` 和 `agy`：查看程式的進度；安裝、更新到最新版本或繼續；刪除；中斷下載。都回傳 `{kept: {version, newer, size, stage, done, total, begun, fault, expects: {download, size}}, signing_in}`。`stage` 是 `asking`、`fetching`、`unpacking`、`trying`、`waiting`（等網路，原因在 `fault`）或空字串。`GET /api/programs` 的每一列也有同樣的 `kept`，在電腦上是 `null`，這時這些 route 回傳 404。 |
| `DELETE /api/programs/{program}/sign-in` | 同樣在那裡：結束在終端機裡等待登入的程式，見 [`WS /ws/programs/{program}/sign-in`](#ws-wsprogramsprogramsign-in)。回傳相同。 |
| `POST /api/setup/withdraw` | 不再使用另一個程式的登入：`{source}`。 |
| `GET /api/lessons` | 使用者看過哪些頁面示範：`{new, way, seen}`。`new`：KT 第一次詢問時，他還沒有存下的對話。`way`：他想先要什麼，`creature`、`gem` 或空字串。`seen`：示範的 id。 |
| `POST /api/lessons/way` | 使用者想先要什麼：`{way}`。 |
| `POST /api/lessons/{lesson}` | 一個示範開始，並算作看過：`{by_itself}`。回傳 `{begins}`；想自己打開但已經看過時為 false。 |

## 開放了什麼

**設定 → 安全檢查** 的清單；啟用帳號時需要管理員角色或管理員 token。不會因為清單裡的任何一項而拒絕什麼。

| route | |
|---|---|
| `GET /api/audit` | `{findings, silent, coming}`。每一項是 `{id, level, values, items, fix, title, meaning, node}`：`level` 為 `others`（別人用得到）或 `owner`；`items` 指出是哪裡；隨 KohakuTerrarium 附上且沒有改過的套件帶有 `brought`；`node` 是已連線的電腦，主機本身為空。`silent` 列出沒有回應的電腦，`coming` 列出回答還在路上的電腦：再問一次就有。 |
| `POST /api/audit/ask` | `{node?}` 上的新對話，在生物改東西之前先詢問。 |
| `POST /api/audit/forget` | 對話對一個一律允許的工具再次詢問：`{node?, creature, tool}`。 |
| `PUT /api/auth/admin/registration` | 誰能建立帳號，存在 `config.toml`；需要管理員角色：`{mode}` 為 `open`、`invite_only` 或 `admin_only`。 |

## 對話

### `GET /api/sessions`

列出已存的對話。

Query 參數：

| 參數 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `limit` | int | `20` | 最多回傳幾個。 |
| `offset` | int | `0` | 跳過 N 個。 |
| `search` | str |（無）| 標題、摘要、路徑、生物和說過的話裡的字。 |
| `read` | bool | `false` | 搭配 `search`：花大約一秒，讀還沒有搜尋過的對話裡說過的話。 |
| `after`、`before` | str |（無）| ISO 時間：最後活動在 `after` 當時或之後、`before` 之前。 |
| `creature` | str |（無）| 只列有這個名字的生物的對話。 |
| `gems` | bool | `true` | `false` 會略過 Gems 自己住的對話。 |
| `refresh` | bool | `false` | 列出之前先讓索引和磁碟對齊（只處理指紋不同的部分）。同時進來的重新整理會併在一起：一波最多掃兩次，每個請求看得到它到達之前的變更。 |
| `hidden` | bool | `true` | `false` 會略過使用者隱藏、而且沒有在執行也沒有在提問的對話。 |
| `studio` | bool | `false` | `true` 也列出 Studio 養生物用的對話。 |
| `pinned_first` | bool | `false` | 釘選的對話排在前面，其中的順序照要求的排序。 |
| `project` | str | （無） | 只列這個專案 id 的對話（見 [專案](#專案-projects)）；`none` = 沒有工作資料夾的對話。 |

Response：

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": ["..."], "terrarium_name": "...",
      "status": "...", "created_at": "...", "last_active": "...",
      "preview": "...", "pwd": "...",
      "project": {"id": "p_1a2b3c4d5e6f", "name": "repo-x"}
    }
  ],
  "total": 123,
  "offset": 0,
  "limit": 20
}
```

Side effect：索引在第一次請求或 30 秒過後會重建。

每一列還帶 `"project": {"id", "name", "above"}`（該對話所屬的專案，見 [專案](#專案-projects)）或 `null`，以及 `"kept_by": {"kind": "gem", "id"}`（[Gems](../guides/gems.md) 住的對話，其他是 `null`）。Studio 養生物或團隊用的對話帶有 `"studio": {"creature", "folder", "part", "now", "team"}`：`part` 是 `trial`、`keeper` 或 `compared`，`now` 表示 Studio 正用它繼續，`team` 表示 `creature` 是團隊的名稱；其他列是 `null`。啟用多使用者驗證時，列表只讀取目前使用者自己的對話目錄。

有 `search` 時，回應帶有 `unread`：還有幾個對話說過的話沒有讀過；用 `read=true` 再問，直到它是 0。因為說過的話而找到的列帶有 `said`：`{"text", "agent", "turn"}`，也就是那個地方，否則是 `null`。

回應的 `hidden` 是符合、但被略過的對話有幾個：沒有 `studio=true` 時是 Studio 的，`hidden=false` 時再加上使用者隱藏的。專案、`stats` 和 `choices` 一律不算 Studio 的對話。

### `GET`、`PUT /api/sessions/marks`

目前使用者釘選與隱藏的對話，以名稱表示：`{"pinned": [str, ...], "hidden": [str, ...]}`。兩者都回傳它。

- `PUT` 的 Body：`{"names": [str, ...], "pinned": bool, "hidden": bool}`。只會改變有送出的欄位。分布在多台電腦上的對話，要給出所有部分的名稱。

### `GET /api/sessions/choices`

清單可以縮小到哪些範圍：`{"oldest": "<ISO 時間>" 或 null, "creatures": [{"name", "count"}]}`，出現在最多對話的生物排在前面。

### `POST /api/sessions/import`

存下別人給你的對話。Body 就是檔案本身：紀錄檔，或 `GET .../file?whole=true` 做出的 zip。Query：`name`，檔案原本的名字。

- Response：`{"name"}`，新對話。
- 狀態碼：`200`、`400`（檔案不是對話）。

### `GET /api/sessions/{session_name}/file`

以單一檔案取得對話，執行中也可以；損壞的檔案照原樣提供。加上 `whole=true` 時以標題命名，圖片和其他檔案會一起放進 zip。

### `POST /api/sessions/{session_name}/fork`

把對話到某一處為止的內容複製成新對話。

- Body：`at_turn`，搭配 `agent`（預設是主要生物）和 `branch`（那一輪有多個版本時選哪一個）；或 `at_event_id`。可另加 `name` 和 `mutate`（`{"kind", "args"}`）。
- Response：`{"session_id", "fork_point", "path", "name", "on_node", "missing", "machines_missing"}`；用 `name` 打開新對話，在 `on_node` 這台電腦上（空的就是這台）。
- 跨好幾台電腦的團隊會整個複製：每一部分留在自己的電腦上，都到同一時刻為止。`at_event_id` 指的是所問對話裡的事件。回答說的是那段對話的副本。
- 新對話裡是那一處當時的團隊：之後才加入的不在，之後才離開的在；頻道、接線、名稱和建立者也都是當時的。
- `missing` 是當時在團隊裡、或可能在，卻沒能放進新對話的生物，因為原本的對話來自較舊的 KT，對它們知道得不夠。`machines_missing` 是團隊的檔案已經不在的電腦。新對話裡也會寫明。
- 狀態碼：`201`、`400`（沒有這個位置）、`404`、`409`（有工作正跨過那一處，或另一台電腦最後寫的還沒送到這裡）。

### `GET /api/sessions/open`

對話欄：正在執行的執行期，加上仍標記為開啟的已存對話。回傳 JSON 陣列；每列有 `id`、`conversation_id`、`runtime_id`、`saved_name`、`config_name`、`type`、`status`、`is_live`、`pwd`、`node_id`、`creatures`、`last_active` 與 `project`（`{"id", "name", "above"}` 或 `null`，規則與 `GET /api/sessions` 相同），還有 `kept_by`：Gems 自己住的對話是 `{"kind": "gem", "id"}`，其他是 `null`；`GET /api/sessions` 的列也有。`also_in` 是團隊在其他電腦上的生物所在的其他專案的 id：這樣的專案不會再算一次、也不會再列一次這段對話。那裡的列還有 `studio`：Studio 養生物或團隊用的對話是 `{"creature", "folder", "part", "now", "team"}`，`part` 是 `trial`、`keeper` 或 `compared`，`now` 表示 Studio 正在用它繼續，`team` 表示 `creature` 是團隊的名稱；其他是 `null`。清單用 `title`、`summary`、`preview`（最先說的話）裡第一個有內容的稱呼對話，與 `GET /api/sessions` 相同，都沒有就用 `config_name`。執行中的列另有 `turn`（`state`、`started_at`、`ended_at`、`creature`，以及正在執行的工具或 sub-agent 名稱 `job`，沒有時為 `null`；狀態不明時整個為 `null`）、`waiting`（正在等使用者回答的生物名稱）與 `asks`（各自的問題：`creature`、`id`、`tool` 與 `subagent`（不是工具核准時為空），以及 `text`，即呼叫或問題的第一行，最多 200 個字元；呼叫有檔案、生物或頻道的名稱時，寫在 `args`，每項 `{name, value}`）。所列是該生物最早的一個未答問題，`count` 是它未答問題的總數。生物所在的電腦離線時，它的問題以 `away_at` 寫明那台電腦；回答會在這裡等到電腦回來。Studio 的列（`kept_by.kind` 是 `studio`）另有 `called`，即在那裡說話的生物要顯示的名字：`{"keeper": "tea-friend"}`。比較中的列還有 `generation`，即在那裡說話的是哪一代：`{"id", "at", "by", "why", "now"}`。執行中的團隊有一部分所在的電腦離線時，`parts_away` 列出這些電腦；`turn` 只說其餘部分的狀態。`last_known` 列出有連線但現在沒有回應的電腦，它們那一部分顯示的是先前的樣子。

加上 `?since=<mark>` 時，回答是 `{"mark", "whole", "rows", "gone"}`：帶有該 `mark` 的那次回答之後有變化的列，以及已經不在的每一列的 `id`。`mark` 為空或無法辨識時是完整清單（`whole` 為真）。`?told=true` 供剛從 `/ws/changes` 得知變化的一方使用：清單可以和那則通知一樣新。

### `GET /api/sidebar`

網頁側欄顯示的內容，一次回答：`{"open", "projects", "recent"}`，分別與 `GET /api/sessions/open?since=`、`GET /api/projects` 以及 `GET /api/sessions?gems=false` 最新的 `?recent=`（12）列相同。`projects` 無法讀取時是 `null`。

### `DELETE /api/sessions/{session_name}`

刪掉一段對話。接受 stem 或完整檔名。它會連同圖片、影片與其他檔案移到「最近刪除」，在設定的天數內可以用 `aside` 裡的 id [復原](#get-apisessionsdeleted)。天數是 0 時立刻刪掉，`aside` 是空的；其他檔案只有加上 `?artifacts=true` 才一起刪，另一個存下的對話可能還要顯示時會保留。永久刪除時，每台執行過該對話的電腦上的副本也會刪除，其檔案遵循同一規則：立即刪除，或在該電腦回來後刪除。正在它的電腦上重新打開、還沒開好的對話也一樣能刪：會先停止打開，再刪除。併入它的對話會一起刪除，`joined` 是它們的名稱。

Response：`{"status": "deleted", "name", "files", "artifacts", "node", "node_waits", "joined", "aside", "frees"}`。`frees` 是硬碟剩不到 1 GB 時，永久刪除能空出的位元組數，其他時候是 0。`?for_good=true` 不管設定幾天都立刻刪掉。`artifacts` 是 `none`（沒有這類檔案）、`kept` 或 `deleted`；`node` 是有副本的電腦名稱，多台以逗號分隔（沒有則為空）；`node_waits` 為真時，只列出尚未刪除副本的電腦。

### `POST /api/sessions/delete`

一次刪除多個對話：`{"names": [...], "artifacts": false}`。每一個都按 `DELETE /api/sessions/{session_name}?team=true` 的方式刪除；其中一個刪不掉，不影響其他的。幾個對話都顯示的圖片，不會為了同時被刪除的對話而保留。

Response：`{"deleted": [名稱], "joined": [名稱], "failed": [{"name", "error"}], "artifacts", "desks_left", "node", "node_waits", "aside", "frees"}`，`aside` 是 id 的清單。Body 也可以帶 `for_good`。`POST /api/sessions/deletion`（`{"names": [...]}`）回答刪除前的確認：把 `GET /api/sessions/{session_name}/deletion` 的內容加總，其中 `files` 與 `bytes` 只計算會被刪除的檔案，`shown_elsewhere` 表示還有其他檔案會保留。

### `GET /api/sessions/{session_name}/deletion`

刪除對話會涉及什麼，用於刪除前的確認：`files` 與 `bytes`（圖片、影片與其他檔案）、`shown_elsewhere`（另一個存下的對話可能還要顯示它們，因此會保留）、`pearls`、`joined`（併入它、會一起刪除的對話的標題）、`node`（有副本的電腦）、`node_away`（為真時 `node` 只列出離線的電腦）、`days`（之後幾天內可以復原）與 `frees`（同 `DELETE` 的回答）。

### `GET /api/sessions/deleted`

還能復原的已刪除對話，最近刪的在前：`{"items", "total", "bytes", "days"}`。`?limit=`（100，最多 10000）與 `?offset=` 選頁，`total` 與 `bytes` 計算全部。每一項有 `id`、`name`、`title`、`joined`（一起在裡面的、併入它的對話數）、`bytes`、`deleted_at` 與 `until`（1970 年起的秒數）。`days` 是刪掉的對話保留幾天。

### `POST /api/sessions/deleted/restore`

復原 `{"ids": [...]}` 所列各項：`{"restored": [{"id", "name", "was", "title"}], "failed": [{"id", "title", "error"}]}`。`name` 是對話現在的名稱；原來的名稱（`was`）已有別的對話在用時會不同，舊連結這時打開的是那一段。一項都不在時回 `404`。

### `POST /api/sessions/deleted/delete`

永久刪除 `{"ids": [...]}` 所列各項，`{"ids": null}` 是全部。回傳新的清單；還在使用中而沒刪掉的，標題列在 `failed` 裡。

### `PUT /api/sessions/deleted/days`

`{"days": n}`，0 到 3650：刪掉的對話保留幾天，已經在裡面的也照算。0 表示立刻刪掉。只有管理員能改；回傳新的清單。

### `GET /api/sessions/left-files`

對話留在磁碟上、已不屬於任何已儲存對話的檔案：`{"items", "files", "bytes"}`，最大的排在最前。每一項有 `id`、`kind`、`name`、`title`（對話的名稱，沒有時是摘要或說的第一句話；已刪除的則是空的）、`creature`、`files`、`bytes`、`last_changed`、`maybe_shown` 與 `samples`（最多四張圖片，形式為 `{"session", "artifact"}`）。`kind` 是 `deleted_session`；如果對話已在新檔案裡繼續，而最初的紀錄檔已經不在，剩下的舊副本則是 `before_upgrade`。`maybe_shown` 為真時，另一個存下的對話可能還會顯示其中一些。

### `POST /api/sessions/left-files/delete`

刪除 `{"ids": [...]}` 所列各項的檔案。回傳新的清單，沒能刪除的 id 在 `kept` 裡。

### `GET /api/sessions/old-files`

已在旁邊的新檔案裡繼續的對話（`s.kohakutr` 旁邊有 `s.kohakutr-v4`）留下的舊檔案：`{"items", "bytes"}`，最大的排在最前。每一項有 `id`、`name`、`title` 與 `creature`（同上）、`bytes` 與 `last_active`（對話的）。KT 2.x 要靠舊檔案才能開啟對話，新檔案損壞時 KT 也用它修復。舊檔案後來又被寫入過的對話不會列出。

### `POST /api/sessions/old-files/delete`

刪除 `{"ids": [...]}` 所列各項的舊檔案，對話本身保留。刪除前會先把每個新檔案完整讀過一遍。回傳新的清單與 `kept`：`{"id", "name", "reason"}`，`reason` 是 `in_use`（使用中）、`changed`（舊版 KT 寫入過舊檔案）或 `damaged`（新檔案已損壞）。

### `GET /api/sessions/bud-copies`

伺服器所在的電腦上，[分化出來的生物](../guides/become-two.md)工作用的 Git 專案副本：`{"items", "count", "bytes"}`，最大的排在最前。`count` 與 `bytes` 是全部副本的，`items` 只列沒有被開著的對話使用的。每一項有 `id`、`path`、`name`、`project`、`branch`、`bytes`、`made`（1970 年起的秒數）、`session`（有存下的對話在用）與 `title`（清單怎麼稱呼那段對話）。

### `POST /api/sessions/bud-copies/delete`

刪除 `{"ids": [...]}` 所列的副本和它們的分支。回傳新的清單，`kept` 是留下的 id：裡面有改動還沒合併，或有程式正在使用。

### `GET /api/app/old-copies`

這台電腦上 KT 自己可以不要的東西：`{"items", "bytes"}`。每項有 `id`、`kind`、`version`、`path` 與 `bytes`。`kind` 是 `kept`（更新之後留著、可以回去的 KT）、`release`（由 apt 或 dnf 安裝之前的 KT）或 `libraries`（套件為另一個 Python 裝的函式庫，`version` 是那個 Python 的版本）。僅限管理員。

### `POST /api/app/old-copies/delete`

刪除 `{"ids": [...]}` 所列各項。回傳新的清單，`kept` 是仍有程式在使用而留下的 id。

### `POST /api/sessions/{session_name}/resume`

恢復一個已存的對話，以及團隊中電腦已連線的其他成員。

- Body：`on_node` 是你選擇的電腦。省略時，團隊成員在自己的電腦上恢復，其他對話在主機上恢復。
- Response：`{"instance_id", "type": "agent"|"terrarium", "session_name"}`。`absent` 列出團隊中電腦離線的生物，格式與對話中的生物相同，並帶有 `away_since`；電腦回來後它們會加入。
- 狀態碼：`200`、`400` (前綴有歧義)、`404`、`500`。

### `GET /api/sessions/{session_name}/history`

對話的基本資料，以及可以打開哪些對話和頻道。

- Response：`{"session_name", "meta", "summary", "preview", "targets"}`，targets 包含 agent 名稱、`"root"`、`"ch:<channel>"`。`summary` 是對話的摘要，`preview` 是沒有名字也沒有摘要的對話裡第一句說的話。

### `GET /api/sessions/{session_name}/history/{target}`

唯讀的已存歷程。`target` 要 URL-encode，接受 `"root"`、生物名稱、或 `"ch:<channel_name>"`。

- Query：`shared_paths=true` 時每條分支路徑只傳送一次，放在 `history_page.branch_paths`；每一項是 `[kept, added]`，即前一項的前 `kept` 對再接上 `added`，事件用 `parent_branch_path_ref` 指出自己的路徑。
- Response：`{"session_name", "target", "meta", "messages", "events"}`。

### `GET /api/sessions/{session_name}/search`

在已存對話上跑 FTS5 / semantic / hybrid 搜尋。

Query 參數：

| 參數 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `q` | str | 必填 | Query。 |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | 搜尋模式。 |
| `k` | int | `10` | 最多回幾筆。 |
| `agent` | str |（無）| 依 agent 過濾。 |
| `type` | str，可重複 |（無）| 只要這些類型的事件：`user`、`text`、`tool_call`、`tool_result`、`trigger`、`channel`、`subagent`。其他值回傳 `400`。 |
| `tool` | str |（無）| 只要這個工具的呼叫與結果。 |

Response：`{"session_name", "query", "mode", "k", "count", "results", "warning"?}`；`warning` 說明為什麼只用關鍵字搜尋。每筆 result：`{content, round, block, agent, block_type, score, ts, tool_name, channel}`。

Side effect：未建索引的事件會索引起來 (冪等)；agent 執行中會用 live embedder，否則從 config 載入。

### `WS /ws/sessions/{session_name}/search/build`

建立對話的搜尋索引並傳送進度。Query 參數：`embedder`、`model`、`dimensions`、`force`。一段對話同時只能有一次建立。每個 frame 是 `{"phase", "percent", "blocks_indexed", "blocks_total", "agent", "job_id"}`，最後一個是 `{"status": "ok"|"failed"|"cancelled", "error", "stats", "job_id"}`。連線關閉後建立仍會繼續。

### `GET /api/jobs/{job_id}`

長時間工作（例如建立索引）的狀態：`{"job_id", "operation", "state", "version", "progress", "started_at", "finished_at", "error", "result"}`。`state` 為 `running`、`done`、`failed` 或 `cancelled`；`done` 時才有 `result`。加上 `wait`（秒，最多 20）時，要等到工作比版本 `seen` 更新才回傳。結束的工作可讀取十分鐘；未知的編號回傳 `404`。

### `DELETE /api/jobs/{job_id}`

停止執行中的工作，回傳它最後的狀態。

### `GET /api/sessions/{session_name}/artifacts/{filepath}`

傳回存在對話旁邊 `<session>.artifacts/` 目錄裡的檔案，例如 `image_gen` 產生的圖片。加上 `small=true` 時，靜態圖片會轉正，並以每邊最多 720 px 的 WebP 傳回（在手機上執行的 KT 傳回 JPEG 或 PNG）；本來就小或無法縮小的照原樣傳回。

- `filepath` 相對於那個目錄（例如 `generated_images/cat.png`）。
- 絕對路徑與 `..` 會以 `400` 拒絕。
- 沒有檔案或沒有這個目錄時返回 `404`。
- MIME 類型由檔名推測；`Range` 的用法與 `GET /api/files/raw` 相同。
- 另一台電腦上的對話，還沒複製過來的檔案會從那裡讀取。

### 執行中生物的模組

模組是執行中生物可在執行時設定的部分：外掛、供應商原生工具（`native_tool`）或一般工具（`tool`）。`{creature_id}` 接受生物 id、其顯示名稱，或該生物在對話恢復之前用過的 id。

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/modules`

回傳 `{"modules": [...]}`。每個已註冊的工具都會列出，包括沒有執行時選項的工具。項目格式：

```json
{
  "type": "tool",
  "name": "lab_query",
  "description": "...",
  "schema": {},
  "options": {},
  "enabled": true,
  "origin": {"kind": "mcp", "name": "sandbox-lab", "label": "mcp:sandbox-lab"},
  "configured_options": {}
}
```

- `tool` 與 `native_tool` 項目帶有 `origin`。`kind` 為 `builtin`、`package`、`custom`、`plugin`、`mcp`、`runtime` 之一；`label` 是顯示用格式（`builtin`、`package:kt-biome`、`plugin:ui.apps` 等）。
- 外掛、工具與原生工具的 `enabled` 都是布林值。
- 外掛項目另外帶有 `priority` 與 `configured_enabled`。

#### `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle`

打開或關閉模組：`{"enabled": true}` 或 `{"enabled": false}` 是它應有的狀態，沒有請求內容時則翻轉。外掛的回應為 `{"name", "enabled"}`。對 `tool` / `native_tool`，會為此生物關閉或開啟該工具（對模型隱藏、呼叫時拒絕、隨對話儲存），並回傳 `{"name": "lab_query", "enabled": false, "warning": ""}`；關閉框架工具（`info`、`skill`、`send_channel`、`group_send`）時 `warning` 不為空。找不到該類型與名稱的模組時回傳 404（供應商原生工具必須使用 `native_tool`）。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

讀取 `{"type", "name", "schema", "options"}`，或套用 `{"values": {...}}`。沒有執行時選項的工具，其 `schema` 為空。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

生物記憶裡的筆記，新的在前：`{"notes": [{"name", "text", "where", "by", "at", "change_id", "secret", "after_web", "earlier"}]}`。`by` 是 `creature`、`user`，或舊對話留下的 `earlier`；團隊與保留的筆記還可能是 `creature:<name>`，保留的檔案被手動編輯過則是 `outside`；`secret` 是 `masked`（金鑰已被遮住）或 `maybe`（文字裡可能有密碼），`after_web` 表示寫下它之前讀過網路內容。`where` 是 `session`、`team` 或 `kept`。筆記之外，`kept` 說明誰共用保留的筆記、放在哪個資料夾：`{"kind": "project" | "creature" | "folder", "name", "path", "unread", "former"}`，不能保留時為 `null`。`unread` 是讀不了的檔名，`former`（`[{"name", "folder", "notes"}]`）是旁邊資料夾已經不在的專案（只在這個專案沒有保留的筆記時），`POST .../memory/take-over` 帶 `{"folder"}` 就接過它的筆記；`team` 為 true 表示圖裡有其他生物會看到團隊筆記。`earlier` 為 true 表示筆記以前寫過別的內容，`gone`（`[{"name", "where", "by", "at"}]`）是已刪除的筆記；`GET .../memory/earlier?name=&where=` 取得兩者以前的內容，新的在前：`{"texts": [...]}`。`PUT` 的回答裡，`stale`（`[{"words", "name", "where"}]`）是還寫著被換掉內容的其他筆記。

`PUT` 接受 `{"name", "text", "base", "where"}` 並回傳筆記；對話的筆記以 `"where": "team"` 或 `"kept"` 儲存就會移過去；這兩種筆記以 `"where": "session"` 儲存、`base` 帶自己的 `change_id`，就會移進這段對話；`text: null` 刪除該筆記。帶上 `base`（你編輯的那一版的 `change_id`，新筆記用 `""`）時，若筆記在那之後改過就不動它，並放在 `conflict` 回傳；不帶則一律儲存。不能用的名字回 400。`GET` / `PATCH .../scratchpad` 仍以 `{key: value}` 的形式可用。

#### 由誰建立，以及生成上限

生物帶有 `parent_creature_id` 與 `spawn`；頻道帶有 `creator` 與 `closed`。`spawn` 中，`limit` 是它最多能開多少隻活著的生物，`child_limit` 是它新開的幫手最多能開多少，`generation` 是它在這條線的第幾代（0：特權），`first` 與 `ratio` 是這條線的規則。`null` 表示不限。

| 方法 + 路徑 | 用途 |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | 移除一隻生物。它開出來的生物和頻道交給開它的那隻；加上 `?subtree=true` 會把它開出來的全部一起移除。回應中的 `waiting` 列出要等電腦回來才會移除的生物（`name`、`machine`），`copies` 列出因為分化出來的那隻留下成果而保留的專案副本（`name`、`folder`、`branch`）。 |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | 變更它的上限：body 為 `limit`（這隻生物；特權生物回 400）、`first` 與／或 `ratio`（整條線）。數量是從 0 起的整數或 `"unlimited"`，`ratio` 為 0 到 1，`"default"` 清除設定。回傳 `{"spawn"}`。 |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | 變更頻道：body 為 `description`、`closed` 與／或 `attention`。`attention` 只改寫到的欄位，成員也是；`null` 拿掉一個。回傳該頻道。 |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | 送出訊息：body 為 `content`、`sender`（預設 `"human"`）與 `reply_to`（所回覆訊息的 id）。帶上 `message_id`（訊息應有的 id）時，重複送出的訊息只算一次。回傳 `message_id`，以及還沒收到的電腦 `held_for` / `not_delivered_to`。 |
| `GET /api/sessions/rooms` | 每個執行中的對話與頻道：最新一則訊息 `last`、使用者還沒讀的數量 `new` 與從哪則開始 `first_new`，以及 `decisions` 的數量。`waits_for` 依訊息寫出離線的電腦，它們回來後才收到。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read` | 使用者讀到了 `message_id`；不給就是全部已讀。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read-now` | 讓生物現在就讀在頻道裡等著它們的訊息：body 為 `creatures`（它們的 id）；沒寫就是所有生物。回傳 `readers`，也就是有東西可讀的生物名字。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/stop` | 一次停下全部成員。它們在那之前互相說的話，會等到下一則不是隊友寫的訊息才讀。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/decisions` | 決定了事情的訊息，新的在前。對 `…/decisions/{message_id}` 用 `PUT` 加上標記，用 `DELETE` 取消。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/find?q=` | 內容或寫的人含有 `q` 每個詞的最新訊息，最多 `limit` 則。 |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | 頻道訊息的一頁；`around=<message_id>` 回傳含有該訊息的那一頁。回覆其他訊息的訊息帶有 `reply_to` 與 `quote`（`sender`、`sender_id` 與前 120 個字元）。已知是哪個模型寫的，就帶有 `model`（`provider/name[@options]`）。 |

### 一隻生物分化成兩隻

新的那隻有什麼，見[使用指南](../guides/become-two.md)。`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET {creature}/bud` | 分化之前要知道的事：`{"cannot", "name", "folder", "same_folder"}`。`cannot` 是空的，或說明為什麼不能：`outside`、`program`、`unsaved` 或 `older`。`name` 是它會得到的名字，`folder` 是這隻生物的資料夾。`same_folder` 是空的，或說明為什麼沒有專案的副本：`not_a_repository`、`no_git`、`no_commit`、`sandbox` 或 `limited`。 |
| `POST {creature}/bud` | 分化。欄位都可以省略：`name`；`turn` 與 `branch`（從哪個回答之後開始，不給就是到現在為止的一切）；`folder`（`own` 或 `same`，不給時能有副本就用副本）；`task`（對新的那隻說的話）；`word`（對原本那隻說的話）。回傳 `{"creature_id", "session_id", "name", "bud_of", "folder", "branch", "carried", "left"}`。`carried` 是還沒 commit 就帶過去的檔案數，`left` 是太大而沒帶的新檔案數。 |
| `POST {creature}/give-back` | 分化出來的那隻寫下原本那隻該知道的事，交給它，然後離開。立刻回傳原本那隻的 `{"creature_id", "name"}`，不等它做完。 |

從另一隻分化出來的生物，狀態裡有 `bud_of`：那隻的 `{"creature_id", "name"}`。那隻已經不在團隊裡時，`creature_id` 是空的。

### 執行中生物的 job

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output`

一個執行中或已結束的 job 寫出的內容：`{"job_id", "text", "start", "cursor", "live", "running", "state", "error", "duration"}`。不帶 `after` 時最多回傳最後 2,000 行；把上一次的 `cursor` 當作 `after` 就能接著讀。`start` 和 `cursor` 是位元組位置；`start` 大於 `after` 表示中間有內容被略過。輸出只在結束時才出現的 job（在 sandbox 中執行的指令、不是指令的工具），`live` 為 false。job 不存在時回傳 404。

---

### 珍珠：生物做出來的東西，帶版本

珍珠是生物用 `canvas` 做的網頁、文件、程式碼或圖片，它生成的圖片，或使用者留下的內容。每次改動都是一個版本，保存在對話裡。`{base}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}/pearls`。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`，舊版本在前。生物沒有對話時 `recorded` 為 `false`。Query `branch_view`：JSON 物件 `{"<turn>": <branch>}`；不給則用 生物目前選取的分支。 |
| `GET {base}/saved-as` | 這些珍珠在 `/api/pearls` 裡使用的 `session` 與 `creature`。團隊分布在多台電腦時，每台電腦各有自己的檔案。 |
| `GET {base}/{pearl_id}/versions/{version_id}` | 一個版本。網頁帶有 `html`、`data`、`allowed_hosts` 和 `state`，文件和程式碼帶有 `text`。 |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | 內容檔案。內容不會改變，可以快取。 |
| `POST {base}/{pearl_id}/versions/{version_id}/errors` | `{"errors": [{"message", "line"}]}`，使用者打開的頁面發生的腳本錯誤（`version_id` 可以是 `latest`；行號未知時 `line` 為 0）。生物在下一次請求時讀到。返回 `{"told"}`，較早的版本為 `false`。 |
| `GET /api/sessions/{session_id}/pearls` | 一次取得對話中所有生物的清單：`{"creatures": {"<creature_id>": <同 GET {base}>}}`。幾秒內讀不到的生物不會列出。 |
| `GET /api/pearls` | 所有已儲存對話裡每顆珍珠的最新版本，最近修改的在前：`{"pearls", "sessions", "projects", "total", "cut", "unread"}`。好幾個對話裡沒有改過的副本是同一行，`in_sessions` 列出全部；`in_text` 是 `search` 中只有珍珠內文才有的詞，這時 `excerpt` 從找到的地方開始；標題有這些詞的在前，完整的詞排在詞的一部分之前；`title_only` 只搜尋標題。頁面只算讀者看得到的文字。每份內文搜尋前 200,000 字；`cut` 是更長而沒有找到的珍珠數。`projects` 是有珍珠的專案。查詢參數：`search`、`kind`、`project`（id 或 `none`）、`limit`（預設 60，最多 1000）、`offset`，以及先尋找新紀錄檔的 `refresh`。`unread` 是這次來不及讀取的對話數；再請求一次就會接著讀。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 一顆珍珠，用 `GET /api/pearls` 中該列的 `session` 和 `creature` 指定，不論對話是否在執行，也不會啟動任何東西。`{"creature", "pearl", "state", "running", "machine", "away", "session"}`：`pearl` 帶有版本，格式同下方的 `GET {base}`；`state` 是網頁保存的狀態；`running` 是可用於執行中 route 的 `{session, creature}`，沒在執行時為 `null`；`away` 表示擁有對話的 `machine` 離線；`session` 是它的列。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}`、`…/content` | 一個版本與它的內容檔，同下方的 `GET {base}/{pearl_id}/versions/{version_id}`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions` | 加上使用者的版本：`{"based_on", "content", "title"}`。執行中的生物會自己加入；否則寫進存下的對話（在擁有它的電腦上），生物會在下一則訊息時知道。回傳該生物的清單。已有更新的版本時為 `409`，電腦離線時為 `503`，另一個程式正開著對話時為 `423`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}/restore` | 把那個版本加為最新版，回應相同。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/state` | 把 `{"state": {...}}` 併入網頁保存的狀態。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/messages` | 從網頁送出 `{"name", "data", "origin"}` 給它的生物；對話沒在執行時為 `400`。 |
| `DELETE /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 用同樣的名稱刪除，不論對話是否在執行；另一個程式正開著對話時為 `423`。回傳 `node` 與 `node_waits`：為真時，`node` 中的電腦離線或沒有回應，會在回來後從自己的副本裡刪除它。 |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | 把該版本追加為最新版本，回傳更新後的清單。已經是最新版本時回傳 `409`。 |
| `POST {base}/{pearl_id}/versions` | 追加使用者自己的版本。Body `{"based_on": "<version_id>", "content"?, "title"?}`，回傳更新後的清單。`based_on` 不是最新版本時回傳 `409`，不儲存任何內容。 |
| `POST {base}` | 新增珍珠。Body `{"kind", "title", "content"}`；圖片用 `{"kind": "image", "artifact"}`，`artifact` 是對話 artifacts 中圖片的路徑。回傳更新後的清單和新的 `pearl_id`。已有珍珠包含該圖片時回傳那個珍珠。 |
| `DELETE {base}/{pearl_id}` | 刪除珍珠和它的所有版本，回傳剩下的清單。每個清單裡的 `deleted` 把已刪除的 `pearl_id` 對應到它原有的 artifacts。聊天保留它的記錄，生物在下一次請求時得知。沒有這顆珍珠時回傳 `404`。 |

版本包含 `version_id`、`number`、`title`、`artifact`、`media_type`、`size`、`made_by`（`creature` 或 `user`）、`made_at` 和 `change`（`kind`：`made`、`edited`、`replaced`、`updated`、`data` 或 `restored`）。未知版本回傳 `404`。每有新版本，已連線的 client 會收到一個 `pearl_version` 訊框。

---

## 專案 (Projects)

專案是某個節點上的一個工作資料夾。對話屬於最深的那個專案：專案資料夾等於對話的 `pwd`，或是它在同一節點上的上層資料夾；沒有 `pwd` 的對話是 *未分類* (unassigned)。**發現的**專案來自對話歷史（每個不在已存專案裡、也不在別的對話資料夾裡的不同 `pwd`）。**已存的**專案是使用者新增或修改過的，存在設定目錄的 `projects.json`（啟用多使用者驗證時，每位使用者一份 `users/<id>/projects.json`）。專案 `id` 是穩定的：發現的專案被儲存後 id 不變。

專案物件 (`P`)：

```json
{
  "id": "p_1a2b3c4d5e6f", "path": "/home/me/repo-x", "node": null,
  "name": "repo-x", "pinned": false, "hidden": false, "saved": false,
  "exists": true, "session_count": 12, "running_count": 1,
  "last_active": "2026-11-20T10:00:00+00:00"
}
```

`mcp_servers` 是這個專案每段對話都有的 MCP 伺服器數量；一個都沒有時，就沒有這個欄位。專案在別台電腦上時也沒有。用 `/api/projects/{id}/mcp` 列出、加入、開關和移除。

`node` 為 `null` 表示本機，否則是 worker 節點 id。`name` 預設為資料夾最後一段。`exists` 表示資料夾在本機是否存在（遠端節點為 `null`）。`running_count` 計算執行中的對話；`session_count` / `last_active` 來自對話索引。

### `GET /api/projects`

- Query：`include_hidden`（bool，預設 `false`）。
- Response：`{"projects": [P, ...], "unassigned": {"session_count", "running_count", "last_active"}}`。順序：釘選在前；每一組裡先是沒有指定位置的專案（依 `last_active` 由新到舊，再依名稱），然後是其他專案，依儲存的順序。專案的 `above` 是能與同名專案區分的上層資料夾（或它的電腦），沒有同名專案時為空。

### `PUT /api/projects/order`

- Body：`{"order": [{"id", "path", "node"}, ...], "node": str|null, "pinned": bool, "include_hidden": bool}`：同一個節點、同一個釘選組裡顯示的所有專案。發現的專案需要 `path` 和 `node`，並會因此儲存下來。
- Response：同 `GET /api/projects`。清單不完整時 `400`，id 不存在時 `404`。

### `GET`、`PUT /api/projects/{id}/session-order`

專案裡已儲存對話的順序，以名稱表示：`{"order": [str, ...]}`。第一次 `GET` 會依對話產生，最近用過的在前。

### `PUT /api/sessions/{name}/project`

把對話移到一個專案；它的生物從此在那個資料夾工作。

- Body：`{"project_id": str}`。
- Response：`{"pwd", "project", "pwd_change_pending", "pwd_change_error"}`；要等一輪結束才移動時是 `202`。

### `POST /api/projects`

- Body：`{"path": str, "node": str|null, "name": str|null}`。
- Response：`P`（已存）。新增已儲存的資料夾會回傳該專案（給了 `name` 就改名，若被隱藏則重新顯示）。
- 本機資料夾不是已存在的絕對路徑目錄時回傳 `400`。

### `PATCH /api/projects/{id}`

- Body：`{"name": str|null, "pinned": bool, "hidden": bool}` 中任意欄位。只改傳入的欄位；`"name": null` 恢復預設名稱。修改發現的專案會將其儲存。
- Response：`P`。未知 id 回傳 `404`。

### `DELETE /api/projects/{id}`

忘記一個已存專案。不動它的對話；仍有對話的資料夾會以發現的專案重新出現。

- Response：`{"status": "forgotten", "id"}`。沒有該 id 的已存專案時回傳 `404`。

啟用多使用者驗證時，所有專案 route 都跟隨請求的使用者（不需要 admin token）。

---

## 節點 process

process 啟動期間，關於生物的請求會等待；process 停下時回傳 `503`。

### `GET /api/node`

生物在伺服器裡執行時為 `{"separate": false, "state": "ready"}`。否則 `state` 是 `starting`、`ready`、`busy`、`restarting` 或 `stopped`，並帶有 `since`（秒）、`crashes`、`exit_code`、`left_out`（沒有重新開啟的對話）和 `next_try`（KT 何時再啟動停下的 process，自 1970 年起的秒數，否則為 `null`）。`busy` 的 process 沒有回應的時間比 `KT_LOOP_END_SECONDS` 還多 10 秒時，`hangs` 為 true；頁面這時會提供重新啟動，被結束的輪次等使用者決定。兩種情況都有 `disk_full`：KT 的磁碟是否滿了、只能讀取。生物還在用套件更新前的程式時，另有 `old_code`：`packages` 是這些套件，`losses` 是重新啟動正在等的東西（每筆格式見下面的 `GET /api/node/losses`），`at_next_start` 是要等 KT 本身下次啟動的部分；`by_hand` 為 true 時（手機上的 app），只有 `POST /api/node/restart` 會重新啟動生物。`WS /ws/changes` 以 `node` 這一類通知變化。

### `POST /api/node/start`、`POST /api/node/restart`

立刻啟動停下的 process，或關閉它的對話並在新 process 裡開啟。兩者的回應與 `GET /api/node` 相同。生物在伺服器裡執行時，`start` 回傳 `409`，`restart` 則會重新開啟所有帳號的對話，需要管理員身分。

### `GET /api/node/losses`

現在重新啟動生物會讓哪些東西結束，每筆是 `{kind, creature, name, why}`；對話會自己回來。`kind` 可能是 `turn`、`command`、`terminal`、`line`（`!` 指令，內容在 `name`）、`browser`、`computer`、`mcp`、`plugin`、`unsaved`、`time`、`job`、`others` 或 `unknown`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

讓生物接著做被中斷的輪次（其輪次狀態帶有 `"cut_off": true`）。Response：`{"going": bool}`，沒有這樣的輪次時為 `false`。

`{"more": true}` 會超過結束這一輪的上限繼續做，例如外掛 `budget` 的 `cost_budget`；沒有這樣的上限時，回答與沒有可繼續的輪次時相同。

### `POST /api/sessions/{session_id}/go-on`

讓對話裡被 KT 某次重新啟動中斷的生物全部接著做。Body `{"id"}`：`GET /api/sessions/open` 裡 `cut_off` 其中一筆（`{id, creatures, at, crashed, unexpected}`，只有執行生物的 process 結束時 `crashed` 為 `true`，整個 KT 沒有收到通知就結束時 `unexpected` 為 `true`）的 id。Response：`{"going": [名稱]}`，已經沒有在等的時為空。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/outage`

結束生物對模型服務的等待。Body `{"stop": bool}`：`false`（預設）立刻再問一次，`true` 不再嘗試。Response：`{"waited": bool}`，沒有在等時為 `false`。等待期間，生物的 `turn` 帶有 `"outage": {"service", "at", "try", "of", "who"}`：下次嘗試的時間、第幾次、總共幾次（0：沒有上限），以及在等的 sub-agent，沒有則為空字串。`waits_since`（或 null）與 `waited_s` 說明輪次裡有多少時間不是在工作。聊天 socket 以 `service_outage` frame 送出同樣的內容，等待結束時為 `null`。

服務收到請求 20 秒還沒有開始回答，不算這種等待。聊天 socket 在清單有變時以 `service_silence` frame 送出 `"silence": [{"service", "waits_since", "how", "job"}]`，全部都有回答後為空清單；`session_info` 也帶有它。`how` 是 `silent`、`works`（服務有送來動靜）、`thinks`，或立刻送出的 `again`：服務沒有回答，正在再問一次，`try` 與 `of` 的意思同上；`job` 是提問的 sub-agent 的 job id，生物自己的請求則為空字串。

## 裝置事件

帳號裡的裝置向 KT 回報發生的事。在等這件事的都會被叫醒：任何電腦上執行中對話裡的生物，以及 Gems（`type: happening`、`wakes_on`）。

| 請求 | |
|---|---|
| `POST /api/happenings` | `{source, what, which, at}`：`source` 是裝置的名稱，`what` 是一個字（`charging`、`unplugged`、`tag`、`arrived`、`left`），`which` 指明是哪一個（例如貼紙名稱），`at` 是 1970 年起的秒數，不寫就是現在。回傳 `{status, woken}`：`status` 是 `taken`、`known`（前後一分鐘內已經有同一件；不會再叫醒誰，回答相同）或 `late`（超過十二小時）。`woken` 有 `name` 與 `place`（`session/<id>`、`gems/<id>`），頁面用 `/?open=<place>` 打開。出錯後可以放心再送一次。 |
| `GET /api/happenings` | `{happenings}`：最近 50 件，最新的在前，各有叫醒了誰（`woken`）。 |

---

## Gems

呼叫者帳號的 [Gems](../guides/gems.md)。開啟帳號時，未登入得到 401。

| Method + path | 用途 |
|---|---|
| `GET /api/gems` | 帳號的所有 Gems：狀態、下次醒來、未完成項目、新結果，以及 `ringing`（`id`、`at`、`text`）：已經到通知時間的未讀結果。 |
| `POST /api/gems` | 新增一個：`name`、`purpose`、`looks_after`、`creature`、`model`、`look`、`settings`。它立刻醒來。 |
| `GET /api/gems/options` | 節奏、可用的時間寫法與預設設定。 |
| `GET /api/gems/options/month?model=&gem=` | 每種節奏用 `model` 一個月大約用多少：`rhythms` 有 `tokens` 與 `usd`（用訂閱或不知道價格時為 null）。`measured`：照 `gem` 這隻 Gems 最近幾天實際用的算，否則是估計。 |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | 讀取（含所有設定）、修改給出的欄位，或移除。對話留著。 |
| `POST /api/gems/{gem_id}/open` | 載入它的對話；回傳可對話的 `session_id` 與 `creature_id`。 |
| `GET /api/gems/{gem_id}/used` | 最近七天的 `days`、`tokens` 與費用：它自己的對話和它開的對話。 |
| `POST /api/gems/{gem_id}/wake` | 立刻叫醒。 |
| `POST /api/gems/{gem_id}/rest` | 休息到隔天早上或 `until`；`end: true` 結束休息。 |
| `GET /api/gems/{gem_id}/diary` | 每次醒來的記錄，最新的在前。Query：`limit`、`before`。 |
| `GET \| POST /api/gems/{gem_id}/work` | 它的清單，或新增一項：`what`、`state`、`note`、`wake`。 |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | 修改或移除一項；空的 `wake` 取消它的時間。 |
| `GET /api/gems/{gem_id}/results` | 它告訴使用者的結果，最新的在前。 |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | 標記為已讀。 |
| `GET /api/gems/{gem_id}/chat` | 已安裝的聊天應用與設定步驟，以及這個 Gems 的機器人：狀態、問題、地點、誰會被聽到。擁有者把代碼傳給機器人之前有 `pair`（`{code, url}`）。 |
| `GET /api/gems/{gem_id}/chat/symbols` · `GET /api/gems/{gem_id}/chat/symbols/picture` | 它的聊天應用裡的表情與貼圖（`[{token, key}]`），以及其中一個（`key`）的原圖。 |
| `POST /api/gems/{gem_id}/chat/links` | 連接機器人：`app`、`token`、`language`。不行時是 400，並用一句話說明該按哪裡。 |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | 再問一次應用並重新連線；或移除機器人與它的 token。 |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | 修改 `kind`（`mine`、`group`）、`everybody`、`people`（`{id: 名字}`）、`collect_seconds`（`null`：`mine` 為 2，`group` 為 10）、`shows_typing`；或忘掉這個地點。 |
| `GET /api/looks` | 帳號替生物和 Gems 做的圖，`{looks, limits}`：`id`（用在 `look`）、`name`、`color`、`pictures`、`loops`、`version`，以及檔案的大小限制。 |
| `POST /api/looks/drafts` | 開始做一個。內容是放好圖的 zip 檔，或空的。每次回答都是整份草稿：`id`、`parts`（每張圖的 `file`、`fault`、`notes`）、`missing`、`unused`、`look`。`fault`（`code`、`text`）說明 zip 檔為什麼不能用。 |
| `PUT \| DELETE /api/looks/drafts/{draft}/{part}` | 把內容當成其中一張圖（`still`、`work`、`wait`、`idle`、`sleep`、`face`；`?name=` 是檔名），或把它拿掉。 |
| `POST /api/looks` | 留下草稿：`{draft, name}`。 |
| `GET /api/looks/{look}/{picture}.webp` | 一組圖或草稿裡的一張，由 KT 重新畫過。 |
| `DELETE /api/looks/{look}` | 刪除；`gems` 是每隻用過它的 Gems 換成的新圖。 |

---

## 共生者

在 KT 外面管理呼叫者帳號的整個 KT 的 agent，見[共生者](../guides/symbionts.md#整個-kt)。帳號和 laboratory host 的規則和 Gems 相同。

| 方法與路徑 | 用途 |
|---|---|
| `GET /api/symbionts` | `symbionts`：`id`、`name`、`here`、`waiting`、`last_seen`、`left`、`unread`、`open_work`，已離開的也在內；`invitations`：`guest_id`、`expires_at`。 |
| `POST /api/symbionts/invitations` | 一次性的 `code`，只在這個回應裡給，另有 `guest_id` 和 `expires_at`。 |
| `DELETE /api/symbionts/{id}` | 請它離開，或收回邀請；紀錄保留。 |
| `DELETE /api/symbionts/{id}/record` | 刪除已離開的那一位的紀錄。 |
| `GET /api/symbionts/{id}/timeline` | `entries`（新的在前）和 `more`。查詢參數：`limit`、`before`（一個 `seq`）。 |
| `GET /api/symbionts/{id}/work` | 它的清單。 |
| `POST /api/symbionts/{id}/messages` | 使用者寫給它的話：`text`。 |
| `POST /api/symbionts/{id}/read` | 使用者已看過到 `seq` 為止的內容。 |

---

## Drive 記錄

[Drive](../concepts/multi-agent/drive.md)的記錄。一個 *對話*就是一個生態瓶圖，所以 `{session_id}` 是操作所針對的 graph id。actor 從已認證的請求推導（單租戶呼叫者是 operator 主控台；L4 使用者以自身身份行動，`admin` 角色授予圖權限提升）——絕不從 body 取。列表列遮蔽 `spec`/`evidence`；detail 只回傳給被授權的呼叫者。這些 endpoint 只在目標生態瓶帶 Drive 執行期建構時才存在。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET /api/sessions/{session_id}/drives` | 列出遮蔽後的列。Query：`status`、`kind`、`owner`、`assignee`、`mine`(bool)、`include_terminal`(bool)。 |
| `POST /api/sessions/{session_id}/drives` | 建立一個預設由呼叫者擁有的 Drive。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | 完整 detail（未授權呼叫者得到遮蔽列）。 |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | 修改內容（title、spec、priority……），要附上目前的 revision。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | 指派/重新指派給一個圖成員（圖權限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | 取消指派（圖權限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | 轉移所有權邊界（經稽核）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | 暫停、繼續、等待、受阻或取消；`active` 也能重新開始已取消的。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | 帶證據提議一次終態轉換（complete/fail）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | 核准一個待定的終態提議。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | 追加一條進度觀測（僅追加）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | 投遞歷史（重試 / 復原 / 死信）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | 僅追加的進度觀測。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/wake` | 讓生物現在就繼續做它。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/audit` | 每一次變更，以及是誰做的。 |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | 重放一個死信投遞（產生新的投遞）。 |

Body 與語義：

- 每個變更 body 都攜帶 `expected_revision`（`progress` 例外，它僅追加）和可選的 `idempotency_key`。陳舊的 revision 是 `409`；用同一個冪等鍵配不同內容也是 `409`。
- detail／回應的格式是 service 的 `DriveView` 序列化（record + assignment
  + 推算出來的 `availability`/`durability` + 按 actor 限定的 `allowed_actions`）。`pending_proposal_id` 是正在等待審批的終態提案，沒有則為 null。`goes_on_at` 是最近幾個輪沒有進展的 Drive 何時繼續，沒有則為 null。`waits_for` 列出它的生物交出去、它正在等的工作，每項是 `{"kind", "name"}`，kind 為 `creature`、`subagent`、`tool`、`command`（沒有名稱）或 `machine`（現在問不到的電腦）；沒有在等時為空。`status_change` 是 `{"what", "by", "at"}`：什麼給了 Drive 目前的狀態（`resumed`、`restarted`、`paused`、`interrupted`、`cancelled`……）、actor 與時間；較早寫下的記錄沒有它，為 null。
- `propose` 在策略立即接受時回傳更新後的 detail，或在需要驗證器/另一個審批者定案時回傳 `{"proposal_id": ..., "target_status": ..., "pending": true}`——然後用那個 `proposal_id` 呼叫 `approve`。
- Drive 至少一次投遞並邏輯去重；沒有恰好一次保證，一個被恢復的嘗試可能浮現一個復原警告（見 [Drive](../concepts/multi-agent/drive.md)）。

### `GET /api/persistence/viewer/{session_name}/drives`

一個 **已保存**（非活）對話的唯讀持久 Drive 列，直接從對話的 Drive sidecar（`<name>.kohakutr.drives`）讀取而不恢復它。列是遮蔽的，且不攜帶 `allowed_actions`（檢視器是唯讀的）。紀錄檔不存在則 `404`。

### Drive endpoint 的狀態碼

除通用表外，Drive 錯誤透過 `api/app.py` 的 `DriveError` 轉接器映射：

| 狀態 | 何時 |
|---|---|
| `409` | revision 衝突 / 冪等衝突 |
| `403` | 權限拒絕（actor 無此能力） |
| `422` | 註冊項被停用 / 不相容 / 未找到，或無效轉換 |
| `404` | Drive / 對話未找到 |
| `400` | body 格式錯誤 |
| `429` | 背壓（超出每圖 / 每生物限制） |

錯誤 body 和其他 route 一樣是 `{"detail": "<message>"}`。

---

## 檔案

除 `browse` 外，這裡的每個 endpoint 都接受 query 參數 `node`：指已連線的哪一台電腦的檔案。不帶時是本伺服器的檔案。另一台電腦的上傳與下載會經由本伺服器串流傳輸。

生物工作地點的檔案改用 `place`：地點的文字，例如 `dev@vps.example`；這時 `node` 是連線出發的那台機器。

錯誤帶有 `{"code", "detail"}`：`outside`、`denied` → `403`；`missing`、`not_running` → `404`；`exists` → `409`；`remote`（那台電腦上的 KohakuTerrarium 版本太舊）→ `409`；`too_large` → `413`；`binary` → `415`；`no_space` → `507`；`invalid`、`directory`、`not_a_folder` → `400`；`failed` → `500`。對帳號未開放的路徑，有些會改為回傳[登入與 token](../guides/authentication.md)中說明的 `403`。

### `GET /api/files/tree`

巢狀檔案樹。

Query 參數：`root` (必填)、`depth` (預設 `3`，限制在 `1..10`)。

Response：遞迴物件 `{"name", "path", "type": "directory"|"file", "children": [...], "size"}`。

### `GET /api/files/find`

用名稱或路徑的一部分找資料夾下的檔案，最多 30 個，最相符的在前。不含隱藏檔和 git 忽略的檔案。檔名會保留半分鐘。

查詢參數：`root`（必填）、`query`。

回應：`{"children": [{"path", "name"}]}`；`name` 是 `root` 之下的路徑。

### `GET /api/files/browse`

檔案系統 UI 用的目錄瀏覽。啟用帳號時，呼叫者自己的工作資料夾排在 `roots` 的第一位。`node` 指定一台已連線的電腦，列出那台電腦的資料夾，而不是這台伺服器的。

Query 參數：`path` (選用)、`node` (選用)。

Response：`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`。

在 Windows 上，`roots` 是系統已指派的磁碟機代號。不帶 `path` 時會逐一檢查每個磁碟機，最多等一秒：沒有媒體的磁碟機不列出，還沒回應的磁碟機照樣列出。帶 `path` 時只讀取該目錄，`roots` 沿用先前的檢查結果。

### `GET /api/files/read`

讀一個文字檔。

- Query 參數：`path` (必填)、`session` 與 `creature` (選填，須一起提供)。
- Response：`{"path", "content", "size", "modified", "language"}`。

提供 `session` 與 `creature` 時，讀的是該生物所指的檔案：`path` 可以相對於其工作資料夾，也可以是該對話的 artifact URL；也可以在工作資料夾之外，只要呼叫者能讀那裡的檔案。工作資料夾以外的網路共用以 `outside` 拒絕，URL 以 `invalid` 拒絕，超過 2 MB 的文字以 `too_large` 拒絕。生物只在發出請求的使用者自己的 engine 中尋找，檔案在執行該生物的電腦上讀取。

### `GET /api/files/raw`

傳回檔案的原始位元組與 media type。Query 參數與錯誤同 `GET /api/files/read`，生物的檔案上限為 32 MB，帶 `download=true` 時沒有上限。回應帶有 `X-Content-Type-Options: nosniff`；HTML、SVG、XML 另帶沙盒化的 `Content-Security-Policy`，生物的 HTML 以 `text/plain` 傳回。

- `conversation` 與 `speaker` 指出顯示該檔案的對話和生物，檔案便在該對話所在的電腦上讀取；那台電腦離線時傳回 `503`，code 為 `away`。
- `Range` 與 `If-Range` 對本伺服器和其他電腦的檔案都有效：傳回 `206` 與所要的部分，檔案沒有該部分時傳回 `416`。對其他電腦的檔案一次要求多個範圍時，傳回整個檔案。檔案在傳送途中改變時，回應會中斷。

### `GET /api/files/space`

還能放下多大的檔案；`path` 可以尚不存在。

- Query 參數：`path` (必填)。
- Response：`{"free"}`，單位為位元組。

### `POST /api/files/write`

- Body：`FileWrite` (`path`、`content`)。
- Response：`{"success": true, "size"}`。
- Side effect：會自動建父層目錄。

### `POST /api/files/upload`

儲存請求本文，也就是一個檔案的位元組。檔案在傳輸完成後才會出現。

- Query 參數：`path` (必填)、`replace` (預設 `false`)。
- Response：`{"success": true, "size"}`。
- 帶 `session` 和 `creature` 時，檔案存進該生物的工作資料夾，在執行該生物的電腦上，大小不限：`path` 是檔名，`folder` 是目錄裡的資料夾 (預設 `attachments`，`.` 是工作資料夾本身)。不會蓋掉同名檔案，回應裡的 `path` 是那裡的完整路徑。`folder` 在工作資料夾之外時會被拒絕。
- 錯誤：`path` 已存在且沒有設定 `replace` → `409`。沒有大小限制；磁碟寫滿時回傳 `507`，不留下任何部分檔案。

### `POST /api/files/rename`

- Body：`FileRename` (`old_path`、`new_path`)。
- Response：`{"success": true}`。

### `POST /api/files/delete`

刪除一個檔案，或一個資料夾及其全部內容。

- Body：`FileDelete` (`path`)。
- Response：`{"success": true}`。

### `POST /api/files/mkdir`

遞迴 mkdir。

- Body：`FileMkdir` (`path`)。
- Response：`{"success": true}`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/changes`

列出生物工作資料夾中與最近一次提交不同的檔案，不論是否已暫存，也包含新檔案。在執行該生物的電腦上讀取；不會改動 repository，也不會執行 repository 設定裡指定的任何程式。

Query 參數：`root` (選用)：`repos` 中的另一個 repository。

```json
{
  "working_dir": "/work", "root": "/work",
  "base": {"commit": "1a2b…", "branch": "main"}, "reason": null,
  "files": [{"path": "src/a.py", "status": "modified", "kind": "file",
             "added": 3, "removed": 1, "binary": false}],
  "truncated": false,
  "repos": [{"root": "/work", "kind": "main", "branch": "main"}]
}
```

- `status`：`added`、`deleted`、`modified`、`renamed` (附 `old_path`) 或 `conflicted`。`kind`：`file`、`symlink` 或 `submodule`。
- 二進位檔與超過 5 MB 的檔案，`added` / `removed` 為 `null`。
- `mode_changed: true`：檔案模式有變。`readable: false`：檔名不是有效文字，無法用 `diff` 查詢。
- `repos` 也列出連結的 worktree、submodule 與巢狀 repository (`kind`：`main`、`worktree`、`submodule`、`nested`)。
- 沒有可比較的對象時，`base` 為 `null`，`reason` 為 `not_a_repository`、`no_git`、`no_working_dir`、`timeout`、`unsupported` 或 `failed`。
- 錯誤：`root` 在工作區之外 → `400`；未知生物 → `404`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/diff`

逐行列出單一檔案的改動。

Query 參數：`path` (必填，相對於 `root`)、`old_path` (重新命名前的名稱)、`root`、`context` (預設 `3`：改動前後保留的未改動行數)。

Response：`{"path", "root", "reason", "status", "kind", "added", "removed", "binary", "truncated", "hunks"}`。每個 hunk 為 `{"old_start", "old_lines", "new_start", "new_lines", "header", "lines"}`，每行為 `{"kind": "context"|"added"|"removed", "old", "new", "text"}`，其中 `old`、`new` 是行號。行上還可能有 `cr` (以 CRLF 結尾)、`no_newline` (檔案結尾沒有換行) 或 `cut` (超過 2000 個字元)。最多回傳 5000 行，`truncated` 表示有省略。沒有改動的檔案 `status` 為 `null`。`reason` 還可能是 `too_large`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/undo`

復原生物用檔案工具改過的行，或再做一次。生物執行中才能用，在它所在的電腦上進行；生物在下一次輸入時得知。

Body：`{"changes": [...], "again": false, "texts": {}}`。`changes` 是工具結果的 `change` 欄位，舊的在前；每個可帶 `only`，也就是要處理的位置編號 (新檔案是位置 `0`；要再做一次時，`made` 需要它的 `text`)。`texts` 是開著但未存檔的檔案內容，以路徑為鍵。

Response：`{"done": ["<change id>:<number>"], "refused": [{"key", "path", "reason"}], "texts": {path: text}}`。`texts` 是復原後的未存檔內容。`reason` 為 `changed` (那幾行已經不一樣)、`unclear` (同樣的行出現多次)、`unsaved`、`missing`、`exists`、`denied`、`elsewhere` (改動發生在另一台電腦，見 `at`) 或 `lost` (改動沒有保存)。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/undone`

Response：`{"undone": ["<change id>:<number>"]}`，目前已復原的位置。

---

## 設定

### API key

#### `GET /api/settings/keys`

回 `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`。

每一列還有 `keys`：依使用順序排列的 `[{"id", "name", "masked", "source", "used", "state"}]`。`source` 是 `stored` 或 `env`；`state` 是 null 或 `{"kind": "limited" | "spent" | "wrong", "left_s", "told"}`。`rotate` 表示金鑰被拒絕時 KT 會不會改用下一把。

#### `POST /api/settings/keys`

- Body：`ApiKeyRequest`（`provider`、`key`，可加 `name`）。沒有 `name` 時是第一把金鑰，取代原本那把；有的話，加在其他金鑰後面。
- Response：`{"status": "saved", "provider"}`，新加的金鑰還有 `id`。

#### `PATCH /api/settings/keys/{provider}`

- Body：`id` 加上新的 `key` 或 `name`、`order`（id 的清單，沒列到的排在後面）、`rotate`。
- Response：`{"status": "saved", "provider"}`。

#### `DELETE /api/settings/keys/{provider}`

`?id=` 刪除那一把；沒有的話刪除第一把，由下一把遞補。

Response：`{"status": "removed", "provider"}`。

### Codex

#### `POST /api/settings/codex-login`

在執行 server 的電腦上登入 Codex，完成後才回應；登入頁或代碼只會在那台電腦上顯示。Response：`{"status": "ok", "expires_at"}`。

#### `POST /api/settings/codex-login-stream`

登入 Codex，並告訴使用者該做什麼；每行一個 JSON 物件。

- Query：`way` = `code` (預設) 或 `browser`；`node` = 某個 worker，worker 一律使用代碼。`browser` 用於與 server 在同一台電腦上的頁面，因為登入頁會回到那裡的 1455 或 1457 埠；兩個都被占用時會改給代碼。
- 事件：`{"event": "browser_url", "url"}` 或 `{"event": "device_code", "verification_url", "user_code", "expires_in"}`，等待期間有 `{"event": "ping"}`，最後是 `{"event": "completed", "expires_at"}` 或 `{"event": "error", "message"}`。
- 同一時間只進行一次登入：新的登入會結束先前的，先前的會收到 `error` 事件。
- 關閉連線會結束登入；worker 例外，代碼會一直有效，直到過期或開始新的登入。

#### `GET /api/settings/codex-status`

回 `{"authenticated", "expired"?}`。

#### `GET /api/settings/codex-usage`

Codex 的用量和各項上限還剩多少。沒登入時 `status` 是 `not_logged_in`；要重新登入才能用時是 `auth_expired`。`401`：這次沒能更新登入。

#### `GET /api/usage/plan?provider=NAME`

一個供應商的訂閱還剩多少：`codex`、`grok-subscription`、`glm-coding`，或有 [`plan_windows`](../guides/packages.md#自訂-llm-後端llm_backends) 的套件供應商。`{"status", "captured_at", "windows": [{"name", "minutes", "used_percent", "resets_at", "measured_at"}], "reset_cards"?}`。`status` 是 `ok`；什麼都不知道時是 `no_data`；供應商沒回答時是 `unavailable`。`measured_at` 是帶來這個數字的回答的時間，剛問到的是 null。GLM Coding Plan（包括位址為 `https://api.z.ai/api/anthropic` 的自建供應商）另有 `reset_cards`：`[{"id", "kind", "expires_at"}]`，最先到期的排在前面。`kind` 為 `five_hour` 的卡補滿 5 小時額度，`week` 的卡兩種額度都補滿。

#### `POST /api/usage/plan/reset-card`

用掉 `reset_cards` 中的一張，無法復原。KT 不會自己用卡。

- 請求內容：`{"provider", "card"}`，`card` 是卡的 `id`。`?node` 同上。
- 回應：`{"outcome", "message"?}`。`outcome` 是 `used`；卡已經不在時是 `gone`；服務拒絕時是 `refused`，並帶有它的 `message`；連不上服務、卡還在時是 `unavailable`；服務沒說結果時是 `unknown`，這時請先重新讀取卡片，再用下一張。

### Backend

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "provider_name", "provider_native_tools", "built_in", "has_token", "available", "model_fields", "site"}]}`。公司分國際站和中國站時，`site` 是 `international` 或 `china`，其他是空字串。`model_fields` 列出送往它的請求會帶 `max_output`、`temperature`、`reasoning_effort`、`service_tier` 之中的哪些。

#### `GET /api/settings/native-tools`

由供應商執行的內建工具：`{"tools": [{"name", "provider_support", "description"}]}`。

#### `POST /api/settings/backends`

- Body：`BackendRequest` (`name`、`backend_type` 預設 `"openai"`、`base_url`、`api_key_env`、`provider_name`、`provider_native_tools`、`api_dialect`、`parallel`)。
- Response：`{"status": "saved", "name"}`。

#### `PUT /api/settings/backends/{name}/outage`

修改供應商的[服務沒有回應時](configuration.md#服務沒有回應時)怎麼做。Admin。

- Body：`enabled`、`tries`（0 表示沒有上限）、`first_wait`（秒）中的任何幾項；`{}` 回到預設值。
- Response：`{"name", "outage": {"enabled", "tries", "first_wait"}}`。`GET /api/settings/backends` 的每一列都有同樣的 `outage`。

#### `DELETE /api/settings/backends/{name}`

刪除使用者自己的供應商及其 key。內建後端不能刪 (`400`)。

- Query：`presets`（預設 `false`）。設為 `true` 時，該供應商的 preset 會一起刪除；如果預設模型、sub-agent 模型或子生物模型用的是其中一個，這些設定也會一起清除。不設時 preset 會留在清單中並帶有 `provider_missing: true`，等重新加入同名供應商後就能繼續使用。
- Response：`{"status": "deleted", "name", "presets": [], "kept_presets": [], "without_model": []}`。`presets` 是已刪除的 preset，`kept_presets` 是現在沒有供應商的 preset，格式都是 `provider/name`。`without_model` 列出每個指向這些 preset、現在找不到模型的設定，格式為 `{"kind", "name", "model"}`；`kind` 是 `default`、`subagent`、`child`、`summary`、`plugin`、`tool` 或 `gem`。
- 執行中的對話會保留它現有的模型。

### Profile

#### `GET /api/settings/profiles`

`{"profiles": [...]}`，欄位：`name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body, takes`。

#### `POST /api/settings/profiles`

- Body：`ProfileRequest`。`takes` 是 `image`、`audio`、`video` 的列表，寫模型除了文字還收什麼；`null` 表示由 KT 判斷。`price` 是使用者付的價格 `{input, output, cached?, cache_write?}`，每百萬 token 的美元；`null` 表示用 KT 知道的價格。省略則各自維持原樣。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/profiles/{provider}/{name}`

Response：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- Body：`DefaultModelRequest` (`name`)。
- Response：`{"status": "set", "default_model"}`。

#### `GET /api/settings/compact-model`

`{"compact_model"}`。空字串表示每隻生物自己的模型。

#### `POST /api/settings/compact-model`

- Body：`DefaultModelRequest` (`name`；空的表示生物自己的模型)。
- Response：`{"status": "set", "compact_model"}`。

#### `GET /api/settings/compact-idle`

`{"tokens", "default"}`：閒置的對話從多少 token 起壓縮，`0` 表示從不；以及網頁上的開關會設定的數字。

#### `PUT /api/settings/compact-idle`

- Body：`{"tokens": 150000}`；`0` 表示關閉。
- Response：與 `GET` 相同。
- 不是 0 以上的整數時回傳 400。

#### `GET /api/settings/pictures`

`{"model", "last_pictures", "usual", "models", "providers"}`。`model` 是預設的畫圖模型，寫成 `provider/model`；空字串表示由 `usual` 來畫。`last_pictures` 是 `-1` 時由生物決定。`models` 列出每個模型的 `available`、`format` 和它做得到什麼。

#### `PUT /api/settings/pictures`

- Body：`{"model", "last_pictures"}`；沒寫的不變，`null` 表示取消。
- Response：與 `GET` 相同。供應商不存在或張數超過 16 時回傳 400。

#### `POST /api/settings/pictures/models`

- Body：`{"provider", "model", "format"}`；`format` 是 `openai`、`gemini`，或留空，用那個供應商平常的方式。
- Response：這個模型在 `models` 裡的那一列。

#### `DELETE /api/settings/pictures/models`

移除你加的模型：`?provider=&model=`。

#### `GET /api/settings/voice`

`{"model", "usual", "words", "models", "local", "offered", "providers"}`。`model` 是語音輸入用的模型，寫成 `provider/model`；空字串表示用 `usual`。`words` 是這個帳號的詞。`local` 是這台電腦用的模型，有 `status`（`absent`、`fetching`、`ready`）、已下載的 `done`（總共 `size` 位元組）、`licence` 和 `fault`；這種電腦不能跑時是空的。`offered` 是只差一組金鑰的服務。

#### `PUT /api/settings/voice`

- Body：`{"model"}`；`null` 表示用預設的。供應商不存在時傳回 400。
- `PUT /api/settings/voice/words` 儲存這個帳號的 `{"words"}`。
- `POST | DELETE /api/settings/voice/models` 加入或移除自己的模型：`{"provider", "model"}`。
- `POST /api/settings/voice/services` 儲存上述服務的金鑰：`{"service", "key"}`。
- `POST /api/settings/voice/local/{name}` 開始下載，`DELETE` 刪除模型，加上 `?stop=true` 則只停止下載。`GET /api/settings/voice/local` 傳回進度。

#### `POST /api/voice/hear`

把錄音轉成文字。Body 是一行 JSON：`{"names", "folder", "language"}`，都可以不寫，後面接 WAV 檔：16 kHz、單聲道、16 bit。錄音不會保存。

- 回應：`{"text", "model", "name"}`。
- 失敗時有 `detail: {"code", "message"}`：409 `no_model`、`no_key`、`bad_key`、`failed`；413 `too_long`；422 `silent`；429 `too_many`；502 `unreachable`。

`GET /api/voice/voices` 列出套件的聲音；`POST /api/voice/say` 收 `{"text", "voice", "language"}`，傳回聲音檔。

#### `GET /api/settings/models`

同 `GET /api/catalog/models`。

#### `GET /api/settings/prices`

- Query：`model`，選擇器（`provider/preset@variation`）或模型 id。
- Response：`{model, provider, subscription, price, own, long, long_above, source, read_on}`。`price` 是每百萬 token 的美元單價 `{input, cached, cache_write, output}`，不知道價格時為 `null`。`own` 表示價格是使用者填的。`long` 是輸入超過 `long_above` 個 token 的請求單價。`subscription` 表示由固定方案支付。`source` 是價目頁，`read_on` 是讀取日期。

### 工具與外掛預設值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整個 KT 的[生成上限](configuration.md#生成上限)：`{"first": 16, "ratio": 0.5}`。body 放要變更的值；`null` 恢復預設。變更立刻對執行中的生物生效。設有管理 token 時，`PUT` 需要它。

#### `GET /api/settings/attention`、`PUT /api/settings/attention`

整個 KT 裡[頻道訊息什麼時候讀](configuration.md#頻道訊息什麼時候讀)：`{"mode", "quiet_seconds", "messages", "pause_seconds", "active_turns"}`。body 放要改的值，`null` 回到預設。設了管理 token 時，`PUT` 需要它。

#### `GET /api/settings/node`、`PUT /api/settings/node`

[生物在哪裡執行](configuration.md#節點-process-nodejson)：`{"process": "same" | "separate", "idle_minutes", "can_separate", "from_environment"}`。`from_environment` 是優先於設定的 `KT_NODE_PROCESS` 的值，沒有則為 `null`。`PUT` 的 body 放要變更的值：`process` 或 `idle_minutes`；`null` 恢復預設。下次啟動伺服器時生效。設有管理 token 時，`PUT` 需要它。

#### `GET /api/settings/logs`、`PUT /api/settings/logs`

KT 幾天後刪除[自己的 log](configuration.md#記錄檔-logsjson)：`{"keep_days": 30}`，`0` 表示不刪。`PUT` 的 body 裡 `null` 恢復預設；不是 0 以上的整數則回 `400`。設有管理 token 時，`PUT` 需要它。

#### `GET /api/settings/module-defaults`

傳回 `{"modules": [...]}`。每項包含 `type`、`name`、`description`、`schema`、`options` 和 `enabled`；選項合併內建值與已儲存的預設值，不改變任何對話。

#### `PUT /api/settings/module-defaults/{module_type}/{name}`

更新單一元件的預設值。`module_type` 為 `tool`、`native_tool` 或 `plugin`。以下請求內容適用於 `plugin/budget`：

```json
{"values": {"walltime_budget": {"hard": 300}}, "enabled": false}
```

- `values` 預設為 `{}`，只更新指定選項欄位，保留其他欄位和元件；巢狀物件按整個欄位取代。
- `enabled` 選填，僅支援外掛。
- 預設值只用於新建 Studio 對話；生物明確設定優先，既有對話不變。
- 啟用管理員驗證時，需要 `X-Admin-Token` 請求標頭。

傳回 `{"options": {...}, "enabled": true | false | null}`。無效選項在儲存前拒絕。錯誤：`400` 選項無效或元件不支援開關；`401` 管理員 token 缺少或無效；`404` 元件不存在；`409` 儲存衝突，可重試；`422` 請求內容格式錯誤。

### UI prefs

#### `GET /api/settings/ui-prefs`

`{"values": {...}, "is_new", "of_the_device"}`，內容照發出請求的那台裝置給：配對過的裝置、靠 cookie `kt_browser` 認出的瀏覽器，或這台電腦。屬於裝置的設定（主題、大小、版面、面板…）每台各存一份；`of_the_device` 列出它們的名稱，結尾帶點的名稱代表前綴。`is_new` 表示這台裝置還沒有存任何東西。`screen` 是 `desktop`（預設）、`tablet` 或 `phone`：手機或平板就算是經由傳輸線或 tunnel、用這台電腦的位址連到 KT，一開始也不會套用電腦的樣子。帶 `known=true` 時，在每台裝置有自己的樣子之前就開過 KT 的瀏覽器，會從共用的那份開始。`kt.everywhere` 存的是 Gems 或外部 agent 替使用者所有裝置設過的值：key，以及設定的時間（毫秒）。

#### `POST /api/settings/ui-prefs`

- Body：`UIPrefsUpdateRequest` (`values`, `told`, `screen`)。`told: true` 表示這些值是瀏覽器裡本來就有的，不是現在有人選的：只用來補上這個瀏覽器還缺的項目。
- Response：`{"values": <合併後>}`。屬於裝置的設定，存給發出請求的那台裝置。`null` 會刪掉一項選擇。

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`：依儲存的原樣回傳每個條目，`${VAR}` 標記不展開。這條和下面的 route 都接受 `node`，即一台已連線電腦的名稱，指的就是那台電腦的伺服器。

#### `POST /api/settings/mcp/read`

讀懂伺服器的 README 給其他程式的內容。body 為 `{"text"}`；response 為 `{"servers": [...], "blanks": [{"server", "field", "key", "value"}]}`，`blanks` 是留給使用者填的地方。不會儲存任何東西。文字裡沒有伺服器時回傳 400。

#### `POST /api/settings/mcp`

- Body：`MCPServerRequest`。
- Response：`{"status": "saved", "name"}`。

#### `PATCH /api/settings/mcp/{name}`

body 為 `MCPServerPatch`（`MCPServerRequest` 中除 `name` 外的任意欄位）。`based_on` 是修改時所依據的列表條目：伺服器在此期間已變更時回傳 409，不儲存。Response：`{"status": "saved", "name", "server"}`。

#### `POST /api/settings/mcp/{name}/test`

連線、列出工具、中斷。可選的 body 和 `PATCH` 的欄位相同，只試用而不儲存。沒有 `connect_timeout` 時，程式有三分鐘，網址有 20 秒。Response 為 `MCPTestResult`：`{"ok", "error", "tool_count", "tools", "elapsed_ms"}`；失敗時 `ok: false`。KT 知道原因時，`error` 的第一行說明那是什麼意思（`sandbox (MCP) does not let KT in without a valid sign-in.`），接著是細節（例如 `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`）。

#### `DELETE /api/settings/mcp/{name}`

Response：`{"status": "removed", "name"}`。

### Drive 執行期

透過 Studio 設定介面、按節點的 [Drive](../concepts/multi-agent/drive.md) 設定（絕不是直接改檔案）。每個 endpoint 取一個可選的 `?node=<id>` query 參數（省略 / `_host` = host 自己的 config home；一個已連線的 worker id route 到那個 worker 的設定轉接器）。讀取是開放的；**儲存與套用都需要 admin**，且是刻意分離的操作。見 [`drive-settings.yaml` schema](configuration.md#drive-設定-drive-settingsyaml)。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET /api/settings/drives` | 設定檔檢視：可用/已啟用註冊項 + 載入狀態。 |
| `GET /api/settings/drives/config` | 原始已校驗設定 + 內容雜湊 `revision`。 |
| `GET /api/settings/drives/runtime-status` | 節點上*執行中*的 Drive 執行期快照。 |
| `POST /api/settings/drives/validate` | 校驗一份候選設定映射（`{settings}`）。 |
| `PUT /api/settings/drives` | 持久化已校驗設定。Admin。Body `{settings, expected_revision}`；陳舊的 `expected_revision` 是 `409`。 |
| `POST /api/settings/drives/apply` | 把已持久化設定套用到活執行期。Admin。 |

- **儲存 ≠ 套用。** `PUT` 只寫檔案（樂觀並行檢查）。`POST .../apply` 回傳 `{"result": "applied_live" | "restart_required" | "rejected", "desired_revision", "running_revision", "warnings"}`，所以 UI 絕不會聲稱一個已儲存檔案正在執行。
- 註冊項目錄 DTO（在 status 載荷裡）攜帶 `option_schema` / `option_defaults` / `prompt_preview` 供設定編輯器使用。
- 可用性是節點特定的，因為套件安裝是節點特定的；一次設定變更是 operator / admin 的控制平面操作，不是普通的 Drive 權限。

---

## 其他 route

[HTTP route](http-routes.md) 列出每個 route 與它的欄位：目錄、套件與 Studio、查看存下的對話、帳號、從其他裝置使用、電腦、更新、健康狀態。用途寫在指南裡：[Studio](../guides/studio.md)、[套件](../guides/packages.md)、[登入與 token](../guides/authentication.md)、[使用多台電腦](../guides/laboratory.md)、[UI 擴充](../guides/ui-extensions.md)。

- 屬於另一台電腦的請求，用 `on_node` 或 `node` 指定那台電腦。
- 有些 route 在第二個位址上有同樣的回答。新的 client 請用第一個：

| 第二個位址 | 等同於 |
|---|---|
| `/api/configs/creatures`、`/api/configs/terrariums` | `/api/catalog/creatures-scan`、`/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…`，用於 `models`、`commands` 與 `server-info` |
| `/api/registry/…` | `/api/catalog/packages/…` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…`，用於 `creatures`、`deleted`、`modules`、`skills`、`teams`、`templates`、`validate` 與 `workspace` |
| `/api/studio/module_schema`、`/api/studio/workspace/manifest/sync` | `/api/catalog/schema`、`/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…`，用於列表、`stats`、`disk-usage` 與刪除 |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`，family 是 `artifacts`、`fork`、`history`、`resume` 或 `viewer` |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## WebSocket endpoint

訊框是帶有 `type` 的 JSON 物件。沒有心跳，伺服器也不會重連：連線關閉時，請重新連線。關閉代碼 `1012` 表示生物的電腦離線了；原因為 `team changed` 時，表示對話在另一台電腦上多了或少了生物。不能附上標頭的 client 先取得票券：`POST /api/auth/socket-ticket`，內容是 `{"path": "/ws/..."}`，再用 `?kt_ticket=<ticket>` 打開 socket。見[登入與 token](../guides/authentication.md)。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

和一隻生物說話，並看到它整張關係圖在做什麼。伺服器的每個訊框都帶有 `source`（這個訊框關於哪隻生物的名稱）與 `ts`。一條連線就足以涵蓋對話裡的所有生物：client 訊框裡的 `target` 指定另一隻。

client 送出：

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?, "language"?}`：訊息或 slash 指令。`event_id` 是你自己給它的 id，每則訊息都用新的。如果連線在你收到對應的 `user_input` 之前中斷，就用同一個 id 再送一次：同一個 id，生物只會收下一次。Slash 指令以 `language` 的語言回答，與 [`SlashCommand`](#slashcommand) 相同。
- `{"type": "input_edit", "event_id", "content"}` 與 `{"type": "input_cancel", "event_id"}`：修改或收回還在等待的訊息。回答（`input_edit_ack`、`input_cancel_ack`）的 `status` 是 `edited`、`cancelled` 或 `already_sent`。
- `{"type": "input_send", "event_id"}`：送出等待清單裡帶有 `unsent: true` 的訊息。KT 在它被處理之前就停止了。`input_cancel` 會收回它。
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`：回答問題或核准。回答是 `ui_reply_ack`，`status` 為 `accepted`、`superseded`（已在別處回答）或 `unknown`（已經沒有人在等這個回答）。
- `client_hello`（`{renderers: {...}}`）、`widget_msg`、`widget_state` 與 `inline_ui_state`：client 能畫哪些[小工具](../guides/chat-widgets.md)，以及裡面發生的事。帶著你自己取的 `confirm` 時，`widget_msg` 不管來幾次都只算一次，而且每一則都會得到帶著同一個 `confirm` 與 `status` 的 `widget_ack`。
- `{"type": "ping"}`：回答是 `{"type": "pong"}`。手機斷線一陣子之後，留著的連線可能已經傳不了任何東西，這樣就能發現。

連線會在你已經接上生物之後才打開：這時再讀取歷史，兩者之間就不會漏掉任何東西。如果某台電腦三秒沒有回應，連線會先打開，之後才送來 `{"type": "attached"}`：收到時再讀一次歷史。

加上 `?groups=1` 時，同時準備好的訊框會合成一則訊息 `{"type": "frames", "frames": [...]}`，順序不變；只有一個訊框時就照原樣送來。不加的話，每個訊框各是一則訊息。有好幾隻生物同時在寫時請加上：client 處理每則訊息都要花時間。

伺服器送出：

- 首先是頻道裡已有的訊息（`history: true`），接著每隻生物各一個 `activity_type: "session_info"` 的 `activity`：模型、context 大小、token、`capabilities`、正在等待的內容，以及 `given`：模型會收到檔案的哪些部分，即 `pictures`（看不看得到圖片）、`sound`、`video`（收不收得到聲音、影片本身）、`frames`（收不收得到影片擷取的圖片）、`converts`（能不能打開各種錄音與影片；不能時，`formats` 和 `played_bytes` 是 WAV 和 MP3 以外原樣送出的聲音格式與大小上限，`converter_mb` 是為其餘格式要下載多少，沒有可下載的就是 0）、`whole_text`、`lines`、`line_chars`（文字在這麼多位元組、行數、每行字元以內給全文）和 `read_bytes`（超過就只告訴它位置）。
- `user_input`：一則訊息，也包含其他 client 送的。`input_queued`：它在等執行中的這一輪。`input_waits`：它在等離線的電腦。
- `processing_start`、`text`（回答的一段：最先的幾個字立刻送來，之後是模型在大約 50 毫秒內寫的）、`processing_end`、`idle`。`user_input` 和 `processing_start` 帶有 `parent_branch_path`：這一輪接在哪些較早的輪次後面，每輪一組 `[turn, branch]`。
- `work`：生物開始或停止工作了。`processing` 說明是哪一種：有一輪在進行、正要開始或馬上接著來時為 true；只是在等背景工作，或是暫停了，為 false。`work_at` 是每次變化都會變大的數字，重新啟動後也一樣：兩個回答不一致時，以數字大的為準。`session_info`、`processing_start`、`processing_end`、`idle` 與 `input_queued` 也帶有這兩個欄位；生物的歷史裡則是 `is_processing` 與 `work_at`。
- `activity`：工具呼叫、結果、token 等；見[事件型別](#事件型別)。
- `tool_args_progress`：模型還在寫的工具呼叫：`index`、`name`、`chars`。`canvas` 另有 `draft`：`kind`、`title`、`pearl`（要修改的那一顆）和 `text`，即第 `part` 段，接在前面各段之後；第 0 段表示文字重新開始。`whole: true` 時 `text` 是到目前為止的全部，給較晚連上的 client。這些訊框不會保存。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`model`、`timestamp`。
- `widget`、`widget_state`、`widget_close`、`widget_ack`、`ui_supersede`、`pearl_version`：介面與[珍珠](#珍珠生物做出來的東西帶版本)。
- `error`：`content` 說明哪裡不對。

client 離開後，這一輪會繼續。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/pty`

生物工作資料夾裡的終端機，在生物的電腦上。受限帳號不能使用。

- client 送出：`{"type": "input", "data": "ls\n"}` 與 `{"type": "resize", "rows", "cols"}`。
- 伺服器送出：`{"type": "output", "data"}` 與 `{"type": "error", "data"}`。

### `WS /ws/programs/{program}/sign-in`

在手機的 KT App 裡，用於 `claude-code` 和 `agy`：程式本身要求登入的終端機。訊框和生物的終端機相同，最後是 `{"type": "ended", "code"}`，帶程式的結束代碼：登入成功是 0。client 離開後程式會繼續等 30 分鐘，下一個 client 會再看到同一個問題。KT 不保存輸入的任何內容。

### `WS /ws/sessions/{session_id}/observer`

只有對話的頻道訊息：`{"type": "channel_message", "頻道", "sender", "sender_id", "content", "message_id", "timestamp"}`。名稱可能重複，`sender_id` 不會。

### `WS /ws/sessions/{session_name}/events`

執行中對話的事件，和保存的內容相同。查詢參數：`agent`。第一個訊框是 `{"type": "subscribed"}`，接著是 `{"type": "event", "key", "event"}`。不在這個伺服器上執行的對話會收到 `reason: "not_live"` 的 `error`。

### `WS /ws/runtime/graph`

所有執行中的關係圖：`subscribed`、和 `GET /api/runtime/graph` 相同的 `snapshot`，接著是每一次變化（`graph_id`、`creature_id`、`channel`、`payload`、`version`），以及每則帶有 `content_preview` 的 `channel_message`。

### `WS /ws/files/{agent_id}`

對 agent 工作資料夾做檔案變動監看。

送出：

- `{"type": "ready", "root"}`：watcher 已啟動。
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`：每秒批次一次。隱藏 / 被忽略的資料夾 (`.git`、`node_modules`、`__pycache__`、`.venv`、`.mypy_cache` 等) 會被過濾。
- `{"type": "error", "text"}`。

### `WS /ws/changes`

告知頁面所顯示的某個清單已變化，頁面隨後重新請求對應的一般 route，不必輪詢。不傳送內容，只有每個清單的戳記；連線中斷後，戳記與先前相同的清單不必重新讀取。

- 送入：`{watch: [kind, ...]}`，取代目前關注的集合。kind 有 `runtime_graph`、`active_sessions`、`open_sessions`、`projects`、`metrics`、`session:<id>`、`drives:<id>`、`drive:<session>/<drive>`、`guests:<id>`、`pearl:<session>/<creature>/<pearl>`（以儲存的名稱，各自編碼）、`modules:<session>/<creature>`（它的工具和外掛、設定，以及現在能做什麼）、`triggers:<session>/<creature>`、`memory:<session>/<creature>`、`prefs`（為使用者的每個瀏覽器設定的值）、`settings`（整個 KT 的設定，包含金鑰和服務的登入）、`accounts`（呼叫者看得到的帳號、邀請和登入）、`audit`、`returns`（其他電腦上沒能恢復的對話）、`packages`（已安裝的套件）、`saved_sessions`（清單中已儲存對話的內容，不含最後使用時間）、`pearls`（所有已儲存對話的珍珠）、`node`、`nodes`、`remote_access`、`joining`（包含被封鎖的電腦）、`gems`、`symbionts`、`gem:<id>` 和 `symbiont:<id>`（該頁面所顯示的內容）、`held`（在這裡等著不在的電腦的訊息和回答）。未知的 kind 不會出現在回應中。
- 送出：開始關注後傳送 `{type: "watching", kinds, stamps, run}`（`run`：伺服器每次啟動都不同），讀取較慢的清單加入時會再傳送一次；有變化時傳送 `{type: "changed", kinds, stamps}`（`stamps`：`{kind: 文字}`）；20 秒沒有其他訊框時傳送 `{type: "alive"}`。每 4 到 16 秒讀取其來源有變化的清單，大約每分鐘讀取全部一次；使用者能設定的（`modules`、`triggers`、`memory`、`accounts`、`audit`、`settings`、`packages`、`prefs`、`joining`、`projects`、`session:<id>`）在會改變東西的請求完成時就讀取，前五個除此之外大約一分鐘讀一次；對話開始、結束或成員改變時，也會讀取 `projects` 和 `saved_sessions`；任何一台電腦上的輪次開始、詢問使用者、繼續或結束時，也會讀取 `open_sessions` 和 `session:<id>`，最多每半秒一次。
- 清單以連線使用者的身分讀取，存取範圍與各 route 相同。

### `WS /ws/page`

打開著的頁面告訴該帳號的管理者（Gems、外面的 agent）使用者在哪裡，並顯示它們用 `kt_point` 指出的地方。不含使用者輸入的內容。

- 送入：其中一項改變時 `{type: "here", place, layout, language, visible}`；`{type: "answer", ask, controls}` 或 `{type: "answer", ask, shown}`；使用者每走一步 `{type: "guide", guide, at, ended}`（`ended` 為空、`done` 或 `closed`）；連結 `/?open=PLACE&point=ID` 的指引用 `{type: "take", guide}` 取得。
- 送出：`{type: "look", ask}` 詢問畫面上有哪些有名稱的控制項；`{type: "point", ask?, guide, steps, lesson}`，步驟為 `{control, text, done, unless?}`。回應 `take` 時沒有 `ask`；指引已不存在時沒有步驟。沒有頁面接到的指引，會送給 30 秒內第一個回報 `here` 且 `visible` 為真的頁面。`lesson` 是 KT 自己的示範的 id，文字由頁面自己提供；不是示範時為空字串。

### `WS /ws/logs`

伺服器的記錄行；生物[在自己的 process 裡](configuration.md#節點-process-nodejson)執行時，也包含呼叫者的節點 process，依時間排序。

送出：

- `{"type": "meta", "source", "path"}`：每個檔案送一次；`source` 是 `server` 或 `creatures`。
- `{"type": "line", "source", "ts", "level", "module", "text"}`：串流。
- `{"type": "error", "text"}`。

先重播每個檔案的最後 ~200 行，再開始串流新行。會跟隨最近三個節點 process 的檔案，所以當掉的那個最後寫了什麼也看得到。檔案在寫下第一行時才建立，在那之前只送 `meta`。有帳號時，伺服器的 log 行只送給管理員。

### `WS /ws/daemon/logs`

背景伺服器的 log，和 `kt serve logs --follow` 顯示的相同：`{"line"}`。查詢參數：`lines`（500，最多 5000）、`follow`（true）、`level`（`INFO`）。有帳號時只有管理員能用。

### `WS /ws/app/update`

用 `POST /api/app/update` 開始的更新的進度。

### `WS /ws/extensions/owner`

套件介面背後模組的狀態變化。

---

## Schema

Request / response 用到的 Pydantic 模型。

### `SessionStart`

| 欄位 | 型別 | 必填 | 預設 |
|---|---|---|---|
| `config_path` | str | 是 | 路徑或 `@package/...`。 |
| `llm` | str \| None | 否 | 設定裡的模型。 |
| `pwd` | str \| None | 否 | 工作資料夾；不寫時是伺服器的 `workdir`。 |
| `name` | str \| None | 否 | |
| `on_node` | str \| None | 否 | 電腦；不寫時是伺服器自己。 |
| `name_suggested` | bool | 否 | `false`。`name` 由 client 自動產生，不是使用者輸入的。 |
| `watched` | bool | 否 | `false`。有人看著這段對話，可以被詢問。 |

### `CreatureAdd`

`config_path` 或 `config_yaml` 說明這是什麼生物。

| 欄位 | 型別 | 必填 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str \| None | 否 | |
| `config_yaml` | str \| None | 否 | 設定本身。 |
| `llm` | str | 否 | `""`。不用設定裡的模型，改用 `provider/name`。 |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | `false`。有人看著這段對話，可以被詢問。 |

### `ChannelAdd`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `channel_type` | str | 否 | 相容舊載荷保留，實際忽略（頻道一律廣播） |
| `description` | str | 否 | `""` |

### `ChannelSend`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `sender` | str | 否 | `"human"` |
| `reply_to` | `str \| None` | 否 | `null` |
| `message_id` | str | 否 | `""` |

### `WireChannel`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `channel` | str | 是 |
| `direction` | `"listen" \| "send"` | 是 |

### `AgentChat`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 或 `content` 至少給一個。

### `MessageEdit`

| 欄位 | 型別 | 必填 | 預設 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `turn_index` | int \| None | 否 | |
| `user_position` | int \| None | 否 | |
| `target` | object \| None | 否 | 已保存的訊息，索引不夠用時使用。 |
| `branch_view` | dict \| None | 否 | 每一輪所選的分支。 |
| `request_id` | str \| None | 否 | 同一個 id 只會執行一次。 |
| `on_busy` | `"reject" \| "clear"` | 否 | `"reject"` |

### `SlashCommand`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `command` | str | 是 | |
| `args` | str | 否 | `""` |
| `language` | str | 否 | `"en"` |

內建指令以 `language` 的語言回答：`en`、`zh-TW`、`zh-CN`、`ja`、`de` 或 `ko`。其他值為英文。

### `ModelSwitch`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `model` | str | 是 |

### `FileWrite`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `path` | str | 是 |
| `content` | str | 是 |

### `FileRename`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `old_path` | str | 是 |
| `new_path` | str | 是 |

### `FileDelete`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `path` | str | 是 |

### `FileMkdir`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `path` | str | 是 |

### Content parts

`ContentPartPayload` 是 `TextPartPayload`、`ImagePartPayload`、`FilePartPayload` 其中一種，依 `type` 分辨。

**`TextPartPayload`**

| 欄位 | 型別 | 必要 |
|---|---|---|
| `type` | `"text"` | 是 |
| `text` | str | 是 |

**`ImageUrlPayload`**

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `url` | str | 是 | |
| `detail` | `"auto" \| "low" \| "high"` | 否 | `"low"` |

**`ContentMetaPayload`**

| 欄位 | 型別 | 必要 |
|---|---|---|
| `source_type` | str \| None | 否 |
| `source_name` | str \| None | 否 |

**`ImagePartPayload`**

| 欄位 | 型別 | 必要 |
|---|---|---|
| `type` | `"image_url"` | 是 |
| `image_url` | ImageUrlPayload | 是 |
| `meta` | ContentMetaPayload \| None | 否 |

**`FilePayload`**

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `path` | str \| None | 否 | |
| `name` | str \| None | 否 | |
| `content` | str \| None | 否 | |
| `mime` | str \| None | 否 | |
| `data_base64` | str \| None | 否 | |
| `encoding` | `"utf-8" \| "base64" \| None` | 否 | |
| `is_inline` | bool | 否 | `False` |

**`FilePartPayload`**

| 欄位 | 型別 | 必要 |
|---|---|---|
| `type` | `"file"` | 是 |
| `file` | FilePayload | 是 |

`mime` 是 `application/vnd.kt.pointing+json` 的檔案，表示使用者在畫布上指著的地方。它的 `content` 是 JSON 物件 `{"pearl_id", "title", "kind", "version", "place": {"element", "text", "lines": [from, to], "box": [left, top, right, bottom], "of"}}`；`place` 的欄位都可以省略，`box` 是占寬和高的比例（0 到 1），以 `of` 指的東西（`page`、`canvas`、`img` 或 `video`）為準。

同一種 part 放在訊息的最前面，就表示這則訊息在回覆對話裡的哪一則：`{"target": "message", "by": "creature"|"user", "turn", "text", "chosen", "name", "files", "tools", "after"}`。`text` 是那則訊息的開頭（160 個字元就夠），有 `chosen: true` 時則是被選起來的那一段。除了 `target` 和 `by` 都可以省略：`name` 是寫那則訊息的另一個人，`files` 和 `tools` 是沒有文字的訊息裡有什麼，`after` 是它前面那則使用者訊息的開頭。模型只會讀到用這些寫成的一行。

### `ScratchpadPatch`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `updates` | dict[str, str \| None] | 是 |

`null` 代表刪掉該 key。

### `ApiKeyRequest`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `provider` | str | 是 |
| `key` | str | 是 |

### `ProfileRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `model` | str | 是 | |
| `provider` | str | 否 | `""` |
| `create_only` | bool | 否 | `false`：同名的預設會被覆蓋 |
| `catalog_model_id` | str \| None | 否 | 用 `create_only` 儲存探索到的模型時，它原本的模型 ID |
| `max_context` | int | 否 | `128000` |
| `max_output` | int | 否 | `16384` |
| `context_window` | int \| None | 否 | |
| `temperature` | float \| None | 否 | |
| `reasoning_effort` | str | 否 | `""` |
| `service_tier` | str | 否 | `""` |
| `extra_body` | dict \| None | 否 | |
| `provider_native_tools` | list[str] \| None | 否 | |
| `api_dialect` | str \| None | 否 | 沒寫：保留已儲存的值；`null` 或 `""`：不另外指定 |
| `variation_groups` | dict | 否 | `{}` |
| `context_aliases` | dict[str, int] | 否 | `{}` |
| `background` | bool \| None | 否 | `null`：保留已儲存的值 |
| `takes` | list[str] \| None | 否 | 除了文字，模型還收什麼；`null`：由 KT 自己判斷；沒寫：保留已儲存的值 |
| `price` | dict \| None | 否 | 每百萬 token 的美元價格（`input`、`output`、`cached`、`cache_write`）；`null`：用 KT 知道的價格；沒寫：保留已儲存的值 |

### `BackendRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `backend_type` | str | 否 | `"openai"` |
| `base_url` | str | 否 | `""` |
| `api_key_env` | str 或 null | 否 | `null`：保留已儲存的值，`backend_type` 改變時除外 |
| `provider_name` | str | 否 | `""` |
| `provider_native_tools` | list[str] | 否 | `[]` |
| `api_dialect` | str \| None | 否 | 沒寫：保留已儲存的值；`null` 或 `""`：不另外指定 |
| `parallel` | bool \| None | 否 | `null`：保留已儲存的值 |

### `DefaultModelRequest`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `name` | str | 是 |

### `UIPrefsUpdateRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `values` | dict[str, Any] | 否 | `{}` |

### `InstallRequest`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `url` | str | 是 |
| `name` | str \| None | 否 |

### `UninstallRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `on_node` | str | 否 | `"_host"`，也就是主機 |

### `MCPServerRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `transport` | `"stdio"` \| `"streamable_http"` \| `"sse"` \| `"http"`（`sse` 的舊名稱）；其他值回傳 `422` | 否 | `"stdio"` |
| `command` | str | 否 | `""` |
| `args` | list[str] | 否 | `[]` |
| `env` | dict[str, str] | 否 | `{}` |
| `url` | str | 否 | `""` |
| `headers` | dict[str, str] | 否 | `{}` |
| `connect_timeout` | float \| None | 否 | `None` |

---

## 事件型別

事件會持久化到 `SessionStore`，並透過 WebSocket 串流。每個事件都帶 `type`、`source` (來源 agent/生物名稱)、`ts` (Unix 秒)。

- `text`：串流文字 chunk。
  - `content: str`。
- `activity: assistant_message_edited`：`post_llm_call` 外掛改寫最終的助理訊息時發出。
- `activity`：多種類型，以 `activity_type` 區分，例如 `session_info`、`tool_start`、`tool_done`、`tool_error`、`token_usage`、`subagent_start`、`subagent_done`、`trigger_fired`、`background_result`、`compact_start`、`compact_complete`、`processing_error`。
  - 其他欄位視 `activity_type` 而定：`args`、`job_id`、`tools_used`、`result`、`output`、`turns`、`duration`、`task`、`trigger_id`、`event_type`、`channel`、`sender`、`content`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`cached_tokens`、`reasoning_tokens`（僅在供應商回報時）、`round`、`summary`、`messages_compacted`、`notes_chars`（`summary` 結尾有多少字元是記憶的筆記）、`because`（`idle` 表示在生物閒置時壓縮）、`session_id`、`model`、`agent_name`、`max_context`、`compact_threshold`、`error_type`、`error`、`messages_cleared`、`background`、`subagent`、`tool`、`interrupted`、`final_state`（`error`、`interrupted`、`cancelled` 或 `not_started`）、`waiting_for`、`waiting_for_tool`、`waiting_for_about`、`returns_at`、`refusal`。
  - 模型的服務拒絕時有 `refusal`：`kind`（`key`、`sign_in`、`credit`、`limit`、`model`、`region`、`context`、`content`、`picture`、`size`、`address`、`busy`、`away` 或 `refused`）、`service`、`provider`、`model`、`said`（服務的原話）、`page`（帳號儲值的頁面）與 `own`（網址是使用者自己填的）。空的欄位不會出現。
- `processing_start`、`processing_end`。
- `user_input`：`content: str | list[dict]`。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`model`、`timestamp`。

## 對話儲存

對話放在 `~/.kohakuterrarium/sessions/`，副檔名 `.kohakutr` (舊的 `.kt` 也接受)。二進位產物可能放在旁邊的 `<session>.artifacts/` 資料夾。資料表結構與恢復路徑見 [對話持久化](../concepts/impl-notes/session-persistence.md)。

## 給整合者的補充

- HTTP 聊天會等到完整的回答。要串流時，請用聊天 WebSocket。
- 那個 socket 會先送出頻道裡已有的訊息，它們帶有 `"history": true`。
- `/ws/files/{agent_id}` 需要有工作資料夾的生物。
- 終端機的大小改變時，請送出 `resize` 訊框。

## 延伸閱讀

- 概念：[對話持久化](../concepts/impl-notes/session-persistence.md)、[邊界](../concepts/boundaries.md)。
- 指南：[從 Python 使用](../guides/programmatic-usage.md)、[網頁介面](../guides/interface.md)、[對話](../guides/sessions.md)。
- 參考：[CLI](cli.md)、[Python API](python.md)、[設定](configuration.md)。

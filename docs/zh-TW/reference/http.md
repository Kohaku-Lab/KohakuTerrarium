---
title: HTTP API
summary: kt serve 的 REST 端點與 WebSocket 通道，含 request / response 結構。
tags:
  - reference
  - http
  - api
---

# HTTP 與 WebSocket API

套件內建 FastAPI server (`kt web`、`kt serve`、`python -m kohakuterrarium.api.main`) 暴露的所有 REST 端點與 WebSocket 通道。這個 API 是 Vue SPA 的後端，任何想從程序外控制代理與生態瓶的 client 都可以用它。

Serving 層與工作階段儲存的結構請看 [concepts/impl-notes/session-persistence](../concepts/impl-notes/session-persistence.md)。任務導向的用法請看 [guides/programmatic-usage](../guides/programmatic-usage.md) 與 [guides/frontend-layout](../guides/frontend-layout.md)。

## Server 設定

- 預設 host：`kt web` 與 `kt serve` 為 `127.0.0.1`；`python -m kohakuterrarium.api.main` 為 `0.0.0.0` (所有網路介面)，沒有設定登入時會給出警告。
- 預設 port：`8001` (`kt web` 底下被佔用會自動遞增)。
- 覆寫：`python -m kohakuterrarium.api.main --host 127.0.0.1 --port 8080 [--reload]`。
- `KT_SESSION_DIR` 覆寫預設工作階段目錄。
- CORS 全開：`allow_origins=["*"]`、所有方法、所有 header。
- 預設不需要登入：能連到這個 server 的人都可以在它的電腦上執行指令。請看 [身份驗證](../guides/authentication.md)。
- 版本字串：`0.1.0`。沒有 `/v1/` URL prefix。
- FastAPI auto-docs：`/docs` (Swagger UI)、`/redoc` (ReDoc)。

當 `create_app(static_dir=Path)` 收到有效的 SPA build 目錄時：

- `/assets/*`：帶 hash 的 build 資產。
- `/{path}`：SPA fallback，對任何未比對的路徑送 `index.html`。
- `/api/*` 與 WebSocket 路由優先。

## Response 慣例

- 狀態碼：`200` 成功、`400` 輸入錯誤、`404` 資源不存在、`409` 衝突、`500` server error。不用 `201`。
- Payload 除非另註明，都是 JSON。
- 錯誤 body 是 `{"detail": "<message>"}`。Studio 層拋出型別化的
  `kohakuterrarium.errors` 例外；`api/app.py` 裡的單一 adapter 負責對應
  (`NotFoundError` → 404、`ConflictError` → 409、
  `InvalidRequestError`/`ValueError` → 400、其他 `KTError` → 500)。

---

## 首次設定

從畫面接上模型。沒有帳號時，打開伺服器的人就能設定；有帳號時需要管理員身分或管理權杖。`lang` 為 `en`、`zh-TW` 或 `zh-CN`。

| 路由 | 作用 |
|---|---|
| `GET /api/setup` | 設定畫面要顯示的內容；第一個工作階段回答之前、也沒有延後設定時 `fresh` 為真，`logins` 列出 KT 正在讀取的其他應用程式的登入，`practice` 是練習資料夾。無權設定的人只會得到 `{audience: "guest", reason, needed, texts}`，`reason` 為 `not_ready`、`admin_first`、`admin_token` 或 `sign_in`，不含任何主機資訊。不需登入即可讀取。 |
| `POST /api/setup/detect` | 在主機上尋找登入、key 與模型伺服器，再回傳同樣的內容。 |
| `POST /api/setup/connect` | 檢查一個選擇，模型回答之後才儲存。內容：`{kind, provider?, key?, base_url?, model?, same_computer?}`。指定另一個應用程式的登入，就是允許 KT 讀取它。以 JSON 行串流：`attempt`、`ping`、`notice`、`check`、`sign_in`、`note`，最後是 `models`、`problem` 或 `done`。關閉連線即取消。 |
| `POST /api/setup/code` | 交出登入頁面顯示的代碼：`{attempt, code}`。 |
| `POST /api/setup/approvals` | 生物改東西之前是否先詢問：`{choice}` 為 `ask` 或 `free`。`free` 對正在執行的生物也生效。 |
| `POST /api/setup/start` | 準備第一隻生物：`{choice}` 為 `ready` 或 `own`；不填就用設定時接上的那隻。回傳 `{creature, folder, message}`。 |
| `GET /api/setup/tutorial` | 練習用的工作階段與目前這一課：`{available, session_id, creature_id, demo, lesson, after, texts}`。 |
| `POST /api/setup/tutorial` | 教學的一步：`{action, demo?, lesson?}`。`start` 開啟練習的工作階段，`act` 做這一課的動作，`done` 標記 `lesson` 完成，`next` 到下一課，`leave` 結束，`remove` 刪除練習資料夾。回傳同樣的內容；`act` 之後 `todo` 是 `{session_id, send, open, card}`：要送給生物的訊息，或要顯示的東西，`card` 為 `{title, lines}`。 |
| `POST /api/setup/answered` | 第一個問題已得到回答。 |
| `POST /api/setup/dismiss`、`POST /api/setup/reopen` | 停止或重新提供設定。 |
| `POST /api/setup/withdraw` | 不再使用另一個程式的登入：`{source}`。 |

## 開放了什麼

**設定 → 檢查** 的清單；啟用帳戶時需要管理員角色或管理員權杖。不會因為清單裡的任何一項而拒絕什麼。

| 路由 | |
|---|---|
| `GET /api/audit` | `{findings, silent}`。每一項是 `{id, level, values, items, fix, title, meaning, node}`：`level` 為 `others`（別人用得到）或 `owner`；`items` 指出是哪裡；`node` 是已連線的機器，主機本身為空。`silent` 列出沒有回應的機器。 |
| `POST /api/audit/ask` | `{node?}` 上的新工作階段，在生物改東西之前先詢問。 |
| `POST /api/audit/forget` | 工作階段對一個一律允許的工具再次詢問：`{node?, creature, tool}`。 |
| `PUT /api/auth/admin/registration` | 誰能建立帳戶，存在 `config.toml`；需要管理員角色：`{mode}` 為 `open`、`invite_only` 或 `admin_only`。 |

## Terrarium

### `POST /api/terrariums`

從 config 路徑建一個生態瓶並啟動。

- Body：`TerrariumCreate` (`config_path`、選用 `llm`、`pwd`、`watched`)。
- Response：`{"terrarium_id": str, "status": "running"}`。
- 狀態：`200`、`400`。
- Side effect：生出生態瓶、初始化特權 `root:` 節點、啟動生物、設了就開 session store。

### `GET /api/terrariums`

列出所有執行中的生態瓶，回一個狀態物件 array (形狀同下面的單一 terrarium GET)。

### `GET /api/terrariums/{terrarium_id}`

回 `TerrariumStatus`：`terrarium_id`、`name`、`running`、`creatures` (name → status dict)、`channels` (頻道名稱清單)。

### `DELETE /api/terrariums/{terrarium_id}`

停下並清理生態瓶。Response：`{"status": "stopped"}`。Side effect：所有生物停掉、頻道清掉、session store 關閉。

### `POST /api/terrariums/{terrarium_id}/channels`

執行期加一條頻道。

- Body：`ChannelAdd` (`name`、`description`；`channel_type` 僅為相容舊載荷而保留，實際會被忽略；所有頻道都是廣播)。
- Response：`{"status": "created", "channel": <name>}`。

### `GET /api/terrariums/{terrarium_id}/channels`

列頻道：`[{"name", "type", "description"}]`。

### `POST /api/terrariums/{terrarium_id}/channels/{channel_name}/send`

往頻道塞一則訊息。

- Body：`ChannelSend` (`content` 可以是 `str` 或 `list[ContentPartPayload]`、`sender` 預設 `"human"`)。
- Response：`{"message_id": str, "held_for"?: [str], "not_delivered_to"?: [str], "status": "sent"}`。`held_for` 是訊息正在等待的機器，`not_delivered_to` 是沒有送達的機器；沒有時省略。
- Side effect：訊息寫入歷程、listener 觸發 `on_send` callback。

### `POST /api/terrariums/{terrarium_id}/chat/{target}`

非串流 chat。`target` 可以是 `"root"` 或生物名稱。

- Body：`AgentChat` (`message` 或 `content`)。
- Response：`{"response": <完整文字>}`。

### `GET /api/terrariums/{terrarium_id}/history/{target}`

讀對話與事件日誌。`target` 是 `"root"`、生物名稱、或 `"ch:<channel_name>"` (頻道歷程)。優先用 SessionStore，失敗就 fallback 到記憶體 log。

- Response：`{"terrarium_id", "target", "messages": [...], "events": [...], "is_processing": bool}`。頻道歷程 target 會回傳 `messages`，且 `is_processing` 為 `false`。

### `GET /api/terrariums/{terrarium_id}/scratchpad/{target}`

回目標代理的草稿區，形式是 `{key: value}`。

### `PATCH /api/terrariums/{terrarium_id}/scratchpad/{target}`

- Body：`ScratchpadPatch` (`updates: {key: value | null}`；`null` 表示刪除)。
- Response：更新後的草稿區。

### `GET /api/terrariums/{terrarium_id}/triggers/{target}`

列出活著的 remote trigger：`[{"trigger_id", "trigger_type", "running", "created_at"}]`。

### `GET /api/terrariums/{terrarium_id}/plugins/{target}`

列出已載入的外掛與啟用狀態。

### `POST /api/terrariums/{terrarium_id}/plugins/{target}/{plugin_name}/toggle`

切換外掛啟用狀態。Response：`{"name", "enabled"}`。啟用時會呼叫 `load_pending()`。

### `GET /api/terrariums/{terrarium_id}/env/{target}`

回 `{"pwd", "env"}`；env 裡含有 `secret`、`key`、`token`、`password`、`pass`、`private`、`auth`、`credential` 等字樣 (不分大小寫) 的 key 會被濾掉。

### `GET /api/terrariums/{terrarium_id}/system-prompt/{target}`

回 `{"text": <組裝後的 system prompt>}`。

---

## 生物 (在生態瓶內)

### `GET /api/terrariums/{terrarium_id}/creatures`

生物名稱到狀態 dict 的 map。

### `POST /api/terrariums/{terrarium_id}/creatures`

執行期加一隻生物。

- Body：`CreatureAdd` (`name`、`config_path`、`listen_channels`、`send_channels`)。
- Response：`{"creature": <name>, "status": "running"}`。

### `DELETE /api/terrariums/{terrarium_id}/creatures/{name}`

移除一隻生物。Response：`{"status": "removed"}`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/interrupt`

打斷生物目前的回合，但不終止生物本身。可選 body：`{"send_now": true}` 表示這個回合為使用者的訊息讓路，模型會得知哪些請求被打斷；不帶它時只是停止回合。Response：`{"status": "interrupted"}`。

### `GET /api/terrariums/{terrarium_id}/creatures/{name}/jobs`

執行中與排隊中的背景 job。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/tasks/{job_id}/stop`

取消執行中的背景 job。Response：`{"status": "cancelled", "job_id"}`。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/promote/{job_id}`

把一個 direct task 升級到背景佇列。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/model`

不重啟切換生物的 LLM。

- Body：`ModelSwitch` (`model`)。
- Response：`{"status": "switched", "creature", "model"}`。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/wire`

替生物加一條 listen 或 send 綁定。

- Body：`WireChannel` (`channel`、`direction` = `"listen"` 或 `"send"`)。
- Response：`{"status": "wired"}`。

---

## 獨立代理

### `POST /api/agents`

在任何生態瓶之外建一個代理並啟動。

- Body：`AgentCreate` (`config_path`、選用 `llm`、`pwd`、`watched`)。
- Response：`{"agent_id", "status": "running"}`。

### `GET /api/agents`

列出執行中的代理。

### `GET /api/agents/{agent_id}`

回 `{"agent_id", "name", "model", "running", "is_processing", ...}`。status payload 也包含工具/子代理與 context 細節。

### `DELETE /api/agents/{agent_id}`

停下代理。Response：`{"status": "stopped"}`。

### `POST /api/agents/{agent_id}/interrupt`

打斷當前處理。

### `POST /api/agents/{agent_id}/regenerate`

用目前 model/settings 重跑上一則 assistant 回應。新回應從舊回應開始的地方接續：提問、中途加入該回合的訊息以及該回合較早的回應都會保留。可選 body 欄位 `turn_index` 與 `target` 可指定較早的回合，規則相同，其後的回合不會進入新的 branch。Response：`{"status": "regenerating"}`。

### `POST /api/agents/{agent_id}/messages/{msg_idx}/edit`

改一則 user message 並從該點重播。

- Body：`MessageEdit` (`content`)。
- Response：`{"status": "edited"}`。
- Side effect：從 `msg_idx` 截斷歷程、注入新訊息、重播。

### `POST /api/agents/{agent_id}/messages/{msg_idx}/rewind`

只截斷對話，不重跑。Response：`{"status": "rewound"}`。

### `POST /api/agents/{agent_id}/promote/{job_id}`

把 direct task 升級到背景。

### `GET /api/agents/{agent_id}/plugins`

列外掛與狀態。

### `POST /api/agents/{agent_id}/plugins/{plugin_name}/toggle`

啟用/停用外掛。Response：`{"name", "enabled"}`。

### `GET /api/agents/{agent_id}/jobs`

列背景 job。

### `POST /api/agents/{agent_id}/tasks/{job_id}/stop`

取消背景 job。

### `GET /api/agents/{agent_id}/history`

回 `{"agent_id", "events": [...], "is_processing": bool}`。事件流包含 sibling branches；client 可本地 replay 目前 branch，或呼叫 `/branches` 取得 compact branch map。

### `GET /api/agents/{agent_id}/branches`

回 branch navigator 使用的逐 turn branch metadata：
`{"agent_id": str, "turns": [{"turn_index": int, "branches": [int], "latest_branch": int}]}`。

### `POST /api/agents/{agent_id}/model`

切換代理 LLM。

- Body：`ModelSwitch` (`model`)。
- Response：`{"status": "switched", "model"}`。

### `POST /api/agents/{agent_id}/command`

執行一個 user slash 指令 (例如 `model`、`status`)。

- Body：`SlashCommand` (`command`、選用 `args`)。
- Response：隨指令而定。

### `POST /api/agents/{agent_id}/chat`

非串流 chat。

- Body：`AgentChat`。
- Response：`{"response": <完整文字>}`。

### `GET /api/agents/{agent_id}/scratchpad`

回草稿區 key-value map。

### `PATCH /api/agents/{agent_id}/scratchpad`

- Body：`ScratchpadPatch`。
- Response：更新後的草稿區。

### `GET /api/agents/{agent_id}/triggers`

活著的觸發器：`[{trigger_id, trigger_type, running, created_at}]`。

### `GET /api/agents/{agent_id}/env`

回 `{"pwd", "env"}`，敏感欄位會濾掉。

### `GET /api/agents/{agent_id}/system-prompt`

回 `{"text": <system prompt>}`。

---

## Config 探索

### `GET /api/configs/creatures`

列出可發現的生物 config：`[{"name", "path", "description"}]`。路徑可能是絕對路徑或套件參照。

### `GET /api/configs/terrariums`

列出可發現的生態瓶 config (形狀同上)。

### `GET /api/configs/server-info`

回 `{"cwd", "workdir", "platform"}`。`workdir` 是沒有選擇其他資料夾時新工作階段開始的位置：
啟用帳戶時是帳戶自己的工作資料夾，否則與 `cwd` 相同。

### `GET /api/configs/models`

列出每個設好的 LLM model/profile 與可用狀態。

### `GET /api/configs/commands`

列 slash 指令：`[{"name", "aliases", "description", "layer"}]`。

---

## Registry 與套件管理

### `GET /api/registry`

掃本地資料夾與已安裝套件。回 `[{"name", "type", "description", "model", "tools", "path", "source", ...}]`。`source` 是 `"local"` 或套件名。

### `GET /api/registry/remote`

從內附的 `registry.json` 回 `{"repos": [...]}`。

### `POST /api/registry/install`

- Body：`InstallRequest` (`url`、選用 `name`)。
- Response：`{"status": "installed", "name"}`。

### `POST /api/registry/uninstall`

- Body：`UninstallRequest` (`name`)。
- Response：`{"status": "uninstalled", "name"}`。

---

## 工作階段

### `GET /api/sessions`

列出已存的工作階段。

Query 參數：

| 參數 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `limit` | int | `20` | 最多回傳幾個。 |
| `offset` | int | `0` | 跳過 N 個。 |
| `search` | str |（無）| 依名字、config、代理、preview 過濾 (不分大小寫)。 |
| `refresh` | bool | `false` | 強制重建索引。 |
| `project` | str | （無） | 只列這個專案 id 的工作階段（見 [專案](#專案-projects)）；`none` = 沒有工作資料夾的工作階段。 |

Response：

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": [...], "terrarium_name": "...",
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

每一列還帶 `"project": {"id", "name"}`（該工作階段所屬的專案，見 [專案](#專案-projects)）
或 `null`。啟用多使用者驗證時，列表只讀取目前使用者自己的工作階段目錄。

### `GET /api/sessions/open`

對話欄：正在執行的 runtime，加上仍標記為開啟的已存對話。回傳 JSON 陣列；每列有
`id`、`conversation_id`、`runtime_id`、`saved_name`、`config_name`、`type`、
`status`、`is_live`、`pwd`、`node_id`、`creatures`、`last_active` 與 `project`
（`{"id", "name"}` 或 `null`，規則與 `GET /api/sessions` 相同），還有 `kept_by`：
Gem 自己住的工作階段是 `{"kind": "gem", "id"}`，其他是 `null`；`GET /api/sessions` 的列也有。執行中的列另有 `turn`（`state`、
`started_at`、`ended_at`、`creature`，以及正在執行的工具或子代理名稱 `job`，沒有時為
`null`；狀態不明時整個為 `null`）、`waiting`（正在等使用者回答的生物名稱）與 `asks`（各自的問題：
`creature`、`id`、`tool` 與 `subagent`（不是工具核准時為空），以及 `text`，即呼叫或問題的第一行，
最多 200 個字元）。所列是該生物最早的一個未答問題，`count` 是它未答問題的總數。

### `DELETE /api/sessions/{session_name}`

刪掉一個工作階段。接受 stem 或完整檔名。加上 `?artifacts=true` 時，圖片、影片與其他檔案也會刪除，除非另一個已儲存的工作階段可能還要顯示它們；預設保留。執行過該工作階段的機器上的副本也會刪除，其檔案遵循同一規則：立即刪除，或在該機器回來後刪除。

Response：`{"status": "deleted", "name", "files", "artifacts", "node", "node_waits"}`。`artifacts` 是 `none`（沒有這類檔案）、`kept` 或 `deleted`；`node` 是有副本的機器名稱（沒有則為空），`node_waits` 表示它尚未刪除。

### `GET /api/sessions/{session_name}/deletion`

刪除工作階段會涉及什麼，用於刪除前的確認：`files` 與 `bytes`（圖片、影片與其他檔案）、`shown_elsewhere`（另一個已儲存的工作階段可能還要顯示它們，因此會保留）、`pearls`、`node` 與 `node_away`。

### `POST /api/sessions/{session_name}/resume`

恢復一個已存的工作階段。

- Response：`{"instance_id", "type": "agent"|"terrarium", "session_name"}`。
- 狀態碼：`200`、`400` (前綴有歧義)、`404`、`500`。

### `GET /api/sessions/{session_name}/history`

工作階段 metadata 與可用 target。

- Response：`{"session_name", "meta", "targets"}`，targets 包含代理名稱、`"root"`、`"ch:<channel>"`。

### `GET /api/sessions/{session_name}/history/{target}`

唯讀的已存歷程。`target` 要 URL-encode，接受 `"root"`、生物名稱、或 `"ch:<channel_name>"`。

- Query：`shared_paths=true` 時每條分支路徑只傳送一次，放在 `history_page.branch_paths`；每一項是 `[kept, added]`，即前一項的前 `kept` 對再接上 `added`，事件用 `parent_branch_path_ref` 指出自己的路徑。
- Response：`{"session_name", "target", "meta", "messages", "events"}`。

### `GET /api/sessions/{session_name}/search`

在已存工作階段上跑 FTS5 / semantic / hybrid 搜尋。
舊路徑 `/api/sessions/{session_name}/memory/search` 仍可使用。

Query 參數：

| 參數 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `q` | str | 必填 | Query。 |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | 搜尋模式。 |
| `k` | int | `10` | 最多回幾筆。 |
| `agent` | str |（無）| 依代理過濾。 |
| `type` | str，可重複 |（無）| 只要這些類型的事件：`user`、`text`、`tool_call`、`tool_result`、`trigger`、`channel`、`subagent`。其他值回傳 `400`。 |
| `tool` | str |（無）| 只要這個工具的呼叫與結果。 |

Response：`{"session_name", "query", "mode", "k", "count", "results"}`。每筆 result：`{content, round, block, agent, block_type, score, ts, tool_name, channel}`。

Side effect：未建索引的事件會索引起來 (冪等)；代理執行中會用 live embedder，否則從 config 載入。

### `WS /ws/sessions/{session_name}/search/build`

建立工作階段的搜尋索引並傳送進度。Query 參數：`embedder`、`model`、`dimensions`、`force`。一個工作階段同時只能有一次建立。每個 frame 是 `{"phase", "percent", "blocks_indexed", "blocks_total", "agent", "job_id"}`，最後一個是 `{"status": "ok"|"failed"|"cancelled", "error", "stats", "job_id"}`。連線關閉後建立仍會繼續。

### `GET /api/jobs/{job_id}`

長時間工作（例如建立索引）的狀態：`{"job_id", "operation", "state", "version", "progress", "started_at", "finished_at", "error", "result"}`。`state` 為 `running`、`done`、`failed` 或 `cancelled`；`done` 時才有 `result`。加上 `wait`（秒，最多 20）時，要等到工作比版本 `seen` 更新才回傳。結束的工作可讀取十分鐘；未知的編號回傳 `404`。

### `DELETE /api/jobs/{job_id}`

停止執行中的工作，回傳它最後的狀態。

---

### 執行中生物的模組

模組是執行中生物可在執行時設定的部分：外掛、provider 原生工具（`native_tool`）或一般工具（`tool`）。
`{creature_id}` 接受生物 id、其顯示名稱，或該生物在工作階段恢復之前用過的 id。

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

- `tool` 與 `native_tool` 項目帶有 `origin`。`kind` 為 `builtin`、`package`、`custom`、
  `plugin`、`mcp`、`runtime` 之一；`label` 是顯示用格式（`builtin`、`package:kt-biome`、`plugin:ui.apps` 等）。
- 外掛、工具與原生工具的 `enabled` 都是布林值。
- 外掛項目另外帶有 `priority` 與 `configured_enabled`。

#### `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle`

切換模組。外掛的回應為 `{"name", "enabled"}`。對 `tool` / `native_tool`，會為此生物
關閉或開啟該工具（對模型隱藏、呼叫時拒絕、隨工作階段儲存），並回傳
`{"name": "lab_query", "enabled": false, "warning": ""}`；關閉框架工具（`info`、`skill`、
`send_channel`、`group_send`）時 `warning` 不為空。找不到該類型與名稱的模組時回傳 404
（provider 原生工具必須使用 `native_tool`）。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

讀取 `{"type", "name", "schema", "options"}`，或套用 `{"values": {...}}`。沒有執行時選項的工具，其 `schema` 為空。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

生物記憶裡的筆記，新的在前：`{"notes": [{"name", "text", "where", "by", "at", "change_id", "secret", "after_web"}]}`。`by` 是 `creature`、`user`，或舊工作階段留下的 `earlier`；團隊與保留的筆記還可能是 `creature:<name>`，保留的檔案被手動編輯過則是 `outside`；`secret` 是 `masked`（金鑰已被遮住）或 `maybe`（文字裡可能有密碼），`after_web` 表示寫下它之前讀過網路內容。`where` 是 `session`、`team` 或 `kept`。筆記之外，`kept` 說明誰共用保留的筆記、放在哪個資料夾：`{"kind": "project" | "creature" | "folder", "name", "path"}`，不能保留時為 `null`；`team` 為 true 表示 graph 裡有其他生物會看到團隊筆記。

`PUT` 接受 `{"name", "text", "base", "where"}` 並回傳筆記；工作階段的筆記以 `"where": "team"` 或 `"kept"` 儲存就會移過去；`text: null` 刪除該筆記。帶上 `base`（你編輯的那一版的 `change_id`，新筆記用 `""`）時，若筆記在那之後改過就不動它，並放在 `conflict` 回傳；不帶則一律儲存。不能用的名字回 400。`GET` / `PATCH .../scratchpad` 仍以 `{key: value}` 的形式可用。

#### 由誰建立，以及生成上限

生物帶有 `parent_creature_id` 與 `spawn`；頻道帶有 `creator` 與 `closed`。`spawn` 中，
`limit` 是它底下可以活著多少生物，`child_limit` 是它的新孩子底下可以有多少，
`generation` 是它在這條線的第幾代（0：特權），`first` 與 `ratio` 是這條線的規則。
`null` 表示不限。

| 方法 + 路徑 | 用途 |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | 移除一隻生物。它的孩子與頻道交給它的創建者；加上 `?subtree=true` 會把它底下的全部一起移除。 |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | 變更它的上限：body 為 `limit`（這隻生物；特權生物回 400）、`first` 與／或 `ratio`（整條線）。數量是從 0 起的整數或 `"unlimited"`，`ratio` 為 0 到 1，`"default"` 清除設定。回傳 `{"spawn"}`。 |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | 變更頻道：body 為 `description` 與／或 `closed`。回傳該頻道。 |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | 送出訊息：body 為 `content`、`sender`（預設 `"human"`）與 `reply_to`（所回覆訊息的 id）。回傳 `message_id`，以及還沒收到的機器 `held_for` / `not_delivered_to`。 |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | 頻道訊息的一頁；`around=<message_id>` 回傳含有該訊息的那一頁。回覆其他訊息的訊息帶有 `reply_to` 與 `quote`（`sender`、`sender_id` 與前 120 個字元）。 |

### 執行中生物的 job

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output`

一個執行中或已結束的 job 寫出的內容：
`{"job_id", "text", "start", "cursor", "live", "running", "state", "error", "duration"}`。
不帶 `after` 時最多回傳最後 2,000 行；把上一次的 `cursor` 當作 `after` 就能接著讀。
`start` 和 `cursor` 是位元組位置；`start` 大於 `after` 表示中間有內容被略過。
輸出只在結束時才出現的 job（在 sandbox 中執行的指令、不是指令的工具），`live` 為 false。
job 不存在時回傳 404。

---

### 珍珠：生物做出來的東西，帶版本

珍珠是生物做的網頁（`show_app`）或圖片（`canvas_image`）。每次改動都是一個
版本，保存在工作階段裡。基礎路徑是
`/api/sessions/{session_id}/creatures/{creature_id}/pearls`。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`，舊版本在前。生物沒有工作階段時 `recorded` 為 `false`。Query `branch_view`：JSON 物件 `{"<turn>": <branch>}`；不給則用生物目前選取的分支。 |
| `GET {base}/{pearl_id}/versions/{version_id}` | 一個版本。網頁帶有 `html`、`data`、`allowed_hosts` 和 `state`。 |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | 內容檔案。內容不會改變，可以快取。 |
| `GET /api/sessions/{session_id}/pearls` | 一次取得工作階段中所有生物的清單：`{"creatures": {"<creature_id>": <同 GET {base}>}}`。幾秒內讀不到的生物不會列出。 |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | 把該版本追加為最新版本，回傳更新後的清單。已經是最新版本時回傳 `409`。 |

版本包含 `version_id`、`number`、`title`、`media_type`、`size`、`made_by`
（`creature` 或 `user`）、`made_at` 和 `change`（`kind`：`made`、`edited`、
`replaced`、`updated`、`data` 或 `restored`）。未知版本回傳 `404`。每有新版本，
已連線的用戶端會收到一個 `pearl_version` 訊框。

---

## 專案 (Projects)

專案是某個節點上的一個工作資料夾。工作階段屬於最深的那個專案：專案資料夾等於工作
階段的 `pwd`，或是它在同一節點上的上層資料夾；沒有 `pwd` 的工作階段是 *未分類*
(unassigned)。**發現的**專案來自工作階段歷史（每個不在已存專案裡、也不在其他工作
階段資料夾裡的不同 `pwd`）。**已存的**專案是使用者新增或修改過的，存在設定目錄的
`projects.json`（啟用多使用者驗證時，每位使用者一份 `users/<id>/projects.json`）。
專案 `id` 是穩定的：發現的專案被儲存後 id 不變。

專案物件 (`P`)：

```json
{
  "id": "p_1a2b3c4d5e6f", "path": "/home/me/repo-x", "node": null,
  "name": "repo-x", "pinned": false, "hidden": false, "saved": false,
  "exists": true, "session_count": 12, "running_count": 1,
  "last_active": "2026-11-20T10:00:00+00:00"
}
```

`node` 為 `null` 表示本機，否則是 worker 節點 id。`name` 預設為資料夾最後一段。
`exists` 表示資料夾在本機是否存在（遠端節點為 `null`）。`running_count` 計算執行中
的工作階段；`session_count` / `last_active` 來自工作階段索引。

### `GET /api/projects`

- Query：`include_hidden`（bool，預設 `false`）。
- Response：`{"projects": [P, ...], "unassigned": {"session_count",
  "running_count", "last_active"}}`。順序：釘選在前，然後依 `last_active`
  由新到舊，再依名稱。

### `POST /api/projects`

- Body：`{"path": str, "node": str|null, "name": str|null}`。
- Response：`P`（已存）。新增已儲存的資料夾會回傳該專案（給了 `name` 就改名，
  若被隱藏則重新顯示）。
- 本機資料夾不是已存在的絕對路徑目錄時回傳 `400`。

### `PATCH /api/projects/{id}`

- Body：`{"name": str|null, "pinned": bool, "hidden": bool}` 中任意欄位。只改傳入
  的欄位；`"name": null` 恢復預設名稱。修改發現的專案會將其儲存。
- Response：`P`。未知 id 回傳 `404`。

### `DELETE /api/projects/{id}`

忘記一個已存專案。不動它的工作階段；仍有工作階段的資料夾會以發現的專案重新出現。

- Response：`{"status": "forgotten", "id"}`。沒有該 id 的已存專案時回傳 `404`。

啟用多使用者驗證時，所有專案路由都跟隨請求的使用者（不需要 admin token）。

---

## 節點程序

程序啟動期間，關於生物的請求會等待；程序停下時回傳 `503`。

### `GET /api/node`

生物在伺服器裡執行時為 `{"separate": false, "state": "ready"}`。否則 `state` 是
`starting`、`ready`、`busy`、`restarting` 或 `stopped`，並帶有 `since`（秒）、`crashes`、
`exit_code` 和 `left_out`（沒有重新開啟的工作階段）。`WS /ws/changes` 以 `node` 這一類通知變化。

### `POST /api/node/start`、`POST /api/node/restart`

啟動停下的程序，或關閉它的工作階段並在新程序裡開啟。兩者的回應與 `GET /api/node` 相同；生物
在伺服器裡執行時為 `409`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

讓生物接著做被中斷的回合（其回合狀態帶有 `"cut_off": true`）。Response：
`{"going": bool}`，沒有這樣的回合時為 `false`。

## Gem

呼叫者帳號的 [Gem](../guides/gems.md)。開啟帳號時，未登入得到 401。

| Method + path | 用途 |
|---|---|
| `GET /api/gems` | 帳號的所有 Gem：狀態、下次醒來、未完成項目、新結果，以及 `ringing`（`id`、`at`、`text`）：已經到通知時間的未讀結果。 |
| `POST /api/gems` | 新增一個：`name`、`purpose`、`looks_after`、`creature`、`model`、`color`、`settings`。它立刻醒來。 |
| `GET /api/gems/options` | 節奏、可用的時間寫法與預設設定。 |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | 讀取（含所有設定）、修改給出的欄位，或移除。工作階段留著。 |
| `POST /api/gems/{gem_id}/open` | 載入它的工作階段；回傳可對話的 `session_id` 與 `creature_id`。 |
| `POST /api/gems/{gem_id}/wake` | 立刻叫醒。 |
| `POST /api/gems/{gem_id}/rest` | 休息到隔天早上或 `until`；`end: true` 結束休息。 |
| `GET /api/gems/{gem_id}/diary` | 每次醒來的記錄，最新的在前。Query：`limit`、`before`。 |
| `GET \| POST /api/gems/{gem_id}/work` | 它的清單，或新增一項：`what`、`state`、`note`、`wake`。 |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | 修改或移除一項；空的 `wake` 取消它的時間。 |
| `GET /api/gems/{gem_id}/results` | 它告訴使用者的結果，最新的在前。 |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | 標記為已讀。 |
| `GET /api/gems/{gem_id}/chat` | 已安裝的聊天應用與設定步驟，以及這個 Gem 的機器人：狀態、問題、地點、誰會被聽到。擁有者把代碼傳給機器人之前有 `pair`（`{code, url}`）。 |
| `POST /api/gems/{gem_id}/chat/links` | 連接機器人：`app`、`token`、`language`。不行時是 400，並用一句話說明該按哪裡。 |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | 再問一次應用並重新連線；或移除機器人與它的 token。 |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | 修改 `kind`（`mine`、`group`）、`everybody`、`people`（`{id: 名字}`）、`collect_seconds`（`null`：`mine` 為 2，`group` 為 10）、`shows_typing`；或忘掉這個地點。 |

---

## 共生者

在 KT 外面管理呼叫者帳號的整個 KT 的代理，見[共生者](../guides/symbionts.md#整個-kt)。帳號和 laboratory host 的規則和 Gem 相同。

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

[Drive 執行期](../concepts/multi-agent/drive.md)的記錄。一個 *session*
就是一個生態瓶圖，所以 `{session_id}` 是操作所針對的 graph id。actor
從已認證的請求推導（單租戶呼叫者是 operator 主控台；L4 使用者以自身
身份行動，`admin` 角色授予圖權限提升）——絕不從 body 取。列表列遮蔽
`spec`/`evidence`；detail 只回傳給被授權的呼叫者。這些端點只在目標
生態瓶帶 Drive 執行期建構時才存在。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET /api/sessions/{session_id}/drives` | 列出遮蔽後的列。Query：`status`、`kind`、`owner`、`assignee`、`mine`(bool)、`include_terminal`(bool)。 |
| `POST /api/sessions/{session_id}/drives` | 建立一個預設由呼叫者擁有的 Drive。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | 完整 detail（未授權呼叫者得到遮蔽列）。 |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | CAS 檢查的非身份 patch（title/spec/priority/…）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | 指派/重新指派給一個圖成員（圖權限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | 取消指派（圖權限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | 轉移所有權邊界（經稽核）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | pause/resume/wait/block/cancel，或用 `active` 重新開始一個已取消的。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | 帶證據提議一次終態轉換（complete/fail）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | 批准一個待定的終態提議。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | 追加一條進度觀測（僅追加）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | 投遞歷史（重試 / 復原 / 死信）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | 僅追加的進度觀測。 |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | 重放一個死信投遞（產生新的投遞）。 |

Body 與語義：

- 每個變更 body 都攜帶 `expected_revision`（`progress` 例外，它僅追加）
  和可選的 `idempotency_key`。陳舊的 revision 是 `409`；用同一個冪等鍵
  配不同內容也是 `409`。
- detail/回應形狀是 service 的 `DriveView` 序列化（record + assignment
  + 衍生的 `availability`/`durability` + 按 actor 限定的
  `allowed_actions`）。`pending_proposal_id` 是正在等待審批的終態
  提案，沒有則為 null。`status_change` 是 `{"what", "by", "at"}`：什麼給了
  Drive 目前的狀態（`resumed`、`restarted`、`paused`、`interrupted`、
  `cancelled`……）、actor 與時間；較早寫下的記錄沒有它，為 null。
- `propose` 在策略立即接受時回傳更新後的 detail，或在需要驗證器/另一個
  審批者定案時回傳 `{"proposal_id": ..., "target_status": ..., "pending": true}`——
  然後用那個 `proposal_id` 呼叫 `approve`。
- Drive 至少一次投遞並邏輯去重；沒有恰好一次保證，一個被 resume 的嘗試
  可能浮現一個復原警告（見
  [Drive](../concepts/multi-agent/drive.md)）。

### `GET /api/persistence/viewer/{session_name}/drives`

一個 **已保存**（非活）session 的唯讀持久 Drive 列，直接從 session 的
Drive sidecar（`<name>.kohakutr.drives`）讀取而不 resume 它。列是遮蔽的，
且不攜帶 `allowed_actions`（檢視器是唯讀的）。session 檔案不存在則 `404`。

### Drive 端點的狀態碼

除通用表外，Drive 錯誤透過 `api/app.py` 的 `DriveError` 轉接器映射：

| 狀態 | 何時 |
|---|---|
| `409` | revision 衝突 / 冪等衝突 |
| `403` | 權限拒絕（actor 無此能力） |
| `422` | 註冊項被停用 / 不相容 / 未找到，或無效轉換 |
| `404` | Drive / session 未找到 |
| `400` | body 格式錯誤 |
| `429` | 背壓（超出每圖 / 每生物限制） |

錯誤 body 和其他路由一樣是 `{"detail": "<message>"}`。

---

## 檔案

除 `browse` 外，這裡的每個端點都接受 query 參數 `node`：指已連線的哪一台機器的檔案。
不帶時是本伺服器的檔案。另一台機器的上傳與下載會經由本伺服器串流傳輸。

錯誤帶有 `{"code", "detail"}`：`outside`、`denied` → `403`；`missing`、`not_running` → `404`；
`exists` → `409`；`remote`（那台機器上的 KohakuTerrarium 版本太舊）→ `409`；`too_large` → `413`；
`binary` → `415`；`no_space` → `507`；`invalid`、`directory`、`not_a_folder` → `400`；`failed` → `500`。
對帳戶未開放的路徑，有些會改為回傳[認證](../guides/authentication.md)中說明的 `403`。

### `GET /api/files/tree`

巢狀檔案樹。

Query 參數：`root` (必填)、`depth` (預設 `3`，限制在 `1..10`)。

Response：遞迴物件 `{"name", "path", "type": "directory"|"file", "children": [...], "size"}`。

### `GET /api/files/browse`

檔案系統 UI 用的目錄瀏覽。啟用帳戶時，呼叫者自己的工作資料夾排在 `roots` 的第一位。

Query 參數：`path` (選用)。

Response：`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`。

在 Windows 上，`roots` 是系統已指派的磁碟機代號。不帶 `path` 時會逐一檢查每個磁碟機，最多等一秒：
沒有媒體的磁碟機不列出，還沒回應的磁碟機照樣列出。帶 `path` 時只讀取該目錄，`roots` 沿用先前的檢查結果。

### `GET /api/files/read`

讀一個文字檔。

- Query 參數：`path` (必填)、`session` 與 `creature` (選填，須一起提供)。
- Response：`{"path", "content", "size", "modified", "language"}`。

提供 `session` 與 `creature` 時，讀取範圍限於該生物：`path` 可以相對於其工作目錄，
也可以是該工作階段的 artifact URL；範圍外的路徑（經由 `..`、連結、網路共用或 URL）以 `outside` 拒絕，
超過 2 MB 的文字以 `too_large` 拒絕。生物只在發出請求的使用者自己的 engine 中尋找，
檔案在執行該生物的機器上讀取。

### `GET /api/files/raw`

傳回檔案的原始位元組與 media type。Query 參數、範圍與錯誤同 `GET /api/files/read`，限定範圍時上限為 32 MB，
帶 `download=true` 時沒有上限。
回應帶有 `X-Content-Type-Options: nosniff`；HTML、SVG、XML 另帶沙箱化的 `Content-Security-Policy`，
限定範圍時 HTML 以 `text/plain` 傳回。

- `conversation` 與 `speaker` 指出顯示該檔案的 session 和生物，檔案便在該 session 所在的機器上
  讀取；那台機器沒有連線時傳回 `503`，code 為 `away`。
- `Range` 與 `If-Range` 對本伺服器和其他機器的檔案都有效：傳回 `206` 與所要的部分，檔案沒有該部分
  時傳回 `416`。對其他機器的檔案一次要求多個範圍時，傳回整個檔案。檔案在傳送途中改變時，回應會中斷。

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
- 帶 `session` 和 `creature` 時，檔案是訊息的附件，大小不限：`path` 是檔名，存進該生物工作目錄的
  `attachments/`，在執行該生物的機器上，不會蓋掉同名檔案，回應裡的 `path` 是那裡的完整路徑。
- 錯誤：`path` 已存在且沒有設定 `replace` → `409`。沒有大小限制；
  磁碟寫滿時回傳 `507`，不留下任何部分檔案。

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

列出生物工作目錄中與最近一次提交不同的檔案，不論是否已暫存，也包含新檔案。
在執行該生物的機器上讀取；不會改動儲存庫，也不會執行儲存庫設定裡指定的任何程式。

Query 參數：`root` (選用)：`repos` 中的另一個儲存庫。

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

- `status`：`added`、`deleted`、`modified`、`renamed` (附 `old_path`) 或 `conflicted`。
  `kind`：`file`、`symlink` 或 `submodule`。
- 二進位檔與超過 5 MB 的檔案，`added` / `removed` 為 `null`。
- `mode_changed: true`：檔案模式有變。`readable: false`：檔名不是有效文字，無法用 `diff` 查詢。
- `repos` 也列出連結的 worktree、submodule 與巢狀儲存庫 (`kind`：`main`、`worktree`、`submodule`、`nested`)。
- 沒有可比較的對象時，`base` 為 `null`，`reason` 為 `not_a_repository`、`no_git`、
  `no_working_dir`、`timeout`、`unsupported` 或 `failed`。
- 錯誤：`root` 在工作區之外 → `400`；未知生物 → `404`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/diff`

逐行列出單一檔案的改動。

Query 參數：`path` (必填，相對於 `root`)、`old_path` (重新命名前的名稱)、`root`、
`context` (預設 `3`：改動前後保留的未改動行數)。

Response：`{"path", "root", "reason", "status", "kind", "added", "removed", "binary", "truncated", "hunks"}`。
每個 hunk 為 `{"old_start", "old_lines", "new_start", "new_lines", "header", "lines"}`，每行為
`{"kind": "context"|"added"|"removed", "old", "new", "text"}`，其中 `old`、`new` 是行號。
行上還可能有 `cr` (以 CRLF 結尾)、`no_newline` (檔案結尾沒有換行) 或 `cut` (超過 2000 個字元)。
最多回傳 5000 行，`truncated` 表示有省略。沒有改動的檔案 `status` 為 `null`。`reason` 還可能是 `too_large`。

---

## 設定

### API key

#### `GET /api/settings/keys`

回 `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`。

#### `POST /api/settings/keys`

- Body：`ApiKeyRequest` (`provider`、`key`)。
- Response：`{"status": "saved", "provider"}`。

#### `DELETE /api/settings/keys/{provider}`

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

抓 Codex 過去 14 天的用量。狀態：`200`、`401` (token refresh 失敗)、`404` (沒登入)。

### Backend

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "built_in", "has_token", "available"}]}`。

#### `POST /api/settings/backends`

- Body：`BackendRequest` (`name`、`backend_type` 預設 `"openai"`、`base_url`、`api_key_env`)。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/backends/{name}`

Response：`{"status": "deleted", "name"}`。內建 backend 不能刪 (`400`)。

### Profile

#### `GET /api/settings/profiles`

`{"profiles": [...]}`，欄位：`name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body`。

#### `POST /api/settings/profiles`

- Body：`ProfileRequest`。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/profiles/{name}`

Response：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- Body：`DefaultModelRequest` (`name`)。
- Response：`{"status": "set", "default_model"}`。

#### `GET /api/settings/models`

同 `GET /api/configs/models`。

### 工具與外掛預設值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整個 KT 的[生成上限](configuration.md#生成上限)：`{"first": 16, "ratio": 0.5}`。body 放要變更
的值；`null` 恢復預設。變更立刻對執行中的生物生效。設有管理權杖時，`PUT` 需要它。

#### `GET /api/settings/node`、`PUT /api/settings/node`

[生物在哪裡執行](configuration.md#節點程序-nodejson)：`{"process": "same" | "separate",
"can_separate", "from_environment"}`。`from_environment` 是優先於設定的 `KT_NODE_PROCESS`
的值，沒有則為 `null`。`PUT` 的 body 是 `{"process"}`；`null` 恢復預設。下次啟動伺服器時生效。
設有管理權杖時，`PUT` 需要它。

#### `GET /api/settings/module-defaults`

傳回 `{"modules": [...]}`。每項包含 `type`、`name`、`description`、`schema`、
`options` 和 `enabled`；選項合併內建值與已儲存的預設值，不改變任何工作階段。

#### `PUT /api/settings/module-defaults/{module_type}/{name}`

更新單一元件的預設值。`module_type` 為 `tool`、`native_tool` 或 `plugin`。
以下請求內容適用於 `plugin/budget`：

```json
{"values": {"walltime_budget": {"hard": 300}}, "enabled": false}
```

- `values` 預設為 `{}`，只更新指定選項欄位，保留其他欄位和元件；巢狀物件按整個欄位取代。
- `enabled` 選填，僅支援外掛。
- 預設值只用於新建 Studio 工作階段；生物明確設定優先，既有工作階段不變。
- 啟用管理員驗證時，需要 `X-Admin-Token` 請求標頭。

傳回 `{"options": {...}, "enabled": true | false | null}`。無效選項在儲存前拒絕。
錯誤：`400` 選項無效或元件不支援開關；`401` 管理員權杖缺少或無效；
`404` 元件不存在；`409` 儲存衝突，可重試；`422` 請求內容格式錯誤。

### UI prefs

#### `GET /api/settings/ui-prefs`

`{"values": {...}}`。

#### `POST /api/settings/ui-prefs`

- Body：`UIPrefsUpdateRequest` (`values`)。
- Response：`{"values": <合併後>}`。

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`：依儲存的原樣回傳每個條目，`${VAR}` 標記不展開。

#### `POST /api/settings/mcp`

- Body：`MCPServerRequest`。
- Response：`{"status": "saved", "name"}`。

#### `PATCH /api/settings/mcp/{name}`

body 為 `MCPServerPatch`（`MCPServerRequest` 中除 `name` 外的任意欄位）。Response：`{"status": "saved", "name", "server"}`。

#### `POST /api/settings/mcp/{name}/test`

連線、列出工具、中斷。Response 為 `MCPTestResult`：`{"ok", "error", "tool_count", "elapsed_ms"}`；失敗時 `ok: false`，`error` 裡是可讀的原因（例如 `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`）。

#### `DELETE /api/settings/mcp/{name}`

Response：`{"status": "removed", "name"}`。

### Drive 執行期

經 Studio 設定門面的、節點定向的 [Drive](../concepts/multi-agent/drive.md)
設定（絕不是裸檔案編輯）。每個端點取一個可選的 `?node=<id>` query 參數
（缺省 / `_host` = host 自己的 config home；一個已連線的 worker id 路由
到那個 worker 的設定轉接器）。讀取是開放的；**儲存與套用都需要 admin**，
且是刻意分離的操作。見
[`drive-settings.yaml` schema](configuration.md#drive-設定-drive-settingsyaml)。

| 方法 + 路徑 | 用途 |
|---|---|
| `GET /api/settings/drives` | 設定檔檢視：可用/已啟用註冊項 + 載入狀態。 |
| `GET /api/settings/drives/config` | 原始已校驗設定 + 內容雜湊 `revision`。 |
| `GET /api/settings/drives/runtime-status` | 節點上*執行中*的 Drive 執行期快照。 |
| `POST /api/settings/drives/validate` | 校驗一份候選設定映射（`{settings}`）。 |
| `PUT /api/settings/drives` | 持久化已校驗設定。Admin。Body `{settings, expected_revision}`；陳舊的 `expected_revision` 是 `409`。 |
| `POST /api/settings/drives/apply` | 把已持久化設定套用到活執行期。Admin。 |

- **儲存 ≠ 套用。** `PUT` 只寫檔案（樂觀並行檢查）。`POST .../apply`
  回傳
  `{"result": "applied_live" | "restart_required" | "rejected", "desired_revision", "running_revision", "warnings"}`，
  所以 UI 絕不會聲稱一個已儲存檔案正在執行。
- 註冊項目錄 DTO（在 status 載荷裡）攜帶 `option_schema` /
  `option_defaults` / `prompt_preview` 供設定編輯器使用。
- 可用性是節點特定的，因為套件安裝是節點特定的；一次設定變更是
  operator / admin 的控制平面操作，不是普通的 Drive 權限。

---

## WebSocket 端點

所有 WebSocket 端點都是雙向的，走標準 upgrade (沒有自訂 header 或 subprotocol)。Client 收到一串 JSON frame，可以送 input frame。Server 出錯會關連線；沒有自動重連、沒有 heartbeat，client 自己負責。

### `WS /ws/terrariums/{terrarium_id}`

整個生態瓶 (root + 生物 + 頻道) 的統一事件流。

送入 frame：

- `{"type": "input", "target": "root"|<creature>, "content": str|list[dict], "message"?: str}`：把 input 排進目標佇列。Server 用 `{"type": "idle", "source": <target>, "ts": float}` 回應。
- 其他 message type 會被忽略。

送出 frame：

- `{"type": "activity", "activity_type": ..., "source", "ts", ...}`：activity type 包含 `session_info`、`tool_call`、`tool_result`、`token_usage`、`job_update`、`job_completed` 等等 (見 [事件型別](#事件型別))。
- `{"type": "text", "content", "source", "ts"}`：串流文字 chunk。
- `{"type": "processing_start", "source", "ts"}`。
- `{"type": "processing_end", "source", "ts"}`。
- `{"type": "channel_message", "source": "channel", "channel", "sender", "sender_id", "content", "message_id", "reply_to", "quote", "timestamp", "ts", "history"?: bool}`：重播連線前的舊訊息時 `history` 為 `true`。
- `{"type": "error", "content", "source"?, "ts"}`。
- `{"type": "idle", "source"?, "ts"}`。

生命週期：

- 連線立刻接受；生態瓶不存在 → upgrade 前 `404`。
- 先重播頻道歷程。
- 之後即時串流事件。
- Client 關閉是 graceful；清理時會卸下輸出並移除 callback。

### `WS /ws/creatures/{agent_id}`

獨立代理的事件流。

送入 frame：`{"type": "input", "content": str|list[dict], "message"?: str}`。

送出 frame：跟生態瓶流一樣的 `activity` / `text` / `processing_*` / `error` / `idle` 家族。第一個事件一定是 `{"type": "activity", "activity_type": "session_info", "source", "model", "agent_name", "ts"}`。

### `WS /ws/agents/{agent_id}/chat`

較單純的 request-response chat 通道。

送入：`{"message": str}`。

送出：`{"type": "text", "content"}`、`{"type": "done"}`、`{"type": "error", "content"}`。

會跨多個回合保持開啟。

### `WS /ws/terrariums/{terrarium_id}/channels`

生態瓶的唯讀頻道 feed。

送出：`{"type": "channel_message", "channel", "sender", "content", "message_id", "timestamp"}`。

### `WS /ws/files/{agent_id}`

對代理工作目錄做檔案變動監看。

送出：

- `{"type": "ready", "root"}`：watcher 已啟動。
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`：每秒批次一次。隱藏 / 被忽略的資料夾 (`.git`、`node_modules`、`__pycache__`、`.venv`、`.mypy_cache` 等) 會被過濾。
- `{"type": "error", "text"}`。

### `WS /ws/changes`

告知頁面所顯示的某個清單已變化，頁面隨後重新請求對應的一般路由，不必輪詢。不傳送任何內容。

- 送入：`{watch: [kind, ...]}`，取代目前關注的集合。kind 有
  `runtime_graph`、`active_sessions`、`open_sessions`、`projects`、`metrics`、
  `session:<id>`、`drives:<id>`。未知的 kind 不會出現在回應中。
- 送出：開始關注後傳送 `{type: "watching", kinds}`，讀取較慢的清單加入時會再傳送一次；有變化時傳送
  `{type: "changed", kinds}`，最多每 4 秒一次；20 秒沒有其他訊框時傳送 `{type: "alive"}`。
- 清單以連線使用者的身分讀取，存取範圍與各路由相同。

### `WS /ws/logs`

Server 程序 log 檔的即時 tail。

送出：

- `{"type": "meta", "path", "pid"}`：連上時送。
- `{"type": "line", "ts", "level", "module", "text"}`：串流。
- `{"type": "error", "text"}`。

Server 會先重播最後 ~200 行，再開始串流新行。

### `WS /ws/terminal/{agent_id}`

代理工作目錄下的互動式 PTY。

送入：

- `{"type": "input", "data": str}`：shell 輸入 (要送出請在尾端加 `\n`)。
- `{"type": "resize", "rows": int, "cols": int}`。

送出：

- `{"type": "output", "data": str}` (UTF-8；不合法序列會被取代)。
- `{"type": "error", "data": str}`。

實作：

- Unix：`pty.openpty()` + fork + exec。
- Windows 配 `winpty`：ConPTY。
- Fallback：沒有 PTY 的純 pipe。
- 連上時送一個初始 `{"type": "output", "data": ""}`。
- 清理時：SIGTERM 然後 SIGKILL。

### `WS /ws/terminal/terrariums/{terrarium_id}/{target}`

跟每隻代理的 terminal 一樣，但在生態瓶裡解析生物名或 `"root"`。

---

## Schema

Request / response 用到的 Pydantic 模型。

### `TerrariumCreate`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `config_path` | str | 是 | |
| `llm` | str \| None | 否 | |
| `pwd` | str \| None | 否 | |
| `watched` | bool | 否 | 有人看著，可以詢問。 |

### `TerrariumStatus`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `terrarium_id` | str | 是 |
| `name` | str | 是 |
| `running` | bool | 是 |
| `creatures` | dict | 是 |
| `channels` | list | 是 |

### `CreatureAdd`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str | 是 | |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | 有人看著，可以詢問。 |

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

### `WireChannel`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `channel` | str | 是 |
| `direction` | `"listen" \| "send"` | 是 |

### `AgentCreate`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `config_path` | str | 是 | |
| `llm` | str \| None | 否 | |
| `pwd` | str \| None | 否 | |
| `watched` | bool | 否 | 有人看著，可以詢問。 |

### `AgentChat`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 或 `content` 至少給一個。

### `MessageEdit`

| 欄位 | 型別 | 必要 |
|---|---|---|
| `content` | str | 是 |

### `SlashCommand`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `command` | str | 是 | |
| `args` | str | 否 | `""` |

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

`ContentPartPayload` 是 `TextPartPayload`、`ImagePartPayload`、`FilePartPayload` 的 discriminated union。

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
| `max_context` | int | 否 | `128000` |
| `max_output` | int | 否 | `16384` |
| `temperature` | float \| None | 否 | |
| `reasoning_effort` | str | 否 | `""` |
| `service_tier` | str | 否 | `""` |
| `extra_body` | dict \| None | 否 | |

### `BackendRequest`

| 欄位 | 型別 | 必要 | 預設 |
|---|---|---|---|
| `name` | str | 是 | |
| `backend_type` | str | 否 | `"openai"` |
| `base_url` | str | 否 | `""` |
| `api_key_env` | str | 否 | `""` |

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

| 欄位 | 型別 | 必要 |
|---|---|---|
| `name` | str | 是 |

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

事件會持久化到 `SessionStore`，並透過 WebSocket 串流。每個事件都帶 `type`、`source` (來源代理/生物名稱)、`ts` (Unix 秒)。

- `text`：串流文字 chunk。
  - `content: str`。
- `activity`：多種類型，以 `activity_type` 區分，例如 `session_info`、`tool_call`、`tool_result`、`token_usage`、`job_update`、`job_completed`、`model_switch`、`interrupt`、`regenerate`、`edit`、`rewind`、`promote`、`background_result`、`memory_compact`、`memory_search`、`memory_save`。
  - 其他欄位視 `activity_type` 而定：`args`、`job_id`、`tools_used`、`result`、`output`、`turns`、`duration`、`task`、`trigger_id`、`event_type`、`channel`、`sender`、`content`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`cached_tokens`、`reasoning_tokens`（僅在供應方回報時）、`round`、`summary`、`messages_compacted`、`session_id`、`model`、`agent_name`、`max_context`、`compact_threshold`、`error_type`、`error`、`messages_cleared`、`background`、`subagent`、`tool`、`interrupted`、`final_state`（`error`、`interrupted`、`cancelled` 或 `not_started`）、`waiting_for`、`waiting_for_tool`、`waiting_for_about`。
- `processing_start`、`processing_end`。
- `user_input`：`content: str | list[dict]`。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`timestamp`。

## 工作階段儲存

工作階段放在 `~/.kohakuterrarium/sessions/`，副檔名 `.kohakutr` (舊的 `.kt` 也接受)。資料表結構與 resume 路徑見 [concepts/impl-notes/session-persistence](../concepts/impl-notes/session-persistence.md)。

## 給整合者的補充

- HTTP chat 端點是非串流的。要串流請用對應的 WebSocket。
- `/ws/terrariums/{id}` 與 `/ws/terrariums/{id}/channels` 連上時都會帶頻道歷程；舊訊息 frame 會帶 `"history": true`。
- `/ws/files/{agent_id}` 需要代理有工作目錄。
- Terminal client 在本地 terminal resize 時必須送 `resize` frame。

## 延伸閱讀

- 概念：[工作階段持久化](../concepts/impl-notes/session-persistence.md)、[邊界](../concepts/boundaries.md)。
- 指南：[程式化使用](../guides/programmatic-usage.md)、[前端版面](../guides/frontend-layout.md)、[工作階段](../guides/sessions.md)。
- 參考：[CLI](cli.md)、[Python API](python.md)、[設定](configuration.md)。

---
title: 多台電腦怎麼連在一起（Laboratory）
summary: KohakuTerrarium 怎麼跨多台電腦：用 WebSocket 傳輸、自己的封包格式，以及怎麼讓 Studio 和 Terrarium 把遠端節點當成本機一樣用。
tags:
  - concepts
  - laboratory
  - multi-node
---

# 多台電腦怎麼連在一起（Laboratory）

**Laboratory**（程式碼裡是 `kohakuterrarium.laboratory`，口語上叫「Lab」）是一個網路層，讓一個 KohakuTerrarium 主機可以協調執行在遠端電腦上的生物。它位於管理層（Studio）與執行期引擎（Terrarium）之間，整個工作就是讓框架的其他部分*感覺不到*網路的存在。

本文涵蓋端到端的設計。日常的操作任務（執行 `kt serve start --mode lab-host`、新增 worker、挑選針對節點的憑證）請見 [使用多台電腦](../guides/laboratory.md)。

## 單機和多機，是同一套結構

每個伺服器都是一個 laboratory 的主機。有沒有 worker，層級結構完全相同，差別只在有沒有網路跳躍。

### 一台電腦

```
user-facing UI (web / CLI / TUI / desktop)
      │
      ▼
    Studio              ← 管理框架
   (catalog · identity · sessions · persistence · editors · attach)
      │
      ▼
    MultiNodeTerrariumService   ← 認識所有節點；這裡只有 `_host`
      │
      ▼
    Terrarium           ← 執行期引擎：圖、頻道、熱插拔
      │
      ▼
    Creatures           ← 真正的 agent（LLM + 工具 + …）
```

一個 process、沒有網路：沒有連接埠等待 worker，這台電腦上的生物也不會等待其他電腦。這就是 `kt serve` 預設啟動的樣子。`kt run` 直接使用引擎。

### 有 worker（設定 → 電腦或 `--mode lab-host`，加上 lab-clients）

```
        ┌────────────────── HOST PROCESS ──────────────────┐
        │  user-facing UI                                  │
        │       │                                          │
        │       ▼                                          │
        │     Studio                                       │
        │       │                                          │
        │       ▼                                          │
        │  MultiNodeTerrariumService                       │
        │       │                     │                    │
        │       ▼                     ▼                    │
        │  node `_host`:        HostEngine (Lab L1–L4),    │
        │  Terrarium,           one node per worker        │
        │  Creatures                  │                    │
        └───────┬───────────────────────────────┬──────────┘
                │ ws://host:8100                │
                │                               │
        ┌───────▼─────── WORKER 1 ──────┐   ┌───▼────── WORKER N ──────┐
        │  ClientConnector              │   │  ClientConnector         │
        │     ├ TerrariumRuntimeAdapter │   │     ├ …adapters…         │
        │     ├ TerrariumEventsAdapter  │   │     │                    │
        │     ├ TerrariumNodeAdapter    │   │     ▼                    │
        │     ├ TerrariumFilesAdapter   │   │  Terrarium               │
        │     ├ TerrariumSessionAdapter │   │     │                    │
        │     ├ StudioDeployAdapter     │   │     ▼                    │
        │     ├ StudioCatalogAdapter    │   │  Creatures               │
        │     ├ StudioIdentityAdapter   │   └──────────────────────────┘
        │     └ IdentityCache           │
        │        │                      │
        │        ▼                      │
        │  Terrarium                    │
        │        │                      │
        │        ▼                      │
        │  Creatures                    │
        └───────────────────────────────┘
```

Studio 仍然只呼叫單一的 `TerrariumService` Protocol。在這個 Protocol 後面，`MultiNodeTerrariumService` 會把對單一生物的操作轉到對應的節點。Studio 從來不需要 import Lab。

這台電腦和其他節點一樣也是一個節點，id 是 `_host`：生物在它上面執行，一個團隊也可以橫跨它和 worker。service 直接詢問它，不經過網路。Worker 執行同一個 `Terrarium` class，對話儲存佈局也相同；它們**主動往外連**，而不是接受連線。

`machines/node/host.py:HostNode` 持有屬於一個主機的一切：引擎、service、已連線的 worker，以及它們對話的副本。沒有帳號的伺服器只有一個。啟用[使用者帳號](../guides/authentication.md#第-4-層使用者帳號)時每個帳號有自己的，彼此不共用任何東西。設定 → **電腦** 的開關和 `--mode lab-host` 為所有帳號的 worker 開啟同一個位址；worker 出示的 token 決定它加入哪一個主機。

### 兩種放行方式

worker 連上來時出示下面兩樣之一：

- **通行碼**，一個帳號的所有 worker 共用。知道它的人就能加入，所以只有實驗室的連接埠接受它，也就是在使用者自己的網路裡。
- **自己的金鑰**，來自[配對](../guides/laboratory.md#讓別的網路的電腦加入)。worker 產生一對 Ed25519 金鑰，私鑰留在它資料夾的 `joined.json`，主機把公鑰跟帳號一起存在 `remote-access/machines.json`。拿到那個檔案的副本也進不來。

配對走 HTTPS：worker 傳配對碼、自己的名稱和公鑰，兩邊顯示一個數字，主機這邊有人按了允許，worker 就拿到配對 id 和主機的公鑰。

兩把金鑰本身都不會傳出去。每次連線時，兩邊各簽一封信，裡面有位址和雙方各出的一個隨機數：

```
worker                                      host
  HELLO  pairing id, number of the worker  ->
  <-  prove: number and signature of the host
  (is it the host this worker was paired with?)
  proof: signature of the worker           ->
                                            (is the pairing known, does the key fit?)
  <-  WELCOME, or REJECT "removed"
```

主機先簽。位址換了的 worker 因此在簽任何東西之前，就知道回應的是同一台主機；撿到 tunnel 舊位址的陌生人學不到能用的東西。把信原封不動轉給真的主機也沒用：主機簽的是自己的位址，跟 worker 去的那個不一樣。worker 被經過驗證的主機告知已移除後，就不再詢問，等新的配對。

配對過的 worker 從 `api/remote_access` 的入口進來，路徑是 `/pair-machine/line`。那個入口只回應它們的三個路徑，其他一律拒絕。

### 透過使用者的 SSH

[用 SSH 加入的伺服器](../guides/laboratory.md#加入一台用-ssh-連得到的伺服器)也是配對過的 worker，差別是主機會自己連過去。使用者自己的 `ssh` 開一個 process，在那裡跑一個 Python，之後的事都靠它：查看環境、安裝，接著傳 laboratory 的資料。

- **配對**不用比對數字：能登入的人就能替這台伺服器擔保。金鑰由主機產生，私鑰經由 SSH 連線寫進 `joined.json`，只有那個使用者讀得到。
- **worker 不開任何連接埠。** 它在一個 socket 檔案旁等待，那個檔案放在新建的資料夾裡，只有它的使用者進得去。這個資料夾不放在家目錄，因為家目錄可能是不支援 socket 的網路磁碟：先用暫存資料夾，不行才用這次登入專屬的那個（`XDG_RUNTIME_DIR`，最後一個登入結束時就會消失）。檔案不見時會再建一個。路徑寫在它自己資料夾的 `meeting.json`。`ssh` 啟動的程式在這個檔案和主機之間搬資料，領先對方最多 8 MB。接著雙方照上面的方式證明自己的金鑰。
- **連線隨時可以斷。** worker 繼續工作，等下一條連線來取代前一條。
- **好幾台電腦共用一個家目錄時：** `meeting.json` 記著 worker 在哪一台電腦上跑，worker 每 20 秒在裡面把數字加一。只要數字還在增加，就不會啟動第二個 worker；主機會經由登入的那台連到那台電腦。這不靠網路磁碟的鎖和時鐘：想知道的一方用自己的時鐘看 70 秒，看數字有沒有動。失聯過的 worker 回來時，發現檔案裡已經換成另一個，就會自己結束。這裡的 KT 也用同樣的方式，在 `ssh-machines-kept.json` 裡說明連線由它負責（`utils/process/claim.py`）。

只有最後這一步會轉發連接埠（`ssh -W`）。只有一台電腦的伺服器就算禁止轉發也能加入；主機是 Windows 時，用內建的 `ssh` 就夠了。程式在 `machines/by_ssh/`，建立在 `hypha/` 之上。

## 為什麼用 WebSocket

Lab 的傳輸層是純粹的 WebSocket（生產環境用 `wss://`），不是 gRPC、不是原始 TCP、也不是 QUIC。三個原因：

1. **它能不變樣地穿越 Cloudflare / nginx / 公司 proxy**。單一一個 TCP/443 跳躍就承載整個協定。不必設防火牆規則、也不必另開 signalling 通道。
2. **瀏覽器會講這個。** Studio 的網頁 UI 與 worker client 使用同一套線路格式與同一套 envelope codec。
3. **它是雙向且訊息成幀的。** L2 envelope 一對一地坐在 WebSocket 的二進位 frame 裡；我們不需要在 byte stream 上重新發明訊息邊界。

設計並不依賴 WebSocket：[傳輸層](#四個層級)是一個小 Protocol，`InProcTransport` 也實作它（每個測試都會用）。換成 QUIC 或 Unix socket 只需要寫一份新的 `laboratory/_internal/transport_*.py`。

## 封包系統

兩個 Lab 節點之間的每一個 byte 都被框成一個 **envelope**（信封）。envelope 是自訂的（不是 protobuf、不是 gRPC），原因很具體：我們需要承載原始二進位 payload（檔案 bundle、對話事件 blob、tokenizer 狀態），而不要被 flat msgpack 設計強制做的 base64 膨脹。

### 線路格式（L2）

```
+------------------ envelope on the wire ------------------+
| 4 bytes  big-endian uint32        header_len             |
+----------------------------------------------------------+
| header_len bytes                  msgpack-encoded header |
|   { from, to, kind, stream_id, seq, flags,               |
|     payload_len, sig_len }                               |
+----------------------------------------------------------+
| header.payload_len bytes          raw payload            |
+----------------------------------------------------------+
| header.sig_len bytes              raw signature          |
+----------------------------------------------------------+
```

Header 是 msgpack（小、schema 彈性、快）。Payload 是任意 bytes，由 L4 codec 決定怎麼解讀。

實作請看 `src/kohakuterrarium/laboratory/_internal/envelope.py`。

### 四個層級

| 層級 | 關注點 | 關鍵檔案 |
|------|---------|-----------|
| **L1** Transport | 節點之間的 byte stream（WebSocket 或 process 內） | `laboratory/_internal/transport/ws.py`, `laboratory/_internal/transport/inproc.py` |
| **L2** Envelope | 成幀、route metadata、簽章 | `laboratory/_internal/envelope.py` |
| **L3** Connection | handshake、heartbeat、定址、成員管理 | `laboratory/_internal/host.py`, `laboratory/_internal/client.py`, `laboratory/_internal/protocol.py` |
| **L4** Verbs | 使用者可見的傳遞原語 + APP 命名空間 | `laboratory/verbs.py` (`Channel`, `Topic`), `laboratory/_internal/app/` (`AppMessage`) |

### Envelope 種類

| Kind | 用途 |
|------|---------|
| `SEND` | 點對點傳遞（L4 `Channel.send`），在訂閱者之間做負載平衡 |
| `BROADCAST` | pub-sub 扇出（L4 `Topic.publish`），每個訂閱者都收到一份 |
| `APP` | 結構化的應用訊息：`{namespace, type, body}`，可選擇做 request/response 配對 |
| `ACK` | 對需要 ack 的 `SEND` 的確認 |
| `HELLO` / `WELCOME` / `HEARTBEAT` | 連線生命週期 |
| `CONTROL` | 框架內部（subscribe、register_creature、…） |

Studio 與 Terrarium 透過線路做的事情幾乎都是 **APP** envelope。APP 帶著 namespace（例如 `terrarium.runtime`、`studio.identity`、`terrarium.session.sync`）、type（namespace 裡的動詞）、以及一個 msgpack body。兩端各自註冊 namespace 的*擴充 handler*；雙方唯一要達成共識的就是 dispatch 表。

如果請求的 namespace 或 type 在接收方不存在，接收方會立即回覆，呼叫方得到 `ServiceNotAvailableError`（HTTP 502）。這個回覆不會被記住：稍後才註冊的 handler 可以處理下一個請求。沒有 request id 的訊息永遠不會得到回覆。

其他得不到結果的請求也會在逾時之前結束，各自拋出 `RequestEndedError` 的子類別（HTTP 502）：handler 拋出例外時是 `RequestFailedError`，它只說明是哪個操作，traceback 留在出錯節點的 log 裡；對方節點離線或中途離開時是 `RequestAbortedError`；worker 向另一個 worker 請求只有主機才能請求的內容時是 `RequestRefusedError`。

`GET /api/nodes` 會在 worker 的 `unreachable` 狀態旁給出原因；`GET /api/sessions/active` 的回應標頭 `X-KT-Unanswered-Nodes` 會列出沒有回覆的 worker，它們的對話依最後已知的狀態顯示。

## 目標一：在 Studio 看來只有一套系統

Studio 永遠不需要知道一隻生物住在 process 內還是遠端電腦上。`TerrariumService` Protocol（`src/kohakuterrarium/terrarium/service/service.py`）有 `add_creature`、`list_creatures`、`chat`、`connect` 之類的方法。三個實作滿足它：

- `LocalTerrariumService`：直接呼叫 process 內的 Terrarium。
- `RemoteTerrariumService`：把參數封裝成 `terrarium.runtime` 上的 APP 請求送出去、解開回應。每個已連線 worker 對應一個實例。
- `MultiNodeTerrariumService`：同時持有一個 `LocalTerrariumService` 與每個 worker 一份的 `RemoteTerrariumService`，依 `creature_id → home_node` 註冊表 route 單一生物操作、扇出全域操作。

在伺服器上，Studio 持有的一直是 composite。每一個過去呼叫 `engine.add_creature(...)` 的 Studio 方法現在改呼叫 `service.add_creature(..., on_node="worker-1")`。Studio 感覺不到中間隔著網路。

## 目標二：在 Terrarium 看來只有一個引擎

頻道與圖拓樸也是單一命名空間。worker-1 上呼叫 `send_channel("ch1", "hello")` 的生物應該要送達每個 listener，包括 worker-2 上的 listener，就好像兩隻生物住在同一個 process 裡一樣。Lab 用兩個機制達成這點：

- **跨節點 connect**（`terrarium/multi_node/channels/replication.py`）。當使用者呼叫 `service.connect(creatureA, creatureB)` 且兩隻生物住在不同 worker 時，主機會：
  1. 在兩個 worker 的圖上各加一個頻道物件。
  2. 在 sender 所在的 worker 上接 sender 的 send-side。
  3. 在 receiver 所在的 worker 上接 receiver 的 listen-side。
  4. 透過 `terrarium.broadcast` 做交叉訂閱，這樣 sender 所在 worker 上的一次本地 send 會扇出到 receiver 所在的 worker，在那裡 inject 路徑會 replay 進本地頻道 registry。
  5. 把這條連結記在 `service._cluster_links`（一個 `set[frozenset]`，元素為 `(node_id, graph_id)` 對）。
- **Output-wiring 轉發器**（`TerrariumOutputWireAdapter`）。指向其他 worker 上生物的 output-wire 目標也是經由相同的 broadcast adapter 解析。

跨節點 connect 之後，兩個 worker 的圖形成一個*叢集*（cluster），即一個橫跨電腦的邏輯多生物圖。主機的 `MultiNodeTerrariumService` 利用 cluster 集合把列舉做摺疊（`list_creatures` 顯示聯集；`list_channels` 按名稱去重），所以前端看到的是一個連通分量，即使每個 worker 各自保留自己的引擎圖。

熱插拔的運作方式相同：service 把新生物送到指定的節點。用 `group_add_node` 開出來的生物在開它的那隻所在的節點上執行，或在 `machine` 指名的已連線 worker 上執行。

孩子在別的節點時，主機檢查整張圖的規則與上限，先為它保留位置，再讓那個節點啟動它。生物的資料夾、模型選擇和建立者的外掛規則會一起送去；套件則必須已安裝在那裡。孩子有自己的引擎圖，主機把它和建立者的圖連在一起，所以不需要頻道也是同一個團隊。受限帳號只能指名有資料夾開放給它的 worker。

其他群組工具和 Drive 工具涵蓋整個圖。節點只知道自己的那一部分，所以會詢問主機（`terrarium.group`）；主機收集其他節點的部分，套用和單一節點相同的規則，再讓每個節點執行自己的那一部分。主機只替節點自己執行的生物回答。只在一個節點上的圖只在啟動生物之前詢問主機，因為另一個節點上可能正有一隻在啟動。

`/fork` 不論在哪裡輸入，也會詢問主機（`studio.fork`）。主機有每一部分的副本，所以複製的是整個團隊，新對話存在主機上。全部都在主機上的對話，則在它執行的地方複製。

任何節點上的外掛想知道它記著的對話後來怎麼樣了（例如使用者刪掉了它），也由主機回答（`studio.sessions`），因為列表在主機上。

- 變更需要的節點離線時，什麼都不會變更，回答會說明它從何時起離線；之後也不會補做。`group_send` 訊息則會等待。
- 移除一隻生物時，如果它某個孩子所在的節點離線，那個孩子會在節點回來時交給上一層的建立者。主機把這件事記在它的對話資料夾裡，所以期間重新啟動也沒關係。但如果重新啟動之後、節點回來之前，那位建立者也被移除，孩子可能就沒有建立者了。
- 你自己刪除頻道時，在線的節點會立即刪除它；離線的節點回來後再刪除，除非圖裡那時已有同名的新頻道。主機的對話資料夾裡會留一筆記錄等它回來，主機重新啟動後也有效。
- 沒有主機時，生物仍然可以變更團隊中位於自己節點的部分。
- 圖在某個節點上的部分斷開，但其他節點上的生物仍把它們連在一起時，仍然是同一個圖。
- Drive 留在被指派生物所在的節點。使用者在另一個節點上恢復對話時，它會隨對話一起過去。

## 對話：用事件同步做鏡像

### 權威寫入者 + 讀取側鏡像

每一隻執行中的生物有恰好一個**權威的** `SessionStore`（透過 KohakuVault 開的 SQLite 檔案），位於承載它的 worker 上。每個紀錄檔恰好只有一個 writer。生物產生的每一個事件都先落在那個檔案。

worker 在掛上 store 的當下，也會安裝一個 **`SessionEventTee`**（`session/sync/send.py`）。Tee 會：

1. 同步快照 store 的 `meta` 並把它當成第一則線路訊息排入佇列。
2. 訂閱 store 的 append callback。
3. 把每一個事件透過 namespace 為 `terrarium.session.sync` 的 APP 訊息（snapshot 是 type `meta`、每次 append 是 type `event`）泵送給主機。
4. 每次圖檢查點之後，傳送有變動的 `meta` key，這樣之後加入的成員和頻道在恢復時也會回來。為生物選擇的內容（模型、外掛、工具及其選項、提示詞修改、所顯示的分支）一儲存就會送出。
5. 送出每一則頻道訊息（type `channel`），編號與 worker 檔案裡的相同。送出前先詢問鏡像已有什麼。
6. 送出生物和外掛保存的狀態（type `state` 和 `state_piece`）：計時器和其他觸發器、釘選的訊息、已知檔案、計數、scratchpad、等待輪到的輸入、哪些生物被使用者停止、外部程式的對話，以及外掛用 `set_state` 和 `set_session_state` 保存的內容。`state` 表的每一列都會送出，只有 `session/store/records/state_rows.py` 裡列出的除外；被刪除的列在鏡像裡也會刪除。送出在沒有記錄等待時進行：短時間內的多次寫入合併送出，而且只送鏡像沒有的列。對話結束時，這些內容送達之後整段對話才算送完，因為恢復從鏡像讀取它們。超過 8 MiB 的值，或不是一般資料的值，留在 worker，並寫入其 log。模型讀到的對話也以同樣的方式送出（type `conversation` 和 `conversation_piece`，每列最多 48 MiB）。在別處繼續的對話會送出同樣的系統提示詞和訊息，所以供應商對它們的快取仍然有效。紀錄檔旁邊的 Drive 也以同樣的方式逐列送出（type `drives` 和 `drives_piece`）。所以電腦離線時仍能讀取 Drive，對話在哪裡恢復，Drive 就在哪裡。鏡像不會因此喚醒任何生物：只有執行這段對話的電腦才會。
7. 送出每個已結束的 sub-agent 的對話（type `runs` 和 `run_piece`），一次一小塊，而且只在沒有其他內容等待時送出。中斷的傳輸會從停下的地方繼續。

主機執行一個 **`SessionMirrorWriter`**，接收這些訊息並寫進自己的對話目錄下的**鏡像 store**（`<KT_CONFIG_DIR>/sessions/mirror/<graph_id>.kohakutr`）。鏡像是一個真實的 `SessionStore`，跟 worker 的完全一樣，只是以追加方式對著線路驅動的串流開啟。

Studio 的讀取 API（歷史、viewer、search、fork）都從鏡像讀，絕不從 worker 讀。鏡像是本地 SQLite，所以翻一萬筆事件不會每頁都做一次來回。

### 順序與耐久性

- Tee 使用每對話一個的外送 asyncio queue。事件以 append 順序送達主機。如果連線斷了，pump 會用有界 backoff 重試；事件會被緩衝，不會遺失。佇列放不下的事件會從 worker 的檔案讀出，並先於較新的事件送出。
- worker 上的圖合併或分割時，Tee 會先送出新紀錄檔裡有、而鏡像裡沒有的內容，所以每個結果圖的鏡像都有完整歷史。
- 鏡像 writer 先寫 meta key（這樣 `config_path` / `config_snapshot` 會在任何事件之前落地），然後依到達順序追加事件。每個 key 的寫入是隔離的：單一 key 失敗不會中止其他 key。
- 從鏡像目錄以外的已儲存檔案恢復的對話，會繼續鏡像到同一個檔案。`mirror/continued.json` 記錄了這些檔案，所以主機重新啟動之後也是如此。
- 啟動失敗、worker 刪除了新的紀錄檔時，它會請主機也刪除對應的鏡像。
- 對話結束時，Tee 仍會把等待中的內容送完。worker 關閉時最多為此等三秒，剩下的在下次啟動時送出：worker session 資料夾裡的 `mirrored-<worker>.json` 列出要檢查的對話，主機會回答鏡像裡已有什麼。已被刪除的鏡像不會被更動。
- 當初沒有頻道訊息的鏡像會補上一次：能送出它們的 worker 啟動時，會查看自己的對話資料夾和歷次恢復留下的檔案，完成後寫下 `.kt-channels-<worker>`。
- 完整的對話只保存在 worker 的檔案裡。歷史清單和概覽從事件重播出它。
- 如果那時對話已經屬於另一台電腦，主機會改為給出一個「部分」的 id。worker 把自己的整個檔案用這個 id 送到 `mirror/parts/`，它不出現在任何清單裡。主機把最後一筆共同紀錄之後的列作為分支附加到對話（在它執行的地方，或直接寫進檔案），然後刪除這個部分。擁有對話的電腦離線時，主機會一直等待，重新啟動後也是如此。
- 合併吸收了一段對話時，它的鏡像會被關閉，恢復時會轉到合併後對話的鏡像，與單機相同。
- 刪除對話時，主機會刪除它的鏡像，並讓 worker 刪除自己的檔案；產物只有在使用者選擇時才會刪除。worker 離線時，主機的對話資料夾裡會留一筆記錄，主機重新啟動後仍在，等 worker 重新加入時執行，先於主機詢問它在執行什麼。在此之前，主機不接收該對話的事件。
- 主機的鏡像檔案只能盡量跟上。恢復時一律以 worker 本機的檔案為準。

### 為什麼這樣設計

兩個理由說明為什麼採用事件鏡像而不是快照鏡像：

1. **即時讀取。** Studio 的歷史檢視器可以在事件抵達的那一刻顯示；不需要 polling、也不會有秒等級的最終一致性意外。
2. **斷線存活。** 如果一個 worker 在對話進行到一半時離線，主機仍然擁有截至離線為止的每一個事件，Studio 持續回應歷史查詢。worker 重新連線時，Tee 先詢問鏡像已有什麼，從 worker 的檔案補上缺少的部分，再從下一個事件接著送。

取捨是一段對話同時存在於兩個地方。我們永遠把 worker 的檔案當成權威；鏡像存在是為了讀取方便，並作為我們在恢復時推回給 worker 的磁碟 image（見下）。

### 為什麼不分片 session

每隻生物/每個圖恰好一個檔案。我們考慮過把事件扇出到多個鏡像，但是否決了，因為：

- KohakuVault 的 SQLite append 已經很快（每事件約 ~50 µs）。
- 單一檔案簡化了 fork / search / viewer 的程式路徑。
- 鏡像是忠實複本；你可以 `cp` 出來在任何節點上恢復。

## 恢復：把檔案送回去

恢復跑的還是同一個 `engine.adopt_session(path)`，只是在多節點模式下，path 在主機上、引擎在 worker 上。主機橋接這個落差：

1. 使用者在「歷史」頁的**在哪台電腦上接著做**選 worker-1，繼續一段存下的對話。前端送出 `POST /api/sessions/{sid}/resume {"on_node": "worker-1"}`。
2. Route 打開鏡像檔案、checkpoint 任何在記憶體裡的寫入（`mirror.checkpoint(sid)` flush SQLite WAL）、讀出原始 bytes，並串流到 worker-1 的 `terrarium.files` adapter，scope 為 `config://resume/`。
3. 當 bytes 落到 worker 的磁碟之後，route 用剛推上去的檔案絕對路徑呼叫 worker-1 的 `terrarium.session.resume` adapter。
4. Worker 的 adapter 呼叫 `engine.adopt_session(local_path)`，它讀取 meta、分派到單生物（`_resume_agent_into_engine`）或多生物（`_resume_terrarium_into_engine`）重建、附上 store，並啟動每一隻被 adopt 的生物。
5. Worker 的 `WorkerSessionAttacher` 安裝新的 `SessionEventTee`；被恢復的生物產生的後續事件會流回主機的鏡像，就好像它們本來就是在那裡生成的一樣。

### 為什麼 meta 裡要存一份 config 快照

對 recipe 定義的生物，worker 可以呼叫 `Agent.from_path(...)`，因為 recipe 資料夾在 worker 的檔案系統上是存在的。但是 inline 開出來的生物（SDK 情境，以及使用者用 `--home-dir` 隔離 worker 磁碟的 recipe）通常在這台電腦上沒有資料夾可以載入。為了讓那些生物可以在任何節點恢復，worker 的 `_ensure_store_meta`（`src/kohakuterrarium/machines/answers/_worker_session.py`）透過 `pack_agent_config` 擷取完整的 `AgentConfig` 並存在 `meta["config_snapshot"]` 下。對話的圖清單替每隻生物保存同樣的內容，恢復時照它重建。只有沒有清單的對話，才在 folder 存在時用 `config_path`，否則用快照（`session/resume/resume.py::_rebuild_agent`）。

### 單生物 resume

對單一 worker 上的一隻生物：

```
host: read mirror bytes
host: terrarium.files.write_stream → worker (config://resume/<sid>.kohakutr)
host: terrarium.session.resume(path) → worker
worker: engine.adopt_session(path)
        → resume_into_engine → _resume_agent_into_engine
        → resume_agent_async (reads meta, rebuilds Agent, injects saved
          conversation + memory + triggers, attaches store)
        → add_creature(rebuilt_creature)
        → attach_session(graph_id, store)
worker: WorkerSessionAttacher.attach(creature_id)
        → installs SessionEventTee for future events
host: register session in _meta; respond with the synthesized Session handle
```

### 多生物圖 resume

對一個橫跨多個 worker 的 cluster（每個 worker 承載 cluster 連通分量的一部分），使用者傳入一份 `members` 清單：

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

Route：

1. 驗證每一個指定的 worker 都已連線（避免推到某些 worker 後在其他 worker 上失敗，留下半個恢復完成的 cluster）。
2. 對每個 member：對該 member 的 `(sid, on_node)` 跑單生物恢復流程。
3. 在每個 member 都恢復之後，**對 cluster meta 編碼的每一條跨節點連結重新發出 `service.connect`**，讓 `_cluster_links` 被重新填回，頻道送出的扇出與關閉前完全一樣。
4. 回傳帶有 `cluster_members` 的合併 `Session` handle。

Cluster member 清單在 `stop_session` 時被持久化到每個 member 的鏡像 meta，所以 cluster 可以從任何一個 member 的存檔自動被探索出來（route 在省略 `members` 時就會這麼做）。

最後一隻生物被移除的對話不再是 member：它的檔案在 worker 上和鏡像裡都寫入 `removed_at`，並保留原有的 `cluster_members`。對話索引把它列在它指名的團隊底下，恢復時不會啟動它；這段對話再有生物時，這個 key 就清掉。沒有這個 key 的檔案，如果最後一筆團隊變更記的是移除最後一隻生物，索引第一次查看時會補上。

`tests/e2e/machines/test_journey.py` 從頭到尾跑一遍這個流程。

### 執行期的拓樸變更

套用 recipe 之後，使用者或特權工具加入或移除的東西，會在每次變更後連同整張圖一起寫進對話的圖清單，恢復時照它重建。見[即時圖清單](impl-notes/graph-and-sessions.md)。

### 各種情況下恢復會怎麼做

| 情況 | 會發生什麼 |
|----------|--------|
| 一個 worker 上的一隻生物 | 上面的流程 |
| 一個節點上的一份配方，不論幾隻生物 | 那個節點用 `_resume_terrarium_into_engine` 重建自己的圖 |
| 跨好幾個 worker 的團隊 | 每個 worker 重建自己的圖，主機把它們接起來 |
| 團隊有一台電腦離線 | 其他成員先恢復，它的生物等電腦回來後加入 |
| 請求指定的 worker 離線 | 回 404 並附上該 worker 的名稱；重連它或指定另一個 |

配方檔沒有欄位指定單一生物的節點：整份配方跑在你選的那一個節點上。跨好幾個節點的團隊用 `add_creature(on_node=…)` 和 `service.connect` 組起來，或在頁面上操作。

## 電腦離線時

斷線的 worker 會繼續跑它上面的生物，也會自己重新加入。在那之前，主機記得它正在跑什麼。[使用指南](../guides/laboratory.md#電腦離線時)講使用者看到什麼，這裡講節點做什麼：

- 它的生物、id 和對話仍然屬於它。別的 worker 如果回報同樣的名稱，會被忽略，新生物會拿到別的 id。
- 跨到那台電腦的團隊，在它回來後立刻又是一個團隊。如果它的 process 或主機重新啟動過，主機會在那台電腦上把執行中團隊缺少的部分恢復起來。
- 期間記下的內容會送進主機的鏡像。
- `group_status` 仍然列出它的生物：顯示最後已知的狀態，並附上離線時間。其他群組工具不會做需要那台電腦的變更，並說明原因；下一點是例外。
- 它的生物和頻道可以被移除、生物可以被停掉，由你或另一隻生物操作；另一隻生物也可以暫停或強制停止它們。這些對團隊立即生效；實際動作要等 worker 回來才做，主機重新啟動過也一樣。如果是另一隻生物要求的，而你在這期間把那隻設成特權生物，就不會動它；之後重新恢復過對話的生物也不會再被停掉。還在等那台電腦的停止，可以用啟動來取消；暫停可以用繼續來取消。除此之外，啟動和繼續都需要那台電腦在線上。
- 它的對話可以整段停止或結束。在其他電腦上的部分立即停止，在這台上的部分等它回來才停，主機重新啟動過也一樣。在那之前，這段對話會標示**回來後就會停止**或**回來後就會結束**；按**繼續執行**、啟動其中一隻生物，或在另一台電腦上恢復它，都能取消。
- 團隊其他部分繼續工作時，以及在關係圖裡，它的生物以灰色留著，標示從什麼時候離線，以及有什麼在等它。停止、啟動、移除的操作和其他生物一樣。關係圖上不顯示它們的輸出接到哪裡。
- 即使離線的是團隊第一部分所在的那台電腦，團隊的 id、名稱和在清單裡的位置也不變。聊天、頻道和關係圖顯示其餘部分，照常可以改名、停止。`GET /api/lab/status` 的 `going_on` 列出這些團隊的 id。期間改的名稱、筆記和你在頻道裡標為「決定」的訊息，在那台電腦回來後送到。
- 團隊的頻道照常可用，即使團隊最初是在離線那台電腦上建立的：其他生物繼續讀寫，你也能新增、修改、刪除頻道。
- 你拆開的生物，在電腦或主機回來後仍然是拆開的。
- 在瀏覽器和 ktui 裡打開這類生物的對話，會顯示主機鏡像裡已經有的內容，並標示截至什麼時間。鏡像裡沒有的部分，等那台電腦回來後顯示。
- 它的[珍珠](../guides/canvas.md)和這段對話的記憶筆記，也可以從鏡像讀取，重新整理頁面之後也一樣。你修改的文字先留在瀏覽器裡，那台電腦回來後才存。筆記要等它回來才能改；Drive、外掛，以及留給之後對話的筆記只存在 worker 上。
- sub-agent 的對話也能從鏡像讀。它在 sub-agent 結束後傳一次，而且排在最後，線路慢時可能要等一下；沒來得及傳到的，等那台電腦回來後顯示。舊版 KohakuTerrarium 的 worker 不會傳。
- 要送給它上面生物的頻道訊息、`group_send` 訊息和接線輸出，在送出方的電腦上等，等它回來後按順序送達，各一次。等多久都可以，而且存在磁碟上，送出方重新啟動也不會遺失；重啟後，直接訊息和接線輸出會在送出方的對話恢復後繼續送。重新啟動後、其他電腦還沒重新開始收聽時，生物在頻道裡說的話也這樣等。接收方被移除或不再收聽時，會告訴送出方。`group_status` 讓生物看到有幾則訊息在等、是要給誰的。
- 存下的對話清單裡，在那台電腦上跑的標為 `電腦離線`。worker 回來後它們恢復執行，即使期間它的 process 重新啟動過。每一段恢復完成前，頁面會寫正在恢復，`GET /api/lab/status` 的 `returning` 也會列出它。因此中斷一輪的生物，保留已經回答的內容，等你按**繼續**。如果主機也重新啟動過，這種生物和主機上的一樣自己接著做；但 worker 當掉或斷電的情況，仍然要你按**繼續**。你之前停掉的仍然是停的。`kt serve start --no-resume` 兩種自動恢復都關掉。
- 沒能恢復的對話會說明原因：在首頁和歷史裡，團隊裡的生物還會在關係圖和它的聊天裡顯示（`沒能恢復`）。可能自己會過去的問題（連線中斷、檔案還開著），會在 5 秒、15 秒、1 分、3 分、10 分鐘後各再試一次，頁面寫下次嘗試的時間。資料夾不見、檔案損壞，或每次都失敗的，等你處理。`重試` 立刻恢復，中斷的那一輪照上面的規則接著做或等你按**繼續**。`略過` 保持原樣，之後仍然可以從歷史恢復。這段期間傳給這隻生物的訊息會等它。

worker 也可能卡住，或網路沒斷但沒有回應。大約一個半心跳（7.5 秒）沒有任何動靜後，正在讀它上面生物的操作會以 "machine 'worker-1' does not answer" 結束。worker 傳來的任何內容都算有動靜，所以慢速線路上的大量回應會繼續等。

只是回得慢的 worker 不會拖住其他電腦。清單、關係圖、頻道和團隊聊天馬上打開，先顯示它上次回報的內容，回答到了新內容就跟著出現。20 秒沒有回應時，名字旁邊寫 `上次得知的狀態`。只有非要那台電腦不可的操作才等它。

傳給卡住或離線的 worker 上生物或頻道的內容不會遺失。畫面會提示訊息正在等；worker 恢復回應或回來後，訊息按順序送出、各一次，即使你已經關掉頁面也一樣。worker 離線時，聊天頁把它的生物標示為 `離線`，你的訊息顯示在輸入框上方，可以收回。在發現它離線之前回答過的問題同樣會等，而且比之後寫的訊息先生效。還沒回答的問題可以馬上回答，瀏覽器和終端機都行：主機保存你的回答，問題上寫明回答正在等，在 worker 回來之前可以收回。這類問題也留在**等你決定**和各處的通知數字裡，並註明是離線的那台電腦。對話改在另一台 worker 上繼續時，訊息送到那裡。訊息會一直在主機上等，主機重新啟動也不會遺失，聊天頁顯示從什麼時候開始等。訊息以送出當下你帳號的權限送出；刪除對話時，等待中的訊息一起刪掉。舊版 KohakuTerrarium 的 worker 在卡住時沒送到的內容會遺失。

不必一直等它：把它的對話在另一台已連線的 worker 上恢復就行。從那時起，這段對話屬於那台 worker，或主機。原本的 worker 回來後停下自己那一份，並寫進自己的 log。它在離線期間自己做的事，成為同一段對話裡的一個分支；即使它的 process 中途結束過，或這段對話那時已經停了，也一樣：

- 如果 worker 是回答到一半時離線的，你的問題下面有一行字（`bay 正在回答這則訊息時離線了。`），直到有了答案或講了別的為止。不想等的話，在瀏覽器按**在這裡重新回答**，終端機打 `/regen`。
- 對話已經在別處繼續時，顯示的仍是別處那一支。分開的地方有一行字說明發生了什麼（`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`），可以切到另一支再切回來：瀏覽器按**顯示**和**返回**，終端機用那一行寫的 `/branch`。
- 在主機的終端機裡，`kt resume` 也會列出 worker 上的對話和所在電腦，並在那台上恢復。worker 離線時它會告訴你。`kt resume NAME --here` 改在主機上繼續，並用一行字註明原本在哪一台 worker。
- 之後沒有人講過話的話，對話直接接著 worker 做的內容繼續，前面同樣有那一行字。
- 每次離線各有自己的一行字和分支，每隻生物分開記。只跑團隊一部分的 worker，只帶回它自己那幾隻生物的對話。
- 圖片和珍珠一起帶回來，sub-agent 的對話稍後跟上。生物改過的檔案留在 worker 的資料夾裡，分支結尾有一則說明告訴生物這件事。它的 Drive 和記憶在這期間的變化留在那台 worker 的檔案裡。

如果對話在離線期間和別的對話合併過或拆開過，就沒有單一一段對話可以加分支。那些內容另外存成一段用 worker 命名的對話（`會議記錄 (worker-1)`），舊版 KohakuTerrarium 的 worker 也是如此。你刪掉的對話不會留下任何內容。

主機重新啟動後情形幾乎一樣。主機在紀錄資料夾裡記著哪些對話在哪台電腦上跑，以及每台電腦最後在線的時間，所以那時離線的 worker 照原樣顯示：生物仍在原本的團隊裡，標著同一個離線時間。主機是突然中斷的話，這個時間最多可能早五分鐘。每個重新連上的 worker 都會被問它正在跑哪些對話、和其他電腦共用哪些頻道。主機自己的對話恢復時重新加入團隊。存下的對話仍然註明屬於哪個 worker，所以兩份同時在跑時，另一份停下來，它自己做的事同樣成為分支。

## 身分：先用自己的

LLM 憑證屬於每個 process，不是整個叢集共用的。預設**先用自己的**：

1. Worker 的 `IdentityCache.sync_api_key(provider)` 首先讀 worker 自己的 `<KT_CONFIG_DIR>/api_keys.yaml` 與供應商環境變數。
2. 只在 miss 時才透過 `studio.identity` 詢問主機。主機只在為該 worker 啟動生物、套用 recipe 或切換模型期間借出該模型的登入。
3. Codex OAuth token（`<KT_CONFIG_DIR>/codex-auth.json`）也一樣：先 local、後 host。主機只借出 access token，自己保留 refresh token，因此登入只由主機更新。

`--home-dir` 選項（`kt serve`、`kt lab-client`）會設定 `KT_CONFIG_DIR`，所以每個 worker 都可以在磁碟上攜帶自己獨立的憑證儲存。

在「設定」→ **供應商**裡，使用者用**管哪台電腦**：選擇正在編輯哪一個節點的憑證儲存。在選定 worker 的情況下儲存一把 key 會透過 Lab APP 把寫入動作送到該 worker 的 `StudioIdentityAdapter`，adapter 會把它持久化到 worker 本地的檔案。Codex 登入也一樣：在選定 worker 的情況下按 Codex 的**登入**會*在該 worker 上*跑 OAuth 流程，所以瀏覽器是在 worker 的電腦上開啟、產生的 token 住在 worker 的磁碟上。

## 按節點的設定

有些執行期設定是按 **執行節點** 的，而不是按 cluster。[Drive](./multi-agent/drive.md)是當前的例子，它遵循和 identity 相同的「在執行它的節點上解析」規則。

每個 worker 在它自己的 `KT_CONFIG_DIR` 下擁有自己的 `drive-settings.yaml`。一個 worker 在啟動時從*它本地的* Studio 設定解析器建構它的 `Terrarium`；host 的設定只適用於 host 上的生物。一次設定讀/寫攜帶一個 **目標節點**：

```text
user -> host Studio / API 設定（已選目標節點）
     -> Laboratory studio.settings 請求
     -> worker 端的設定轉接器讀/寫那個 worker 的 config home
```

因為套件安裝是按節點的，*可用* 註冊項的集合是節點特定的：設定 UI 必須拉取目標 worker 的目錄，絕不假設 host 的。套用一次變更會 route 到那個 worker，然後要麼重新設定它的活 Terrarium，要麼回傳 `restart_required`——host 從不直接編輯 worker 的檔案，也從不假裝 host 安裝的註冊程式碼在遠端存在。

兩條從 Lab 設計的其餘部分延續下來的不變式：

- **`DriveRuntimeSpec` 僅在 process 內。** 它持有活的註冊項實例，所以它絕不上線傳輸。Laboratory 傳輸可序列化的註冊項 **名稱 + 選項 + 執行期設定**，worker 把它們解析成它自己的 spec——和 identity 的 local-first 憑證解析同一套路。
- **`TerrariumService` 仍是唯一的執行期控制介面。** Drive 記錄操作 route 到擁有該圖的 worker，正如 `chat` 和 `connect`；host 的鏡像事件副本是唯讀的，絕不是可寫的 Drive 權威。

## Files、deployment 與 sandboxing

- **`terrarium.files`**：透過 Lab APP 做 scope 受限的檔案 IO。五個 scope：`workspace://<creature>`、`memory://<creature>`、`package://<name>`、`recipe://<id>`、`config://`。對 >512 KB 的 payload 做串流讀寫；冪等的 atomic commit（被 adopt 的 SessionStore 持有著開啟的目標檔案不會被重寫，見 `_op_write_commit`）。
- **`studio.deploy`**：`push_creature_bundle`：走訪生物資料夾、計算每個檔案的 SHA、透過 `terrarium.files` 推送、atomic rename 到 `recipe://<name>/...`。重新推送透過 hash 檢查做冪等，所以已經有 recipe 的 worker 不會重新下載。改動過的檔案，或同名的另一個 recipe，會放進旁邊獨立的資料夾。
- **`terrarium.node`**：節點操作。Studio 以名稱呼叫，在生物所在的節點上執行，本機引擎與 worker 使用同一套程式碼：聊天、終端機、檔案讀取與監看、sub-agent 對話，以及外掛、工具和觸發器的頁面。節點離線時，其生物的 WebSocket 以代碼 1012 關閉，正透過 HTTP 給出的聊天回答以 503 結束，它為主機執行的 shell 也隨之結束。
- 路徑形式的 `add_creature("./my-creature/")` 在 worker 檔案系統看不到該路徑時會被拒絕。請先用 `studio.deploy` 推送 bundle，然後用 worker 側的 `recipe://` 路徑生成。

## 整個叢集合併顯示

使用者在網頁介面打開一段對話時，看到的是**一段**對話、**一份**生物清單，即使叢集跨了三個 worker。合併顯示發生在兩個地方：

- **清單**（`studio.sessions.cluster_fold`）。已儲存對話清單、active session 清單、執行期圖快照，全都把同一個 cluster 的 member 聯集到 primary sid 之下（字典序最小的 member sid = primary），該成員的 worker 離線時也一樣。前端不會為一個 cluster 看到 N 個分開的對話。
- **操作**（chat WebSocket、頻道、記憶、群組工具）。對單一生物的定址是經由 `_home` 註冊表解析，所以即使呼叫者用名字定址，`chat` 與 `inject_input` 也能抵達正確的 worker。

## 詞彙速查

| 詞 | 意思 |
|------|---------|
| **Lab / Laboratory** | `kohakuterrarium.laboratory` 套件；網路層。 |
| **Host / 主機** | 別的電腦加入的那台伺服器。擁有 Studio + `HostEngine`，自己也作為節點 `_host` 執行生物。 |
| **Worker / 工作節點** | 執行 `kt lab-client` 的 process。承載生物，透過 Lab adapter 暴露它們。 |
| **Node / 節點** | 主機或 worker：任何說 Lab 協定的人。以 `node_id`（`_host` 或 client 的 `--name`）定址。 |
| **Adapter / 轉接器** | 實作一個或多個 APP namespace 的 class（例如 `TerrariumRuntimeAdapter` 服務 `terrarium.runtime` namespace）。 |
| **`TerrariumService`** | Studio 呼叫的 Protocol。三個實作：`Local`、`Remote`、`MultiNode`。 |
| **Cluster / 叢集** | 一組跨節點連線的圖。記錄在 `MultiNodeTerrariumService._cluster_links`。從使用者觀點看是一個邏輯對話。 |
| **Mirror / 鏡像** | 主機側的 worker session 檔案複本，由 `SessionEventTee` → `SessionMirrorWriter` 填充。所有讀取 API 的來源。 |
| **Cluster fold / Cluster 摺疊** | 對 `_cluster_links` 做 union-find，把每個 member sid 對映到 cluster 的 primary sid；前端列舉或定址 cluster 時到處都用。 |

## 延伸閱讀

- [使用多台電腦](../guides/laboratory.md)：怎麼實際跑起來。
- [對話和接著做](../guides/sessions.md)：單節點下的持久化基礎。
- [生態瓶](./multi-agent/terrarium.md)：Lab 包覆的引擎。

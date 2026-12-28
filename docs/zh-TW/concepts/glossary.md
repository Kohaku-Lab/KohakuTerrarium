---
title: 詞彙表
summary: 文件裡用到的術語的白話解釋。
tags:
  - concepts
  - glossary
  - reference
---

# 詞彙表

這一頁是給你在文件中間看到某個詞卡住時的查找表。每一條都指向完整的概念文件。

## Creature / 生物

一個獨立的 agent。KohakuTerrarium 最基本的單位。一隻生物有控制器、工具、觸發器、(通常有的) sub-agent、輸入、輸出、對話、以及選用的外掛。它可以單獨執行，也可以放進生態瓶裡。完整說明：[什麼是 agent](foundations/what-is-an-agent.md)。

## Controller / 控制器

生物內部的推理迴圈。從事件佇列取事件、請 LLM 回應、派發回傳的工具與 sub-agent 呼叫、把它們的結果當成新事件餵回去、決定是否繼續。LLM 是大腦，控制器是讓它持續做事的那層迴圈。完整說明：[控制器](modules/controller.md)。

## Input / 輸入

外界把使用者訊息交給生物的方式。實際上就是一種特殊的觸發器，標記為 `user_input` 的那種。內建的有 CLI、TUI、以及 `none` (純觸發器驅動的生物)；音訊/ASR 由 opt-in 的自訂模組提供。完整說明：[輸入](modules/input.md)。

## Trigger / 觸發器

任何不需要使用者輸入就可以把控制器叫醒的東西。計時器、idle 偵測、webhook、頻道 listener、監控條件都是觸發器。每個觸發器會把 `TriggerEvent` 推到生物的事件佇列。完整說明：[觸發器](modules/trigger.md)。

## Output / 輸出

生物向外界說話的方式。一個 router 接收控制器產生的一切 (文字 chunk、工具活動、token 用量)，然後分發到一個或多個 sink：stdout、TTS、Discord、檔案。完整說明：[輸出](modules/output.md)。

## Tool / 工具

LLM 可以帶參數呼叫的具名能力。shell 指令、檔案編輯、網頁搜尋。工具也可以是訊息匯流排、狀態 handle、或一個巢狀 agent，框架不管呼叫之後背後做什麼。完整說明：[工具](modules/tool.md)。

## Sub-agent

父生物為了一件範圍明確的任務開出來的巢狀生物。有自己的 context、(通常) 是父 agent 工具的子集。概念上也是一種工具：從 LLM 的角度看，呼叫 sub-agent 和呼叫任何工具沒有兩樣。完整說明：[sub-agent](modules/sub-agent.md)。

## TriggerEvent

所有外部訊號抵達生物時共用的那一個信封。使用者輸入、計時器觸發、工具完成、頻道訊息、sub-agent 輸出，全部都變成 `TriggerEvent(type=..., content=..., ...)`。一個信封、一條程式碼路徑。完整說明：[組合一個 agent](foundations/composing-an-agent.md)。

## Channel / 頻道

具名的廣播管道。每一個訂閱者都會收到任何送出的訊息；[圖](#graph--圖)層級沒有 queue / consume 的語意。頻道活在生物的私有對話或圖的共用 environment 裡。一個 `send_channel` 工具加上 `ChannelTrigger` 就是跨生物通訊的方式。完整說明：[頻道](modules/channel.md)。

## Output wiring / 輸出接線

框架層級的設定，把生物輪次結束的輸出自動送到指定的目標。在生物設定裡用 `output_wiring:` 宣告；每一輪結束時，框架把一個 `creature_output` TriggerEvent 直接推進指定的目標生物的事件佇列。不需要呼叫 `send_channel`、也不經過頻道，它走的是和其他觸發器一樣的事件路徑。**確定性的 pipeline 邊**用輸出接線；條件性、廣播、觀察類的流量留給頻道。完整說明：[生態瓶使用指南：輸出接線](../guides/terrariums.md#輸出接線)。

## creature_output (事件型別)

框架在每個 `output_wiring` entry 的一輪結束時發出的 TriggerEvent 型別。context 帶著 `source`、`target`、`with_content`、`source_event_type`、以及每個來源生物獨立累加的 `turn_index`；來源沒有完成那一輪、或一句話也沒說時，另有一個 `note`。目標生物上註冊的外掛會透過正常的 `on_event` hook 收到它。

## Session / 對話

每隻生物的**私有**狀態：記憶、私有頻道、TUI 參照、正在跑的 job 的 store。序列化到 `.kohakutr` 檔案。一個生物實例對應一段對話。完整說明：[對話與環境](modules/session-and-environment.md)。

## Environment / 環境

整個生態瓶**共享**的狀態：共用頻道 registry 加上選用的共用 context dict。生物預設私有、共享需明確 opt-in，它們只看得到自己明確 listen 的共用頻道。完整說明：[對話與環境](modules/session-and-environment.md)。

## Memory / 記憶

生物的筆記：用 `memory` 工具寫下、有名字的短文字。舊訊息被摘要時，筆記不會被改寫：原文跟在摘要後面，合計大約 2,000 個 token 為止；放不下的只附開頭，或只列名稱和第一行，需要時再讀。你可以在「記憶」面板或用 `/memory` 查看和修改。筆記屬於一段對話；*團隊*筆記由一個圖的所有生物共用，*保留*的筆記在以後的對話也有，通常是同一個專案資料夾裡的。完整說明：[歷史與壓縮](modules/history-and-compaction.md#生物的記憶)。

## Slip / 紙條

放在某則訊息旁邊、只給模型看的文字，你看到的對話裡不會出現。KT 用紙條告訴生物你改了哪則筆記、幾則訊息是分別傳送的、「立即傳送」打斷了哪項工作，或你現在從聊天應用寫過來；外掛用 `PluginContext.add_slip()` 加入。

## Plugin / 外掛

修改模組之間**連接方式**的程式碼，而不是 fork 某個模組。只有一個 `BasePlugin` 類別：它掛在 `pre_llm_call`、`post_tool_execute` 這類 hook 上，也可以為系統提示詞貢獻內容。`pre_*` hook 可以拋 `PluginBlockError` 來中止操作。完整說明：[外掛](modules/plugin.md)。

## Skill mode / Skill 模式

設定旋鈕 (`tool_doc_mode: brief | standard | full`)，決定系統提示詞要不要一開始就放上完整的工具說明 (`full`，比較大)，或只放名字加一行描述，附上 (`standard`) 或不附 (`brief`) 簡短指引，等 agent 需要時用 `info` 查看。純粹的取捨；其他行為沒變。完整說明：[提示詞組合](impl-notes/prompt-aggregation.md)。

## Framework commands / 框架指令

LLM 在一輪中可以發出的行內指示，用來和框架溝通而不發動一次完整的工具 round-trip。它們和工具呼叫**用同一套語法家族**：生物設定的 `tool_format` (bracket / XML / native) 是哪一種，它們就長什麼樣。「指令」這個詞指的是**意圖** (和框架對話，而不是執行工具)，不是說它有另一套語法。

`tool_format: bracket` 時如下（`native` 的生物用的是 `info` 與 `skill` 工具）：

- `[/info]工具或 sub-agent 名[info/]`：按需載入某個工具或 sub-agent 的完整文件。
- `[/read_job]job_id[read_job/]`：讀取執行中或已完成的背景 job 輸出 (body 支援 `--lines N` 與 `--offset M` 選項)。
- `[/jobs][jobs/]`：列出目前正在執行的背景 job (附 id)。
- `[/wait]job_id[wait/]`：阻塞目前這一輪直到某個背景 job 完成。

指令名和工具名共用命名空間；「讀取 job 輸出」之所以叫 `read_job` 而不是 `read`，是為了避免和 `read` 檔案讀取工具撞名。

## Studio

[Terrarium](#terrarium--生態瓶) 引擎之上的管理框架。一個 Python class（`kohakuterrarium.Studio`），透過六個命名空間（`catalog`、`identity`、`sessions`、`persistence`、`editors`、`attach`）暴露每個 UI 與自動化腳本本來都得自己重做的事：套件搜尋、LLM 設定檔與 API key、執行中對話的生命週期、存下的對話的恢復 / fork / export、工作區生物 / 模組 CRUD、attach policy 公告。網頁介面、桌面 app、`kt` CLI 與你自己的 Python 程式碼都交給 Studio 做，各自是接在它上面的一層 adapter。完整說明：[Studio](studio.md)。網頁上叫 **Studio** 的那一頁，是[養自己的生物、改它](../guides/raising-creatures.md)的地方。

## Terrarium / 生態瓶

托管 process 內所有執行中生物的執行期引擎。一隻獨立 agent 就是引擎裡的只有一隻生物的[圖](#graph--圖)；多生物團隊則是用頻道連起來的連通圖。引擎擁有生物 CRUD、channel CRUD、輸出接線、[熱插拔](#hot-plug--熱插拔)、以及在圖變更時跟著走的拓樸 + 對話記帳（[自動分裂 / 自動合併](#auto-split--auto-merge--自動分裂--自動合併)）。它**不**執行 LLM、也沒有自己的推理迴圈，那些都活在生物裡。它**真正決定**的是結構：哪些生物共享一個連通分量、哪段對話儲存撐住哪個圖、每一輪結束的輸出該送往何處。生物不知道自己在生態瓶裡；同樣的設定仍然可以獨立執行。完整說明：[生態瓶](multi-agent/terrarium.md)。

## Recipe / 配方

把一個全新的 [Terrarium](#terrarium--生態瓶) 引擎填入特定多生物設定的 YAML 設定檔。引擎本身永遠存在；配方只是「加入這些生物、宣告這些頻道、接好這些邊、可選地把一隻提升為 [root](#root--root-關鍵字)」的指令序列。存下的對話有自己的圖與設定：恢復時不會重新讀取配方，所以配方的修改只影響新對話。

## Graph / 圖

[Terrarium](#terrarium--生態瓶) 引擎裡的一個連通分量：透過頻道連起來的一組生物。兩隻無關的生物各自處於不同的圖；在它們之間畫一條頻道會把兩個圖合併（並合併兩邊的對話歷史）。把兩半之間最後一條頻道拔掉則會把圖分裂（並把歷史複製到兩邊）。圖是對話的單位：同一個圖裡的生物共用同一個 `.kohakutr` 檔案。完整說明：[生態瓶](multi-agent/terrarium.md)。

## Root / Root 關鍵字

生態瓶配方裡的 `root:` 關鍵字，用來指明哪一個節點是圖中代表使用者的[特權節點](#privileged-node--特權節點)。配方載入器會把它標記為特權、開啟一條 `report_to_root` 頻道（其他每隻生物都被接線為可送往該頻道）、讓它監聽其他每一條頻道，並把它掛載為面向使用者的介面（TUI / CLI / 網頁）。「root」是設定上的慣例，不是另一種執行期型別；在執行期它就是一隻帶有標準面向使用者接線的特權節點。完整說明：[特權節點](multi-agent/privileged-node.md)。

## Privileged node / 特權節點

可以用[群組工具](#group-tools--群組工具)變更整張[圖](#graph--圖)的生物：每一隻本身不是特權的生物，以及每一條頻道。一般生物只能變更自己的團隊，也就是它開出來的生物和那些再開出來的。使用者加入的生物是特權；由另一隻生物開出來的不是，而且能開的數量有上限；配方中 [`root:`](#root--root-關鍵字) 節點與標記 `privileged: true` 的成員是特權。特權是執行期生物 handle 的屬性，與底層 agent 設定無關：同一份設定可以在某個生態瓶裡以特權身份執行、在另一個裡以非特權身份執行。完整說明：[特權節點](multi-agent/privileged-node.md)。

## Group tools / 群組工具

從內部檢查或變更一個[圖](#graph--圖)的內建工具：`group_status`、`group_send`、`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。每隻生物都有，用在自己的團隊上；[特權節點](#privileged-node--特權節點)則用在整張圖上。底下不能有生物的生物沒有 `group_add_node`。每一次變更都會發出 `EngineEvent`，讓 observer 與執行期提示詞保持同步。完整說明：[builtins 參考](../reference/builtins.md)。

## Hot-plug / 熱插拔

在執行中的 [生態瓶](#terrarium--生態瓶) 裡加入或移除生物、頻道、接線邊，**不需要重啟**。引擎處理記帳：新成員的觸發器注入與持久化綁定；被移除的成員的觸發器拆除以及任何[自動分裂](#auto-split--auto-merge--自動分裂--自動合併)。可以透過指令式 API（`Terrarium.add_creature`、`connect`、`disconnect`）或由生物呼叫的[群組工具](#group-tools--群組工具)使用。

## Bud / 芽體

在同一個[圖](#graph--圖)裡，從另一隻生物分化出來的生物。它有那隻到那一刻為止的對話、設定和筆記，之後自己往下走。完整說明：[一隻生物分化成兩隻](../guides/become-two.md)。

## Drive

有擁有者、狀態和歷史的目標，存在對話旁邊。引擎一再叫醒它的生物，直到目標達成、卡住或暫停。`/goal` 就是建一個 Drive。完整說明：[目標](../guides/goal.md)和 [Drive](multi-agent/drive.md)。

## Gems

照看你整個 KT 的生物：每天自己醒來，看得到所有專案和對話，會自己開工、寫日記，並在網頁、手機或聊天軟體上找你。完整說明：[Gems](../guides/gems.md)。

## Symbiont / 共生者

KT 外面的 agent（例如 Claude Code 或 Codex），在自己的視窗裡加入一段對話當成員，或管理 KT。完整說明：[共生者](../guides/symbionts.md)。

## Pearl / 珍珠

生物做出來、留得下來的東西：畫布上跑得起來的網頁、文件、程式碼或圖片，連同各個版本。完整說明：[畫布](../guides/canvas.md)。

## Place / 地點

生物的工具在它的 KT 以外的地方跑時，那個地方就是地點：透過 SSH 的伺服器、容器，或自己連進來的電腦。生物本身留在原處。完整說明：[在伺服器或容器裡工作](../guides/work-elsewhere.md)。

## Auto-split / Auto-merge / 自動分裂 / 自動合併

引擎對會影響連通性的拓樸變更的反應。當一次 connect 跨越兩個圖時，引擎會合併它們：聯集 environment、把兩個對話儲存複製到一個合併後的 store（meta 裡的 `parent_session_ids` 記下血脈）。當一次 disconnect 或生物 / 頻道的移除切斷了兩半之間的唯一路徑時，引擎會分裂圖，為每一邊分配新的 environment、把頻道觸發器對著新的 env 重新注入、把對話儲存複製到每一邊。所有記帳都自動完成；observer 在 `EngineEvent` 裡看到新的圖 id 出現。

## Package / 套件

一個可安裝的資料夾，裝著生物、生態瓶、自訂工具、外掛、LLM 預設集、Python 相依，並以 `kohaku.yaml` manifest 描述。透過 `kt install` 安裝到 `~/.kohakuterrarium/packages/`。在設定和 CLI 裡用 `@<pkg>/<path>` 語法參照。完整說明：[套件使用指南](../guides/packages.md)。

## kt-biome

官方的現成套件，裝著好用的生物、生態瓶和外掛，和 KT 分開，當套件安裝：拿來直接用，或在上面改。請見 [github.com/Kohaku-Lab/kt-biome](https://github.com/Kohaku-Lab/kt-biome)。

## Compose 代數

一組小運算子 (`>>` sequence、`&` parallel、`|` fallback、`*N` retry、`.iterate` async loop)，用來在 Python 裡把 agent 串成 pipeline。這只是一層人體工學糖衣，核心事實是 agent 本來就是一等公民的 async Python 值。完整說明：[compose 代數](python-native/composition-algebra.md)。

## MCP

Model Context Protocol，一個把工具提供給 LLM 的外部協定。KohakuTerrarium 透過 stdio、streamable HTTP 或舊式 HTTP/SSE 連到 MCP 伺服器、探索它們的工具、再用 meta 工具 (`mcp_call`、`mcp_list`…) 把它們提供給 LLM。完整說明：[MCP 使用指南](../guides/mcp.md)。

## Compaction / 壓縮

當 context 快滿時，把舊的對話輪次摘要掉的背景流程。非阻塞：控制器在 summariser 工作時繼續執行，換上新摘要是一次完成的，不用等這一輪結束。完整說明：[非阻塞壓縮](impl-notes/non-blocking-compaction.md)。

## Laboratory (Lab)

位於 Studio 與 Terrarium 之間的網路層，讓一個主機協調遠端 worker 上的生物。基於 WebSocket，搭配自訂的二進位 envelope 讓檔案 blob 與對話事件能以原始形式承載。Studio 與 Terrarium 設計上不會察覺 Lab 的存在。完整說明：[多台電腦怎麼連在一起](laboratory.md)。

## Host / 主機

執行 `kt serve start --mode lab-host` 的 process。擁有 Studio + HostEngine（Lab 的伺服器側）。接受 worker 連線，自己也執行生物：它就是節點 `_host`。其他伺服器也是主機，只是沒有供 worker 連線的位址。

## Worker / 工作節點

執行 `kt lab-client` 的 process。承載生物，透過 Lab adapter 把它們提供給主機。有自己的檔案系統、自己的設定目錄、最好還有自己的憑證儲存。

## Node / 節點

主機或 worker：任何說 Lab 協定的 process。以 `node_id` 定址（主機是 `_host`，worker 是 client 的 `--name`）。

## Adapter / 轉接器

註冊在節點上、處理一個或多個 APP namespace 的 class。每個 Lab 功能的 worker 側都是一個 adapter：`TerrariumRuntimeAdapter`（引擎操作）、`TerrariumSessionAdapter`（歷史 + 恢復）、`TerrariumFilesAdapter`（檔案 IO）、`StudioIdentityAdapter`（每節點憑證）、…

## Cluster / 叢集

一組跨節點連線的圖，形成一個邏輯的多生物圖。記錄在 `MultiNodeTerrariumService._cluster_links`。從使用者觀點看，列舉、歷史、chat、恢復都把 cluster 摺疊成單一對話。

## Mirror / 鏡像

主機側的 worker session 檔案複本。由 worker 上的 `SessionEventTee` 透過 `terrarium.session.sync` APP namespace 推送 meta + 事件，由主機的 `SessionMirrorWriter` 寫入。每個 Studio 讀取 API 都從鏡像出餐。

## 延伸閱讀

- [核心概念首頁](README.md)：完整章節地圖。
- [什麼是 agent](foundations/what-is-an-agent.md)：把上面多數術語放在同一個脈絡裡介紹。
- [邊界](boundaries.md)：上面任何一項何時可以忽略。

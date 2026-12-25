---
title: 生態瓶
summary: 把好幾隻生物接起來的那一層：有時才需要的訊息走頻道，固定的交接走輸出接線，外加熱插拔和旁觀。
tags:
  - concepts
  - multi-agent
  - terrarium
---

# 生態瓶

## 它是什麼

**生態瓶 (terrarium)** 是執行引擎：一個 process 裡所有正在跑的生物都由它容納。它自己
不跑 LLM，也沒有推理迴圈；思考的是裡面的生物。它管的是*結構*：
哪些生物連在一起、之間有哪些頻道、每一輪的輸出送到哪裡、哪張圖用哪一份
對話紀錄，以及圖的形狀變動時要跟著做的整理。每個 process 一個引擎，
同一個引擎裡可以有好幾張互不相連的圖。

單獨一隻 agent 在引擎裡是**只有一隻生物的圖**。多隻生物的團隊是用頻道連起來的
**連通圖**。以前叫「生態瓶」的設定檔，現在是一份**配方 (recipe)**：
「加這些生物、宣告這些頻道、接這些線」的一串步驟，由引擎執行。引擎一直
都在，配方只是往裡面放東西。

引擎做這些事：

1. **生物 CRUD**：加、移除、列出、檢視。
2. **頻道 CRUD**：宣告、把生物接上、斷開。
3. **輸出接線**：輪次結束的事件送進指定目標。
4. **生命週期**：start、stop、shutdown。
5. **圖的整理**：連接關係改變時，圖自動分開或合併。
6. **對話的合併和分開**，跟著圖一起做。
7. **可觀測性**：一切可觀察的事都進 `EngineEvent` stream。

它做的就這些。全都和 LLM 無關，是引擎替裡面的生物處理的、結果固定的結構工作。

### 先這樣理解：一個團隊、一隻 root

剛開始（多數人之後也一直如此），你看到的是一個團隊加上一隻面對使用者的 root 生物：

```
  +---------+       +---------------------------+
  |  User   |<----->|     特權節點              |
  +---------+       |   (group tools, TUI)      |
                    +---------------------------+
                          |               ^
            sends tasks   |               |  observes
                          v               |
                    +---------------------------+
                    |     Terrarium engine      |
                    |  (拓樸、頻道、session、    |
                    |   no LLM)                 |
                    +-------+----------+--------+
                    |  swe  | reviewer |  ....  |
                    +-------+----------+--------+
```

這是**單一張圖的視角**：一隻特權節點和它帶的團隊在同一張圖裡，
引擎在底下管頻道和連接關係。框架直接提供這種形狀，大多數配方寫的也是它。
如果你只需要這樣，看到這裡就夠了；這一節剩下的是超出單一團隊時才需要的引擎細節。

### 引擎的全貌：所有圖都在它上面跑

一個 process 一個引擎。引擎裡可以同時有任意多張圖（你的團隊、臨時開來聊幾句的單獨生物、沒有同伴的監控生物），每張彼此獨立。圖的形狀不是固定的：執行中可以拉一條跨圖的頻道（兩張圖合併），也可以拆掉（可能讓圖分回兩張）。

```
              +-----------------------------------------+
              |              Terrarium engine           |
              |          (one per process, no LLM)      |
              +-----------------------------------------+
                |                  |                |
         graph A             graph B           graph C
   +-------------------+ +-------------+   +-------------+
   | root <- swe       | | scout       |   | watcher     |
   |    \-> reviewer   | | (solo)      |   | (no peers)  |
   |    \-> tester     | +-------------+   +-------------+
   +-------------------+

         |  ^
         |  |  connect(scout, swe, channel="leads")
         v  |  -> graph A 和 B 合併；environments 聯集，
            |     已 attach 的 session store 也合併。
            |
         |  |  disconnect(reviewer, tester, ...)
         v  |  -> 若移除連結讓 graph 斷開，A 會分裂；
            |     每一邊都拿到 parent session 的副本。
```

看得到的每一件事（文字片段、工具活動、頻道訊息、連接變動）都從同一個事件匯流排（`EngineEvent` + `EventFilter`）出來。不管有一張圖還是十二張，訂閱時都只用一個 filter。前面那張單一團隊的圖，只是這個引擎的其中一面。

超出單一團隊之後，引擎這一層給你：

- **一個 process 多段對話**：伺服器可以同時容納上百個使用者的對話，不用每張圖開一個 process。
- **執行中跨圖接線**：在兩個原本不相干的執行之間拉一條頻道就合併了，對話歷史自動併起來。
- **一個地方看全部**：一個訂閱 filter 涵蓋所有事件。
- **生物還是什麼都不知道**：它不知道自己在引擎裡，只知道自己的工具，和所在圖給它的頻道。

## 為什麼需要它

生物可以帶著走（同一份設定能單獨跑）之後，就需要一種方法把它們組起來，又不逼它們知道彼此。生態瓶就是這個方法。

它守住一件事：生物永遠不知道自己在生態瓶裡。它只知道要聽哪些頻道、往哪些頻道送訊息，就這樣。把它從生態瓶拿出來，它照樣能單獨跑。

## 配方長這樣

生態瓶設定：

```yaml
terrarium:
  name: my-team
  root:                         # 可選；面向使用者的成員，有特權
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 團隊專用的委派提示詞
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]           # 確定性邊 → reviewer
      channels:
        listen:    [tasks, feedback]
        can_send:  [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"   # reviewer 角色來自 prompt，而不是專用生物
      system_prompt_file: prompts/reviewer.md
      channels:
        listen:    [status]
        can_send:  [feedback, status]     # 條件式：approve vs. revise 仍走頻道
  channels:
    tasks:    "團隊拉取的工作項"
    feedback: "送回寫者的審閱備註"
    status:   "廣播的狀態 ping"
```

所有頻道都是廣播：每個監聽者都收到每一次 send。執行期會自動為每隻
生物建立一條頻道（名稱就是它自己的名字，方便其他成員透過
`send_channel` 私訊它），而如果存在 root，還會建立一個
`report_to_root` 頻道（其他每隻生物都被接線為可送往該頻道）。

## 怎麼實作的

- `terrarium/engine/engine.py`：`Terrarium` 類別。每個 process 一個。擁有拓樸狀態、live 生物、environment、掛著的對話儲存、訂閱者列表。是 async context manager (`async with Terrarium() as t:`)，並附 classmethod factory (`from_recipe`、`with_creature`、`resume`，最後一個尚未實作)。
- `terrarium/graph/topology.py`：純資料圖模型 (`TopologyState`、
  `GraphTopology`、`ChannelInfo`、`TopologyDelta`)。沒有 live agent 參
  考；不需 asyncio 就能測。連通分量透過 BFS 在「生物 ↔ 頻道」
  二部圖上算出；mutation 會回傳一個 delta 描述 `merge` /
  `split` / `nothing`。引擎在它上面疊 live state。
- `terrarium/creature/host.py`：`Creature`，引擎對每隻生物的 wrapper。把以前獨立 agent 與頻道感知的兩個面合成同一個型別。
- `terrarium/recipe/loader.py`：走完一份 `TerrariumConfig` 套到引擎上：宣告頻道、為每隻生物加一條 direct channel、若有 root 加 `report_to_root`、接 listen / send 邊、注入頻道觸發器、啟動一切。
- `terrarium/channels/channels.py`：頻道注入 (當一隻生物加入了一個有它要 listen 的頻道的圖，引擎會往它的 agent 加一個 `ChannelTrigger`)，以及 `connect_creatures` / `disconnect_creatures` 的本體。
- `terrarium/root.py`：`assign_root_to` 輔助函式。給一隻已經在圖裡的生物，把它指定為該圖的 Root：宣告（或重用）一個 `report_to_root` 頻道、把圖內每隻其它生物接成在該頻道上送訊息、讓 Root 在每個既有頻道上 listen，並設定 `creature.is_privileged = True`。純粹是頻道 + wiring；工具註冊和使用者 IO 掛接留給上層處理。當你以 imperative 方式建圖又想要傳統「一團隊一 Root」拓樸而不走 recipe 檔案時使用。
- `terrarium/session/coord.py`：對話合併 / 分裂策略。圖合併時把兩邊舊 store 合成一份新的；圖分裂時把 parent store 複製到兩邊。
- `terrarium/events.py`：`EngineEvent` 分類，加 `EventFilter`、`ConnectionResult`、`DisconnectionResult`。

新程式碼請直接用 `Terrarium`。頂層 re-export 是穩定的：`from kohakuterrarium import Terrarium, Creature, EngineEvent, EventFilter`。

## 所以你可以做什麼

- **明確分工的專家團隊。** 兩隻 `swe` 生物透過 `tasks` / `review` / `feedback` 頻道拓樸協作，而 reviewer 角色則由提示詞驅動。
- **面對使用者的特權節點。** 見[特權節點](privileged-node.md)。使用者只和一隻 agent 講話，由它去指揮整個團隊。
- **用輸出接線做固定的交接。** 在生物設定裡宣告它的輪次結束輸出要自動流向下一階段，不需要依賴 LLM 記得呼叫 `send_channel`。
- **熱插拔專家。** 不需重啟，就能在對話中途加入新生物；現有頻道會直接接上。可以透過命令式 API（`engine.add_creature`、`connect`、`disconnect`）使用，也可以由圖中的生物透過[群組工具](../glossary.md#group-tools--群組工具)（`group_add_node`、`group_channel`、`group_wire`、…）呼叫。
- **旁觀不干擾。** 用 `EventFilter` 訂閱引擎事件流：頻道訊息和圖的變動、生命週期、工具事件一起送來，不會和任何收聽的生物搶。

## 頻道和輸出接線一起用

頻道是最早的做法，現在依然適合**要看情況、不一定會有**的訊息：會通過*或*要求修改的審查者、誰都能看的狀態廣播、群聊式的旁支頻道。這些都靠生物自己呼叫 `send_channel`。

輸出接線是框架另外提供的一條路：生物在設定裡宣告 `output_wiring`，每一輪結束時，執行期把 `creature_output` 事件直接送進目標的事件佇列。不經過頻道，也不用呼叫工具，走的路和其他觸發器一樣。

**每次都一樣的交接**用接線（「下一步一定交給 runner」），要看情況、廣播或旁觀的留給頻道。兩者可以放在同一個生態瓶裡：kt-biome 的 `deep_research` 與 `swe_team` 生態瓶正是這樣做的。

接線的設定形狀與混合模式，請見 [生態瓶指南](../../guides/terrariums.md#輸出接線)。

## 老實說，做到哪裡

我們認為生態瓶是多 agent 合作的**一種做法**，不是已經定案的唯一答案。各個部分現在已經能一起運作（接線、頻道、熱插拔、旁觀、向 root 回報），kt-biome 的生態瓶也整套跑通了。還在摸索的是慣用法：什麼時候用接線、什麼時候用頻道；怎麼不手刻頻道就寫出條件分支；介面上怎麼把接線的活動和頻道訊息放在一起看。

工作本來就要好幾隻生物合作、又想讓生物保持能帶著走時，用生態瓶。事情比較適合在一隻生物內部拆開時，用 sub-agent：大多數「我只是想分開 context」的情況，用 sub-agent 比較簡單。兩種都合理，框架不替你決定。

正在研究的改進方向（介面怎麼呈現接線事件、條件式接線、內容模式、執行中改接線）見 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 不用被它限制住

沒有 root 的生態瓶很合理（沒有人看的協作工作）。只有 root、沒有其他生物，就是一隻多了幾個工具的單獨 agent。同一隻生物在不同的執行裡，可以不屬於任何生態瓶，也可以屬於一個或好幾個；生態瓶不會改到生物本身。

## 延伸閱讀

- [多 agent 概覽](README.md)：縱向與橫向。
- [特權節點](privileged-node.md)：圖中代表使用者的特權生物。
- [動態圖](dynamic-graph.md)：圖的自動合併、分開，以及群組工具。
- [圖與對話](../impl-notes/graph-and-sessions.md)：
  合併 / 分裂記帳的實作細節。
- [頻道](../modules/channel.md)：生態瓶靠它組起來。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：生態瓶接下來的方向。

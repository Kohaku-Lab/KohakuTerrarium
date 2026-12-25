---
title: 特權節點
summary: 可以變更整張圖的生物；其他生物只能變更自己底下的團隊。
tags:
  - concepts
  - multi-agent
  - privileged
  - root
---

# 特權節點

## 它是什麼

[圖](../glossary.md#graph--圖)中的每一隻生物都有
[群組工具](../glossary.md#group-tools--群組工具)，並帶領圖中自己底下的那一塊：
它衍生的生物，以及它們再衍生的生物。**特權節點**（privileged node）帶領整張圖：
不論是誰建立的，它都可以變更圖中的每一隻生物與每一條頻道，唯獨另一個特權節點
例外，只有使用者能移除、停止、暫停或強制終止特權節點。

從結構上說，它就只是另一隻生物：同樣的設定、同樣的模組、同樣的生命週期。
差別只在一個執行期標記 `creature.is_privileged`。

- **使用者**加入的生物是特權：從網頁、CLI、API，或在程式中呼叫
  `Terrarium.add_creature(...)`。
- **由另一隻生物**生成的不是，而且有[生成額度](#團隊可以長多大)。
- **配方**自己寫明：`root:` 節點與標記 `privileged: true` 的成員是特權，其他成員
  是帶預設額度的一般生物。

## 為什麼它存在

兩個需求共享同一個答案：

1. **能夠編輯自己的圖。** 多 agent 工作經常在執行中才發現真正需要的團隊
   形狀。每隻生物塑造自己的那一塊；這個標記標識哪些生物可以重塑整體。
2. **面向使用者的介面。** 當人類在與圖互動時，需要一個單一的對話對
   口。那個節點通常也想要同樣的權力（看到正在發生什麼、生成助手、
   重新接線頻道），所以面向使用者的節點和特權節點常常是同一隻。

`root:` 配方關鍵字把第二種情況收為一行簡寫：宣告一個特權節點，並套上
標準的「面向使用者 root」接線（一條 `report_to_root` 頻道供所有人回
報、root 監聽圖中其他每一條頻道）。底層機制就是特權標記加上接線；
「root」只是慣例。

## 誰可以做什麼

「自己的團隊」指該生物本身與它底下的全部生物。

| 工具 | 一般生物 | 特權節點 |
|---|---|---|
| `group_status` | 看得到整個群組；只讀得到自己所在頻道的訊息 | 相同，且讀得到全部訊息 |
| `group_add_node` | 上限內還有空位時 | 一律可以 |
| `group_remove_node`、`group_control_node` | 自己底下的生物 | 每一隻非特權的生物 |
| `group_channel` | 見下 | 每一條頻道 |
| `send_channel` | 自己接線為可送往的頻道 | 每一條頻道，不需要接線 |
| `group_wire` | 從自己的團隊，到自己的團隊、自己的建立者或特權節點 | 任意 |
| `group_send` | 給自己的建立者、自己的團隊或特權節點 | 任意 |

沒有生物能對自己使用這些工具；會把圖切成兩半的變更，只有特權節點或使用者可以做。

**頻道。** 頻道預設是開放的。任何生物都能帶自己的團隊加入開放頻道；關閉的頻道只有
建立者那一方與特權節點能加入成員。生物可以變更、關閉或刪除自己團隊建立的頻道，
或只有自己團隊在用的頻道。自己團隊建立的頻道裡有外人時，可以把他們移出，或直接
刪除頻道，他們會收到通知。它不能把外人拉進頻道。配方中每隻生物都有的收件頻道
屬於那隻生物，並且是關閉的。

特權節點能在群組的每一條頻道上傳送，包括關閉的頻道，以及只有其他電腦上的生物在用的
頻道。接線決定誰聽得到誰，這點不變：它只聽得到自己監聽的頻道。

**工作做完時。** 生物知道是誰建立了自己，用 `group_send` 把結果交給它。建立者不必追問，
也不必在呼叫裡等待：結束自己的輪就好，回答會開始下一輪。以下情況也會告訴建立者：

- 生物的第一件任務結束了卻沒有回答，而且它底下沒有生物還在工作，也沒有誰還可能在頻道上寫給它；
  附上它自己對話裡最後的文字。在頻道上問了問題的生物會等還在工作的、在等使用者的、或被重啟
  中斷的那些生物，KT 重啟之後也繼續等；對方的電腦不在線時最多等一分鐘；
- 它的輪失敗或到了上限；直到有輪正常結束之前只說一次；
- KT 在第一件任務進行到一半時結束，而這隻生物正等使用者讓它繼續。這不會開始建立者的
  輪，建立者在自己的下一輪讀到。這隻生物會顯示為中斷，並有「繼續」，仍然要交出回答。

使用者要求的或使用者停下的輪不會通知。已有輸出接線把這一輪送給建立者時，就不再另外通知；
生物在這一輪裡於建立者聽得到的頻道上說了話，也一樣。建立頻道的生物自己就在頻道上。

**移除。** 被移除生物的孩子與頻道交給它的建立者。`subtree: true` 會把它底下的全部
一起移除。上面沒有建立者時，它們不屬於任何生物，由特權節點與使用者管理。

## 團隊可以長多大

上限是一隻生物底下同時可以活著的生物數。底下的全都算：它的孩子，以及孩子再生成的。
所以孩子的團隊一定是建立者團隊的一部分，移除其中任何一隻都會空出位置。

- 特權節點沒有上限。
- 它衍生的生物是第一代，底下可以有 **16** 隻。之後每一代減半：8、4、2、1。第六代是
  0，沒有 `group_add_node`。

`first`（16）與 `ratio`（0.5）由你決定：在設定頁為整個 KT 設定，在一條線最上面那隻
生物的設定檔中為那條線設定（[`spawn:`](../../reference/configuration.md#生成上限)），
或在圖上那隻生物為執行中的線設定。`first` 可以是 `unlimited`；`ratio` 為 1 表示不遞減。
單一生物也可以有自己的數字 `limit`。

滿了的生物在生成時會被告知，並可以向建立者或你要更多空間。圖上會標出它，點一下就把
它的數字加倍。孩子自己的設定與 `group_add_node` 的 `spawn_limit` 參數只能降低它原本會
得到的。配方的 `max_creatures` 另外限制整張圖。

建立者、第幾代、上限、頻道擁有者、關閉狀態與 `max_creatures` 都隨對話保存，
恢復、合併與分裂後仍然有效。

## 我們怎麼定義它

讓節點變成特權的三種方式：

### 1. `root:` 配方關鍵字

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md     # 這個團隊專用的提示詞
    controller:
      reasoning_effort: high
  creatures:
    - name: coder
      base_config: "@kt-biome/creatures/swe"
```

配方載入器會建立該節點、把它標記為特權、開啟（或重用）一條
`report_to_root` 頻道、把圖中其他每一隻生物都接線為可送往該頻道，並讓該
節點監聽圖中其他每一條頻道。和每個特權節點一樣，它不需要接線就能在所有
頻道上傳送。它同時被掛載為面向使用者的介面（TUI / CLI /
網頁 tab）。對群組工具來說，它和其他特權節點沒有分別。

### 2. 在配方成員上 inline `privileged: true`

```yaml
terrarium:
  creatures:
    - name: planner
      base_config: "@kt-biome/creatures/general"
      privileged: true
```

適用於「我要一個不是面向使用者的特權成員」：例如，旁邊坐著幾位工人
的特權「主管」節點，獨立於另一個面向使用者的 root。

### 3. 自己加入生物

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    sup = await engine.add_creature("@kt-biome/creatures/general")
    assert sup.is_privileged

    # 一般成員，和配方裡一樣：
    worker = await engine.add_creature(
        "@kt-biome/creatures/swe", graph=sup.graph_id, is_privileged=False
    )

    # 像 root 一樣接線（report_to_root，並聽每個頻道）：
    await engine.assign_root(sup)
```

不寫 `is_privileged` 就是特權，除非 `parent_creature_id` 指明了生成它的生物。

## 我們怎麼實作它

- **特權標記：** `Creature.is_privileged`：這是生物 handle 的執行期
  屬性，與底層 agent 設定無關。
- **規則：** 每個群組工具都問 `terrarium/tools/permission.py`；誰在誰底下來自
  `terrarium/graph/ownership.py`，生成上限來自 `terrarium/spawn/budget.py`。
- **工具註冊：** `terrarium/tools/group.py:sync_group_tools` 給每隻生物群組工具，
  上限為 0 時收回 `group_add_node`。
- **配方 `root:`：** 配方載入器在節點建立後呼叫 `assign_root_to`。
  `terrarium/root.py:assign_root_to` 會確保 `report_to_root` 頻道存
  在、把圖中其他每一隻生物接線為可送往該頻道、讓特權節點監聽每一條已
  存在的頻道，並把它標記為特權。
- **拓樸刷新：** 執行期提示詞訂閱器會監聽 `TOPOLOGY_CHANGED` 事件，並為每一隻
  受影響的生物重新產生「圖感知」區塊：它的頻道與接線、它帶領誰的團隊、那個團隊
  還能長多大。成員清單由 `group_status` 列出。

## 因此你可以做什麼

- **面向使用者的指揮者。** 使用者對特權節點說：「叫 SWE 修 auth
  bug，再叫 reviewer 核准。」節點透過頻道送訊息，並監看
  `report_to_root` 得知完成情況。
- **動態團隊建構。** 生物呼叫 `group_add_node` 生成專家、
  `group_channel` 宣告頻道、`group_wire` 加入輸出接線、
  `group_control_node` / `group_remove_node` 收掉成員。
- **團隊裡的團隊。** 主管生成專家，專家再生成自己的助手並為他們建立關閉的頻道。
  主管仍然可以停止、重新接線或移除其中任何一隻；旁邊的團隊不行。
- **每個圖可以有多個特權節點。** 沒有規定只能有一個。一個圖可以同時有
  面向使用者的 root 和特權主管，或多位主管分攤團隊。
- **可觀測性的樞紐。** root 風格的特權節點會自動監聽每一條頻道並接收
  `report_to_root` 的流量，這正是執行摘要外掛、告警規則等工作的最
  佳位置。

## 不要被它框住

完全沒有特權節點的圖也合理，像是無頭 pipeline、cron 驅動的協調、批次作業。
其中的成員一樣可以長出並管理自己的團隊。

## 延伸閱讀

- [生態瓶](terrarium.md)：圖與其特權節點所棲身的引擎。
- [動態圖](dynamic-graph.md)：群組工具如何變更拓樸、引擎如何反應。
- [多 agent 概覽](README.md)：特權節點在整個模型中的位置。
- [內建功能參考：group_* 工具](../../reference/builtins.md)：
  每個工具的參數。

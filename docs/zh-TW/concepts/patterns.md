---
title: 用法模式
summary: 把現有模組組起來就做得到的用法：群組聊天、智慧守門員、自適應監看器、輸出接線。
tags:
  - concepts
  - patterns
---

# 用法模式

這一頁的每種用法都不需要框架加新功能，只是把現有的模組組起來。
每一種現在就能用六個模組、頻道、外掛和 Python 本身做出來。

把它當型錄看，或當成一個證明：這些抽象值得保持精簡，因為它們真的能組出有用的東西。

## 1. 用工具加觸發器做群組聊天

**做法。** 同一張[圖](glossary.md#graph--圖)裡的生物都監聽同一個頻道，可以發言的在 `can_send` 裡列出它。其中一隻呼叫 `send_channel` 時，其他每個監聽者都會被一個 `channel_message` 事件喚醒。

**為什麼行得通。** 頻道是廣播：每個監聽者都收到每一則訊息，誰也不會把訊息從別人那裡拿走。工具負責送出，每個監聽者身上的 `ChannelTrigger` 負責接收，兩邊都不知道對方的存在。`listen:` 會放好那個觸發器，而引擎裡的每隻生物本來就有 `send_channel`。

**什麼時候用。** 要不要發言是條件式的決定（核准 vs. 修改、回答 vs. 沉默），或者同一則訊息要讓不只一隻生物聽到。

**最小設定。**

```yaml
# terrarium.yaml
terrarium:
  name: chat_room
  creatures:
    - name: writer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
  channels:
    chat: "大家說話的地方"
```

生物寫在自己回答裡的字只留在它自己的對話。只有 `send_channel` 會把訊息放進頻道。

## 1b. 用輸出接線做固定的交接

**做法。** 一隻生物在設定中宣告 `output_wiring:`，指定一個或多個目標生物。每次 turn 結束時，框架都會往每個目標的事件佇列送出一個 `creature_output` `TriggerEvent`，攜帶該生物最後一輪 assistant 產生的文字（如果 `with_content: false`，則只送 lifecycle ping）。

**為什麼行得通。** 這個接線存在於框架層，不需要 sender 呼叫工具，也不需要 receiver 訂閱觸發器，中間也沒有頻道。目標端透過原本就拿來處理使用者輸入、timer 觸發、頻道訊息的同一條 `agent._process_event` 路徑看到這個事件。

**什麼時候用。** 這條 pipeline 邊是確定性的，也就是「每次 A 完成一輪，B 都會收到輸出」。如果是 reviewer / navigator 這類角色，或 analyzer 需要依內容決定分支，還是比較適合留在模式 1（channels），因為 wiring 不能條件式觸發。

**最小設定。**

```yaml
# terrarium.yaml creature block
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # shorthand
    - { to: root, with_content: false }   # lifecycle ping
```

**對照。** 頻道需要 LLM 記得去送；wiring 不管 LLM 做什麼都一定會觸發。兩種機制可以在同一個生態瓶裡自由共存：[`auto_research`](../guides/examples.md) 就是用 wiring 來處理棘輪式邊（ideator → coder → runner → analyzer），再用頻道處理 analyzer 的保留 / 丟棄決策，以及團隊聊天狀態。

## 2. 外掛裡放 agent，做聰明的守門員

**做法。** 一個 lifecycle plugin 掛在 `pre_tool_execute`。它的實作會跑一個巢狀的小 `Agent`，審查即將執行的 tool call，並回傳 `allow` / `deny` / `rewrite`。外掛再依此回傳改寫後的參數，或拋出 `PluginBlockError`。

**為什麼行得通。** 外掛是 Python；agents 也是 Python。外掛呼叫 agent，就和呼叫任何 async 函式沒有差別。

**什麼時候用。** 你需要基於策略的工具守門機制，而這個判斷本身並不簡單：太複雜，不能靠靜態規則；又太偏領域，不適合用通用解法。

## 3. 外掛裡放 agent，做自然的記憶

**做法。** 一個 `pre_llm_call` 外掛會跑一個小型 retrieval agent。retrieval agent 會搜尋對話儲存（或外部向量資料庫）中和目前 context 相關的事件，整理命中結果，再把它們加在最新訊息後面。外層生物不用呼叫任何工具，提示詞就會悄悄變得更豐富。

**為什麼行得通。** 生物本身不需要決定「我現在要不要檢索某些東西」，外掛會固定替它做，而 LLM 每一輪都看得到結果。

**什麼時候用。** RAG 風格記憶對你有幫助，但你不想讓主 agent 為此消耗工具預算。

## 4. 觸發器裡放 agent，做自適應監看器

**做法。** 一個自訂觸發器，在 `wait_for_trigger()` 裡定時跑一隻負責判斷的小 agent。它看目前的狀況，回答要不要觸發；要的話，就送一個事件給外層的生物。

**為什麼行得通。** 觸發器本質上只是非同步的事件產生器。這個產生器要看什麼，完全由你決定，而「內嵌一個迷你 agent」就是其中一種合法選項。

**什麼時候用。** 固定時間間隔太粗糙，固定規則太脆弱，但每個 tick 跑一次完整 LLM turn 的成本你還負擔得起。

## 5. 用工具交換狀態

**做法。** 在同一個生態瓶內合作的兩隻生物，都把共享 environment 裡的頻道 當作會合點：一方寫入 `tasks_done: 3` 這種記錄；另一方輪詢它。或者，在生態瓶之外，它們設定相同的 `session_key`，共用同一份 `memory`。

**為什麼行得通。** 對話和 environments 本來就有 KV 儲存。工具只是把它們提供給 LLM 使用。

**什麼時候用。** 你需要粗粒度的協調，但不想為此設計一整套訊息傳遞協定。

## 6. 直的和橫的一起用

**做法。** 一個生態瓶，它的 root（或其中的生物）本身又在內部使用 sub-agent。頂層是橫向；每一隻生物內部則是縱向。

**為什麼行得通。** sub-agent 和生態瓶是正交的。框架裡沒有任何地方禁止你兩者一起用。

**什麼時候用。** 團隊本身有角色分工，而某些角色內部又適合進一步拆解（規劃 → 實作 → 審查），但你不需要把那層拆解顯示成獨立生物。

## 7. 用框架指令在一輪裡操作

**做法。** 在同一輪內，控制器可以送出一些直接跟框架對話的小型 inline 指令：`info` 可按需載入某個工具的完整文件，`read_job` 可讀取執行中背景工具的部分輸出，`jobs` 可列出待處理工作，`wait` 可等待某個 stateful sub-agent。答案直接放進訊息裡、緊接在指令之後；訊息在那裡結束時，模型會在同一輪帶著答案繼續。

這是給文字形式的 `tool_format` 用的；在 bracket 形式下，一個 command 呼叫會長成 `[/info]tool_name[info/]`。

**為什麼行得通。** 框架指令是解析器提供的功能，不是工具，呼叫它們幾乎不花成本。

**什麼時候用。** 你希望 LLM 在同一輪中檢查自己的狀態，而不必為此消耗一個 tool slot。

## 不只這些

重點不是這幾個用法，而是：小而能組合的模組自然會長出有用的東西，不用把它們寫死在框架裡。如果某個用法很接近你要的，改一改通常也還是用這些積木做得到。發明了新用法，歡迎對這個檔案開 PR。

## 延伸閱讀

- [agent 作為 Python 物件](python-native/agent-as-python-object.md)：
  讓第 2–4 種模式成立的關鍵性質。
- [工具](modules/tool.md)、[觸發器](modules/trigger.md)、
  [頻道](modules/channel.md)、[外掛](modules/plugin.md)：
  這些模式所組合的基本元件。
- [適用範圍](boundaries.md)：抽象是預設做法，不是規定；有些用法就是刻意跨出去的。

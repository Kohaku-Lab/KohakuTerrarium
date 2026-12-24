---
title: 生態瓶
summary: 用頻道、輸出接線、特權節點、熱插拔、觀察模式做橫向多代理。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 生態瓶

給想把多隻生物組起來合作的讀者。

**生態瓶** 是托管行程內所有執行中生物的執行期引擎。一隻獨立 agent 就是引擎裡只有一隻生物的圖；多生物團隊則是用頻道連起來的連通圖。引擎負責生命週期、共用頻道、熱插拔、輸出接線、以及在圖變化時跟著走的拓樸 + session 記帳。它本身不執行 LLM、也沒有推理迴圈；LLM 與推理都活在它內部的生物裡。引擎**真正決定**的是結構：哪些生物共享一個連通分量、哪個頻道觸發器在哪隻 agent 上點火、每個回合結束的輸出送往何處、哪個 session store 撐住哪個圖。生物本身不知道自己在生態瓶裡：它們只知道自己 listen 哪些頻道名字、能送到哪些頻道名字，而引擎讓那些名字變成真的。

`terrarium.yaml` 設定檔是一份 **recipe**：「加這些生物、宣告這些頻道、接這些邊」的序列，套用到引擎上。

觀念預備：[生態瓶](../concepts/multi-agent/terrarium.md)、[特權節點](../concepts/multi-agent/privileged-node.md)、[動態圖](../concepts/multi-agent/dynamic-graph.md)、[頻道](../concepts/modules/channel.md)。

我們把生態瓶當作橫向多代理的**提案架構**：這些零件湊得起來 (接線 + 頻道 + 熱插拔 + 觀察 + 向 root 回報 lifecycle)，kt-biome 的三個生態瓶把它們完整跑過一輪。還在摸索的是慣用寫法；看下面的 [如實定位](#如實定位) 與 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 把一個團隊寫成配方 | | | 含有 `terrarium.yaml` 的資料夾 |
| 啟動 | **新工作階段** → **由配方** | | `kt run <recipe>`、`kt-ui <recipe>` |
| 在執行中的工作階段加入生物或頻道 | 工作階段裡 **生物** 或 **頻道** 旁的 **+**；關係圖 → **新增** | 關係圖頁（`alt+2`），或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改變誰聽得到誰 | 頻道的成員；關係圖 | 關係圖頁 | 配方裡的 `channels` 與 `output_wiring` |
| 設定團隊能長多大 | 設定 → **生物執行**；單隻生物則在關係圖裡它的詳細資料 | `ctrl+k` → **生成的生物** | `kt config spawn` |

## 設定結構

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # 該團隊專屬的派工 prompt，跟生態瓶放一起
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # 決定性邊：每次 swe 回合結束 → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # reviewer 角色用 prompt 表達，不另開生物
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # 條件式：通過 → results、退件 → feedback
  channels:
    tasks:    "團隊拉取的工作項"
    feedback: "送回作者的審閱備註"
    results:  "已通過的草稿"
    status:   "廣播的狀態 ping"
```

- **`creatures`**：跟獨立生物一樣的繼承與覆寫規則。多出 `channels.listen` / `channels.can_send`，加上選用的 `output_wiring`。
- **`channels`**：用名字（與可選的一行描述）宣告。所有頻道都是廣播：每個監聽者都收到每一次 send。引擎層不存在 queue / consume 模式。
- **`output_wiring`**：每隻生物的目標清單，回合結束時自動收到這隻生物的輸出。見 [輸出接線](#輸出接線)。
- **`root`**：選用的面向使用者節點，被指定為圖中的特權節點；見下。kt-biome 不附通用 `root` 生物，每個生態瓶自帶 `prompts/root.md`。

欄位參考：[reference/configuration](../reference/configuration.md)。

### 生物的輸入

recipe 裡的生物使用自己設定宣告的 `input`，不論是繼承來的還是自己寫的，因此
webhook 或聊天機器人可以啟動整個團隊。讀終端機的輸入（`cli`、`tui` 或沒有宣告）
不啟動：一個終端機無法服務整個團隊，由 `kt run` 決定誰接收你輸入的文字（見
[CLI 參考](../reference/cli.md)的 `--mode`）。Studio 與 `kt serve` 啟動的工作階段，
以及恢復的工作階段，不執行宣告的輸入，訊息來自連線的用戶端。

如果生物自帶輸入，而你只想把它當普通成員，就在 recipe 裡去掉這個輸入：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

## recipe 只管圖結構

recipe 描述的是 **結構**：哪些生物存在、哪些頻道存在、接哪些邊。它從不
攜帶執行期資源設定。特別是，recipe **不攜帶任何
[Drive](../concepts/multi-agent/drive.md) 欄位**——沒有執行期開關、沒有
註冊選擇、沒有種子 Drive 記錄。所有既有 recipe 在零 Drive 感知下仍然
有效。

Drive 執行期設定是一個顯式的 `Terrarium(...)` 建構函式參數，套用在 recipe
套用*之外*，而不是在它*之內*：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# 引擎被設定上它的執行期能力；recipe 只添加 creature/頻道/接線。
# 已經設定好的引擎把它的 Drive 能力注入到 recipe 建立的每隻 creature。
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... 之後在這裡透過 service 顯式建立 Drive 記錄 ...
```

`from_recipe`、`resume` 與 `with_creature` 把這同樣的顯式 Drive 參數轉發
給建構函式；recipe 物件不變。因此把一個 recipe 套用到兩個設定不同的引擎上
可能得到不同的 Drive 能力。被托管的產品（web、TUI、`kt`）透過 Studio 從
[`drive-settings.yaml`](../reference/configuration.md)解析這些參數；低層
引擎從不讀那個檔案。見 [Programmatic Drive](programmatic-drive.md)。

## 自動建立的頻道

執行期一定會建：

- 每隻生物一條以它名字命名的頻道，讓別人可以透過 `send_channel` DM 它。
- 設了 `root` 時，多一條 `report_to_root` 頻道，並把圖中其他每隻生物都接線為可送往該頻道、只讓 root 監聽。

這些不用自己宣告。

## 頻道怎麼接起來

每隻生物的每個 `listen:` 項目，執行期會註冊一個 `ChannelTrigger`，訊息到的時候叫醒控制器。System prompt 會收到一小段拓樸描述，告訴生物自己 listen 哪些頻道、可以送到哪些；對特權生物來說，後者是圖中的每一條頻道。

每隻生物都有 `send_channel` 工具，參數是 `channel` 與 `message`；`reply_to` 用來回答某一則訊息，並引用它的開頭。每則訊息都帶著一個短的 id。

## 在頻道裡說話

在網頁上，頻道就是一間聊天室。在工作階段左邊的清單裡，從 **頻道** 底下選它。

- 你寫的話，每隻在聽的生物都會收到。你的訊息在右邊。
- **@** 用來選一個名字寫進訊息。它只是文字，其他生物也會讀到這則訊息。
- 訊息上的 **回覆** 會引用那則訊息。
- 聊天室旁邊的成員清單顯示誰在聽、誰會寫，也可以在那裡修改。工作階段裡的生物按一下就能加入，**新的生物…** 會啟動另一隻，移出之後可以復原。
- 新成員不會收到之前的訊息，但可以自己用 `group_channel` 讀。

在 ktui 裡，頻道是其中一個對話，用 `alt+↑` 與 `alt+↓` 切換過去。

## 跑生態瓶

```bash
kt-ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 顯示整個團隊：每隻生物、每條頻道都是一個對話，用 `alt+↑` 與 `alt+↓` 切換。你在頻道裡寫的內容會以 `human` 的身分送到該頻道，沒有 root 的團隊就是這樣拿到第一個任務。關係圖頁（`alt+2`）顯示誰在哪裡發送和收聽。在網頁上，用**新工作階段**啟動團隊。

`kt-ui` 與 `kt run` 能接生物的地方也能接 recipe：含 `terrarium.yaml` 的資料夾、recipe 檔案本身，或套件參照。`kt run` 適合腳本，以及沒有人看著的團隊：

- `--mode ktui|tui|cli`：介面。不給 `--mode` 時，只有在終端機裡、且沒有任何成員帶觸發器或啟動提示，輸入的文字才會交給 root；由 Discord bot 或計時器喚醒的團隊不需要終端機
- `--llm <profile>`：覆寫每隻生物的 LLM
- `--session <path>` / `--no-session`：持久化
- `--add <creature>` / `--channel <name>`：這次執行時替 recipe 的圖多加成員與頻道

`/channels` 會列出正在對話的生物收聽與可送往的頻道。`--mode tui` 與 `--mode cli` 是較早的前端，見[CLI 多生物](cli-multi-creature.md)。

## 特權節點（`root:`）模式

Recipe 裡的 `root:` 關鍵字會把圖內的一隻生物提升為[特權節點](../concepts/glossary.md#privileged-node--特權節點)。它從圖內管理團隊，不是從外面：

- 自動 listen 它所在圖中的每一條頻道。
- 收 `report_to_root`，其他每隻生物都被接線為可送往該頻道。
- 能在圖中的每一條頻道上發送，和每隻特權生物一樣，不需要 `can_send`。
- 在整張圖上使用[群組工具](../concepts/glossary.md#group-tools--群組工具)。其他成員有同樣的工具，用在自己的團隊上。
- 自動收到一段產生的「圖感知」prompt，列出當前的生物、頻道、listen / send 接線、輸出接線邊；該段會在拓樸變化時刷新。
- 生態瓶跑 TUI/CLI 時，它就是面向使用者的介面。

想要一個單一對話介面時用 root；純背景合作的流程就不用。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 該團隊專屬的派工 prompt
```

kt-biome 不附通用 `root` 生物。每個生態瓶自己擁有 `root:` 區塊與對應的 `prompts/root.md`：prompt 可以直接點名真實的團員 (「寫程式 → 送到 `driver`」)，因為它住在它 orchestrate 的團隊旁邊。框架會自動提供管理工具組與拓樸概況。

設計理由請看 [concepts/multi-agent/privileged-node](../concepts/multi-agent/privileged-node.md)。

## 執行期熱插拔

從 root (透過工具) 或寫程式直接對引擎操作：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester 落在自己的 singleton graph；connect() 會把它合進來。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

跨圖的 `connect()` 會合併兩個圖：environment 取聯集，掛著的 session store 合併成一份（`parent_session_ids` 記下血脈），新的 listener 會被注入 `ChannelTrigger`。`disconnect()` 可能把圖拆回兩邊、並把 parent session 複製到兩側。參考 [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

合併後的工作階段保留使用者取的名稱。兩邊都沒有或都有時，沿用 `into` 所指生物的工作階段名稱；沒有給 `into` 時，沿用生物較多的那個，再看哪個較早開始。

頻道接線、群組訊息和 output wiring 等路由操作只會在呼叫者目前的邏輯圖內解析目標。請優先使用精確的執行期生物 ID；顯示名稱或設定名稱只有在圖內唯一時才會被接受，歧義、過期或屬於其他圖的目標都會被拒絕。這些操作不會隱式合併彼此斷開的圖；請先用精確端點呼叫 `connect()`。

同樣的 mutation 也開放給圖中的生物透過群組工具呼叫：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。生物用它們演化自己的團隊，特權節點則演化整張圖。團隊能長多大有上限，見[特權節點](../concepts/multi-agent/privileged-node.md#團隊可以長多大)。

熱插拔很適合臨時補一個專員、又不用重啟。既有頻道會自動吸收新的 listener；新生物會在它的 system prompt 看到自己的頻道拓樸。

## 觀察模式 (debug 用)

觀察頻道不會拿走任何訊息：每個 listener 仍會收到全部。寫程式時可以訂閱引擎的事件流，只留頻道訊息：

```python
from kohakuterrarium import EventFilter, EventKind

async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
    print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

在網頁和 ktui 裡，打開頻道就能即時看到流量。

## 程式化生態瓶

```python
import asyncio
from kohakuterrarium import Terrarium

async def main():
    engine = await Terrarium.from_recipe("@kt-biome/terrariums/swe_team")
    try:
        # 用 id 找到引擎裡某隻生物
        async for chunk in engine["swe"].chat("Fix the auth bug."):
            print(chunk, end="", flush=True)
    finally:
        await engine.shutdown()

asyncio.run(main())
```

更多寫法 (事件訂閱、熱插拔、獨立 + recipe 共存) 看 [程式化使用](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 裡可執行的腳本 (`terrarium_recipe.py`、`terrarium_hotplug.py`)。

新程式碼請用 `Terrarium`。

## 輸出接線

頻道靠生物**記得**呼叫 `send_channel`。對那種確定性的 pipeline 邊（「每次 coder 寫完，runner 就要跑它寫的東西」），框架提供另一條路：**輸出接線 (output wiring)**。

生物在 config 宣告自己回合結束的輸出要送去哪。每個回合邊界，框架會對每個目標的事件佇列發一個 `creature_output` `TriggerEvent`。不用 `send_channel`、不用 `ChannelTrigger`、中間也沒頻道。

```yaml
# terrarium.yaml 的 creature 區塊
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # 簡寫 = {to: runner, with_content: true}
    - { to: root, with_content: false }   # lifecycle ping (只帶 metadata)
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

完整欄位結構在 [reference / configuration：output wiring](../reference/configuration.md#輸出接線)。重點屬性：

- **`to: <creature-name>`** 指同一個生態瓶裡的另一隻生物。
- **`to: root`** 是魔術字串，解析為 recipe `root:` 關鍵字所指定的特權節點。做 lifecycle ping 很好用；就算 root 沒在 listen 頻道也看得到。
- **`with_content: false`** 送過去的事件 `content` 是空的，純粹是「回合結束了」的 metadata 訊號。
- **`prompt` / `prompt_format`** 客製接收端的 prompt-override 文字。

### 什麼時候接線、什麼時候用頻道

以下情況用 **輸出接線**：

- 這條邊是決定性的：某隻生物的輸出永遠往下一站。
- 你要 lifecycle 觀察，但又不想生物自己記得呼叫 `send_channel`。
- Pipeline 是線性的 (或是迴圈型、但迴圈回頭仍然無條件)。

以下情況留在 **頻道**：

- 這條邊是條件式的。Reviewer 通過或退件；analyzer 保留或丟棄。接線不能分支，頻道可以。
- 流量是廣播 / status / team-chat：選擇性、多人觀察。
- 你要的是 group-chat 形狀：多人可送、多人可聽。

同一個生態瓶裡兩種機制可以自由搭配。[`auto_research`](examples.md) 在線性邊 (ideator → coder → runner → analyzer) 用接線，在 analyzer 的保留/丟棄決定與 team-chat status 用頻道。

### 接收端看到接線事件時會怎樣

事件會落進目標生物的事件佇列，走跟其他觸發器一樣的路徑：忙碌的接收端在下一個工具輪次邊界取走它，閒置的接收端會開啟一個回合。TUI 上接收端的 tab 會照一般回合的樣子渲染 (prompt 注入、LLM 文字、工具)。註冊在接收端的外掛透過既有的 `on_event` hook 看得到這個事件，沒有新的外掛 API。

### 接成一圈的生物

兩隻互相接線的生物，每個回合結束都會叫醒對方。從第三輪開始，事件會告訴接收端（也告訴你）這是一個圈，
以及現在是第幾輪。沒有事要做的生物不寫回答就結束回合：這個回合不會傳下去，圈就此結束。
什麼都沒做、只重複上一個回答時也一樣。你的下一則訊息會重新開始計數。

## 如實定位

兩種合作機制已經能涵蓋今天大多數團隊：頻道 (工具 + 觸發器，自願) 與輸出接線 (框架層、自動)。kt-biome 的生態瓶把兩個都跑過：確定性 pipeline 邊用接線，條件式分支與 team-chat 流量用頻道。

還在摸索的是慣用寫法。Observer 面板與 TUI 對接線事件的呈現，比對頻道流量薄。條件式邊還是得走頻道，因為接線不能分支；要不要加個小小的 `when:` filter，我們想透過實際使用慢慢弄清楚，而不是先設計出來。內容模式 (`last_round` 與 `all_rounds` 與 summary) 之後或許對想把草稿推理一起帶著走的 pipeline 有用；目前不確定。開放問題整組在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

當一個 parent 可以自己拆解的時候，**子代理** (單一生物內的垂直派工) 更單純：對大多數「我只是想要 context 隔離」的直覺來說，這才是比較簡單的答案。只有當你真的想要不同生物各自合作、而且希望這些生物還能保持可以獨立執行的 config 時，才伸手去碰生態瓶。

## 疑難排解

- **團隊卡住、沒人傳訊息。** 最常見原因：寄件方靠 `send_channel`，但 LLM 忘記呼叫。兩種解：
  - 對確定性 pipeline 邊加 `output_wiring:`，框架不會忘。
  - 條件式邊必須留在頻道的話，就加強寄件方 prompt 對該頻道的提醒。
  在 ktui 或網頁上打開那條頻道，即時看流量。
- **生物沒對頻道訊息做反應。** 確認 `listen` 有這個頻道名字、`ChannelTrigger` 有註冊 (在它的對話輸入 `/channels` 會印出接線)。
- **Root 看不到生物在幹嘛。** 宣告 `root:` 時會自動接好 `report_to_root` 頻道，所以每隻生物都已經能往那裡回報。用程式生成的生物要確認在 root 的圖裡 (在別張圖建立的，`connect()` 之前看不到)。不靠 `send_channel` 的 lifecycle ping，就把 `{to: root, with_content: false}` 加進 `output_wiring`。
- **接線目標沒收到東西。** 確認目標生物在同一個生態瓶、且正在跑。接線以生物名字 (或魔術字串 `root`) 解析；不存在或停掉的目標會被 log 下來然後跳過。
- **生物很多的時候啟動很慢。** 每隻生物各自起自己的 LLM provider 與 trigger manager；啟動時間大致隨生物數線性增加。

## 延伸閱讀

- [撰寫生物](creatures.md)：每一條生態瓶 entry 都是一隻生物。
- [組合代數使用指南](composition.md)：只需要小迴圈、不需要整個生態瓶的時候，Python 端的替代方案。
- [程式化使用](programmatic-usage.md)：`Terrarium` 引擎。
- [概念 / 生態瓶](../concepts/multi-agent/terrarium.md)：生態瓶為什麼長這樣。

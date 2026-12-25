---
title: 生態瓶
summary: 讓好幾隻生物一起工作：透過頻道講話、把每一輪的輸出接給下一隻、讓一隻帶團隊、執行中加人換人。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 生態瓶

這一頁給想讓幾隻生物一起工作的人。

**生態瓶**是跑所有生物的引擎。只有一隻時它是只有一個點的圖；一個團隊則是用頻道接起來的圖。誰接誰、頻道的話送給誰、每輪的輸出送去哪、生物什麼時候開始和結束、對話存哪裡，都由引擎管。引擎自己沒有模型、不思考，思考的是裡面的生物。生物不需要知道自己在生態瓶裡：它只知道聽哪些頻道、能在哪些頻道講話。

`terrarium.yaml` 是一份**配方**，寫要有哪些生物、哪些頻道、怎麼接。引擎照它把團隊建起來。

先看概念：[生態瓶](../concepts/multi-agent/terrarium.md)、[特權生物](../concepts/multi-agent/privileged-node.md)、[會變動的圖](../concepts/multi-agent/dynamic-graph.md)、[頻道](../concepts/modules/channel.md)。

零件都有了：頻道、輸出接線、執行中加人、從旁觀察、向 root 回報，kt-biome 的三個生態瓶全部用到。還在摸索的是怎麼用最好，見下面的[現在到哪裡了](#現在到哪裡了)和 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 讓兩隻生物一起做

不用寫檔案。在執行中的對話裡：

- **直接跟正在聊的生物講**：「找第二隻生物來檢查你的工作。」它加一隻、把事情交代給它、再告訴你結果。也可以指定要哪一隻。
- **自己加一隻**：按**生物**旁的 **+**。再告訴其中一隻另一隻是來做什麼的，它們可以互傳訊息。
- **讓它們在同一個頻道講話**：按**頻道**旁的 **+** 把兩隻加進去。一隻講的另一隻聽得到，你也能在裡面講話。

想再用這個團隊開始，在左欄的對話按右鍵 → **儲存這個團隊…**：之後它出現在**新對話** → **一個團隊**，也在 Studio 裡。也可以像下面那樣寫配方。兩隻大約用掉一隻兩倍的 token：分工不同時才值得，例如一隻寫、一隻檢查。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 把團隊寫成配方 | | | 含 `terrarium.yaml` 的資料夾 |
| 啟動 | **新對話** → **一個團隊** | | `kt run <recipe>`、`kt ui <recipe>` |
| 在執行中的對話加生物或頻道 | 對話裡**生物**或**頻道**旁的 **+**；關係圖 → **新增** | 關係圖頁（`alt+2`）或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改誰聽得到誰 | 頻道的成員；關係圖 | 關係圖頁 | 配方裡的 `channels` 和 `output_wiring` |
| 設團隊能長多大 | 設定 → **行為**；單隻生物在關係圖裡它的詳細資料 | `ctrl+k` → **開出來的生物** | `kt config spawn` |

## 設定結構

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # 這個團隊自己的分工說明，和生態瓶放一起
  creatures:
    - name: swe
      base_config: "@kt-biome/creatures/swe"
      output_wiring: [reviewer]            # 一定會走的路：swe 每做完一輪 → reviewer
      channels:
        listen:   [tasks, feedback]
        can_send: [status]
    - name: reviewer
      base_config: "@kt-biome/creatures/swe"
      system_prompt_file: prompts/reviewer.md   # 審閱者的工作寫在提示詞裡
      channels:
        listen:   [status]
        can_send: [feedback, results, status]  # 看情況：通過 → results，退回 → feedback
  channels:
    tasks:    "團隊拉取的工作項"
    feedback: "送回作者的審閱備註"
    results:  "已通過的草稿"
    status:   "大家都看得到的進度"
```

- **`creatures`**：寫法和單獨的生物一樣，一樣能繼承。多了 `channels.listen`、`channels.can_send` 和選填的 `output_wiring`。
- **`channels`**：頻道名稱，後面可以寫一句說明。頻道裡的話，在聽的生物全部收到。
- **`output_wiring`**：這隻每做完一輪，輸出自動送給這些對象。見[輸出接線](#輸出接線)。
- **`root`**：選填，跟使用者講話的那隻，是特權生物，見下面。kt-biome 沒有通用的 `root`，每個生態瓶有自己的 `prompts/root.md`。

欄位參考：[設定檔參考](../reference/configuration.md)。

### 生物的輸入

配方裡的生物用自己設定的 `input`，所以 webhook 或聊天機器人可以叫醒整個團隊。從終端機讀字的輸入（`cli`、`tui`，或沒寫）不啟動，因為一個終端機沒辦法同時給整個團隊用；你打的字給誰由 `kt run` 決定（看[命令列參考](../reference/cli.md)的 `--mode`）。在 Studio 或 `kt serve` 開的對話、以及接著做的對話不跑這些輸入，訊息從連上的畫面來。

生物自己帶了輸入、而你只想讓它當團隊一員時，在配方裡拿掉：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

<a id="recipe-只管圖結構"></a>

## 配方只管圖的結構

配方只寫有哪些生物、頻道、怎麼接，不寫引擎設定。所以配方裡**沒有任何 [Drive](../concepts/multi-agent/drive.md) 欄位**：不能開關它、不能選種類、不能先建幾個。舊配方照樣能用。

Drive 設定是建 `Terrarium(...)` 時的參數，和配方分開：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# Drive 的設定給引擎；配方只加生物、頻道和接線。
# 引擎裡每隻生物都拿到這些能力，配方建的也是。
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... 之後在這裡用 service 建 Drive ...
```

`from_recipe`、`resume`、`with_creature` 也收同樣參數。同一份配方放進設定不同的兩個引擎，能用的 Drive 可能不同。網頁、TUI 和 `kt` 從 [`drive-settings.yaml`](../reference/configuration.md) 讀這些設定，直接用引擎時不會。見[從 Python 使用 Drive](programmatic-drive.md)。

<a id="自動建立的頻道"></a>

## 自動多出來的頻道

KT 一定會建：

- 每隻生物一條同名頻道，別人用 `send_channel` 單獨找它。
- 有 `root` 時再加一條 `report_to_root`：每隻生物都能在那裡講話，只有 root 在聽。

這些不用自己寫。

<a id="頻道怎麼接起來"></a>

## 頻道怎麼運作

生物 `listen` 裡的每個頻道，KT 都裝一個 `ChannelTrigger` 把每則訊息帶給它（[誰立刻讀](#誰立刻讀)）。系統提示詞有一小段寫它聽哪些、能在哪些講話；特權生物能在圖裡所有頻道講話。

每隻生物都有 `send_channel` 工具，參數 `channel` 和 `message`；`reply_to` 回覆某則訊息並引用開頭。每則訊息帶一個短 id。

## 在頻道裡說話

網頁上頻道就是一間聊天室。在對話左邊清單的**頻道**底下選它。

- 你寫的話每隻在聽的生物都收到。你的訊息在右邊。
- **@** 選一個名字寫進訊息。那隻馬上讀，其他生物也收到。`all` 是所有生物。
- 訊息上的**回覆**引用那則。
- 聊天室旁的成員清單顯示誰在聽、誰能寫，也能在那裡改。對話裡的生物點一下加入，**新增生物…** 啟動另一隻，移出後能復原。
- 新成員收到之前還沒人回應的訊息：最近 200 則裡沒人用**回覆**答、也沒點名別人的那些。點到它名字的馬上讀；其餘取最後 20 則和下一輪一起讀。更早的全部可以自己用 `group_channel` 讀。
- 成員清單也能只停一隻：**停下 …** 結束它正在做的事，其他繼續。
- 有生物在工作時輸入框旁有紅色停止鍵，一次停全部，團隊一直互回時也停得下。它們在那之前互講的話不會不見，你下一則訊息來時一起讀。

讀到哪裡跟著對話一起存：換頁面、換手機、過幾天再來，都從**新訊息**那條線開始。首頁對話那一列顯示聊天室最新一則和幾則未讀。

想知道決定了什麼，打開成員清單：上面有**決定**，**在 #… 裡找**能用內容或寫的人找訊息，選一則跳到它在聊天室的位置。生物能用 `send_channel` 的 `decision` 標自己的訊息；你能用**標記為決定**標任何一則，也能取消。

ktui 裡頻道是其中一個對話，`alt+↑`、`alt+↓` 切過去；`/find` 列出決定、也能找訊息。見 [ktui](ktui.md)。

<a id="跑生態瓶"></a>

### 誰立刻讀

寫 `@名字`，那隻馬上讀你的訊息；`@all` 是全部。沒點名時由正在對話的生物回；沒人在對話就全部讀，每隻也知道還有誰在讀。要把事交給某隻就點名；不點名可能好幾隻一起動手。兩則訊息交錯時，讀的那方知道對方寫時還沒讀到自己上一則。生物之間沒點名的話，其他生物晚點一起讀。訊息下面的**稍後再讀**列出它們：按名字或按整行讓全部現在就讀。`kt ui` 裡選訊息按 `n` 或打 `/now` 一樣。

什麼時候讀：頻道的在成員那裡設；單一生物的在那裡的**什麼時候讀...**；整個 KT 的在「設定」→ **行為**。見[頻道訊息什麼時候讀](../reference/configuration.md#頻道訊息什麼時候讀)。

## 啟動生態瓶

```bash
kt ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 看得到整個團隊：每隻生物、每條頻道是一個對話，`alt+↑`、`alt+↓` 切換。你在頻道寫的字以 `human` 身分送出，沒 root 的團隊就這樣拿到第一件工作。關係圖頁（`alt+2`）看誰聽誰。網頁上用**新對話**啟動團隊。

`kt ui` 和 `kt run` 後面能寫生物的地方也都能寫配方：放 `terrarium.yaml` 的資料夾、配方檔案，或套件裡的配方。`kt run` 適合寫在腳本裡或沒人看著的團隊：

- `--mode ktui|tui|cli`：介面。不給時在終端機打的字給 root；有成員帶觸發器或啟動提示（例如聊天機器人或計時器叫醒的團隊）就不需要終端機
- `--llm <profile>`：每隻都改用這個模型
- `--session <path>` / `--no-session`：存哪裡，或不存
- `--add <creature>` / `--channel <name>`：這次多加幾隻或幾條頻道

`/channels` 列出正在對話的生物聽哪些、能在哪些講。`--mode tui`、`cli` 是比較舊的介面，見[在終端機裡用好幾隻生物](cli-multi-creature.md)。

<a id="特權節點root模式"></a>

## 帶團隊的生物（`root:`）

配方裡的 `root:` 讓一隻生物成為[特權生物](../concepts/glossary.md#privileged-node--特權節點)。它也在團隊裡，但是：

- 自動收聽圖裡的每一條頻道。
- 收 `report_to_root` 的話，其他生物都能在那裡回報。
- 能在圖裡所有頻道講話，不用寫 `can_send`。特權生物都這樣。
- 能用[群組工具](../concepts/glossary.md#group-tools--群組工具)管整張圖。其他成員有同樣工具，只能用在自己團隊。
- 提示詞裡有一段團隊現況：有哪些生物和頻道、誰聽誰講、輸出接哪。團隊變了會更新。
- 生態瓶在 TUI 或 CLI 模式跑時，跟使用者講話的就是它。

想只跟一隻講話、讓它分派工作時用 root；只在背景合作的團隊不需要。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 這個團隊自己的分工說明
```

kt-biome 沒有通用 `root`。每個生態瓶有自己的 `root:` 和 `prompts/root.md`，提示詞裡可以直接寫團員名字（「寫程式的事交給 `driver`」）。管理工具和團隊現況由 KT 自動加上。

為什麼這樣設計，見[概念：特權生物](../concepts/multi-agent/privileged-node.md)。

<a id="執行期熱插拔"></a>

## 執行中加人、換人

root 能用工具做，你也能在程式裡直接對引擎做：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester 一開始自己一張圖，connect() 會把兩張圖併起來。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

`connect()` 接起兩張圖時併成一張：共用的東西合在一起、對話也併成一份（`parent_session_ids` 記來源），新加入的開始聽頻道。`disconnect()` 讓一隻不再聽另一隻，頻道其他聽眾照聽。它可能把圖分成兩張，兩邊各拿一份原本的對話。可跑的例子：[`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

併起來的對話保留使用者取的名稱。兩邊都沒有或都有時沿用 `into` 指的那隻的對話名稱；沒給 `into` 就用生物多的那個，再看哪個先開始。

傳話、接線和群組訊息只找同一張圖裡的對象。最好用生物 ID；名稱只有在圖裡不重複時可用。對象不明確、已經不在或在別張圖時拒絕，也不會自動接兩張圖；要接先 `connect()`。

生物自己也能做同樣的事，用群組工具：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。一般生物改自己團隊，特權生物改整張圖。團隊大小有上限，見[特權生物](../concepts/multi-agent/privileged-node.md#團隊可以長多大)。

新成員需要知道團隊裡某隻已經知道的事時，讓那隻[分化成兩隻](become-two.md)。

這樣可以臨時加一隻專做某件事的生物，不用重啟。它馬上聽得到頻道，提示詞也寫它在團隊的位置。

<a id="觀察模式-debug-用"></a>

## 從旁觀察（除錯用）

看頻道不會拿走裡面的話，該收的生物照收。程式裡可以訂閱引擎事件、只留頻道訊息：

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
        print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

網頁和 ktui 裡打開頻道就看得到。

<a id="程式化生態瓶"></a>

## 在 Python 裡使用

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

更多寫法（事件訂閱、熱插拔、獨立和配方共存）看[從 Python 使用](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 可跑的腳本（`terrarium_recipe.py`、`terrarium_hotplug.py`）。

引擎之上的管理工作（套件、執行中的對話、存下的紀錄、連上的方式、編輯器的流程），用 [`Studio`](studio.md)。

## 輸出接線

用頻道時生物要**記得**呼叫 `send_channel`。有些事每次一定要發生，例如 coder 寫完 runner 就要跑。這時用**輸出接線**，不用靠生物記得。

在生物設定寫好輸出給誰。它每做完一輪 KT 就送過去，對方收到 `creature_output` 事件。

```yaml
# terrarium.yaml 的 creature 區塊
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # 簡寫 = {to: runner, with_content: true}
    - { to: root, with_content: false }   # 只通知做完了，不帶內容
  channels:
    listen: [reverts, team_chat]
    can_send: [team_chat]
```

所有欄位見[設定檔參考](../reference/configuration.md#輸出接線)。常用的：

- **`to: <creature-name>`**：同一生態瓶的另一隻。
- **`to: root`**：配方 `root:` 那隻。用來通知很方便，它不用聽頻道。
- **`with_content: false`**：不帶內容，只告訴對方這一輪結束。
- **`prompt` / `prompt_format`**：對方看到的文字可以自己寫。

### 什麼時候用接線、什麼時候用頻道

用**輸出接線**：

- 輸出每次給同一個對象。
- 你想知道它做完了，又不想靠生物記得說。
- 工作是一直線，或每次回到開頭的迴圈。

用**頻道**：

- 要看情況決定給誰。例如審閱者通過或退回；接線不能分岔，頻道可以。
- 講給大家聽的話，例如進度和團隊聊天。
- 好幾隻都會講、好幾隻都在聽。

可以一起用。[`auto_research`](examples.md) 固定步驟（ideator → coder → runner → analyzer）用接線，analyzer 決定留或丟、團隊進度用頻道。

<a id="接收端看到接線事件時會怎樣"></a>

### 收到接線的輸出時

對方在忙時下次用完工具時讀到；閒著時馬上開始一輪。畫面上跟一般一輪一樣。對方的外掛能在 `on_event` 看到。

### 接成一圈的生物

兩隻互相接線的生物，每做完一輪就叫醒對方。第三圈起 KT 告訴收到的那隻（也告訴你）這是一個圈、第幾圈。沒事做的生物不寫回答就結束這一輪，輸出不再傳下去，圈就停。什麼都沒做、只重複上次回答也一樣。你傳下一則訊息重新算。

<a id="如實定位"></a>

## 現在到哪裡了

頻道（生物決定說不說）和輸出接線（每次自動送）已經夠現在大部分團隊用。kt-biome 的生態瓶兩種都用：固定步驟接線，看情況和團隊聊天用頻道。

還沒定的：畫面上接線事件沒有頻道清楚；接線不能分岔，要不要加一個小小的 `when:` 條件，看實際使用再決定；只送最後一輪回答（`last_round`）、連前面幾輪一起送（`all_rounds`），還是送摘要，也還沒定。都在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

一隻自己就能拆開工作的話，用 **sub-agent** 比較簡單，大部分「只是想把 context 分開」的情況都是。真的需要不同生物合作、每隻也要能單獨跑時才用生態瓶。

## 疑難排解

- **團隊不動、沒人講話。** 最常見是該講的忘了 `send_channel`。兩個辦法：
  - 每次都要送的改用 `output_wiring:`，KT 不會忘。
  - 看情況的，在它的提示詞把這條頻道寫清楚。ktui 或網頁打開那條頻道看實際發生什麼。
- **生物對頻道沒反應。** 看 `listen` 有沒有這條。在它對話打 `/channels` 看聽哪些。訊息下面寫**稍後再讀**時它已收到、會和後面的一起讀；寫 `@名字` 就立刻讀。
- **root 不知道其他生物在幹嘛。** 有 `root:` 時每隻都能在 `report_to_root` 回報。程式加的生物要在 root 的圖裡才行，`connect()` 前看不到。不想靠記得回報，`output_wiring` 加 `{to: root, with_content: false}`。
- **接線對象沒收到。** 看是不是同一生態瓶、有沒有在跑。找不到或停著會跳過並在 log 寫一行。
- **生物多時啟動慢。** 每隻各自準備，時間隨數量增加。

## 延伸閱讀

- [生物](creatures.md)：團隊每一員都是一隻生物。
- [組合](composition.md)：只要小流程、不需整個生態瓶時用 Python 寫。
- [從 Python 使用](programmatic-usage.md)：`Terrarium` 引擎。
- [概念：生態瓶](../concepts/multi-agent/terrarium.md)：為什麼長這樣。

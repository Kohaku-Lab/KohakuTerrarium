---
title: 生態瓶
summary: 讓好幾隻生物一起工作：用頻道說話、把每一輪的輸出接給下一隻、讓一隻帶領團隊、執行中加人或換人。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 生態瓶

這一頁給想讓好幾隻生物一起工作的人。

**生態瓶**是執行所有生物的引擎。只有一隻生物時，它是一張只有一個點的圖；一個團隊則是用頻道連起來的圖。誰連著誰、頻道裡的話送給誰、每一輪的輸出送到哪裡、生物什麼時候開始和結束、工作階段存在哪裡，都由引擎管。引擎自己沒有模型，也不思考，思考的是裡面的生物。生物不需要知道自己在生態瓶裡：它只知道自己聽哪些頻道、能在哪些頻道說話。

`terrarium.yaml` 是一份**配方**，寫著要有哪些生物、哪些頻道、怎麼連。引擎照著它把團隊建起來。

先讀概念：[生態瓶](../concepts/multi-agent/terrarium.md)、[特權生物](../concepts/multi-agent/privileged-node.md)、[會變動的圖](../concepts/multi-agent/dynamic-graph.md)、[頻道](../concepts/modules/channel.md)。

需要的零件都有了：頻道、輸出接線、執行中加人、從旁觀察、向 root 回報，kt-biome 的三個生態瓶全部用上了。還在摸索的是怎麼用最好，見下面的[現在到哪裡了](#現在到哪裡了)和 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

## 讓兩隻生物一起做

不需要寫檔案。在執行中的工作階段裡：

- **直接跟正在聊的生物說**：「找第二隻生物來檢查你的工作。」它會加一隻、把事情交代給它，再告訴你結果。你也可以指定要用哪一隻。
- **自己加一隻**：按 **生物** 旁的 **+**。再告訴其中一隻另一隻是來做什麼的，它們可以寫訊息給對方。
- **讓它們在同一個頻道裡說話**：按 **頻道** 旁的 **+**，把兩隻都加進去。一隻說的話另一隻聽得到，你也可以在裡面說話。

想再次用這個團隊開始，就在左欄的工作階段上按右鍵 → **儲存這個團隊…**：之後它會出現在 **新工作階段** → **一個團隊**，
也在 Studio 裡。也可以像下面那樣寫一份配方。兩隻大約用掉一隻的兩倍 Token：
分工不同時才值得，例如一隻寫、一隻檢查。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 把一個團隊寫成配方 | | | 含有 `terrarium.yaml` 的資料夾 |
| 啟動 | **新工作階段** → **一個團隊** | | `kt run <recipe>`、`kt-ui <recipe>` |
| 在執行中的工作階段加入生物或頻道 | 工作階段裡 **生物** 或 **頻道** 旁的 **+**；關係圖 → **新增** | 關係圖頁（`alt+2`），或 `/spawn` | `kt run` 的 `--add`、`--channel` |
| 改變誰聽得到誰 | 頻道的成員；關係圖 | 關係圖頁 | 配方裡的 `channels` 與 `output_wiring` |
| 設定團隊能長多大 | 設定 → **行為**；單隻生物則在關係圖裡它的詳細資料 | `ctrl+k` → **衍生的生物** | `kt config spawn` |

## 設定結構

```yaml
terrarium:
  name: swe-team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md    # 這個團隊自己的分工說明，和生態瓶放在一起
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

- **`creatures`**：寫法和單獨的生物一樣，一樣可以繼承。多了 `channels.listen`、`channels.can_send` 和選填的 `output_wiring`。
- **`channels`**：頻道的名字，後面可以寫一句說明。每個頻道裡的話，在聽的生物全都會收到。
- **`output_wiring`**：這隻生物每做完一輪，輸出就自動送給這些對象。見[輸出接線](#輸出接線)。
- **`root`**：選填，和使用者說話的那一隻，它是特權生物，見下面。kt-biome 沒有通用的 `root`，每個生態瓶有自己的 `prompts/root.md`。

欄位參考：[設定檔參考](../reference/configuration.md)。

### 生物的輸入

配方裡的生物會用自己設定裡的 `input`，所以 webhook 或聊天機器人可以叫醒整個團隊。從終端機讀字的輸入（`cli`、`tui`，或沒有寫）不會啟動，因為一個終端機沒辦法同時給整個團隊用；你打的字給誰，由 `kt run` 決定（見 [命令列參考](../reference/cli.md)的 `--mode`）。在 Studio 或 `kt serve` 啟動的工作階段，以及恢復的工作階段，不會執行這些輸入，訊息從連上的畫面來。

生物自己帶了輸入，而你只想讓它當團隊的一員時，在配方裡拿掉：

```yaml
creatures:
  - name: triage
    base_config: ./creatures/webhook_bot
    no_inherit: [input]
    input: { type: none }
```

<a id="recipe-只管圖結構"></a>

## 配方只管圖的結構

配方只寫有哪些生物、哪些頻道、怎麼連，不寫引擎的設定。所以配方裡**沒有任何[驅力](../concepts/multi-agent/drive.md)的欄位**：不能打開或關掉它，不能選種類，也不能先建立幾個。舊的配方照樣能用。

驅力的設定是建立 `Terrarium(...)` 時的參數，和配方分開：

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)

# 驅力的設定給引擎；配方只加入生物、頻道和接線。
# 引擎裡的每隻生物都會得到這些能力，配方建立的也是。
async with Terrarium(
    session_dir="runs/",
    drive_config=DriveRuntimeConfig(enabled=True),
    drive_registrations=default_registrations(),
) as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    # ... 之後在這裡用 service 建立驅力 ...
```

`from_recipe`、`resume` 和 `with_creature` 也接受同樣的參數。同一份配方放進兩個設定不同的引擎，能用的驅力可能不同。網頁、TUI 和 `kt` 會從 [`drive-settings.yaml`](../reference/configuration.md)讀這些設定，直接使用引擎時則不會。見[從 Python 使用驅力](programmatic-drive.md)。

<a id="自動建立的頻道"></a>

## 自動多出來的頻道

KT 一定會建立：

- 每隻生物一條和它同名的頻道，別人可以用 `send_channel` 單獨找它。
- 有 `root` 時，再加一條 `report_to_root`：每隻生物都能在那裡說話，只有 root 在聽。

這些不用自己寫。

<a id="頻道怎麼接起來"></a>

## 頻道怎麼運作

生物在 `listen` 裡的每個頻道，KT 都會裝上一個 `ChannelTrigger`，把每則訊息帶給它（[誰立刻讀](#誰立刻讀)）。系統提示詞裡會有一小段，寫著它聽哪些頻道、能在哪些頻道說話；特權生物能在圖裡所有頻道說話。

每隻生物都有 `send_channel` 工具，參數是 `channel` 與 `message`；`reply_to` 用來回答某一則訊息，並引用它的開頭。每則訊息都帶著一個短的 id。

## 在頻道裡說話

在網頁上，頻道就是一間聊天室。在工作階段左邊的清單裡，從 **頻道** 底下選它。

- 你寫的話，每隻在聽的生物都會收到。你的訊息在右邊。
- **@** 用來選一個名字寫進訊息。那隻生物會立刻讀，其他生物也會收到這則訊息。`all` 是所有生物。
- 訊息上的 **回覆** 會引用那則訊息。
- 聊天室旁邊的成員清單顯示誰在聽、誰會寫，也可以在那裡修改。工作階段裡的生物點一下就能加入，**新增生物…** 會啟動另一隻，移出之後可以復原。
- 新成員會收到之前還沒有人回應的訊息：最近 200 則裡，沒有人用**回覆**回答、也沒有點名別人的那些。點到它名字的，它立刻讀；
  其餘的取最後 20 則，和它的下一個回合一起讀。更早的全部訊息，它可以自己用 `group_channel` 讀。
- 成員清單也可以只停下一隻生物：**停下 …** 會結束它正在做的事，其他生物繼續。
- 有生物在工作時，輸入框旁邊會有紅色的停止鍵。它會一次停下全部生物，團隊一直互相回話時也停得下來。它們在那之前互相說的話不會不見，等你下一則訊息來時會一起讀。

讀到哪裡會跟著工作階段一起存：換一個頁面、換成手機，或過幾天再來，都從**新訊息**那條線開始。首頁上工作階段那一列會顯示聊天室裡最新的一則訊息，以及有幾則還沒讀。

想知道決定了什麼，就打開成員清單：上面有**決定**，**在 #… 裡找** 則可以用內容或寫的人找訊息，選一則就會跳到它在聊天室裡的位置。生物可以在 `send_channel` 用 `decision` 標記自己的訊息；你可以用**標記為決定**標記任何一則，也可以再取消。

在 ktui 裡，頻道是其中一個對話，用 `alt+↑` 與 `alt+↓` 切換過去；`/find` 會列出它的決定，也能找訊息。見 [ktui](ktui.md)。

<a id="跑生態瓶"></a>

### 誰立刻讀

寫 `@名字`，那隻生物就立刻讀你的訊息；`@all` 是所有生物。沒有點名時，由正在對話的生物回答；
沒有誰在對話，就全都讀，每一隻也會知道還有誰在讀。要把事情交給某一隻，就點它的名；不點名，
可能好幾隻同時動手。兩則訊息交錯時，讀的一方會知道對方寫的時候還沒讀到自己的上一則。生物之間沒點名的話，其他生物稍後一起讀。訊息下方的**稍後再讀**列出它們：
按名字，或按整行讓所有生物，現在就讀。在 `kt ui` 裡，選了訊息按 `n`，或輸入 `/now`，也一樣。

什麼時候讀，頻道的在成員那裡設；單獨一隻生物的，在那裡的**什麼時候讀...**；整個 KT 的在
設定 → **行為**。見[頻道訊息什麼時候讀](../reference/configuration.md#頻道訊息什麼時候讀)。

## 啟動生態瓶

```bash
kt-ui @kt-biome/terrariums/swe_team
```

[ktui](ktui.md) 可以看到整個團隊：每隻生物、每條頻道都是一個對話，用 `alt+↑` 與 `alt+↓` 切換。你在頻道裡寫的話會以 `human` 的身分送出，沒有 root 的團隊就這樣拿到第一件工作。關係圖頁（`alt+2`）可以看到誰聽誰的。在網頁上，用**新工作階段**啟動團隊。

`kt-ui` 和 `kt run` 後面可以寫生物的地方，也都可以寫配方：放著 `terrarium.yaml` 的資料夾、配方檔案，或套件裡的配方。`kt run` 適合寫在腳本裡，或沒有人看著的團隊：

- `--mode ktui|tui|cli`：介面。不給 `--mode` 時，在終端機裡打的字會交給 root；如果有成員帶觸發器或啟動提示（例如由聊天機器人或計時器叫醒的團隊），就不需要終端機
- `--llm <profile>`：每隻生物都改用這個模型
- `--session <path>` / `--no-session`：存在哪裡，或不存
- `--add <creature>` / `--channel <name>`：這一次多加幾隻生物或幾條頻道

`/channels` 會列出正在對話的生物聽哪些頻道、能在哪些頻道說話。`--mode tui` 和 `--mode cli` 是比較舊的介面，見[在終端機裡用好幾隻生物](cli-multi-creature.md)。

<a id="特權節點root模式"></a>

## 帶領團隊的生物（`root:`）

配方裡的 `root:` 會讓一隻生物成為[特權生物](../concepts/glossary.md#privileged-node--特權節點)。它也在團隊裡，但是：

- 聽圖裡所有的頻道。
- 收到 `report_to_root` 裡的話，其他生物都能在那裡回報。
- 能在圖裡所有頻道說話，不必寫 `can_send`。特權生物都是這樣。
- 能用[群組工具](../concepts/glossary.md#group-tools--群組工具)管理整張圖。其他成員有同樣的工具，只能用在自己的團隊上。
- 提示詞裡會有一段團隊的現況：有哪些生物和頻道、誰聽誰說、輸出接到哪裡。團隊有變化時會更新。
- 和使用者說話的就是它。

想只和一隻生物說話、由它分派工作時用 root；只在背景合作的團隊不需要。

```yaml
terrarium:
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 這個團隊自己的分工說明
```

kt-biome 沒有通用的 `root`。每個生態瓶有自己的 `root:` 和 `prompts/root.md`，所以提示詞裡可以直接寫團員的名字（「寫程式的事交給 `driver`」）。管理用的工具和團隊的現況由 KT 自動加上。

為什麼這樣設計，見[概念：特權生物](../concepts/multi-agent/privileged-node.md)。

<a id="執行期熱插拔"></a>

## 執行中加人、換人

root 可以用工具做，你也可以在程式裡直接對引擎做：

```python
from kohakuterrarium import Terrarium

async with Terrarium() as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    tester = await engine.add_creature(
        "@kt-biome/creatures/swe", name="tester",
    )
    # tester 一開始自己一張圖，connect() 會把兩張圖合在一起。
    swe = engine["swe"]
    result = await engine.connect(swe, tester, channel="review")
    # result.delta_kind == "merge"
```

`connect()` 連起兩張圖時，會把它們合成一張：共用的東西合在一起，工作階段也合成一份（`parent_session_ids` 記著它從哪裡來），新加入的生物開始聽頻道。`disconnect()` 讓一隻生物不再聽到另一隻，頻道的其他聽眾照常聽到。它可能把圖分成兩張，這時兩邊各有一份原來的對話。可以執行的例子：[`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py)。

合併後的工作階段保留使用者取的名稱。兩邊都沒有或都有時，沿用 `into` 所指生物的工作階段名稱；沒有給 `into` 時，沿用生物較多的那個，再看哪個較早開始。

傳話、接線和群組訊息只會找同一張圖裡的對象。最好用生物的 ID；名稱只有在圖裡沒有重複時才可以用。對象不明確、已經不在，或在別的圖裡時，會被拒絕，也不會自動把兩張圖接起來；要接起來請先用 `connect()`。

生物自己也能做同樣的事，用的是群組工具：`group_add_node`、`group_remove_node`、`group_control_node`、`group_channel`、`group_wire`。一般生物改變自己的團隊，特權生物改變整張圖。團隊能長多大有上限，見[特權生物](../concepts/multi-agent/privileged-node.md#團隊可以長多大)。

新成員需要知道團隊裡某隻生物已經知道的事時，就讓那隻生物[分化成兩隻](become-two.md)。

這樣可以臨時加一隻專門做某件事的生物，不必重新啟動。它馬上就能聽到頻道裡的話，提示詞裡也寫著自己在團隊裡的位置。

<a id="觀察模式-debug-用"></a>

## 從旁觀察（除錯用）

看頻道不會拿走裡面的話，該收到的生物照樣收到。在程式裡可以訂閱引擎的事件，只留頻道訊息：

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(EventFilter(kinds={EventKind.CHANNEL_MESSAGE})):
        print(f"[{ev.channel}] {ev.creature_id}: {ev.payload}")
```

在網頁和 ktui 裡，打開頻道就看得到。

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

更多寫法 (事件訂閱、熱插拔、獨立 + recipe 共存) 看 [從 Python 使用](programmatic-usage.md)，以及 [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code) 裡可執行的腳本 (`terrarium_recipe.py`、`terrarium_hotplug.py`)。

新的程式請用 `Terrarium`。

## 輸出接線

用頻道時，生物要**記得**呼叫 `send_channel`。有些事每次都一定要發生，例如 coder 寫完，runner 就要執行它寫的東西。這種時候用**輸出接線**，不必靠生物記得。

在生物的設定裡寫好輸出要送給誰。它每做完一輪，KT 就把輸出送過去，對方會收到一個 `creature_output` 事件。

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

所有欄位見[設定檔參考](../reference/configuration.md#輸出接線)。常用的有：

- **`to: <creature-name>`**：同一個生態瓶裡的另一隻生物。
- **`to: root`**：配方裡 `root:` 寫的那一隻。用來通知它很方便，它不必聽任何頻道。
- **`with_content: false`**：不帶內容，只告訴對方這一輪結束了。
- **`prompt` / `prompt_format`**：對方看到的文字可以自己寫。

### 什麼時候接線、什麼時候用頻道

這些情況用**輸出接線**：

- 輸出每次都送給同一個對象。
- 你想知道它做完了，但不想靠生物記得說。
- 工作是一條直線，或是每次都回到開頭的迴圈。

這些情況用**頻道**：

- 要看情況決定送給誰。例如審閱者通過或退回；接線不能分岔，頻道可以。
- 說給大家聽的話，例如進度和團隊聊天。
- 好幾隻都會說、好幾隻都在聽。

兩種可以一起用。[`auto_research`](examples.md) 固定的步驟（ideator → coder → runner → analyzer）用接線，analyzer 決定留下還是丟掉，以及團隊的進度，用頻道。

<a id="接收端看到接線事件時會怎樣"></a>

### 收到接線的輸出時

對方正在忙的時候，會在下一次用完工具時讀到；閒著的時候，會馬上開始一輪。畫面上看起來和一般的一輪一樣。對方的外掛可以在 `on_event` 裡看到這個事件。

### 接成一圈的生物

兩隻互相接線的生物，每做完一輪就會叫醒對方。從第三圈開始，KT 會告訴收到的生物（也告訴你）這是一個圈、現在是第幾圈。沒有事要做的生物不寫回答就結束這一輪，輸出不會再傳下去，圈就停了。什麼都沒做、只重複上一次的回答時也一樣。你傳下一則訊息時會重新開始算。

<a id="如實定位"></a>

## 現在到哪裡了

頻道（生物自己決定說不說）和輸出接線（每次自動送）已經夠現在大多數的團隊用。kt-biome 的生態瓶兩種都用：固定的步驟用接線，要看情況的和團隊聊天用頻道。

還沒有定下來的：畫面上接線的事件看得沒有頻道清楚；接線不能分岔，要不要加上條件，想看實際使用再決定；只送最後的回答，還是連過程一起送，也是。這些都在 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

如果一隻生物自己就能把工作拆開，用**子代理**比較簡單，多數「我只是想把上下文分開」的情況都是這樣。真的需要不同的生物一起合作，而且每一隻也要能單獨執行時，再用生態瓶。

## 疑難排解

- **團隊不動了，沒有人說話。** 最常見的原因是該說話的生物忘了用 `send_channel`。有兩個辦法：
  - 每次都要送的，改用 `output_wiring:`，KT 不會忘。
  - 要看情況的，在它的提示詞裡把這條頻道寫清楚一點。在 ktui 或網頁打開那條頻道，看看實際發生了什麼。
- **生物對頻道裡的話沒有反應。** 看看 `listen` 裡有沒有這條頻道。在它的對話輸入 `/channels` 就看得到它聽哪些。訊息下方寫著**稍後再讀**時，它已經收到，會和接下來的一起讀；寫 `@名字` 就立刻讀。
- **root 不知道其他生物在做什麼。** 有 `root:` 時，每隻生物都能在 `report_to_root` 回報。用程式加入的生物要在 root 的圖裡才行，在 `connect()` 之前它看不到。不想靠生物記得回報，就在 `output_wiring` 加上 `{to: root, with_content: false}`。
- **接線的對象沒收到。** 看看它是不是在同一個生態瓶裡、有沒有在執行。找不到對象或對象停著時，會跳過，並在日誌裡寫一行。
- **生物很多時啟動很慢。** 每一隻都要各自準備，所以時間隨著數量增加。

## 延伸閱讀

- [生物](creatures.md)：團隊裡的每一員都是一隻生物。
- [組合](composition.md)：只要一個小流程、不需要整個生態瓶時，用 Python 寫。
- [從 Python 使用](programmatic-usage.md)：`Terrarium` 引擎。
- [概念：生態瓶](../concepts/multi-agent/terrarium.md)：為什麼長這樣。

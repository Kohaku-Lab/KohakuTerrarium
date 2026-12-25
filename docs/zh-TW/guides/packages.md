---
title: 套件
summary: 用 kt install 安裝套件包、kohaku.yaml manifest、@pkg/ 參照，以及發佈你自己的套件包。
tags:
  - guides
  - package
  - distribution
---

# 套件

這一頁說明怎麼安裝別人做的生物、工具與外掛，以及怎麼做自己的套件。

一個 KohakuTerrarium 套件就是一個帶 `kohaku.yaml` manifest 的目錄。裡面可以放生物、生態瓶、自訂工具、外掛、觸發器、I/O 模組、程序性 skill、控制器指令、使用者 slash 指令、提示詞片段、framework-hint 覆寫與 LLM preset。`kt install` 會把它放到 `~/.kohakuterrarium/packages/<name>/` 底下，之後就能用 `@<name>/path` 語法參照裡面的任何東西。

概念入門：[邊界](../concepts/boundaries.md)，套件就是框架讓「分享可重用元件」變便宜的方式。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 尋找並安裝 | **資源庫** → **瀏覽** | | `kt marketplace search`、`kt install @<name>` |
| 從網址、資料夾或 zip 檔安裝 | **資源庫** → **從來源安裝** | | `kt install <網址、資料夾或 zip 檔>` |
| 看裝了什麼 | **資源庫** → **已安裝** | 全螢幕（`ctrl+t`）的設定（`alt+5`） → **套件** | `kt list` |
| 更新 | **資源庫** → **已安裝** → **更新** | | `kt update <name>`、`kt update --all` |
| 解除安裝 | **資源庫** → **已安裝** → **解除安裝** | | `kt uninstall <name>` |
| 修改套件的檔案 | **資源庫** → **已安裝** → **編輯檔案** | | `kt edit @<package>/creatures/<name>` |
| 加入另一個市集 | **資源庫** → 齒輪 **市集來源** | | `kt marketplace add` |

## 官方套件包：`kt-biome`

大多數人安裝的第一個套件是 `kt-biome`：展示用套件包，內含生物 `swe`、`researcher`、`general`，生態瓶 `swe_team`、`deep_research`、`adaptive_team`，還有幾個外掛與工具。

```bash
kt install @kt-biome
kt run @kt-biome/creatures/swe
```

`@kt-biome` 這個短寫透過市集解析 (見下文)；想繞過市集的話，`kt install https://github.com/Kohaku-Lab/kt-biome.git` 一樣可以用。

要做自己的套件包時，把 `kt-biome` 當參考範本來研究。

## Manifest：`kohaku.yaml`

```yaml
name: my-pack
version: "0.1.0"
description: "My shared agent components"

creatures:
  - name: researcher           # folder at creatures/researcher/

terrariums:
  - name: research_team        # folder at terrariums/research_team/

tools:
  - name: my_tool
    module: my_pack.tools.my_tool
    class: MyTool

plugins:
  - name: my_guard
    module: my_pack.plugins.my_guard
    class: MyGuard

subagents:
  - name: mapper               # a SubAgentConfig in the module
    module: my_pack.subagents.mapper

io:
  - name: mail_input
    module: my_pack.io.mail
    class: MailInput

triggers:
  - name: webhook
    module: my_pack.triggers.webhook
    class: WebhookTrigger

skills:
  - name: repo-surgery
    path: skills/repo-surgery
    description: Shared repo surgery workflow

commands:
  - name: handoff
    module: my_pack.commands.handoff
    class: HandoffCommand

user_commands:
  - name: deploy
    module: my_pack.user_commands.deploy
    class: DeployCommand

prompts:
  - name: house-rules
    path: prompts/house-rules.md

framework_hints:
  framework.execution_model: |
    Use background work aggressively, but never duplicate it.

llm_presets:
  - name: my-custom-model
    provider: openrouter
    model: qwen/qwen3-8b
    max_context: 40960

python_dependencies:
  - httpx>=0.27
  - pymupdf>=1.24

packages:                       # 這個套件需要的其他套件
  - "@kt-biome"
  - name: pots                  # 網址的名稱和套件不同時
    from: https://github.com/you/pottery.git
```

資料夾佈局：

```
my-pack/
  kohaku.yaml
  creatures/researcher/config.yaml
  terrariums/research_team/terrarium.yaml
  prompts/house-rules.md
  skills/repo-surgery/SKILL.md
  module_words/de.json         # 選項的德文名稱
  my_pack/                     # 你的 Python 程式碼；KT 從這裡匯入，不用 pip 安裝
    tools/my_tool.py
    plugins/my_guard.py
    io/mail.py
    triggers/webhook.py
    commands/handoff.py
    user_commands/deploy.py
```

你的套件以前有、現在沒有的外掛，把它的項目留在清單裡，寫上 `replaced_by: <現在該用的外掛>`。設定裡還寫著它的生物照樣啟動，使用者會讀到該換成哪一個，各處的列表不再列出舊的。沒有別的外掛接替時改寫 `gone: true`，使用者讀到的就是這個條目的 `description`，`description_i18n` 裡有的話用他的語言：

```yaml
# kohaku.yaml
plugins:
  - name: old_jar
    module: my_pack.plugins.old_jar     # 設定裡寫的
    class: OldJarPlugin
    gone: true
    description: "The jar closes by itself now."
```

如果這個外掛曾經限制生物，就把有限制作用的選項寫在 `limits` 下，並寫上現在由哪個 `外掛.選項` 負責，沒有就留空：`limits: {max_flies: feeder.flies}`。選項分幾級時，也寫上真正有作用的那一級：`budget.turn_budget.hard`。在設定檔、存下的對話或「設定」的預設值裡設過它的人，會最先讀到這個上限已經無效，直到在新的地方設好為止。

套件或其中一項的 `description`，可以用 `description_i18n` 寫成其他語言；網頁和 ktui 顯示使用者的那一種：

```yaml
creatures:
  - name: researcher
    description: Looks things up and names its sources
    description_i18n:
      zh-TW: 查資料並附上來源
      de: Schlägt nach und nennt Quellen
```

Python 模組用點分路徑解析 (`my_pack.tools.my_tool:MyTool`)。設定檔用 `@my-pack/creatures/researcher` 解析。

這個套件或別的套件裡的生物，用 `name` 加上 `type: package` 使用 manifest 列出的東西：

<!-- kt-docs: not run: a package of your own -->
```yaml
# creatures/researcher/config.yaml
tools:
  - name: my_tool
    type: package
plugins:
  - name: my_guard
    type: package
    options:
      limit: 5
```

改了之後：設定檔從下一個使用那隻生物的對話生效。Python 程式碼和 `kohaku.yaml` 從 KT 的程序下次啟動時生效：`kt run` 就是下一次指令；伺服器用 `kt serve restart`；生物有自己的程序時，也可以用設定 → **行為** → **重新啟動生物**。

manifest 沒有寫 `creatures:` 或 `terrariums:` 時，`creatures/` 和 `terrariums/` 底下的每個資料夾都算。

[第一個套件](../tutorials/first-package.md)會帶你完整走一遍；`kt extension new <name>` 會替你寫出那個套件。在網頁上，[Studio 能把你做的東西做成套件](../tutorials/first-package-in-studio.md)。從自己的專案手動複製出來的資料夾在別處不能用：它的設定檔寫的是 `@/…`，指的是執行的人自己的專案。`kt install` 會提醒這件事。

`python_dependencies` (加上 `requirements.txt`，若存在的話) 由
`kt install` 透過 `sys.executable -m pip` 安裝，也就是裝進
KohakuTerrarium 自己所在的環境。在 launcher 管理的安裝（桌面應用）
裡，如果解譯器的 site-packages 不可寫或屬於 macOS 應用程式，會改裝進 KohakuTerrarium
私有的按 ABI 劃分的目錄（設定目錄下的 `runtime/package-deps/<abi>`），
並以目前 release 自帶的套件庫版本作為約束。傳 `--no-deps` 可以跳過。有函式庫裝不起來時，套件本身還是會放好：`kt install`
會說缺了什麼並以代碼 1 結束，網頁會標在那個套件上，按**安裝它們**（或執行
`kt update <name>`）就會再試一次。在 Python 裡，這個錯誤是 `PackageLibrariesError`。

自帶 Python 的 KT 換了新的 Python 時，會在第一次啟動時重新安裝這些函式庫，用 `--no-deps` 裝的套件除外。沒有網路時照常啟動，並說明缺了哪些套件的函式庫，下次啟動再試；`kt doctor` 會立即再試一次。

### 其他語言的選項

外掛和工具的選項叫什麼、是什麼意思，用英文寫在外掛的 [`option_schema()`](plugins.md) 和工具的 `runtime_option_schema()` 裡：`label` 和 `doc`。其他語言寫在 `kohaku.yaml` 旁邊的資料夾 `module_words` 裡，每種語言一個檔案：`zh-TW.json`、`zh-CN.json`、`ja.json`、`ko.json`、`de.json`。

<!-- kt-docs: not run: a package of your own -->
```json
{
  "settings.moduleInfo.plugin.my_guard.limit.label": "上限",
  "settings.moduleInfo.plugin.my_guard.limit.doc": "最多允許幾次呼叫。",
  "settings.moduleInfo.plugin.my_guard.mode.value.block": "擋下",
  "settings.moduleField.agent_names.label": "只給這些生物"
}
```

| 鍵 | 說的是 |
|-----|------|
| `settings.moduleInfo.<type>.<name>` | 模組做什麼；manifest 裡有它的 `description_i18n` 時以那個為準 |
| `settings.moduleInfo.<type>.<name>.<option>.label` | 選項的名稱；`.doc` 是說明，`.placeholder` 顯示在空的輸入框裡 |
| `settings.moduleInfo.<type>.<name>.<option>.value.<value>` | `values` 裡一個值的名稱 |
| `settings.moduleField.<option>.label`、`.doc`、`.placeholder` | 同上，用於套件裡幾個模組都有的選項 |
| `settings.moduleValue.<value>` | 同上，用於一個值 |

`<type>` 是 `plugin`、`tool`、`native_tool`（由模型的服務執行的工具）或 `subagent`。網頁、Studio、ktui 和 `/module` 都會顯示這些文字。檔案沒寫到的顯示英文；讀不了的檔案當作不存在。`kt validate` 會指出對不上任何模組、選項或值的鍵。KohakuTerrarium 2.x 不讀這個資料夾。

### 需要的其他套件

生物可以建立在別的套件的生物上（`base_config: "@kt-biome/creatures/swe"`），也可以用它的工具。把那個套件寫在 `packages:` 底下：寫 `kt install` 收的東西，或寫 `name` 和 `from`。安裝你的套件時，還沒有的會一起裝好；缺了它就啟動生物時，錯誤裡會有安裝它的指令。設定檔用到、這裡卻沒寫的套件，安裝時會提醒。Studio 做套件時會自己寫好這個清單。

### 其他 manifest 槽位

除了 `tools`、`plugins` 與 `llm_presets`，套件還可以提供：

- `io:`：由套件解析的輸入 / 輸出模組類別
- `chat_apps:`：用來聯絡 Gems 的聊天應用（[自訂模組](custom-modules.md#聊天應用)）
- `stickers:`：[貼圖包](stickers.md#自己的貼圖包)，寫 `name` 和資料夾的 `path`
- `triggers:`：由套件解析的觸發器類別
- `skills:`：生物可以發現的程序性 skill 包 (`SKILL.md`)
- `commands:`：控制器的 `##name##` 指令
- `user_commands:`：人可以打的 slash 指令
- `prompts:` / `templates:`：提示詞用的可重用 Jinja include 片段
- `framework_hints:`：套件層級覆寫內建的 framework-hint 文字

衝突政策刻意分成兩種：

- 工具 / 外掛 / I/O / 觸發器 / 使用者指令 / 控制器指令共用同一個
  名稱空間，衝突視為錯誤或必須明確覆寫；
- 程序性 skill 是例外：後者勝出 (last-wins)，作用域較窄的
  (專案 / 使用者 / 生物) 覆蓋套件附帶的版本。

### 網頁介面的 UI（`ui:`）

套件可以為網頁介面加入設定區塊、分頁、側欄群組、外掛側邊面板，以及聊天中的工具 / 觸發器渲染器。每一項貢獻都指明它的擁有者模組，它的元件用 `useOwner()` 與那個擁有者通訊。schema 見 [UI 擴充](ui-extensions.md)；`kt extension new <name> --ui` 會產生一個可以執行的範例。

### 自訂 LLM 後端 (`llm_backends:`)

套件可以在內建的 `openai`、`anthropic`、`codex` 等類型之外，新增一種後端類型
(與模型溝通的傳輸層)：

```yaml
llm_backends:
  - name: my-transport              # 成為合法的 backend_type
    module: my_pack.provider
    class: MyProvider
    display_name: My transport      # 選填，顯示在設定頁
    description: 設定頁上的一行說明。
    credentials: api_key            # api_key (預設) | external | none
    subscription: false             # 選填：由固定方案支付（預設：只有 external）
    model_discovery: true           # 選填，讓下面的模型目錄可以列出

llm_presets:
  - name: my-model
    provider: my-transport          # 上面的後端名稱
    model: real-model-id
    max_context: 200000
```

該類別繼承 `kohakuterrarium.llm.base.BaseLLMProvider`，並提供一個由已解析
profile 建立實例的類別方法：

```python
from kohakuterrarium.llm.base import BaseLLMProvider, LLMConfig
from kohakuterrarium.llm.discovery import DiscoveredModel


class MyProvider(BaseLLMProvider):
    @classmethod
    def from_profile(cls, profile):
        return cls(LLMConfig(model=profile.model))

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        yield "..."

    @classmethod
    async def discover_models(cls, backend) -> list[DiscoveredModel]:
        rows = await fetch_catalog(backend)  # 你自己的連線和憑證
        return [DiscoveredModel(id=row["id"], name=row.get("name", "")) for row in rows]

    @classmethod
    def doctor(cls) -> str:          # 選填：由 `kt doctor --llm my-transport/my-model` 顯示
        return "ready"
```

- `creature_class: "module:Class"`（或 `module` 中的類別名稱）把後端綁定到外部生物類別：選擇它的模型會建構該生物，後端從不被當作模型使用；此時 `class` 可省略。已綁定條目的兩個可選選項限制模型選擇：`exclusive_models: true`（只有該類別的生物可以選擇它的模型）與 `locked_creature: true`（該類別的生物只能選擇它的模型）。參見[外部生物](external-creatures.md)。
- 所有建立模型的路徑都會使用它：`kt run`、YAML 設定、設定頁、`/model`
  切換、壓縮模型以及 sub-agent。
- 已安裝的套件會提供一筆同名的供應商記錄。它不會寫入你的
  `llm_profiles.yaml`，解除安裝套件後就會消失。
- `credentials: external` (或 `none`) 表示後端自行處理登入：
  KohakuTerrarium 不會為它索取、儲存或檢查 API 金鑰，`kt login <name>`
  只會印出提示。
- 20 秒都沒有回答時，聊天會說明對服務所知的情形。供應商可以在 `_stream_chat` 裡告知；沒有告知時，時間從呼叫開始算：

  ```python
  from kohakuterrarium.llm.stream.signs import Sign, tell_sign

  tell_sign(Sign.SENT)    # 服務收到了請求
  tell_sign(Sign.WORKS)   # 有動靜
  tell_sign(Sign.THINKS)  # 模型在思考
  ```

  [外部生物](external-creatures.md)在 `run_turn` 裡用同樣的方式告知。
- 錯誤可以用屬性 `refusal`（一個字典）說明自己是什麼。聊天、終端機和首次設定就會用使用者的語言顯示標題和處理辦法：

  ```python
  from kohakuterrarium.errors import LLMNotConfiguredError

  def not_signed_in():
      error = LLMNotConfiguredError("my-program is not signed in")
      error.refusal = {"kind": "sign_in", "command": "my-program login"}
      return error
  ```

  `kind` 是 `sign_in`（附上在終端機執行的 `command`）、`program`（沒有安裝、版本太舊或無法啟動）、`credit`、`limit`、`model`，或 `kohakuterrarium.utils.refusal.OF_A_MODEL` 裡的其他種類。`said` 是服務的原話，`note` 是套件自己的話。沒有這個屬性的錯誤，按 `status_code` 和文字判斷。用量什麼時候恢復，從 `error.body = {"error": {"type": "usage_limit_reached", "resets_at": 1790000000}}` 讀取。
- 屬性 `error_class`（`kohakuterrarium.llm.recovery.errors.ErrorClass` 的其中一個）決定 KT 在錯誤之後怎麼做，不看文字：`SERVER` 或 `RATE_LIMIT` 會讓生物[等服務恢復](models-and-keys.md#模型沒有回答時)再問一次。不要在供應商裡自己等很久，使用者看不到。
- 探索階段只讀取 manifest；模組在第一次建立該後端的 profile 時才匯入。
- 在後端項目裡寫 `model_discovery: true`，並在類別上提供非同步類別方法
  `discover_models(cls, backend) -> list[DiscoveredModel]`
  (`kohakuterrarium.llm.discovery.discovery.DiscoveredModel`)，設定頁和 CLI 就能列出該後端的模型。
  `DiscoveredModel` 可以帶 `preset=`，也就是建議的 preset 欄位字典：`variation_groups`、
  `reasoning_effort`、`service_tier`、`max_context`、`max_output`、`context_window`、
  `temperature`、`extra_body`、`provider_native_tools`。使用者從目錄儲存模型時，這些欄位
  優先於 KT 推斷的值 (同一後端上最接近的同系列 preset，或回報的推理檔位)。它們和使用者
  preset 經過同樣的檢查；無效的建議會被丟棄並記錄警告，改用推斷出的草稿。其他鍵會被忽略。

  ```python
  DiscoveredModel(
      id="real-model-2",
      max_context=400000,
      reasoning_levels=("low", "high"),
      preset={
          "reasoning_effort": "high",
          "variation_groups": {
              "reasoning": {
                  "low": {"extra_body.effort": "low"},
                  "high": {"extra_body.effort": "high"},
              }
          },
      },
  )
  ```
- 與內建後端類型同名的項目會被忽略。兩個套件宣告同一個名稱會報錯。

## 安裝模式

### 市集 spec (`@name`)

```bash
kt install @kt-biome              # 最新的未下架版本
kt install @kt-biome@v4.1.0       # 明確鎖定版本
kt install @myfork/kt-biome       # 限定到特定來源的名稱
```

`@` 開頭的形式透過市集解析 ([見下文](#市集與-name-解析)) 成 git URL，再像 `kt install <git-url>` 一樣 clone 進 `~/.kohakuterrarium/packages/<name>/`。**`@` spec 不支援 editable 模式**：想用 editable 就先 clone，再用 `-e` 安裝。

### Git 網址 (clone)

```bash
kt install https://github.com/you/my-pack.git
kt install git@github.com:you/my-pack.git
kt install https://github.com/you/my-pack.git@v0.2.0   # tag、分支或 commit
```

Clone 進 `~/.kohakuterrarium/packages/my-pack/`。用 `kt update my-pack` 更新；指名版本安裝的會留在那個版本。repository 的名稱和 `kohaku.yaml` 寫的不一樣時，`@name/…` 兩個名稱都能用。

### 本地路徑 (複製)

```bash
kt install ./my-pack
```

把資料夾複製進去。原本的資料夾有改動時，再安裝一次。

### Zip 檔

```bash
kt install ./my-pack.zip
kt install https://github.com/you/my-pack/archive/refs/tags/v0.2.0.zip
```

安裝檔案裡的套件，放在最上層或某個資料夾裡都可以。在網頁上，**選 zip 檔…**會從你手邊這台裝置上傳。

### 本地路徑 (editable)

```bash
kt install ./my-pack -e
```

寫一個指向原始目錄的 `~/.kohakuterrarium/packages/my-pack.link`。原始目錄裡的修改立即可見，不用重新安裝。開發迭代時非常好用。

### 有新版的時候

KT 執行時，最多一天一次會查你的套件是不是落後了：市集的套件問市集，從 git 網址裝的問它的 repository。
KT 換成新版後，第一次啟動就會去問。問不到就什麼都不說，也不會自己安裝。落後的套件會在你用到它的地方說出來：

- 第一頁：一行列出所有落後的套件，旁邊是**全部更新**。按**先不要**就收起來，直到又有別的新版。
  ktui、`kt run` 和 `kt resume` 一天說一次；`kt update --all` 會全部更新。
- **資源庫** → **已安裝**：那一列寫著「已經有 0.4.8」，旁邊就是**更新**。
- 聊天的模型清單與 **設定** → **模型**，在這個套件帶來的供應商那裡。如果現在的版本還不能列出供應商自己的模型清單，
  那一行會說新版可能會帶來。
- `kt list` 與 `kt doctor`，附上取得新版的指令；ktui 在 **設定** → **套件**。

`kt list` 不會去問任何人，只說已經知道的。連結的資料夾（`-e`）只說出已發布的版本，不提供更新，因為那是你自己的資料夾。
指定版本安裝的套件也會說；這時按那一列的 **更新** 就會換成最新版。

執行中的 KT 會繼續用已經載入的 Python 程式碼。更新之後，頁面會說哪些套件的新程式碼要等 KT 下次啟動才會用到。

### 更新 KT 之後

`framework:` 只寫了舊版 KT 的套件還是會載入。偶爾有舊套件用到這個 KT 已經沒有的部分：它的生物照樣啟動，
只是少了那個工具、外掛或觸發器。對話、ktui 和 `kt run` 會說出是哪個套件、哪個版本、用到什麼、現在改用什麼。
有新版時，更新就在旁邊：頁面上是 **更新 my-pack**，終端機裡是指令。你自己的套件要改什麼，見
[從 2.2 到 3.0](from-2-to-3.md)。

沒有網路時，更新會失敗並說出連不上哪裡；已經安裝的照常運作。

### 你改過的檔案

**更新會保留它們。** 新版本沒動到的檔案，維持你改過的樣子。兩邊都改了的，用新版本的，你的那份放到 `~/.kohakuterrarium/package-changes/<套件>/<時間>/`，更新時會告訴你資料夾在哪裡。蓋過去重新安裝也一樣；解除安裝後，你改過的檔案也留在那裡。

### 解除安裝

```bash
kt uninstall my-pack
```

正在執行的生物會繼續到對話結束。它帶進來的其他套件會留著。

## 解析 `@pkg/path`

`@my-pack/creatures/researcher` →

- 如果 `my-pack.link` 存在：跟著指標走。
- 否則：`~/.kohakuterrarium/packages/my-pack/creatures/researcher/`。

`@pkg/...` 參照在設定載入的瓶頸點解析，所以每個消費者都統一支援：
`kt run`、`kt edit`、`kt update`、`base_config:` 繼承、配方，
以及程式化載入器，例如 `Agent.build(...)`、`engine.add_creature(...)`、
`Terrarium.from_recipe(...)`、`compose.agent(...)`、
`Studio.sessions.start_creature(...)`。參照到未安裝的套件會拋
`kt.errors.PackageNotInstalledError` (指名套件、附上 `kt install`
提示)；離開套件目錄的路徑拋 `kt.errors.PackageRefError`。
`@/creatures/x` 沒有套件名稱，指的是你自己專案（Studio 編輯的那個）裡的生物。

## 程式化 API：`kohakuterrarium.packages`

`kt install` / `kt list` 做的事都可以從
`kohakuterrarium.packages` import，它是惰性門面，import 本身
不會拖進市集 / 安裝器那一疊，碰到那些名稱才載入。

<!-- kt-docs: not run: installs from the network -->
```python
from kohakuterrarium import packages

# 冪等安裝：批次腳本開頭就該呼叫這個。
# 回傳套件名稱；同名套件已安裝就立即返回
# (不做版本檢查，連鎖定版本的 spec 也一樣)。
packages.ensure("@kt-biome")

# 明確安裝 (市集 spec / git URL / 本地目錄)：
packages.install_package_spec("@kt-biome@v4.1.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.update_package("my-pack")        # git pull --ff-only；鎖定版本會拒絕
packages.install_package("./my-pack", editable=True)

packages.uninstall_package("my-pack")

# 解析與列舉：
path = packages.resolve_package_path("@kt-biome/creatures/swe")
packages.is_package_ref("@kt-biome/creatures/swe")   # True
packages.packages_dir()                   # 尊重 KT_CONFIG_DIR
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

依賴政策：安裝函式都吃 `deps="auto" | "never"`
(`"auto"` 是預設，用 `sys.executable -m pip` 安裝；`"never"`
跳過 Python 依賴，等同 `--no-deps`)。launcher 管理的安裝裡，如果
解譯器的 site-packages 不可寫或屬於 macOS 應用程式，會改裝進私有的按 ABI 劃分的目錄，
並約束到 release 自帶的版本。失敗拋出 `PackageError` 家族的
型別化錯誤 (`PackageRefError`、`PackageNotInstalledError`、
`PackagePathNotFoundError`)，為了方便也從這個門面 re-export。

`packages.ensure(spec)` 只保證*存在*，不保證版本：要把特定版本
壓到既有的安裝上，呼叫 `install_package_spec("@pkg@vX.Y.Z")`。

完整符號列表 (manifest 槽位解析器、套件根目錄查詢) 在
[Python API 參考](../reference/python.md#packages)。

## 市集與 `@name` 解析

[TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 KohakuTerrarium 套件的公開市集。它是一個公開的 GitHub repo，裡面是一個 YAML 檔 (`registry.yaml`) 加上每個套件一個條目目錄。`kt install @<name>` 讀那個檔案把名稱解析成 git URL，然後照常安裝。

框架會抓取索引並快取在 `~/.kohakuterrarium/marketplace/cache.json`，TTL 一小時 (對上游做 ETag 重新驗證)。冷快取 + 離線 = 清楚的錯誤。熱快取 + 離線 = 靜默退回快取資料，並留一條警告 log。

### CLI 動詞

```bash
kt marketplace            # `list` 的別名：顯示已設定的來源
kt marketplace list
kt marketplace refresh    # 強制清快取 + 重抓
kt marketplace search [query] [--tag <t>] [--author <a>] [--json]
kt marketplace info @<name>

kt marketplace add <url> [--alias <name>]   # 加一個自訂來源
kt marketplace remove <url-or-alias>
kt marketplace reset                         # 還原成只剩預設來源
```

### Spec 語法

| 形式 | 解析成 |
|---|---|
| `@kt-biome` | 第一個有列出它的來源裡，`kt-biome` 最新的未下架版本，優先選作者標明支援你的 KohakuTerrarium 的版本；都沒標明時安裝最新的並提示 |
| `@kt-biome@v4.1.0` | 精確的版本鎖定，`v` 寫不寫都可以 (為了可重現性，允許已下架的版本) |
| `@myfork/kt-biome` | 限定到別名 `myfork` 來源的 `kt-biome` |

### 設定來源

預設來源列表只有 TerrariumMarket。要加 fork 或自己的伺服器：

```bash
kt marketplace add https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml --alias myfork
```

來源按查詢順序合併；同名第一個出現的勝出 (遮蔽會記 log)。設定持久化在 `~/.kohakuterrarium/marketplace-sources.json`。

環境變數覆寫 (一次性，不寫設定檔)：

```bash
KT_MARKETPLACE_SOURCES=https://a.test/r.yaml,https://b.test/r.yaml kt marketplace search
KT_MARKETPLACE_CACHE_TTL=0 kt marketplace search   # 這次呼叫繞過快取
```

### 從 app 裡瀏覽

網頁介面與桌面應用程式的 **資源庫** 頁面有 **瀏覽**（市集，可以直接安裝，KT 推薦的排在最前面）、**已安裝**（你的套件，可以更新與解除安裝）與 **模組**（套件帶來的內容）。背後跑的是同一套 `@<name>` 安裝流程，所以 CLI 的 `kt install @kt-biome` 和在 app 裡點安裝 走的是同一條程式路徑。

## 探索指令

```bash
kt list                         # 已安裝套件 + 本地生物
kt info path/or/@pkg/creature   # 單一設定的細節
kt extension list               # 所有套件提供的工具/外掛/preset
kt extension info my-pack       # 套件 metadata + 內容物
kt marketplace                  # 已設定的市集來源
kt marketplace search           # 瀏覽市集 (所有套件)
kt marketplace search biome     # 子字串 + tag 過濾
kt marketplace info @kt-biome   # 市集條目的詳細視圖
```

`kt extension list` 是看本地裝了什麼最簡單的方式；`kt marketplace search` 則是看有什麼可以裝。

## 編輯已安裝的設定

```bash
kt edit @my-pack/creatures/researcher
```

用 `$EDITOR` 開啟 `config.yaml` (退而求其次用 `$VISUAL`，再來 `nano`；Windows 上是記事本)。Editable 安裝會編輯原始目錄；一般安裝會編輯 `~/.kohakuterrarium/packages/` 下的副本。

## 檢查套件

`kt validate` 在別人安裝之前檢查整個套件：`kohaku.yaml` 能不能讀、列出的每個部分能不能載入而且種類正確、每隻生物和每份配方能不能組裝。它不呼叫模型，也不需要金鑰。

```bash
kt validate              # 目前資料夾裡的套件
kt validate ./my-pack
```

```text
kohaku.yaml:14: my_pack.tools.my_tool 裡沒有 MyTol；你是不是要寫 MyTool？
creatures/researcher/config.yaml:6: 沒有「raed」這個內建工具
my-pack：2 個錯誤
```

每個錯誤一行，exit code 是 `1`。能用但可能出乎意料的事，例如 skill 沒有 `description`，會以「提醒：」列出，不影響 exit code。套件的程式碼會被匯入，所以只檢查你也願意安裝的套件。在 CI 裡：

```yaml
# .github/workflows/check.yml
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: pip install kohakuterrarium
      - run: kt validate
```

`python_dependencies` 列出的函式庫在那裡也要裝好：檢查之前先執行 `kt install .`。

為 2.2 寫的套件：[從 2.2 到 3.0](from-2-to-3.md) 說明要改什麼，以及怎麼用一個套件同時支援兩個版本。

## 發佈

1. 把 repository 推到任何 git 伺服器，並打上版本：`git tag v0.1.0`，再 `git push --tags`。`kohaku.yaml` 裡的 `version:` 寫同一個號碼。
2. 分享網址：`kt install https://your/repo.git`。套件要的就只有這樣。
3. 想讓別人在**資源庫** → **瀏覽**找到，並用 `@your-package` 安裝，就上架到 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket)。

[分享套件](../tutorials/sharing-a-package.md)會帶你走完這三步。

### 版本管理

讓 `version:` 跟 git tag 保持同步。`kt update` 會把市集套件換成上述規則選出的版本；一般的 git clone 則做 `git pull`。指名版本安裝的套件（`kt install @pkg@v1.2.0`）會留在那個版本，`kt update` 會這樣告訴你；要換版本就再安裝一次：

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## 執行期的擴充探索

框架載入生物時，載入器先在生物的本地設定裡找工具 / 外掛名稱，再去已安裝套件的 manifest 找。套件宣告的工具在設定裡用 `type: package` 引用：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: my_tool
    type: package          # 透過 kohaku.yaml 的 `tools:` 清單解析
```

套件宣告的 I/O 與觸發器也是同一個模式：

```yaml
input:
  type: package
  name: mail_input

triggers:
  - type: package
    name: webhook
```

提示詞片段透過 Jinja include 解析：

```md
{% include "house-rules" %}
```

控制器 / 使用者指令則從套件 manifest 探索，不從生物資料夾。

只要兩個套件都有安裝，一個套件裡的生物就能引用另一個套件宣告的擴充。

## 疑難排解

- **`@my-pack/...` 解析失敗。** 先 `kt list` 確認套件有裝。Editable 安裝的話，檢查 `.link` 檔指向的目錄還存在。
- **`kt update my-pack` 說 "skipped"。** 連結的資料夾直接在原處使用，複製進來的沒有網址可以問。請再安裝一次那個資料夾或 zip 檔。
- **更新了，但執行中的 KT 沒有變。** 套件新的 Python 程式碼要等 KT 下次啟動才會用到；更新時會說明。
- **`kt update` 說 "installed at pinned version"。** 你安裝時指名了那個版本。執行 `kt install @my-pack@<新版本>`，要最新的就用 `kt install @my-pack`。
- **「沒有這個 repository，或它是私人的」。** 檢查網址。私人的要先在執行 KT 的電腦上登入 Git，例如用 `gh auth login`。在終端機裡 Git 可以問你帳號；從網頁或 app 安裝時不會停下來等你輸入。
- **`kt update` 說 "local modifications"。** 這個套件是連結到你自己的 git 資料夾。請在那裡提交或捨棄修改。
- **`python_dependencies` 沒裝起來。** 確認 `kt install` 在目前環境有安裝套件的權限 (用 virtualenv 或 `pip install --user`)。在 launcher 管理的安裝裡，如果解譯器的 site-packages 不可寫或屬於 macOS 應用程式，依賴會裝進設定目錄下的 `runtime/package-deps/<abi>`，確認該設定目錄可寫。套件要求的版本和 release 自帶的套件庫版本衝突時，會拋出附衝突說明的 `PackageError`。
- **套件工具被內建工具遮蔽。** 沒有 `type: package` 的項目是內建工具。加上 `type: package`，或替你的工具改名。

## 另見

- [做一隻生物](creatures.md)：把生物打包。
- [自訂模組](custom-modules.md)：撰寫要出貨的工具 / 外掛。
- [命令列參考](../reference/cli.md)：`kt install`、`kt list`、`kt extension`。
- [參考 / Python API](../reference/python.md#packages)：`kohakuterrarium.packages` 門面。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：參考套件。

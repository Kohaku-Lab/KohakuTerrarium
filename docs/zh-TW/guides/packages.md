---
title: 套件
summary: "安裝別人做的生物、工具和外掛，讓它們保持最新，也能做、檢查、分享自己的套件。"
tags:
  - guides
  - package
  - distribution
---

# 套件

別人做的生物、團隊、工具、外掛和網頁上的元件，在**資源庫**按一下或下一個指令就裝好；自己的也用同樣的方式分享出去。

一個 KohakuTerrarium 套件就是帶 `kohaku.yaml` manifest 的資料夾。裡面可以放生物、生態瓶、自訂工具、外掛、sub-agent、觸發器、I/O 模組、skill、控制器指令、使用者斜線指令、提示詞片段、framework-hint 覆寫、LLM preset 和服務、語音服務、聊天軟體、貼圖、各種長期工作，以及網頁上的元件。`kt install` 把它放到 `~/.kohakuterrarium/packages/<name>/`，之後就能用 `@<name>/path` 指到裡面的東西。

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

## 官方套件：`kt-biome`

大部分人裝的第一個套件是 `kt-biome`：展示用套件，有生物 `swe`、`researcher`、`general`，生態瓶 `swe_team`、`deep_research`、`adaptive_team`，以及幾個外掛和工具。

```bash
kt install @kt-biome
kt run @kt-biome/creatures/swe
```

`@kt-biome` 這個短寫透過市集解析（見下面）；不想經過市集，`kt install https://github.com/Kohaku-Lab/kt-biome.git` 一樣能用。

打包好的 KohakuTerrarium 會附一份 `kt-biome`。只要你沒改過它，更新 KohakuTerrarium 後第一次啟動時就會換成新版附的那一份；退回舊版時，也會換成舊版讀得懂的。你改過、連結進來或用 Git clone 的會維持原樣，**資源庫**的「已安裝」頁會告訴你有新版，用 `kt update kt-biome` 就能更新。

要做自己的套件時，把 `kt-biome` 當範本看。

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

如果這個外掛曾經限制生物，就把有限制作用的選項寫在 `limits` 下，並寫上現在由哪個 `外掛.選項` 負責，沒有就留空：`limits: {max_flies: feeder.flies}`。選項分幾級時，也寫上真正有作用的那一級：`budget.turn_budget.hard`。在設定檔、存下的對話或「設定」的預設值裡設過它的人，上限會繼續有效：KohakuTerrarium 替這隻生物在新的地方設好，最先告訴使用者，附上該怎麼寫，檔案則不會動。使用者自己在新的地方設過的優先。沒有新的地方時，使用者會讀到這個上限已經無效。

跟著上限的兩個選項可以寫在 `limit_options` 下：`soft` 是用到幾成時提醒（沒寫就是 0.8），`stops` 是只提醒、不停下時設為 false 的那個選項：`limit_options: {soft: warn_at, stops: stop_at_limit}`。

套件或其中一項的 `description`，可以用 `description_i18n` 寫成其他語言；網頁和 ktui 顯示使用者的那一種：

```yaml
creatures:
  - name: researcher
    description: Looks things up and names its sources
    description_i18n:
      zh-TW: 查資料並附上來源
      de: Schlägt nach und nennt Quellen
```

Python 模組用點分路徑解析（`my_pack.tools.my_tool:MyTool`）。設定檔用 `@my-pack/creatures/researcher` 解析。

這個或別的套件裡的生物，用 `name` 加 `type: package` 使用 manifest 列的東西：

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

自己改套件時，什麼時候生效：設定檔從下一段用那隻生物的對話開始生效。Python 程式和 `kohaku.yaml` 在 KT 的 process 下次啟動時生效：`kt run` 是下一次指令；伺服器用 `kt serve restart`；只想重新啟動生物，就按設定 → **行為** → **重新啟動生物**。

manifest 沒寫 `creatures:` 或 `terrariums:` 時，`creatures/`、`terrariums/` 底下每個資料夾都算。

[第一個套件](../tutorials/first-package.md)帶你完整走一遍；`kt extension new <name>` 幫你寫出那個套件。網頁上 [Studio 能把你做的東西包成套件](../tutorials/first-package-in-studio.md)。自己專案裡手動複製的資料夾在別處不能用：它的設定寫的是 `@/…`，指執行者自己的專案。`kt install` 會提醒。

`python_dependencies`（加上 `requirements.txt`，有的話）由 `kt install` 透過 `sys.executable -m pip` 安裝，也就是裝進 KohakuTerrarium 自己的環境。launcher 管理的安裝（桌面應用程式）裡，直譯器的 site-packages 不可寫或屬於 macOS 應用程式時，改裝進 KohakuTerrarium 私有的按 ABI 分的資料夾（設定資料夾下的 `runtime/package-deps/<abi>`），並用目前 release 自帶的函式庫版本當約束。傳 `--no-deps` 可跳過。有函式庫裝不起來時套件本身仍放好：`kt install` 說缺什麼、用代碼 1 結束，網頁在套件上標出來，按**安裝它們**（或 `kt update <name>`）再試。Python 裡這錯誤是 `PackageLibrariesError`。

`kt update` 和**更新**也會把這些函式庫換成套件能接受的最新版，套件本身已經最新時也一樣。KohakuTerrarium 自己要用的函式庫不會動；`requirements.txt` 裡寫了 pip 選項（例如自己的 index）時，裡面的函式庫也不會動。連不上網路時，套件照樣更新，並告訴你函式庫沒有換。

有些函式庫，KT 沒辦法配合套件換版本：套件要的版本超出 KT 能用的範圍；手機 App 則是只要版本不合就換不了，因為上面什麼都裝不了。這時 `kt install` 和 `kt update` 不會動任何東西，只說是哪個函式庫、兩邊各要什麼版本、可以怎麼辦；已經裝好的舊版照常能用。Python 裡會丟出 `LibraryVersionError`。

自帶 Python 的 KT 換新 Python 時，第一次啟動會重裝這些函式庫，`--no-deps` 裝的除外。沒網路時照常啟動，說缺哪些套件的函式庫、下次啟動再試；`kt doctor` 立刻再試一次。

### 其他語言的選項

外掛和工具的選項叫什麼、什麼意思，用英文寫在外掛的 [`option_schema()`](plugins.md) 和工具的 `runtime_option_schema()`：`label` 和 `doc`。其他語言寫在 `kohaku.yaml` 旁的 `module_words` 資料夾，每語言一檔：`zh-TW.json`、`zh-CN.json`、`ja.json`、`ko.json`、`de.json`。

<!-- kt-docs: not run: a package of your own -->
```json
{
  "settings.moduleInfo.plugin.my_guard.limit.label": "上限",
  "settings.moduleInfo.plugin.my_guard.limit.doc": "最多允許幾次呼叫。",
  "settings.moduleInfo.plugin.my_guard.mode.value.block": "擋下",
  "settings.moduleField.agent_names.label": "只給這些生物"
}
```

| 鍵 | 是什麼 |
|-----|------|
| `settings.moduleInfo.<type>.<name>` | 模組做什麼；manifest 有它的 `description_i18n` 時以那個為準 |
| `settings.moduleInfo.<type>.<name>.<option>.label` | 選項名稱；`.doc` 是說明，`.placeholder` 顯示在空輸入框 |
| `settings.moduleInfo.<type>.<name>.<option>.value.<value>` | `values` 裡某值的名稱 |
| `settings.moduleField.<option>.label`、`.doc`、`.placeholder` | 同上，給套件裡好幾個模組都有的選項 |
| `settings.moduleValue.<value>` | 同上，給一個值 |

`<type>` 是 `plugin`、`tool`、`native_tool`（模型服務執行的工具）或 `subagent`。網頁、Studio、ktui 和 `/module` 都顯示這些字。檔案沒寫到的顯示英文；讀不了的檔案當不存在。`kt validate` 會指出對不上任何模組、選項或值的鍵。KohakuTerrarium 2.x 不讀這資料夾。

### 需要的其他套件

生物可以建立在別套件的生物上（`base_config: "@kt-biome/creatures/swe"`），也能用它的工具。把那套件寫在 `packages:`：寫 `kt install` 收的東西，或 `name` 加 `from`。裝你的套件時還沒有的一起裝；缺它啟動生物時，錯誤裡有安裝指令。設定用到、這裡沒寫的套件，安裝時提醒。Studio 做套件時自己寫好這清單。

### 其他 manifest 欄位

除了 `tools`、`plugins`、`llm_presets`，套件還能提供：

- `io:`：套件解析的輸入 / 輸出模組類別
- `chat_apps:`：聯絡 Gems 的聊天應用程式（[自訂模組](custom-modules.md#聊天應用程式)）
- `voice_services:`：聽使用者講話，或把文字唸出來的服務（[自訂模組](custom-modules.md#語音服務)）
- `stickers:`：[貼圖包](stickers.md#自己的貼圖包)，寫 `name` 和資料夾 `path`
- `triggers:`：套件解析的觸發器類別
- `subagents:`：現成的 sub-agent，每個是模組裡的一個 `SubAgentConfig`
- `drive_registrations:`：你自己定義的一種長期工作，寫 `name`、`kind`、`module` 和 `class`（[從 Python 使用 Drive](programmatic-drive.md)）。`kt validate` 會檢查它；自己建引擎的程式傳這個類別的實例進去
- `llm_backends:`：[跟模型溝通的另一種方式](#自訂-llm-後端llm_backends)
- `ui:`：[網頁上的元件](#網頁介面的-uiui)
- `skills:`：生物能發現的 process 性 skill（`SKILL.md`）
- `commands:`：控制器的 `##name##` 指令
- `user_commands:`：人能打的斜線指令
- `prompts:` / `templates:`：提示詞用的可重用 Jinja include 片段
- `framework_hints:`：套件層級覆寫內建 framework-hint 文字

衝突政策刻意分兩種：

- 工具 / 外掛 / I/O / 觸發器 / 使用者指令 / 控制器指令共用一個名稱空間，撞名視為錯誤或必須明確覆寫；
- process 性 skill 是例外：後者勝（last-wins），範圍較窄的（專案 / 使用者 / 生物）蓋掉套件附的版本。

### 網頁介面的 UI（`ui:`）

套件能給網頁加設定區塊、分頁、側欄群組、外掛側邊面板，以及聊天裡工具 / 觸發器的 renderer。每個貢獻指明擁有它的模組，元件用 `useOwner()` 跟那擁有者通訊。schema 見 [UI 擴充](ui-extensions.md)；`kt extension new <name> --ui` 產生可跑的範例。

### 自訂 LLM 後端（`llm_backends:`）

套件能在內建 `openai`、`anthropic`、`codex` 等之外加一種後端類型（跟模型通訊的傳輸層）：

```yaml
llm_backends:
  - name: my-transport              # 成為合法的 backend_type
    module: my_pack.provider
    class: MyProvider
    display_name: My transport      # 選填，顯示在設定頁
    description: 設定頁上的一行說明。
    credentials: api_key            # api_key（預設） | external | none
    subscription: false             # 選填：固定方案支付（預設：只有 external）
    model_discovery: true           # 選填，讓下面的模型目錄能列出
    plan_windows: true              # 選填，顯示訂閱還剩多少

llm_presets:
  - name: my-model
    provider: my-transport          # 上面的後端名稱
    model: real-model-id
    max_context: 200000
```

類別繼承 `kohakuterrarium.llm.base.BaseLLMProvider`，提供一個由解析好的 profile 建實例的類別方法：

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

- `creature_class: "module:Class"`（或 `module` 裡的類別名稱）把後端綁到外部生物類別：選它的模型就建那隻生物，後端從不當模型用；這時 `class` 可省。已綁定的條目有兩個選填限制：`exclusive_models: true`（只有該類別的生物能選它的模型）、`locked_creature: true`（該類別的生物只能選它的模型）。見[外部生物](external-creatures.md)。
- 所有建模型的路徑都用它：`kt run`、YAML 設定、設定頁、`/model` 切換、壓縮模型和 sub-agent。
- 裝好的套件給一筆同名供應商紀錄。它不寫進你的 `llm_profiles.yaml`，解除安裝後消失。
- `credentials: external`（或 `none`）表示後端自己處理登入：KohakuTerrarium 不替它要、存或檢查 API 金鑰，`kt login <name>` 只印提示。
- 20 秒沒回答時，聊天會說它對服務知道什麼。供應商可以在 `_stream_chat` 裡告知；沒告知時從呼叫開始算時間：
  ```python
  from kohakuterrarium.llm.stream.signs import Sign, tell_sign

  tell_sign(Sign.SENT)    # 服務收到了請求
  tell_sign(Sign.WORKS)   # 有動靜
  tell_sign(Sign.THINKS)  # 模型在思考
  ```

  [外部生物](external-creatures.md)在 `run_turn` 裡同樣方式告知。
- 錯誤可以用屬性 `refusal`（字典）說自己是什麼。聊天、終端機和首次設定就用使用者語言顯示標題和處理法：
  ```python
  from kohakuterrarium.errors import LLMNotConfiguredError

  def not_signed_in():
      error = LLMNotConfiguredError("my-program is not signed in")
      error.refusal = {"kind": "sign_in", "command": "my-program login"}
      return error
  ```

  `kind` 是 `sign_in`（附終端機跑的 `command`）、`program`（沒裝、版本太舊或啟動不了）、`credit`、`limit`、`model`，或 `kohakuterrarium.utils.refusal.OF_A_MODEL` 裡其他種類。`said` 是服務原話，`note` 是套件自己的話。沒這屬性的錯誤按 `status_code` 和文字判斷。用量何時恢復從 `error.body = {"error": {"type": "usage_limit_reached", "resets_at": 1790000000}}` 讀。
- 屬性 `error_class`（`kohakuterrarium.llm.recovery.errors.ErrorClass` 之一）決定 KT 在錯誤後做什麼，不看文字：`SERVER` 或 `RATE_LIMIT` 讓生物[等服務恢復](models-and-keys.md#模型沒有回答時)再問。別在供應商裡自己久等，使用者看不到。
- 列出已安裝的後端類型只讀 manifest。要求模型目錄時才載入供應商類別，用設定好的 `LLMBackend` 呼叫那個選用的 async hook，不需要先建聊天實例。請回傳固定不變的推論 ID，以及你知道的 `max_context`、`max_output`、支援的模態和推理檔位。清單由電腦上的程式產生時，`listed_by` 裡寫的程式名稱和版本會顯示在清單旁邊。回傳空清單代表查詢成功、但一個模型都沒有；讀不到目錄時請丟例外。沒有實作這個 hook 的套件可以用固定的 preset。
- `DiscoveredModel` 也可以帶 `preset=`，是建議的 preset 欄位字典：`variation_groups`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`context_window`、`temperature`、`extra_body`、`provider_native_tools`。使用者從目錄存下模型時，這些欄位優先於 KT 自己推斷的值（同一個後端最接近的同系列 preset，或回報的推理檔位）。它們和使用者的 preset 一樣要通過檢查；不合格的建議會丟掉、記一筆警告，改用推斷出的草稿。其他的 key 忽略。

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
- 有 `plan_windows: true` 時，設定裡供應商那一列、`/usage`、`kt usage`，以及被問到的生物，都會顯示使用者的訂閱還剩多少，以時間窗表示：

  ```python
  from kohakuterrarium.llm import plan_windows

  window = {
      "name": "",               # 適用範圍；空字串：全部
      "minutes": 300,           # 長度；選填
      "used_percent": 41,
      "resets_at": 1790000000,  # 1970 年起的秒數；選填
  }
  plan_windows.keep("my-transport", [window])  # 會阻塞；用回答附帶的數字

  @classmethod
  async def plan_windows(cls, backend):        # 選填：有人查看時去問服務
      return [window]
  ```

  `keep` 會取代原有的數字；`whole=False` 時只取代它列出的時間窗。數字存在 KT 資料夾裡，顯示時附上那次回答的時間，時間窗重新計算後就消失。第三個參數標明數字屬於哪個登入：`plan_windows.kept("my-transport", mark)` 只回傳那個登入的數字，供類別方法查出現在是誰登入時使用。沒有類別方法時，KT 顯示 `keep` 收到的數字。什麼都不知道時回傳空清單，服務沒回答時丟例外。這個模組從 KT 3.0.3 開始有；更舊的 KT 忽略這個旗標。
- 和內建後端類型同名的項目忽略。兩個套件宣告同一名稱會報錯。

## 安裝方式

### 市集 spec（`@name`）

```bash
kt install @kt-biome              # 最新的未下架版本
kt install @kt-biome@v4.1.0       # 指定版本
kt install @myfork/kt-biome       # 限定某來源的名稱
```

`@` 開頭的透過市集解析（[見下面](#市集與-name-解析)）成 git URL，再像 `kt install <git-url>` 一樣 clone 進 `~/.kohakuterrarium/packages/<name>/`。**`@` spec 不支援 editable**：想要就先 clone 再用 `-e` 裝。

### Git 網址 (clone)

```bash
kt install https://github.com/you/my-pack.git
kt install git@github.com:you/my-pack.git
kt install https://github.com/you/my-pack.git@v0.2.0   # tag、分支或 commit
```

clone 進 `~/.kohakuterrarium/packages/my-pack/`。`kt update my-pack` 更新；指名版本安裝的留在那版。repository 名稱和 `kohaku.yaml` 寫的不同時 `@name/…` 兩個都能用。

### 本地路徑（複製）

```bash
kt install ./my-pack
```

把資料夾複製進去。原資料夾改了要再裝一次。

### Zip 檔

```bash
kt install ./my-pack.zip
kt install https://github.com/you/my-pack/archive/refs/tags/v0.2.0.zip
```

裝檔案裡的套件，放最上層或某資料夾都行。網頁上**選 zip 檔…** 從你手邊裝置上傳。

### 本地路徑（editable）

```bash
kt install ./my-pack -e
```

寫一個指向原始資料夾的 `~/.kohakuterrarium/packages/my-pack.link`。原始資料夾的修改立即看得到、不用重裝。開發時很好用。

### 有新版的時候

KT 執行時最多一天查一次你的套件有沒有落後：市集套件問市集，git 網址裝的問它的 repository。KT 換新版後第一次啟動就問。打開**資源庫**或 ktui 設定裡的**套件**時，如果上次的結果超過一小時，也會再查。查不到時不顯示任何訊息；要不要安裝由你決定。「設定」→ **版本與更新** → **自動更新**選**不自動檢查**，就會停掉每天這一次；打開資源庫、執行 `kt doctor` 時還是會查。落後的套件在你用到它的地方講：

- 第一頁：一行列出所有落後套件，旁邊**全部更新**。按**先不要**收起來，直到又有新版。ktui、`kt run`、`kt resume` 一天說一次；`kt update --all` 全部更新。
- **資源庫** → **已安裝**：那列寫「有新版 0.4.8」，旁邊**更新**。
- 聊天模型清單和**設定** → **模型**中這套件帶的供應商。目前版本還列不出供應商自己的模型清單時，那行說新版可能帶來。
- `kt list`、`kt doctor` 附拿新版的指令；ktui 在**設定** → **套件**。

`kt list` 不問任何人，只說已知道的。連結資料夾（`-e`）只說發布版本、不提供更新，因為那是你自己的資料夾。指定版本安裝的也會說；這時按那列**更新**換最新版。

#### 執行中的 KT 什麼時候用新版

新裝的套件什麼都不用做，裡面的生物馬上就能用。更新套件後，已經在跑的生物手上還是舊的 Python 程式。如果改到的部分根本還沒載入，就不用處理；載入過的話，KT 會等到重新啟動不會弄丟任何東西的時候，自己把生物重新啟動。對話大約兩秒就回來，計時器照原本剩下的時間繼續算，頁面也一直開著。不管是在頁面上按更新、由 [Gems](gems.md) 更新，還是在伺服器旁另開一個終端機打 `kt update`，都一樣；接連更新好幾次，也只重新啟動一次。

只要還有下面這些（重新啟動會讓它們沒掉），KT 就先等著：

- 做到一半的一輪、背景指令、排隊中的訊息；
- 你開著的終端機（裡面沒在跑東西也算），以及還沒跑完的 `!` 指令；
- 生物的瀏覽器，還有它在電腦上開著的程式（手機上的 app 本來就會一直開著，不算）；
- 生物用過其中工具的 MCP 伺服器，因為它可能還保留著狀態；
- 還沒存檔的對話，以及一分鐘內就要到點的排程。
- KT 正在準備的東西，例如正在連接的模型。

等待期間，**資源庫**裡會有一行字寫著在等什麼；不想等就按旁邊的**現在就換**，做到一半的生物之後會接著做。設定 → **行為** → **重新啟動生物**那裡列的也是這些。

其他情況：

- **生物直接在伺服器裡跑**（`node.process` 是 `same`）：做法一樣，只是所有帳號的生物一起重新啟動。Python 函式庫換了新版本的話，要等 KT 下次啟動才會用到；那一行會註明。
- **Android 手機上的 app** 不會自己重新啟動生物：那一行有**現在就換**可以按。
- **開在終端機裡的 KT**（ktui、`kt run`）不會自己重新啟動。ktui 的設定 → **套件**會標出哪些套件還在跑舊程式。
- **其他電腦**會繼續用舊程式，直到那台電腦上的 KT 重新啟動；更新時會告訴你。
- **連結的資料夾**（`-e`）是你自己的，你改的東西照[上面](#manifestkohakuyaml)說的時間生效。

### 更新 KT 之後

`framework:` 只寫舊版 KT 的套件仍會載入。偶爾舊套件用到這個 KT 已經沒有的部分：它的生物照啟動、只少那個工具、外掛或觸發器。對話、ktui、`kt run` 說是哪套件、哪版、用什麼、現在改用什麼。有新版時更新就在旁邊：頁面是**更新 my-pack**，終端機是指令。你自己的套件要改什麼看[從 2.2 到 3.0](from-2-to-3.md)。

沒網路時更新失敗並說連不上哪；已裝的照常運作。

### 你改過的檔案

**更新會保留。** 新版沒動到的檔案維持你改的樣子。兩邊都改的用新版，你那份放到 `~/.kohakuterrarium/package-changes/<套件>/<時間>/`，更新時告訴你在哪。蓋掉重裝也一樣；解除安裝後你改過的檔案也留在那。

### 解除安裝

```bash
kt uninstall my-pack
```

執行中的生物繼續到對話結束。它帶進來的其他套件留著。

## 解析 `@pkg/path`

`@my-pack/creatures/researcher` →

- 有 `my-pack.link`：跟著指標走。
- 否則：`~/.kohakuterrarium/packages/my-pack/creatures/researcher/`。

`@pkg/...` 在設定載入的瓶頸點解析，所以每個使用者都一致支援：`kt run`、`kt edit`、`kt update`、`base_config:` 繼承、配方，以及程式載入器如 `Agent.build(...)`、`engine.add_creature(...)`、`Terrarium.from_recipe(...)`、`compose.agent(...)`、`Studio.sessions.start_creature(...)`。指到未安裝套件丟 `kt.errors.PackageNotInstalledError`（指名套件、附 `kt install` 提示）；跳出套件資料夾的路徑丟 `kt.errors.PackageRefError`。`@/creatures/x` 沒有套件名，指你自己專案（Studio 在編的那個）的生物。

## 程式 API：`kohakuterrarium.packages`

`kt install` / `kt list` 做的事都能從 `kohakuterrarium.packages` import，它是惰性門面，import 本身不會拖進市集 / 安裝器那一疊，碰到名稱才載。

<!-- kt-docs: not run: installs from the network -->
```python
from kohakuterrarium import packages

# 冪等安裝：批次腳本開頭就該呼叫這個。
# 回傳套件名稱；同名套件已安裝就立即返回
# (不做版本檢查，連鎖定版本的 spec 也一樣)。
packages.ensure("@kt-biome")

# 明確安裝（市集 spec / git 網址 / 資料夾 / zip 檔）：
packages.install_package_spec("@kt-biome@v4.1.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.update_package("my-pack")        # 重新解析或 fast-forward；指名版本的會拒絕
packages.install_package("./my-pack", editable=True)

packages.uninstall_package("my-pack")

# 解析與列舉：
path = packages.resolve_package_path("@kt-biome/creatures/swe")
packages.is_package_ref("@kt-biome/creatures/swe")   # True
packages.packages_dir()                   # 尊重 KT_CONFIG_DIR
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

相依政策：安裝函式都吃 `deps="auto" | "never"`（`"auto"` 預設，用 `sys.executable -m pip` 裝；`"never"` 跳過 Python 相依，同 `--no-deps`）。launcher 管理的安裝裡，直譯器 site-packages 不可寫或屬 macOS 應用程式時改裝私有按 ABI 資料夾，並約束到 release 自帶版本。失敗丟 `PackageError` 家族的型別化錯誤（`PackageRefError`、`PackageNotInstalledError`、`PackagePathNotFoundError`），也從這門面 re-export。

`packages.ensure(spec)` 只保證*存在*、不保證版本：要把特定版本壓到已有的安裝上，呼叫 `install_package_spec("@pkg@vX.Y.Z")`。

完整符號清單（manifest 欄位解析器、套件根目錄查詢）在 [Python API 參考](../reference/python.md#packages)。

## 市集與 `@name` 解析

[TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 KohakuTerrarium 套件的公開市集。它是公開 GitHub repo，裡面一個 YAML 檔（`registry.yaml`）加每套件一個條目資料夾。`kt install @<name>` 讀那檔把名稱解析成 git URL，再照常裝。

框架抓索引並快取在 `~/.kohakuterrarium/marketplace/cache.json`，TTL 一小時（對上游做 ETag 重新驗證）。安裝或更新時，索引超過一分鐘就會重新去問。冷快取加離線給清楚錯誤。熱快取加離線靜默用快取、留一條警告 log。

### 命令列指令

```bash
kt marketplace            # `list` 的別名：顯示已設定來源
kt marketplace list
kt marketplace refresh    # 強制清快取重抓
kt marketplace search [query] [--tag <t>] [--author <a>] [--json]
kt marketplace info @<name>

kt marketplace add <url> [--alias <name>]   # 加自訂來源
kt marketplace remove <url-or-alias>
kt marketplace reset                         # 只留預設來源
```

### Spec 語法

| 寫法 | 解析成 |
|---|---|
| `@kt-biome` | 第一個列出它的來源裡 `kt-biome` 最新未下架版本，優先挑作者標明支援你 KohakuTerrarium 的版本；都沒標時裝最新並提示 |
| `@kt-biome@v4.1.0` | 精確版本，`v` 寫不寫都行（為可重現，允許已下架版本） |
| `@myfork/kt-biome` | 限定別名 `myfork` 來源的 `kt-biome` |

### 設定來源

預設來源只有 TerrariumMarket。要加 fork 或自己的伺服器：

```bash
kt marketplace add https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml --alias myfork
```

來源按查詢順序合併；同名第一個勝（遮蔽記 log）。設定存在 `~/.kohakuterrarium/marketplace-sources.json`。

環境變數覆寫（一次性、不寫設定）：

```bash
KT_MARKETPLACE_SOURCES=https://a.test/r.yaml,https://b.test/r.yaml kt marketplace search
KT_MARKETPLACE_CACHE_TTL=0 kt marketplace search   # 這次繞過快取
```

### 在應用程式裡瀏覽

網頁和桌面應用程式的**資源庫**頁有**瀏覽**（市集，直接裝，KT 建議的排前）、**已安裝**（你的套件，可更新、解除安裝）和**模組**（套件帶來的內容）。背後是同一套 `@<name>` 安裝流程，所以命令列的 `kt install @kt-biome` 和應用程式裡按安裝走同一條路。

## 查看指令

```bash
kt list                         # 已裝套件和本地生物
kt info path/or/@pkg/creature   # 單一設定細節
kt extension list               # 所有套件給的工具/外掛/preset
kt extension info my-pack       # 套件 metadata 和內容
kt marketplace                  # 已設定的市集來源
kt marketplace search           # 逛市集（所有套件）
kt marketplace search biome     # 子字串和 tag 過濾
kt marketplace info @kt-biome   # 市集條目詳情
```

`kt extension list` 是看本機裝了什麼最簡單的方式；`kt marketplace search` 看有什麼能裝。

## 編輯裝好的設定

```bash
kt edit @my-pack/creatures/researcher
```

用 `$EDITOR` 開 `config.yaml`（退而用 `$VISUAL`、再 `nano`；Windows 是記事本）。editable 安裝改原始資料夾；一般安裝改 `~/.kohakuterrarium/packages/` 下的副本。

## 檢查套件

`kt validate` 在別人安裝前檢查整個套件：`kohaku.yaml` 讀不讀得了、列的每部分能否載入且種類正確、每隻生物和每份配方能否組起來。它不叫模型、不需要金鑰。

```bash
kt validate              # 目前資料夾裡的套件
kt validate ./my-pack
```

```text
kohaku.yaml:14: my_pack.tools.my_tool 裡沒有 MyTol；你是不是要寫 MyTool？
creatures/researcher/config.yaml:6: 沒有「raed」這個內建工具
my-pack：2 個錯誤
```

每個錯誤一行，exit code `1`。能用但可能出乎意料的事（例如 skill 沒 `description`）以「提醒：」列出、不影響 exit code。套件程式會被 import，所以只檢查你也願意裝的套件。在 CI：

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

`python_dependencies` 列的函式庫那裡也要裝好：檢查前先 `kt install .`。

為 2.2 寫的套件：[從 2.2 到 3.0](from-2-to-3.md) 說要改什麼，以及怎麼用一個套件支援兩版。

## 發佈

1. repository 推到任何 git 伺服器並打版本：`git tag v0.1.0`，再 `git push --tags`。`kohaku.yaml` 的 `version:` 寫同號。
2. 分享網址：`kt install https://your/repo.git`。套件要的就這樣。
3. 想讓人在**資源庫** → **瀏覽**找到、用 `@your-package` 裝，就上架到 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket)。

[分享套件](../tutorials/sharing-a-package.md)帶你走完三步。

### 版本管理

`version:` 和 git tag 保持同步。`kt update` 把市集套件換成最新的、作者標明支援你這版 KT 的版本（都沒標時換成最新的，並告訴你），整套一次換好；一般 git clone 則 fast-forward。指名版本裝的（`kt install @pkg@v1.2.0`）留在那版，`kt update` 這樣告訴你；要換版本就再裝一次：

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## 執行中怎麼找擴充

框架載入生物時，載入器先在生物本地設定找工具 / 外掛名稱，再去裝好套件的 manifest 找。套件宣告的工具在設定用 `type: package` 引用：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: my_tool
    type: package          # 透過 kohaku.yaml 的 `tools:` 清單解析
```

套件宣告的 I/O 與觸發器也是同一個模式：

<!-- kt-docs: needs kt-biome 4.2.0 -->
```yaml
input:
  type: package
  name: mail_input

triggers:
  - type: package
    name: webhook
```

提示詞片段用 Jinja include：

```md
{% include "house-rules" %}
```

控制器 / 使用者指令則從套件 manifest 找，不從生物資料夾。

兩個套件都裝著，一套件的生物就能引用另一套件宣告的擴充。

## 疑難排解

- **`@my-pack/...` 解析失敗。** 先 `kt list` 確認裝了。editable 的話看 `.link` 指的資料夾還在。
- **`kt update my-pack` 說 "skipped"。** 連結資料夾直接原處用，複製進來的沒網址可問。再裝一次那資料夾或 zip。
- **更新了但執行中的 KT 沒變。** 它在等可以重新啟動生物又不會弄丟東西的時機。**資源庫**裡寫著在等什麼，旁邊有**現在就換**（[說明](#執行中的-kt-什麼時候用新版)）。
- **`kt update` 說 "installed at pinned version"。** 你裝時指名了版本。跑 `kt install @my-pack@<新版本>`，要最新用 `kt install @my-pack`。
- **「沒有這個 repository，或它是私人的」。** 檢查網址。私人的先在跑 KT 的電腦登入 Git，例如 `gh auth login`。終端機裡 Git 能問帳號；網頁或應用程式裝時不停下等你。
- **`kt update` 說 "local modifications"。** 這套件連到你自己的 git 資料夾。到那裡 commit 或丟掉修改。
- **`python_dependencies` 沒裝起來。** 確認目前環境有裝套件的權限（virtualenv 或 `pip install --user`）。launcher 管理的安裝裡直譯器 site-packages 不可寫或屬 macOS 應用程式時，相依裝到設定資料夾 `runtime/package-deps/<abi>`，確認可寫。套件要求版本和 release 自帶版本衝突時丟附衝突說明的 `PackageError`。
- **套件工具被內建蓋掉。** 沒有 `type: package` 的是內建工具。加 `type: package`，或改工具名。

## 延伸閱讀

- [做一隻生物](creatures.md)：把生物打包。
- [自訂模組](custom-modules.md)：寫要出貨的工具 / 外掛。
- [命令列參考](../reference/cli.md)：`kt install`、`kt list`、`kt extension`。
- [參考：Python API](../reference/python.md#packages)：`kohakuterrarium.packages` 門面。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：參考套件。

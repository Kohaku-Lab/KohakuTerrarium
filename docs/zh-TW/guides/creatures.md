---
title: 做一隻生物
summary: 生物就是一個放著設定檔和提示詞的資料夾。裡面寫什麼：從模型、工具到什麼會叫醒它、它在哪裡工作，以及怎麼拿現成的來改。
tags:
  - guides
  - creature
  - authoring
---

# 做一隻生物

**生物**是一隻你自己的 agent：一個資料夾，裡面的 `config.yaml` 寫它用哪個模型、能做什麼、什麼會叫醒它、回答送去哪裡，再加一份說明它是誰的提示詞。同一個資料夾能在網頁上跑、在終端機跑、在腳本裡跑，或當團隊裡的一員；另一隻生物也能拿它當底，改一行就好。

你可以照這一頁自己寫，也可以[說出它要做什麼](raising-creatures.md)，讓 KT 幫你做出來。

相關概念：[什麼是 agent](../concepts/foundations/what-is-an-agent.md)、[組合 agent](../concepts/foundations/composing-an-agent.md)、[模組索引](../concepts/modules/README.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 做新生物 | **Studio** → 說出它要做什麼 → **養一隻** | | `kt setup --start own`，或一個有 `config.yaml` 的資料夾 |
| 改提示詞、工具、外掛 | **Studio** → 那隻生物 | | 文字編輯器；套件裡的用 `kt edit @<package>/creatures/<name>` |
| 啟動它 | **新對話** → **一隻生物** | 在對話裡 `/spawn <資料夾>` | `kt ui <資料夾>` |
| 只改執行中的這一隻 | 對話的**設定** | 全螢幕（`ctrl+t`）設定（`alt+5`）的**這段對話**區 | |

<a id="結構"></a>

## 有哪些檔案

一隻生物就是一個資料夾：

```
creatures/my-agent/
  config.yaml            # 一定要有
  prompts/
    system.md            # 寫在 system_prompt_file
    context.md           # 寫在 prompt_context_files
  tools/                 # 自己寫的工具（可有可無）
  subagents/             # 自己寫的 sub-agent 設定（可有可無）
  memory/                # 文字或 Markdown 的記憶檔（可有可無）
```

設定檔依序找 `config.yaml`、`config.yml`、`config.json`、`config.toml`。任何地方都能用環境變數（`${VAR}` 或 `${VAR:default}`）。子資料夾名稱只是慣例：KT 不會自動載入 `tools/` 或 `subagents/` 裡的東西，要在設定裡用 `module:` 寫路徑，路徑從生物資料夾算起。

<a id="最小設定"></a>

### 最簡單的設定

```yaml
name: my-agent
controller:
  llm: anthropic/claude-opus-5.6
system_prompt_file: prompts/system.md
tools:
  - read
  - write
  - bash
```

### 設定檔能寫什麼

| 它決定 | 欄位 |
|---|---|
| 拿誰當底 | [`base_config`、`no_inherit`、`prompt_mode`](#拿另一隻來改) |
| 誰來思考 | `controller`（模型、推理強度）、`subagent_models`、`child_models`，服務沒出聲時用 [`outage`](../reference/configuration.md#服務沒有回應時) |
| 能做什麼 | [`tools`、`subagents`](#工具與-sub-agent)、[`mcp_servers`](#mcp-伺服器)、[`plugins`](#外掛)、`skills` |
| 什麼會叫醒它 | [`triggers`](#觸發器)、[`startup_trigger`](#啟動觸發器)、[`input`](#輸入與輸出) |
| 文字送去哪裡 | [`output`、`named_outputs`](#輸入與輸出)，團隊裡的 `output_wiring` |
| 在哪裡工作 | 啟動它的那個資料夾；[伺服器或容器](work-elsewhere.md)用 `works_at`；資料夾外的檔案看 `pwd_guard` |
| 記得什麼 | `memory`、`history`、[`compact`](#壓縮) |
| 做到什麼程度 | [`termination`](#什麼時候停止)、`max_iterations`、外掛 [`budget`](../reference/builtin-plugins.md#budget) |
| 在團隊裡怎麼表現 | `attention`（哪些頻道訊息立刻讀）、`spawn`（能開幾個幫手） |
| 長什麼樣子 | `look` |

每個欄位的型別和預設值看[設定檔參考](../reference/configuration.md)，想照要做的事找看[設定檔](configuration.md)。寫錯的話，生物啟動時會告訴你是哪個檔案第幾行，事先用 `kt doctor <資料夾>` 也查得到。

<a id="繼承"></a>

## 拿另一隻來改

用 `base_config` 寫要從哪一隻改：

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # 新工具，會加進去
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

你寫的和原本的這樣合併：

- **單一的值**：用你的。
- **一組設定**（`controller`、`input`、`output`、`history`、`compact`……）：只換你寫到的欄位。
- **清單**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：加在一起。`name` 相同的用**你的**，位置不變；沒 `name` 的接在後面。
- **提示詞**：每一層的 `system_prompt_file` 依序接起來，直接寫的 `system_prompt` 放最後。
- `base_config` 可以是 `@pkg/...`、`creatures/<name>`（往上找專案根目錄），或相對路徑。

不想要原本內容時有兩種寫法：

```yaml
# 1. 丟掉原本某個欄位，自己重寫
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. 丟掉原本的提示詞（等於
#    no_inherit: [system_prompt, system_prompt_file]）
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

<a id="何時使用-prompt_mode-replace"></a>

### 什麼時候用 `prompt_mode: replace`

好幾隻從同一隻改，但講話方式和職責完全不同時，例如團隊裡的專家：

```yaml
# 把現成的生物改成團隊裡的專家
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

預設是 `prompt_mode: concat`，接在原本提示詞後面，適合只想多加幾句時。

<a id="覆寫與擴充列表項目"></a>

### 換掉或加上一項

`name` 相同時用你的：

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

這裡只換掉 `bash`，其他工具都還在。

## 提示詞檔案

系統提示詞寫在 Markdown 檔，只寫**它是誰、怎麼做事**。工具清單、呼叫寫法和說明 KT 會自己加。

```markdown
<!-- prompts/system.md -->
You are a focused SWE agent. Use tools immediately rather than narrating.
Prefer minimal diffs. Validate before declaring done.
```

可以用變數，內容來自 `prompt_context_files`：

```yaml
prompt_context_files:
  style_guide: prompts/style.md
  today:       memory/today.md
```

在 `system.md` 裡這樣用：

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

生物該知道的執行方式、工具和工作資料夾 KT 都會加上，不要自己再寫一次。KT 不讀 `AGENTS.md` 或 `CLAUDE.md`；需要的話打開 kt-biome 的外掛 `context_files`。

## 提示詞裡放多少工具說明

- `tool_doc_mode: standard`（預設）：模型看到每個工具的名稱、一行說明和參數，需要時再用 `info` 工具讀完整的說明。
- `tool_doc_mode: full`：把每個工具的用法都寫進提示詞，提示詞比較長，但不用再查。只想對一個工具這樣做，在它的 `tools:` 項目寫 `doc_mode: full`。

一般用 `standard` 就好。

skill 和工具說明是兩回事。套件裡的 skill 預設不開，要在生物的 `skills:` 寫出來。提示詞裡只有一份簡短清單，不放整份 `SKILL.md`。

skill 是一個放著 `SKILL.md` 的資料夾：兩行 `---` 之間寫 `name` 和 `description`，接著是內文。模型靠 `description` 決定要不要用，所以什麼時候該用要寫在那裡。skill 可以放在生物的 `prompts/skills/`、專案或使用者的 [skill 資料夾](configuration.md#怎麼選擇從哪些資料夾找-skill)，或套件裡（[例子](../tutorials/first-package.md#步驟-5skill)）。

用 `skill`、`info` 或 `/<skill-name>` 載入從檔案讀來的 skill 時，KT 會附上它所在資料夾的完整路徑。它帶的參考資料、腳本和素材都從那個資料夾算起，呼叫工具時用完整路徑；明確寫成專案相對路徑的仍然指專案，載入 skill 也不會改變工作資料夾。附帶的檔案需要時才會讀。`/skill show <name>` 顯示同樣的內容。

生物也可以先找再用：`skill()` 列出打開的 skill，`skill(query="...")` 找名稱或說明裡有這些字的，每個字都要出現，不分大小寫，名稱完全相同的排前面。每個一行，用 `offset`（預設 0）和 `limit`（預設 10，最多 50）翻頁。隱藏和沒打開的不會列出。寫上 `name` 就是使用它，還可以加 `arguments`。清單太長、提示詞放不下時，會提示生物用這個方法找。

skill 裡的 `$ARGUMENTS` 是全部的參數，`$0` 是第一個，`$name` 是開頭用 `arguments: [name, ...]` 取了名稱的那一個；都沒寫時，參數會接在說明後面。`disable-model-invocation: true` 表示只有使用者能用，`user-invocable: false` 表示不列在 `/` 選單裡。

skill 寫了 `paths`，而工作資料夾符合時，會在你的訊息旁邊加一小段提示。同樣的提示還在對話裡時，不會再加一次。

### skill 的按語言描述

`SKILL.md` 開頭可以用 `description_i18n` 寫各種語言的說明，例如 `zh-CN`、`zh-TW`：

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

`/` 選單會用你的介面語言；沒有那個語言時用 `description`。格式不對的會略過。這只影響選單，模型看到的一直是 `description`。

## 工具格式

模型怎麼寫出工具呼叫，由 `tool_format` 決定。KT 會依它解讀，也會把對應的寫法告訴模型。

以 `bash` 執行 `ls` 為例：

- `bracket`：用 `[/name]` 開始、`[name/]` 結束，參數寫成 `@@key=value`：
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`：和 XML 標籤一樣：
  ```
  <bash command="ls"></bash>
  ```
- `native`（預設）：用供應商自己的工具呼叫（OpenAI、Anthropic 等），模型不用寫出特別的文字。
- 自己定義開頭和結尾，見[設定檔參考：`tool_format`](../reference/configuration.md)。

大多數模型用 `native` 最穩定。模型或供應商不支援時（例如某些本機模型），用 `bracket`。

## 工具與 sub-agent

```yaml
tools:
  - read                              # 只寫名稱 = 內建的
  - bash
  - name: my_tool                     # 自己寫的，或套件裡的
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # 讓生物可以在執行中自己裝上這個觸發器：
  # 它會多一個這個名稱的工具；裝上之後會一直在，
  # 每次觸發都收到 `[Trigger <id> fired]`，
  # 直到用 `delete_trigger` 拿掉。
  - { name: add_timer, type: trigger }
  - { name: watch_channel, type: trigger }
  - { name: add_schedule, type: trigger }

subagents:
  - explore
  - critic
  - name: my_specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
    can_modify: true
    options:
      budget_inherit: true
```

要像這樣寫 `type: trigger`，生物才能在執行中裝觸發器。每種觸發器自己說明工具名稱（`setup_tool_name`，例如 `add_timer`）、說明和參數。要自己寫，看[自訂模組](custom-modules.md)。

所有內建工具和 sub-agent 看[內建功能參考](../reference/builtins.md)；自己寫看[自訂模組](custom-modules.md)。

有些供應商自帶工具，這裡沒寫也會有。例如用 ChatGPT 或 Grok 訂閱的生物會有 `image_gen`；不想要的話，寫進 `disable_provider_tools`。

## 觸發器

```yaml
triggers:
  - type: timer
    options: { interval: 600 }
    prompt: "Health check: anything pending?"
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context shifted; reconsider plan."
  - type: custom
    module: ./triggers/webhook.py
    class: WebhookTrigger
```

可用的種類：`timer`、`schedule`（按鐘點，例如 `daily_at: "09:00"`；只要某幾天就加 `days: [mon, thu]` 或 `days: [5, last]`）、`happening`（[手機上的事](#由充電貼紙或地點叫醒)）、`context`、`channel`、`custom`、`package`。要讓生物自己定時間，給它 `add_schedule` 工具（看[工具與 sub-agent](#工具與-sub-agent)）。已經在跑的生物，可以由你（看[下面](#定時提醒)）、[Gems](gems.md) 或[管理 KT 的 agent](symbionts.md#整個-kt) 定時間：「每天早上九點告訴我有什麼新的」（`kt_change` 的 `times`）。觸發器怎麼運作看[概念：觸發器](../concepts/modules/trigger.md)。

間隔一分鐘以上的 `timer`，KT 重新啟動後會接著原本的時間算：每四小時一次的，如果只剩一小時，就在一小時後觸發。時間在 KT 沒開的時候到了，啟動幾秒後補觸發一次，只補一次。

### 定時提醒

你可以用自己的話，在固定時間，或[手機上發生某件事時](#由充電貼紙或地點叫醒)，告訴執行中的生物一件事，例如每 30 分鐘「重讀一次你的規則，對照你正在做的事」：

- **網頁和手機：** 對話的設定 → **觸發器** →「到時候告訴它一件事」。每一列會顯示下次的時間，也在那裡修改或移除。
- **ktui：** 設定 `alt+5` → **觸發器**。
- **任何聊天：** `/triggers every 30m <內容>`、`/triggers hourly 15 <內容>` 或 `/triggers daily 09:00 <內容>`；時間後面加上 `on mon,thu` 就只在這幾天。`/triggers` 列出全部，`/triggers remove 1` 移除一個。

時間照時鐘算：每 30 分鐘就是整點和半點。生物在忙時遇到的時間會略過，提醒才不會越積越多；每天一次的（`daily`）會在兩個步驟之間送到。提醒存在對話裡，生物在別台電腦上也能用，照那台的時鐘。對話沒在跑時那些時間不算。由別的程式（Claude Code、Codex）跑的生物沒有這個功能。

### 由充電、貼紙或地點叫醒

手機開始充電（`charging`）、拔掉充電線（`unplugged`），感應到一張 NFC 貼紙（`tag`），或到了你取過名字的地點（`arrived`）、離開那裡（`left`）時，[Android 手機上的 KT App](use-from-outside.md#android-app) 會回報給你的 KT。在等這件事的生物就會收到你寫的話；它正在忙的話，會在兩個步驟之間收到：

- **網頁和手機：** 和設定時間是同一個地方，原本選時間的選單改選手機事件就好。貼紙和地點都可以指定名稱，例如「書桌」、「家裡」；不填的話，任何一個都算。
- **ktui 和任何聊天：** `/triggers when charging: <內容>`、`/triggers when tag 書桌: <內容>`、`/triggers when arrived 家裡: <內容>`，內容前面有冒號。手機一天不只充一次電，想限定時段可以在冒號前加 `between 18:00-06:00`，限定星期幾加 `on mon,thu`。時段跨過午夜時，午夜後的部分算在前一天。
- **寫在設定檔裡：** `- {type: happening, what: tag, which: 書桌, prompt: 整理書桌清單}`，看[設定參考](../reference/configuration.md)。

同一件事在一分鐘內只算一次。事情過了超過十二小時 KT 才收到的話，不會叫醒任何生物；對話沒在跑時發生的也不會。

## 啟動觸發器

生物啟動時執行一次：

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

<a id="終止條件"></a>

## 什麼時候停止

```yaml
termination:
  max_turns: 20
  max_duration: 300          # 最多執行幾秒
  idle_timeout: 60           # 沒事做時等幾秒
  keywords: ["DONE", "SHUTDOWN"]
```

符合任一項生物就停。`keywords` 是在模型回答裡找這些字。

想限制輪數、而且跟 sub-agent 合起來算，用生物的 `max_iterations` 和 sub-agent 的 `budget_*`。

## Session key

同一個程式裡用 `Agent.build` 建的生物，寫一樣的 `session_key` 就共用同一個 `Session`（記憶和頻道）：

```yaml
session_key: shared_workspace
```

沒寫就各用各的。用 `kt run`、網頁或應用程式跑的生物不管怎麼寫都各用各的。在生態瓶裡每隻有自己的 `Session`，大家共用一個 `Environment`；看[概念：對話與 Environment](../concepts/modules/session-and-environment.md)。

<a id="框架指令"></a>

## 模型可以用的指令

用 bracket 或 XML 格式時，模型可以在回答裡直接寫指令給 KT。有哪些，KT 會寫在提示詞裡。

用 `native` 時沒有這些，改用 `info` 和 `skill` 工具。以 bracket 格式為例：

- `[/info]tool_or_subagent[info/]`：讀完整的說明。
- `[/read_job]job_id[read_job/]`：讀背景工作的輸出（可以加 `--lines N` 和 `--offset M`）。
- `[/jobs][jobs/]`：列出正在執行的工作。
- `[/wait]job_id[wait/]`：等背景工作做完再繼續這一輪。
- `[/skill]skill_name [args][skill/]`：使用一個 skill。

讀背景工作的指令叫 `read_job`，因為 `read` 已經是讀檔案的工具。

agent 用這些指令讀串流的工具輸出、查沒記住的文件，以及跟自己的背景工作同步。

<a id="使用者指令"></a>

## 你可以用的指令

在終端機輸入框打。最常用的（[完整清單](../reference/builtins.md#使用者命令)）：

| 指令 | 別名 | 做什麼 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出所有指令 |
| `/status` | `/info` | 模型、訊息、工具、工作和壓縮的狀態 |
| `/clear` | | 清除對話 |
| `/model [name]` | `/llm` | 列出或更換模型 |
| `/model pictures [name]` | | 列出或更換[畫圖用的模型](models-and-keys.md#畫圖用的模型) |
| `/model key [name]` | | 列出供應商的[金鑰](models-and-keys.md#一家供應商用好幾把金鑰)，或選優先使用的那把 |
| `/compact` | | 現在就壓縮 |
| `/regen` | `/regenerate`, `/retry` | 重新產生上一次的回答 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 看外掛，打開或關掉 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 看 skill，打開或關掉 |
| `/<skill-name> [args]` | （無） | 使用一個打開的 skill |
| `/exit` | `/quit`, `/q` | 結束 |

也可以加上自己的指令：寫在[套件](packages.md)（`kohaku.yaml` 的 `user_commands:`）或[外掛](plugins.md)（`contribute_user_commands`）裡。

有好幾個供應商時，`/model` 最好連供應商一起寫，例如 `codex/gpt-6.2-sol` 或 `openai/gpt-6.2-sol`。

## 輸入與輸出

```yaml
input:
  type: cli                  # 或：cli_nonblocking、tui、none、custom、package
  prompt: "> "               # 終端機的提示符號；預設是生物的名稱
  exit_commands: ["exit", "quit"]

output:
  type: stdout               # 或：stdout_prefixed、console_tts、dummy_tts、tui、custom、package
  named_outputs:
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

`named_outputs` 讓工具或 sub-agent 把內容送到指定地方，例如 Discord、語音或檔案。看[概念：輸出](../concepts/modules/output.md)。

<a id="每隻生物的-mcp-server"></a>

## MCP 伺服器

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
```

生物也拿到你在設定裡加的伺服器（`kt config mcp`）；`name` 相同時用這裡的。模型透過 `mcp_list`、`mcp_call` 這幾個工具使用 MCP 的工具。完整說明見 [MCP](mcp.md)。

## 壓縮

```yaml
compact:
  enabled: true
  threshold: 0.8             # 用到 max_tokens 的這個比例時開始
  target: 0.5                # 壓縮到這個比例
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # 寫摘要的模型；`inherit` 是用生物自己的
```

壓縮在背景跑，生物照常工作。見[對話](sessions.md)和[概念：歷史與壓縮](../concepts/modules/history-and-compaction.md)。

## 外掛

只給這隻生物加上外掛：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # 來自已安裝的套件
```

見[外掛](plugins.md)。

<a id="封裝生物給別人用"></a>

## 給別人用

把生物的資料夾放進一個套件：

```
my-creatures/
  kohaku.yaml
  creatures/
    my-agent/
      config.yaml
      prompts/...
```

`kohaku.yaml`：

```yaml
name: my-creatures
version: "0.1.0"
description: "My shared creatures"
creatures:
  - name: my-agent
```

裝在自己的電腦上（可以繼續修改），或用 git 發布：

```bash
kt install ./my-creatures -e
# 然後：
kt run @my-creatures/creatures/my-agent
```

推上 git 之後別人就能用 `kt install <url>` 裝。完整做法看[套件](packages.md)。

## 疑難排解

- **模型寫了工具呼叫但沒執行。** 檢查 `tool_format`。用 `native` 時供應商要支援工具呼叫。
- **提示詞裡有兩份工具清單。** 你在 `system.md` 也寫了一份。刪掉它，KT 會自己加。
- **原本的設定不見了。** 單一的值會換成你寫的；清單會加在一起，除非寫了 `no_inherit`。
- **找不到 `base_config: "@pkg/..."`。** 用 `kt list` 看套件裝了沒。它們在 `~/.kohakuterrarium/packages/`。

## 延伸閱讀

- [設定檔](configuration.md)：按要做的事整理的寫法。
- [自訂模組](custom-modules.md)：自己寫工具、輸入、輸出、觸發器和 sub-agent。
- [外掛](plugins.md)：不改原本的程式就加新行為。
- [套件](packages.md)：分享生物。
- [設定檔參考](../reference/configuration.md)：每個欄位。

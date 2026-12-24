---
title: 撰寫生物
summary: 提示詞設計、工具與子代理選擇、LLM 設定檔選用，以及把生物發佈為可重用套件。
tags:
  - guides
  - creature
  - authoring
---

# 生物

給想要撰寫、自訂或封裝獨立 agent 的讀者。

**生物**是一個自包含的 agent：擁有自己的控制器、工具、子代理、觸發器、提示詞與 I/O。一隻生物可以獨立執行（`kt run path/to/creature`）、繼承自另一隻生物，或封裝在套件中發佈。它永遠不會知道自己是否身處某個生態瓶中。

概念預習：[什麼是 agent](../concepts/foundations/what-is-an-agent.md)、[組合 agent](../concepts/foundations/composing-an-agent.md)、[模組索引](../concepts/modules/README.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 做一隻新生物 | **Studio** → **新增** → **一個生物** | | `kt setup --start own`，或一個有 `config.yaml` 的資料夾 |
| 改它的提示詞、工具與外掛 | **Studio** → 那隻生物 | | 文字編輯器；套件裡的用 `kt edit @<package>/creatures/<name>` |
| 啟動它 | **新工作階段** → **由設定** | 在工作階段裡 `/spawn <資料夾>` | `kt-ui <資料夾>` |
| 只改執行中的這一隻 | 工作階段的**設定** | 全螢幕（`ctrl+t`）的設定（`alt+5`）的 **這個工作階段** 部分 | |

## 結構

一隻生物存在於一個資料夾中：

```
creatures/my-agent/
  config.yaml            # 必填
  prompts/
    system.md            # 由 system_prompt_file 引用
    context.md           # 由 prompt_context_files 引用
  tools/                 # 可選的自訂工具模組 (慣例)
  subagents/             # 可選的自訂子代理設定 (慣例)
  memory/                # 可選的文字 / Markdown 記憶檔案 (慣例)
```

查找順序為：`config.yaml` → `config.yml` → `config.json` → `config.toml`。環境變數插值（`${VAR}` 或 `${VAR:default}`）可在 YAML 任意位置使用。子資料夾名稱只是慣例：loader 會依每個 `module:` 路徑相對於代理資料夾解析，但並不會自動掃 `tools/` 或 `subagents/`。

### 最小設定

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

每個欄位都對應到 `AgentConfig` dataclass。任務導向索引請見[設定](configuration.md)；完整欄位請見 [reference/configuration](../reference/configuration.md)。

## 繼承

可將既有生物作為基底重用：

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # 新工具，會附加進去
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

規則：所有欄位都遵循同一套統一模型：

- **純量**：子層覆蓋父層。
- **字典**（`controller`、`input`、`output`、`history`、`compact`……）：淺層合併。
- **以識別鍵為準的列表**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：依 `name` 做 union。若名稱衝突，**子層勝出**，並原地取代基底項目。沒有 `name` 的項目則直接串接。
- **提示詞檔案**：`system_prompt_file` 會沿著繼承鏈串接；行內 `system_prompt` 最後附加。
- `base_config` 可解析 `@pkg/...`、`creatures/<name>`（往上尋找專案根目錄），或相對路徑。

有兩個指令可用來退出預設繼承：

```yaml
# 1. 完全丟棄某個繼承欄位，然後從頭定義
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. 取代整條繼承來的提示詞鏈（是
#    no_inherit: [system_prompt, system_prompt_file] 的語法糖）
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

### 何時使用 `prompt_mode: replace`

這對**生態瓶中的生物**特別有用：它們可能繼承同一個基底 persona，但需要完全不同的語氣。

```yaml
# 生態瓶中的生物，把 OOTB 生物重新用途化為團隊專家
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

預設值（`prompt_mode: concat`）適合用在：你想擴充基底提示詞，而不是取代它，尤其當它代表的是某種通用契約時。

### 覆寫與擴充列表項目

以 `name` 發生衝突時，子層項目會勝出：

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

子層的 `bash` 會原地取代基底的 `bash`；其他繼承來的工具則會保留。

## 提示詞檔案

請將 system prompt 放在 Markdown 中。裡面只放**人格與指引**；工具列表、呼叫語法與完整工具文件都會自動聚合。

```markdown
<!-- prompts/system.md -->
You are a focused SWE agent. Use tools immediately rather than narrating.
Prefer minimal diffs. Validate before declaring done.
```

模板變數來自 `prompt_context_files`：

```yaml
prompt_context_files:
  style_guide: prompts/style.md
  today:       memory/today.md
```

在 `system.md` 中：

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

KT 會自動加上生物需要知道的事：它的工具、執行方式與工作資料夾。請不要自行重複這些內容。KT 不會讀取 `AGENTS.md` 或 `CLAUDE.md`；需要時請開啟 kt-biome 的 `context_files` 外掛。

## 提示詞裡放多少工具說明

- `tool_doc_mode: standard`（預設）：模型看到每個工具的名稱、一行說明與參數 schema；需要時由控制器用 `info` 工具載入完整文件。
- `tool_doc_mode: full`：每個工具的用法都先放進提示詞（提示詞較大，來回較少）。只想對一個工具這樣做時，在那個 `tools:` 條目寫 `doc_mode: full`。

除非你要把每個工具的說明都寫在提示詞裡，否則用 `standard`。

程序性的 skill 和工具文件是分開的。找到的套件 skill 預設停用，由生物用 `skills:` 打開；提示詞只得到一份有位元組上限的 skill 索引，不會放入每份 `SKILL.md` 的全文。

skill 是一個放著 `SKILL.md` 的資料夾：兩行 `---` 之間寫 `name` 和 `description`，接著是內文。模型靠 `description` 決定要不要用，所以什麼時候該用要寫在那裡。skill 可以放在生物的 `prompts/skills/`、專案或使用者的 [skill 資料夾](configuration.md#怎麼選擇生物會掃描哪些-skill-目錄)，或套件裡（[例子](../tutorials/first-package.md#步驟-5技能)）。

用 `skill`、`info` 或 `/<skill-name>` 載入從檔案讀取的 skill 時，會附上它的絕對目錄。它附帶的參考資料、腳本與素材以那個目錄為準，工具呼叫請用絕對路徑。明確寫出的專案相對路徑仍指專案；載入 skill 不會改變工作目錄。`/skill show <name>` 顯示同樣的說明。附帶檔案只在需要時讀取。

`skill` 工具也能不載入內文就找 skill。`skill()` 瀏覽已啟用且模型看得到的 skill；`skill(query="...")` 要求每個以空白分開的字都出現在完整名稱或說明裡（不分大小寫，名稱完全相同的排最前）。隱藏與停用的 skill 不列出；每個條目一行，完整名稱加上截短的說明，並附總數與下一頁的呼叫；`offset`（預設 0）與 `limit`（預設 10，最多 50）分頁。加上 `name` 與選用的 `arguments` 就是使用一個 skill。提示詞裡的索引放不下時，會提示改用瀏覽與搜尋。

`paths` 條件符合的 skill 還會在使用者的訊息旁邊加入一段關於工作資料夾的簡短提示。模型只收到一次：上下文裡還有同樣的提示時，不會再加入。

### 技能的按語言描述

`SKILL.md` 的 front matter 可用 `description_i18n` 提供按介面語言的描述（鍵為介面 locale，例如 `zh-CN`、`zh-TW`）：

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

`/` 選單按目前介面語言挑選項目；該語言缺少（或整個欄位缺少）時退回 `description`。任意字串 locale 鍵都會保留；格式不正確的值（`description_i18n` 不是映射、值不是字串、空鍵或空值）會被忽略。此欄位只由命令清單（command inventory）傳回：技能索引與模型看到的內容仍使用 `description`。

## 工具格式

它控制 LLM 輸出工具呼叫（以及框架指令呼叫）時所用的語法。這會同時影響 parser 與 system prompt 中的 framework-hints 區塊。

以下是 `bash` 呼叫、`command=ls` 的具體例子：

- `bracket`：以 `[/name]` 開始、`[name/]` 結束，參數用 `@@key=value` 行表示：
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`：標準的帶屬性標籤形式：
  ```
  <bash command="ls"></bash>
  ```
- `native`（預設）：供應商原生 function calling（OpenAI / Anthropic tool use）。LLM 不輸出文字區塊，而由 API 以結構化方式攜帶呼叫。
- dict：自訂分隔符（見 [configuration reference：`tool_format`](../reference/configuration.md)）。

三種格式可以互換，選擇最適合你模型的即可。`native` 在主流供應商上通常最穩定；`bracket` 則幾乎到處都能用，包括本機模型。

## 工具與子代理

```yaml
tools:
  - read                              # 簡寫 = 內建
  - bash
  - name: my_tool                     # 自訂 / 套件工具
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # 把通用觸發器暴露成 setup 工具：LLM 可以在執行中呼叫這個
  # 工具名稱來安裝它。框架用 `CallableTriggerTool` 包裝觸發器
  # 類別；說明前面會加上「**Trigger**: 」，讓 LLM 知道這是安裝
  # 長期存在的東西，而不是立即做一件事。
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

可安裝的觸發器由每隻生物自己打開：沒有任何 `type: trigger` 項目的生物，無法在執行中安裝觸發器。每個通用 `BaseTrigger` 子類別都宣告自己的 `setup_tool_name`（例如 `add_timer`）、`setup_description` 與 `setup_param_schema`。要自己寫，見[自訂模組](custom-modules.md)的觸發器一節。

完整的工具與子代理目錄見 [reference/builtins](../reference/builtins.md)；自己寫見[自訂模組](custom-modules.md)。

供應商有原生工具時，有些工具不列在這裡也會出現。例如使用 Codex 的生物會自動得到 `image_gen`，除非用 `disable_provider_tools` 關掉。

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

內建型別：`timer`、`context`、`channel`、`custom`、`package`。需要時鐘對齊的 scheduler 時，請改用 `add_schedule` setup 工具 (見 [工具與子代理](#工具與子代理))。模組文件：[concepts/modules/trigger](../concepts/modules/trigger.md)。

## 啟動觸發器

會在生物啟動時觸發一次：

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

## 終止條件

```yaml
termination:
  max_turns: 20
  max_duration: 300          # 秒
  idle_timeout: 60           # 只在等待的秒數
  keywords: ["DONE", "SHUTDOWN"]
```

只要任一條件達成，代理就會停止。`keywords` 會對控制器輸出做子字串比對。

如果要的不是停止條件，而是父代理與子代理共用的輪次上限，在生物上用 `max_iterations`，在子代理上用 `budget_*` 選項。

## Session key

在同一個程式裡用 `Agent.build` 建立的生物，寫了同一個 `session_key` 就共用同一個 `Session`（memory 筆記 + 頻道）：

```yaml
session_key: shared_workspace
```

沒有設定時，生物用自己的 `Session`；`kt run`、網頁與應用程式裡的生物不論設定什麼，一律用自己的。在生態瓶中，每隻生物都有自己的私有 `Session` 與共享 `Environment`；見 [concepts/modules/session-and-environment](../concepts/modules/session-and-environment.md)。

## 框架指令

控制器可以輸出內嵌指令直接與框架溝通（不需工具來回）。這些指令寫在提示詞的 framework-hints 區塊。

它們存在於文字形式的 `tool_format`（bracket、XML），與它共用語法；`native` 的生物改用 `info` 與 `skill` 工具。以下是 bracket 例子，佔位處以裸識別字表示：

- `[/info]tool_or_subagent[info/]`：需要時載入完整文件。
- `[/read_job]job_id[read_job/]`：讀取背景作業的輸出（內文接受 `--lines N` 與 `--offset M`）。
- `[/jobs][jobs/]`：列出執行中的作業與其 ID。
- `[/wait]job_id[wait/]`：這一輪等到背景作業完成。
- `[/skill]skill_name [args][skill/]`：明確使用一個 skill。

指令名稱與工具名稱共用同一個命名空間；讀取作業輸出的指令叫 `read_job`，就是為了不和讀檔工具 `read` 衝突。

代理用這些指令讀取串流的工具輸出、查詢沒記住的文件，以及和自己的背景工作同步。

## 使用者指令

由**使用者**在 CLI/TUI 提示字元輸入的斜線指令。最常用的（[全部](../reference/builtins.md)）：

| 指令 | 別名 | 效果 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出指令 |
| `/status` | `/info` | 模型、訊息、工具、作業、壓縮狀態 |
| `/clear` | | 清除對話 |
| `/model [name]` | `/llm` | 列出或切換 LLM 設定檔 |
| `/compact` | | 手動壓縮 |
| `/regen` | `/regenerate`, `/retry` | 重新執行上一輪 assistant 回應 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 管理生命週期外掛 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 管理 skill |
| `/<skill-name> [args]` | （無） | 使用者直接使用一個已啟用的 skill |
| `/exit` | `/quit`, `/q` | 正常結束 |

自己的指令來自[套件](packages.md)（`kohaku.yaml` 的 `user_commands:`）或[外掛](plugins.md)（`contribute_user_commands`）。

`/model` 接受帶供應商的名稱，例如 `codex/gpt-6.2-sol` 或 `openai/gpt-6.2-sol`；設定了多個供應商時，這樣寫最明確。

## 輸入與輸出

```yaml
input:
  type: cli                  # 或：cli_nonblocking、tui、none、custom、package
  prompt: "> "               # 純文字終端機；預設是 creature 的名字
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

`named_outputs` 讓工具或子代理能路由到特定輸出端（例如 Discord webhook、TTS、檔案）。詳見 [concepts/modules/output](../concepts/modules/output.md)。

## 每隻生物的 MCP server

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
```

生物也會得到你設定裡的伺服器（`kt config mcp`）；這裡同樣 `name` 的條目優先。控制器透過 meta-tool（`mcp_list`、`mcp_call`）使用 MCP 工具。完整說明見 [MCP](mcp.md)。

## 壓縮

```yaml
compact:
  enabled: true
  threshold: 0.8             # 達到 max_tokens 的這個比例時觸發
  target: 0.5                # 壓縮後的目標
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # 摘要用的模型；`inherit` 是它自己的模型
```

壓縮在背景執行，不會擋住控制器。見[工作階段](sessions.md)與 [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md)。

## 外掛

只為這隻生物加上外掛：

```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # 來自已安裝套件的 manifest
```

見[外掛](plugins.md)。

## 封裝生物給別人用

把生物資料夾放進一個套件：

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

安裝在本機（可編輯），或用 git 發佈：

```bash
kt install ./my-creatures -e
# 然後：
kt run @my-creatures/creatures/my-agent
```

把儲存庫推上 git 之後，任何人都能 `kt install <url>`。完整流程見[套件](packages.md)。

## 疑難排解

- **代理不理會工具呼叫語法。** 檢查 `tool_format`。設成 `native` 時，底層供應商必須支援。
- **system prompt 裡有兩份工具清單。** 你在 `system.md` 裡寫了一份。刪掉它；聚合器會自動加入。
- **繼承後子層蓋掉了全部。** 純量就是這樣。要保留父層的清單，就不要在子層重新宣告。
- **`base_config: "@pkg/..."` 找不到。** 用 `kt list` 確認套件已安裝；套件參照位於 `~/.kohakuterrarium/packages/`。

## 延伸閱讀

- [設定](configuration.md)：依任務整理的做法。
- [自訂模組](custom-modules.md)：自己寫工具、輸入、輸出、觸發器與子代理。
- [外掛](plugins.md)：不 fork 模組就能加上行為。
- [套件](packages.md)：發佈生物給別人用。
- [Reference / configuration](../reference/configuration.md)：每個欄位。

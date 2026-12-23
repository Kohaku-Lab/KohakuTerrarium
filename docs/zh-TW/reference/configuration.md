---
title: 設定
summary: 生物、生態瓶、LLM profile、MCP server、壓縮、外掛、輸出接線的每一個欄位。
tags:
  - reference
  - config
---

# 設定

生物、生態瓶、LLM profile、MCP server、套件 manifest 的所有欄位。檔案格式：YAML (建議)、JSON、TOML。所有檔案都支援載入時的 `${VAR}` / `${VAR:default}` 環境變數插值。

生物跟生態瓶怎麼搭的心智模型請看 [concepts/boundaries](../concepts/boundaries.md)。實際操作的例子請看 [guides/configuration](../guides/configuration.md) 與 [guides/creatures](../guides/creatures.md)。

## 路徑解析

Config 裡指到其他檔案或套件的欄位，解析順序：

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>` (遇到 `<pkg>.link` 會跟著走，給 editable 安裝用)。
2. `creatures/<name>` 或類似的 project-relative 形式 → 從當前代理資料夾往上走到專案根。
3. 其他情況相對於代理資料夾 (繼承情境下則 fallback 到 base config 的資料夾)。

---

## 生物設定 (`config.yaml`)

由 `kohakuterrarium.core.config.load.load_agent_config` 載入。檔案查找順序：`config.yaml` → `config.yml` → `config.json` → `config.toml`。

### 頂層欄位

| 欄位 | 型別 | 預設 | 必要 | 說明 |
|---|---|---|---|---|
| `name` | str |（無）| 是 | 生物名稱。沒設 `session_key` 時就拿來當預設 session key。 |
| `version` | str | `"1.0"` | 否 | 資訊用。 |
| `base_config` | str | `null` | 否 | 要繼承的 parent config (`@package/path`、`creatures/<name>`、或相對路徑)。 |
| `controller` | dict | `{}` | 否 | LLM/控制器區塊。見 [Controller](#controller-區塊)。 |
| `system_prompt` | str | `"You are a helpful assistant."` | 否 | 行內 system prompt。 |
| `system_prompt_file` | str | `null` | 否 | Markdown prompt 檔路徑，相對於代理資料夾。會沿繼承鏈串接。 |
| `prompt_context_files` | dict[str,str] | `{}` | 否 | Jinja 變數 → 檔案路徑；prompt 渲染時讀進來插入。 |
| `tool_doc_mode` | str | `"dynamic"` | 否 | `brief` (只有名稱與描述，首次使用前需 `info`)、`standard` (再加完整參數 schema) 或 `full` (內聯使用層文件)。單一工具可用 `tools:` 項目的 `doc_mode` 覆寫。 |
| `background_jobs` | bool | `true` | 否 | `false` 時所有工具與子代理呼叫都在前景執行：工具 schema 不再提供 `run_in_background`，傳入也會被忽略，提示詞也不再提及背景工作。由使用者移到背景的呼叫（從介面操作，或在呼叫執行期間送出訊息）不受影響。 |
| `mcp_tool_listing` | str | `"compact"` | 否 | MCP 啟動 prompt 清單：`compact`（有界伺服器名稱 + instructions 第一個非空行摘要 + 探索指引；細節用 `mcp_list`）或 `full`（舊版完整列出 server / 工具 / 參數）。與 `tool_doc_mode` 獨立。 |
| `include_tools_in_prompt` | bool | `true` | 否 | 是否納入自動生成的工具清單。 |
| `include_hints_in_prompt` | bool | `true` | 否 | 是否納入框架提示 (工具呼叫語法、`info` / `read_job` / `jobs` / `wait` 指令範例)。 |
| `max_messages` | int | `0` | 否 | 對話上限。`0` = 無上限。 |
| `ephemeral` | bool | `false` | 否 | 每回合後清空對話 (group-chat 模式)。 |
| `session_key` | str | `null` | 否 | 覆寫預設 session key (原本是 `name`)。 |
| `input` | dict | `{}` | 否 | Input 模組設定。見 [Input](#input)。 |
| `output` | dict | `{}` | 否 | Output 模組設定。見 [Output](#output)。 |
| `tools` | list | `[]` | 否 | 工具條目。見 [工具](#工具)。 |
| `subagents` | list | `[]` | 否 | 子代理條目。見 [子代理](#子代理)。 |
| `triggers` | list | `[]` | 否 | 觸發器條目。見 [觸發器](#觸發器)。 |
| `compact` | dict | `null` | 否 | 壓縮設定。見 [壓縮](#壓縮)。 |
| `startup_trigger` | dict | `null` | 否 | 啟動時觸發一次的觸發器。`{prompt: "..."}`。 |
| `termination` | dict | `null` | 否 | 終止條件。見 [終止](#終止)。 |
| `sanitize_orphan_tool_calls` | bool | `true` | 否 | 送出歷史給 provider 前，移除孤立的 tool-call / tool-result 片段。 |
| `pwd_guard` | str | `"warn"` | 否 | 工作目錄之外的檔案存取：`warn` (放行；第一次用到某個路徑時，結果會註明)、`block` (一律拒絕) 或 `off` (不檢查)。工作目錄只是預設位置，不是沙箱；需要真正的能力限制請用 `sandbox` 外掛。 |
| `tool_format` | str \| dict | `"bracket"` | 否 | `bracket`、`xml`、`native`，或自訂 dict 格式。`native` 需要設定的 LLM provider 支援結構化的 tool calling。 |
| `mcp_servers` | list | `[]` | 否 | 每隻代理的 MCP server。見 [MCP server](#生物-config-裡的-mcp-server)。 |
| `plugins` | list | `[]` | 否 | 外掛。見 [外掛](#外掛)。 |
| `no_inherit` | list[str] | `[]` | 否 | 改成**取代**而非合併的 key。例如 `[tools, subagents]`。 |
| `memory` | bool \| dict | `true` | 否 | `false` 不帶 [`memory`](builtins.md) 工具；`{enabled: false}` 意思相同。`folder` 決定誰共用保留的筆記：`project`（預設，同一個專案資料夾的所有工作階段）、`creature`（這隻生物的所有工作階段），或一個資料夾的路徑（相對於生物的資料夾）。 |
| `history` | dict | `{}` | 否 | 工作階段歷史的搜尋：`history.embedding.{provider,model}`。見 [歷史搜尋](#歷史搜尋)。 |
| `spawn` | dict | `{}` | 否 | 生物底下可以活著多少生物：`first`、`ratio`、`limit`。見 [生成上限](#生成上限)。 |
| `output_wiring` | list | `[]` | 否 | 每隻生物的回合輸出自動路由。見 [輸出接線](#輸出接線)。 |

### Controller 區塊

為了向後相容，下列欄位也可以放在頂層。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `llm` | str | `""` | `~/.kohakuterrarium/llm_profiles.yaml` 裡的 profile 參照 (例如 `codex/gpt-6-sol`、`anthropic/claude-opus-4.7`)。可帶上行內的 variation selector，例如 `anthropic/claude-opus-4.7@reasoning=xhigh`。 |
| `model` | str | `""` | 沒設 `llm` 時用的行內 model id。也接受 `name@group=option` 形式的 selector。 |
| `provider` | str | `""` | 當 `model` 同一個 id 綁到多個 backend 時 (例如 `openai` vs `openrouter`) 用來消除歧義。 |
| `variation_selections` | dict[str,str] | `{}` | 每個 group 的 variation 覆寫：`{group_name: option_name}`。見 [Variation selector](#variation-selector)。 |
| `variation` | str | `""` | 單一 option 選擇的簡寫；會對 preset 的 group 做解析。 |
| `auth_mode` | str | `""` | 空 (自動)、`codex-oauth` 等。 |
| `api_key_env` | str | `""` | 裝 key 的環境變數。 |
| `base_url` | str | `""` | 覆寫 endpoint URL。 |
| `temperature` | float | `0.7` | Sampling temperature。 |
| `max_tokens` | int \| null | `null` | 對映到解析後 profile 的 `max_output` (每次回應的輸出上限)，不是 `max_context` (整體 window)。 |
| `reasoning_effort` | str | `"medium"` | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`。Codex 直接讀取；其他 provider 請用 `extra_body` (見 [Provider 專屬 `extra_body` 說明](#provider-專屬-extra_body-說明))。 |
| `service_tier` | str | `null` | `priority`、`flex`。 |
| `extra_body` | dict | `{}` | 深層合併到解析後 preset 的 `extra_body` 上 (後者可能已經帶有 variation patch)。 |
| `tool_doc_mode`、`include_tools_in_prompt`、`include_hints_in_prompt`、`max_messages`、`ephemeral`、`tool_format` | | | 對映頂層同名欄位。 |

每回合解析順序 (見 `llm/profiles/resolve.py:resolve_controller_llm`)：

1. CLI 旗標 `--llm` 勝過 YAML 裡的 `controller.llm`。
2. 否則用 `controller.llm` (preset 名稱 + 可選的 `@group=option` selector)。
3. 否則用 `controller.model`：依 model id 對內建與使用者 preset registry 做比對。`controller.provider` 用來消除跨 backend 的碰撞；`name@group=option` 形式的 selector 也會被拆出來。
4. 如果 `llm` 跟 `model` 都沒設，fallback 到 `llm_profiles.yaml` 的 `default_model`。
5. Profile 解析完成後，控制器的 `temperature`、`reasoning_effort`、`service_tier`、`max_tokens` (remap 到 `max_output`) 與 `extra_body` 會疊加上去。`extra_body` 是深層合併，其他覆寫是純量取代。

### Variation selector

Preset 可以暴露 **variation groups**：兩層 dict `{group_name: {option_name: patch}}`，讓單一 preset 服務多組旋鈕 (reasoning effort、speed、thinking level) 而不用重複建立條目。選擇可以寫在 preset 參照字串裡，或透過 controller 上明確的 dict 欄位。

簡寫形式 (`--llm`、`controller.llm`、或 `controller.model` 都能用)：

```text
anthropic/claude-opus-4.7@reasoning=xhigh                 # 單一 group = option
codex/gpt-6-sol@reasoning=xhigh,speed=fast      # 多 group，用逗號分隔
anthropic/claude-opus-4.7@xhigh                           # 裸 option；自動解析到
                                                # 唯一符合的 group
                                                # (有歧義會失敗)
```

明確形式 (在 config 組裝 selector 時建議用這個)：

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  variation_selections:
    reasoning: xhigh
  # 或者，單一 option 簡寫：
  variation: xhigh
```

規則：

- 裸簡寫 (`@xhigh`) 如果有多個 group 都吻合該 option，會被拒絕，請用 `@group=option` 消除歧義。
- 未知 group 或 option 在解析時會 raise。
- Variation patch 只能寫入下列 root：`temperature`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`extra_body`。其他都會被拒絕。
- 同一個 dotted path 上的跨 group 碰撞會 raise：兩個 selection 不能同時宣告 `extra_body.reasoning.effort`。

`context=<大小>` 對所有 preset 都能用，不需要 group。它設定 `max_context`，也就是 KT 壓縮歷史所依據的預算；它不會送給 provider。大小可以是整數 token 數，或 `<n>k` / `<n>m` (不分大小寫，`k` = 1,000，`m` = 1,000,000，結果為整數時可以帶小數：`1.5m`)。它可以和其他 group 組合：

```text
codex/gpt-6.1-sol@reasoning=high,context=500k
codex/gpt-6.1-sol@context=500000                # 同一個預算
```

標準識別字用最短形式寫大小 (`context=500k`、`context=1m`)，所以儲存的 selector 會解析回同一個數字。每個 option 都只設定 `max_context` 的 `context` group (舊的 `200k` / `1m` 寫法，有些套件仍在使用) 按這個數字選擇處理：它不再作為 group 列出，`context_window` 預設取最大的 option，名字不是大小的 option (`long`) 仍解析到它的數字。option 還修改其他欄位的 `context` group 保留它的命名 option；其他值當成大小解析。Preset 帶有一個僅供參考的 `context_window` (KT 已知的模型視窗大小)。它不限制任何值：UI 用它在 `max_context` 比較大時給出提示。

每個 preset 的 group 與 option 目錄請看 [builtins.md：Variation groups](builtins.md#variation-groups)。

### Provider 專屬 `extra_body` 說明

`extra_body` 會被深層合併進 JSON request body。每個 provider 讀 reasoning/effort 旋鈕的路徑不一樣，請設 provider 實際會認的那個旋鈕：

| Provider | 標準路徑 | 說明 |
|---|---|---|
| Codex (ChatGPT-OAuth) | 頂層 `reasoning_effort`、`service_tier` | GPT-6 Sol 檔位：`low\|medium\|high\|xhigh\|max`。Fast 模式：在 `codex/gpt-6-sol` 上用 `speed=fast` variation，它會對映到 `service_tier: priority`。直接寫 `service_tier: fast` 會被 OpenAI API 拒絕。 |
| OpenAI direct (`-api` preset) | `extra_body.reasoning.effort` | 完整級距 `none\|low\|medium\|high\|xhigh`。 |
| OpenRouter (`-or` preset) | `extra_body.reasoning.effort` | 統一級距 `minimal\|low\|medium\|high`；只有少數幾個 model (Opus 4.7、GPT-5.x) 會認 `xhigh`。 |
| Anthropic direct | `extra_body.output_config.effort` | Compat endpoint 會默默丟掉頂層 `reasoning_effort` / `service_tier`。Opus 4.7、Sonnet 5、Haiku 5.5 起的所有 Claude preset：`low\|medium\|high\|xhigh\|max`。Haiku 4.5 用較舊的 `thinking.budget_tokens`。 |
| Gemini direct | `extra_body.google.thinking_config.thinking_level` | `LOW\|MEDIUM\|HIGH` (Pro) 或 `MINIMAL\|LOW\|MEDIUM\|HIGH` (Flash / Flash-Lite)。 |

Anthropic-via-OpenRouter (`claude-*-or`) preset 出廠已帶有 `extra_body.cache_control: {type: ephemeral}`；你在 `controller.extra_body` 行內寫的東西會深層合併疊在上面，可以關掉或替換它。

原生 Anthropic provider 預設請求五分鐘的提示快取。設定 `extra_body.prompt_cache_ttl: 1h`，或在直連 Anthropic 的 preset 上選擇 `cache=1h`（例如 `claude-opus-5.6@cache=1h`），即可改為請求一小時的快取。一小時快取的寫入計費比五分鐘的高，所以適合經常閒置超過五分鐘後才繼續的生物，不適合連續呼叫的生物。

各個 Claude 模型接受的設定不同，原生 provider 會依模型調整請求：

- Opus 4.7、Sonnet 5、Haiku 5.5 及之後的版本，以及 Fable 和 Mythos，不會收到 `temperature`、`top_p`、`top_k`。
- 模型不接受的 `thinking.type` 會改以 `adaptive` 送出。Opus 5.5、Opus 5.6、Sonnet 5.6、Fable 和 Mythos 無法關閉 thinking（`disabled`、`between_tools`）；沒有設定 `output_config.effort` 時，effort 會改為 `low`。Preset 本身會設定它，所以請同時選擇 `@reasoning=low`。

無論使用哪個 provider，只要模型或內容過濾器拒絕請求，或整個輸出上限都用在 thinking 上，該輪就會以 `UnusableResponseError` 結束。使用 Claude 時，輸出始終不符合透過 `extra_body` 設定的 schema 也是如此。這類回應裡的原生工具呼叫一律不會執行，請求也不會重送。被拒絕的請求再送一次通常還是會被拒絕，請編輯訊息或改用其他模型。除了原生 Anthropic provider，在拒絕之前已收到的文字會保留在對話中。使用文字 `tool_format` 時，在那之前已完整輸出的呼叫已經開始執行。

只有文件中列明的值才算拒絕：`finish_reason: content_filter`、`refusal` 訊息或內容部分、Responses 的 `incomplete` 狀態且原因為 `content_filter`，以及 OpenAI、Azure OpenAI 或 OpenRouter 的政策類錯誤碼。`finish_reason` 未知的回答會照常使用。

### Input

Dict 欄位：`{type, module?, class?, options?, ...型別專屬 key}`。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`、`cli_nonblocking`、`tui`、`none`、`custom`、`package`。音訊/ASR 輸入是 custom/package 模組。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/input.py`) 或 `package` (例如 `pkg.mod`) 用。 |
| `class` | str |（無）| 要 instantiate 的類別。YAML key 是 `class`；loader 會存到 dataclass 屬性 `class_name`。 |
| `options` | dict | `{}` | 模組專屬選項。 |
| `prompt` | str | `"> "` | CLI prompt (只對 plain `cli` input 有效；Rich CLI 跟 TUI 會忽略)。 |
| `exit_commands` | list[str] | `[]` | 觸發離開的字串。 |

### Output

支援一個預設輸出，加上選用的 `named_outputs` 做側通道 (例如 Discord webhook)。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`、`custom`、`package`。 |
| `module` | str |（無）| `custom`/`package` 輸出模組用。 |
| `class` | str |（無）| 要 instantiate 的類別。YAML key 是 `class`；loader 會存到 dataclass 屬性 `class_name`。 |
| `options` | dict | `{}` | 模組專屬選項。 |
| `controller_direct` | bool | — | 沒有作用。舊設定中寫 `false` 仍可載入，會記錄一則警告；文字送到預設輸出。 |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | Named 側輸出。每個 item 結構跟預設相同。 |

### 工具

工具條目的 list。每條可以是 dict 或簡寫字串 (同名的內建工具)。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 工具名 (必填)。如果 `type: trigger`，必須與 trigger 的 `setup_tool_name` 相符。 |
| `type` | str | `"builtin"` | `builtin`、`trigger`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/tools/my_tool.py`) 或 `package` 用。 |
| `class` | str |（無）| `custom`/`package` 要 instantiate 的類別。YAML key 是 `class`；存到 dataclass 屬性 `class_name`。 |
| `doc` | str |（無）| 覆寫 skill 文件檔。 |
| `options` | dict | `{}` | 工具專屬選項。`bash`、`python` 的 `background_after`（預設 60 秒，0 = 關閉）是沒給 `timeout` 的指令轉到背景的時間。 |

工具類型：

- `builtin`：依 `name` 對內建工具目錄做解析。
- `trigger`：把一個通用 trigger 類別暴露成 LLM 可呼叫的 setup 工具。`name` 必須與 trigger 的 `setup_tool_name` 相符。出廠 setup 工具：`add_timer` (TimerTrigger)、`watch_channel` (ChannelTrigger)、`add_schedule` (SchedulerTrigger)。
- `custom` / `package`：從 `module` + `class` 載入類別。

簡寫：

```yaml
tools:
  - bash
  - read
  - write
```

### 子代理

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 子代理識別字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom`/`package` 用。 |
| `config` | str |（無）| 模組裡具名的 config 物件 (例如 `MY_AGENT_CONFIG`)。YAML key 是 `config`；存到 dataclass 屬性 `config_name`。 |
| `description` | str |（無）| 父代理 prompt 裡用到的描述。 |
| `tools` | list[str] | preset 的值，否則 `[]` | 子代理被允許使用的工具。對內建子代理寫 `[]` 表示沒有工具。 |
| `can_modify` | bool | preset 的值，否則 `false` | 在父代理的清單中標明這個子代理會改檔案。它不限制任何東西，限制靠 `tools`。 |
| `interactive` | bool | `false` | 沒有作用。舊設定中寫 `true` 仍可載入，會記錄一則警告，子代理以一般子代理執行。 |
| `output_to`、`output_module` | str | — | 沒有作用。設定了它們的舊設定仍可載入，會記錄一則警告；結果交給父生物。 |
| `return_as_context` | bool | `false` | 沒有作用。舊設定中寫 `true` 仍可載入，會記錄一則警告；結果總是交給父生物。 |
| 其他內聯欄位 | 各異 | 各異 | `system_prompt`、`model`、`timeout`、`max_turns`、`plugins`、`notify_controller_on_background_complete` 等 `SubAgentConfig` 欄位，直接寫在條目上。 |
| `options` | dict | `{}` | 內聯欄位的另一個位置。條目上直接寫的欄位優先。 |

簡寫：裸字串會被視為內建子代理名稱：

```yaml
subagents:
  - explore
  - critic
```

對內建名稱，以及帶 `module` 與 `config` 的條目，寫出的每個欄位會取代 preset 或模組裡的同一欄位，其餘保持不變。`system_prompt` 或 `prompt_file` 取代整段角色文字，`extra_prompt` 或 `extra_prompt_file` 加在它後面；`tools`、`plugins` 這類清單會取代整個清單。留空的欄位不改變任何東西；`model:` 留空表示使用父代理的模型。

沒有意義的欄位會在生物載入時的警告、`kt doctor <creature>` 和 `ValidationReport.warnings` 裡寫明，包括未知的名稱，以及沒有任何地方讀取的 `temperature`、`stateless: false`、`modifying_tools` 與 `context_mode`。

純 YAML 內聯設定：使用不帶 `module`/`config` 的 `type: custom`；條目中未知欄位會保留在 `SubAgentConfig.extra`。條目有自己的 prompt、module 或 tools 卻沒有 `type: custom` 時，嚴格模式會拋出 `ConfigError`：

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

檢查型 preset `explore`、`critic` 與 `fork` 只使用 `read`、`glob`、`grep` 與 `tree`，預算為 `turn_budget: [12, 0]`、`tool_call_budget: [40, 0]`（只提醒，沒有硬性限制），沒有 `max_turns` 或 `timeout`，也不自動壓縮。服務型 preset（`summarize`、`memory_read`、`memory_write`）使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 與 `tool_call_budget: [75, 100]`。見[子代理指南](../guides/sub-agents.md)。

子代理選項欄位還包括執行期與共享預算控制：

- `default_plugins: ["auto-compact"]`：展開為 `compact.auto`；當子代理的 `compact:` 需要自動觸發時使用。
- `plugins: [{name: budget, options: {...}}]`：統一執行期預算外掛。選項包括 `turn_budget: [soft, hard]`、`tool_call_budget: [soft, hard]`，以及可選的 `walltime_budget: [soft, hard]`（秒）。
- `budget_inherit: true`（預設）：如果父級存在共享舊式 iteration budget，子代理會複用它。
- `budget_allocation: N`：子代理得到一份新的獨立舊式 `N` turn 預算。
- `budget_inherit: false` 且無 allocation：子代理不使用父級共享舊式預算。

### 觸發器

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str |（無）| `timer`、`context`、`channel`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom`/`package` 用。 |
| `class` | str |（無）| 要 instantiate 的類別。YAML key 是 `class`；存到 dataclass 屬性 `class_name`。 |
| `prompt` | str |（無）| 觸發器觸發時注入的預設 prompt。 |
| `options` | dict | `{}` | 觸發器專屬選項。 |

各型別常見選項：

- `timer`：`interval` (秒)、`immediate` (bool，預設 `false`)。
- `context`：`debounce_ms` (int，預設 `100`)，做 debounce 的 context-update 觸發器。
- `channel`：`channel` (名稱)、`filter_sender` (選用)。

如果要用時鐘對齊的 scheduler，請在 `tools` 條目裡用 `type: trigger, name: add_schedule` 把 `SchedulerTrigger` 暴露成 LLM 可呼叫的 setup 工具 (見 [工具](#工具))，不要寫在 `triggers:` list 裡。

### 壓縮

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `enabled` | bool | `true` | 開啟自動壓縮；關閉後仍可手動執行 `/compact`。 |
| `max_tokens` | int | profile 預設 | 目標 token 上限。 |
| `threshold` | float | `0.8` | 達到 `max_tokens` 多少比例時啟動壓縮。 |
| `target` | float | `0.5` | 壓縮後的目標比例；預算允許時近期回合仍原樣保留。 |
| `keep_recent_turns` | int | `8` | 原樣保留的回合數。 |
| `compact_model` | str | 控制器的 model | 摘要用的 LLM 覆寫。 |

### 輸出接線

框架層級路由條目的 list。每回合結束時，框架會組一個 `creature_output` `TriggerEvent`，直接推進每個目標生物的事件佇列，完全繞過頻道。討論見 [生態瓶指南：輸出接線](../guides/terrariums.md#輸出接線) 與 [patterns.md：pattern 1b](../concepts/patterns.md)；這一節是 config 參考。

條目欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `to` | str |（無）| 目標生物名稱，或魔術字串 `"root"`。 |
| `with_content` | bool | `true` | 設 `false` 時，事件 `content` 為空 (只是 metadata ping)。 |
| `prompt` | str \| null | `null` | 接收端 prompt override 的模板。沒設時依 `with_content` 用預設模板。 |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` 用 `str.format_map`；`jinja` 用 `prompt.template` 渲染 (支援條件式 / filter)。 |

模板變數 (兩種格式都有)：`source`、`target`、`content`、`turn_index`、`source_event_type`、`with_content`。

來源的回合被外掛停止或被中斷時，不論用哪個模板，結果後面都會接一行說明，例如 `[Note: the sender did not finish this turn. It was interrupted.]`。正常結束的回合沒有這行。

簡寫：裸字串等同於 `{to: <str>, with_content: true}`：

```yaml
output_wiring:
  - runner                                   # 簡寫
  - { to: root, with_content: false }        # lifecycle ping
  - to: analyzer
    prompt: "[From coder] {content}"         # simple (預設)
  - to: critic
    prompt: "{{ source | upper }}: {{ content }}"
    prompt_format: jinja
```

注意：

- 只有生物跑在生態瓶裡時才有意義。獨立生物設了 `output_wiring` 也不會發出任何東西 (resolver 是生態瓶 runtime 掛上去的；獨立代理拿到的是 no-op resolver，只會 log 一次)。
- 未知 / 停掉的目標會被 log 然後跳過；不會往源頭生物的 turn finalisation 丟例外。
- 源頭的 `_finalize_processing` 會立刻跑完：事件會立刻排進每個目標的佇列，不會因為某個接收者慢就把源頭卡住。

### 終止

任何非零門檻都會生效。輸出含有關鍵字時，關鍵字比對會停下代理。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `max_turns` | int | `0` | |
| `max_tokens` | int | `0` | |
| `max_duration` | float | `0` | 秒，不含等待人回答的時間。 |
| `idle_timeout` | float | `0` | 無事件秒數。 |
| `keywords` | list[str] | `[]` | 區分大小寫的 substring 比對。 |

### 生物 config 裡的 MCP server

每隻代理自己的 MCP server。代理啟動時連線。在 `~/.kohakuterrarium/mcp_servers.yaml` 有一份全域目錄 (由 `kt config mcp` 管理) 用的是同一套 schema；代理在各自 config 裡宣告要用哪些。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| Server 識別字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是現代 HTTP MCP 首選；`http`/`sse` 是舊式 SSE alias。 |
| `command` | str |（無）| stdio 執行檔。 |
| `args` | list[str] | `[]` | stdio 參數。 |
| `env` | dict[str,str] | `{}` | stdio 環境變數。 |
| `url` | str |（無）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |

### 外掛

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 外掛識別字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/plugins/my.py`) 或 `package` 用。 |
| `class` 或 `class_name` | str |（無）| 要 instantiate 的類別。 |
| `description` | str |（無）| 自由格式 metadata。 |
| `options` | dict | `{}` | 外掛專屬選項。 |

簡寫：裸字串會被當成套件解析的外掛名。

### 歷史搜尋

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api
    model: "@best"            # preset 別名或 HuggingFace 路徑
```

Provider 選項：

- `model2vec` (預設，不用 torch)。
- `sentence-transformer` (torch，品質較高)。

寫在 `memory:` 底下的 `embedding` 是這個區塊的舊位置，讀法相同；同一個設定檔兩處都寫時以 `history:` 為準；無論寫在哪一處，生物自己的設定都優先於它繼承的設定。

Preset 別名：`@tiny`、`@base`、`@retrieval`、`@best`、`@multilingual`、`@multilingual-best`、`@science`、`@nomic`、`@gemma`。

### 繼承規則

`base_config` 走前面路徑解析規則。合併用一套規則套在所有欄位上：

- **純量**：子層覆寫。
- **Dict** (`controller`、`input`、`output`、`history`、`compact`…)：淺層合併；子層 key 在頂層覆寫父層。
- **以 identity 為 key 的 list** (`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`)：依 `name` 聯集。撞名時**子層勝出**並原地取代 base 條目 (保留 base 順序)。沒 `name` 的項目會串接。
- **其他 list**：子層取代父層。
- **Prompt 檔**：`system_prompt_file` 沿繼承鏈串接；行內 `system_prompt` 最後附上。

兩個可以退出預設行為的指令：

| 指令 | 效果 |
|-----------|--------|
| `no_inherit: [field, …]` | 列出的欄位拋棄繼承值。對純量、dict、identity list、prompt 鏈都適用。 |
| `prompt_mode: concat \| replace` | `concat` (預設) 保留繼承 prompt 檔鏈 + 行內；`replace` 清空繼承 prompt，等同 `no_inherit: [system_prompt, system_prompt_file]`。 |

**範例。**

覆寫某個繼承來的工具但不取代整份清單：

```yaml
base_config: "@kt-biome/creatures/swe"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

清空重來：完全拋棄繼承的工具。

```yaml
base_config: "@kt-biome/creatures/general"
no_inherit: [tools]
tools:
  - { name: read, type: builtin }
```

為特殊人格完全取代 prompt：

```yaml
base_config: "@kt-biome/creatures/general"
prompt_mode: replace
system_prompt_file: prompts/niche.md
```

### 檔案慣例

```
creatures/<name>/
  config.yaml           # 必要
  prompts/system.md     # 有參照就要存在
  tools/                # 自訂工具模組 (慣例)
  memory/               # context 檔 (慣例)
  subagents/            # 自訂子代理 config (慣例)
```

這些子資料夾名稱只是慣例。Loader 透過 `ModuleLoader` 依每個 `module:` 路徑相對於代理資料夾解析，並不會自動掃 `tools/` 或 `subagents/`，所以每個自訂模組都必須在 `config.yaml` 裡宣告。

### 生成上限

```yaml
spawn:
  first: 16            # 從 0 起的整數，或 unlimited
  ratio: 0.5           # 0 到 1
  limit: 4             # 從 0 起的整數，或 unlimited
```

第 n 代的生物底下可以有 `floor(first * ratio^(n-1))` 隻活著的生物，孩子的孩子也算。
特權生物生成的是第 1 代。到 0 時該生物沒有 `group_add_node`。

- `first`、`ratio`：這隻生物底下整條線的規則。只看一條線最上面那隻，也就是不由其他
  生物生成的那隻。沒寫的就用整個 KT 的值。
- `limit`：只給這隻生物的數字，取代規則。特權生物沒有上限，會忽略它。

整個 KT 的值在設定裡 (網頁的「生物執行」、`kt ui` 的 Spawned creatures)，也可以用
[`kt config spawn`](cli.md#kt-config-spawn) 改，存在 `~/.kohakuterrarium/spawn.json`：

```json
{ "first": 16, "ratio": 0.5 }
```

被生成的生物，自己的設定只看 `limit`，而且只能降低規則給它的數字。見
[特權節點](../concepts/multi-agent/privileged-node.md#團隊可以長多大)。

---

## 節點程序 (`node.json`)

伺服器（`kt web`、`kt serve`、`kt app`）可以在自己的程序裡執行生物，也可以另開一個程序。
在設定（生物執行 → 生物在哪裡執行）、用 [`kt config node`](cli.md#kt-config-node)
或在 `~/.kohakuterrarium/node.json` 裡選擇：

```json
{ "process": "separate" }
```

- `same`（預設）：一個程序做所有事。
- `separate`：生物卡住自己的程序時頁面仍然有反應；那個程序結束時，KT 會重新啟動它並開啟
  它的工作階段。每個帳號一個程序，各約 115 MB。

伺服器在啟動時讀取；環境變數 `KT_NODE_PROCESS` 優先於檔案。Android 上一切都在同一個程序裡。
`kt run` 不使用它。程序結束時會發生什麼，見
[Serving](../guides/serving.md#讓生物在自己的程序裡執行)。

---

## 生態瓶設定 (`terrarium.yaml`)

由 `kohakuterrarium.terrarium.config.load_terrarium_config` 載入。

```yaml
terrarium:
  name: str
  max_creatures: int     # 預設 0：不限
  root:                  # 選用：指定圖中面向使用者的特權節點
    base_config: str     # 或任何 AgentConfig 欄位直接行內寫
    ...
  creatures:
    - name: str
      base_config: str   # 舊別名：`config:`
      privileged: bool   # 預設 false
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # 預設 false
      output_log_size: int     # 預設 100
      ...                      # 任何 AgentConfig 覆寫
  channels:
    <name>:
      description: str
    # 或簡寫，字串就是 description：
    # <name>: "description"
```

> 所有圖頻道都是廣播：每個監聽者都收到每一次 send。舊的 `type:`
> 欄位在引擎層被忽略，新 config 應該省略。

> **recipe 不攜帶任何 Drive 欄位。** 一個 `terrarium.yaml` recipe 只是
> 圖建構的黏合——生物、頻道、接線。它從不設定 Drive 執行期、選擇
> 註冊項或播種 Drive 記錄。Drive 執行期設定是一個顯式的 `Terrarium(...)`
> 建構函式參數（被托管的產品從
> [`drive-settings.yaml`](#drive-設定-drive-settingsyaml) 解析它）。因此
> 把同一個 recipe 套用到兩個引擎上可能產生不同的 Drive 能力。所有既有
> recipe 在零 Drive 感知下仍逐位元組有效。

生態瓶欄位摘要：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 生態瓶名稱。 |
| `max_creatures` | int | `0` | 圖裡最多有多少隻生物，超過就拒絕生成。`0`：不限。 |
| `root` | object | `null` | 選用的 inline agent 設定，被提升為圖中面向使用者的特權節點，帶標準的 `report_to_root` 接線。 |
| `creatures` | list | `[]` | 跑在生態瓶裡的生物。 |
| `channels` | dict | `{}` | 共享頻道宣告。 |

生物條目欄位 (也接受任何 AgentConfig 欄位直接行內寫，例如 `system_prompt_file`、`controller`、`output_wiring` 等等)：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 生物名稱。 |
| `base_config` (或 `config`) | str |（無）| Config 路徑 (代理 config)。 |
| `privileged` | bool | `false` | 讓這個成員成為[特權節點](../concepts/multi-agent/privileged-node.md)。沒有它，成員只能管理自己生成的生物。 |
| `channels.listen` | list[str] | `[]` | 生物消費的頻道。 |
| `channels.can_send` | list[str] | `[]` | 生物能發佈的頻道。特權生物能發佈到每一條頻道。 |
| `output_log` | bool | `false` | 每隻生物抓 stdout。 |
| `output_log_size` | int | `100` | 每隻生物 log buffer 最大行數。 |
| `output_wiring` | list | `[]` | 框架層級把這隻生物回合結束的輸出自動送給其他生物。條目形狀見 [輸出接線](#輸出接線)。 |

頻道條目欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `description` | str | `""` | 會寫在頻道拓樸 prompt 裡。 |

所有圖頻道都是廣播：每個監聽者都收到每一次 send。
舊的 `type:` 欄位仍會被解析，但引擎層直接忽略；新設定請省略它。

自動建立的頻道：

- 每隻生物一條以它名字命名的頻道（DM 用，透過 `send_channel`）。
- 設了 `root:` 時多一條 `report_to_root` 頻道，並把圖中其他每隻生物
  接線為可送往該頻道、只讓 root 監聽。

Root（面向使用者的特權節點）：

- 特權：在整張圖上使用[群組工具](../concepts/glossary.md#group-tools--群組工具)。
- 自動 listen 每一條生物頻道、收 `report_to_root`。
- 能在每一條頻道上發送，不需要 `can_send`。
- 繼承 / 合併規則跟生物相同。

---

## Drive 設定 (`drive-settings.yaml`)

[Drive 執行期](../concepts/multi-agent/drive.md)由顯式的 `Terrarium(...)`
建構函式參數（`drive_config` / `drive_registrations` / `drive_store`）
設定。低層引擎從不讀任何檔案。對於被托管的介面（web、TUI、`kt`、桌面），
**Studio** 擁有一個設定檔並把它解析成那些顯式參數：

- 規範路徑：`config_dir() / "drive-settings.yaml"`，通常是
  `~/.kohakuterrarium/drive-settings.yaml`（尊重 `KT_CONFIG_DIR`）。它
  **不是** launcher 的 `app-settings.json`。
- 由 `kohakuterrarium.studio.identity.drive_settings.settings` 載入 / 校驗。
- 只存可序列化的選擇和選項——絕不存活的 Python 物件，也絕不存 Drive
  記錄（那些活在 Drive 倉庫 / session sidecar 裡）。
- **缺失** 的檔案解析為執行期 **停用** 的預設。**格式錯誤** 的檔案丟一個
  型別化校驗錯誤，最後一個有效檔案保持不動——一個壞設定絕不會悄悄啟用
  程式碼。

完整 schema（所有欄位都可選；省略的欄位用下面顯示的文件預設值）：

```yaml
schema_version: 1
runtime:
  enabled: false                  # 預設關閉；在變 true 之前什麼都不跑
  max_active_per_creature: 8
  max_pending_per_graph: 100
  max_consecutive_drive_turns: 3
  dispatcher_concurrency: 4
  spec_max_bytes: 16384
  presentation_max_bytes: 8192
  metadata_max_bytes: 4096
  evidence_max_bytes: 16384
  retry:
    max_attempts: 5
    initial_backoff_s: 2.0
    max_backoff_s: 300.0          # 必須 >= initial_backoff_s
    jitter: 0.1                   # 在 [0, 1] 內
  retention:
    terminal_days: 90
    acknowledged_delivery_days: 30
    superseded_delivery_days: 7
    dead_letter_days: 90
    progress_max_count: 500
    progress_max_age_days: 90
registrations:
  generic:                        # 一個註冊項以它的穩定 name 為鍵
    enabled: true
    options: {}
  goal:
    enabled: false                # 已安裝 != 已啟用（見下）
    options: {}
```

### `runtime` 欄位

`runtime` 複用和 `DriveRuntimeConfig` 建構函式參數相同的校驗——荒謬的值在
載入時失敗，而不是在一個 Drive 已經活躍之後。

| 欄位 | 型別 | 預設 | 含義 |
|---|---|---|---|
| `enabled` | bool | `false` | 主開關。`false` = 引擎不擁有 Drive manager、tools、prompt 或分發器。 |
| `max_active_per_creature` | int ≥ 1 | `8` | 每個受指派者並行活躍 Drive 的上限。 |
| `max_pending_per_graph` | int ≥ 1 | `100` | 每個圖待投遞的背壓上限。 |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | 連續這麼多個 Drive 回合後，分發讓出一個位置給排隊的 user / 頻道 / trigger 工作。 |
| `dispatcher_concurrency` | int ≥ 1 | `4` | 並行投遞認領的最大數。 |
| `spec_max_bytes` / `presentation_max_bytes` / `metadata_max_bytes` / `evidence_max_bytes` | int ≥ 1 | `16384` / `8192` / `4096` / `16384` | 各載荷欄位獨立的位元組限制。 |
| `retry.max_attempts` | int ≥ 1 | `5` | 死信之前的投遞嘗試次數。 |
| `retry.initial_backoff_s` / `retry.max_backoff_s` | number ≥ 0 | `2.0` / `300.0` | 指數退避邊界（`max` ≥ `initial`）。 |
| `retry.jitter` | number 0–1 | `0.1` | 退避抖動比例。 |
| `retention.terminal_days` | int ≥ 0 | `90` | 一個終態 Drive 在可被退休之前保留的天數。 |
| `retention.acknowledged_delivery_days` | int ≥ 0 | `30` | 已確認投遞的保留。 |
| `retention.superseded_delivery_days` | int ≥ 0 | `7` | 被作廢投遞的保留。 |
| `retention.dead_letter_days` | int ≥ 0 | `90` | 死信的保留。 |
| `retention.progress_max_count` | int ≥ 1 | `500` | 每個 Drive 保留的最大進度記錄數。 |
| `retention.progress_max_age_days` | int ≥ 0 | `90` | 保留進度記錄的最大年齡。 |

### `registrations`：已安裝不等於已啟用

`registrations` 下每個鍵是一個註冊項的穩定 **name**，值為
`{ enabled: bool, options: {...} }`。一個註冊項必須被 **安裝**（由某個套件的
[`drive_registrations:`](#套件-manifest-kohakuyaml) manifest 槽位宣告，或
直接傳給 `Terrarium`）*並且* 在這裡啟用，它的 `kind` 才能被建立、校驗、
投影或排程。僅安裝絕不啟用任何東西。啟用執行期卻沒有已啟用的註冊項會被
拒絕。只有已啟用的註冊項才被 import，也只有它們貢獻 prompt 散文。

### 儲存不是套用

持久化設定和把它們套用到一個執行中的引擎是 **兩個分離的操作**，所以 UI
絕不能把「已為下次啟動儲存」冒充成「現在正在執行」：

- **儲存** 校驗並原子寫入檔案（`save_settings`）。它由一個內容雜湊
  `revision` 做樂觀並行保護；一次陳舊的寫會丟衝突錯誤，呼叫者必須重新
  抓取。
- **套用**（`apply_runtime`）是分離的，回傳其一：

  | 結果 | 何時 |
  |---|---|
  | `applied_live` | 在一個已啟用、tuning 未變的執行期上的一次註冊項集變更——被載入、校驗並原子替換。 |
  | `restart_required` | 打開或關閉執行期，或改變執行期 tuning——v1 保守邊界。檔案成為期望的下次啟動設定；執行中的引擎不變。 |
  | `rejected` | 設定解析失敗（例如一個將無法 import 的已啟用註冊項）。 |

套用結果同時報告 **期望的** 設定 revision 和 **執行中的** 執行期 revision，
好讓各介面誠實地展示期望與執行的對比。停用一個已持久化的註冊項絕不刪除
它的 Drive 記錄；那些變為不可投遞且可檢視，直到一個相容的註冊項被復原
（見 [概念 / Drive：當註冊項被停用](../concepts/multi-agent/drive.md)）。

### 節點定向的設定（Laboratory）

設定作用範圍是 **按執行節點 / config home** 的，不是按 recipe，也不是按
生物。在一個 Laboratory 部署裡每個 worker 在它自己的 `KT_CONFIG_DIR`
下有自己的 `drive-settings.yaml`，一次設定操作攜帶一個目標節點，好讓它
路由到將執行這些 Drive 的機器；host 也是其中之一。可用性是節點特定的，因為套件安裝是節點特定的。在 L4 多使用者模式裡
operator 策略預設共享；每個按使用者的引擎收到它的一份全新不可變解析，而它的
Drive 記錄保持按使用者隔離。

---

## LLM profile (`~/.kohakuterrarium/llm_profiles.yaml`)

```yaml
version: 3
default_model: <preset name>

# 選用：依 subagent 最終名稱精確匹配的預設模型 selector。
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6-sol

# 選用：group_add_node 的子 creature 預設模型。
# 鍵是正規化後的 @pkg/...；default 是全域 child 預設。
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex  # transport 實作
    base_url: str
    api_key_env: str

presets:
  <preset-name>:
    provider: <backend-name>   # backends 參照或內建
    model: str                 # model id
    max_context: int           # 預設 256000
    max_output: int            # 預設 65536
    temperature: float         # 選用
    reasoning_effort: str      # none | minimal | low | medium | high | xhigh
    service_tier: str          # priority | flex
    extra_body: dict
    variation_groups:          # 選用，見 Variation selector
      <group>:
        <option>:
          <dotted.path>: value
```

標準的 `backend_type` 值是：

- `openai`：OpenAI-compatible `/chat/completions` endpoint。
- `anthropic`：透過官方 `anthropic` Python package 存取 Anthropic-compatible Messages API endpoint (Claude、MiniMax 的 `/anthropic/v1/messages`，以及相容 proxy)。此 package 須為 1.x 版本。1.x 不再接受 `temperature`、`top_p`、`top_k` 參數，因此 provider 會把它們放進 `extra_body` 送出；對會拒絕這些參數的 Claude 模型 (Opus 4.7 及之後、Sonnet 5 及之後、Fable、Mythos) 則完全不送。
- `codex`：ChatGPT 訂閱 Codex OAuth。

舊值 `codex-oauth` 為了向後相容仍會被接受，讀取時會正規化為 `codex`。

`backend_type: openai` 的後端可用 `api_dialect` 指定閘道實際接受的請求格式。模型預設中的同名欄位優先於後端；兩者皆省略時，沿用原有的 URL 偵測。`generic` 明確停用廠商專屬處理；`gemini` 省略工作階段快取鍵、還原工具呼叫的思考簽章，並將工具傳回的圖片移到使用者訊息；`anthropic` 加上提示快取標記；`opencode-go` 使用 Go 工作階段路由。這些選項不會更換客戶端或憑證。同一閘道服務多種模型時，可只在 Gemini 預設中設定 `api_dialect: gemini`，其他預設繼續繼承後端設定。

兩個選填的標記說明外掛可以怎麼在生物旁邊使用模型（[外掛 hook](plugin-hooks.md)）：preset 上的 `background: true` 讓它成為該供應商做這類工作的小模型，`background: false` 則排除它。backend 上的 `parallel: false` 表示它的伺服器不該同時收到另一個請求；沒寫時，本機或私人網路上的伺服器視為如此。

內建 provider 名稱 (`codex`、`openai`、`openrouter`、`anthropic`、`gemini`、`mimo`、`kimi-code`、`glm-coding`) 不能刪除；它們的 base URL 與 `api_key_env` 由內建預設值寫死。每隻代理仍然可以用 `controller.base_url` / `controller.api_key_env` 覆寫。

`subagent_models` 讓使用者不用修改上游生物套件，就能設定各 subagent 的預設模型。鍵會與最終的 `SubAgentConfig.name` 精確匹配。命中的使用者設定會覆蓋未設定的模型，以及 `parent`、`inherit`、`default`、`subagent-default`、`subagent_default`。直接寫在該 subagent 設定上的具體 selector 仍然優先；沒有命中時繼承父 LLM。此映射在建立 subagent 時讀取，因此修改只影響之後建立的 job。Conversation 與 Inspector Trace 會記錄每個新 job 實際綁定的模型，優先顯示正規化 profile selector，缺少時 fallback 到 raw model id。

`child_models` 為 `group_add_node` 提供同類的使用者預設模型。它不影響 `kt run`、Studio、recipe 與直接 Python API。本次呼叫的 `llm` 參數優先。具名 `@pkg/...` 設定會覆蓋具體模型，但表內 `default` 不會；它只用於未寫模型或 `parent`、`inherit`、`default`。結果回傳 `requested_llm`、`llm`、`llm_source`、`matched_key`、`llm_fallback_from` 與 `fallback_reason`。查表時按正規化的 `@pkg/...`，從目前生物到 `base_config` 祖先，由近到遠使用第一個命中的鍵。鍵不匹配 `config.name`、spawn 的 `name` 或本機路徑。表內 `default` 是全域 child 預設，與設定哨兵 `default` 不是同一個意思。表中的 selector 不可用時，回退到呼叫者模型，再回退到 `default_model`。工具回傳 `llm`、`llm_source` 與 `llm_fallback_from`。檔案在 spawn 時讀取，修改只影響之後的 spawn。

### 為單一生物覆寫模型設定

在**呼叫端**的 `config.yaml` 頂層設定任一對照表：

```yaml
subagent_models:
  explore: fast
child_models:
  default: fast
  "@kt-biome/creatures/swe": strong
```

鍵與模型選擇器都必須是非空字串。`base_config` 依鍵合併；區域項目只覆寫 `llm_profiles.yaml` 中的同名鍵。執行時建立的子生物不會繼承呼叫端的對照表來決定自己後續呼叫的模型。

- `subagents[].model` 指定的具體模型優先。否則即使寫了 `inherit`，也會先依 Subagent 名稱查表，未命中才繼承父模型。`subagent_models.default` 不是通用預設值。
- 建立時明確傳入的 `llm` 優先。合併後由近到遠比對套件參照，因此全域精確參照優先於區域祖先參照。子生物自身的具體模型優先於 `child_models.default`。

### 新增自訂 LLM backend provider

多數 provider 只需要一個 backend entry 加上一個 preset：

```yaml
backends:
  minimax-anthropic:
    backend_type: anthropic
    base_url: https://api.minimax.io/anthropic
    api_key_env: MINIMAX_API_KEY

presets:
  minimax-anthropic:
    minimax-m2.7:
      model: MiniMax-M2.7
      max_context: 200000
      max_output: 2048
```

provider 暴露 OpenAI-compatible `/chat/completions` API 時使用 `backend_type: openai`；暴露 Anthropic-compatible `/v1/messages` API 時使用 `backend_type: anthropic`。API key 會先從 `~/.kohakuterrarium/api_keys.yaml` (`kt login <provider-name>` / `kt config key set <provider-name>`) 讀取，再 fallback 到 `api_key_env`。
Anthropic backend preset 可以透過 `extra_body` 傳遞 SDK request field；provider beta header 可設在 preset 的 `extra_body.extra_headers`。

若要在程式碼裡加入新的 transport 實作，請在 `src/kohakuterrarium/llm/` 下建立 `BaseLLMProvider` 子類，用 KohakuTerrarium 內部 OpenAI-shaped message dict 實作 `_stream_chat()` 與 `_complete_chat()`，把 backend type 加進 `validate_backend_type()`，並擴充 `bootstrap/llm.py` 讓解析後的 `LLMProfile.backend_type` 能實例化它。provider 專屬的 request/response 轉換應停留在這個邊界，不要為了單一 provider 改 controller 或 conversation storage。

所有附帶的 preset 請看 [builtins.md：LLM presets](builtins.md#llm-presets)；每個 preset 的 group 與 option 目錄見 [builtins.md：Variation groups](builtins.md#variation-groups)；在 controller config 裡怎麼選特定 variation 見 [Variation selector](#variation-selector)。

---

## MCP server 目錄 (`~/.kohakuterrarium/mcp_servers.yaml`)

全域 MCP registry，用來替代每隻代理的 `mcp_servers:`。

```yaml
- name: sqlite
  transport: stdio
  command: mcp-server-sqlite
  args: ["/path/to/db"]
  env: {}
- name: web_api
  transport: streamable_http
  url: https://mcp.example.com/mcp
  env: { API_KEY: ${MCP_API_KEY} }
```

欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 唯一識別字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是現代 HTTP MCP 首選；`http`/`sse` 是舊式 SSE alias。 |
| `command` | str |（無）| stdio 執行檔。 |
| `args` | list[str] | `[]` | stdio 參數。 |
| `env` | dict[str,str] | `{}` | stdio 環境變數。 |
| `url` | str |（無）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |

---

## 套件 manifest (`kohaku.yaml`)

```yaml
name: my-package
version: "1.0.0"
description: "..."
creatures:
  - name: researcher
terrariums:
  - name: research_team
tools:
  - name: my_tool
    module: my_package.tools
    class: MyTool
plugins:
  - name: my_plugin
    module: my_package.plugins
    class: MyPlugin
drive_registrations:
  - name: goal
    kind: goal
    module: my_package.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
llm_presets:
  - name: my_preset
python_dependencies:
  - requests>=2.28.0
```

| 欄位 | 型別 | 說明 |
|---|---|---|
| `name` | str | 套件名稱；會裝在 `~/.kohakuterrarium/packages/<name>/`。 |
| `version` | str | Semver。 |
| `description` | str | 自由格式。 |
| `creatures` | list | `[{name}]`：`creatures/<name>/` 下的生物 config。 |
| `terrariums` | list | `[{name}]`：`terrariums/<name>/` 下的生態瓶 config。 |
| `tools` | list | `[{name, module, class}]`：提供的工具類別。 |
| `plugins` | list | `[{name, module, class}]`：提供的外掛。 |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`：確定性的 [Drive](../concepts/multi-agent/drive.md) kind/策略註冊項。在這裡被發現但 **在 [`drive-settings.yaml`](#drive-設定-drive-settingsyaml) 裡啟用之前是惰性的**；目錄掃描列出它們而不 import 模組。 |
| `llm_presets` | list | `[{name}]`：提供的 LLM preset (實際值在套件裡)。 |
| `python_dependencies` | list[str] | Pip requirement 字串。 |

安裝模式：

- `kt install <git_url>`：clone。
- `kt install <path>`：複製。
- `kt install <path> -e`：寫一個指到來源的 `<name>.link`。

---

## API key 儲存 (`~/.kohakuterrarium/api_keys.yaml`)

由 `kt login` 與 `kt config key set` 管理。格式：

```yaml
openai: sk-...
openrouter: sk-or-...
anthropic: sk-ant-...
```

解析順序：儲存的檔案 → 環境變數 (`api_key_env`) → 空。

在 Linux 與 macOS 上，存放密鑰的檔案（`api_keys.yaml`、`codex-auth.json`、`mcp_servers.yaml`、`config.toml` 與 `auth.db`）只有擁有者能讀寫（權限 `0600`）；既有檔案若權限更寬，KT 下次讀取時會收緊。在 Windows 上，它們沿用使用者資料夾的存取規則。

Codex CLI 的登入（`~/.codex/auth.json`，或 `CODEX_HOME` 下）只有在你選用後才會使用，KT 不會另存一份。它的 refresh token 只能用一次，所以 KT 會把更新後的登入寫回該檔案：其他內容與權限都不變；如果 CLI 先更新了，就直接用 CLI 的。檔案無法寫入時，KT 不會更新登入，並會說明原因。Grok CLI 與 OpenCode 的登入只會讀取。

---

## 延伸閱讀

- 概念：[邊界](../concepts/boundaries.md)、[組合一個 agent](../concepts/foundations/composing-an-agent.md)、[多代理概覽](../concepts/multi-agent/README.md)。
- 指南：[設定](../guides/configuration.md)、[撰寫生物](../guides/creatures.md)、[生態瓶](../guides/terrariums.md)。
- 參考：[CLI](cli.md)、[內建模組](builtins.md)、[Python API](python.md)。

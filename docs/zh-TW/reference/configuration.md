---
title: 設定檔參考
summary: 生物、生態瓶、LLM profile、MCP server、壓縮、外掛、輸出接線的每一個欄位。
tags:
  - reference
  - config
---

# 設定檔參考

生物、生態瓶、LLM profile、MCP server、套件 manifest 的所有欄位。檔案格式：YAML (建議)、JSON、TOML；生態瓶的配方只用 YAML。

生物的 config 與配方載入時，`${VAR}` 與 `${VAR:default}` 會換成環境變數的值。在 Studio 填的值（見[只有你有的東西](../guides/raising-creatures.md#只有你有的東西)）優先，它以 `variable:<名稱>` 存在 `api_keys.yaml`。沒有設定也沒有預設值的變數變成空字串。MCP server 的 `command`、`args`、`env`、`url` 與 `headers` 也是如此；在 `mcp_servers.yaml` 裡，沒有設定也沒有預設值的變數是錯誤，那個 server 不會連線。`llm_profiles.yaml` 只有 `base_url`、`api_keys.yaml` 只有金鑰會這樣處理。其他設定檔的文字照原樣讀取。

生物跟生態瓶怎麼搭的心智模型請看 [適用範圍](../concepts/boundaries.md)。實際操作的例子請看 [設定檔](../guides/configuration.md) 與 [做一隻生物](../guides/creatures.md)。

## 路徑解析

`base_config` 的解析順序：

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>` (遇到 `<pkg>.link` 會跟著走，給 editable 安裝用)。
2. `creatures/<name>` → 從 agent 資料夾往上找，用第一個含有它的資料夾，最多往上十層。
3. 其他情況相對於 agent 資料夾。

`system_prompt_file`、`module` 這類其他路徑相對於 agent 資料夾；那裡沒有這個檔案時，相對於 base config 的資料夾。`prompt_context_files` 的檔案只在 agent 資料夾裡找。

---

## 生物設定 (`config.yaml`)

由 `kohakuterrarium.core.config.load.load_agent_config` 載入。檔案查找順序：`config.yaml` → `config.yml` → `config.json` → `config.toml`。

### 頂層欄位

| 欄位 | 型別 | 預設 | 必要 | 說明 |
|---|---|---|---|---|
| `name` | str | 資料夾的名稱 | 否 | 生物名稱。生態瓶的成員必須有名稱。 |
| `description` | str | `""` | 否 | 顯示在生物的清單裡。 |
| `version` | str | `"1.0"` | 否 | 資訊用。 |
| `look` | str | 隨機 | 否 | 生物一開始的[形象](../guides/settings.md#生物的圖片)：`aquamarine`、`black-jade`、`celestite`、`coral`、`fluorite`、`iolite`、`jade`、`kohaku`、`kt`、`lapis`、`moss-agate`、`obsidian`、`onyx`、`opal`、`rubellite`、`sapphire`、`shell`、`sunstone`、`taaffeite`，或你自己做的圖的 id（`own-…`）。在對話裡換過的優先。 |
| `base_config` | str | `null` | 否 | 從哪一隻生物改起（`@package/path`、`creatures/<name>`，或相對路徑）。 |
| `controller` | dict | `{}` | 否 | LLM/控制器區塊。見 [控制器](#controller-區塊)。 |
| `system_prompt` | str | `"You are a helpful assistant."` | 否 | 行內系統提示詞。 |
| `system_prompt_file` | str | `null` | 否 | Markdown prompt 檔路徑，相對於 agent 資料夾。會沿繼承鏈串接。 |
| `prompt_context_files` | dict[str,str] | `{}` | 否 | Jinja 變數 → 檔案路徑；提示詞渲染時讀進來插入。 |
| `tool_doc_mode` | str | `"standard"` | 否 | `brief` (只有名稱與描述，首次使用前需 `info`)、`standard` (再加完整參數 schema) 或 `full` (行內使用層文件)。單一工具可用 `tools:` 項目的 `doc_mode` 覆寫。對它的 sub-agent 同樣有效；沒有 `info` 的 sub-agent 以 `standard` 代替 `brief`。 |
| `background_jobs` | bool | `true` | 否 | `false` 時所有工具與 sub-agent 呼叫都在前景執行：工具 schema 不再提供 `run_in_background`，傳入也會被忽略，提示詞也不再提及背景工作。由使用者移到背景的呼叫（從介面操作，或在呼叫執行期間送出訊息）不受影響。 |
| `mcp_tool_listing` | str | `"compact"` | 否 | MCP 啟動提示詞清單：`compact`（有界伺服器名稱 + instructions 第一個非空行摘要 + 探索指引；細節用 `mcp_list`）或 `full`（舊版完整列出 server / 工具 / 參數）。與 `tool_doc_mode` 獨立。 |
| `include_tools_in_prompt` | bool | `true` | 否 | 是否納入自動生成的工具清單。 |
| `include_hints_in_prompt` | bool | `true` | 否 | 是否納入框架提示 (工具呼叫語法、`info` / `read_job` / `jobs` / `wait` 指令範例)。 |
| `max_messages` | int | `0` | 否 | 對話上限。`0` = 無上限。 |
| `ephemeral` | bool | `false` | 否 | 每一輪後清空對話 (group-chat 模式)。 |
| `session_key` | str | `null` | 否 | 用 `Agent.build` 建立、寫了同一個 key 的生物共用對話狀態（memory 筆記、頻道）。`null`：生物用自己的；`kt run`、網頁與應用程式裡的生物一律用自己的。 |
| `input` | dict | `{}` | 否 | 輸入模組設定。見 [輸入](#input)。 |
| `output` | dict | `{}` | 否 | 輸出模組設定。見 [輸出](#output)。 |
| `tools` | list | `[]` | 否 | 工具條目。見 [工具](#工具)。 |
| `subagents` | list | `[]` | 否 | 明確的 sub-agent 條目；名為 `fork` 的條目會覆寫隱含的 preset。見 [sub-agent](#sub-agent)。 |
| `fork_enabled` | bool | `true` | 否 | 預設註冊內建的 context `fork`。`false` 會停用它並拒絕 `/btw`；不影響複製對話的 `/fork` 指令。 |
| `project_subagents` | bool | `true` | 否 | 使用生物工作的[專案裡的 sub-agent](../guides/sub-agents.md#專案的-sub-agent)（`.kt/subagents/*.md`）。 |
| `triggers` | list | `[]` | 否 | 觸發器條目。見 [觸發器](#觸發器)。 |
| `compact` | dict | `null` | 否 | 壓縮設定。見 [壓縮](#壓縮)。 |
| `startup_trigger` | dict \| str | `null` | 否 | 啟動時觸發一次的觸發器。`{prompt: "..."}`，或只寫文字。 |
| `termination` | dict | `null` | 否 | 終止條件。見 [終止](#終止)。 |
| `pwd_guard` | str | `"warn"` | 否 | 工作資料夾之外的檔案存取：`warn` (放行；第一次用到某個路徑時，結果會註明)、`block` (一律拒絕) 或 `off` (不檢查)。工作資料夾只是預設位置，不是沙盒；需要真正的能力限制請用 `sandbox` 外掛。 |
| `works_at` | str | `""` | 否 | 工具[在另一個地方工作](../guides/work-elsewhere.md)：`user@host:/folder`、SSH 設定檔裡的名稱、`container:NAME:/folder`，或存過的地點。生物本身留在這裡。在團隊裡每個成員各有自己的。 |
| `package_tools_here` | bool | `false` | 否 | 搭配 `works_at`：也使用套件裡沒有說明在哪裡工作的工具；它們在 KT 所在的電腦上執行。 |
| `tool_format` | str \| dict | `"native"` | 否 | `bracket`、`xml`、`native`，或自己定義的格式。用 `native` 時，供應商要支援工具呼叫。 |
| `mcp_servers` | list | `[]` | 否 | 這隻生物的 MCP 伺服器。見[下面](#生物-config-裡的-mcp-server)。 |
| `plugins` | list | `[]` | 否 | 外掛。見 [外掛](#外掛)。 |
| `default_plugins` | list[str] | `[]` | 否 | 內建外掛的名稱，或 `auto-compact`；用於這隻生物與它所有的 sub-agent。 |
| `no_inherit` | list[str] | `[]` | 否 | 改成**取代**而非合併的 key。例如 `[tools, subagents]`。 |
| `prompt_mode` | str | `"concat"` | 否 | 對繼承來的提示詞用 `concat` 或 `replace`。見 [繼承規則](#繼承規則)。 |
| `memory` | bool \| dict | `true` | 否 | `false` 不帶 [`memory`](builtins.md) 工具；`{enabled: false}` 意思相同。`folder` 決定誰共用保留的筆記：`project`（預設，同一個專案資料夾的所有對話）、`creature`（這隻生物的所有對話），或一個資料夾的路徑（相對於生物的資料夾）。`path` 是 [`memory_read` 與 `memory_write`](builtins.md) 所用檔案的資料夾，相對於生物的資料夾（預設 `memory`）。 |
| `history` | dict | `{}` | 否 | 對話歷史的搜尋：`history.embedding` 的各個 key。見 [歷史搜尋](#歷史搜尋)。 |
| `spawn` | dict | `{}` | 否 | 生物底下可以活著多少生物：`first`、`ratio`、`limit`。見 [生成上限](#生成上限)。 |
| `attention` | dict | `{}` | 否 | 頻道名稱對應到這隻生物什麼時候讀那裡的訊息，和其他生物不同時才寫。見 [頻道訊息什麼時候讀](#頻道訊息什麼時候讀)。 |
| `output_wiring` | list | `[]` | 否 | 每隻生物的輪次輸出自動 route。見 [輸出接線](#輸出接線)。 |
| `skills` | list[str] | `[]` | 否 | 要打開的套件 skill。套件的 skill 沒列在這裡就是停用；`"*"` 打開找到的所有套件 skill。 |
| `skill_index_budget_bytes` | int | `4096` | 否 | 系統提示詞裡 skill 索引的位元組上限。 |
| `framework_hint_overrides` | dict[str,str] | `{}` | 否 | 取代系統提示詞中內建段落的文字；空字串會拿掉那一段。Key 有 `framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`framework_hints` 是它的另一個名稱，這個欄位是空的時候才讀。 |
| `disable_provider_tools` | list[str] | `[]` | 否 | 不要生物自動得到的工具：目前後端的供應商原生工具與 MCP meta-tool。 |
| `max_iterations` | int \| null | `null` | 否 | 父控制器與繼承它的 sub-agent 共用的次數預算。 |
| `subagent_models`、`child_models` | dict[str,str] | `{}` | 否 | sub-agent 與它開出來的生物用的模型。見 [為單一生物覆寫模型設定](#為單一生物覆寫模型設定)。 |

### Controller 區塊

為了向後相容，下列欄位也可以放在頂層。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `llm` | str | `""` | `~/.kohakuterrarium/llm_profiles.yaml` 裡的 profile 參照 (例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`)。可帶上行內的 variation selector，例如 `anthropic/claude-opus-5.6@reasoning=xhigh`。`llm_profile` 是它的另一個名稱。 |
| `model` | str | `""` | 沒有寫 `llm` 時用的模型 ID。也可以寫 `name@group=option`。 |
| `provider` | str | `""` | 當 `model` 同一個 id 綁到多個後端時 (例如 `openai` vs `openrouter`) 用來消除歧義。 |
| `variation_selections` | dict[str,str] | `{}` | 每一組各選哪個選項：`{group_name: option_name}`。見 [Variation selector](#variation-selector)。 |
| `variation` | str | `""` | 只選一個選項時的簡短寫法，KT 會自己找出它屬於哪一組。 |
| `auth_mode` | str | `""` | 用於沒有任何 preset 描述的 inline `model`：`codex-oauth` 用 ChatGPT 訂閱登入，`anthropic` 用原生 Anthropic client，留空則用 OpenAI 相容的 client。 |
| `api_key_env` | str | `""` | 裝 key 的環境變數，用於沒有任何 preset 描述的 inline `model`。Profile 用自己的。 |
| `key_name` | str | `""` | 供應商有[好幾把金鑰](../guides/models-and-keys.md#一家供應商用好幾把金鑰)時，優先使用的那把的名稱。 |
| `base_url` | str | `""` | Endpoint URL，用於沒有任何 preset 描述的 inline `model`。Profile 用自己的。 |
| `temperature` | float | 模型的值 | Sampling temperature。寫在這裡的值一定算數，`0` 也是。 |
| `outage` | bool \| dict | 供應商的 | [服務沒有回應時](#服務沒有回應時)怎麼做：`enabled`、`tries`、`first_wait`，或只寫 `false`。 |
| `retry_policy` | dict | 模型的值 | 失敗的請求怎麼[重試](#openai-相容的重試)：`max_retries`、`base_delay`、`max_delay`、`jitter`、`retry_classes`。 |
| `max_tokens` | int \| null | `null` | 對映到解析後 profile 的 `max_output` (每次回應的輸出上限)，不是 `max_context` (整體 window)。`codex` 後端[只有在你自己設定時才會收到](#codex-後端的輸出上限)。 |
| `reasoning_effort` | str | 模型的值 | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`。等於選擇模型的同名選項（`@reasoning=`），因此對每個有推理檔位的模型都有效。模型沒有的檔位會改用最接近的較低檔位；沒有更低的，就用它最低的。 |
| `service_tier` | str | 模型的值 | `priority`、`flex`。會送給 Codex、Anthropic 與 OpenAI endpoint。 |
| `extra_body` | dict | `{}` | 深層合併到解析後 preset 的 `extra_body` 上 (後者可能已經帶有 variation patch)。 |
| `tool_doc_mode`、`background_jobs`、`mcp_tool_listing`、`include_tools_in_prompt`、`include_hints_in_prompt`、`max_messages`、`ephemeral`、`tool_format`、`pwd_guard` | | | 對映頂層同名欄位。 |

標準的模型識別字是 `provider/name[@group=option,...]`。執行期儲存並顯示這個完整識別字（用於 `/model`、對話資訊事件與介面），所以 `/model openai/gpt-6.2-sol@reasoning=high` 來回之後仍相同。

每一輪解析順序 (見 `llm/profiles/resolve.py:resolve_controller_llm`)：

1. CLI 選項 `--llm` 勝過 YAML 裡的 `controller.llm`。
2. 否則用 `controller.llm` (preset 名稱 + 可選的 `@group=option` selector)。
3. 否則用 `controller.model`：依 model id 對內建與使用者 preset registry 做比對。`controller.provider` 用來消除跨後端的碰撞；`name@group=option` 形式的 selector 也會被拆出來。
4. 如果 `llm` 跟 `model` 都沒設，fallback 到 `llm_profiles.yaml` 的 `default_model`。
5. `temperature`、`reasoning_effort`、`service_tier`、`max_tokens` (remap 到 `max_output`) 與 `extra_body` 由較特定的一方決定：先是使用者替這隻生物或這段對話選的選項 (`--llm`、`/model`、模型選單)，再來是控制器區塊寫的值，再來是 config 自己的 selector 或已儲存的預設模型帶來的值，最後是模型自己的預設。控制器區塊的值如果只是某個沒人設定的變數的預設值（例如 `reasoning_effort: "${REASONING:medium}"`），就只在你什麼都沒選時才算數：排在 selector 和預設模型帶來的選項、以及你在設定裡替該模型調過的值之後；模型沒有那個強度時，也不會因此想得比它原本的預設還少。選模型時沒選某個值，就照 config 的；生物執行中切換模型時，只有 `temperature` 與 `reasoning_effort` 如此，其他值留給原本的模型。`extra_body` 是深層合併，其他都是取代。

### Variation selector

一個模型可以有幾組選項（**variation groups**）：兩層 dict `{group_name: {option_name: patch}}`，讓單一 preset 服務多組旋鈕 (reasoning effort、speed、thinking level) 而不用重複建立條目。選擇可以寫在 preset 參照字串裡，或透過控制器上明確的 dict 欄位。

簡寫形式 (`--llm`、`controller.llm`、或 `controller.model` 都能用)：

```text
anthropic/claude-opus-5.6@reasoning=xhigh                 # 單一 group = option
codex/gpt-6.2-sol@reasoning=xhigh,speed=fast      # 多 group，用逗號分隔
anthropic/claude-opus-5.6@xhigh                           # 只寫 option；自動解析到
                                                # 唯一符合的 group
                                                # (有歧義會失敗)
```

明確形式 (在 config 組裝 selector 時建議用這個)：

```yaml
controller:
  llm: anthropic/claude-opus-5.6
  variation_selections:
    reasoning: xhigh
  # 或者，單一 option 簡寫：
  variation: xhigh
```

規則：

- 只寫 option 的簡寫 (`@xhigh`) 如果有多個 group 都吻合該 option，會被拒絕，請用 `@group=option` 消除歧義。
- 沒有這一組或這個選項時會出錯。
- Variation patch 只能寫入下列 root：`temperature`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`extra_body`、`retry_policy`。其他都會被拒絕。
- 兩組不能改同一個欄位，否則會出錯，例如兩個選項都設定 `extra_body.reasoning.effort`。

`context=<size>` 對所有 preset 都能用，不需要 group。它設定 `max_context`，也就是 KT 壓縮歷史所依據的預算；它不會送給供應商。大小可以是整數 token 數，或 `<n>k` / `<n>m` (不分大小寫，`k` = 1,000，`m` = 1,000,000，結果為整數時可以帶小數：`1.5m`)。它可以和其他 group 組合：

```text
codex/gpt-6.2-sol@reasoning=high,context=500k
codex/gpt-6.2-sol@context=500000                # 同一個預算
```

標準識別字用最短形式寫大小 (`context=500k`、`context=1m`)，所以儲存的 selector 會解析回同一個數字。每個 option 都只設定 `max_context` 的 `context` group (舊的 `200k` / `1m` 寫法，有些套件仍在使用) 按這個數字選擇處理：它不再作為 group 列出，`context_window` 預設取最大的 option，名字不是大小的 option (`long`) 仍解析到它的數字。option 還修改其他欄位的 `context` group 保留它的命名 option；其他值當成大小解析。Preset 帶有一個僅供參考的 `context_window` (KT 已知的模型視窗大小)。它不限制任何值：UI 用它在 `max_context` 比較大時給出提示。

每個模型有哪些組和選項，見[內建功能參考](builtins.md#variation-groups)。

### Provider 專屬 `extra_body` 說明

`extra_body` 會被深層合併進 JSON request body，下面說明的框架設定除外。控制器區塊裡的 `reasoning_effort` 對下面任何 preset 都有效；寫在 `extra_body` 時，每個供應商讀取的路徑不同：

| 供應商 | 標準路徑 | 說明 |
|---|---|---|
| Codex (ChatGPT-OAuth) | 頂層 `reasoning_effort`、`service_tier` | 強度：`low\|medium\|high\|xhigh\|max`。Fast 模式：在 `codex/gpt-6.2-sol` 上用 `speed=fast` variation，它會對映到 `service_tier: priority`。直接寫 `service_tier: fast` 會被 OpenAI API 拒絕。 |
| OpenAI direct | `extra_body.reasoning.effort` | 完整級距 `none\|low\|medium\|high\|xhigh\|max`。 |
| OpenRouter | `extra_body.reasoning.effort` | 每個模型有自己的級距，取自 `none\|minimal\|low\|medium\|high\|xhigh\|max`；在模型選擇器裡建立的 preset 提供 OpenRouter 為該模型列出的級別。 |
| Anthropic direct | `extra_body.output_config.effort` | Compat endpoint 會直接丟掉、也不告訴你頂層 `reasoning_effort` / `service_tier`。Opus 4.7、Sonnet 5、Haiku 5.5 起的所有 Claude preset：`low\|medium\|high\|xhigh\|max`。Haiku 4.5 用較舊的 `thinking.budget_tokens`。 |
| Gemini direct | `extra_body.extra_body.google.thinking_config.thinking_level` | `MINIMAL` 到 `XHIGH`；每個模型有自己的級距。 |
| DeepSeek、Qwen、MiniMax | `extra_body.reasoning_effort` | 每個模型有自己的級距。 |

Anthropic-via-OpenRouter preset 出廠已帶有 `extra_body.cache_control: {type: ephemeral}`；你在 `controller.extra_body` 行內寫的東西會深層合併疊在上面，可以關掉或替換它。

相容 Anthropic 的 endpoint 還會自動在 system 訊息與最後三則非工具的對話訊息加上提示快取標記，除非設定 `extra_body.disable_prompt_caching: true`。

原生 Anthropic provider 預設請求五分鐘的提示快取。設定 `extra_body.prompt_cache_ttl: 1h`，或在直連 Anthropic 的 preset 上選擇 `cache=1h`（例如 `claude-opus-5.6@cache=1h`），就可以改為請求一小時的快取。一小時快取的寫入計費比五分鐘的高，所以適合經常閒置超過五分鐘後才繼續的生物，不適合連續呼叫的生物。

各個 Claude 模型接受的設定不同，原生供應商會依模型調整請求：

- Opus 4.7、Sonnet 5、Haiku 5.5 及之後的版本，以及 Fable 和 Mythos，不會收到 `temperature`、`top_p`、`top_k`。
- 模型不接受的 `thinking.type` 會改以 `adaptive` 送出。Opus 5.5、Opus 5.6、Sonnet 5.6、Fable 和 Mythos 無法關閉 thinking（`disabled`、`between_tools`）；沒有設定 `output_config.effort` 時，effort 會改為 `low`。Preset 本身會設定它，所以請同時選擇 `@reasoning=low`。

無論使用哪個供應商，只要模型或內容過濾器拒絕請求，該輪就會以 `UnusableResponseError` 結束。使用 Claude 時，輸出始終不符合透過 `extra_body` 設定的 schema 也是如此。這類回應裡的原生工具呼叫一律不會執行，請求也不會重送。被拒絕的請求再送一次通常還是會被拒絕，請編輯訊息或改用其他模型。除了原生 Anthropic provider，在拒絕之前已收到的文字會保留在對話中。使用文字 `tool_format` 時，在那之前已完整輸出的呼叫已經開始執行。

回答本身出狀況時，該輪照常繼續：KT 把發生的事告訴模型並再問一次，sub-agent 的模型也一樣。

- 整個輸出上限都用在 thinking 上，任何供應商都可能如此。連續第二次出現這種壞掉的回答，該輪就以 `CutThoughtError` 結束。
- Responses API 模型的輸出上限把一個工具呼叫截斷了。連續第二次發生，該輪就以 `CutCallError` 結束。對話檔與日誌會寫明是哪個工具、參數有多長，以及參數的開頭與結尾。
- 回答裡沒有任何呼叫，結尾卻是呼叫的標記（例如 `</tool_call>`），原因是服務沒有把它認成呼叫。連續第二次發生，該輪就照一般回答那樣結束。寫在程式碼區塊或句子裡的標記不算。

只有文件中列明的值才算拒絕：`finish_reason: content_filter`（Gemini 會附上過濾器的名稱：`content_filter: SAFETY`）、`refusal` 訊息或內容部分、Responses 狀態 `incomplete` 且原因為 `content_filter`，以及 OpenAI、Azure OpenAI 或 OpenRouter 的政策類錯誤碼。`finish_reason` 未知的回答會照常使用。

送出對話歷史時，讀不到的本機圖片與對話產物圖片會換成一句說明，Responses 的 HTTP 與 WebSocket 請求也一樣。這只適用於模型已經回答過的圖片；還沒回答的圖片讀不到時會報錯。存下的對話保留原本的參照。

Responses 傳輸（`codex` 用 HTTP 或 WebSocket，`openai` 設了 `websocket_mode: true`）接受框架設定 `extra_body.responses_reasoning_replay`。只有在目標接受純文字的 `reasoning_text` 輸入時才設為 `true`，包括以別名提供的相容模型。它在轉換完整歷史時送回存下的 `reasoning_content`，重新連線或恢復對話之後也一樣。`false` 停用純文字送回。不寫或 `null` 時，只對名稱以 `deepseek-` 或 `deepseek/` 開頭（不分大小寫）的模型送回。其他型別的值會被拒絕。

一次回答可以有幾則訊息，先是進度，再是結果。它們顯示為同一段文字裡的不同段落。送回 ChatGPT 訂閱、OpenAI 與 Azure OpenAI 時，每則各自成為一則訊息，並帶著自己的 `phase`（`commentary` 或 `final_answer`）；其他 endpoint 收到的文字不帶它。

這三者也會交出加密的推理（`reasoning.encrypted_content`）。KT 把它和回答一起儲存，並放回原來的位置送回，所以重新啟動之後、換了連線或在 fork 裡重新送出整段對話時，內容和服務端原本持有的對話相同。如果服務端讀不了它（例如它是用另一個帳號產生的），就會收到不帶推理的對話。供應商自己執行的工具（例如網頁搜尋）的輸出不會再送回。

這項設定不會打開模型的思考、不會補回缺少的推理，也不會把推理摘要或加密狀態變成純文字。它在送出請求前移除，不影響 Chat Completions 的推理處理，包括退回 HTTP 時。把它設在目標 preset 上；換到不接受純文字推理的目標時用 `false`。程式中的 `with_model()` 會保留 `extra_body`，所以新模型的能力不同時要更新這項設定。

從 GPT-6.2 起，OpenAI 不快取 Responses 請求頂層的 `instructions`。對這些模型，KT 把系統提示詞當作輸入的第一則 `developer` 訊息送出，它在那裡和其餘內容一樣會被快取。使用 ChatGPT 訂閱（沒有 API key 的 `codex`）時，它仍在 `instructions` 裡。

重新啟動、換到另一個 process、匯入檔案或 fork 之後繼續的對話，從開頭起送出和之前相同的位元組，並使用同一個 `prompt_cache_key`；生物加入或離開圖時也保留自己的 key。快取還在不在由供應商決定：過一段時間就會失效，它的另一台電腦上也可能沒有。

### `codex` 後端的輸出上限

有自己的位址與金鑰的 `codex` 後端，只有在有人設定上限時才會收到它（`max_output_tokens`）：生物設定裡的 `max_tokens`、模型選項裡的 `max_output`，或你自己寫的模型裡的 `max_output`。寫在模型裡的 16384、65536 與內建模型的數值不算，因為那是 KT 自己填的；要送出這些數值，請寫在生物設定裡。`extra_body` 裡的 `max_output_tokens` 優先於以上所有寫法。服務拒絕這個上限時，KT 會拿掉它再送，並寫進日誌。ChatGPT 登入不接受上限：生物啟動時，KT 會說明你設的上限沒有作用。

替自己寫的模型加一個選項，就能只對一次執行設定上限：`kt run --llm my-gateway/gpt@output=short`：

```yaml
# llm_profiles.yaml
presets:
  my-gateway:                  # codex 類型的供應商
    gpt:
      model: gpt-6.3-astra
      variation_groups:
        output:
          short: {max_output: 8000}
```

### Responses WebSocket 傳輸

`openai` 與 `codex` 供應商用 `extra_body.websocket_mode: true` 打開 Responses WebSocket 傳輸。連線資源與存活檢查用 `extra_body.websocket_connection_options` 設定，值是字典或 `null`：

```yaml
controller:
  extra_body:
    websocket_mode: true
    websocket_connection_options:
      max_size: null
      max_queue: 16
      open_timeout: 120
      ping_timeout: 120
```

這些設定在建立供應商時驗證，並複製給每條連線。它們對那個供應商實例固定不變，包括重新載入憑證與程式中 `with_model()` 的複本；單次呼叫的 `extra_body` 不會改變它們。兩個框架 key 都會從送出的 HTTP 與 WebSocket 請求內容移除，退回 HTTP 時也一樣。自訂位址的 `codex` 類型伺服器如果沒有 WebSocket，或接了連線卻從不回應，那段對話之後就改用 HTTP。從這種伺服器加入的模型，如果內建的同名模型有 `websocket_mode: true`，也會帶上它。無效的值或未知的選項會使建立失敗。

| 選項 | 預設 | 接受的值與行為 |
|---|---|---|
| `max_size` | `null` | 正整數位元組或 `null`。限制每則收到的訊息；`null` 取消 SDK 的接收大小上限。這不是送出請求或對話大小的上限。 |
| `max_queue` | SDK 預設：`16` | 正整數 frame 或 `null`。接收佇列的高水位；`null` 停用佇列流量控制。 |
| `write_limit` | SDK 預設：`32768` | 正整數位元組。寫入緩衝的高水位；它產生背壓，不限制請求大小。 |
| `open_timeout` | 供應商逾時 | 正的有限秒數或 `null`。打開連線的期限；`null` 停用。 |
| `ping_interval` | SDK 預設：`20` | 正的有限秒數或 `null`。keepalive ping 的間隔；`null` 停用 keepalive。 |
| `ping_timeout` | 供應商逾時 | 正的有限秒數或 `null`。等待 pong 的時間；`null` 取消期限但仍送 ping。 |
| `close_timeout` | SDK 預設：`10` | 正的有限秒數或 `null`。關閉握手的期限；`null` 停用。 |
| `compression` | `"deflate"` | `"deflate"` 或 `null`；`null` 停用逐訊息壓縮。 |

另外三個框架 key 決定請求大小與傳輸的選擇。它們在建立時驗證，並從送出的內容移除：

| Key | 預設 | 行為 |
|---|---|---|
| `request_max_bytes` | `15728640`（15 MiB）；Anthropic `28000000` | 壓縮內嵌圖片，直到請求在這個位元組數以內（超過 512,000 位元組或 2000 px 的圖片一律重新編碼）。`0` 或 `null` 停用事先壓縮。適用於 Codex 與 OpenAI 的 HTTP 與 WebSocket，以及 Anthropic。 |
| `websocket_max_message_bytes` | `null` | 透過連線送出的 `response.create` 事件的最大大小；更大的一輪改走 HTTP。伺服器以代碼 1009（訊息太大）關閉時，會自動降到被拒絕的大小。 |
| `websocket_fallback_after` | `3` | 連續幾輪 WebSocket 放棄而改用 HTTP 之後，這個對話就留在 HTTP。完成一輪 WebSocket 會歸零；`0` 表示一直重試連線。 |

因位元組大小被拒絕的請求（任何 HTTP 413，包括 proxy 回的 HTML 頁面；「payload too large」、「request_too_large」、「message too big」）會先把學到的上限降到被拒絕大小的 3/4，把圖片壓縮到它以下再重試；只要請求還在變小，最多三次。學到的上限之後適用於這個供應商、它的 sub-agent 與它的其他模型的每個請求，即使 `request_max_bytes: 0`。

之後仍被拒絕，或因內容被拒絕（無效、不支援或過多的圖片，超過長度的欄位）的請求，會在有任何輸出之前移除被拒絕的內容再重試：先是最新一則帶圖片的訊息裡的圖片，再來是所有圖片，最後是最新一輪工具。移除處放入一則附有供應商錯誤的註記，存下的對話也做同樣的修改，所以之後的輪次不會再送出它。經過這一切仍因大小被拒絕時，退到 context 壓縮。

OpenAI 與 Codex 的供應商逾時預設是 **300 秒**，或傳給 provider Python 建構式的 `timeout`。在這裡設定 `open_timeout` 或 `ping_timeout` 只覆寫對應的連線期限。這些是連線與心跳的設定，不是完成生成的期限：有回應的 WebSocket 可以繼續生成更久；上游的生成期限仍然適用。

布林值、非有限的數字、零或負的限制，以及 `proxy` 或 `additional_headers` 這類無關的連線參數都會被拒絕。

伺服器會在 60 分鐘後結束連線，所以遇到超過 50 分鐘的連線時，下一次請求會建立新連線並送出完整歷史。

恢復機制隨 WebSocket 模式打開。供應商把非空的文字交給呼叫端（通常是控制器）之前，傳輸失敗或 `websocket_connection_limit_reached` 允許在新連線上以完整歷史最多重送一次結果不明的請求。`response.created` 這類內部 metadata、推理與暫存的 client 函式呼叫不會結束這個時段；失敗嘗試的狀態會丟棄。工具預設允許重送請求，包括圖片生成與不認識的伺服器工具類型。原本的生成可能已經開始，所以這一次有限的重試可能使遠端重複生成；它不保證恰好執行一次。

文字一交出，重試時段就結束，即使它還沒出現在介面上：控制器可能已依它執行指令或分派工具。取消與伺服器的最終錯誤會停止恢復。帶 `background: true` 的已送出請求，或明確宣告 `request_replay: forbid` 的伺服器執行工具，在結果不明的失敗後不會自動重送；不必等工具開始事件到達，這項保護就有效。明確的協定、政策、訊息大小與應用專用的 WebSocket 關閉代碼也是最終的；重試不會繞過這些限制。在回應事件之前以 `previous_response_not_found` 明確拒絕增量時，允許立刻以完整歷史恢復。連線到期也立刻恢復；暫時的傳輸錯誤使用重試規則的退避與抖動。即使不允許重送，到期的連線也會關閉。

重複執行伺服器端的工具可能造成無法接受的副作用時，工具整合必須宣告 `request_replay: forbid`。這是允許或不允許重新送出模型請求，不是宣稱工具具有冪等性，也不是重試本機工具或整個使用者輪次。client 函式呼叫會暫存到回應成功，所以它們的宣告不會阻止交出文字之前的重送。直接使用 `ResponsesWSSession.stream_turn()` 的程式收到原始事件：任何交出的事件都會結束它的重送時段。

實作可以把類別屬性 `BaseTool.request_replay` 設為 `"allow"` 或 `"forbid"`。設定檔可以往兩個方向覆寫這個預設：

```yaml
tools:
  - name: my_provider_tool
    type: custom
    module: ./tools/my_provider_tool.py
    class: MyProviderTool
    options:
      request_replay: forbid
```

在程式中建立時用 `MyTool(config=ToolConfig(request_replay="forbid"))`，`ToolConfig` 來自 `kohakuterrarium.modules.tool.base`。自訂與套件工具的設定接受同一個保留選項，不會轉給工具的建構式。Studio 裡沒有這個欄位的控制項。

原始的 `extra_body.tools` 條目也可以帶 `request_replay: allow | forbid`。只有最後選定的工具清單決定 WebSocket 的恢復。框架會從送出的 HTTP 與 WebSocket 工具規格移除這個欄位；無效的宣告會被拒絕。選定的規則在那個請求的各次 WebSocket 嘗試中固定不變；修改適用於之後的請求。

失敗的 WebSocket 嘗試產生的圖片會丟棄，圖片結果只在成功的嘗試之後發布。只是支援 Responses 的 background API 不會打開背景模式；只有請求真的帶頂層 `background: true` 才觸發那項保護。

恢復停止的 log 包含 `stop_reason`、`blocked_tools`、`max_retries`、`submissions`、`uncertain_replays` 與交付／事件狀態，可以分辨是工具規則阻擋還是恢復預算用完。

`retry_policy.max_retries` 限制整個邏輯請求的額外送出次數，包括快取恢復與退回 HTTP；零表示停用自動重試。退回 HTTP 時停用 SDK 隱藏的重試，所以所有送出共用同一份預算。不會另外加上總生成期限。一旦嘗試過送出，用完重新連線就不再轉到 HTTP 或供應商的其他重試，即使重新連線本身在送出前就失敗。完全發生在送出之前的失敗，仍可以重試連線與退回 HTTP；連線忙碌時走 HTTP 的情形也一樣。退回之後，重試都留在 HTTP。

Studio 在生成指示裡顯示暫時的模型連線恢復或等待重試標籤，並保留背景工作數量。下一次嘗試的第一個正常回應事件到達時，它回到生成狀態；完成、失敗或取消時清除。它只屬於目前生物與分支的主控制器，連上時會還原，絕不加入聊天歷史。

### Input

Dict 欄位：`{type, module?, class?, options?, ...型別專屬 key}`。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`、`cli_nonblocking`、`tui`、`none`、`custom`、`package`。音訊/ASR 輸入是 custom/package 模組。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/input.py`) 或 `package` (例如 `pkg.mod`) 用。 |
| `class` | str |（無）| 要使用的類別。在 Python 裡，這個欄位叫 `class_name`。 |
| `name` | str |（無）| 用於沒有 `module` 的 `type: package`：已安裝套件裡這個名稱的輸入。這個名稱也可以直接寫成 `type`。 |
| `options` | dict | `{}` | 模組專屬選項。也可以直接寫在 `type` 旁邊，寫在那裡的優先。 |
| `prompt` | str | 生物的名字加上 `> ` | CLI prompt (用於 `cli` 與 `cli_nonblocking`；Rich CLI 跟 TUI 會忽略)。 |
| `exit_commands` | list[str] | `[]` | 除了 `/exit` 之外，結束輸入的整行文字，不分大小寫（`cli` 與 `cli_nonblocking`；Rich CLI 與 TUI 會忽略）。 |
| `timeout` | float | `0.1` | 每隔幾秒看一次有沒有新的一行（`cli_nonblocking`）。 |

### Output

支援一個預設輸出，加上選用的 `named_outputs` 做側通道 (例如 Discord webhook)。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`、`none`、`custom`、`package`。`none` 不印出任何東西：生物的提問在伺服器（`kt serve`、應用程式）裡會等你回答，在 `kt run` 則不等回答就繼續。 |
| `module` | str |（無）| `custom`/`package` 輸出模組用。 |
| `class` | str |（無）| 要使用的類別。在 Python 裡，這個欄位叫 `class_name`。 |
| `name` | str |（無）| 用於沒有 `module` 的 `type: package`：已安裝套件裡這個名稱的輸出。這個名稱也可以直接寫成 `type`。 |
| `options` | dict | `{}` | 模組專屬選項。也可以直接寫在 `type` 旁邊，寫在那裡的優先。 |
| `controller_direct` | bool | — | 沒有作用。舊設定中寫 `false` 仍可載入，會記錄一則警告；文字送到預設輸出。 |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | Named 側輸出。每個 item 結構跟預設相同。 |

內建輸出的選項：

- `stdout`：`prefix`（`""`）、`suffix`（`"\n"`）、`stream_suffix`（`""`）、`flush_on_stream`（`true`）。
- `stdout_prefixed`：與 `stdout` 相同，`prefix` 是 `"Assistant: "`。
- `console_tts`：`char_delay`（每個字元幾秒，`0.02`）。

### 工具

工具條目的 list。每條可以是 dict 或簡寫字串 (同名的內建工具)。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 工具名 (必填)。如果 `type: trigger`，必須與觸發器的 `setup_tool_name` 相符。 |
| `type` | str | `"builtin"` | `builtin`、`trigger`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/tools/my_tool.py`) 或 `package` 用。 |
| `class` | str |（無）| `custom`/`package` 要使用的類別。在 Python 裡，這個欄位叫 `class_name`。 |
| `doc_mode` | str | 生物的 `tool_doc_mode` | `brief`、`standard` 或 `full`，只用於這個工具。 |
| `guidance` | str | 工具自己的說明 | 提示詞在 `## Tool guidance` 裡怎麼說這個工具；空字串就不寫。 |
| `doc` | str | — | 沒有作用。舊 config 寫了它會載入並給出警告。要替工具寫自己的文件，放在生物資料夾的 `prompts/tools/<name>.md`。 |
| `options` | dict | `{}` | 工具專屬選項。對內建工具，`timeout`、`background_after`、`max_output`、`working_dir`、`env` 與 `notify_controller_on_background_complete` 這類頂層 key 會對映到 `ToolConfig`；`working_dir` 是 `bash` 與 `python` 指令執行的資料夾：相對路徑以生物的工作資料夾為準，`~` 與變數會展開，指到的不是資料夾時生物不會載入，並說明原因；`background_after`（預設 60 秒，0 = 關閉）是沒給 `timeout` 的 `bash` 或 `python` 轉到背景的時間；`timeout` 預設 60 秒，`max_output` 是生物拿到的回答最多多少位元組，0 為全部：預設 98304（約 25,000 token；每位元組 token 較多的文字，如中文或數字，會更早截斷），`bash` 與 `python` 預設 32768，給出開頭與結尾，截斷時回答裡會寫明存有全部內容的檔案；其餘的 key 留在 `config.extra`。 |

工具類型：

- `builtin`：依 `name` 對內建工具目錄做解析。
- `trigger`：讓生物可以在執行中自己裝上這種觸發器。`name` 必須與觸發器的 `setup_tool_name` 相符。出廠 setup 工具：`add_timer` (TimerTrigger)、`watch_channel` (ChannelTrigger)、`add_schedule` (SchedulerTrigger)、`add_happening` (HappeningTrigger)。
- `custom` / `package`：從 `module` + `class` 載入類別。

供應商原生工具依目前後端的 `provider_native_tools` 宣告自動加入。生物不需要在 `tools:` 列出這種工具，除非要覆寫它的選項。內建的例子是用 ChatGPT 或 Grok 訂閱的生物得到的 `image_gen`（這些 backend 提供的一般工具）。

簡寫：

```yaml
tools:
  - bash
  - read
  - write
```

### sub-agent

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| sub-agent 識別字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str |（無）| 給 `custom`/`package` 用。 用 `package` 而不寫它時，由已安裝套件的 manifest 說明 `name` 在哪裡。 |
| `config` | str |（無）| 模組裡具名的 config 物件 (例如 `MY_AGENT_CONFIG`)。YAML key 是 `config`；存到 dataclass 屬性 `config_name`。 |
| `description` | str |（無）| 父 agent 提示詞裡用到的描述。 |
| `tools` | list[str] | preset 的值，否則 `[]` | sub-agent 被允許使用的工具。對內建 sub-agent 寫 `[]` 表示沒有工具。 |
| `can_modify` | bool | preset 的值，否則 `false` | 在父 agent 的清單中標明這個 sub-agent 會改檔案。它不限制任何東西，限制靠 `tools`。 |
| `interactive` | bool | `false` | 沒有作用。舊設定中寫 `true` 仍可載入，會記錄一則警告，sub-agent 以一般 sub-agent 執行。 |
| `output_to`、`output_module` | str | — | 沒有作用。設定了它們的舊設定仍可載入，會記錄一則警告；結果交給父生物。 |
| `return_as_context` | bool | `false` | 沒有作用。舊設定中寫 `true` 仍可載入，會記錄一則警告；結果總是交給父生物。 |
| 其他行內欄位 | 各異 | 各異 | 下一張表的欄位，由載入器收進 `SubAgentConfigItem.options`。 |
| `options` | dict | `{}` | 行內欄位的另一個位置。條目上直接寫的欄位優先。 |

行內欄位。預設值是非內建條目的；內建的 sub-agent 有自己的預設值：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `system_prompt`、`prompt_file` | str | `""` | 角色文字，或寫著它的檔案。 |
| `extra_prompt`、`extra_prompt_file` | str | `""` | 加在角色文字後面的文字。 |
| `model` | str | 父 agent 的 | 模型 selector。 |
| `max_turns` | int | `0` | 最多幾輪。`0`：不限。 |
| `timeout` | float | `0` | 最多幾秒。`0`：不限。 |
| `plugins` | list | `[]` | 它的[外掛](#外掛)。 |
| `default_plugins` | list[str] | `[]` | 內建外掛的名稱，或 `auto-compact`。 |
| `compact` | dict | 無 | 它自己的壓縮，見下文。 |
| `fork_context` | bool | `false` | 從父 agent 的對話開始。 |
| `memory_path` | str | 無 | 放它的記憶檔案的資料夾。 |
| `tool_format` | str | 父 agent 的 | `bracket`、`xml` 或 `native`。 |
| `notify_controller_on_background_complete` | bool | `true` | 見下文關於背景工作完成的說明。 |
| `budget_inherit` | bool | `true` | 共用父 agent 的 `max_iterations`。 |
| `budget_allocation` | int | 無 | 改用自己的一份預算。 |

簡寫：只寫一個字串，就當成內建 sub-agent 的名稱：

```yaml
subagents:
  - explore
  - critic
```

對內建名稱，以及帶 `module` 與 `config` 的條目，寫出的每個欄位會取代 preset 或模組裡的同一欄位，其餘保持不變。`system_prompt` 或 `prompt_file` 取代整段角色文字，`extra_prompt` 或 `extra_prompt_file` 加在它後面；`tools`、`plugins` 這類清單會取代整個清單。留空的欄位不改變任何東西；`model:` 留空表示使用父 agent 的模型。模組裡的物件自己寫的相對提示詞檔，先在生物的資料夾找，再到模組旁邊與它上層的資料夾找，直到有 config 的那一層。

沒有意義的欄位會在生物載入時的警告、聊天上方的一行提示、`kt doctor <creature>` 和 `ValidationReport.warnings` 裡寫明，包括未知的名稱，以及沒有任何地方讀取的 `temperature`、`stateless: false`、`modifying_tools` 與 `context_mode`。

純 YAML 行內設定：使用不帶 `module`/`config` 的 `type: custom`；條目中未知欄位會保留在 `SubAgentConfig.extra`。條目有自己的提示詞、模組或工具卻沒有 `type: custom` 時，嚴格模式會拋出 `ConfigError`：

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

檢查型 preset `explore`、`critic` 與 `fork` 只使用 `read`、`glob`、`grep` 與 `tree`，預算為 `turn_budget: [12, 0]`、`tool_call_budget: [40, 0]`（只提醒，沒有硬性限制），沒有 `max_turns` 或 `timeout`，也不自動壓縮。`fork` 不寫條目也會註冊，除非 `fork_enabled: false`；它擷取父 agent 的有效 context，預設 `model: inherit`，使用獨立的供應商。`explore` 與 `critic` 從新的任務 context 開始。服務型 preset（`summarize`、`memory_read`、`memory_write`）使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 與 `tool_call_budget: [75, 100]`。見[sub-agent 指南](../guides/sub-agents.md)。

背景完成的通知：

```yaml
tools:
  - name: web_fetch
    type: builtin
    notify_controller_on_background_complete: false

subagents:
  - name: explore
    type: builtin
    notify_controller_on_background_complete: false
```

設為 `false` 時，背景工作照常送出活動、log 與輸出更新，但完成時不會再把新的事件推進控制器迴圈。

sub-agent 選項欄位還包括執行期與共享預算控制：

- `default_plugins: ["auto-compact"]`：展開為 `compact.auto`；當 sub-agent 的 `compact:` 需要自動觸發時使用。
- `plugins: [{name: budget, options: {...}}]`：統一執行期預算外掛。選項包括 `turn_budget: [soft, hard]`、`tool_call_budget: [soft, hard]`，可選的 `walltime_budget: [soft, hard]`（秒），以及可選的 `cost_budget: {soft, hard}`（美元）。
- `budget_inherit: true`（預設）：如果父級存在共享舊式 iteration budget，sub-agent 會複用它。
- `budget_allocation: N`：sub-agent 得到一份新的獨立舊式 `N` turn 預算。
- `budget_inherit: false` 且無 allocation：sub-agent 不使用父級共享舊式預算。

sub-agent 的 `compact:` 用[壓縮](#壓縮)的欄位，但預設值不同：`threshold` `0.75`、`target` `0.5`、`keep_recent_turns` `4`、`cooldown_seconds` `20`，`max_tokens` 是它的模型的 context 大小。沒有這個區塊就不壓縮。

### 觸發器

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `type` | str |（無）| `timer`、`schedule`、`context`、`channel`、`custom`、`package`。 |
| `name` | str |（無）| 觸發器的名稱，也是它的 id。子層 config 依它取代繼承來的觸發器。沒有 `module` 的 `type: package` 用已安裝套件裡這個名稱的觸發器。同一份清單裡的名稱不能重複。 |
| `module` | str |（無）| 給 `custom`/`package` 用。 |
| `class` | str |（無）| 要使用的類別。在 Python 裡，這個欄位叫 `class_name`。 |
| `prompt` | str |（無）| 觸發器觸發時注入的預設提示詞。 |
| `options` | dict | `{}` | 觸發器專屬選項。 |

條目可以只寫名稱：`triggers: [timer]`，已安裝的套件提供的觸發器也可以。`schedule`、`channel`、`custom` 和 `package` 只寫名稱不夠。

沒有寫 `name` 時，KT 用型別和類別組成 id：`timer_builtin`，第二個是 `timer_builtin_2`。清單裡有兩個條目的 `name` 相同時，只有最後一個會運作；`kt doctor`、對話上方的一行字和 log 都會說出來。

各型別常見選項：

- `timer`：`interval` (秒，預設 `60`)、`immediate` (bool，預設 `false`)。
- `schedule`：`daily_at`（`"HH:MM"`，24 小時制）、`hourly_at`（第幾分，`0` 到 `59`）、`every_minutes`（`1` 到 `1440`，從午夜算起）三者擇一。三種都可以加上 `days`（選填）：星期（`mon` 到 `sun`）、日期（`1` 到 `31`）和 `last` 的清單，清單裡的每一天都觸發；不寫就是每天。當月沒有的日期，算作當月最後一天。
- `happening`：使用者的裝置回報給 KT 的事件。`what`：`charging`、`unplugged`、`tag`、`arrived`、`left`，或別的程式送到 [`POST /api/happenings`](http.md#裝置事件) 的其他字。選填：`which`（貼紙或地點的名稱；不寫就是任何一個）、`between`（兩個時間，`["18:00", "06:00"]`，要加引號），以及和 `schedule` 一樣的 `days`；過了午夜的時間算前一天的。
- `context`：context 改變時觸發，會等 `debounce_ms`（int，預設 `100`）毫秒沒有新的變化才觸發。
- `channel`：`channel` (名稱)、`filter_sender` (選用)。

要讓生物自己訂時間，在 `tools` 條目裡用 `type: trigger, name: add_schedule` 給它這個工具 (見 [工具](#工具))。

### 壓縮

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `enabled` | bool | `true` | 開啟自動壓縮；關閉後仍可手動執行 `/compact`。 |
| `max_tokens` | int | 模型的 `max_context` | 視窗大小，下面的比例都以它計算。寫在這裡的數字在換模型之後仍然有效，除非新模型的視窗更小。 |
| `threshold` | float | `0.8` | 達到 `max_tokens` 多少比例時啟動壓縮。 |
| `at_most` | int | 無 | 這個 token 數小於視窗比例時，到這個數就開始壓縮；`target` 也改以它計算比例。使用者跟模型一起選的 context 長度，優先於這個數和 `max_tokens`。 |
| `target` | float | `0.5` | 壓縮後的目標比例；預算允許時近期輪次仍原樣保留。 |
| `keep_recent_turns` | int | `8` | 原樣保留的輪次數。 |
| `cooldown_seconds` | float | `30` | 兩次自動壓縮之間最短隔幾秒。沒有結果的壓縮之後，每多失敗一次就加倍，最長十分鐘。 |
| `compact_model` | str | 設定裡的 | 撰寫摘要的模型。沒有寫時用設定裡**壓縮用的模型**（`llm_profiles.yaml` 的 `compact_model:`），再沒有就用生物自己的；`inherit` 一律是生物自己的。 |
| `when_idle` | int | 設定裡的 | 從多少 token 起，在生物閒置時把對話壓縮一次：在供應商的快取快到期時，而且只在比較便宜時（[閒置時壓縮](../guides/sessions.md#閒置時壓縮)）。`0` 表示從不。沒有寫時用所有生物的設定（`llm_profiles.yaml` 的 `compact_when_idle:`），一開始是關閉的。 |

### 輸出接線

框架層級 route 條目的 list。每一輪結束時，框架會組一個 `creature_output` `TriggerEvent`，直接推進每個目標生物的事件佇列，完全繞過頻道。討論見 [生態瓶指南：輸出接線](../guides/terrariums.md#輸出接線) 與 [用法模式：pattern 1b](../concepts/patterns.md)；這一節是 config 參考。

條目欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `to` | str |（無）| 目標生物名稱，或魔術字串 `"root"`。 |
| `with_content` | bool | `true` | 設為 `false` 時不附上內容（`content` 是空的），只通知有這件事。 |
| `prompt` | str \| null | `null` | 送給對方的文字，可以用變數。沒有寫時，依 `with_content` 用預設的。 |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` 用 `str.format_map`；`jinja` 用 `prompt.template` 渲染 (支援條件式 / filter)。 |
| `allow_self_trigger` | bool | `false` | 目標是生物自己時也送達。 |

模板變數 (兩種格式都有)：`source`、`target`、`content`、`turn_index`、`source_event_type`、`with_content`。

來源的輪次失敗、被外掛停止或被中斷時，不論用哪個模板，結果後面都會接一行說明，例如 `[Note: the sender did not finish this turn. It was interrupted.]`。正常結束的輪次沒有這行，除非它一句話也沒說就結束了：那時這行會說明這一點。接成一圈的生物不會一直互相喚醒：因為自己通報過的失敗而再次失敗的生物，不會再通知別人。

一輪結束時，如果它的 sub-agent 或背景工具還在工作，就不送出任何東西；拿到它們結果的那一輪才會送出。繼續執行的指令（例如伺服器）不會擋住任何東西。

簡寫：只寫一個字串，等於 `{to: <str>, with_content: true}`：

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

- 只有生物跑在生態瓶裡時才有意義。獨立生物設了 `output_wiring` 也不會發出任何東西 (resolver 是生態瓶執行期掛上去的；獨立 agent 拿到的是 no-op resolver，只會記進 log 一次)。
- 未知 / 停掉的目標會被記進 log 然後跳過；不會往源頭生物的 turn finalisation 丟例外。
- 源頭的 `_finalize_processing` 會立刻跑完：事件會立刻排進每個目標的佇列，不會因為某個接收者慢就把源頭卡住。

### 終止

任何非零門檻都會生效，從生物啟動時算起。達到其中一個時，生物結束並說明是哪一個；重新啟動後從零算起。輸出含有關鍵字時，關鍵字比對會停下 agent。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `max_turns` | int | `0` | 總共幾輪。 |
| `max_tokens` | int | `0` | 啟動以來所有模型呼叫的輸入與輸出 token，含 sub-agent 與壓縮。每次模型呼叫之前檢查，所以最後一次可能超過。 |
| `max_duration` | float | `0` | 秒，不含等待人回答的時間。 |
| `idle_timeout` | float | `0` | 只在等待的秒數：沒有輪次、沒有背景工作或 sub-agent 在執行、沒有等你回答的問題、沒有在等服務恢復，也沒有暫停。 |
| `keywords` | list[str] | `[]` | 輸出裡有這些字就停止，區分大小寫。 |

內建的終止檢查先執行。外掛也可以用程式再加入終止投票者；任何一票贊成就停止執行。

### 生物 config 裡的 MCP server

這隻生物自己的 MCP server，啟動時連線。`~/.kohakuterrarium/mcp_servers.yaml` 的全域目錄（由 `kt config mcp` 管理）用同一套 schema，每隻生物也都會得到裡面的 server；這裡有同樣 `name` 的條目時，以這裡的為準。

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| Server 識別字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是現代 HTTP MCP 首選；`http`/`sse` 是舊式 SSE alias。 |
| `command` | str |（無）| stdio 執行檔。 |
| `args` | list[str] | `[]` | stdio 參數。 |
| `env` | dict[str,str] | `{}` | stdio 環境變數。 |
| `cwd` | str | 工作資料夾 | stdio 伺服器執行的資料夾；相對路徑從工作資料夾算起。 |
| `url` | str |（無）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |
| `headers` | dict[str,str] | `{}` | 送到 `url` 的 HTTP header，例如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 連線最多花幾秒。 |
| `enabled` | bool | `true` | `false`：不用這個伺服器。只寫 `name` 和 `enabled` 的那一條，指的是「設定」裡或 base config 裡同名的伺服器。 |

### 外掛

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 外掛識別字。 |
| `type` | str | `"package"` | `custom` 是檔案，`package` 是 Python 模組。沒有 `module` 的項目不看它。 |
| `module` | str |（無）| 給 `custom` (例如 `./custom/plugins/my.py`) 或 `package` 用。 |
| `class` 或 `class_name` | str |（無）| 要 instantiate 的類別。外掛兩個 key 都接受（見 `bootstrap/plugins.py`）；其他模組一律用 `class`。 |
| `description` | str |（無）| 自由格式 metadata。 |
| `options` | dict | `{}` | 外掛專屬選項。 |
| `enabled` | bool | `true` | `false` 載入外掛但先不啟用。 |

沒有 `module` 的項目，或只寫一個字串，指的是內建外掛，沒有的話才是已安裝套件裡的外掛。

外掛也可以在執行中加入控制器指令與終止投票；那些是 Python 層的擴充點，不是生物 YAML 的欄位。

### 歷史搜尋

```yaml
history:
  embedding:
    provider: model2vec       # auto、model2vec、sentence-transformer、api 或 none
    model: "@best"            # preset 別名或 HuggingFace 路徑
```

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `provider` | str | `"auto"` | `model2vec`（不用 torch）、`sentence-transformer`（torch，品質較高）、`api`（OpenAI 相容的 embedding endpoint）或 `none`（只比對文字）。`auto` 依序用 `model2vec`、`sentence-transformer` 中已安裝的第一個，都沒有就是 `none`。 |
| `model` | str | 依供應商 | `model2vec` 是 `@multilingual-best`，`sentence-transformer` 是 `@base`，`api` 是 `text-embedding-3-small`。 |
| `dimensions` | int | 模型的值 | 較短的向量（`sentence-transformer`、`api`）。 |
| `device` | str | `"cpu"` | 模型在哪裡執行（`sentence-transformer`）。 |
| `base_url` | str | `https://api.openai.com/v1` | Endpoint（`api`）。 |
| `api_key_env` | str | `"OPENAI_API_KEY"` | 金鑰放在哪個環境變數（`api`）。 |
| `api_key` | str |（無）| Key 本身（`api`）。 |

已經有向量的對話沿用建立向量時的設定。

寫在 `memory:` 底下的 `embedding` 是這個區塊的舊位置，讀法相同；同一個設定檔兩處都寫時以 `history:` 為準；無論寫在哪一處，生物自己的設定都優先於它繼承的設定。

Preset 別名：

- `model2vec`：`@tiny`、`@base`、`@retrieval`、`@best`、`@multilingual`、`@multilingual-best`、`@science`。
- `sentence-transformer`：`@tiny`、`@small`、`@base`、`@nomic`、`@gemma`、`@multilingual`。

### 繼承規則

`base_config` 走前面路徑解析規則。留空（`null`）的 key 保留繼承值。合併用一套規則套在所有欄位上：

- **純量**：子層覆寫。
- **Dict** (`controller`、`input`、`output`、`history`、`compact`…)：淺層合併；子層 key 在頂層覆寫父層。
- **以 identity 為 key 的 list** (`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`)：依 `name` 聯集。撞名時**子層勝出**並原地取代 base 條目 (保留 base 順序)。沒 `name` 的項目會串接。
- **其他 list**：子層取代父層。
- **提示詞檔**：`system_prompt_file` 沿繼承鏈串接；行內 `system_prompt` 最後附上。
- **`reasoning_effort`**：子層在模型上寫了檔位 (`llm: <model>@reasoning=max`) 時，不繼承父層的值。

兩個可以退出預設行為的指令：

| 指令 | 效果 |
|-----------|--------|
| `no_inherit: [field, …]` | 列出的欄位拋棄繼承值。對純量、dict、identity list、提示詞鏈都適用。 |
| `prompt_mode: concat \| replace` | `concat` (預設) 保留繼承提示詞檔鏈 + 行內；`replace` 清空繼承提示詞，等同 `no_inherit: [system_prompt, system_prompt_file]`。 |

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

為特殊人格完全取代提示詞：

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
  subagents/            # 自訂 sub-agent config (慣例)
```

這些子資料夾名稱只是慣例。Loader 透過 `ModuleLoader` 依每個 `module:` 路徑相對於 agent 資料夾解析（只有 base config 的資料夾才有該檔案時，則相對於那裡），並不會自動掃 `tools/` 或 `subagents/`，所以每個自訂模組都必須在 `config.yaml` 裡宣告。

### 生成上限

```yaml
spawn:
  first: 16            # 從 0 起的整數，或 unlimited
  ratio: 0.5           # 0 到 1
  limit: 4             # 從 0 起的整數，或 unlimited
```

第 n 代的生物最多可以開出 `floor(first * ratio^(n-1))` 隻還活著的生物，再開出來的也算。特權生物開出來的是第 1 代。到 0 時該生物沒有 `group_add_node`。

- `first`、`ratio`：這隻生物底下整條線的規則。只看一條線最上面那隻，也就是不由其他生物生成的那隻。沒寫的就用整個 KT 的值。
- `limit`：只給這隻生物的數字，取代規則。特權生物沒有上限，會忽略它。

整個 KT 的值在設定裡 (網頁的「行為」、`kt ui` 的 Spawned creatures)，也可以用 [`kt config spawn`](cli.md#kt-config-spawn) 改，存在 `~/.kohakuterrarium/spawn.json`：

```json
{ "first": 16, "ratio": 0.5 }
```

[worker](../guides/laboratory.md#對每台電腦都有效的設定) 上的生物用主機的值。

被開出來的生物，自己的設定只看 `limit`，而且只能降低規則給它的數字。見[特權節點](../concepts/multi-agent/privileged-node.md#團隊可以長多大)。

### 頻道訊息什麼時候讀

在聽一個頻道的每隻生物都會收到每則訊息。這裡決定誰立刻讀，也就是為它開一輪；其他生物稍後把收到的一起讀。

| 訊息 | 立刻讀的 |
|---|---|
| 用 `@名字` 點名，或回覆一則訊息 | 被點名的，以及被回覆的那隻 |
| 有 `@all` | 所有生物 |
| 使用者寫的，沒有點名 | 正在對話的：最近 3 個輪內在這個頻道寫過。一隻都沒有時，所有生物 |
| 生物寫的，沒有點名 | 唯一的另一個監聽者。有好幾隻在聽時，沒有。配方的 `root` 每個頻道都聽，旁邊有其他監聽者時不算。生物還欠生成它的那隻一個回答時，那隻也會立刻讀 |

頻道安靜 60 秒，或累積 10 則時，生物就讀等著它的訊息，但離上次這樣讀至少隔 3 分鐘。它為了別的事開始的輪，或正在進行的輪，會順便帶上。等著的訊息跟對話一起保存，重新啟動不會遺失。數字和規則都能改：

```yaml
# 寫在配方的頻道
channels:
  review:
    description: 要看的修改
    attention:
      mode: addressed      # 如上；everyone：每則都立刻讀；
                           # named：只有被點名才立刻讀
      quiet_seconds: 60
      messages: 10
      pause_seconds: 180
      active_turns: 3
      members:
        archivist: named   # 只寫模式，或寫同樣的欄位
```

```yaml
# 寫在生物的設定，用頻道名稱
attention:
  review: named
  alarm: { quiet_seconds: 10, pause_seconds: 0 }
```

沒寫的欄位，依序看：頻道的 `members`、生物的設定、頻道、整個 KT。用 `named` 時，沒點到名的訊息會等到別的事開始一輪。

整個 KT 的值在設定裡（網頁的「行為」、`kt ui` 的「頻道訊息」），也可以用 [`kt config attention`](cli.md#kt-config-attention) 改，存在 `~/.kohakuterrarium/attention.json`。worker 上的生物用主機的值。頻道和成員各自的設定在頻道的成員那裡和關係圖裡，會跟著對話保存，從它做成的配方也會帶上。

`group_send`、輸出接線和暫停中的生物不受影響。別人聊天不會叫醒 Gems（[什麼時候醒來](../guides/gems.md#什麼時候醒來)）。

---

## 節點 process (`node.json`)

伺服器（`kt web`、`kt serve`、`kt app`）讓生物在單獨的 process 裡執行，也可以在伺服器自己的 process 裡執行。在設定（行為 → 進階 → 生物在哪裡執行）、用 [`kt config node`](cli.md#kt-config-node) 或在 `~/.kohakuterrarium/node.json` 裡選擇：

```json
{ "process": "same", "idle_minutes": 15 }
```

- `separate`（預設）：生物卡住自己的 process 時頁面仍然有反應；那個 process 結束時，KT 會重新啟動它並開啟它的對話。每個帳號一個 process，各約 60 MB；兩種方式下一隻生物都約占 3 MB。
- `same`：一個 process 做所有事，省下這些記憶體。生物卡住或結束這個 process 時，頁面也一起停下。
- `idle_minutes`（預設 15；`0` 表示從不）：有[帳號](../guides/authentication.md)時，帳號的 process 這麼多分鐘沒有事做就會結束，帳號需要時再啟動。沒有帳號時它一直執行。

伺服器在啟動時讀取；環境變數 `KT_NODE_PROCESS` 優先於檔案。Android 上一切都在同一個 process 裡。`kt run` 不使用它。process 結束時會發生什麼，見 [Serving](../guides/serving.md#讓生物在自己的-process-裡執行)。

---

## 位置與搬走的資料夾 (`places.json`)

`~/.kohakuterrarium/places.json` 列出這個 KT 待過的地方：它自己的資料夾、使用者的家目錄和對話資料夾。KT 在新的地方啟動時寫下它，並靠它找到存下來的路徑。`moved` 是用 [`kt config moved`](cli.md#kt-config-moved) 告訴它的資料夾：

```json
{
  "places": [
    {"home": "C:\\Users\\ann\\.kohakuterrarium", "user": "C:\\Users\\ann", "sessions": "C:\\Users\\ann\\.kohakuterrarium\\sessions"},
    {"home": "/home/bob/.kohakuterrarium", "user": "/home/bob", "sessions": "/home/bob/.kohakuterrarium/sessions"}
  ],
  "moved": {"D:\\work\\shop": "/home/bob/code/shop"}
}
```

## 記錄檔 (`logs.json`)

KT 的每個 process 有東西要記錄時，會在 `~/.kohakuterrarium/logs/` 裡建立一個檔案。會執行一段時間的程式（伺服器、worker、終端機裡的對話）在啟動半分鐘後、之後每天一次，在背景刪掉舊的檔案。在設定（網頁：檔案；`kt ui`：Log files）、用 [`kt config logs`](cli.md#kt-config-logs) 或在 `~/.kohakuterrarium/logs.json` 裡改天數：

```json
{ "keep_days": 30 }
```

- `keep_days`（預設 30）：從檔案的最後一行算起的天數。`0` 表示全部保留。
- 空的檔案一天後刪除。
- 仍在執行的 process 的檔案會留下；不是 KT 自己命名的檔案（`2026-12-23_101500_pid4242_1a2b3c4d.log`）、子資料夾裡的東西和連結也會留下。`logs` 資料夾本身是連結時，什麼都不刪。

---

## 生態瓶設定 (`terrarium.yaml`)

由 `kohakuterrarium.terrarium.config.load_terrarium_config` 載入。

<!-- kt-docs: not run: the fields and their types -->
```yaml
terrarium:
  name: str
  max_creatures: int     # 預設 0：沒有預計隻數
  root:                  # 選用：指定圖中面向使用者的特權節點
    base_config: str     # 或任何 AgentConfig 欄位直接行內寫
  creatures:
    - name: str
      base_config: str   # 舊別名：`config:`
      privileged: bool   # 預設 false
      parent: str        # 建立它的成員
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # 預設 false
      output_log_size: int     # 預設 100
                               # 以及任何 AgentConfig 覆寫
  channels:
    <name>:
      description: str
      creator: str       # 它屬於哪個成員
      closed: bool       # 預設 false
      attention: str | dict   # 它的訊息什麼時候讀；預設跟 KT 一樣
    # 或簡寫，字串就是 description：
    # <name>: "description"
```

> 所有圖頻道都是廣播：每個監聽者都收到每一次 send。舊的 `type:` 欄位在引擎層被忽略，新 config 應該省略。

> **recipe 不攜帶任何 Drive 欄位。** 一個 `terrarium.yaml` recipe 只是圖建構的黏合——生物、頻道、接線。它從不設定 Drive 執行期、選擇註冊項或播種 Drive 記錄。Drive 執行期設定是一個顯式的 `Terrarium(...)` 建構函式參數（被托管的產品從 [`drive-settings.yaml`](#drive-設定-drive-settingsyaml) 解析它）。因此把同一個 recipe 套用到兩個引擎上可能產生不同的 Drive 能力。所有既有 recipe 在零 Drive 感知下仍逐位元組有效。

生態瓶欄位摘要：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str | `"terrarium"` | 生態瓶名稱。 |
| `max_creatures` | int | `0` | 你預計這張圖有幾隻生物。可以超過；超過時，開出新生物的那隻會知道現在幾隻、預計幾隻。`0`：沒有預計隻數。 |
| `root` | object | `null` | 選用的 inline agent 設定，被提升為圖中面向使用者的特權節點，帶標準的 `report_to_root` 接線。也接受 `output_log` 與 `output_log_size`，和一般生物一樣。 |
| `creatures` | list | `[]` | 跑在生態瓶裡的生物。 |
| `channels` | dict | `{}` | 共享頻道宣告。 |

生物條目欄位 (也接受任何 AgentConfig 欄位直接行內寫，例如 `system_prompt_file`、`controller`、`output_wiring` 等等)：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 生物名稱。 |
| `base_config` (或 `config`) | str |（無）| Config 路徑 (agent config)。 |
| `privileged` | bool | `false` | 讓這個成員成為[特權節點](../concepts/multi-agent/privileged-node.md)。沒有它，成員只能管理自己開出來的生物。 |
| `parent` | str |（無）| 這個成員屬於誰，就像是由對方開出來的一樣：對方能管理它和它開出來的生物。`root` 指的是 root。`spawn` 沒寫的部分沿用對方的上限。 |
| `generation` | int | 從 `parent` 算出 | 在建立者這條線上的第幾代，底下能有幾隻生物由它算出：沒有 `parent`，或 `parent` 是特權生物時是 1。 |
| `channels.listen` | list[str] | `[]` | 生物消費的頻道。 |
| `channels.can_send` | list[str] | `[]` | 生物能發佈的頻道。特權生物能發佈到每一條頻道。 |
| `output_log` | bool | `false` | 把生物最近說的和做的留在記憶體裡，給把 KT 當成函式庫使用的程式讀：[`creature.get_log_entries()` 與 `creature.get_log_text()`](python.md)。記錄留在生物執行的地方，恢復之後從空的開始。 |
| `output_log_size` | int | `100` | 記錄保留幾筆，超過時最舊的先丟掉。一筆是一段文字或一個活動，例如一次工具呼叫。 |
| `output_wiring` | list | `[]` | 框架層級把這隻生物輪次結束的輸出自動送給其他生物。條目格式見 [輸出接線](#輸出接線)。 |

配方寫了團隊裡沒有的東西時仍然會執行：`listen` 或 `can_send` 裡的頻道既沒有宣告、也不是成員的名稱，`output_wiring` 的目標不是任何生物的名稱，或 `parent`、`creator` 寫的不是成員。對話上方的一行字、`kt run`、`kt ui` 和 `kt doctor <recipe>` 都會說出來；看起來寫錯的鍵，以及 `root:` 底下的 `name`（root 永遠叫做 `root`）也一樣。

頻道條目欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `description` | str | `""` | 會寫在頻道拓樸提示詞裡。 |
| `creator` | str |（無）| 頻道屬於哪個成員。這個成員和它上面的生物可以修改、關閉、刪除它。沒寫時屬於特權生物。 |
| `closed` | bool | `false` | 只有建立者、它上面的生物和特權生物能加入成員。 |
| `attention` | str \| dict | 跟 KT 一樣 | [它的訊息什麼時候讀](#頻道訊息什麼時候讀)；`members` 用名字寫個別的生物。 |

所有圖頻道都是廣播：每個監聽者都收到每一次 send。舊的 `type:` 欄位仍會被解析，但引擎層直接忽略；新設定請省略它。

自動建立的頻道：

- 每隻生物一條以它名字命名的頻道（DM 用，透過 `send_channel`）。
- 設了 `root:` 時多一條 `report_to_root` 頻道，並把圖中其他每隻生物接線為可送往該頻道、只讓 root 監聽。

Root（面向使用者的特權節點）：

- 特權：在整張圖上使用[群組工具](../concepts/glossary.md#group-tools--群組工具)。
- 自動 listen 每一條生物頻道、收 `report_to_root`。
- 能在每一條頻道上傳送，不需要 `can_send`。
- 繼承 / 合併規則跟生物相同。

---

## Drive 設定 (`drive-settings.yaml`)

[Drive](../concepts/multi-agent/drive.md)由顯式的 `Terrarium(...)` 建構函式參數（`drive_config` / `drive_registrations` / `drive_store`）設定。低層引擎從不讀任何檔案。對於被托管的介面（web、TUI、`kt`、桌面），**Studio** 擁有一個設定檔並把它解析成那些顯式參數：

- 規範路徑：`config_dir() / "drive-settings.yaml"`，通常是 `~/.kohakuterrarium/drive-settings.yaml`（尊重 `KT_CONFIG_DIR`）。它**不是** launcher 的 `app-settings.json`。
- 由 `kohakuterrarium.studio.identity.drive_settings.settings` 載入 / 校驗。
- 只存可序列化的選擇和選項——絕不存活的 Python 物件，也絕不存 Drive 記錄（那些活在 Drive 倉庫 / session sidecar 裡）。
- 沒有這個檔案時執行期是 **開啟** 的，帶內建的 `generic` 與 `goal` 兩種。**格式錯誤** 的檔案丟一個型別化校驗錯誤，最後一個有效檔案保持不動——一個壞設定絕不會悄悄啟用程式碼。

完整 schema（所有欄位都可選；省略的欄位用下面顯示的文件預設值）：

```yaml
schema_version: 1
runtime:
  enabled: true                   # false：完全沒有 Drive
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
registrations:                    # 省略：這兩項；寫出：只有寫到的
  generic:                        # 一個註冊項以它的穩定 name 為鍵
    enabled: true
    unconditional_wake: false     # 等到條件滿足或明確恢復
    options: {}
  goal:
    enabled: true
    unconditional_wake: false
    options: {}
```

### `runtime` 欄位

`runtime` 複用和 `DriveRuntimeConfig` 建構函式參數相同的校驗——荒謬的值在載入時失敗，而不是在一個 Drive 已經活躍之後。

| 欄位 | 型別 | 預設 | 含義 |
|---|---|---|---|
| `enabled` | bool | `true` | 主開關。`false` = 引擎不擁有 Drive manager、工具、提示詞或分發器。 |
| `max_active_per_creature` | int ≥ 1 | `8` | 每個受指派者並行活躍 Drive 的上限。 |
| `max_pending_per_graph` | int ≥ 1 | `100` | 每個圖待投遞的背壓上限。 |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | 連續這麼多個 Drive 輪次後，分發讓出一個位置給排隊的 user / 頻道 / 觸發器工作。 |
| `dispatcher_concurrency` | int ≥ 1 | `4` | 並行投遞認領的最大數。 |
| `spec_max_bytes` / `presentation_max_bytes` / `metadata_max_bytes` / `evidence_max_bytes` | int ≥ 1 | `16384` / `8192` / `4096` / `16384` | 各載荷欄位獨立的位元組限制。 |
| `retry.max_attempts` | int ≥ 1 | `5` | 死信之前的投遞嘗試次數。 |
| `retry.initial_backoff_s` / `retry.max_backoff_s` | number ≥ 0 | `2.0` / `300.0` | 指數退避邊界（`max` ≥ `initial`）。 |
| `retry.jitter` | number 0–1 | `0.1` | 退避抖動比例。 |

### `registrations`：已安裝不等於已啟用

`registrations` 下每個鍵是一個註冊項的穩定 **name**，值為 `{ enabled: bool, unconditional_wake: bool, options: {...} }`。一個註冊項必須被 **安裝**（由某個套件的 [`drive_registrations:`](#套件-manifest-kohakuyaml) manifest 槽位宣告，或直接傳給 `Terrarium`）*並且* 在這裡啟用，它的 `kind` 才能被建立、校驗、投影或排程。僅安裝絕不啟用任何東西。啟用執行期卻沒有已啟用的註冊項會被拒絕。只有已啟用的註冊項才被 import，也只有它們貢獻提示詞散文。

`unconditional_wake` 是框架的規則，和擴充自己的 `options` 分開。預設 `false`：沒有 `not_before` 或 `dependency_ids` 時，Drive 停在 `waiting`，直到明確恢復。設為 `true` 時，那個註冊項的 kind 會自動從 `waiting` 進入 `active`。明確的時間與相依條件仍然決定何時進入；`paused` 與送達的就緒狀態不受影響。就緒 callback 仍會收到 active 的記錄，即使它們自己的送達條件還沒滿足。

設定 → 行為 → 進階 → Drive，每個已啟用的種類都有 **自己開始**。選擇會立刻儲存；只改這一項時，不需重新啟動就發布新的執行中 registry 快照。停用註冊項或修改執行期調校仍依一般規則需要重新啟動。

自己建立引擎時，先設定註冊項，再傳給 `Terrarium(drive_registrations=[registration])`：

```python
from kohakuterrarium.terrarium.drive.config import default_registrations
from kohakuterrarium.terrarium.drive.registration.options import (
    apply_registration_wake_policy,
)

registration = default_registrations()[0]
apply_registration_wake_policy(registration, unconditional_wake=True)
```

這個函式不會呼叫擴充的 `configure()` hook。執行中的引擎沿用目前的規則，直到 `engine.reconfigure_drives([...])` 建立新的快照；只修改實例不會改變執行中的快照。

### 儲存不是套用

持久化設定和把它們套用到一個執行中的引擎是 **兩個分離的操作**，所以 UI 絕不能把「已為下次啟動儲存」冒充成「現在正在執行」。網頁在每次更改後兩件都做，並在更改要等下次啟動時說明：

- **儲存** 校驗並原子寫入檔案（`save_settings`）。它由一個內容雜湊 `revision` 做樂觀並行保護；一次陳舊的寫會丟衝突錯誤，呼叫者必須重新抓取。
- **套用**（`apply_runtime`）是分離的，回傳其一：

  | 結果 | 何時 |
  |---|---|
  | `applied_live` | 在一個已啟用、tuning 未變的執行期上的一次註冊項集變更——被載入、校驗並原子替換。 |
  | `restart_required` | 打開或關閉執行期，或改變執行期 tuning——v1 保守邊界。檔案成為期望的下次啟動設定；執行中的引擎不變。 |
  | `rejected` | 設定解析失敗（例如一個將無法 import 的已啟用註冊項）。 |

套用結果同時報告 **期望的** 設定 revision 和 **執行中的** 執行期 revision，好讓各介面誠實地展示期望與執行的對比。停用一個已持久化的註冊項絕不刪除它的 Drive 記錄；那些變為不可投遞且可檢視，直到一個相容的註冊項被復原（見 [概念 / Drive：當註冊項被停用](../concepts/multi-agent/drive.md)）。

### 節點定向的設定（Laboratory）

設定作用範圍是 **按執行節點 / config home** 的，不是按 recipe，也不是按生物。在一個 Laboratory 部署裡每個 worker 在它自己的 `KT_CONFIG_DIR` 下有自己的 `drive-settings.yaml`，一次設定操作攜帶一個目標節點，好讓它 route 到將執行這些 Drive 的電腦；host 也是其中之一。可用性是節點特定的，因為套件安裝是節點特定的。在 L4 多使用者模式裡 operator 策略預設共享；每個按使用者的引擎收到它的一份全新不可變解析，而它的 Drive 記錄保持按使用者隔離。

---

## LLM profile (`~/.kohakuterrarium/llm_profiles.yaml`)

這個檔案可以手動編輯。儲存一項設定只會改動那一項：註解、順序、KT 不認識的鍵，以及為內建供應商寫的項目（例如給 `openrouter` 換一個 `base_url`）都會保留。

```yaml
version: 3
default_model: <preset name>
compact_model: <preset name>   # 選用：壓縮用的模型
picture_model: gemini/gemini-nano-banana-3   # 選用：畫圖用的模型；不寫：用已經登入或有金鑰的服務
last_pictures: 2               # 選用：最近幾張圖片一起送；不寫：由生物決定
picture_models:                # 選用：你自己加的模型，依供應商；值是格式
  my-relay:
    some-painter: gemini       # 或 openai
voice_model: groq/whisper-large-v3-turbo     # 選用：語音輸入用的模型；不寫：用現有的第一個
voice_models:                  # 選用：你自己加的語音輸入模型，依供應商
  my-server: [whisper-1]
compact_when_idle: 100000      # 選用：從這麼多 token 起壓縮閒置的對話；0 或不寫：從不

# 選用：依 subagent 最終名稱精確匹配的預設模型 selector。
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6.2-sol

# 選用：group_add_node 的子 creature 預設模型。
# 鍵是正規化後的 @pkg/...；default 是全域 child 預設。
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6.2-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex | grok-subscription  # 預設 openai
    base_url: str
    api_key_env: str
    api_dialect: str                    # generic | gemini | anthropic | opencode-go
    provider_name: str                  # 檢查供應商原生工具時使用的身份
    provider_native_tools: [str, ...]   # 自動加入的供應商原生工具
    subscription: true | false          # 由固定方案支付 token 時設定
    parallel: true | false              # 能不能同時收到生物自己以外的請求

outage:                                 # 見「服務沒有回應時」
  <provider-name>: {enabled: bool, tries: int, first_wait: float}

presets:
  <preset-name>:
    provider: <backend-name>   # backends 參照或內建
    model: str                 # model id
    max_context: int           # 預設 256000
    max_output: int            # 預設 65536
    temperature: float         # 選用
    reasoning_effort: str      # none | minimal | low | medium | high | xhigh | max
    service_tier: str          # priority | flex
    extra_body: dict
    retry_policy: dict         # 選用，見「OpenAI 相容的重試」
    api_dialect: str           # 選用，沒寫時用 backend 的
    provider_native_tools: [str, ...]  # 選用，沒寫時用 backend 的
    background: true | false   # 選用，在生物旁邊做事的小模型
    takes: [image, audio, video]  # 選用，模型除了文字還收什麼；沒寫就由 KT 判斷
    price:                     # 選用，每百萬 Token 的美元價格；KT 不知道或和你付的不同時填
      input: float
      output: float
      cached: float            # 選用，沒寫就和 input 同價
      cache_write: float       # 選用，同上
    context_window: int        # 選用，模型的視窗大小，只供顯示
    context_aliases:           # 選用，給 @context=<name> 用的名稱
      <name>: int
    variation_groups:          # 選用，見 Variation selector
      <group>:
        <option>:
          <dotted.path>: value
```

使用者改過的內建模型只存差異：`changes` 是不同的值，巢狀方式和 preset 相同；`removed` 是使用者拿掉的項目的路徑。其餘都是所安裝的 KT 版本內建的樣子。自己有 `model` 的項目則整個取代內建模型。

```yaml
presets:
  openai:
    gpt-6.2-sol:
      changes:
        max_context: 200000
        extra_body: {reasoning: {effort: low}}
      removed:
        - [temperature]
```

`base_url` 在這台電腦或它的網路裡、又沒有寫 `api_key_env` 的後端，沒有金鑰也算可用。

標準的 `backend_type` 值是：

- `openai`：相容 OpenAI 的 `/chat/completions`。
- `anthropic`：透過官方 `anthropic` Python package 存取 Anthropic-compatible Messages API endpoint (Claude、MiniMax 的 `/anthropic/v1/messages`，以及相容 proxy)。此 package 須為 1.x 版本。1.x 不再接受 `temperature`、`top_p`、`top_k` 參數，因此供應商會把它們放進 `extra_body` 送出；對會拒絕這些參數的 Claude 模型 (Opus 4.7 及之後、Sonnet 5 及之後、Fable、Mythos) 則完全不送。
- `codex`：OpenAI Responses API。沒有 `base_url` 時用 ChatGPT 訂閱的 Codex OAuth 登入；寫了 `base_url`（自訂的 OpenAI Responses 相容 endpoint）則改用 API key，不用 OAuth。只看 `base_url` 決定。
- `grok-subscription`：Grok 訂閱，用它自己的登入。

套件可以加入更多型別（[自訂 LLM 後端](../guides/packages.md#自訂-llm-後端llm_backends)）。

舊值 `codex-oauth` 為了向後相容仍會被接受，讀取時會正規化為 `codex`。

`backend_type: openai` 的後端可用 `api_dialect` 指定閘道實際接受的請求格式。模型預設集中的同名欄位優先於後端；兩者皆省略時，沿用原有的 URL 偵測。`generic` 明確停用廠商專屬處理；`gemini` 省略對話快取鍵、還原工具呼叫的思考簽章，並將工具傳回的圖片移到使用者訊息；`anthropic` 加上提示快取標記；`opencode-go` 使用 Go 對話 route。這些選項不會更換 client 或憑證。同一閘道服務多種模型時，可只在 Gemini 預設集中設定 `api_dialect: gemini`，其他預設集繼續繼承後端設定。要拿掉明寫的選擇，在「設定」裡把後端選成**自動偵測**、預設集選成**沿用供應商設定**。

```yaml
backends:
  gateway:
    backend_type: openai
    base_url: https://gateway.example/v1
    api_key_env: GATEWAY_API_KEY
    api_dialect: generic
presets:
  gateway:
    Gemini:
      model: google-ai-studio/gemini-4-carbon
      api_dialect: gemini
    Other:
      model: other-model
```

兩個選填的標記說明外掛可以怎麼在生物旁邊使用模型（[外掛 hook](plugin-hooks.md)）：preset 上的 `background: true` 讓它成為該供應商做這類工作的小模型，`background: false` 則排除它。後端上的 `parallel: false` 表示它的伺服器不該同時收到另一個請求；沒寫時，本機或私人網路上的伺服器視為如此。

內建的供應商（`codex`、`grok-subscription`、`openai`、`openrouter`、`anthropic`、`gemini`、`mimo`、`kimi-code`、`glm-coding`、`deepseek`、`qwen`、`opencode-go`、`minimax`、`groq`）不能刪除。`backends:` 底下同名的項目會整個取代內建的那一筆，所以要寫齊它的欄位，包括 `backend_type`。生物的 `controller.base_url` 與 `controller.api_key_env` 不會改變供應商：它們只用於沒有任何 preset 描述的 inline `model`。

`subagent_models` 讓使用者不用修改上游生物套件，就能設定各 subagent 的預設模型。鍵會與最終的 `SubAgentConfig.name` 精確匹配。命中的使用者設定會覆蓋未設定的模型，以及 `parent`、`inherit`、`default`、`subagent-default`、`subagent_default`。直接寫在該 subagent 設定上的具體 selector 仍然優先；沒有命中時繼承父 LLM。此映射在建立 subagent 時讀取，因此修改只影響之後建立的 job。Conversation 與 Inspector Trace 會記錄每個新 job 實際綁定的模型，優先顯示正規化 profile selector，缺少時 fallback 到 raw model id。

`child_models` 為 `group_add_node` 提供同類的使用者預設模型。它不影響 `kt run`、Studio、recipe 與直接 Python API。本次呼叫的 `llm` 參數優先。具名 `@pkg/...` 設定會覆蓋具體模型，但表內 `default` 不會；它只用於未寫模型或 `parent`、`inherit`、`default`。結果回傳 `requested_llm`、`llm`、`llm_source`、`matched_key`、`llm_fallback_from` 與 `fallback_reason`，空的不列；`llm` 是新生物實際使用的模型，連同選項。沿用建立者的模型時，推理強度也一起沿用，除非它自己的 config 有設。查表時按正規化的 `@pkg/...`，從目前生物到 `base_config` 祖先，由近到遠使用第一個命中的鍵。鍵不匹配 `config.name`、衍生的 `name` 或本機路徑。表內 `default` 是全域 child 預設，與設定哨兵 `default` 不是同一個意思。表中的 selector 不可用時，回退到呼叫者模型，再回退到 `default_model`。工具回傳 `llm`、`llm_source` 與 `llm_fallback_from`。檔案在衍生時讀取，修改只影響之後的衍生。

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

### OpenAI 相容的重試

`OpenAIProvider` 用框架的 `retry_policy` 重試速率限制、伺服器錯誤與暫時失敗，包括 HTTP 408/409 與帶 `x-should-retry: true` 的回應。OpenAI SDK 自己的自動重試是停用的，所以重試預算 `N` 對可重試的失敗最多允許 `N + 1` 次 HTTP 嘗試。使用預設的重試類別時，`Cannot load local files without --allowed-local-media-path` 這類本機媒體設定錯誤一次請求就失敗。這適用於串流與非串流的聊天，重新載入憑證或切換模型之後也有效。

`retry-after-ms` 與 `Retry-After`（秒數或 HTTP 日期）要求的延遲為正且不超過 60 秒時照它等待，與 SDK 的上限相同；否則使用規則的指數退避與抖動。

直接建立 `OpenAIProvider` 時，沒寫 `retry_policy` 就以 `max_retries` 作為預算；明確的規則優先。預設允許三次重試。`max_retries=0` 或 `retry_policy={"max_retries": 0}` 停用重試。溢出恢復是另一回事：它可能先壓縮或去掉一輪工具，再送出較小的請求。

原生 Anthropic client 用同一套規則，也照 `Retry-After` 等待。Codex client 用同一套規則，但只用它的退避時間。LiteLLM 有自己的重試方式。

`retry_policy` 寫在控制器區塊或 preset 上。沒寫的欄位用預設值：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `max_retries` | int | `3` | 第一次之後再試幾次。`0`：不重試。 |
| `base_delay` | float | `1.0` | 第一次重試前等幾秒；之後每次加倍。 |
| `max_delay` | float | `30.0` | 最久等幾秒。 |
| `jitter` | float | `0.25` | 每次等待隨機增減的比例。 |
| `retry_classes` | list[str] | `[rate_limit, server, transient]` | 會重試的失敗種類。其他種類是 `user_error`、`overflow`、`oversize`、`content` 與 `unknown`。 |

### 服務沒有回應時

上面的重試只有幾秒。用完之後，如果是會過去的問題，輪次會繼續開著：生物等待，然後再問一次。它說過的話和執行過的工具都留著。回答到一半中斷時，會請它從中斷的地方接著說，否則就再送出同一個請求。這適用於 KT 自己連接的每個供應商，也適用於 sub-agent；sub-agent 自己的時間上限在等待時不計。其他程式的 agent（例如作為生物的 Claude Code）用自己的方式等待。

| 問題 | 會怎麼做 |
|---|---|
| 連不上、逾時、`408`、`429`、`5xx`、過載、串流中斷 | 等待。 |
| `Retry-After`，或說明配額何時恢復的 `429` | 等到那個時間，最多 6 小時；更久的話，輪次以錯誤結束並說明那個時間。從第二次嘗試起，比一般等待更短的時間不算。 |
| 額度或配額用完，沒有說時間 | 輪次以錯誤結束。 |
| 金鑰被拒絕、模型不存在、請求被拒絕、context 過長 | 輪次以錯誤結束，或由它自己的修復處理。 |

等待時間是 30 秒、1、2、5 分鐘，之後每 10 分鐘一次；20 次之後，輪次以錯誤結束。等同一個服務的生物會一個接一個地問。使用者的訊息或停止會立刻結束等待；換了模型就立刻問新的模型。等待不計入 `termination` 的 `max_duration` 與 `idle_timeout`。在 [`compose`](../guides/composition.md) 流程裡，只有設定寫了 `outage` 的生物才會等待，因為流程有自己的重試與備援。沒有人在場時，也就是 `kt run --task` 或從管線讀輸入，只有生物的設定寫了 `outage`，或供應商有設定時才會等待，否則輪次以錯誤結束。傳給 `agent.run()` 的 `timeout` 在等待時照常計時。

供應商的設定在 `~/.kohakuterrarium/llm_profiles.yaml`，由「設定 → **供應商**」與 [`kt config provider outage`](cli.md#kt-config-provider-outage) 寫入。worker 電腦上的生物在啟動或換模型時取得這項設定。沒寫的欄位用預設值：

```yaml
outage:
  openrouter:
    enabled: true     # false：這一輪立刻以錯誤結束
    tries: 20         # 0 表示沒有上限
    first_wait: 30    # 秒；之後的等待是它的 2、4、10、20 倍
```

生物的設定只寫與供應商不同的欄位，也可以只寫 `false`：

```yaml
controller:
  llm: openrouter/some-model
  outage: { tries: 0 }
```

<a id="新增自訂-llm-backend-provider"></a>

### 新增自己的模型供應商

多數供應商只需要一個 backend entry 加上一個 preset：

```yaml
backends:
  minimax-anthropic:
    backend_type: anthropic
    base_url: https://api.minimax.io/anthropic
    api_key_env: MINIMAX_API_KEY

presets:
  minimax-anthropic:
    minimax-m4:
      model: MiniMax-M4
      max_context: 200000
      max_output: 2048
```

供應商相容 OpenAI 的 `/chat/completions` 時，用 `backend_type: openai`；相容 Anthropic 的 `/v1/messages` 時，用 `backend_type: anthropic`。金鑰先從 `~/.kohakuterrarium/api_keys.yaml` 讀（`kt login <provider-name>` 或 `kt config key set <provider-name>` 存的），沒有時才用 `api_key_env`。Anthropic 後端的 preset 可以用 `extra_body` 傳 SDK 的請求欄位；供應商的 beta header 寫在 preset 的 `extra_body.extra_headers`。

直連的 Anthropic provider 在串流與非串流請求之前都會準備內嵌圖片，包括工具結果裡的圖片。支援的靜態圖片會縮到 2000×2000 像素以內，並朝每張 512,000 位元組壓縮。完整的 JSON 請求超過 28 MB 時，供應商會降低每張圖片的目標，但保留每個圖片區塊。準備好的副本會快取；來源檔案與存下的對話不變。

壓縮可能減少圖片細節。透明會保留；轉成 PNG 反而更大時，透明圖片保留原本的編碼。圖片預算需要時，不透明的灰階圖片可能使用 JPEG。在每張目標之內的動畫圖片原樣送出；超過的只送第一格，並像靜態圖片一樣準備。損壞、不支援（包括高位元深度）或超過 4000 萬像素的圖片，由供應商的限制決定。位元組目標是盡力而為：很長的文字、文件或壓不小的圖片仍可能造成供應商的大小錯誤。

若要在程式碼裡加入新的 transport 實作，請在 `src/kohakuterrarium/llm/` 下建立 `BaseLLMProvider` 子類，用 KohakuTerrarium 內部 OpenAI-shaped message dict 實作 `_stream_chat()` 與 `_complete_chat()`，把 backend type 加進 `validate_backend_type()`，並擴充 `llm/create.py` 讓解析後的 `LLMProfile.backend_type` 能實例化它。供應商專屬的 request/response 轉換應停留在這個邊界，不要為了單一供應商改控制器或 conversation storage。

自訂後端還可以宣告：

- `provider_name`：檢查供應商原生工具是否支援這個後端時使用的身分。
- `provider_native_tools`：要自動加入使用這個後端的生物的內建供應商原生工具。

所有內建的模型見[內建功能參考：LLM presets](builtins.md#llm-presets)，每個模型的選項見 [Variation groups](builtins.md#variation-groups)，在生物的設定裡怎麼選見 [Variation selector](#variation-selector)。

---

## MCP server 目錄 (`~/.kohakuterrarium/mcp_servers.yaml`)

全域 MCP registry。除了自己的 `mcp_servers:` 之外，每隻生物都會得到這些 server。

```yaml
- name: git
  transport: stdio
  command: uvx
  args: ["mcp-server-git"]
  env: {}
- name: web_api
  transport: streamable_http
  url: https://mcp.example.com/mcp
  headers: { Authorization: "Bearer ${MCP_API_KEY}" }
```

欄位：

| 欄位 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `name` | str |（無）| 唯一識別字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是現代 HTTP MCP 首選；`http`/`sse` 是舊式 SSE alias。 |
| `command` | str |（無）| stdio 執行檔。 |
| `args` | list[str] | `[]` | stdio 參數。 |
| `env` | dict[str,str] | `{}` | stdio 環境變數。 |
| `cwd` | str | 工作資料夾 | stdio 伺服器執行的資料夾；相對路徑從工作資料夾算起。 |
| `url` | str |（無）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |
| `headers` | dict[str,str] | `{}` | 送到 `url` 的 HTTP header，例如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 連線最多花幾秒。 |
| `enabled` | bool | `true` | `false`：不用這個伺服器。只寫 `name` 和 `enabled` 的那一條，指的是「設定」裡或 base config 裡同名的伺服器。 |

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
io:
  - name: discord_input
    module: my_package.io.discord
    class: DiscordInput
triggers:
  - name: webhook
    module: my_package.triggers.webhook
    class: WebhookTrigger
skills:
  - name: repo-surgery
    path: skills/repo-surgery
commands:
  - name: handoff
    module: my_package.commands.handoff
    class: HandoffCommand
user_commands:
  - name: deploy
    module: my_package.user_commands.deploy
    class: DeployCommand
drive_registrations:
  - name: goal
    kind: goal
    module: my_package.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
prompts:
  - name: git-safety
    path: prompts/git-safety.md
framework_hints:
  framework.execution_model: "..."
llm_presets:
  - name: my_preset
    provider: openrouter
    model: vendor/some-model
    max_context: 200000
python_dependencies:
  - requests>=2.28.0
```

| 欄位 | 型別 | 說明 |
|---|---|---|
| `name` | str | 套件名稱；會裝在 `~/.kohakuterrarium/packages/<name>/`。 |
| `version` | str | Semver。 |
| `description` | str | 這個套件的用途。 |
| `description_i18n` | dict[str,str] | 其他語言的 `description`，以介面語言為鍵：`zh-TW`、`zh-CN`、`ja`、`ko`、`de`。下面各清單的每一項也可以在自己的 `description` 旁邊寫一份。網頁和 ktui 會顯示它；沒有那個語言時顯示 `description`。 |
| `framework` | str | 作者測試過這個套件的 KT 版本範圍，例如 `>=3.0,<4.0`。 |
| `author`、`authors`、`license`、`homepage`、`repository`、`tags` | | 關於這個套件的資訊。 |
| `packages` | list | [它需要的其他套件](../guides/packages.md#需要的其他套件)：`kt install` 收的寫法，或 `{name, from}`。 |
| `creatures` | list | `[{name, path?, description?}]`：生物 config，沒寫 `path` 時在 `creatures/<name>/` 下。 |
| `terrariums` | list | `[{name, path?, description?}]`：生態瓶 config，沒寫 `path` 時在 `terrariums/<name>/` 下。 |
| `tools` | list | `[{name, module, class}]`：提供的工具類別。 |
| `plugins` | list | `[{name, module, class}]`：提供的外掛。 |
| `subagents` | list | `[{name, module, config?}]`：提供的 sub-agent。`config` 是模組裡 `SubAgentConfig` 的名稱；沒有寫時，用名稱和 `name` 相同的，或模組裡唯一的一個。 |
| `io` | list | `[{name, module, class}]`：提供的輸入／輸出模組，以套件名稱解析。 |
| `triggers` | list | `[{name, module, class}]`：提供的觸發器類別。 |
| `chat_apps` | list | `[{name, title?, module, class}]`：用來聯絡 Gems 的[聊天應用](../guides/custom-modules.md#聊天應用程式)。 |
| `voice_services` | list | `[{name, title?, module, class}]`：聽使用者講話或朗讀的[服務](../guides/custom-modules.md#語音服務) |
| `stickers` | list | `[{name, path}]`：[貼圖包](../guides/stickers.md#自己的貼圖包)，各是有 `stickers.json` 的資料夾。 |
| `llm_backends` | list | 加入一種 `backend_type` 的 [LLM 後端](../guides/packages.md#自訂-llm-後端llm_backends)。 |
| `ui` | dict | 網頁介面的部分。見 [UI 擴充](../guides/ui-extensions.md)。 |
| `skills` | list | `[{name, path, description?}]`：提供的 skill。 |
| `commands` | list | `[{name, module, class, override?}]`：控制器的 `##name##` 指令。 |
| `user_commands` | list | `[{name, module, class}]`：給使用者的斜線指令。 |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`：確定性的 [Drive](../concepts/multi-agent/drive.md) kind/策略註冊項。在這裡被發現但 **在 [`drive-settings.yaml`](#drive-設定-drive-settingsyaml) 裡啟用之前是惰性的**；目錄掃描列出它們而不 import 模組。 |
| `prompts` / `templates` | list | `[{name, path}]`：給 Jinja `{% include %}` 重用的提示詞片段。 |
| `framework_hints` | dict[str,str] | 套件層對框架提示文字的覆寫。`framework_hint_overrides` 是它的另一個名稱。 |
| `llm_presets` | list | `[{name, provider, model, ...}]`：提供的 LLM preset，欄位與 [LLM profile](#llm-profile-kohakuterrariumllm_profilesyaml) 的 preset 相同。 |
| `python_dependencies` | list[str] | Pip requirement 字串。 |

`class` 可以是類別、上面有 `@kohakuterrarium.tool` 的函式，或模組裡已經做好的物件。條目裡的 `class` 也可以寫成 `class_name`，`chat_apps` 除外。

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

有[好幾把金鑰](../guides/models-and-keys.md#一家供應商用好幾把金鑰)時，第一把放在供應商的名稱底下，舊版的 KT 也找得到；其他每一把放在 `<provider>/keys/<id>`。名稱和順序寫在旁邊的 `key-lists.json`；哪些在休息、額度用完或不被接受，寫在 `key-states.json`。這兩個檔案裡都沒有金鑰。

在 Linux 與 macOS 上，存放密鑰的檔案（`api_keys.yaml`、`codex-auth.json`、`mcp_servers.yaml`、`config.toml` 與 `auth.db`）只有擁有者能讀寫（權限 `0600`）；既有檔案若權限更寬，KT 下次讀取時會收緊。在 Windows 上，它們沿用使用者資料夾的存取規則。

Codex CLI 的登入（`~/.codex/auth.json`，或 `CODEX_HOME` 下）只有在你選用後才會使用，KT 不會另存一份。它的 refresh token 只能用一次，所以 KT 會把更新後的登入寫回該檔案：其他內容與權限都不變；如果 CLI 先更新了，就直接用 CLI 的。檔案無法寫入時，KT 不會更新登入，並會說明原因。Grok CLI 與 OpenCode 的登入只會讀取。

---

## 延伸閱讀

- 概念：[邊界](../concepts/boundaries.md)、[組合一個 agent](../concepts/foundations/composing-an-agent.md)、[多 agent 概覽](../concepts/multi-agent/README.md)。
- 指南：[設定](../guides/configuration.md)、[做一隻生物](../guides/creatures.md)、[生態瓶](../guides/terrariums.md)。
- 參考：[CLI](cli.md)、[內建模組](builtins.md)、[Python API](python.md)。

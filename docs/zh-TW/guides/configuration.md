---
title: 撰寫設定
summary: 生物設定的結構、繼承、提示詞鏈，以及日常撰寫會用到的重要欄位。
tags:
  - guides
  - config
  - creature
---

# 設定

給想要微調一隻現成的生物、或接一隻新的生物，而不想把參考文件每個欄位都讀過的人。

生物設定用 YAML (也支援 JSON/TOML)。每個頂層 key 對映到 `AgentConfig` 的一個欄位；`controller`、`input`、`output` 這類子區塊是自己的 dataclass、有自己的欄位。這份指南以任務為導向，完整的欄位清單請看 [reference/configuration](../reference/configuration.md)。

觀念預備：[撰寫生物](creatures.md)、[組合一個 agent](../concepts/foundations/composing-an-agent.md)。

任何地方都能用環境變數插值：`${VAR}` 或 `${VAR:default}`。

## 怎麼換 model？

從 `~/.kohakuterrarium/llm_profiles.yaml` 挑一個 preset (或用 `kt config llm add` 新增)：

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  reasoning_effort: high
```

你也可以釘住 preset 的某個 **variation**：內建 preset 會暴露 `reasoning`、`speed`、`thinking` 這類 group (見 [reference/builtins：Variation groups](../reference/builtins.md#variation-groups))：

```yaml
controller:
  llm: anthropic/claude-opus-4.7@reasoning=xhigh
  # 或，明確形式
  variation_selections:
    reasoning: xhigh
```

每個 provider 的 effort 旋鈕路徑不同。Codex 設 `reasoning_effort`；OpenAI 直連與 OpenRouter 設 `extra_body.reasoning.effort`；Anthropic 直連設 `extra_body.output_config.effort`；Gemini 直連設 `extra_body.google.thinking_config.thinking_level`。用 variation 會自動幫你接好；如果要手動設，見 [reference/configuration：Provider 專屬 `extra_body` 說明](../reference/configuration.md#provider-專屬-extra_body-說明)。

或是在命令列只為這次執行覆寫：

```bash
kt run path/to/creature --llm codex/gpt-6-sol
```

網頁版與桌面版的模型切換器會優先顯示目前 provider 下使用者儲存的 **Saved presets**。點 **Provider models** 可以瀏覽遠端目錄。切到另一個支援該頁籤的 provider 時，會保留剛才手動選取的頁籤。遠端目錄離線時，仍可查看手動設定的 preset。

同一個 provider 內，如果目錄建議的名稱與手動 preset 同名，切換時會使用手動設定的實際模型與參數。同一個模型 ID 可有多個別名，在 **Saved presets** 可依名稱選用不同的上下文長度或 variations。

如果同名時也想保留目錄中的原始模型，在 **設定 → 模型 → 新增 → 空白預設** 選擇同一個 provider，另取一個名稱，模型 ID 填入目錄中的原值。儲存後，就能在 **Saved presets** 中依名稱切換這兩個模型。

刪除自己加入的 provider 時，可以連同它的 preset 一起刪除，也可以保留 preset。保留的 preset 會有標記，使用時會說明它的 provider 已不存在；重新加入同名 provider 後就能繼續使用。使用這種 preset 的工作階段會保留所選的模型，不會自行換成別的模型。

如果想全部寫死在 config 裡、不要 profile 檔，就用 `model` + `api_key_env` + `base_url`：

```yaml
controller:
  model: gpt-4o
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

## 怎麼繼承 OOTB 生物？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

純量會覆蓋；`controller`/`input`/`output` 是淺層合併；列表會延伸、並依 `name` 去重。如果要取代整個列表而不是延伸：

```yaml
no_inherit: [tools, subagents]
```

## 怎麼加工具？

內建工具的簡寫：

```yaml
tools:
  - bash
  - read
  - web_search
```

帶選項的：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-5.6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 預設仍使用不需 Key 的 DuckDuckGo。若要明確使用 Codex
訂閱託管搜尋，先執行 `kt login codex`，再設定 `backend: codex`，或透過
`/module set web_search backend codex` 切換；此後端獨立於目前生物
的主模型。若要使用 DeepSeek，先執行 `kt config key set deepseek`，再選擇
`backend: deepseek_api` 直連 Search，無需指定模型。舊 `backend: deepseek`
保留 Responses 搜尋，預設模型為 `deepseek-v4-pro`；已儲存的 Flash 選項仍可讀取，
但執行時會提示切換，因為 Flash 不執行 Responses 搜尋。
`fallback: duckduckgo` 僅允許暫時故障回退，驗證與餘額錯誤不回退。

```yaml
tools:
  - name: web_search
    backend: deepseek_api
    need_content: false
    fallback: none
  - name: web_fetch
    backend: deepseek
    fallback: none
```

可用 `/module set web_search backend deepseek_api` 與
`/module set web_fetch backend deepseek` 切換執行中的生物。
網頁版與桌面 GUI 的入口一致：

- **工作階段設定 → 工具與外掛**：編輯所選代理目前的設定，修改自動儲存、對後續呼叫生效，並隨工作階段儲存及還原。
- **全域設定 → 工具與外掛**：設定新建 Studio 工作階段的預設值，包括生態瓶成員和實驗室工作節點上的新工作階段。生物明確指定的選項和外掛開關優先。

全域預設值不影響既有、還原或分叉的工作階段。工作階段修改只更新所選代理和指定欄位，其他設定行為不變。
預設值只設定既有元件，不會新增工具或安裝外掛。全域目錄包含可設定的內建工具和已發現的外掛；工作階段設定還包含該代理已載入的可設定自訂工具。

預設值儲存在 `~/.kohakuterrarium/module-defaults.json`；設定了 `KT_CONFIG_DIR` 時使用該目錄。啟用管理員權杖的主機需要管理員權限才能儲存全域設定。
Textual TUI 按 **F2 → Tools**，選擇工具後編輯並按 **Save**；
Rich CLI 也可用 `/module edit web_search` 或 `/module edit web_fetch` 開啟編輯器。

搜尋支援 `max_results`（1–50）、`need_content` 與 `ori_question`（1–128 字元）；
`localization` 設定需填寫 IP，不能使用地區碼。擷取支援 `max_length`（1–100000）。
擷取預設仍為 `auto`；明確設定 `fallback: auto` 才在暫時故障後使用原擷取鏈，
安全政策拒絕、無可用內文、驗證或餘額錯誤不觸發回退。
直連請求總時限 30 秒、最多三次嘗試，程序內按介面限速；帳號額度仍與其他程序共用。
計費以[官方說明](https://api-docs.deepseek.com/zh-cn/guides/search/)為準。

本地 custom 模組：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

來自已安裝套件的 `kohaku.yaml`：

```yaml
tools:
  - name: kql
    type: package
```

協定請看 [自訂模組](custom-modules.md)。

### 改東西前先詢問

新安裝的 KohakuTerrarium 裡，有人看著的工作階段會在工具執行命令或改動內容之前先詢問：
`kt run` 的 `--mode cli`、`tui`、`ktui`，網頁、桌面應用程式和 VS Code 擴充功能。讀取、搜尋、
記筆記和隊內訊息不需要回答。`kt run --task`、使用自己設定的輸入輸出的生物，以及
Python API 不會因此詢問。

它就是上面所說新工作階段預設值裡的 [`permgate`](../reference/builtin-plugins.md#permgate) 一項，只決定
一次。已經有儲存的工作階段、或已經設過 `permgate` 預設值的安裝保持原樣。要調整哪些
工具不需要詢問，請到 **Tools & Plugins**。

設定精靈在每個介面都會問一次要不要先詢問；腳本裡用 `kt setup --approvals ask|free` 回答。
答案適用於整個 KT：

- **先詢問**：對之後開始的工作階段生效。
- **永遠不再詢問**：立刻對所有生物生效，包括正在執行的，以及自己的設定裡寫了 `permgate`
  的；正在等回答的呼叫也會放行。每個問題上都有這個選項，設定裡也有按鈕。想再被詢問，請在
  設定裡選回來，或在某隻生物上開啟 `permgate`。

啟用帳號時，一般使用者在自己生物的問題上選「永遠不再詢問」，只對該使用者自己的生物有效。答案存在
設定目錄的 `approvals.json`。

## 怎麼加子代理？

```yaml
subagents:
  - explore
  - critic
  - name: my_critic
    type: custom
    module: ./subagents/critic.py
    config: CRITIC_CONFIG
    can_modify: true
```

內建：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 這些舊條目會產生警告並被略過；這類工作請用自訂子代理或圖中的生物。

即使沒有 `subagents:` 清單，也會自動加入 `fork`。它用父代理上下文的快照處理範圍明確的側邊任務；`explore` 與 `critic` 仍從新的上下文開始。名為 `fork` 的明確條目會覆寫隱含的 preset。要停用上下文 fork 並拒絕 `/btw` 側邊提問：

```yaml
fork_enabled: false
```

三個檢查型子代理使用 `read`、`glob`、`grep` 與 `tree`，每 12 次模型呼叫、每 40 次工具呼叫提醒一次收尾，沒有上限，不自動壓縮。服務型 preset 使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 與 `tool_call_budget: [75, 100]`。限制與 `/btw` 指令見[子代理指南](sub-agents.md)。

對於純 YAML 專家，使用不帶 `module`/`config` 的 `type: custom`，並把 `SubAgentConfig` 欄位直接寫在條目裡：

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

執行期外掛包、預算與壓縮的完整說明見 [子代理指南](sub-agents.md)。

如果你還在父生物上設定了 `max_iterations`，子代理可以共享這份舊式 turn 預算，也可以拿到一份獨立切片：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # 預設：子代理消耗同一池預算
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # 子代理獲得自己的 5-turn 舊式預算
```

## 怎麼加觸發器？

```yaml
triggers:
  - type: timer
    options: { interval: 300 }
    prompt: "Check for pending tasks."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed; re-plan if needed."
```

內建：`timer`、`context`、`channel`、`custom`、`package`。觸發器觸發時 `prompt` 會塞進 `TriggerEvent.prompt_override`。需要時鐘對齊的 scheduler 時，請把 `SchedulerTrigger` 暴露成 setup 工具，見 [怎麼加工具？](#怎麼加工具) 以及 [reference/builtins](../reference/builtins.md#可安裝的-trigger以-type-trigger-形式暴露為工具) 裡的 `add_schedule`。

## 怎麼設定壓縮？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: gpt-4o-mini
```

壓縮在做什麼請看 [工作階段](sessions.md)。

## 怎麼加自訂 input？

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

內建型別：`cli`、`cli_nonblocking`、`tui`、`none`。音訊/ASR 輸入應設定為 custom 或 package 模組；協定請看 conversational 範例與[自訂模組](custom-modules.md)。

## 怎麼加 named output sink？

當工具或子代理想把東西導到特定頻道 (TTS、Discord、檔案) 時很實用：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # 逐字印出來，適合快速 demo
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

內建輸出型別：`stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。沒有純 `tts` 型別：`console_tts` 與 `dummy_tts` 是出廠的 TTS-shaped 輸出；更完整的 TTS 後端以 custom/package 輸出的形式出貨。

## 怎麼用外掛擋工具？

一個會擋掉危險指令的 lifecycle 外掛：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

外掛類別怎麼寫請看 [外掛](plugins.md)，參考實作在 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

## 怎麼註冊 MCP server？

每隻生物：

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    env: { API_KEY: "${DOCS_API_KEY}" }
```

全域 (`~/.kohakuterrarium/mcp_servers.yaml`) 用同一份 schema。請看 [MCP](mcp.md)。

## 怎麼換工具呼叫格式？

```yaml
tool_format: bracket        # 預設：[/name]@@arg=value\n[name/]
# 或
tool_format: xml            # <name arg="value"></name>
# 或
tool_format: native         # provider 原生的 function calling
```

每種格式的具體樣子看 [生物指南：工具格式](creatures.md)；要做完全自訂的分隔符看 [reference/configuration.md：`tool_format`](../reference/configuration.md)。

## 怎麼選 dynamic 或 static skill mode？

```yaml
tool_doc_mode: standard   # 預設：`info` 框架指令會在需要時才載完整文件
# 或
tool_doc_mode: full    # 完整工具文件直接塞進 system prompt
```

## 怎麼讓生物沒有使用者輸入也能持續運作？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

`none` input 加任何一種觸發器就是標準的 monitor agent 模式。

## 怎麼設執行上限？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

任一條件符合就會停下代理。

## 怎麼接一條確定性的 pipeline 邊？

生物跑在生態瓶裡時，`output_wiring` 會把每一次回合結束變成一個 `creature_output` 事件，直接落到另一隻生物的佇列裡，完全繞過頻道：

```yaml
output_wiring:
  - runner                                   # 簡寫：把輸出送到 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # 模板；{content} 等會被填上
  - { to: root, with_content: false }        # 只是 metadata ping
```

生物不在生態瓶裡時，`output_wiring` 是 no-op。完整條目形狀見 [reference/configuration：輸出接線](../reference/configuration.md#輸出接線)，生態瓶側的視角見 [生態瓶指南：輸出接線](terrariums.md#輸出接線)。

## 怎麼讓多隻生物共用狀態 (不透過生態瓶)？

給它們一樣的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

這兩隻生物現在共用同一份記憶與同一組頻道。當多隻生物跑在同一個程序、又不想搭生態瓶時很方便。

## 怎麼設定歷史搜尋與 embedding？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

詳情看 [歷史搜尋](history-search.md)。

## 怎麼把生物釘在特定工作目錄？

```bash
cd /path/to/project
kt run /path/to/creature
```

執行 `kt run` 時所在的目錄就是工作目錄，會作為 `pwd` 傳進每個工具的 `ToolContext`。已儲存的工作階段用 `kt resume --pwd <path>` 變更。

## 疑難排解

- **環境變數沒展開。** 用 `${VAR}` (有大括號)。`$VAR` 會被當字面字串。
- **子 config「搞丟」了父層的某個工具。** 因為你寫了 `no_inherit: [tools]`。拿掉就會改成延伸。
- **Config 載入成功但工具不見。** 簡寫名稱會去查內建工具目錄，拼錯會靜靜 fall through。跑 `kt info path/to/creature` 檢查。
- **兩個設定互相打架。** CLI 覆寫 (`--llm`) > config > `llm_profiles.yaml` 的 `default_model`。

## 延伸閱讀

- [Reference / configuration](../reference/configuration.md)：每個欄位、型別、預設值。
- [撰寫生物](creatures.md)：資料夾結構與解剖。
- [外掛](plugins.md)、[自訂模組](custom-modules.md)、[MCP](mcp.md)、[歷史搜尋](history-search.md)：特定介面怎麼接。

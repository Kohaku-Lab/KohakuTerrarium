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

如果想全部寫在 config 裡、不要 profile 檔，就用 `model` + `api_key_env` + `base_url`：

```yaml
controller:
  model: gpt-4o
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

### 瀏覽提供者的模型並存成 preset

先在 **設定 → 提供者** 設好金鑰或登入。相容 OpenAI 與 Anthropic 的 backend 從各自設定的端點讀取。Gemini、Codex、Grok、OpenRouter、DeepSeek、MiMo、Qwen 與 OpenCode Go 使用自家服務的目錄與憑證。MiniMax 是內建的 OpenAI 相容提供者。套件可以提供自己的目錄 hook。Qwen（阿里雲 Model Studio）要選擇發出金鑰的區域並儲存它的端點，預設是維吉尼亞；其他區域還需要 Model Studio 的 workspace ID。OpenCode Go 在登入前提供公開目錄，設好 Go 金鑰後提供工作區目錄。OpenRouter 在登入前使用公開目錄，有金鑰時使用依使用者篩選的目錄。

打開 **設定 → 模型 → 瀏覽提供者模型**，選一個提供者，依名稱或模型 ID 搜尋。選擇模型後，在 preset 編輯器檢查上下文與輸出上限，再儲存。已有 preset 的模型會打開那個 preset。打開選擇器、選擇提供者或按 **重新整理** 都只讀取所選的提供者；分頁的目錄一次讀一頁。端點拒絕列出模型時，選擇器會顯示錯誤。已儲存的 preset 留在本機，目錄離線時仍可用完整的 `provider/name` 選用。

在桌面版或網頁版聊天的切換器裡，有使用者 preset 的提供者會先打開 **已儲存的預設**。選 **提供者模型** 可以瀏覽端點。換到另一個支援的提供者時，切換器會保留你剛才的選擇。

自訂的 OpenAI 相容端點（有自己 base URL 的轉送服務，不是官方 OpenAI 目錄）通常只列出模型 ID。對這類 OpenAI 與 Codex 端點，KT 會到 [models.dev](https://models.dev) 查模型原廠的條目：只看第一方提供者，所以 `kimi-k3` 那一列來自 Moonshot，不是閘道的副本。本機伺服器（`localhost`、loopback 或私有位址）會略過，因為它們的上限是自己的。

- 上下文、最大輸出、模態、推理等級與速度以 models.dev 的值優先；它沒有的欄位保留端點的值。
- KT 內建的 preset 優先於兩者：只有 KT 沒有這個模型或它家族的 preset 時，才套用 models.dev 的推理等級與上限。
- 上下文與輸出是原廠的上限；在 preset 編輯器裡可以用 `context=` 選更小的值。
- 草稿沒有自己的速度分組時，fast 與 ultrafast（以 `service_tier` 設定，models.dev 標為實驗性）會成為一個速度分組。
- 每台機器每天最多查一次，並帶上存下的 ETag；連不上時延後再試（10 分鐘，每次加倍，最長一天），手動重新整理在一小時後可以再查。請求不帶任何提供者憑證。連不上時，瀏覽最多等約 30 秒，然後只用端點的值。

已儲存的 preset 以 `provider/name` 識別。目錄建議的名稱和你的 preset 相同時，切換會使用你的 preset 的模型與設定。同一個模型 ID 可以有多個名稱，各有不同的上下文上限或 variation；在 **已儲存的預設** 裡選你要的名稱。選擇新的模型時，**儲存並切換** 會建立 preset。同名而想兩個都保留時，打開 **設定 → 模型 → 新增 → 空白預設**，選同一個提供者，另取名稱並填入目錄裡的模型 ID，再儲存。

刪除自己加入的 provider 時，可以連同它的 preset 一起刪除，也可以保留 preset。保留的 preset 會有標記，使用時會說明它的 provider 已不存在；重新加入同名 provider 後就能繼續使用。使用這種 preset 的工作階段會保留所選的模型，不會自行換成別的模型。

在 `kt-ui` 裡，`/model` 兩者都列出：提供者已儲存的 preset，以及旁邊一組由提供者自己回報的所有模型（例如 `codex · all`）。在那裡選擇模型時，沒有 preset 會先存一個，已有的會更新成提供者目前的上限（那一列寫著 `updates <name>`），然後切換生物。在伺服器上執行的工作階段，列出與儲存的都是伺服器的 preset。

在 `kt-cli` 或 `kt-tui` 裡，打開 `/config`，選 **Browse provider models**，篩選目錄並確認 preset，再用 `/model` 選用。

CLI 也有相同的流程。把 `MODEL_ID` 換成第一個指令列出的 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 透過 Codex OAuth 使用 GPT-6

執行 `kt login codex` 後，可以選 `codex/gpt-6.2-sol`、`codex/gpt-6.2-astra`、`codex/gpt-6.1-sol`、`codex/gpt-6.1-terra`、`codex/gpt-6-sol`、`codex/gpt-6-luna` 或 `codex/gpt-6-astra`。更新的 Codex 模型來自 Codex 模型目錄：預設與可選的推理等級依照目錄（例如 GPT-6.3 Astra 預設 `low`，並提供 `persistent`）；先從目錄的模型清單儲存它，才能以 `codex/<model>` 選用。速度選項（fast/ultrafast）依照 [models.dev](https://models.dev)，那裡標為實驗性；預設是 normal。從目錄得到的模型，`context_window` 是目錄的 `max_context_window` 加上 128K 的 Codex 輸出保留量：872K + 128K = 1M。能不能使用某個模型仍取決於帳戶與開放進度；本機的 preset 不會給你存取權。見 [Codex 模型官方文件](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.1-sol@reasoning=high,speed=fast
```

GPT-6 家族的 preset 以模型完整的 1M 視窗（輸入加輸出）作為 `max_context`，並記錄為 `context_window`。Codex 用戶端自己的 272K/500K 是它的運作上限，這裡不套用；`context=<size>`（例如 `context=872k` 或 `context=272000`）可為 KT 的壓縮門檻選更小的值。GPT-6 preset 提供 low 到 max 的推理等級。這些是訂閱的控制項，和直接使用 OpenAI API 的設定分開。

`sol` 這類別名指向較早的模型；要用新的 preset，請寫明確的 provider/model。

### 透過 Codex OAuth 使用 Daybreak Blue

已開通 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 的帳戶可以直接選用內建的 Codex OAuth preset：

```yaml
controller:
  llm: gpt-daybreak-blue-latest
```

選用前先執行 `kt login codex`。Daybreak 的存取限於依 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 核准的身分、工作區、模型與產品介面。Daybreak Blue 這個別名指向 `gpt-5.6-sol`，所以提供者的回應可能顯示那個模型名稱。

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

`web_search` 預設使用不需金鑰的 DuckDuckGo。要用 Codex 訂閱的託管搜尋，先執行 `kt login codex`，再設定 `backend: codex`，或用 `/module set web_search backend codex`；這和生物的主模型無關。要用 DeepSeek，先執行 `kt config key set deepseek`，再選 `backend: deepseek_api` 使用不綁模型的 Search API。舊的 `backend: deepseek` 使用 Responses，預設模型是 `deepseek-v4-pro`；存下的 Flash 選項仍可讀取，但會回傳改用其他模型的提示，因為 Flash 不執行 Responses 搜尋。設定 `fallback: duckduckgo` 時，提供者暫時失敗會退回 DuckDuckGo；驗證與餘額錯誤不會。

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

用 `/module set web_search backend deepseek_api` 與 `/module set web_fetch backend deepseek` 切換執行中的生物。網頁版與桌面版：

- **工作階段設定 → 工具與外掛**：編輯所選生物目前的設定。修改會自動儲存，套用到之後的呼叫，儲存與恢復後仍在。
- **全域設定 → 工具與外掛**：設定新的 Studio 工作階段的預設值，包括生態瓶成員與在 laboratory worker 上建立的工作階段。生物明確寫出的選項與外掛開關優先。

全域預設值不會改變已存在、恢復或複製的工作階段。工作階段的修改只更新所選生物與寫出的欄位。預設值只設定已有的元件，不會加入工具或安裝外掛。全域目錄列出可設定的內建工具與找到的外掛；工作階段設定還包含已載入的可設定自訂工具。

預設值存在 `~/.kohakuterrarium/module-defaults.json`（設定了 `KT_CONFIG_DIR` 時在該目錄下）。啟用管理權杖時，儲存全域設定需要它。Textual TUI 按 **F2 → Tools**，選工具後按 **Save**。Rich CLI 也可以用 `/module edit web_search` 與 `/module edit web_fetch`。

搜尋接受 `max_results`（1–50）、`need_content` 與選用的 `ori_question`（1–128 個字元）；選用的 `localization` 是 IP 位址，不是地區碼。擷取接受 `max_length`（1–100000），預設 backend 是 `auto`（一串擷取器）。設定 `fallback: auto` 時，DeepSeek 暫時失敗後會改用這一串；政策拒絕與找不到頁面不會觸發。

直連請求總時限 30 秒，最多三次嘗試，並在程序內依端點限速；其他程序共用帳戶的遠端額度。搜尋與擷取依成功且有結果的請求計費，見 [DeepSeek 說明](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 搜尋的模型可以單獨選擇，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.1-sol
```

可選的還有 `gpt-6-sol`、`gpt-6-luna`、`gpt-6-astra` 與 5.x 的模型，預設是 `gpt-5.6-luna`。

自訂（本機模組）：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

套件（來自已安裝套件的 `kohaku.yaml`）：

```yaml
tools:
  - name: kql
    type: package
```

協定請看[自訂模組](custom-modules.md)。

提供者自己的工具也可能自動出現。例如使用 Codex 的生物會自動加入 `image_gen`，除非你不要它：

```yaml
disable_provider_tools:
  - image_gen
```

想保留工具而改它的選項，就在 `tools:` 裡明確寫出它；明確的條目優先於自動加入的。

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
    options:
      budget_inherit: true
```

內建：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 這些舊條目會產生警告並被略過；這類工作請用自訂子代理或圖中的生物。

即使沒有 `subagents:` 清單，也會自動加入 `fork`。它用父代理上下文的快照處理範圍明確的側邊任務；`explore` 與 `critic` 從新的上下文開始。名為 `fork` 的明確條目會覆寫隱含的 preset。要停用上下文 fork 並拒絕 `/btw` 側邊提問：

```yaml
fork_enabled: false
```

三個檢查型子代理使用 `read`、`glob`、`grep` 與 `tree`，每 12 次模型呼叫、每 40 次工具呼叫提醒一次收尾，沒有上限，不自動壓縮。`fork` 透過獨立的 provider 實例沿用父代理的模型；無法建立另一個實例的 provider 會被拒絕。服務型 preset 使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 與 `tool_call_budget: [75, 100]`。限制與 `/btw` 的打開、繼續、停止指令見[子代理指南](sub-agents.md)。`/fork` 是另一回事：它複製工作階段。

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

執行期外掛包、預算與壓縮的完整說明見[子代理指南](sub-agents.md)。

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
      budget_allocation: 5      # 子代理獲得自己的 5-turn 預算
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

## 怎麼選擇生物會掃描哪些 skill 目錄？

在建立代理的主機上建立 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。例如，多數生物只用 KT 的 skill，但讓工作用的生物也使用為其他工具安裝的 skill：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

每個範圍取第一個明確寫出的清單：先看生物的套件參照，再看最近的、來自套件的 `base_config` 祖先，最後看 `default`。如果 `reviewer` 繼承自 `work`，它會掃描三個使用者目錄，不掃描任何專案目錄。Studio 的工作區目錄與開關使用 `default`，不看個別生物的條目。

| 來源 | 使用者（home） | 專案（工作目錄） |
| --- | --- | --- |
| `kt` | `.kohakuterrarium/skills` | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

沒有符合的清單時，三個來源都會掃描。清單只選擇目錄，不決定優先順序：同名時表格裡較下面的列優先，專案的 skill 覆蓋使用者的。套件參照要寫得和 `child_models` 一樣精確，包括 `"@/creatures/work"` 這類本機專案參照。恢復時重建代理，它的 registry 使用目前的設定；恢復的 system 訊息仍可能列出先前找到的 skill，要新的索引請開新的工作階段。這不限制檔案系統的存取，也不影響 `prompts/skills` 或套件 skill 的 `skills:` 宣告。

只檢查符合的條目是否寫了不存在的範圍或來源。檔案無法解析，或需要的條目不合規則時，代理會記錄警告並以空的 skill registry 繼續。Studio 目錄會顯示錯誤，不會列出未選目錄裡的 skill。

## 怎麼選 dynamic 或 static skill mode？

```yaml
tool_doc_mode: standard   # 預設：需要時用 `info` 載入完整文件
# 或
tool_doc_mode: full       # 每個工具的用法直接放進 prompt
```

程序性的 skill 是另一層。套件的 skill 預設停用，用名稱（或 `"*"` 代表所有套件 skill）打開：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

之後使用者可以在執行中用 `/skill ...` 管理找到的 skill；模型則用 `skill` 工具：`skill()` 瀏覽，`skill(query=...)` 搜尋名稱與說明，`skill(name=..., arguments=...)` 使用。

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

如果你要的是「整棵代理樹一共只有 N 次 LLM 呼叫」，用共享的次數預算：

```yaml
max_iterations: 30
```

這份預算由父 controller 使用；`budget_inherit: true` 的子代理預設也從同一份扣。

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
- **提供者原生的工具沒出現。** 確認 backend 在 `provider_native_tools` 裡列出它，而且你沒有用 `disable_provider_tools` 關掉。
- **換模型時不確定會換到哪一個。** 用完整的 `provider/name`（`/model codex/gpt-6-sol`、`/model openai/gpt-5.4`）。
- **兩個設定互相打架。** CLI 覆寫 (`--llm`) > config > `llm_profiles.yaml` 的 `default_model`。

## 延伸閱讀

- [Reference / configuration](../reference/configuration.md)：每個欄位、型別、預設值。
- [撰寫生物](creatures.md)：資料夾結構與解剖。
- [外掛](plugins.md)、[自訂模組](custom-modules.md)、[MCP](mcp.md)、[歷史搜尋](history-search.md)：特定介面怎麼接。

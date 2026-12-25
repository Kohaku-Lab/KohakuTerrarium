---
title: 設定檔
summary: 生物的設定檔怎麼寫：換模型、加工具、sub-agent、觸發器、外掛，以及從另一隻生物改起。
tags:
  - guides
  - config
  - creature
---

# 設定檔

這一頁依你想做的事，說明生物的設定檔怎麼寫。

設定檔用 YAML 寫（JSON 和 TOML 也可以）。這裡只講常用的，每個欄位的說明在[設定檔參考](../reference/configuration.md)。

先看過[做一隻生物](creatures.md)會更容易懂；想知道各部分怎麼合在一起，見[組合 agent](../concepts/foundations/composing-an-agent.md)。

任何地方都可以用環境變數：`${VAR}` 或 `${VAR:default}`。

## 怎麼換 model？

連接供應商、金鑰和預設模型，見[模型與金鑰](models-and-keys.md)。只給一隻生物換，寫在它的設定裡：

寫 `kt model list` 列出的模型（用 `kt config llm add` 新增）：

```yaml
controller:
  llm: codex/gpt-6.2-sol
  reasoning_effort: high
```

也可以同時選模型的選項，例如推理強度（`reasoning`）、速度（`speed`）；有哪些見[內建功能參考](../reference/builtins.md#variation-groups)：

```yaml
controller:
  llm: anthropic/claude-opus-5.6@reasoning=xhigh
  # 或者分開寫
  variation_selections:
    reasoning: xhigh
```

`reasoning_effort: xhigh` 則不論用哪個模型都這樣設定。模型沒有這一級時，用最接近、比較低的那一級。在對話裡選的（例如 `/model anthropic/claude-opus-5.6@reasoning=low`）優先於兩者。

每個供應商的寫法不同，要自己寫進請求裡，見[設定檔參考：供應商專屬的 `extra_body`](../reference/configuration.md#provider-專屬-extra_body-說明)。

或只在這一次執行時換：

```bash
kt run path/to/creature --llm codex/gpt-6.2-sol
```

想全部寫在設定檔裡，用 `model`、`api_key_env` 和 `base_url`：

```yaml
controller:
  model: gpt-6.2-sol
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

<a id="瀏覽供應商的模型並加入"></a>

### 看供應商有哪些模型，並加入

先在 **設定 → 供應商** 設定金鑰或登入。之後 KT 向供應商讀取它有哪些模型：自己加的相容 OpenAI 或 Anthropic 的供應商，從你填的位址讀；Gemini、Codex、Grok、OpenRouter、DeepSeek、MiMo、Qwen 和 OpenCode Go 從各自的服務讀。Qwen（阿里雲 Model Studio）要選發出金鑰的區域，預設是維吉尼亞，其他區域還要填 Model Studio 的 workspace ID。OpenRouter 和 OpenCode Go 沒有金鑰也看得到公開的清單。

**設定 → 模型** 最上面是預設模型和壓縮用的模型，接著是每個供應商的模型；還沒有金鑰或登入的排在下面。按 **新增模型**（或供應商旁邊的 **+**），點一個模型就會加入並打開。供應商不肯列出模型時會說明，仍然可以用 **自行填寫** 加入。加入的模型存在這裡，供應商連不上時也還在。

打開一個模型，可以改它平常的推理、速度、快取、context 長度和輸出，改了馬上儲存，用到它的地方都會跟著變。改過的內建模型標示 **已修改**；你沒改的部分，會繼續隨新版的 KT 更新。在 **…** 選單按 **恢復原樣** 就回到原來的設定。**所有設定** 裡有其他欄位、選項和 `extra_body`。

預設模型可以有自己的推理、速度和 context 長度，優先於那個模型平常的設定。在 **設定 → 模型 → 預設模型** 選，或在對話的模型選單勾 **新的生物也用它**，或在終端機寫 `kt model default openai/gpt-6.2-sol@reasoning=high,context=200k`。

在這台電腦或家中網路裡的供應商（例如 Ollama）不需要金鑰。別處的伺服器不需要金鑰時，在 **設定 → 供應商** 按 **設定金鑰 → 不需要金鑰**。

在聊天裡換模型時，選供應商會先看到 **KT 裡的模型**：你加入的和 KT 推薦的，其他的在「顯示更多」裡。選 **供應商模型** 看供應商的完整清單；在 KT 裡搜尋不到時，也會自動去那裡找。

自己加的相容 OpenAI 的供應商（例如轉送服務）通常只說得出模型的名稱。這時 KT 會到 [models.dev](https://models.dev) 查那個模型原廠的資料，例如 `kimi-k3` 查的是 Moonshot 的。在這台電腦或家中網路裡的伺服器不查，因為它們的上限由自己決定。

- context、最大輸出、能不能看圖、推理強度和速度，以 models.dev 為準；它沒有的，用供應商說的。
- KT 內建的模型優先於兩者。
- context 和輸出是原廠的上限；在模型的頁面可以用 `context=` 選小一點的。
- 有 fast 或 ultrafast（models.dev 標為實驗性）的模型，會多出速度的選項。
- 每台電腦每天最多查一次；連不上時等一會兒再試，最長隔一天，手動重新整理在一小時後可以再查。請求裡沒有你的金鑰。連不上時最多等 30 秒，然後只用供應商說的。

模型用 `provider/name` 分辨。同一個模型可以用不同的名稱加入好幾次，各有不同的 context 上限或選項。供應商清單裡的名稱和你已經有的相同時，會用你的那一個。想兩個都留著，在 **設定 → 模型 → 新增模型 → 自行填寫** 選同一個供應商，另外取一個名稱，填入模型 ID。

刪除自己加的供應商時，可以一起刪除它的模型，也可以留著。留著的會有標記，用到時會說明供應商已經不在；加回同名的供應商就又能用。正在用它的對話不會自己換成別的模型。

在 ktui 裡，`/model` 列出 KT 裡的模型，旁邊另有一組供應商自己的完整清單（例如 `codex · all`）。在那裡選了 KT 沒有的，會先加入；已經有的會更新成供應商現在的上限（那一列寫著 `updates <name>`），然後換過去。對話在伺服器上執行時，看到的是伺服器的模型。

只想加入、不想換過去時，打開 `/config`，選 **瀏覽供應商模型**。

用命令列也可以。把 `MODEL_ID` 換成第一個指令列出的 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 用 ChatGPT 登入使用 GPT 模型

執行 `kt login codex` 之後，KT 用 `codex/gpt-6.2-sol`，免費帳號則用 `codex/gpt-6-luna`。`codex/gpt-6.3-astra` 最強，`codex/gpt-6.1-terra` 和 `codex/gpt-6-luna` 比較省額度。能用哪些看你的方案，見 [Codex 模型官方文件](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.2-sol@reasoning=high,speed=fast
```

這些模型的 `max_context` 是完整的 1M（輸入加輸出）。Codex 自己的程式用比較小的數字，那是它的選擇；想早一點壓縮，用 `context=<size>`（例如 `context=272000`）。

帳號能用的其他模型，從模型清單加入後寫成 `codex/<model>`。推理強度依照 Codex 的清單，速度選項依照 [models.dev](https://models.dev)。

### 用 ChatGPT 登入使用 Daybreak Blue

帳號已經開通 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 時，直接寫它的名稱；在清單裡它在「更多」下面：

```yaml
controller:
  llm: codex/gpt-daybreak-blue-latest
```

只有通過 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 核准的帳號能用。回答裡可能會出現它背後的模型名稱。

<a id="怎麼繼承-ootb-生物"></a>

## 怎麼從現成的生物改起？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh     # 模型沒有這一級時，用低一點的
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

單一的值用你寫的；`controller`、`input`、`output` 只換掉你寫到的欄位；清單加在一起，`name` 相同的用你寫的。想整個換掉清單：

```yaml
no_inherit: [tools, subagents]
```

## 怎麼加工具？

內建工具只要寫名稱：

```yaml
tools:
  - bash
  - read
  - web_search
```

要改它的選項：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 預設用 DuckDuckGo，不需要金鑰。要用 Codex 訂閱的搜尋，先執行 `kt login codex`，再設定 `backend: codex`，或用 `/module set web_search backend codex`；生物本身用什麼模型都可以。要用 DeepSeek，先執行 `kt config key set deepseek`，再設定 `backend: deepseek_api`。以前的 `backend: deepseek` 也還能用，預設模型是 `deepseek-v4-pro`；Flash 不能搜尋，選了它會提示你換一個。加上 `fallback: duckduckgo`，供應商暫時出錯時會改用 DuckDuckGo；金鑰不對或餘額不足時不會。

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

執行中的生物，用 `/module set web_search backend deepseek_api` 和 `/module set web_fetch backend deepseek` 切換。在網頁和桌面應用程式：

- 對話的 **設定 → 工具與外掛**：只改這隻生物。改了自動儲存，下一次呼叫就用新的，恢復後也還在。
- 左下的 **設定 → 工具與外掛**：之後新開的對話都用這些，包括生態瓶裡和其他電腦上的生物。生物的設定檔裡寫明的優先。

改預設值不影響已經有的對話。它只改已經有的工具和外掛的選項，不會加入新的。

預設值存在 `~/.kohakuterrarium/module-defaults.json`（設定了 `KT_CONFIG_DIR` 時在那個資料夾）。有管理員 token 時，要有它才能改。在 ktui 裡，`/settings` → **工具** 列出生物的工具，在其中一個上按 `enter` 打開選項；`/module edit web_search` 則用你的編輯器打開。

DeepSeek 的搜尋可以設定 `max_results`（1–50）、`need_content`、`ori_question`（1–128 個字）和 `localization`（一個 IP 位址，不是地區代碼）。讀網頁可以設定 `max_length`（1–100000），預設的 `auto` 會依序試好幾種方法。設定 `fallback: auto` 時，DeepSeek 暫時失敗會改用這些方法；拒絕提供或找不到頁面時不會。

每次最多等 30 秒，最多試三次。搜尋和讀網頁都是成功而且有結果才計費，見 [DeepSeek 說明](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 搜尋用的模型可以另外選，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.2-sol
```

也可以用 `gpt-6.3-astra`、`gpt-6.1-terra` 和預設的 `gpt-6-luna`。寫了較早的模型時，會用接替它的新模型。

自己寫的工具：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

套件裡的工具（寫在套件的 `kohaku.yaml`）：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: kql
    type: package
```

怎麼寫一個工具，見[自訂模組](custom-modules.md)。

有些供應商自己帶著工具，例如用 ChatGPT 或 Grok 訂閱的生物會有 `image_gen`。不想要的話：

```yaml
disable_provider_tools:
  - image_gen
```

想留著但改它的選項，就在 `tools:` 裡寫出它，以你寫的為準。

用其他供應商的生物，把這個工具寫進去也能畫圖：

```yaml
tools:
  - image_gen
```

由哪個模型畫，跟選對話的模型一樣：網頁在「設定」→「模型」→「圖片用的模型」，單一對話在模型選單的「圖片」。如果這隻生物一定要用某一個，就寫在設定裡：

```yaml
tools:
  - name: image_gen
    options:
      model: gemini/gemini-nano-banana-3
      last_pictures: 2   # 選用；不寫就由生物每次自己決定
```

### 改東西前先詢問

在新安裝的 KT 裡，有人看著的對話，生物改東西之前會先問你。這是外掛 [`permgate`](../reference/builtin-plugins.md#permgate) 做的。怎麼打開或關掉、怎麼回答、哪些工具不會問，見[改東西前先詢問](asking-before-changes.md)。

## 怎麼加 sub-agent？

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

內建的有：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 已經沒有了，寫了會警告並略過；這類工作請自己寫 sub-agent，或在關係圖裡加一隻生物。

`fork` 不用寫也會有。它帶著到目前為止的對話，去做一件範圍明確的事；`explore` 和 `critic` 則從頭開始，不知道之前的對話。自己寫了名為 `fork` 的，就用你的。不想要 `fork`，也不想要 `/btw`：

```yaml
fork_enabled: false
```

`explore`、`critic` 和 `fork` 只能看，用 `read`、`glob`、`grep` 和 `tree`。每 12 次模型呼叫或 40 次工具呼叫會提醒它收尾，但沒有上限，也不會自動壓縮。`fork` 用和生物一樣的模型。其他的會自動壓縮，上限是 `turn_budget: [40, 60]` 和 `tool_call_budget: [75, 100]`。怎麼改、`/btw` 怎麼用，見[sub-agent](sub-agents.md)。`/fork` 是另一回事：它複製整個對話。

只用設定檔、不寫程式也可以做一個 sub-agent：寫 `type: custom`，不寫 `module` 和 `config`，把 `SubAgentConfig` 的欄位直接寫在這裡：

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

外掛、額度和壓縮的完整說明，見[sub-agent](sub-agents.md)。

生物設定了 `max_iterations` 時，sub-agent 可以從同一份裡扣，也可以有自己的一份：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # 預設：和生物用同一份
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # 自己有 5 次
```

## 怎麼加觸發器？

```yaml
triggers:
  - type: timer
    options: { interval: 300 }
    prompt: "Check for pending tasks."
  - type: schedule
    options: { daily_at: "09:00" }
    prompt: "Say what is planned for today."
  - type: schedule
    options: { daily_at: "17:00", days: [mon, thu] }   # 或 days: [5, last]
    prompt: "Write down what is still open."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed; re-plan if needed."
```

可以用的種類：`timer`、`schedule`、`context`、`channel`、`custom`、`package`。觸發時，`prompt` 的內容會送給生物。`schedule` 按鐘點觸發：`daily_at`、`hourly_at` 或 `every_minutes`。加上 `days` 就只在某幾天觸發：星期（`mon` 到 `sun`）、日期（`1` 到 `31`）和 `last`（當月最後一天）。沒有那一天的月份，就在當月最後一天觸發，所以 `31` 在四月是 30 日，在二月是月底。要讓生物自己訂時間，給它 `add_schedule` 工具，見[怎麼加工具？](#怎麼加工具)和[內建功能參考](../reference/builtins.md#可安裝的-trigger以-type-trigger-形式暴露為工具)。

## 怎麼設定壓縮？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna
```

壓縮做了什麼，見[對話](sessions.md)。

<a id="怎麼加自訂-input"></a>

## 怎麼加自己的輸入？

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

內建的有 `cli`、`cli_nonblocking`、`tui`、`none`。語音輸入要自己寫，或用套件裡的；寫法見[自訂模組](custom-modules.md)和範例 conversational。

<a id="怎麼加-named-output-sink"></a>

## 怎麼把輸出送到別的地方？

讓工具或 sub-agent 把內容送到特定的地方，例如語音、Discord 或檔案：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # 一個字一個字印出來，方便試試看
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

內建的有 `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。`console_tts` 和 `dummy_tts` 不會真的發出聲音；要有聲音，請自己寫，或用套件裡的。

<a id="怎麼用外掛擋工具"></a>

## 怎麼用外掛擋下某些工具呼叫？

例如擋下危險的指令：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

外掛怎麼寫，見[外掛](plugins.md)；完整的例子在 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

<a id="怎麼註冊-mcp-server"></a>

## 怎麼加 MCP 伺服器？

只給一隻生物：

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    headers: { Authorization: "Bearer ${DOCS_API_KEY}" }
```

給所有生物：寫在 `~/.kohakuterrarium/mcp_servers.yaml`，格式相同。見 [MCP](mcp.md)。

<a id="怎麼換工具呼叫格式"></a>

## 怎麼換工具呼叫的格式？

```yaml
tool_format: bracket        # [/name]@@arg=value\n[name/]
# 或
tool_format: xml            # <name arg="value"></name>
# 或
tool_format: native         # 供應商自己的工具呼叫
```

每種格式長什麼樣子，見[做一隻生物](creatures.md)；自己定義格式，見[設定檔參考：`tool_format`](../reference/configuration.md)。

<a id="怎麼選擇生物會掃描哪些-skill-目錄"></a>

## 怎麼選擇從哪些資料夾找 skill？

寫在執行生物的那台電腦上的 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。例如大多數生物只用 KT 的 skill，工作用的那一隻也用為其他程式安裝的：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

KT 先找這隻生物自己的那一項，再找它從哪隻套件裡的生物改來，最後用 `default`。使用者和專案分開找，各用第一個有寫的。例如 `reviewer` 從 `work` 改來，就會看使用者的三個資料夾，不看專案的。Studio 裡的清單一律用 `default`。

| 來源 | 使用者（home） | 專案（工作資料夾） |
| --- | --- | --- |
| `kt` | `.kohakuterrarium/skills` | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

都沒有寫時，三個來源都會看。名稱相同時，表格裡下面的優先，專案的優先於使用者的。生物要寫完整的名稱，例如 `"@/creatures/work"`。改了之後要開新對話，清單才會更新。這只決定從哪裡找 skill，不影響生物讀得到哪些檔案，也不影響套件裡的 skill。

檔案寫錯時，生物還是會啟動，但沒有 skill，並在 log 裡寫一筆警告。Studio 會顯示錯誤。

## 提示詞裡放多少工具說明？

```yaml
tool_doc_mode: standard   # 預設：需要時用 `info` 讀完整說明
# 或
tool_doc_mode: full       # 每個工具的用法都寫進提示詞
```

skill 要另外打開。套件裡的 skill 預設不打開，寫名稱就會打開，`"*"` 是全部：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

執行中，你可以用 `/skill ...` 打開或關掉；生物用 `skill` 工具：`skill()` 列出，`skill(query=...)` 搜尋，`skill(name=..., arguments=...)` 使用。

<a id="怎麼讓生物沒有使用者輸入也能持續運作"></a>

## 怎麼讓生物不用等人說話，自己做事？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

輸入設為 `none`，再加上任何一種觸發器，就能做成定時檢查或監看的生物。

<a id="怎麼設執行上限"></a>

## 怎麼讓它到了某個時候就停？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

符合任何一項就會停止。

想限制生物和 sub-agent 合起來呼叫模型幾次，用共用的額度：

```yaml
max_iterations: 30
```

生物和寫了 `budget_inherit: true` 的 sub-agent（預設）都從這一份扣。

<a id="怎麼接一條確定性的-pipeline-邊"></a>

## 怎麼讓一隻的結果一定送到另一隻？

在生態瓶裡，`output_wiring` 會在每一輪結束時，把這隻生物的輸出直接送給另一隻，不經過頻道，也不用靠模型記得傳：

```yaml
output_wiring:
  - runner                                   # 只寫名稱：把輸出送給 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # {content} 會換成輸出的內容
  - { to: root, with_content: false }        # 只是 metadata ping
```

不在生態瓶裡時，它沒有作用。所有寫法見[設定檔參考：輸出接線](../reference/configuration.md#輸出接線)，怎麼用在團隊裡，見[生態瓶](terrariums.md#輸出接線)。

<a id="怎麼讓多隻生物共用狀態-不透過生態瓶"></a>

## 怎麼讓好幾隻生物共用記憶（不用生態瓶）？

寫相同的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

在同一個程式裡用 `Agent.build` 建立的這兩隻，現在共用記憶和頻道。

<a id="怎麼設定歷史搜尋與-embedding"></a>

## 怎麼設定歷史搜尋？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

見[歷史搜尋](history-search.md)。

<a id="怎麼把生物釘在特定工作目錄"></a>

## 怎麼選擇工作資料夾？

```bash
cd /path/to/project
kt run /path/to/creature
```

就是執行 `kt run` 時所在的資料夾，每個工具都從那裡算起。存下的對話要換，用 `kt resume --pwd <path>`。

## 疑難排解

- **環境變數沒有換成值。** 要寫 `${VAR}`，有大括號；`$VAR` 只是一般的文字。
- **少了原來那隻生物的某個工具。** 你寫了 `no_inherit: [tools]`，拿掉它就會加在一起。
- **設定讀得進來，但少了某個工具。** KT 不認識的工具會略過，並在 log 裡警告。`kt doctor path/to/creature` 會指出是哪一個。
- **供應商自己的工具沒有出現。** 看看供應商的 `provider_native_tools` 有沒有列出它，以及你有沒有把它寫在 `disable_provider_tools`。
- **不確定會換到哪個模型。** 寫完整的 `provider/name`（`/model codex/gpt-6.2-sol`、`/model openai/gpt-6.2-sol`）。
- **好幾個地方都寫了模型。** 先用 `--llm`，再看生物的設定，最後是 `llm_profiles.yaml` 的 `default_model`。

## 延伸閱讀

- [設定檔參考](../reference/configuration.md)：每個欄位、類型和預設值。
- [做一隻生物](creatures.md)：資料夾裡有什麼。
- [外掛](plugins.md)、[自訂模組](custom-modules.md)、[MCP](mcp.md)、[歷史搜尋](history-search.md)。

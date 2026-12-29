---
title: 照要做的事找設定
summary: 生物設定檔裡的「怎麼……？」：換模型、加工具、sub-agent 或觸發器、設上限、讓它在伺服器上工作、把生物串起來。
tags:
  - guides
  - config
  - creature
---

# 設定檔

找到你想改的那件事，把那幾行抄過去。全部寫在生物的 `config.yaml` 裡（JSON 和 TOML 也行）；生物資料夾裡有什麼看[做一隻生物](creatures.md)，每個欄位的型別和預設值看[設定檔參考](../reference/configuration.md)。

| | |
|---|---|
| **用什麼思考** | [模型](#怎麼換模型)、[壓縮](#怎麼設定壓縮)、[工具呼叫格式](#怎麼換工具呼叫的格式) |
| **能做什麼** | [工具](#怎麼加工具)、[sub-agent](#怎麼加-sub-agent)、[MCP 伺服器](#怎麼加-mcp-伺服器)、[skill](#怎麼選擇從哪些資料夾找-skill)、[外掛](#怎麼用外掛擋下某些工具呼叫) |
| **什麼時候跑** | [觸發器](#怎麼加觸發器)、[沒人講話也跑](#怎麼讓生物不用等人講話自己做事)、[輸入](#怎麼加自己的輸入)、[輸出](#怎麼把輸出送到別的地方) |
| **做到什麼程度** | [輪數和時間](#怎麼讓它到某個時候就停)、[花費](#怎麼用美元設上限)、[先問你](#改東西前先問你) |
| **在哪裡工作** | [伺服器或容器](#怎麼讓它在伺服器上工作)、[某個資料夾](#怎麼選工作資料夾) |
| **跟別人一起** | [拿另一隻來改](#怎麼拿現成的生物改)、[把回答交下去](#怎麼讓一隻的結果一定送到另一隻) |

任何地方都能用 `${VAR}` 或 `${VAR:default}` 從環境變數帶值。生物用的金鑰或密碼最好這樣給：你在 KT 裡替它輸入一次的值存在金鑰庫裡，紀錄檔裡永遠看不到。

## 怎麼換模型？

接供應商、金鑰和預設模型看[模型與金鑰](models-and-keys.md)。只換一隻生物，寫在它的設定：

寫 `kt model list` 列出的模型（用 `kt config llm add` 加）：

```yaml
controller:
  llm: codex/gpt-6.2-sol
  reasoning_effort: high
```

也能同時選模型的選項，例如推理強度（`reasoning`）、速度（`speed`）；有哪些看[內建功能參考](../reference/builtins.md#variation-groups)：

```yaml
controller:
  llm: anthropic/claude-opus-5.6@reasoning=xhigh
  # 或者分開寫
  variation_selections:
    reasoning: xhigh
```

`reasoning_effort: xhigh` 則不管哪個模型都這樣設。模型沒有這一級時用最接近、較低的一級。在對話裡選的（例如 `/model anthropic/claude-opus-5.6@reasoning=low`）優先於兩者。

送給供應商的請求裡，推理強度放在哪個欄位各家不同。要自己手動寫的話，看[設定檔參考：供應商專屬的 `extra_body`](../reference/configuration.md#provider-專屬-extra_body-說明)。

或只在這一次執行換：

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

### 看供應商有哪些模型、加進來

先在「設定」→ **供應商**設金鑰或登入。之後 KT 用你的金鑰向那個服務讀模型清單。Qwen（阿里雲 Model Studio）要選發金鑰的區域並存下它的位址，預設維吉尼亞，其他區域還要填 Model Studio 的 workspace ID。OpenRouter 和 OpenCode Go 還沒有金鑰時也看得到公開清單。

「設定」→ **模型**最上面是預設模型和壓縮用的模型，接著每個供應商的模型；還沒金鑰或登入的排下面。按**新增模型**（或供應商旁的 **+**）點一個模型就加入並打開；KT 裡已經有的只會打開。打開清單、換供應商或按**重新整理**，只會讀你選的那一家，清單分頁的一次抓一頁。供應商不肯列時會說，仍能用**自行填寫**加。加的模型存在這裡，供應商連不上時也在。

打開一個模型能改它平常的推理、速度、快取、context 長度和輸出，改了立刻存，用到的地方都跟著變。改過的內建模型標**已修改**；你沒改的部分繼續隨新版 KT 更新。**…** 選單按**恢復原樣**回原設定。**所有設定**裡有其他欄位、選項和 `extra_body`。

預設模型能有自己的推理、速度、context 長度，優先於那模型平常設定。在「設定」→ **模型** → **預設模型**選，或在對話的模型選單勾**新的生物也用它**，或終端機打 `kt model default openai/gpt-6.2-sol@reasoning=high,context=200k`。

這台電腦或家中網路的供應商（例如 Ollama）不要金鑰。別處伺服器不要金鑰時，在「設定」→ **供應商**按**設定金鑰 → 不需要金鑰**。

聊天裡換模型時，選供應商先看到 **KT 裡的模型**：你加的和 KT 推薦的，其他收在「顯示更多」。選**供應商模型**看供應商完整清單；KT 裡搜不到時也自動去那裡找。換到另一個也支援的供應商時，你自己選過的選項會保留。讀不到供應商清單時，你的模型照樣看得到。

自己加的相容 OpenAI 供應商（例如轉送服務）通常只講得出模型名稱；用自己位址的 OpenAI、Codex 轉送服務也一樣。這時 KT 到 [models.dev](https://models.dev) 查那個模型原廠的資料，例如 `kimi-k3` 查 Moonshot 的，不看轉賣平台的。本機或家中網路的伺服器不查，上限由它自己決定。

- context、最大輸出、看不看圖、推理強度和速度以 models.dev 為準；它沒有的用供應商說的。
- KT 內建的模型和模型系列優先於兩者，models.dev 的推理強度和上限只用在 KT 沒有的。
- context 和輸出是原廠上限；模型頁面能用 `context=` 選小一點。
- 有 fast 或 ultrafast（models.dev 標實驗性）的模型多出速度選項。
- 每台電腦每天最多查一次。連不上時 10 分鐘後再試，之後每次間隔加倍，最久一天；手動重新整理的話一小時後就能再查。請求裡沒有你的金鑰。連不上時最多等 30 秒，然後只用供應商說的。

模型用 `provider/name` 分辨。同一個模型能用不同名稱加好幾次，各有不同 context 上限或選項。供應商清單的名稱和你已有的一樣時用你的。在 **KT 裡的模型**選你要的那個名稱；從供應商清單選一個新的，按**儲存並切換**就加進來。名稱撞在一起但兩個都想留的話，到「設定」→ **模型** → **新增模型** → **自行填寫**選同一供應商，取另一個名稱，填清單上的模型 ID。

刪自己加的供應商時可以連模型一起刪或留著。留著的有標記，用到時說供應商不在了；加回同名供應商又能用。正在用的對話不會自己換別的模型。

ktui 裡 `/model` 列 KT 裡的模型，旁邊另有一組供應商完整清單（例如 `codex · all`）。在那裡選了 KT 沒有的會先加；已有的更新成供應商現在的上限（那列寫 `updates <name>`）然後換過去。對話跑在伺服器上時看到的是伺服器的模型。

只想加不想換時打開 `/config`，選**瀏覽供應商模型**。

命令列也行。把 `MODEL_ID` 換成第一個指令列出的 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 用 ChatGPT 登入使用 GPT 模型

跑 `kt login codex` 後 KT 用 `codex/gpt-6.2-sol`，免費帳號用 `codex/gpt-6-luna`。`codex/gpt-6.3-astra` 最強，`codex/gpt-6.1-terra`、`codex/gpt-6-luna` 比較省額度。能用哪些看方案，見 [Codex 模型官方文件](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.2-sol@reasoning=high,speed=fast
```

這些模型的 `max_context` 是完整 1M（輸入加輸出）。Codex 自己程式用較小數字是它的選擇；想早一點壓縮用 `context=<size>`（例如 `context=272000`）。

帳號能用的其他模型，從清單加入後寫 `codex/<model>`。推理強度照 Codex 清單，速度選項照 [models.dev](https://models.dev)。

### 用 ChatGPT 登入使用 Daybreak Blue

帳號已開通 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 時直接寫名稱；清單裡它在「更多」下面：

```yaml
controller:
  llm: codex/gpt-daybreak-blue-latest
```

只有通過 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 核准的身分、workspace、模型和產品能用。回答裡可能出現它背後的模型名稱。

<a id="怎麼繼承-ootb-生物"></a>

## 怎麼拿現成的生物改？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh     # 模型沒有這一級時用低一點的
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

單一值用你的；`controller`、`input`、`output` 只換你寫的欄位；清單相加、`name` 同的用你的。想整個換掉清單：

```yaml
no_inherit: [tools, subagents]
```

## 怎麼加工具？

內建工具寫名稱就好：

```yaml
tools:
  - bash
  - read
  - web_search
```

要改選項：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 預設 DuckDuckGo，不用金鑰。要用 Codex 訂閱搜尋先 `kt login codex` 再設 `backend: codex`，或 `/module set web_search backend codex`；生物本身用什麼模型都行。要用 DeepSeek 先 `kt config key set deepseek` 再設 `backend: deepseek_api`。舊的 `backend: deepseek` 也能用，預設模型 `deepseek-v4-pro`；Flash 不能搜尋，選了會叫你換。加 `fallback: duckduckgo` 時供應商暫時出錯改用 DuckDuckGo；金鑰錯或餘額不足不會。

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

執行中的生物用 `/module set web_search backend deepseek_api`、`/module set web_fetch backend deepseek` 切換。在網頁和桌面應用程式：

- 對話的**設定 → 工具與外掛**：只改這隻。改了自動存、下次呼叫用新的，之後接著做也在。
- 左下的**設定 → 工具與外掛**：之後開的新對話都用，含生態瓶和其他電腦的生物。生物設定檔寫明的選項和外掛開關優先。

改預設值不影響已有的對話，接著做的、分支出來的也一樣。在對話裡改只動你選的那隻、你填的欄位。預設值只改已經有的工具和外掛的選項，不加新的。左下那一頁列的是內建工具和找到的外掛；對話裡的那一頁還會列出已載入、可以設定的自訂工具。

預設值存 `~/.kohakuterrarium/module-defaults.json`（設了 `KT_CONFIG_DIR` 在那裡）。有管理員 token 時要有它才能改。ktui 裡 `/settings` → **工具**列生物的工具，按 `enter` 打開選項；`/module edit web_search` 用你的編輯器開。

DeepSeek 搜尋能設 `max_results`（1–50）、`need_content`、`ori_question`（1–128 字）和 `localization`（IP 位址，不是地區代碼）。讀網頁能設 `max_length`（1–100000）。讀網頁的後端預設是 `auto`：KT 自己讀那一頁，拿到的文字太少就用空白瀏覽器打開，再不行才問閱讀服務 Jina。`fallback: auto` 時 DeepSeek 暫時失敗改用這些；拒絕提供或找不到頁面時不會。

每次最多等 30 秒、最多試三次。搜尋和讀網頁成功且有結果才收費，見 [DeepSeek 說明](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 搜尋用的模型能另外選，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.2-sol
```

也能用 `gpt-6.3-astra`、`gpt-6.1-terra` 和預設 `gpt-6-luna`。寫舊模型時用接班的新模型。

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

怎麼寫工具看[自訂模組](custom-modules.md)。

有些供應商自帶工具，例如 ChatGPT、Grok 訂閱的生物有 `image_gen`。不要的話：

```yaml
disable_provider_tools:
  - image_gen
```

想留但改選項，在 `tools:` 寫出它，以你寫的為準。

用其他供應商的生物，寫進這個工具也能畫圖：

```yaml
tools:
  - image_gen
```

哪個模型畫，和選對話模型一樣：網頁在「設定」→ **模型** → **畫圖用的模型**，單一對話在模型選單的**圖片**。這隻一定要用某個就寫在設定：

```yaml
tools:
  - name: image_gen
    options:
      model: gemini/gemini-nano-banana-3
      last_pictures: 2   # 選填；不寫就由生物每次自己決定
```

### 改東西前先問你

新裝的 KT 裡，有人看著的對話，生物改東西前先問你。這是外掛 [`permgate`](../reference/builtin-plugins.md#permgate) 做的。怎麼開關、怎麼回答、哪些工具不問，看[改東西前先問你](asking-before-changes.md)。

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

內建的有 `explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 已經沒了，寫了警告並略過；這類工作自己寫 sub-agent，或在關係圖加一隻生物。

`fork` 不寫也有。它帶著目前為止的對話做一件範圍清楚的事；`explore`、`critic` 從頭開始、不知道之前的對話。自己寫叫 `fork` 的就用你的。不想要 `fork` 也不要 `/btw`：

```yaml
fork_enabled: false
```

`explore`、`critic`、`fork` 只能看，用 `read`、`glob`、`grep`、`tree`。每 12 次模型呼叫或 40 次工具呼叫提醒收尾，沒有上限、不自動壓縮。`fork` 用和生物一樣的模型，但是另開一個供應商實例；開不出獨立實例的供應商不能用。其他的自動壓縮，上限 `turn_budget: [40, 60]`、`tool_call_budget: [75, 100]`。怎麼改、`/btw` 怎麼用看 [sub-agent](sub-agents.md)。`/fork` 是另一回事：它複製整段對話。

只用設定檔、不寫程式也能做 sub-agent：寫 `type: custom`、不寫 `module`、`config`，把 `SubAgentConfig` 欄位直接寫在這裡：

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

外掛、額度和壓縮的完整說明看 [sub-agent](sub-agents.md)。

生物設了 `max_iterations` 時，sub-agent 能從同一份扣，也能有自己的一份：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # 預設：和生物共用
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

可用種類：`timer`、`schedule`、`happening`、`context`、`channel`、`custom`、`package`。觸發時 `prompt` 內容送給生物。`schedule` 按鐘點：`daily_at`、`hourly_at`、`every_minutes`。加 `days` 只在某幾天：星期（`mon` 到 `sun`）、日期（`1` 到 `31`）和 `last`（當月最後一天）。沒有那一天的月份在當月最後一天觸發，所以 `31` 在四月是 30 日、二月是月底。`happening` 則是在手機上發生某件事時觸發：`what: charging`、`unplugged`、`tag`、`arrived` 或 `left`，看[生物](creatures.md#由充電貼紙或地點叫醒)。要讓生物自己定時間，給它 `add_schedule` 工具，看[怎麼加工具？](#怎麼加工具)和[內建功能參考](../reference/builtins.md#可安裝的-trigger以-type-trigger-形式暴露為工具)。

## 怎麼設定壓縮？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna
```

壓縮做什麼看[對話](sessions.md)。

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

內建有 `cli`、`cli_nonblocking`、`tui`、`none`。語音輸入要自己寫或用套件的；寫法看[自訂模組](custom-modules.md)和範例 conversational。

<a id="怎麼加-named-output-sink"></a>

## 怎麼把輸出送到別的地方？

讓工具或 sub-agent 把內容送到指定地方，例如語音、Discord 或檔案：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # 一個字一個字印出來，方便試
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

內建有 `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。沒有單純叫 `tts` 的類型，`console_tts`、`dummy_tts` 也不會真的出聲；要有聲音自己寫或用套件的。

<a id="怎麼用外掛擋工具"></a>

## 怎麼用外掛擋下某些工具呼叫？

例如擋危險指令：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

外掛怎麼寫看[外掛](plugins.md)；完整例子在 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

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

給所有生物：寫在 `~/.kohakuterrarium/mcp_servers.yaml`，格式一樣。見 [MCP](mcp.md)。

<a id="怎麼換工具呼叫格式"></a>

## 怎麼換工具呼叫的格式？

```yaml
tool_format: bracket        # [/name]@@arg=value\n[name/]
# 或
tool_format: xml            # <name arg="value"></name>
# 或
tool_format: native         # 供應商自己的工具呼叫
```

每種格式長怎樣看[做一隻生物](creatures.md)；自定格式看[設定檔參考：`tool_format`](../reference/configuration.md)。

<a id="怎麼選擇生物會掃描哪些-skill-目錄"></a>

## 怎麼選擇從哪些資料夾找 skill？

寫在跑生物那台電腦的 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。例如大部分生物只用 KT 的 skill，工作那隻也用別的程式裝的：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

KT 先找這隻自己的那項，再找它從哪隻套件生物改來的，最後用 `default`。使用者和專案分開找，各用第一個有寫的。例如 `reviewer` 從 `work` 改來，就看使用者的三個資料夾、不看專案的。Studio 清單一律用 `default`。

| 來源 | 使用者（home） | 專案（工作資料夾） |
| --- | --- | --- |
| `kt` | KT 資料夾裡的 `skills`：`~/.kohakuterrarium`，還有 `KT_CONFIG_DIR` 指定的那個 | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

都沒寫時三個來源都看。同名時表格下面的優先，專案優先於使用者。生物要寫完整名稱，例如 `"@/creatures/work"`。接著做一段對話時用的是目前的設定，但還原回來的系統訊息可能還列著以前找到的 skill；要完全更新就開新對話。這只決定去哪找 skill，不影響生物能讀哪些檔案，也不影響套件裡的 skill。

KT 只檢查這隻用得到的那幾項。檔案讀不懂或用得到的項目寫錯時，生物照樣啟動、但沒有 skill，並在 log 寫一筆警告。Studio 顯示錯誤。

## 提示詞裡放多少工具說明？

```yaml
tool_doc_mode: standard   # 預設：需要時用 `info` 讀完整說明
# 或
tool_doc_mode: full       # 每個工具的用法都寫進提示詞
```

skill 要另外打開。套件裡的 skill 預設不開，寫名稱就開，`"*"` 是全部：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

執行中你能用 `/skill ...` 開關；生物用 `skill` 工具：`skill()` 列出、`skill(query=...)` 搜尋、`skill(name=..., arguments=...)` 使用。

<a id="怎麼讓生物沒有使用者輸入也能持續運作"></a>

## 怎麼讓生物不用等人講話、自己做事？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

輸入設 `none` 再加任一種觸發器，就能做定時檢查或監看的生物。

<a id="怎麼設執行上限"></a>

## 怎麼讓它到某個時候就停？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

符合任一項就停。

想限制生物加 sub-agent 合計叫模型幾次，用共用額度：

```yaml
max_iterations: 30
```

生物和寫 `budget_inherit: true` 的 sub-agent（預設）都從這份扣。

## 怎麼用美元設上限？

```yaml
plugins:
  - name: budget
    options:
      cost_budget: [4, 5]      # a reminder at $4, the end at $5
```

生物、它的 sub-agent、`/btw` 和它開出來的每一隻生物都算在內，別台電腦上的也算。到頂之後，你按一下或用 `/more` 就讓它繼續。同一個外掛也能限制模型呼叫次數（`turn_budget`）、工具呼叫次數和時間；看[內建外掛參考](../reference/builtin-plugins.md#budget)和[費用](cost.md)。

## 怎麼讓它在伺服器上工作？

```yaml
works_at: dev@vps.example:/srv/bot      # or container:my-box:/work
```

生物、它的對話和你的金鑰都留在這台，指令和檔案在那一台。看[在伺服器或容器裡工作](work-elsewhere.md)。

<a id="怎麼接一條確定性的-pipeline-邊"></a>

## 怎麼讓一隻的結果一定送到另一隻？

生態瓶裡 `output_wiring` 在每一輪結束把這隻的輸出直接送另一隻，不經頻道、也不靠模型記得傳：

```yaml
output_wiring:
  - runner                                   # 只寫名稱：把輸出送給 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # {content} 會換成輸出的內容
  - { to: root, with_content: false }        # 只是 metadata ping
```

不在生態瓶時沒有作用。所有寫法看[設定檔參考：輸出接線](../reference/configuration.md#輸出接線)，團隊裡怎麼用看[生態瓶](terrariums.md#輸出接線)。

<a id="怎麼讓多隻生物共用狀態-不透過生態瓶"></a>

## 怎麼讓好幾隻生物共用記憶（不用生態瓶）？

寫一樣的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

同一個 process 裡用 `Agent.build` 建的這兩隻，現在共用記憶和頻道。

<a id="怎麼設定歷史搜尋與-embedding"></a>

## 怎麼設定歷史搜尋？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

看[歷史搜尋](history-search.md)。

<a id="怎麼把生物釘在特定工作目錄"></a>

## 怎麼選工作資料夾？

```bash
cd /path/to/project
kt run /path/to/creature
```

就是跑 `kt run` 時所在的資料夾，每個工具從那裡算。存下的對話要換用 `kt resume --pwd <path>`。

## 疑難排解

- **環境變數沒換成值。** 要寫 `${VAR}`，有大括號；`$VAR` 只是一般文字。
- **少了原本那隻的某個工具。** 你寫了 `no_inherit: [tools]`，拿掉就加在一起。
- **設定讀得進來但少了工具。** KT 不認識的工具會略過並在 log 警告。`kt doctor path/to/creature` 指出是哪個。
- **供應商自己的工具沒出現。** 看供應商的 `provider_native_tools` 有沒有列，以及你是不是把它寫在 `disable_provider_tools`。
- **不確定會換到哪個模型。** 寫完整 `provider/name`（`/model codex/gpt-6.2-sol`、`/model openai/gpt-6.2-sol`）。
- **好幾處都寫了模型。** 先 `--llm`、再生物設定、最後 `llm_profiles.yaml` 的 `default_model`。

## 延伸閱讀

- [設定檔參考](../reference/configuration.md)：每個欄位、型別和預設值。
- [做一隻生物](creatures.md)：資料夾裡有什麼。
- [外掛](plugins.md)、[自訂模組](custom-modules.md)、[MCP](mcp.md)、[歷史搜尋](history-search.md)。

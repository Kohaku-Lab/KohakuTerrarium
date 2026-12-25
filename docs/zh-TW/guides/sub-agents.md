---
title: sub-agent
summary: 生物可以把小事交給 sub-agent：內建哪些、怎麼改模型和限制、怎麼自己寫一個，以及 /btw。
tags:
  - guides
  - sub-agent
  - budget
---

# sub-agent

sub-agent 是生物自己用的小幫手，別的生物看不到。`explore` 和 `critic` 只知道自己的提示詞和交代的事，看不到生物的對話。`fork` 一開始就有，它帶著生物目前對話的一份副本。sub-agent 適合查東西；大量的工作交給團隊裡的其他生物，計畫和決定留給生物自己。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 檔案 |
|---|---|---|---|
| 給生物 sub-agent | **Studio** → 該生物 → **它由什麼組成** → **sub-agent** | | 生物設定的 `subagents:` |
| 選 sub-agent 的模型、提示詞和限制 | | | `subagents:` 底下那一項 |
| 讓在某個專案工作的每隻生物都有一個 sub-agent | | | 專案裡的 [`.kt/subagents/NAME.md`](#專案的-sub-agent) |
| 看全部 sub-agent、對某隻生物關掉一個 | 對話的**設定** → **工具與外掛** → **sub-agent** | 設定 → 工具；`/module disable NAME` | |
| 看或停掉執行中的 sub-agent | 聊天裡它的區塊 | 工作（`alt+3`） | |

## 工作裡提到的檔案

sub-agent 知道生物的工作資料夾在哪。交代的事裡提到的檔案，照寫的路徑找不到（例如 `bar.py`），但生物讀過、改過或看過同名檔案時，KT 會在後面加一行完整路徑：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天裡 sub-agent 的區塊也看得到這一行。你傳給執行中 sub-agent 的訊息、`group_send` 和 `group_add_node` 也一樣；對方在別的資料夾或別台電腦時，會寫檔案在誰的資料夾和完整路徑。

## sub-agent 被停止時

你可以在介面停掉 sub-agent，生物用 `stop_task`。它還在跑的工具呼叫一起停；生物會知道是誰停的，並讀到它到那時為止說過的話。模型沒回應時 sub-agent 和生物一樣等待重試；你換了模型，它用生物的新模型繼續。KT 被強制結束後，對話裡留著 sub-agent 最多 15 秒前做過的一切，這次執行算已停止。不管在應用程式裡或用 `kt resume` 打開對話，生物都知道哪些工具和 sub-agent 被打斷了。

## 內建的任務型 sub-agent

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：**回答一個關於工作資料夾的問題。告訴它問題、去哪找、你已經知道什麼。它給答案、寫在哪個檔案看到的，以及哪裡沒找。別拿來寫程式或做計畫；已經知道是哪個檔案時也不用它。
- **critic：**用另一雙眼睛審一個修改、成果或計畫。告訴它看什麼、要求是什麼、範圍多大，審修改時附 diff。它列出有根據的問題。它不修，也不適合一次看完整個專案或跑測試。

兩個都只有 `read`、`glob`、`grep`、`tree`，不能跑指令；需要指令輸出或 diff 時由生物給它。自己寫的工具只設 `can_modify: false` 擋不住修改。其他限制用外掛。

### 預設值

| 設定 | 兩者相同 |
| --- | --- |
| 提醒收尾 | 每 12 次模型呼叫、每 40 次工具呼叫 |
| `max_turns`、整次執行的 `timeout` | 無 |
| 自動壓縮 | 沒有 |

`explore` 用你替 sub-agent 設的模型，沒設就用生物的。`critic` 用生物的模型，除非在它的條目改。所以可以讓找東西用便宜模型，審查還是用好的。

收到提醒時，sub-agent 照現有結果寫報告，沒有東西硬逼它停；要停用 `stop_task` 或畫面上的按鈕。想限制它，在條目寫 `max_turns`、`timeout`，或帶硬限制的 `budget`。到 `budget` 硬限制後不能再用工具，但還能寫報告；到 `max_turns` 算失敗，已寫的文字留著。

報告沒做完時要寫清楚缺什麼、哪裡沒看、下一步看什麼。執行成功只代表它正常結束，不代表全部找過了。

### 覆寫提示詞、限制或模型

你在條目寫的欄位取代原本的，沒寫的照舊。

```yaml
subagents:
  - name: explore
    type: builtin
    max_turns: 18
    timeout: 900
    model: my-fast-profile
    plugins:
      - name: budget
        options:
          turn_budget: [10, 16]
          tool_call_budget: [30, 50]
```

```yaml
subagents:
  - name: critic
    type: builtin
    extra_prompt: "End with PASS or FAIL."   # 接在原本的提示詞後面
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # 或 prompt_file：整個換掉
    tools: [glob, grep, read]
```

`kt doctor <creature>` 會指出沒有作用的欄位。

`plugins` 整個取代原本的清單。同時設模型呼叫硬限制和 `max_turns` 時，兩個數字之間留點空間，它才寫得完報告。`timeout` 算整次執行時間，等人回答的時間不算。`budget` 的 `walltime_budget` 只算模型呼叫時間、不含工具，不能當整次執行的計時。

<a id="上下文-fork-與-btw"></a>

## `fork` 和 `/btw`

每隻生物都有 `fork`，設定沒有 `subagents:` 也一樣。它帶著目前對話的副本去做一件小事。`explore` 和 `critic` 則不同，它們什麼都不知道，要把問題和已知的事寫清楚。

`fork` 只有 `read`、`glob`、`grep`、`tree`：不能寫檔、不能跑指令、不能管團隊，也不能再叫別的 sub-agent。它和生物用同一個模型，但走另一條連線，供應商不支援就不能用。提醒和 `explore` 一樣，不自動壓縮，不占生物的額度。副本裡看得到生物有哪些工具，但它不能用。

和所有 sub-agent 一樣，`fork` 也[照生物的規則走](#父-agent-的策略)。

不要這個 sub-agent 和 `/btw` 的話，在生物裡關掉：

```yaml
fork_enabled: false
```

開著時，在 `subagents:` 寫一個叫 `fork` 的條目就能改它。例如改時限：

```yaml
fork_enabled: true                 # 預設；可省略
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

<a id="不打斷主要任務地提問"></a>

### 不打斷工作，另外問一件事

```text
/btw What does the error we just saw mean?
/btw --continue Which file should I inspect next?
/btw --more
/btw --open
/btw --stop
```

後面四個都接最新那一段。只打 `/btw` 列出全部，每段有編號；要指較早的就把編號接在後面（`/btw --open agent_fork_1a2b3c4d`）。

`/btw` 是另開一段小對話。問題和答案都不進原本的對話，答完也不叫醒生物；生物在忙時也能用。再問會接著這段小對話，不會重讀原本對話的最新內容。上一個還沒答完時，等它或停掉它。花的算在生物身上：`kt usage` 自成一列，也算進生物的[費用上限](cost.md)。被上限停下時用 `--more` 或按它視窗的按鈕放寬上限，接著答同一題。

有存對話時，這段小對話也存下，之後能打開接著問。畫面不顯示從原本對話帶來的部分，但仍在檔案裡。`/btw --stop` 停的是小對話不是生物。設 `fork_enabled: false` 時 `/btw` 說已停用。

回答時網頁上的小對話跟主聊天一樣顯示「KohakUwUing…」，也只有這時有停止按鈕。標題先用你的問題，之後可能換成更好的一句（跟對話摘要同一個設定，只看小對話內容）。關掉摘要就一直用你的問題。

生物自己也能叫 `fork` 做事，結果跟其他 sub-agent 一樣交給生物。另外 **`/fork` 指令**是別的東西：把整段對話複製成另一個 `.kohakutr` 檔。

在程式裡拿這份副本，見 [`Agent.capture_context()`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/python.md#context-snapshots)（英文）。

<a id="服務型-preset"></a>

## 其他內建的 sub-agent

`summarize`、`memory_read`、`memory_write` 也能用，要自己加到生物。預設額度 40/60 次模型呼叫、75/100 次工具呼叫，會自動壓縮。

<a id="從舊設定遷移"></a>

## 舊的設定

`worker`、`plan`、`research`、`coordinator`、`response` 已經不是內建 sub-agent。設定寫了不存在的內建名稱時，KT 警告並跳過，其他照常、生物照跑。所以先更新 KT 再更新 kt-biome 沒問題。

更新 kt-biome，或把這些條目刪掉就好。計畫交給生物自己，大量工作交給團隊裡的生物，真的需要時再自己寫一個。在 Python 裡 import 這些模組的程式則一定要改。

<a id="自訂子代理"></a>

## 自己寫一個

可以自己寫 sub-agent，和內建的能做一樣的事。

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: |
      Map the requested import relationships. Return file evidence and gaps.
    tools: [glob, grep, read, tree]
    can_modify: false
    max_turns: 14
    timeout: 600
    plugins:
      - name: budget
        options:
          turn_budget: [8, 12]
          tool_call_budget: [24, 40]
```

條目裡可以寫 `SubAgentConfig` 的所有欄位：提示詞、工具、模型、外掛、壓縮、`max_turns`、`timeout` 等。額度寫在 `budget` 外掛的 `options`，不是直接寫在條目上。好幾處要共用時寫成 Python 模組。

## 專案的 sub-agent

專案可以把 sub-agent 放在自己的資料夾。在那裡工作的每隻生物都有，不用改設定。每個 sub-agent 一個檔 `.kt/subagents/NAME.md`：

```markdown
---
description: 檢查改動有沒有安全問題。發布之前用它。
tools: [read, grep, glob]
---
檢查交給你的改動。每個問題都寫出檔案和行號。
```

| 設定 | |
|---|---|
| `description` | 必填：它做什麼、什麼時候用。生物看這個來挑 |
| `name` | 沒寫就用檔名；可用字母、數字、`_`、`-` |
| `tools` | 沒寫是 `read`、`glob`、`grep`、`tree`。只拿得到生物自己也有的工具 |
| `model` | KT 裡的模型名稱；沒寫就用生物的 |
| `max_turns`、`timeout` | 限制；沒寫就沒有 |
| `can_modify` | 要不要告訴生物它會改檔案；沒寫看工具決定 |

- 從 repository 根目錄到工作資料夾每一層都算，近的優先。
- 新增或改過的檔案從下一次問模型起生效，進行中的對話也是。生物換資料夾就用那裡的。
- 同名時生物自己設定裡的優先。
- 不能用的檔案略過，並告訴生物和你原因。
- 這種檔案不跑自己的程式碼，[父 agent 的策略](#父-agent-的策略)跟其他 sub-agent 一樣有效。

設定寫 `project_subagents: false` 就不用。[kt-biome](https://github.com/Kohaku-Lab/kt-biome) 的外掛 `project_agents` 還會讀專案給 Claude Code（`.claude/agents`）和 Codex（`.codex/agents`）的 agent；它的生物 `general` 預設開啟。

## 父 agent 的策略

每個 sub-agent 都照生物的規則：內建的、自己寫的、`fork`、`/btw`、外掛或指令啟動的都是。規則指 `sandbox`、`permgate` 這類外掛，每次用工具時檢查。sub-agent 自己的外掛只能加限制，不能放寬。生物的額度和其他外掛不會跟過去。

生物開著 `permgate` 時：

- sub-agent 要問的事出現在生物平常問你的地方，寫哪個 sub-agent：`允許它寫入 notes.md？（sub-agent worker）`。
- **這段對話裡都允許**對整段對話有效：父 agent 問題上允許的工具 sub-agent 不再問，反過來也一樣。
- 背景 sub-agent 等回答時生物繼續工作。沒人回時一直等到 `timeout_s` 到期（呼叫被拒）或工作被停掉；執行中有問題等回答時，它自己的 `timeout` 暫停計時。沒人能回答的環境（`kt run --task`、沒 UI 的腳本）`timeout` 照常計時並結束等待；在那裡請設 `timeout_s` 或 `allowlist`。
- `default_plugins` 裡的 `permgate` 只留在父 agent；sub-agent 遵循父 agent 那一個，不拿自己的副本。寫在 sub-agent 自己 `plugins:` 的 `permgate` 沒人可問：要問的工具一律拒絕，啟動時 log 會說。請寫在生物身上。

等你回答時規則改了，那次呼叫會被擋，可以再試。自己寫的外掛要加入就設 `inherit_fork_policy = True`，見 [sub-agent 的授權策略](../reference/plugin-hooks.md#sub-agent-的授權策略)。這些檢查只管 KT 認得的工具，不是作業系統沙盒，擋不住工具自己的程式想做的事。

<a id="父代理預算與壓縮"></a>

## 額度和壓縮

`budget` 外掛每次執行重算，跟生物自己的額度分開。條目的 `budget_allocation` 給它自己一份；`budget_inherit: true` 則和生物共用，這時可能比自己限制更早停。改內建 sub-agent 時用 `plugins`、`max_turns`、`timeout` 就好。

需要較長 context 的自訂 sub-agent 請明確開壓縮：

```yaml
subagents:
  - name: document_reader
    type: custom
    system_prompt: "Read the supplied documents and report evidence and uncertainty."
    tools: [read, grep]
    default_plugins: [auto-compact]
    compact:
      max_tokens: 120000
      threshold: 0.75
      keep_recent_turns: 4
    max_turns: 30
    timeout: 900
    plugins:
      - name: budget
        options:
          turn_budget: [20, 28]
          tool_call_budget: [40, 60]
```

`auto-compact` 外掛包選 `compact.auto`；`compact` 區塊設 manager。三個檢查型 preset 預設都不選。與其默默延長輕量執行，不如把問題縮小，或改用圖裡的生物。

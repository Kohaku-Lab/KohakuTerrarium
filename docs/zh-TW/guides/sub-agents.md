---
title: sub-agent
summary: 生物可以把一件小事交給 sub-agent：內建的有哪些、怎麼改模型和限制、怎麼自己寫一個，以及 /btw。
tags:
  - guides
  - sub-agent
  - budget
---

# sub-agent

sub-agent 是生物自己用的小幫手，別的生物看不到。`explore` 和 `critic` 只知道自己的提示詞和交代的工作，看不到生物的對話。`fork` 一開始就有，它帶著生物目前對話的一份複本。sub-agent 適合查東西；大量的工作請交給團隊裡的其他生物，計畫和決定留給生物自己。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 檔案 |
|---|---|---|---|
| 給生物 sub-agent | **Studio** → 該生物 → **它由什麼組成** → **sub-agent** | | 生物設定的 `subagents:` |
| 選擇 sub-agent 的模型、提示詞與限制 | | | `subagents:` 底下的那一項 |
| 讓在某個專案裡工作的每隻生物都有一個 sub-agent | | | 專案裡的 [`.kt/subagents/NAME.md`](#專案的-sub-agent) |
| 看全部的 sub-agent、對一隻生物關掉其中一個 | 對話的**設定** → **工具與外掛** → **sub-agent** | 設定 → 工具；`/module disable NAME` | |
| 查看或停止執行中的 sub-agent | 聊天裡它的區塊 | 工作（`alt+3`） | |

## 任務裡提到的檔案

sub-agent 會知道生物的工作資料夾在哪裡。工作裡提到的檔案，如果照寫的路徑找不到（例如 `bar.py`），但是生物讀過、改過或看過同名的檔案，KT 會在後面加上一行完整路徑：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天裡 sub-agent 的區塊也看得到這一行。你寫給執行中 sub-agent 的訊息、`group_send` 和 `group_add_node` 也一樣；對方在別的資料夾或別的電腦上時，會寫出檔案在誰的資料夾裡和完整路徑。

## sub-agent 被停止時

你可以在介面上停止 sub-agent，生物則用 `stop_task`。它還在執行的工具呼叫會一起停止；生物會知道是誰停止了它，並讀到它到那時為止說過的話。模型沒有回應時，sub-agent 會和生物一樣等待並重試；你換了模型，它就用生物的新模型繼續。KT 被強制結束後，對話裡留有 sub-agent 最多 15 秒前做過的一切，這次執行算作已停止。無論你在應用程式裡還是用 `kt resume` 重新開啟對話，生物都會知道哪些工具和 sub-agent 被中斷了。

## 內建任務型 sub-agent

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：**回答一個關於工作資料夾的問題。告訴它問題、在哪裡找、你已經知道什麼。它會給答案、寫出在哪個檔案看到的，以及哪裡沒有找。不要用它來寫程式或做計畫；已經知道是哪個檔案時，也不必用它。
- **critic：**用另一雙眼睛審查一項修改、成果或計畫。告訴它看什麼、要求是什麼、範圍多大，審查修改時附上 diff。它會列出有根據的問題。它不會修，也不適合一次看完整個專案或跑測試。

兩者都只有 `read`、`glob`、`grep` 和 `tree`，不能執行指令；需要指令的輸出或 diff 時，由生物給它。自己寫的工具只設 `can_modify: false` 並不能真的擋住修改。其他限制請用外掛。

### 預設值

| 設定 | 兩者相同 |
| --- | --- |
| 提醒收尾 | 每 12 次模型呼叫、每 40 次工具呼叫 |
| `max_turns`、整次執行的 `timeout` | 無 |
| 自動壓縮 | 沒有 |

`explore` 用你為 sub-agent 設定的模型，沒有設定就用生物的。`critic` 用生物的模型，除非你在它的條目裡改掉。所以可以讓找東西用便宜的模型，審查還是用好的。

收到提醒時，sub-agent 會照現有的結果寫報告，沒有東西會硬要它停；要停就用 `stop_task` 或畫面上的按鈕。想限制它，可以在條目裡寫 `max_turns`、`timeout`，或帶硬限制的 `budget`。到了 `budget` 的硬限制，工具不能再用，但還可以寫報告；到了 `max_turns` 會算失敗，已經寫的文字會留著。

報告沒有做完時，要寫清楚少了什麼、哪裡沒看、下一步看什麼。執行成功只表示它正常結束，不表示全部都找過了。

### 覆寫提示詞、限制或模型

你在條目裡寫的欄位會取代原本的，沒寫的照舊。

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

`plugins` 會整個取代原本的清單。同時設了模型呼叫的硬限制和 `max_turns` 時，兩個數字之間要留一點空間，它才寫得完報告。`timeout` 算的是整次執行的時間，等人回答的時間不算。`budget` 的 `walltime_budget` 只算模型呼叫的時間，不含工具，所以不能當成整次執行的計時。

<a id="上下文-fork-與-btw"></a>

## `fork` 與 `/btw`

每隻生物都有 `fork`，設定裡沒有 `subagents:` 也一樣。它帶著目前對話的一份複本，去做一件小事。`explore` 和 `critic` 則不同，它們什麼都不知道，要把問題和已知的事寫清楚。

`fork` 只有 `read`、`glob`、`grep` 和 `tree`：不能寫檔案、不能執行指令、不能管團隊，也不能再叫別的 sub-agent。它和生物用同一個模型，但是走另外一條連線，供應商不支援這樣時就不能用。它收到的提醒和 `explore` 一樣，不會自動壓縮，也不佔生物的額度。複本裡看得到生物有哪些工具，但它不能用。

和所有 sub-agent 一樣，`fork` 也[照生物的規則來](#父代理的策略)。

不要這個 sub-agent，也不要 `/btw` 時，在生物裡關掉：

```yaml
fork_enabled: false
```

開著的時候，在 `subagents:` 寫一個叫 `fork` 的條目就能改它。例如改它的時限：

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

後面四個都接著最新的那一段。只打 `/btw` 會列出全部，每段有一個編號；要指較早的一段，就把編號接在指令後面（`/btw --open agent_fork_1a2b3c4d`）。

`/btw` 是另外開的一段小對話。問題和答案都不會進到原本的對話，回答完也不會叫醒生物；生物正在忙的時候也能用。再問下去會接著這段小對話，不會重新讀一次原本對話的最新內容。上一個還沒回答完時，先等它，或停止它。它花的算在生物身上：`kt usage` 裡自成一列，也計入生物的[費用上限](cost.md)。問題被上限停下時，用 `--more` 或按它視窗裡的按鈕，就會放寬上限，並接著回答同一個問題。

有存對話時，這段小對話也會存下來，恢復之後可以再打開、接著問。畫面上不會顯示從原本對話帶來的部分，但它仍然存在檔案裡。`/btw --stop` 停的是小對話，不是生物。設了 `fork_enabled: false` 時，`/btw` 會說它已停用。

回答的時候，網頁上的小對話和主要的聊天一樣會顯示「KohakUwUing…」，也只有這時才有停止的按鈕。標題先用你的問題，之後可能換成更好的一句（和對話摘要用同一個設定，只看小對話的內容）。關掉摘要時就一直用你的問題。

生物自己也能叫 `fork` 去做事，結果和其他 sub-agent 一樣交給生物。另外，**`/fork` 指令**是別的東西：它把整個對話複製成另一個 `.kohakutr` 檔案。

在程式裡取得這份複本，見 [`Agent.capture_context()`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/python.md#context-snapshots)（英文）。

<a id="服務型-preset"></a>

## 其他內建的 sub-agent

`summarize`、`memory_read` 和 `memory_write` 也能用，要自己加到生物裡。它們的預設額度是 40/60 次模型呼叫、75/100 次工具呼叫，並且會自動壓縮。

<a id="從舊設定遷移"></a>

## 舊的設定

`worker`、`plan`、`research`、`coordinator` 和 `response` 已經不是內建的 sub-agent。設定裡寫了不存在的內建名稱時，KT 會警告並跳過，其他的照常，生物也能執行。所以先更新 KT、再更新 kt-biome 沒有問題。

更新 kt-biome，或把這些條目刪掉就好。計畫交給生物自己，大量的工作交給團隊裡的生物，真的需要時再自己寫一個。在 Python 裡 import 這些模組的程式則一定要改。

<a id="自訂子代理"></a>

## 自己寫一個

sub-agent 可以自己寫，和內建的能做一樣的事。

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

條目裡可以寫 `SubAgentConfig` 的所有欄位，例如提示詞、工具、模型、外掛、壓縮、`max_turns` 和 `timeout`。額度寫在 `budget` 外掛的 `options` 裡，不是直接寫在條目上。好幾個地方要共用時，把它寫成 Python 模組。

## 專案的 sub-agent

專案可以把 sub-agent 放在自己的資料夾裡。在那裡工作的每隻生物都會有，不必改它的設定。每個 sub-agent 是一個檔案 `.kt/subagents/NAME.md`：

```markdown
---
description: 檢查改動有沒有安全問題。發布之前用它。
tools: [read, grep, glob]
---
檢查交給你的改動。每個問題都寫出檔案和行號。
```

| 設定 | |
|---|---|
| `description` | 必填：它做什麼、什麼時候用。生物看這個來選 |
| `name` | 沒寫就用檔名；可用字母、數字、`_` 和 `-` |
| `tools` | 沒寫就是 `read`、`glob`、`grep` 和 `tree`。只會得到生物自己也有的工具 |
| `model` | KT 裡的模型名稱；沒寫就用生物的模型 |
| `max_turns`、`timeout` | 限制；沒寫就沒有 |
| `can_modify` | 是否告訴生物它會改檔案；沒寫就看工具決定 |

- 從 repository 根目錄到工作資料夾，每一層都算，最近的優先。
- 新的或改過的檔案從下一次問模型開始有效，進行中的對話也一樣。生物換到別的資料夾，就用那裡的 sub-agent。
- 名稱相同時，生物自己設定裡的 sub-agent 優先。
- 不能用的檔案會略過，並告訴生物和你原因。
- 這種檔案不會執行自己的程式碼，[父代理的策略](#父代理的策略)和其他 sub-agent 一樣有效。

在設定裡寫 `project_subagents: false` 就不使用。[kt-biome](https://github.com/Kohaku-Lab/kt-biome) 的外掛 `project_agents` 還會讀取專案為 Claude Code（`.claude/agents`）和 Codex（`.codex/agents`）準備的 agent；它的生物 `general` 預設開啟。

## 父代理的策略

每個 sub-agent 都照著生物的規則來，包括內建的、自己寫的、`fork`、`/btw`，以及外掛或指令啟動的。這裡的規則指 `sandbox` 和 `permgate` 這類外掛，每次用工具時都會檢查。sub-agent 自己的外掛只能再加限制，不能放寬。生物的額度和其他外掛不會跟著過去。

生物開著 `permgate` 時：

- sub-agent 要問的事，出現在生物平常問你的地方，並寫明是哪個 sub-agent：`允許它寫入 notes.md？（子代理 worker）`。
- **這段對話都允許**對整個對話有效：在父代理的問題上允許的工具，sub-agent 不會再問，反過來也一樣。
- 背景 sub-agent 等待回答時，生物繼續工作。沒人回答時，它會一直等到 `timeout_s` 到期（該呼叫被拒絕）或工作被停止；這次執行有問題等待回答時，它自己的 `timeout` 暫停計時。在沒有人能回答的環境（`kt run --task`、沒有 UI 的腳本），`timeout` 照常計時並結束等待；請在那裡設定 `timeout_s` 或 `allowlist`。
- `default_plugins` 裡的 `permgate` 只留在父代理；sub-agent 遵循父代理的那一個，不會得到自己的副本。寫在 sub-agent 自己 `plugins:` 裡的 `permgate` 沒有人可問：所以要問的工具一律拒絕，啟動時 log 會說明。請寫在生物身上。

等你回答的時候規則改了，那次呼叫會被擋下，可以再試一次。自己寫的外掛要加入，設 `inherit_fork_policy = True`，見[sub-agent 的授權策略](../reference/plugin-hooks.md#子代理的授權策略)。這些檢查只管 KT 認識的工具，不是作業系統的沙盒，擋不住工具自己的程式碼想做的事。

<a id="父代理預算與壓縮"></a>

## 額度和壓縮

`budget` 外掛每次執行都重新計算，和生物自己的額度分開。條目裡的 `budget_allocation` 給它一份自己的額度；`budget_inherit: true` 則和生物共用，這時它可能比自己的限制更早停下。改內建的 sub-agent 時，用 `plugins`、`max_turns` 和 `timeout` 就好。

需要較長 context 的自訂 sub-agent，請明確啟用壓縮：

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

`auto-compact` 外掛包會選用 `compact.auto`；`compact` 區塊則設定 manager。三個檢查型 preset 預設兩者都不選用。與其默默延長輕量的執行，不如縮小問題，或改用圖中的生物。

---
title: 子代理
summary: 設定範圍明確的檢查型子代理、服務型 preset、自訂子代理與預算。
tags:
  - guides
  - sub-agent
  - budget
---

# 子代理

子代理是生物內部私有的縱向委派。`explore` 與 `critic` 從自己的提示詞和收到的任務開始，看不到父代理的對話。預設啟用的 `fork` 則繼承父代理有效上下文的一份獨立快照。輕量的子代理負責檢查；大量的委派工作由圖中的生物負責。規劃與決策留在父代理。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 檔案 |
|---|---|---|---|
| 給生物子代理 | **Studio** → 該生物 → **子代理** | | 生物設定的 `subagents:` |
| 選擇子代理的模型、提示詞與限制 | | | `subagents:` 底下的那一項 |
| 查看或停止執行中的子代理 | 聊天裡它的區塊 | Work（`alt+3`） | |

## 任務裡提到的檔案

子代理會在任務下面得知父代理的工作目錄，只寫一次。任務裡提到的檔案如果照寫的路徑不存在（例如 `bar.py`），但符合父代理讀過、編輯過或看到過的檔案，KT 會加上一行完整路徑：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天裡子代理的區塊也會顯示這一行；你寫給執行中子代理的訊息也一樣。`group_send` 與 `group_add_node` 也是如此；在其他目錄或其他機器上的生物會得知這些檔案在誰的目錄裡，並附上絕對路徑。

## 內建任務型子代理

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：** 回答一個範圍明確的工作區問題。請提供問題、搜尋範圍與已有的發現。它會回傳答案、檔案證據與覆蓋範圍的限制。不適合實作或規劃；已知是哪個檔案時，也不必多這一層。
- **critic：** 獨立審查指定的變更、產物或提案。請提供對象、要求、範圍；審查變更時附上 diff。它會回傳有證據的發現與覆蓋範圍。不做修復、大範圍稽核或測試套件。

兩者都只有 `read`、`glob`、`grep` 與 `tree`，沒有 shell：需要指令輸出或 diff 時由父代理提供。對自訂工具來說，只設 `can_modify: false` 並不是沙箱；內建的工具選擇本身就排除了寫入工具與 shell。其他能力的策略應放在外掛。

### 預設值

| 設定 | 兩者相同 |
| --- | --- |
| 提醒收尾 | 每 12 次模型呼叫、每 40 次工具呼叫 |
| `max_turns`、整次執行的 `timeout` | 無 |
| 自動壓縮 | preset 不啟用 |
| 互動式 | 否 |

`explore` 依照各子代理的模型對應，沒有設定時使用父代理的模型。`critic` 明確繼承父代理的模型，除非在它的條目裡覆寫。可以替探索挑一個快速、能用工具的 profile，而不必讓獨立審查也用較弱的模型。

收到提醒時，子代理會被要求用現有的結果寫報告。沒有東西會強制停下它；要停就用 `stop_task` 或介面。想限制一次執行，可以在條目裡寫 `max_turns`、`timeout`，或帶硬限制的預算：到達硬限制時外掛會阻擋工具，但仍允許用文字報告；到達 `max_turns` 會回報失敗並保留已收集的文字。

這些限制是上限，不是目標。部分完成或受阻的報告必須寫明缺少的上下文、未檢查的範圍與下一個有用的檢查。執行成功表示代理正常返回，不代表它的發現已完整覆蓋。

### 覆寫提示詞、限制或模型

條目上寫出的每個欄位會取代 preset 的同一欄位，其餘保持不變。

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
    extra_prompt: "End with PASS or FAIL."   # 加在 preset 的文字後面
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # 或 prompt_file：取代它
    tools: [glob, grep, read]
```

`kt doctor <creature>` 會寫明沒有意義的欄位。

`plugins` 清單會取代 preset 的清單。同時使用硬性的模型呼叫預算與 `max_turns` 時，請在兩者之間留下報告的餘裕。`timeout` 限制整次執行的時間，不含執行等待人回答的時間。預算外掛目前的 `walltime_budget` 量的是 LLM 呼叫前後的時間，不是包含工具的總經過時間；不要把它當成整次執行的計時器。

## 上下文 fork 與 `/btw`

每隻生物預設都會註冊內建的 `fork`，即使沒有 `subagents:` 清單。它用父代理目前有效分支的快照回答一個範圍明確的側邊任務。這**不會**改變 `explore` 或 `critic`：對這些從新上下文開始的子代理，仍要提供自成一體的問題與證據。

`fork` 只有 `read`、`glob`、`grep` 與 `tree`：不能寫入、沒有 shell、不能協調圖，也不能遞迴委派。它繼承父代理的模型，但必須使用獨立的 provider 實例。provider 若沒有能回傳不同實例的 `fork()`，會被拒絕；KT 絕不會默默重用父代理的 provider。這個 preset 的提醒與 `explore` 相同，不自動壓縮，也不共享父代理的迭代預算。繼承到的工具清單只是背景資訊，不是授予子代理的能力。

與所有子代理相同，上下文 fork 會[遵循父代理的策略](#父代理的策略)。

在生物層級停用這個內建子代理與使用者側邊對話：

```yaml
fork_enabled: false
```

啟用 fork 時，`subagents:` 裡名為 `fork` 的明確條目會覆寫隱含的 preset。例如覆寫它的 timeout：

```yaml
fork_enabled: true                 # 預設；可省略
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

### 不打斷主要任務地提問

```text
/btw What does the error we just saw mean?
/btw --continue JOB_ID Which file should I inspect next?
/btw --open JOB_ID
/btw --stop JOB_ID
```

`/btw` 是面向使用者的側邊對話，不是父代理的新回合。問題與答案都不會成為父代理的 LLM 輸入，完成時也不會喚醒父控制器。父代理忙碌時也能執行。後續提問會接續側邊對話的紀錄，不是重新取得父代理最新對話的快照；請先等它完成或停止它，再接續。

啟用工作階段持久化時，對話紀錄會存在同一個子代理 run 與 job ID 底下，並記錄來源與繼承訊息的數量。還原工作階段後可以重新開啟並接續。可見的側邊紀錄會隱藏繼承自父代理的前綴；隱藏只是呈現上的界線，並未從儲存的上下文刪去。`/btw --stop` 停止的是側邊工作，不是父代理。設定 `fork_enabled: false` 時，`/btw` 會回傳已停用的錯誤。

側邊執行進行中（包括後續提問）時，web 的側邊對話面板會顯示與主聊天相同的「KohakUwUing…」指示。顯示名稱先取自側邊問題的簡短標籤，而不是內部 job ID。對持久化的 Studio 工作階段，既有的工作階段摘要設定也會在背景改善側邊標題，只使用側邊的往來，絕不使用繼承的父代理歷史。停用摘要時保留最初的標籤；重新開啟與後續提問都會保留標題。指令仍可用 job ID 指定對象。

控制器也能把 `fork` 當成一般子代理呼叫；結果依一般的控制器結果路由。這與面向使用者的 `/btw` 不同。既有的 **`/fork` 指令沒有改變**：它把工作階段複製成另一個 `.kohakutr` 檔，而不是啟動了解上下文的側邊任務。

以程式取得快照，見 [`Agent.capture_context()`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/python.md#context-snapshots)（英文）。

## 服務型 preset

`summarize`、`memory_read` 與 `memory_write` 仍可使用，保有各自的服務行為。它們不會自動加入 kt-biome 的 general 生物。它們的預設預算是 40/60 次模型呼叫與 75/100 次工具呼叫，並選用 `auto-compact` 外掛包。

## 從舊設定遷移

`worker`、`plan`、`research`、`coordinator` 與 `response` 不是內建子代理。未知或已移除的內建條目會產生一則寫明條目名稱的警告並被略過，嚴格啟動時也一樣。有效的條目仍會註冊，生物也仍可執行。因此先更新 KT 再更新 kt-biome，不會讓舊的生物設定壞掉。

請更新 kt-biome 或移除過時的條目。規劃留給父代理，大量工作交給圖中的生物；應用確實需要時，再宣告自訂子代理。從已移除的內建 preset 模組 import 的 Python 程式碼必須遷移；這項相容行為只涵蓋設定載入。

## 自訂子代理

自訂設定仍受支援；內建清單雖小，並不限制執行期的通用能力。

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

內聯條目支援 `SubAgentConfig` 的欄位，例如提示詞、工具、模型、外掛、壓縮、`max_turns` 與 `timeout`。執行期預算軸寫在 budget 外掛的 `options` 底下，不是直接寫在 `SubAgentConfig` 上。應用需要共用 Python 定義時，使用以模組提供的設定。

## 父代理的策略

每個子代理都遵循父代理正在執行的授權策略：內建與自訂子代理、上下文 fork 與 `/btw`，以及由外掛或斜線命令啟動的子代理。內建的 `sandbox` 與 `permgate` 就是這類策略。它們在每次工具呼叫時、在子代理自己的外掛處理之後即時檢查；子代理自己的外掛照常生效，只能再加限制。父代理的預算、上下文 hook 與生命週期 hook 不共享。

父代理啟用 `permgate` 時：

- 問題出現在父代理自己的問題出現的地方，並寫明是哪個子代理：`Allow tool: write? (sub-agent worker)`。
- 「Always allow」對整個工作階段有效：在父代理的問題上允許的工具，子代理不會再問，反過來也一樣。
- 背景子代理等待回答時，父代理繼續工作。沒人回答時，它會一直等到 `timeout_s` 到期（該呼叫被拒絕）或工作被停止；這次執行有問題等待回答時，它自己的 `timeout` 暫停計時。在沒有人能回答的環境（`kt run --task`、沒有 UI 的腳本），`timeout` 照常計時並結束等待；請在那裡設定 `timeout_s` 或 `allowlist`。
- `default_plugins` 裡的 `permgate` 只留在父代理；子代理遵循父代理的那一個，不會得到自己的副本。寫在子代理自己 `plugins:` 裡的 `permgate` 沒有人可問：它會拒絕所有受管的工具，子代理啟動時日誌會說明。請改設在父代理上。

如果提問期間父代理的策略或其選項有變動，該呼叫會被阻擋，可以重試。自訂外掛用 `inherit_fork_policy = True` 加入，見[子代理的授權策略](../reference/plugin-hooks.md#子代理的授權策略)。這些是針對已知工具的授權檢查，不是能約束任意自訂工具程式碼的作業系統沙箱。

## 父代理預算與壓縮

預算外掛每次執行都會建立新實例。它的模型/工具計數與可選的舊式父代理迭代池分開。執行時，`budget_allocation` 選用一份獨立的舊式配額；否則 `budget_inherit: true` 可以重用父代理的迭代池。共享的池可能讓子代理比自己的限制更早停止。覆寫內建子代理時，請使用受支援的 `plugins`、`max_turns` 與 `timeout`，不要假設每個設定欄位都會疊加。

需要較長上下文的自訂子代理，請明確啟用壓縮：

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

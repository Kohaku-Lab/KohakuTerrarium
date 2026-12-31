---
title: 命令列參考
summary: 每一個 kt 子指令和選項：執行、恢復、套件、模型、搜尋、Drive、伺服器、多台電腦、管理、擴充和 MCP。
tags:
  - reference
  - cli
---

# 命令列參考

所有 `kt` 指令、子指令、選項。CLI 是框架給操作者的介面：啟動生物、啟動生態瓶、管理套件、設定 LLM、提供 web UI、搜尋存下的對話。

生物、生態瓶、特權節點的心智模型請看 [適用範圍](../concepts/boundaries.md)。任務導向的路徑請看 [快速開始](../guides/getting-started.md) 與 [做一隻生物](../guides/creatures.md)。

## 入口

- `kt`：安裝之後的指令。
- `python -m kohakuterrarium`：同上。
- 不加子指令時，`kt` 開啟終端機介面（`kt ui`）；新安裝會先帶你加入供應商。沒有終端機時（腳本、管線）印出說明。`kt app` 開啟桌面視窗；雙擊圖示開啟打包版也一樣。

## 全域旗標

| 選項 | 用途 |
|---|---|
| `--version` | 印出版本、安裝來源、套件路徑、Python 版本、executable、git commit（在 checkout 裡也有 branch）。 |
| `--verbose` | 配 `--version` 使用；加印完整的 commit、系統、處理器、目前資料夾、`$VIRTUAL_ENV`。 |

## 語言

`kt`、它的說明和提問都用這台電腦的語言：繁體中文、簡體中文、英文、日文、韓文或德文，[判斷方式和斜線指令一樣](builtins.md#使用者命令)。只讓一個指令換成別的語言，就設定 `LC_ALL`：

```bash
LC_ALL=en_US.UTF-8 kt serve status
```

在 PowerShell 裡是 `$env:LC_ALL = "en_US.UTF-8"`，之後的指令都會用它。exit code、`--json` 的欄位和 log，在每種語言裡都一樣。

---

## 核心指令

### `kt run`

跑一隻生物，或一份生態瓶 recipe。

```
kt run <agent_path> [flags]
```

Positional：

- `agent_path`：生物資料夾 (要有 `config.yaml`)、生態瓶 recipe (含 `terrarium.yaml` 的資料夾，或檔案本身)，或套件參照，例如 `@kt-biome/creatures/swe`。

選項：

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--log-level` | `DEBUG\|INFO\|WARNING\|ERROR` | `INFO` | Root logger 等級。 |
| `--log-stderr` | `auto\|on\|off` | `auto` | 把 log 也顯示在終端機（stderr）；log 一定會寫進 `~/.kohakuterrarium/logs/` 裡的檔案。`auto` = 給了 `--log-level`，而且 `--mode` 不是 `cli`、`tui`、`ktui` 時顯示；沒給 `--log-level` 就只顯示錯誤，而執行任務、輸入文字或用管線傳入文字時連錯誤的 log 也不顯示，因為執行本身會印出錯誤。`on` = 永遠顯示；`off` = 永不。需要在 stderr 看到完整 log 的服務，用 `--log-stderr on` 啟動。 |
| `--session` | path | 自動 | 要寫入的紀錄檔；相對路徑從目前資料夾算起。不給路徑時，在對話資料夾裡建一個新檔。 |
| `--no-session` | flag |（無）| 完全不做持久化。 |
| `--llm` | str |（無）| 這次用哪個模型，配方裡的每隻生物都適用（例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`）。可以連選項一起寫，見[設定檔參考](configuration.md#variation-selector)。模型的其他設定也這樣只對一次執行生效，例如[回答的最大長度](configuration.md#codex-後端的輸出上限)。 |
| `--mode` | `cli\|plain\|tui\|ktui\|none` | 設定的 I/O | `cli`：在捲動區裡的 rich CLI。`tui`：全螢幕 TUI，recipe 的每隻生物與每條頻道各有一個分頁。`ktui`：`kt ui` 的前端。`plain`：輸入一行行的文字、輸出純文字，不管設定檔寫什麼輸入與輸出；工具呼叫前的詢問，或隊友提出的問題，由下一行回答；recipe 則由 root（或第一隻生物）對話。不給這個選項或給 `none` 時不掛任何介面，由生物自己設定的輸入與輸出驅動，bot 與監聽器需要這樣。recipe 裡的生物同樣使用自己設定的輸入，讀終端機的輸入除外。不給選項、在終端機裡、且沒有任何成員帶觸發器、啟動提示或這樣的輸入時，由 root（或第一隻生物）接收輸入的文字，除非它自己的 `input` 不是終端機類；要看整個團隊就給模式。`none` 從不讀終端機。在終端機裡，`/exit` 或輸入結束會結束執行；沒有終端機時見下文。 |
| `--add` | 路徑或套件參照 |（無）| 在同一個圖裡多加一隻生物；和使用者加入的其他生物一樣是特權。可重複。 |
| `--at` | 地點 |（無）| 讓生物[在伺服器或容器裡工作](../guides/work-elsewhere.md)：`user@host:/folder`、SSH 設定檔裡的名稱、`container:NAME:/folder`，或你存過的地點。用在團隊時，沒有自己指定地點的成員都會照這個。 |
| `--package-tools` | flag |（無）| 搭配 `--at`：也使用套件裡沒有說明在哪裡工作的工具。它們在這台電腦上執行。 |
| `--channel` | str |（無）| 建立共享頻道，圖裡每隻生物都 listen 也都能送。可重複。 |
| `--task` | str |（無）| 讓一隻生物（或 recipe 的 root）處理這段輸入，工作完成後結束。見下文與[在腳本裡使用 KT](../guides/scripts.md)。 |
| `--task-file` | path |（無）| 同 `--task`，從檔案讀取輸入（`-` = stdin）。UTF-8，否則依系統的編碼。和 `--task` 一起用時，文字接在它的話後面。 |
| `--task-foreground` | flag |（無）| 搭配 `--task`：所有工具與 sub-agent 呼叫都在前景執行，不向模型提供背景執行。等同於在生物設定裡寫 `background_jobs: false`。 |
| `--task-timeout` | 秒 |（無）| 超過這個時間就放棄任務，背景工作及其後續輪次也計入。沒有人能回答的問題也計入時間。`inf` 表示不限時間。 |
| `--task-background-wait` | 秒 | 見下文 | 只剩背景工作在執行的時間超過這個值就放棄。`0` 表示第一輪結束後就結束，`inf` 表示不論多久都等每一個工作。 |
| `--json` | flag |（無）| 搭配任務：把[回答印成 JSON](../guides/scripts.md#json-格式的回答)，附上 exit code、錯誤、對話、模型、問題、工具、token（不含和含 sub-agent 兩種）與秒數。 |

行為：

- `@package/...` 會解析到 `~/.kohakuterrarium/packages/<pkg>/...`，遇到 `.link` 指標會跟 (給 editable 安裝用)。
- 除非有 `--no-session`，會在 `~/.kohakuterrarium/sessions/` 自動建一個 `.kohakutr` 對話。
- 離開時會印出恢復這段對話的指令，有標題就用標題。什麼都沒發生的對話不會保留，也就沒有提示。
- 在 Rich CLI 模式下，Ctrl+C 會中斷目前 turn；閒置時按兩次 Ctrl+C（或 Ctrl+D / `/exit`）會乾淨退出。

沒有終端機時（腳本、排程、管線）：

```bash
printf 'What changed?\nWrite it down.\n' | kt run @kt-biome/creatures/general > answers.txt
```

- 原本由人輸入文字的地方，改讀標準輸入的每一行：一行是一個 turn，空白行略過，`/` 指令照樣可用。
- 讀完之後，進行中的 turn 與背景工作會做完（和 `--task` 一樣，只等請求的伺服器除外），然後結束：`0`，或在有 turn 失敗、輸入無法讀取時為 `1`。`/exit` 會在它前面的 turn 之後立刻結束。
- 還會被觸發器喚醒的生物，或另有自己輸入來源的團隊，會繼續執行到你停止為止；除非那些行裡有 `/exit`。
- 模型的服務沒有回應時，turn 會失敗，除非設定要它[等待](configuration.md#服務沒有回應時)。
- 答案寫到 stdout；錯誤與對話提示寫到 stderr。`ask` 的問題會得到「沒有人在」的回覆；`permgate` 的問題會等待，stderr 會寫出是哪一個。

執行一個任務後結束（`--task` / `--task-file`）：

```bash
kt run @kt-biome/creatures/swe --llm anthropic/claude-sonnet-5.6 \
  --no-session --task-file task.md > result.md
```

- 生物把輸入當作一輪執行（包含工具與 sub-agent）。仍在執行的背景工作會讓 process 繼續等待：工作的結果會開啟新的輪次，沒有這類工作後 process 才結束。只剩背景工作在執行時，stderr 會列出它們的名字，之後每小時再列一次。
- 生物啟動的伺服器（例如開發伺服器）不會讓 process 一直等：其他工作都結束後，它連續一分鐘只在連接埠上等候、沒有人連上、什麼都沒輸出，stderr 就會寫出它的名字，執行以 `0` 結束，伺服器也一起結束。加上 `--task-background-wait inf` 就連它也等，直到你停下它。其他不會自己結束的指令（例如監看檔案的）一律會等；伺服器旁邊還有別的程式在執行的指令（例如自帶伺服器的測試）也一樣。
- 以 `/` 開頭的 `--task` 是指令或 skill，和聊天裡一樣：`--task "/release 1.2"`。指令的輸出寫到 stdout。在 Git Bash 裡要先設 `MSYS_NO_PATHCONV=1`，否則 `/release` 會被改成路徑。`--task-file` 的文字不會變成指令。
- stdout 只輸出最後一段有內容的回覆。錯誤、沒有人能回答的問題與對話提示輸出到 stderr。生物設定的輸入與預設輸出不會掛載。
- recipe 也能執行：root 接下任務，沒有成員還在工作時執行就結束，root 的最後一段回覆就是答案。各項時限算在 root 上，`--task-timeout` 則算整個團隊。
- exit code：`0` 執行完成；`1` 執行失敗（或生物無法啟動，包括模型沒有憑證）；`124` `--task-timeout` 或 `--task-background-wait` 逾時；`130` 被中斷；`143`、`129` 被 `SIGTERM`、`SIGHUP` 結束；`2` 參數不可用。
- 模型的服務沒有回應時，以 `1` 結束。要改成[等待](configuration.md#服務沒有回應時)，執行 `kt config provider outage NAME on`，或在生物設定的 `controller:` 下寫 `outage: true`。
- 不能與 `--mode cli|tui|ktui` 一起使用。
- 超過時限時，或以 `--task-background-wait 0` 結束執行時，仍在執行的背景工作會隨 process 一起停止。

### `kt resume`

恢復之前的對話。類型 (agent 或生態瓶) 從紀錄檔自動偵測。

```
kt resume [session] [flags]
```

Positional：

- `session`：標題（沒有標題的，就是清單上顯示的那句）、檔名、其中一部分，或完整路徑。不給就進互動式選單 (顯示最近 10 個)。在[專案](../guides/sessions.md#專案)的資料夾裡，先列出這個專案的，最多 10 個，再列出至少 3 個其他的。

選項：

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--pwd` | path | 對話記錄的 cwd | 覆寫工作資料夾。記錄的資料夾不見時，在終端機裡會詢問另一個；沒有終端機時要給這個選項。 |
| `--last` | flag |（無）| 直接恢復最近一個，不彈選單。 |
| `--log-level` | 同 `kt run` | | |
| `--log-stderr` | 同 `kt run` | `auto` | `on` 把 log 也顯示在終端機。 |
| `--mode` | `cli\|plain\|tui\|ktui` | `ktui` | `ktui` 開 `kt ui` 的前端，`cli` 與 `plain` 開 rich CLI，`tui` 開全螢幕 TUI。沒有終端機時，`plain` 或不給選項會讀標準輸入的每一行，和 `kt run` 一樣。 |
| `--here` | flag |（無）| worker 上的對話改在這台電腦上繼續。不加時會在那個 worker 上繼續。 |
| `--task`、`--task-file`、`--task-timeout`、`--task-background-wait`、`--json` | 同 `kt run` | | 在這段對話裡交給生物一件任務，工作完成後結束。 |
| `--missing-images` | `ignore\|warn\|error` | 詢問 | 已存對話裡的圖片不見時怎麼處理。 |
| `--all-parts` | flag |（無）| 也使用只有[從別處來的對話](../guides/sessions.md#從別處來的對話)的檔案提到的程式、程式碼、位址和資料夾，並隨對話記住。不加時，在終端機裡會詢問一次。 |
| `--llm` | str | | 這次恢復用哪個模型。可以連選項一起寫。 |

行為：

- `.kohakutr` 與舊的 `.kt` 副檔名都接受、會自動去掉。
- 有好幾個符合時（例如兩個同名的），會全部列出來讓你選。清單和提問都寫到 stderr，所以 stdout 上只有 `--json` 的結果。不在終端機裡執行時不會問，也不會讀標準輸入：指令只把符合的列到 stderr，然後以 `2` 結束。其他要指定對話的指令也一樣。
- 別人送你的珍珠沒有對話，所以不會出現在這份清單裡。
- worker 上的對話也在清單裡，並寫出它的電腦（`在 bay 上`）。它由這台電腦上執行中的 KT（`kt serve` 或應用程式）在那個 worker 上恢復，並像 `kt attach` 一樣顯示在 ktui 裡：離開 ktui 後它會繼續執行。`cli` 與 `plain` 以行內版面開 ktui，`tui` 開全螢幕；任務和標準輸入的每一行也在那裡做。`--pwd` 是 worker 上的資料夾。worker 離線或沒有執行 KT 時，會用一句話說明，exit code 為 `1`。
- 這台電腦上的 KT 開著的對話，`--task` 或標準輸入的每一行會交給那個 KT 做，輸出和 exit code 與 `kt run` 相同。對話會繼續開著；按 Ctrl+C 會停下這件工作。

### `kt list`

列已安裝的套件與本地 agent。落後的套件多一行，寫著新的版本與取得它的指令（[有新版的時候](../guides/packages.md#有新版的時候)）。

```
kt list [--path agents]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--path` | str | `agents` | 除了已安裝套件之外，另外掃的本地資料夾。主要在 cwd 是一個帶有自家 `agents/` 的專案時有用；已安裝套件不論 `--path` 設什麼都會列出來。 |

### `kt info`

印出生物 config 的名稱、描述、模型、工具、sub-agent、外掛、檔案。

```
kt info <agent_path>
```

---

### `kt ui`、`kt cli`、`kt tui`

在終端機前端 ktui 裡與 agent 工作。`kt ui` 用上次記住的版面開啟，`kt cli` 為行內或混合，`kt tui` 為全螢幕。`kt-ui`、`kt-cli`、`kt-tui` 是同樣的三個指令，寫成一個詞。見[終端機指令](../guides/terminal-commands.md)。

```
kt ui [creature or recipe] [flags]
kt ui resume [session] [flags]
kt ui attach [session] [flags]
```

不給生物時會開啟啟動器。

| 選項 | 適用 | 說明 |
|---|---|---|
| `--llm`、`--log-level`、`--log-stderr` | 啟動、`resume` | 同 `kt run`。 |
| `--session`、`--no-session`、`--add`、`--channel`、`--at`、`--package-tools` | 啟動 | 同 `kt run`。 |
| `--daemon` | 啟動 | 在這台電腦背景的 KT server 裡執行對話。`/exit` 只會離開，對話繼續；用 `kt ui attach` 回來。必須給生物或 recipe，不接受 `--add` 與 `--channel`，並忽略 `--session` 與 `--no-session`。加上 `--url` 時，對話在那個 server 裡執行；server 要求登入時會先問你。為此啟動的 server 在沒有人使用兩分鐘後會自己停止。 |
| `--url` | 啟動、`attach` | 啟動器也會列出它的對話、或 `attach` 要連線的 KT server。預設是 `KT_SERVER_URL`，沒有則是這台電腦上的 server。 |
| `--pwd`、`--last`、`--here`、`--missing-images`、`--all-parts` | `resume` | 同 `kt resume`。 |
| `--creature` | `attach` | 先聚焦的生物（沒有指定時：root，否則特權生物，否則第一隻）。 |
| `--inline`、`--hybrid`、`--fullscreen` | 全部 | 這次執行的版面。 |

### `kt attach`

在 ktui 裡打開 KT server（`kt serve`、`kt web`、應用程式）中執行的對話。離開時只會斷開，對話繼續。`session` 是它的標題或代號。

```
kt attach [session] [--url URL] [--creature NAME] [--mode inline|hybrid|fullscreen]
kt attach --forget [--url URL]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--url` | str | `KT_SERVER_URL`，沒有則是這台電腦上的 server | 要連線的 KT server。 |
| `--creature` | str |（無）| 先聚焦的生物（沒有指定時：root，否則特權生物，否則第一隻）。 |
| `--mode` | `inline\|hybrid\|fullscreen` | 上次記住的 | 這次執行的版面。 |
| `--forget` | 選項 | 關 | 忘記為 `--url` 的 server 記住的登入；沒給時，忘記唯一記住的那個。 |

server 會問來的是誰時，直接在終端機裡回答：先是 host token，再來是帳號與密碼。登入會依 server 的位址和 API 金鑰一起記在這台電腦上，直到你忘記它，或 server 不再接受；設定 `KT_HOST_TOKEN` 就不會問 token。連線中斷時會怎樣，見[別處的伺服器](../guides/terminal-commands.md#別處的伺服器)。

### `kt setup`

加入供應商，也就是 KT 的模型來源。在終端機裡會提問，下面也可以安裝 `kt-biome`；其他要了還沒完成的，例如裝好但還沒登入的程式，會接著列出來。加上 `--source` 就不提問，適合腳本。

```
kt setup
kt setup --source key --key-env OPENAI_API_KEY [--provider openai] [--model NAME]
kt setup --source env --provider openai
kt setup --source server --url http://127.0.0.1:11434/v1 --model qwen3:8b
kt setup --source server --url https://api.example.com/v1 --key-env EXAMPLE_KEY [--api anthropic]
kt setup --source codex-cli
kt setup --approvals free
kt setup --tutorial
kt setup --check [--json]
```

- `--source`：`key`、`env`、`server`、`codex`、`openrouter`，其他程式的登入（`codex-cli`、`grok-cli`、`opencode`），或自己登入的程式（`claude-code`、`agy`）。寫出某個登入，就是允許 KT 讀取它（`codex-cli` 還允許把更新後的登入寫回 CLI 的檔案）；寫出某個程式，就會安裝它的套件。
- `--provider`：key 屬於哪一家公司。
- `--key-env NAME`：放著 key 的環境變數。`key` 會把它複製進 KT；`env` 每次讀取變數，不複製。
- `--url`：模型伺服器的位址，或清單裡沒有的供應商的位址；它的 key 從 `--key-env` 取得。
- `--api`：`--url` 後面是哪一種 API：`openai`（chat completions）、`responses` 或 `anthropic`。不寫時從位址判斷，大多數是 `openai`。
- `--model`：用來測試的模型。伺服器有好幾個模型時必填。還沒有能用的預設模型時，它會成為預設模型；已經有的話，預設模型保持原樣，要改用 `kt model default`。
- `--start`：`ready` 用 kt-biome 的生物開始，`own` 建立一隻你自己的簡單生物。
- `--approvals`：`ask` 或 `free`，生物改東西之前是否先詢問；見[改東西前先詢問](../guides/asking-before-changes.md)。
- `--tutorial`：在練習資料夾（設定資料夾裡的 `practice`）上五堂短課：生物、改東西前的詢問、頻道、背景工作，以及關掉再回來的對話。沒有模型時是示範，回答事先寫好，工具、檔案和詢問都是真的。
- `--check`：只說明有沒有能用的模型。有的時候 exit code 為 `0`。
- `--if-needed`：KT 已經設定過或用過時，什麼都不做。
- `--json`：以 JSON 印出結果。
- `--forget NAME`：不再使用另一個程式的登入。
- `--home-dir`: 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。
- `--lang`：`en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。預設為系統語言。

儲存之前，KT 會送一個簡短的請求給模型；沒有得到回答，就什麼都不改。exit code：`0` 已連接，`1` 失敗或離開，`2` 缺少資訊。

### `kt doctor`

檢查環境：設定目錄、已安裝套件、KT 自己的函式庫、終端機指令、桌面視窗支援、預設模型。沒有檢查失敗時 exit code 才是 `0`；只是還沒設定的（例如新安裝還沒有模型）以 `–` 標示，不算失敗。檢查之後會列出現在開放的事，和 **設定 → 安全檢查** 是同一份清單：讀取這台電腦上正在執行的伺服器；沒有伺服器時，只看這台電腦本身。這份清單不影響 exit code。

KT 的函式庫如果缺少、版本不合或少了檔案，會列出是哪一個，以及修復這份安裝的那一個指令。`PATH` 上有不只一個 KT 時，會全部列出並附上各自的移除指令；`kt --version` 也會列出。落後的套件以 `!` 列出。

```
kt doctor [target] [--llm NAME] [--ping] [--home-dir PATH]
```

- `target`：要以嚴格檢查建構的生物資料夾、配方或套件參照。看起來像寫錯的未知欄位、沒有意義的 sub-agent 欄位，KT 沒有的內建 sub-agent，以及配方寫了但團隊裡沒有的頻道或生物，以 `!` 列出，不算失敗。
- `--llm`：改檢查這個模型，而不是預設模型。
- `--ping`：另外進行一次真實（會計費）的模型呼叫。
- `--home-dir`: 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt triage`

把 KT 的問題交給這台電腦上的 Claude Code、Codex 或 Antigravity。agent 會問你出了什麼問題，查看 log、安裝狀況和你這一版的原始碼，告訴你找到什麼；要動手修或回報 issue 之前，都會先問你。

```
kt triage [--agent claude|codex|agy] [--model NAME] [--home-dir PATH]
```

- `--agent`：用哪個 agent；`agy` 也可以寫成 `antigravity`。不寫就啟動已安裝的那一個；有好幾個時會問你。
- `--model`：agent 使用的模型。
- `--home-dir`：設定資料夾不在 `~/.kohakuterrarium` 時，在這裡指定。

就算 KT 因為缺函式庫或檔案損壞而啟動不了，這個指令還是能用，也會把原因告訴 agent。

KT 會在 `~/.kohakuterrarium/triage/` 底下建一個資料夾，並在裡面啟動 agent。`context.md` 寫著版本、安裝方式、伺服器有沒有在執行、log 和設定放在哪裡，以及哪些檔案存有金鑰、token 或登入資料，agent 不可以讀；`triage-playbook.md` 寫著該怎麼查。這三個 agent 都沒裝時，`kt triage` 會印出一段話，你可以交給任何其他 agent。agent 讀到的內容會傳給它的廠商，和你平常跟它對話一樣。

### `kt validate`

分享之前檢查套件、生物或配方，不需要模型。

```
kt validate [target]
```

- `target`：套件（預設是目前的資料夾）、生物或配方的資料夾，或 `@套件`、`@套件/creatures/名稱` 這樣的參照。不必先安裝。

每個錯誤一行：`檔案:行號: 哪裡不對`。寫著「提醒：」的不是錯誤。沒有錯誤時 exit code 是 `0`，否則是 `1`。套件的程式碼會被匯入。`kt doctor 套件` 除了檢查這台電腦，也做同樣的檢查。見[檢查套件](../guides/packages.md#檢查套件)。

### `kt open`

在桌面 app 打開資料夾或 `.kohakutr` 紀錄檔。這台電腦上必須啟動過該 app 一次。

```
kt open <path>...
```

### `kt link`

把 Claude Code、Codex、agy 等連接到執行中的伺服器：由 KT 在團隊裡啟動、讓它從自己的視窗進一段對話，或讓它管理整個 KT。只打 `kt link` 會問是哪一種。見[連接 Claude Code、Codex、agy 等](../guides/connect-agents.md)。

```
kt link add [PROGRAM] [--model MODEL] [--name NAME] [--session NAME] [--url URL] [--home-dir PATH]
kt link invite [--privileged] [--at URL] [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link list [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link remove NAME [--session NAME | --kt] [--url URL] [--home-dir PATH]
```

- `add`：由 KT 在對話裡啟動 Claude Code（`claude-code`）、使用你的 ChatGPT 訂閱模型的生物（`codex`）或 Antigravity（`agy`）；沒有開著的對話時，在目前的資料夾開一個。不寫 `PROGRAM` 就會問。缺少的套件會自動安裝。
- `invite`：印出要交給 agent 的那一行。代碼只能用一次，10 分鐘內有效。
- `list`：邀請了誰、在哪段對話或管理整個 KT，以及現在有沒有在聽、從什麼時候起沒在聽。
- `remove`：請 agent 離開；它的金鑰隨即失效。
- `--privileged`：agent 可以改動整張圖，和你自己加入的生物相同。
- `--at`：agent 在另一台電腦時，它連到這個伺服器的位址。
- `--session`：對話的 id 或名稱；開著好幾個時，`invite` 需要它。
- `--kt`：不是一段對話，而是整個 KT：agent 和 Gems 一樣管理它。
- `--url`：要詢問的 KT 伺服器；預設是這台電腦上 `kt serve` 啟動的那個。
- `--home-dir`: 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

agent 自己用的是 `kt-link`（`kt link` 後面接 `join`、`who`、`send`、`ask`、`wait`、`read` 等是同一個程式）；`kt-link --help` 列出它的指令。

### `kt shims`

替沒有放上 PATH 的安裝，把 `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 放到 PATH。

```
kt shims {install | status | check | uninstall}
```

- `install`：在 PATH 上的資料夾建立這些指令。加上 `--add-to-path`，資料夾還不在 PATH 上時，
  會一起加進目前使用者的 PATH。
- `status`：它們在哪裡、該資料夾是否在 PATH 上。
- `check`：新開的終端機會不會啟動另一個 `kt`。會的話，它說出那一個在哪裡、用什麼指令移除，並以 3 結束。
  `--shell` 是那個終端機用的 shell，預設是你的。
- `uninstall`：移除它建立的指令。

在 Windows 上用 pip 安裝時，它不建立任何東西，而是告訴你改用 `pipx install kohakuterrarium`。

---

## 套件

### `kt install`

從市集、git 網址、資料夾或 zip 檔安裝套件，連同它需要的其他套件。

```
kt install <source> [-e|--editable] [--name <name>] [--no-deps]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `-e`、`--editable` | flag |（無）| 寫一個 `<name>.link` 指向來源，而不是複製內容。 |
| `--name` | str | 從 URL/路徑推得 | 覆寫安裝的套件名稱。 |
| `--no-deps` | flag |（無）| 不安裝套件宣告的 Python 相依套件。 |

`<source>` 可以是：

- Marketplace 名稱：`@name`、`@name@version` 或 `@source/name`。
- Git 網址，後面可以加 `@版本` 指定 tag、分支或 commit（clone 到 `~/.kohakuterrarium/packages/<name>`）。
- 資料夾（複製進去；加 `-e` 則是連結）。
- Zip 檔的路徑或網址。

套件沒裝成，或裝好了但缺了需要的 Python 函式庫時，以代碼 1 結束。

### `kt uninstall`

移除已安裝的套件。你在裡面改過的檔案會留在 `~/.kohakuterrarium/package-changes/` 底下。用 `-e` 安裝的套件只會移除連結，資料夾會留著，指令也會告訴你在哪裡。不寫名稱時，會列出已安裝的套件，並說明怎麼移除 KohakuTerrarium 本身：[`kt self-uninstall`](#kt-self-uninstall)。

```
kt uninstall [<name>]
```

### `kt update`

更新一個從 git 或市集安裝的套件，或用 `--all` 更新全部。連結和複製進來的會跳過，但會補上缺少的 Python 函式庫。你自己的修改[會保留](../guides/packages.md#你改過的檔案)。

```
kt update [target] [--all]
```

| 選項 | 型別 | 說明 |
|---|---|---|
| `--all` | flag | 更新每一個 git 來源的套件。 |

### `kt edit`

用 `$EDITOR` (沒有則 `$VISUAL`、最後 `nano`，Windows 上是記事本) 打開生物或生態瓶 config。

```
kt edit <target>
```

`target` 是套件參照 (`@pkg/creatures/name`)；`@` 可以省略。

### `kt marketplace`

瀏覽套件，並管理 `kt install @<name>` 查找的來源。見[套件](../guides/packages.md)。

```
kt marketplace {list | add | remove | reset | refresh | search | info}
```

| 子指令 | 形式 | 說明 |
|---|---|---|
| `list` | `list` | 已設定的來源。 |
| `add` | `add <url> [--alias NAME]` | `url` 是指向 `registry.yaml` 的 https URL。`--alias` 為來源取短名。 |
| `remove` | `remove <url or alias>` | |
| `reset` | `reset` | 還原內建的來源清單。 |
| `refresh` | `refresh` | 清掉快取並重新抓取所有來源。 |
| `search` | `search [query] [--tag T] [--author A] [--json]` | `query` 比對名稱與描述。 |
| `info` | `info <spec>` | `@name`、`@name@version` 或 `@source/name`。 |

---

## 設定：`kt config`

每個指令都接受 `--home-dir PATH`：伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt config show`

印出 CLI 用到的每個 config 檔路徑。

### `kt config path`

印出某個 config 的路徑，對象可以是：`home`、`llm_profiles`、`api_keys`、`mcp_servers`、`ui_prefs`。

```
kt config path [name]
```

### `kt config edit`

用 `kt edit` 的編輯器打開 config 檔。不給名字預設打開 `llm_profiles`。

```
kt config edit [name]
```

### `kt config provider` (別名：`kt config backend`)

管理模型的供應商。

#### `kt config provider list`

列出每個供應商的名稱、類型、身分、自帶的工具和位址（Base URL）。

#### `kt config provider models`

`kt config provider models <provider>` 會抓取目前的目錄並印出推論用的 ID。清單由這台電腦上的程式產生時（例如 Claude Code），程式的版本會接著寫到 stderr。加上 `--save <model-id>` 會用回報的上限建立本地 preset；該供應商下已有同一模型的 preset 時，會印出它的名稱。支援目錄的供應商也會出現在設定頁的模型瀏覽器。

#### `kt config provider add`

會一項一項問：類型、位址（Base URL）、`api_key_env`、供應商的身分，以及要讓生物使用哪些供應商自帶的工具。類型有 `openai`、`anthropic`、`codex`、`grok-subscription`，以及已安裝的套件帶來的。

```
kt config provider add [name]
```

`kt config provider add` 跟 `kt config provider edit` 走同一條互動路徑；差別只在 `edit` 要求傳 positional name 且會預填現有值。

#### `kt config provider edit`

欄位同 `add`，預填現有值。

```
kt config provider edit <name>
```

#### `kt config provider outage`

```
kt config provider outage [name] [on | off | default] [--tries N] [--first-wait SECONDS]
```

供應商的[服務沒有回應時](configuration.md#服務沒有回應時)，生物怎麼做。不給名稱時列出你能用的供應商，只給名稱時顯示那一個。`--tries 0` 表示沒有上限，`default` 回到預設值。`on` 也讓 `kt run --task` 與管線輸入等待；它們只在供應商或生物有設定時才等。修改從下一次出問題時開始生效，執行中的生物也一樣。

#### `kt config provider delete`

```
kt config provider delete <name> [--presets | --no-presets]
```

`--presets` 會一起刪除該供應商的 preset，`--no-presets` 會保留它們。兩者都沒給時，在終端機裡會列出名稱並詢問，在指令稿裡則保留。保留的 preset 在重新加入同名供應商後就能繼續使用。指令會說明哪些設定（例如預設模型或某個 Gems）現在沒有可用的模型。

### `kt config llm` (別名：`kt config model`、`kt config preset`)

管理 LLM preset。

#### `kt config llm list`

每個模型一行：`provider/name`、供應商自己的名稱、可用的變體（在 `@` 後面），以及哪一個是預設。列出你自己的 preset，加上已有金鑰或已登入的供應商的內建 preset。

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--all` | flag |（無）| 列出所有內建 preset。`✓` 表示可以使用，`·` 表示它的供應商還沒有金鑰。 |

#### `kt config llm show`

印出一個模型的所有設定：名稱、供應商、類型、模型 ID、`max_context` / `max_output`、位址、`api_key_env`、temperature、推理強度、service tier、現在選的選項、有哪些選項和寫法（例如 `anthropic/claude-opus-5.6@reasoning=xhigh`），以及 `extra_body`。

```
kt config llm show <name>
```

#### `kt config llm add`

互動式。會問是否把新 preset 設成預設 (預設 No)。

```
kt config llm add [name]
```

#### `kt config llm edit`

```
kt config llm edit <name>
```

#### `kt config llm delete`

```
kt config llm delete <name>
```

#### `kt config llm default`

不給引數時印出目前預設。給 `name` 就設成預設。

```
kt config llm default [name]
```

### `kt config key`

管理存起來的 API key。

#### `kt config key list`

欄位：provider、api_key_env、來源 (`stored`/`env`/`missing`)、遮罩過的值，以及這把金鑰是不是在休息、額度用完或不被接受。有[好幾把金鑰](../guides/models-and-keys.md#一家供應商用好幾把金鑰)的供應商，每把一行，寫出名稱，依使用順序排列。

#### `kt config key set`

把 API key 存到 `~/.kohakuterrarium/api_keys.yaml`。沒給 `value` 時會遮罩提示輸入。這台電腦上執行中的 KT 會在下一輪採用。`<provider>` 也可以是對話裡那一行給出的名稱（如 `session-key:…`），用來補上[對話缺少的金鑰](../guides/sessions.md#對話裡的金鑰和密碼)。

```
kt config key set <provider> [value] [--name NAME]
```

沒寫 `--name` 時是第一把金鑰，會取代原本那把。寫了 `--name`，就更換那個名稱的金鑰；沒有這個名稱時，加在其他金鑰後面。

用登入的供應商（例如 `codex`、`grok-subscription`）不收 key：指令會說怎麼登入，什麼都不存，以 `1` 結束。

#### `kt config key delete`

清除存起來的 key (供應商的條目本身保留)。

```
kt config key delete <provider> [--name NAME]
```

有好幾把金鑰時，用 `--name` 指定要刪哪一把；沒寫的話，`kt` 只列出名稱，什麼都不刪。

#### `kt config key first`、`kt config key rotate`

`first` 讓某一把金鑰排在最前面。`rotate off` 之後，第一把金鑰被拒絕時 KT 不會改用別把；預設是 `on`。

```
kt config key first <provider> <name>
kt config key rotate <provider> {on | off}
```

### `kt config login`

`kt login` 的別名，包括 `--device-auth`。見 [Auth](#auth)。

### `kt config mcp`

管理全域 MCP server 目錄 (`~/.kohakuterrarium/mcp_servers.yaml`)。

- `list`：顯示檔案路徑與 server 清單。
- `test <name>`：把伺服器啟動一次並列出它的工具，或說明為什麼不能用。
- `add [name] [指令 | URL | JSON]`：伺服器的 README 給的內容，例如 `kt config mcp add npx -y @playwright/mcp@latest`（[看得懂哪些](../guides/mcp.md#貼上-readme-給的內容)）。沒有給時，`kt` 會請你貼上。直接按 Enter 就一項一項問：transport（`stdio`、`streamable_http` 或 `sse`；也接受 `sse` 的舊名稱 `http`）、command、args、env、URL、headers 和連線時限。args、env 和 headers 用 JSON 寫。不認識的 transport 會被拒絕，並列出可以用的。
- `edit <name>`：互動式編輯。
- `delete <name>`：移除條目。

### `kt config spawn`

顯示或設定整個 KT 的[生成上限](configuration.md#生成上限)：被開出來的生物最多可以再開多少隻。執行中的 KT 從下一次開生物起就照新的值。

```
kt config spawn {show | set first <數字|unlimited|default> | set ratio <0-1|default>}
```

### `kt config attention`

顯示或設定整個 KT 裡，生物什麼時候讀頻道的訊息（[頻道訊息什麼時候讀](configuration.md#頻道訊息什麼時候讀)）。執行中的 KT 從下一則訊息起就照新的值。

```
kt config attention {show | set <欄位> <值|default>}
```

`<欄位>` 是 `mode`（`addressed`、`everyone`、`named`）、`quiet_seconds`、`messages`、`pause_seconds` 或 `active_turns`。

### `kt config node`

顯示或選擇伺服器的生物在哪裡執行（[節點 process](configuration.md#節點-process-nodejson)）。伺服器在啟動時讀取。`idle_minutes 0` 表示 process 永不結束。

```
kt config node {show | set process <same|separate|default> | set idle_minutes <分鐘|default>}
```

### `kt config compaction`

顯示或設定由誰摘要長對話，以及閒置的對話從多少 token 起在供應商的快取到期前摘要（[壓縮](../guides/sessions.md#壓縮)）。`on` 是 100,000 token。

```
kt config compaction {show | set model <供應商/名稱|default> | set when_idle <token 數|on|off>}
```

### `kt config pictures`

顯示或設定所有生物[畫圖用的模型](../guides/models-and-keys.md#畫圖用的模型)，以及最近的圖片每次一起送幾張。`list` 列出你能用的模型（`✓`）、你自己加的，和選中的那個（`*`）；`--all` 列出全部。`add` 把清單裡沒有的模型加到你的某個供應商底下。

```
kt config pictures list [--all]
kt config pictures {show | set model <供應商/模型|default> | set last_pictures <0-16|default>}
kt config pictures add <供應商> <模型> [--format openai|gemini|codex]
kt config pictures delete <供應商> <模型>
```

### `kt config voice`

顯示或選擇在網頁和 App 的輸入框[用講的時候](../guides/voice.md)由哪個模型轉成文字，以及你常講的名字。`list` 列出你能用的模型（`✓`）、你自己加的，和選中的那個（`*`）；`--all` 列出全部。`words` 把詞加進清單，加上 `--remove` 則是拿掉。`download` 下載這台電腦用的模型，用 `Ctrl+C` 停下來，下次會繼續。

```
kt config voice list [--all]
kt config voice {show | set <供應商/模型|default>}
kt config voice add <供應商> <模型>
kt config voice words [--remove] [<詞> …]
kt config voice {download | delete} <名稱>
```

### `kt config downloads`

KT 從哪裡下載檔案（[下載不動時](../guides/downloads.md)）。`show` 也會列出這個網路目前從別處下載的東西。

```
kt config downloads {show | set kind <automatic|official|china|default> | set own <https://START/=https://MIRROR/ ...|default>}
```

### `kt config logs`

顯示或設定 KT 幾天後刪除自己的[log](configuration.md#記錄檔-logsjson)；`0` 表示全部保留。

```
kt config logs {show | set keep_days <天數|default>}
```

### `kt config moved`

告訴 KT 一個搬走的資料夾現在在哪裡，讓提到舊位置的對話、專案、保存的記憶、連結的套件和 MCP 伺服器都找得到它（[備份與搬家](../guides/back-up-and-move.md)）。舊位置可以是另一種系統的路徑。不帶參數會列出告訴過的；兩次都寫舊位置就會忘記它。執行中的 KT 會立刻跟上。

```
kt config moved [<舊資料夾> <新資料夾>]
```

### `kt config drive`

透過 Studio 的設定介面管理 [Drive 執行期設定](configuration.md#drive-設定-drive-settingsyaml)（`~/.kohakuterrarium/drive-settings.yaml`）。儲存與套用是分離的——純 CLI 沒有執行中的引擎，所以 `apply` 報告有效性，而不是一次活替換。

```
kt config drive {show | registrations | set <field> <value> | apply}
```

- `show`：執行期 enabled 狀態 + tuning + 每個註冊項的 enabled 狀態。
- `registrations`：列出已安裝的 Drive 註冊項及其 enabled / 載入狀態。
- `set <field> <value>`：設一個執行期欄位或切換一個註冊項，然後儲存（CAS 檢查）。欄位形式：執行期欄位（`enabled true`、`max_active_per_creature 8`、`retry.max_attempts 3`）或 `registration:<name> on|off`（例如 `registration:generic on`）。不存在的名稱會報錯，並列出可用的名稱。
- `apply`：校驗已儲存設定能否解析；報告 `restart_required` / `rejected`（執行中的伺服器在重啟時，或在設定頁按**套用**後，才拾取有效檔案）。

---

## Auth

### `kt login`

對某個供應商做驗證。

```
kt login [<provider>] [--device-auth] [--home-dir PATH]
```

- 沒有 `base_url` 的 `codex` 後端：在這台電腦的瀏覽器中用 ChatGPT 登入，完成後回到 `127.0.0.1` 的 1455 或 1457 埠。透過 SSH、沒有桌面，或兩個埠都被占用時，會印出一個網址和一個代碼，可在任何裝置上輸入；`--device-auth` 直接使用代碼。token 存在 `~/.kohakuterrarium/codex-auth.json`。設定了 `base_url`（自訂的 OpenAI Responses endpoint）時改為詢問 API key。
- `kt login grok-subscription` 顯示登入指引，以 `1` 結束。用 `grok login` 登入，確認 `grok models` 顯示 grok.com 後，執行 `kt setup --source grok-cli`，讓 KT 使用這個登入。這個後端無法使用 cursor.com 的登入。如果 xAI 是在 OpenCode 裡登入的，改執行 `kt setup --source opencode`。
- API-key backend：遮罩提示輸入，存到 `~/.kohakuterrarium/api_keys.yaml`。
- 經由自己套件登入的供應商：會說出是哪個套件；KT 不保存它的 key。
- 不給供應商時列出它們的名稱，並以 `2` 結束。
- `--home-dir`: 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

---

## Model

### `kt model`

`kt config llm list`、`default`、`show` 的簡短寫法。

```
kt model list [--all]
kt model default <name>
kt model show <name>
```

---

## 用量與費用：`kt usage`

```bash
kt usage [days]
```

這台電腦的對話最近幾天（預設 7 天，包含今天）用了多少 token、花了多少錢：總計，以及依日期、模型、用途、生物與對話分開。下面列出 KT 已登入的訂閱還剩多少。見[費用](../guides/cost.md)。

---

## 歷史搜尋：`kt history`

`kt search` 與 `kt embedding` 是 `kt history search` 與 `kt history index` 的簡寫。

### `kt history index`、`kt embedding`

為已存的對話建 FTS 與向量索引。`<session>` 接受名字前綴、完整檔名或路徑；除了 `.kohakutr` 也認舊的 `.kt` 副檔名。

```
kt embedding <session> [--provider ...] [--model ...] [--dimensions N]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--provider` | `auto\|model2vec\|sentence-transformer\|api` | `auto` | `auto` 是 `model2vec`，沒有它時用 `sentence-transformer`。 |
| `--model` | str | 視供應商而定 | 該供應商對應的 model，含別名如 `@tiny`、`@best`、`@multilingual-best`。 |
| `--dimensions` | int |（無）| Matryoshka 截斷 (較短的向量)。 |

### `kt history rebuild`、`kt memory rebuild`

離線重建整個對話的搜尋索引（在旁邊的 `.kt-search` 裡），並壓縮紀錄檔，去掉舊版寫在裡面的索引。舊格式的檔案保持原樣：對話改在旁邊的新檔案裡繼續，指令會說是哪一個。舊名 `kt memory rebuild` 仍可使用。

```bash
kt history rebuild <session> [--dry-run] [--vectors auto|drop|rebuild]
                          [--provider auto|model2vec|sentence-transformer|api]
                          [--model ...] [--dimensions N]
```

`--vectors` 預設是 `auto`：已有向量時，在終端機裡會詢問怎麼處理，指令稿則必須指定 `drop` 或 `rebuild`。Provider、model 與 dimensions 用於重建向量；不給時沿用這段對話上次索引所用的。更新開始後若維護失敗，請讓對話保持停止，直到重建成功或還原備份。備份、相容性與復原說明見[歷史搜尋指南](../guides/history-search.md)。

### `kt history search`、`kt search`

搜尋對話的歷史。`<session>` 接受的形式跟 `kt embedding` 相同 (舊的 `.kt` 也認)。會先索引新事件，對話執行中也一樣。

```
kt search <session> <query> [flags]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--mode` | `fts\|semantic\|hybrid\|auto` | `auto` | 搜尋模式。Auto 在有向量時使用 hybrid，否則使用 FTS。 |
| `--agent` | str |（無）| 只看某隻 agent 的事件。 |
| `--type` | `user\|text\|tool_call\|tool_result\|trigger\|channel\|subagent` |（全部）| 只看這種類型的事件。可重複。 |
| `--tool` | str |（無）| 只看這個工具或 sub-agent 的呼叫與結果。 |
| `-k` | int | `10` | 最多回傳幾筆。 |

---

## Drive 記錄：`kt drive`

`kt drive` 非互動式地管理一個已保存對話裡的 [Drive](../concepts/multi-agent/drive.md) 記錄——它經 Studio resume 該對話（Studio 解析該節點的 Drive 設定）、跑一個操作、印出穩定表格或 `--json`，然後關停。

```
kt drive --session <id> [--json] {list | show | create | assign | transition | deliveries | replay}
```

- `--session <id>`（必填）：對話名稱/前綴或 `.kohakutr` 路徑。
- `--json`：輸出 service 的 DTO 格式，而不是表格。

| 子指令 | 形式 | 說明 |
|---|---|---|
| `list` | `list [--status active,blocked] [--kind K] [--mine] [--graph ID]` | 遮蔽後的列。 |
| `show` | `show <drive_id>` | 完整記錄（用它讀當前 revision）。 |
| `create` | `create --kind K --title T [--scope graph\|creature] [--creature ID] [--graph ID] [--priority N] [--spec-json JSON]` | operator 擁有的 Drive。`--scope creature` 需要 `--creature`；對話有多個圖時需要 `--graph`。 |
| `assign` | `assign <drive_id> <creature> --revision N` | 指派給一個圖成員。 |
| `transition` | `transition <drive_id> <status> --revision N [--reason R]` | pause/resume/cancel/…；`active` 也會重新開始一個已取消的。 |
| `deliveries` | `deliveries <drive_id>` | 投遞歷史。 |
| `replay` | `replay <delivery_id>` | 重放一個死信投遞。 |

`assign` 和 `transition` 要加上 `--revision N`；沒有寫時會失敗，並請你重新讀取，不會悄悄蓋掉別人的修改。exit code 給腳本用（見 [Exit code](#exit-code)）。提出或核准完成（`propose`、`approve`）、`unassign` 和換擁有者，要用 HTTP API 或互動式的 `/drives`，這個指令做不到。

---

## Gems：`kt gems`

[Gems](../guides/gems.md) 是照看你整個 KT、會自己醒來的生物。Gems 住在 KT server 裡：每個指令都向執行中的 server 發出，沒有就在背景啟動一個。舊名 `kt gem` 仍可使用。

```
kt gems [--json] {list | new | show | open | wake | rest | diary | work | connect | chat | set | remove}
```

- `--json`：印出 server 的回答。`<name>` 是名稱或 id。

| 子指令 | 形式 | 說明 |
|---|---|---|
| `list` | `list` | 所有 Gems 與各自下次醒來的時間。預設子指令。 |
| `new` | `new [name] [--for TEXT] [--folder PATH] [--model M] [--creature C] [--rhythm day\|patrol\|steady] [--remember]` | 設定一個新的，它立刻醒來。不給名稱時，用一種寶石的名字。它看得到整個 KT；`--folder` 是請它特別留意的資料夾，可以給多次。`--remember`：讓它記得以前的事；KT 會為它安裝 kt-biome，有新的事才會另外用 token。 |
| `show` | `show <name>` | 狀態與所有設定。 |
| `open` | `open <name>` | 在終端 UI 裡和它說話。 |
| `wake` | `wake <name>` | 立刻叫醒，休息中也一樣。 |
| `rest` | `rest <name> [--end]` | 休息到隔天早上；`--end` 結束休息。 |
| `diary` | `diary <name> [-n N]` | 它做了什麼，最新的在前（預設 10 筆）。 |
| `work` | `work <name> [words ...] [--wake WHEN]` | 未完成的清單；帶文字則新增一項。 |
| `connect` | `connect <name> [--app APP]` | 一步一步連接聊天應用（例如 Discord）的機器人；在終端機裡會問是哪一個；`--app` 直接指定。見[指南](../guides/gems.md#在-discord-裡)。 |
| `chat` | `chat <name> [--place NAME [--kind mine\|group] [--everybody on\|off] [--collect SECONDS] [--typing on\|off] [--hear NAME] [--ignore NAME] [--forget]] [--check] [--disconnect BOT]` | 連到了哪裡、誰會被聽到；加上參數就是修改。 |
| `set` | `set <name> <key=value ...>` | 修改設定，見[指南](../guides/gems.md#設定)。 |
| `remove` | `remove <name>` | 連同清單與日記一起移除。它的對話留著。 |

---

## Web 與桌面 UI

### `kt web`

在終端機裡執行網頁伺服器，直到你按 Ctrl+C。這台電腦上已經有你的 KT 在執行時，在終端機裡不加 `--host`、`--port`、`--dev` 的 `kt web` 會說出它在哪裡、打開它的頁面，然後結束。

```
kt web [flags]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 在哪個位址上等連線。 |
| `--port` | int | `8001` | 綁定 port。被佔用會自動遞增。指定後，會在執行中的 KT 旁邊再開一個。 |
| `--dev` | flag |（無）| 不需要先 build 前端（另外執行 `vite dev`）。 |
| `--log-level` | 同 `kt run` | `INFO`，寫進 log 檔 | 指定後，log 也會顯示在終端機裡。 |

### `kt app`

在桌面視窗裡打開 KT（需要 pywebview：`pip install "kohakuterrarium[desktop]"`）。

```
kt app [--port 8001] [--log-level ...]
kt app --quit
```

- 裡面住著 Gems 時，關閉視窗後 KT 會繼續執行；下一次 `kt app` 會打開它的視窗。見[指南](../guides/desktop-app.md#kt-app-和-gems)。
- `--quit`：結束沒有視窗的 KT。視窗還開著時不做任何事，並以 1 結束；請在視窗裡結束。

### `kt serve`

Web server 的 daemon 管理。process 狀態存在 `~/.kohakuterrarium/run/web.{pid,json,log}`。

#### `kt serve start`

以 detached 方式啟動 server process。單獨執行 `kt serve` 等於用預設值做同一件事；選項要寫在 `start` 後面。

```
kt serve start [flags]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 在哪個位址上等連線。 |
| `--port` | int | `8001` | 用哪個連接埠。 |
| `--dev` | flag |（無）| 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |
| `-f`、`--foreground` | flag |（無）| 在這個終端機裡執行，不 detach。`status` 與 `stop` 也找得到它。 |
| `--no-resume` | flag |（無）| 不還原 server 上次停止時正在執行的對話。 |
| `--mode` | `standalone\|lab-host` | `standalone` | `lab-host` 另外接受其他電腦上的 worker；見[多台電腦](#多台電腦)。 |
| `--lab-bind` | host:port | `127.0.0.1:8100` | `lab-host`：worker 連線的位址。 |
| `--lab-token` | str | 自動產生並存在 `<config dir>/host-token` | `lab-host`：worker 必須出示的共享 token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 設定目錄；會設定 `KT_CONFIG_DIR`。 |

磁碟滿了也能啟動，用來看已有的內容。如果連伺服器的記錄都存不下，指令會說明，並給出結束它的指令，因為 `status` 和 `stop` 找不到它。

#### `kt serve stop`

伺服器儲存對話後結束；有生物在工作時，指令會寫出它們的名字。超過 `--timeout` 秒，伺服器不管在做什麼都會被結束。

```
kt serve stop [--timeout 30] [--home-dir PATH]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--timeout` | float | `30` | 有序結束可以用的秒數。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve restart`

先 `stop`，再用執行中的 server 啟動時的選項 `start`。接受 `stop` 的 `--timeout` 與 `start` 的所有選項；這次給的選項會取代之前的。`--no-resume` 只對這次重新啟動有效。

裝好另一個版本的 KT 之後，背景伺服器的頁面上方會出現橫幅告訴你，上面的按鈕做的是同一件事。

KT 2.x 的 server 也這樣換到已安裝的版本。2.x 只記錄了位址、連接埠、`--dev` 和 log 等級：`--mode`、`--lab-bind`、`--lab-token` 要再給一次。

```
kt serve restart [--timeout 30] [flags of start]
```

#### `kt serve status`

印出伺服器是否在執行，以及位址、process 編號、版本、git commit 與 log。上一個伺服器沒有收尾就結束時會說明，並以 1 結束。

```
kt serve status [--home-dir PATH]
```

- `--home-dir`: 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

#### `kt serve at-login`

在這位使用者登入時啟動伺服器，不開視窗。預設關閉。

```
kt serve at-login [on | off | status] [start 的旗標]
```

選項和 `start` 相同，但沒有 `--dev`、`--foreground` 與 `--lab-token`。`on` 會記住它們，以及說明 KT 的檔案在哪裡、誰能連進來的 `KT_*` 變數。不加字時說明目前的狀態。它只屬於這位使用者，不需要管理員權限：在 Windows 是名為 **KohakuTerrarium** 的啟動應用程式，在 macOS 是 launch agent，在 Linux 是使用者的 systemd unit。當機後伺服器會再次啟動；`kt serve stop` 之後則停到下次登入。

#### `kt serve logs`

讀 `~/.kohakuterrarium/run/web.log`。

```
kt serve logs [--follow] [--lines 80] [--home-dir PATH]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--follow` | flag |（無）| 一直顯示新的 log。 |
| `--lines` | int | `80` | 一開始印的行數。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve tunnel`

用手機使用執行中的伺服器，見[在外面使用](../guides/use-from-outside.md)。不加動作時會開啟網址、印出 QR code，並詢問是否允許裝置。

```
kt serve tunnel [--way <way>] [--machines] [--home-dir PATH] [status | close | remove <id> | forget <way> | page [<address>] | allow-public [<address>] | refuse-public [<address>]]
```

| 參數 | 說明 |
|---|---|
| `status` | 網址、已配對的裝置與網頁，以及上次拒絕了什麼。 |
| `close [--way <way>]` | 關閉所有網址，或只關指定的那一個。在家中網路配對的裝置會留在清單中，只能用臨時網址的裝置會跟著移除；也能用其他網址的裝置會留著，直到你移除它。 |
| `remove <id>` | 移除已配對的裝置或電腦，並中斷它的連線。 |
| `forget <way>` | 忘記 `cloudflare-fixed` 或 `ngrok` 的設定與它的裝置。已經建立的東西會留在你在該公司的帳號裡。 |
| `page [<address>]` | 印出代碼，讓另一個 KT 的網頁使用這個 KT，並詢問是否允許。加上那個網頁的網址時，還會印出已填好代碼的連結。只用於沒有登入的 KT。 |
| `allow-public [<address>]`、`refuse-public [<address>]` | KT 沒有登入時，放行經由 tunnel 或公開網域名稱來的請求，因為你自己的 tunnel 或 proxy 會檢查誰能進來；以及改回拒絕。桌面版要加上你的 proxy 的網址：`allow-public my-pc.tail1234.ts.net`；`refuse-public` 不寫網址就全部收回。 |
| `--way` | 裝置如何連到這台電腦。`home`：家中網路。`cloudflare-quick`：透過 Cloudflare 的臨時網址（實驗功能），電腦上沒有 `cloudflared` 時會下載它。`cloudflare-fixed`：Cloudflare 上你自己網域的名稱。`ngrok`：你的 ngrok 帳號的網址。後兩種第一次使用時會詢問設定。 |
| `--machines` | 開啟或關閉給別的網路的電腦用的入口（讓生物在那些電腦上執行）：印出一台電腦要用的 `kt join` 指令，並詢問是否允許。 |
| `--home-dir` | 伺服器以 `--home-dir` 啟動時，它的設定資料夾。 |

---

## 多台電腦

見 [使用多台電腦](../guides/laboratory.md)。

### `kt host`

在前景執行 lab host：等於 `kt serve start --mode lab-host --foreground`，其他電腦連得到 worker 用的連接埠。網頁只有這台電腦打得開，要用 `--host` 才會開放。

```
kt host [flags]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 網頁開在哪個位址；`0.0.0.0` 讓其他電腦也能連。 |
| `--port` | int | `8001` | HTTP port。 |
| `--lab-bind` | host:port | `0.0.0.0:8100` | worker 連線的位址。 |
| `--lab-token` | str | `KT_HOST_TOKEN`, `<config dir>/host-token` | worker 必須出示的共享 token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 這個 host 的設定目錄。 |
| `--dev` | flag |（無）| 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |

### `kt lab-client` (別名：`kt client`)

把這台電腦以 worker 身分連到 lab host，在前景執行。

```
kt lab-client --host <ws-url> --token <token> [flags]
```

| 選項 | 型別 | 預設 | 說明 |
|---|---|---|---|
| `--host` | URL |（無）| host 的 `--lab-bind` 位址，例如 `ws://192.168.1.10:8100`。 |
| `--token` | str |（無）| host 的 `--lab-token`。 |
| `--name` | str | 這台電腦的名稱 | 這個 worker 的名稱，在 host 上必須唯一。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 這個 worker 的設定目錄：金鑰、OAuth token、profile、對話。 |
| `--session-dir` | path | `<home-dir>/sessions` | 紀錄檔的位置。 |
| `--heartbeat-interval` | 秒 | `5.0` | 心跳間隔，要大於 0。 |
| `--log-level` | 同 `kt run` | | |

host、token 與名稱也能來自 `KT_HOST_URL`、`KT_HOST_TOKEN`、`KT_CLIENT_NAME`，或設定目錄裡的 `client.yaml`：見[不用旗標的伺服器設定](#不用旗標的伺服器設定)。

### `kt join`

讓這台電腦替別的網路裡的 KT 工作。位址與配對碼由那個 KT 顯示：設定 → **電腦**，或 `kt serve tunnel --machines`。

```
kt join <address> <code> [--name NAME] [--at-login]
kt join <new address>
kt join [--leave]
```

有配對碼時，它會顯示一個數字，等那邊允許，之後和 `kt client` 一樣在這個終端機裡工作。只給位址時，把同一個 KT 的新位址告訴 worker，沒有在執行就啟動它，不需要重新配對。什麼都不給時，列出這台電腦替哪些 KT 工作、連線的狀態，以及從什麼時候起連不上。

| 參數 | 說明 |
|---|---|
| `<address>` | 照另一個 KT 顯示的填，例如 `brave-river.trycloudflare.com`。 |
| `<code>` | 只能用一次，5 分鐘內有效。在終端機裡沒有給時會詢問。 |
| `--name` | 這台電腦在那個 KT 上的名稱，預設是電腦的名稱。搭配 `--leave` 或新的位址時，指定是哪一個 worker。 |
| `--at-login` | 在背景執行，每次登入這台電腦時自己連回來。之後也可以用 `kt service install --client --name NAME` 設定。 |
| `--leave` | 不再替那個 KT 工作。那邊也會解除配對；沒能通知到時，會提醒你到那邊移除這台電腦。存放對話的資料夾會留著。 |
| `--home-dir` | worker 的設定目錄，預設是 `~/.kohakuterrarium`；第二個 worker 用 `~/.kohakuterrarium-workers` 底下的資料夾。 |

不帶 `--host`、`--token` 直接執行 `kt lab-client`，就會把配對過的 worker 再啟動，container 或服務裡也一樣。

### `kt machine`

把[用 SSH 連得到的伺服器](../guides/laboratory.md#加入一台用-ssh-連得到的伺服器)變成這個 KT 的電腦。它會請正在執行、用同一個設定目錄的 KT 處理；指令結束後，連線由那個 KT 維持。

```
kt machine
kt machine add <user@server> [--folder FOLDER]
kt machine again <name>
kt machine remove <name> [--keep] [--anyway]
```

不帶動作時，列出伺服器和各自的狀態。`add` 會顯示每一步，直到伺服器加入完成或遇到問題；按 Ctrl+C 就交給 KT 繼續。伺服器要密碼時，在終端機裡它也會把金鑰放過去。

| 參數 | 說明 |
|---|---|
| `<user@server>` | 你平常給 `ssh` 的內容，也可以是 SSH 設定裡的名稱。 |
| `--folder` | KT 在那裡用的資料夾，取代 `~/.local/share`，例如較大的磁碟。 |
| `again` | 排除問題後，立刻再連一次。 |
| `remove` | 結束那裡的工作，並刪除 KT 放在那裡的東西。 |
| `--keep` | 把 KT 和對話留在伺服器上。 |
| `--anyway` | 就算那裡最後寫的內容沒有傳過來，也刪除那裡的 KT。 |
| `--home-dir` | 執行中的 KT 的設定目錄，不是平常那個時才需要。 |

### `kt service`

`--client` 管理[登入時啟動](../guides/laboratory.md#登入時啟動-worker)的 worker。在 Linux 上加 `sudo` 時，安裝與管理整台電腦的 systemd unit，見 [systemd 部署](../guides/deployment-systemd.md)。

```
kt service {install | uninstall | status | edit} {--host | --client | --all} [flags]
```

`kt service join [--name NAME]` 讓這台電腦上[被主機中斷連線](../guides/laboratory.md#中斷一台電腦的連線)的 worker 重新加入，不需要指定角色。

必須指定一種角色：`--host`（lab host）、`--client`（worker）或 `--all`（兩者在同一個服務）。`--name` 指定 `--client` 的 worker：不給時是 `worker-1`；對登入時啟動的 worker，`status` 與 `edit` 則是全部。`install` 另外接受：

| 選項 | 預設 | 說明 |
|---|---|---|
| `--home-dir` | `/var/lib/kohakuterrarium…`；登入時啟動的 worker：`~/.kohakuterrarium` | 設定目錄。對 `--client`：各 worker 資料夾的上層目錄。 |
| `--host-url` |（無）| `--client`：lab host 的 WebSocket URL。 |
| `--host-token` | `--host` 會自動產生 | 共享 token。 |
| `--http-host`、`--http-port` | `127.0.0.1`、`8001` | `--host`、`--all`：網頁開在哪個位址；`0.0.0.0` 讓其他電腦也能連。 |
| `--lab-bind` | `0.0.0.0:8100` | `--host`、`--all`：worker 連線的位址。 |
| `--no-install` |（無）| 把檔案寫到目前目錄，而不安裝；Windows、macOS：只說會做什麼。 |

---

## 管理

### `kt admin`

Web server 的 token、使用者帳號與邀請。見[登入與 token](../guides/authentication.md)。

每個指令都接受 `--home-dir PATH`：伺服器的資料夾，如果它啟動時另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

| 指令 | 說明 |
|---|---|
| `kt admin set-host-token` | 產生並儲存 host token。 |
| `kt admin rotate-host-token` | 換掉它；既有 client 會失去存取權。 |
| `kt admin show-host-token` | 印出它。 |
| `kt admin show-host-qr [--url URL]` | 讓手機與這個 host 配對的 QR code。看到畫面的人都能連進來。`--url` 是手機要用的位址（預設：這台電腦的 LAN 位址，連接埠 `8001` 或 `KT_SERVE_PORT` 的值）。 |
| `kt admin set-admin-token` | 產生並儲存 admin token。 |
| `kt admin users list` | |
| `kt admin users add <username> [--role user\|admin] [--limited] [--folder PATH]` | 預設角色：`user`。帳號預設受信任：什麼都能用，實際上能讀取主機上的所有內容。加上 `--limited` 時只有自己的工作資料夾和每個 `--folder`，不能執行指令。`'<電腦>: <路徑>'` 表示已連線電腦上的資料夾。 |
| `kt admin users grant <username>` / `kt admin users demote <username>` | 把使用者升為管理員，或把管理員降為使用者。 |
| `kt admin users trust <username>` | 這個帳號什麼都能用。 |
| `kt admin users limit <username> [--folder PATH]` | 限制為自己的工作資料夾和每個 `--folder`，不能執行指令。正在執行的生物會停止。 |
| `kt admin users give <username> <session>` | 把這台電腦上[一段對話的副本](../guides/give-a-copy.md)送給帳號：檔案、名稱或標題都可以。 |
| `kt admin users reset-password <username>` | 詢問兩次新密碼，並讓該使用者登出。對話都保留。 |
| `kt admin users disable <username>` / `kt admin users enable <username>` | 停用時也會撤銷該使用者的登入。 |
| `kt admin users delete <username> [--yes]` | 一併刪除該使用者的登入階段與 API token。`--yes` 略過確認。 |
| `kt admin invitations list` | 未使用的邀請。 |
| `kt admin invitations create [--role user\|admin] [--limited] [--folder PATH] [--expires-in-hours N]` | 預設不會過期。`--limited` 和 `--folder` 與 `users add` 相同。 |
| `kt admin invitations revoke <id>` | |
| `kt admin migrate --from-shared-state --to-user <username> [--dry-run]` | 把共用的 UI 偏好、專案與對話移給某個使用者。開著的對話留在原處，exit code 為 `1`。`--dry-run` 只印出會移動什麼。 |

### `kt self-update`

更新由 launcher 管理的安裝（安裝腳本或桌面 app）。用 pip 安裝的請用 pip 更新。用[套件管理工具](../guides/package-managers.md)安裝的，它會列出該執行的指令，並以 2 結束。見 [應用更新](../guides/app-update.md)。

```
kt self-update [flags]
```

| 選項 | 說明 |
|---|---|
| `--check-only` | 印出最新版本。有更新時 exit code 為 `0`，已是最新為 `1`，查不到為 `2`。 |
| `--dry-run` | 印出會安裝什麼。 |
| `--rollback` | 回到先前安裝的版本。 |
| `--channel` | `stable`、`beta` 或 `nightly`；會記住供之後更新使用。 |
| `--feed-url` | 使用另一個發佈來源；會記住。 |
| `--pin` | 停在這個版本；會記住。空字串則清除。 |

### `kt self-uninstall`

從這台電腦移除 KohakuTerrarium，不管它是怎麼安裝的。它會列出要移除和要留下的東西並問一次：背景伺服器、伺服器與 worker 的登入啟動項目、KT 做的指令與它們在 PATH 裡的項目、一行安裝的執行環境，以及 KT 下載的東西。由 pip、uv、pipx、[套件管理工具](../guides/package-managers.md)或桌面應用程式安裝的程式會留下，最後一行會寫出移除它的指令。

```
kt self-uninstall [--purge] [-y|--yes]
```

- `--purge`：連同對話、設定、金鑰與套件（整個 `~/.kohakuterrarium`）、生物的桌面，以及 KT 存在系統鑰匙圈裡的內容一起移除。生物用的專案副本裡有別處沒有的成果時，那份副本會留下。
- `-y`、`--yes`：不詢問。

什麼都沒有移除時，exit code 是 `1`。[哪些移除、哪些留下](../guides/terminal-commands.md#移除-kt以後再回來)。

---

## Extension

### `kt extension list`

列已安裝套件提供的所有工具、外掛、LLM preset、Drive registration。Editable 安裝會標註。

### `kt extension info`

顯示套件 metadata，加上它的生物、生態瓶、工具、外掛、LLM preset、Drive registration。

```
kt extension info <name>
```

### `kt extension new`

建立一個馬上能用的小套件，讓你改成自己的：一個工具、一個有設定的外掛、一隻兩者都用的生物，和一個測試。內容就是[第一個套件](../tutorials/first-package.md)裡的那一個。指令也會說接下來的兩步：怎麼安裝，怎麼和它的生物說話。

```
kt extension new <name> [--ui] [--dir .]
```

- `--ui`：改為建立網頁介面用的套件：一個設定區段和一個側邊面板（[UI 擴充](../guides/ui-extensions.md)）。
- `--dir`：要建立在哪個資料夾（預設為目前目錄）。

---

## MCP

### `kt mcp list`

列出一隻生物啟動時有哪些 MCP server。每個都列出 transport、command、URL、args，以及環境變數與 header 的名稱。

```
kt mcp list --agent <path>
```

MCP server 也可以放在 `~/.kohakuterrarium/mcp_servers.yaml` 的全域目錄裡，由 [`kt config mcp`](#kt-config-mcp) 管理。每隻生物也都會得到那些 server；自己的條目同名時以自己的為準。`kt mcp list` 兩種都列出來，也列出目前資料夾所屬[專案](../guides/mcp.md#伺服器給誰用)的，寫明各從哪來，也寫明哪些在這隻生物關掉了。

### `kt mcp logout`

清除某個 MCP server 的 OAuth 登入。

```
kt mcp logout <name> [--agent <path>]
```

`--agent` 會在該 agent 的設定裡查找 server，而不是全域目錄。

### `kt mcp-serve`

把 KT 的工具以需驗證的 MCP server 提供給其他程式。見 [MCP 伺服器](../guides/mcp-server.md)。

| 指令 | 說明 |
|---|---|
| `kt mcp-serve setup [flags]` | 問答式設定，或用 `--non-interactive` 搭配下列選項。 |
| `kt mcp-serve start [--temporary] [--wait SECONDS]` | 把目前目錄註冊為工作區，並以已儲存的設定啟動；沒有設定或加上 `--temporary` 時，使用 Cloudflare 的臨時網址。電腦上沒有 `cloudflared` 時會下載它。`--wait`：等待公開位址回應的秒數（1 到 120）。不加時，固定位址幾次檢查失敗後就不再等待，最多 30 秒；臨時網址為 120 秒。位址沒有回應時 exit code 為 1，即使服務已在本機執行。 |
| `kt mcp-serve restart [--wait SECONDS]` | 套用變更後的設定。臨時網址會換成新的。 |
| `kt mcp-serve stop` | |
| `kt mcp-serve status` | |
| `kt mcp-serve url [--configured]` | 連線 URL。`--configured`：下次啟動會使用的 URL。`openai` 模式下顯示要在 ChatGPT 中選擇的通道。 |
| `kt mcp-serve rotate` | 換新密鑰；endpoint 必須已停止。 |
| `kt mcp-serve workspace add <name> <path>` | 註冊資料夾。 |
| `kt mcp-serve workspace list` | |
| `kt mcp-serve workspace remove <name> [--force]` | |
| `kt mcp-serve migrate --workspace <path> --name <name> [--legacy-state-dir <path>]` | 匯入舊版的 endpoint。 |

全部都接受 `--home-dir <path>`（另一個設定目錄）；除了 `url` 之外也都接受 `--json`。

`setup` 的選項：

| 選項 | 說明 |
|---|---|
| `--non-interactive` | 不詢問；沒給的值沿用已儲存的設定。 |
| `--mode` | `cloudflare-quick`（臨時網址，適合先試試）、`ngrok`、`cloudflare-fixed` 或 `cloudflare`（你自己的網域）、`openai`（OpenAI 自己的通道，供 ChatGPT 使用）或 `external`（HTTPS 入口由你自己維護）。 |
| `--origin` | 公開的 HTTPS 位址，不含路徑。`cloudflare-quick` 與 `openai` 模式不使用。 |
| `--port` | 本機 port。 |
| `--ngrok-bin`、`--ngrok-config`、`--clear-ngrok-config` | ngrok 程式與設定檔。 |
| `--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials` | Cloudflare tunnel。 |
| `--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file` | OpenAI 的通道：它的程式、ID，以及只放金鑰的檔案。 |
| `--probe-proxy`、`--clear-probe-proxy` | 檢查公開位址時使用的本機 HTTP proxy。 |
| `--config`、`--clear-config` | 列出要提供的工具與委派目標的 YAML 檔。 |

---

## 檔案路徑

| 路徑 | 用途 |
|---|---|
| `~/.kohakuterrarium/` | Home。 |
| `~/.kohakuterrarium/llm_profiles.yaml` | LLM preset 與供應商。 |
| `~/.kohakuterrarium/api_keys.yaml` | 儲存的 API key。 |
| `~/.kohakuterrarium/mcp_servers.yaml` | 全域 MCP server 目錄。 |
| `~/.kohakuterrarium/ui_prefs.json` | UI 偏好設定。 |
| `~/.kohakuterrarium/ui_prefs_devices.json` | 每台裝置自己的樣子：主題、大小、版面、各欄的寬度。 |
| `~/.kohakuterrarium/codex-auth.json` | Codex OAuth token。 |
| `~/.kohakuterrarium/sessions/*.kohakutr` | 存起來的對話 (舊的 `*.kt` 也接受)。 |
| `~/.kohakuterrarium/packages/` | 已安裝套件 (複製或 `.link` 指標)。 |
| `~/.kohakuterrarium/run/web.{pid,json,log}` | Web daemon 狀態。 |
| `~/.kohakuterrarium/logs/` | log，每個 process 一個；[`logs.json`](configuration.md#記錄檔-logsjson) 決定保留多久。 |
| `~/.kohakuterrarium/config.toml`、`auth.db` | 伺服器的 token 與帳號；見[登入與 token](../guides/authentication.md)。 |
| `~/.kohakuterrarium/host-token` | worker 向 lab host 出示的 token。 |
| `~/.kohakuterrarium/host.yaml`、`client.yaml` | [不用旗標的伺服器設定](#不用旗標的伺服器設定)。 |
| `~/.kohakuterrarium/drive-settings.yaml`、`spawn.json`、`node.json` | [Drive](configuration.md#drive-設定-drive-settingsyaml)、[生成上限](configuration.md#生成上限)、[節點 process](configuration.md#節點-process-nodejson)。 |
| `~/.kohakuterrarium/ktui.json` | ktui 的版面、主題與語言。 |
| `~/.kohakuterrarium/projects.json` | 專案。 |
| `~/.kohakuterrarium/marketplace-sources.json` | `kt marketplace` 的來源。 |

## 環境變數

| 變數 | 用途 |
|---|---|
| `EDITOR`、`VISUAL` | `kt edit` / `kt config edit` 用的編輯器。 |
| `VIRTUAL_ENV` | `kt --version --verbose` 會印出。 |
| `<PROVIDER>_API_KEY` | 每個供應商的 `api_key_env` 指到的變數。 |
| `KT_LOOP_STALL_MS` | 伺服器 process：事件迴圈超過這麼多毫秒沒有回應時，記錄它停在哪裡。預設 `500`，最小 `20`；設為 `0` 則關閉。見[服務部署](../guides/serving.md#伺服器停止回應時)。 |
| `KT_LOOP_STALL_LOG_SECONDS` | 伺服器 process：兩筆此類記錄之間的最短間隔（秒）。預設 `10`。 |
| `KT_LOOP_END_SECONDS` | 伺服器 process、`kt run`、`kt resume`：套件的程式碼執行這麼多秒都沒有 `await` 就結束它；等待中的呼叫是十倍。預設 `60`；設為 `0` 則不結束。 |
| `KT_SECRET_STORE` | API 金鑰存放的位置：`file` 或 `keychain`。優先於設定裡的開關，此時開關會鎖住。 |
| `KT_NODE_PROCESS` | 伺服器 process：`separate` 讓生物在自己的 process 裡執行，`same` 則在伺服器裡。優先於 `node.json`；見[節點 process](configuration.md#節點-process-nodejson)。 |
| `KT_<SHELL>_PATH` | 覆寫指定 shell 的 executable（例如 `KT_BASH_PATH`）；優先於 `KT_SHELL_PATH`。 |
| `KT_SHELL_PATH` | 在沒有指定 shell 專用覆寫時，覆寫 `bash` 工具使用的 shell executable。 |
| `KT_CONFIG_DIR` | 設定、金鑰、對話、套件與 web daemon 狀態檔所在的目錄（預設 `~/.kohakuterrarium`）。 |
| `KT_SESSION_DIR` | 覆寫 CLI、Studio 與 web API 的對話目錄（預設 `<KT_CONFIG_DIR>/sessions`）。產生的檔案跟著對話放在旁邊的 `*.artifacts/` 目錄。 |
| `KT_SERVER_URL` | 沒給 `--url` 時，`kt ui` 與 `kt attach` 使用的 KT server。 |
| `KT_HOST_TOKEN` | `kt ui`、`kt attach`、`kt link` 與 `kt gems` 向要求 host token 的 server 送出的 token；對 lab host 與它的 worker 則是共享 token。 |
| `KT_LOG_STDERR` | `1` 讓任何 KT 程式也把 log 寫到 stderr。 |
| `KT_KTUI_RENDERER` | ktui 的版面：`inline`、`hybrid` 或 `fullscreen`。選項優先於它，它優先於上次記住的版面。 |
| `KT_SESSION_SUMMARY_SOURCE` | 對話的一行摘要從哪裡來：`llm`、`compaction`、`heuristic` 或 `off`。優先於設定裡的選擇。 |
| `KT_VOICE_BACKEND` | `cpu`：[在這台電腦上聽寫的模型](../guides/voice.md#模型)不使用顯示卡。 |
| `KT_SANDBOX_ALLOW_UNLOCK` | `1` 允許放寬已鎖定的 [sandbox](builtin-plugins.md)。 |
| `KT_CREATURES_DIRS`、`KT_TERRARIUMS_DIRS` | 伺服器 process：另外尋找生物與 recipe 的資料夾，以逗號分隔。 |
| `KT_MARKETPLACE_SOURCES`、`KT_MARKETPLACE_CACHE_TTL` | marketplace 的來源（以逗號分隔），以及清單保留幾秒（預設 `3600`）。見[套件](../guides/packages.md)。 |
| `KT_DOWNLOAD_SOURCES` | `automatic`、`official` 或 `china`，以及 `https://START/=https://MIRROR/`，用空白隔開。有設時以它為準。見[下載不動時](../guides/downloads.md)。 |
| `KT_AUTH_*` | token 與帳號：見[登入與 token](../guides/authentication.md)。 |
| `KT_UI_DEV` | 開發 [UI 擴充](../guides/ui-extensions.md)時使用。 |
| `KT_SWITCH_INTERVAL_MS` | 伺服器 process（`kt web`、`kt serve`、`kt app`、lab worker）：忙碌的 Python 執行緒佔用直譯器多久後讓給其他執行緒。預設 `0.1`；設為 `python` 則保留 Python 內建的 5 ms。數值越大，讀取長對話期間其他請求越慢。 |
| `KT_GC_THRESHOLDS` | 伺服器 process：垃圾回收門檻，格式為 `gen0,gen1,gen2`。預設 `50000,20,10`；設為 `python` 則保留 Python 內建的值。一次完整回收會暫停所有執行緒，每百萬個物件約 0.1 秒。數值越大回收越少，互相參照成環的物件也會在記憶體中停留更久。 |
| `KT_STARTUP_TRACE`、`KT_STARTUP_ORIGIN_NS` | 把啟動過程的各個時間點寫進檔案；見[測量啟動時間](../dev/testing.md#測量啟動時間)。 |

### 不用旗標的伺服器設定

`kt serve start`、`kt lab-client` 與 container 用的 `kt-aio` 也從環境變數與 YAML 檔讀取設定。選項優先於變數，變數優先於檔案。檔案依序是（後面的優先於前面的）：`/etc/kohakuterrarium/<role>.yaml`、設定目錄裡的 `<role>.yaml`，以及 `KT_CONFIG_FILE` 指定的檔案。`<role>` 對 `kt serve start` 是 `host`，對 `kt lab-client` 是 `client`，對 `kt-aio` 是 `all`。

| 變數 | 鍵 | 設定 |
|---|---|---|
| `KT_HTTP_HOST`、`KT_HTTP_PORT` | `http.host`、`http.port` | `host`、`all`：`--host` 與 `--port`。 |
| `KT_LAB_BIND` | `lab.bind` | `host`、`all`：`--lab-bind`。 |
| `KT_HOST_TOKEN`、`KT_LAB_TOKEN` | `lab.token` | `host`、`all`：`--lab-token`。前者優先於後者。 |
| `KT_AUTO_RESUME` | `auto_resume` | `host`：`false` 等於 `--no-resume`。 |
| `KT_HOST_URL`、`KT_HOST_TOKEN` | `host_url`、`host_token` | `client`：`--host` 與 `--token`。 |
| `KT_CLIENT_NAME` | `client_name` | `client`：`--name`；`all`：裡面那個 worker 的名稱。 |
| `KT_SESSION_DIR` | `session_dir` | `client`：`--session-dir`。 |
| `KT_HEARTBEAT_INTERVAL` | `heartbeat_interval` | `client`：`--heartbeat-interval`。不是大於 0 的數字就當作沒設定，並寫進紀錄檔。 |
| `KT_ENDS_WITHOUT_HOST_HOURS` | `ends_without_host_hours` | `client`：[用 SSH 連的](../guides/laboratory.md#加入一台用-ssh-連得到的伺服器) worker 沒有工作時，多少小時等不到主機就結束；沒設定時是 24。 |
| `KT_LOG_LEVEL` | `log_level` | `client`：`--log-level`。 |
| `KT_CONFIG_DIR` | `home_dir` | `--home-dir`。 |

`kt host` 的 worker 位址只看 `--lab-bind`，不會讀這裡的 `KT_LAB_BIND`。

## Exit code

- `0`：成功。
- `1`：一般錯誤。
- `2`：引數錯誤或缺少引數。
- 任務（`--task`）和用管線傳入的文字另外還有 `124`、`130`、`143`、`129`；見 [`kt run`](#kt-run)。
- `kt edit` 和 `kt config edit`：編輯器的 exit code。
- `kt drive` 用一套擴充碼好讓腳本分支：`0` ok、`1` 錯誤、`2` 用法、`3` 衝突（revision 變了——重新拉取）、`4` 未找到、`5` 權限拒絕。出錯的原因寫到 stderr。

## 互動式 prompt

這些指令可能會進入互動式 prompt：

- 新安裝後的 `kt`、`kt setup`、`kt login`。
- `kt resume` 沒給引數、有好幾個符合，或對話的資料夾或圖片不見時。
- `kt config` 底下 `provider`、`llm`、`mcp` 的所有 `... add`、`... edit`、`... delete`（`mcp delete` 不詢問）、`kt config key delete`，以及沒給值的 `kt config key set`。
- `kt history rebuild`，當對話已有向量時。
- `kt gems connect`、`kt serve tunnel`、`kt mcp-serve setup`、`kt mcp-serve start`。
- `kt admin users add`、`reset-password`、`delete`；`kt service uninstall`；`kt self-uninstall`。

## 套件參照語法

`@<pkg-name>/<path-inside-pkg>` 會解析到 `~/.kohakuterrarium/packages/<pkg-name>/<path-inside-pkg>`，或跟 `<pkg-name>.link` 走。`kt run`、`kt ui`、`kt info`、`kt edit`、`kt doctor` 與 `--add` 都接受。

## Slash 指令

在 `kt run --mode tui`、`kt run --mode cli` 與 `kt ui` 裡，輸入列接受 slash 指令：`/help` 列出全部，`/exit` 離開。見 [builtins.md#user-commands](builtins.md#使用者命令)。

## 延伸閱讀

- 概念：[邊界](../concepts/boundaries.md)、[對話持久化](../concepts/impl-notes/session-persistence.md)。
- 指南：[快速開始](../guides/getting-started.md)、[對話](../guides/sessions.md)、[生態瓶](../guides/terrariums.md)。
- 參考：[設定](configuration.md)、[內建模組](builtins.md)、[HTTP API](http.md)。

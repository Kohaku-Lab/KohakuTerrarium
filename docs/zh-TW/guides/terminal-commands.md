---
title: 終端機指令（kt-ui、kt-cli、kt-tui）
summary: 用一行指令為終端機安裝 KohakuTerrarium，在 kt-ui 裡和生物一起工作，讓工作階段在背景繼續，以及管理安裝。
tags:
  - guides
  - cli
  - tui
  - install
---

# 終端機指令

在終端機裡，你會用到兩個指令：

- **`kt-ui`**：和生物一起工作。它打開 KohakuTerrarium 的[終端機介面](ktui.md) ktui。
- **`kt`**：管理其他的事，例如設定、登入、套件、`kt serve` 與更新。

`kt-cli` 與 `kt-tui` 是用固定版面打開的 `kt-ui`（見下方）；`kt ui`、`kt cli`、`kt tui` 是同樣的指令，寫成 `kt`
的子指令。

## 用一行指令安裝

Linux 與 macOS：

```sh
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

Windows PowerShell：

```powershell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

它只為你的使用者安裝，不需要管理員權限，也不需要你自己有 Python：

| 內容 | 位置 |
|---|---|
| 終端機用的 Python 與啟動器 | `~/.kohakuterrarium/runtime/terminal/` |
| 發佈版本本身（桌面應用程式用的是同一份） | `~/.kohakuterrarium/runtime/versions/` |
| `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` | `~/.local/bin/`（Windows：`%LOCALAPPDATA%\KohakuTerrarium\bin\`） |

在 Windows 上，安裝程式會把指令所在的資料夾加進你的使用者 PATH。在 Linux 與 macOS 上，`~/.local/bin` 通常已經在
PATH 裡；不在的話，安裝程式會在你的 shell 啟動檔加上一行有標記的設定。`kt self-uninstall` 會把它們移除。

最後，安裝程式會在同一個終端機打開 [`kt setup`](../reference/cli.md#kt-setup)。離開它不會影響已經完成的安裝。

選項：

| | Linux / macOS（`... \| sh -s -- ...`） | Windows（寫在 `irm` 之前） |
|---|---|---|
| 發佈頻道（`stable`、`beta`、`nightly`） | `--channel nightly` | `$env:KT_CHANNEL = "nightly"` |
| 不修改 PATH | `KT_NO_MODIFY_PATH=1` | `$env:KT_NO_MODIFY_PATH = "1"` |
| 不打開設定流程 | `KT_NO_SETUP=1` | `$env:KT_NO_SETUP = "1"` |
| 不使用 `~/.kohakuterrarium`，改放別處 | `KT_CONFIG_DIR=...` | `$env:KT_CONFIG_DIR = "..."` |

提供的版本有 Linux（x64、arm64）、Apple 晶片的 macOS 與 Windows x64。其他系統請用 pip 安裝（見下方）。

### 更新與移除

```sh
kt self-update             # 你的頻道裡最新的版本，裝在目前版本的旁邊
kt self-update --rollback  # 回到上一個版本
kt self-uninstall          # 移除 KT，工作階段、設定與金鑰會留下
kt self-uninstall --purge  # 連這些也移除
```

有新版本時，`kt-ui` 會告訴你。新舊版本並排安裝，一次切換過去。

### 改用 pip、pipx 或 uv

```sh
pipx install "kohakuterrarium[ktui]"     # 或：uv tool install "kohakuterrarium[ktui]"
```

`ktui` 這個選用套件會帶來 `kt-ui` 需要的 kohakutui；沒有它時，`kt-cli` 與 `kt-tui` 會執行較早的前端。
`kt self-update` 只用於啟動器管理的安裝；用 pip 安裝的請用 pip 更新。

### 移除 KT，以後再回來

不管 KT 是怎麼安裝的，都用 `kt self-uninstall`。它會列出要移除和要留下的東西，問你一次；如果程式本身是 pip、uv、pipx、套件管理工具或桌面應用程式裝的，最後會告訴你移除程式的那一行指令。

| | `kt self-uninstall` | 加上 `--purge` |
|---|---|---|
| 背景伺服器，以及伺服器與 worker 的登入啟動 | 移除 | 移除 |
| KT 做的指令、它們在 `PATH` 裡的位置、一行安裝的執行環境 | 移除 | 移除 |
| KT 下載的東西：Chromium、`cloudflared`、`computer` 用的程式 | 移除；需要時 KT 會再下載 | 移除 |
| 工作階段、設定、金鑰、套件、保留瀏覽器的登入 | 留在 `~/.kohakuterrarium` | 移除 |
| 生物的桌面 | 留下 | 移除 |
| 系統鑰匙圈裡的金鑰與登入 | 留下 | 移除 |

再裝一次 KT，用同樣或別的方式都行，它會接著用留下的東西。原本有登入啟動的話，請再打開一次。

請在 `pip uninstall`、`uv tool uninstall`、`apt remove` 之類的指令之前執行：那些只移除程式。程式已經移除的話，再裝一次並執行 `kt self-uninstall`，或自己刪除 `~/.kohakuterrarium/browser/program`、`~/.kohakuterrarium/computer` 和 `~/.kohakuterrarium/remote-access/programs`。

- `apt remove` 和 `dnf remove` 也會結束背景的伺服器與 worker，更新時不會。
- 開在終端機裡的 KT 會繼續執行，直到你關掉它；指令會寫出它的處理程序編號。
- pip 會留下它為 KT 安裝的函式庫。KT 有自己的虛擬環境時，刪除那個資料夾即可。
- 同一台電腦上還有別的 KT 時，兩者共用的東西會留下。
- `sudo kt service install` 建立的服務只會列出來，並附上給管理員的指令。

## `kt-ui`

```sh
kt-ui                                         # 啟動畫面
kt-ui @kt-biome/creatures/general             # 啟動一隻生物（或一個生態瓶）
kt-ui general --add critic --channel reviews  # 臨時組成的團隊
kt-ui resume [query | --last]                 # 已儲存的工作階段
kt-ui attach [session]                        # 在 KT 伺服器裡執行的工作階段
```

啟動畫面在同一份清單裡列出：

- **執行中**：在背景的 KT 伺服器裡執行的工作階段。`enter` 連上去，`→` 可以停止它。
- **最近**：已儲存的工作階段，用標題或你在裡面說過的話搜尋。`enter` 繼續，`→` 可以重新命名或刪除。只有在你選擇時，才會一起刪除它的
  圖片、影片與其他檔案。
- 每個套件的**生物與生態瓶**，可以直接啟動。

`--inline`、`--hybrid`、`--fullscreen` 選擇這一次的版面，不寫就用記住的那一個（用 `/renderer` 或在設定
裡修改）。其他選項（`--llm`、`--session` / `--no-session`、`--log-level`、`--log-stderr`）和 `kt run` 相同。

### 關掉終端機後仍繼續的工作階段

```sh
kt-ui --daemon @kt-biome/creatures/general
```

這會讓工作階段在背景的 KT 伺服器裡執行，而不是在終端機裡。`/exit` 離開後它會繼續工作；`kt-ui attach`（或啟動畫面的
「執行中」）可以從任何終端機回到它，也可以同時從好幾個終端機或網頁介面連上。連著的時候，`/stop` 會在伺服器裡停止
它；它仍然保存著，可以恢復。

背景伺服器就是 `kt serve` 執行的那一個。沒有伺服器時，`--daemon` 會啟動一個，並在最後一個工作階段結束兩分鐘後自行
停止。伺服器比目前安裝的版本舊時（啟動之後更新過），會在沒有工作階段時重新啟動。連著這台機器上的伺服器時，除錯
頁面的日誌也會顯示伺服器的日誌。

### 別處的伺服器

```sh
kt-ui attach --url https://kt.example.org
```

會打開另一台電腦上的 KT 裡的工作階段。那個 KT 要求 host token 或帳號時，ktui 會問你，並把登入和
API 金鑰一起記在這台電腦上。要忘記它：在 ktui 裡用 `/logout`，或執行 `kt attach --forget --url https://kt.example.org`。
伺服器不再接受時，ktui 會忘記它、說明原因，再問一次。

生物在伺服器那台電腦上工作，所以 `@` 補全的是那裡的檔案，`!` 指令也在那裡、在生物的資料夾執行，那一行會寫出是哪台電腦。
不能執行指令的帳號會看到說明。`/attach`、貼上的路徑和 `alt+v` 用的是你面前這台電腦的檔案，ktui 會隨訊息一起送過去。

網頁和其他終端機可以同時打開同一個工作階段。別人送出、回答、停止和選擇的，每一邊都會馬上顯示；還沒送出的文字只有你自己有。

連線中斷時可以繼續輸入。輸入框上方有一行會說連線中斷了，還有幾則訊息沒有到伺服器。訊息、對詢問的回答、小工具裡的點擊和頻道裡的發言
都會等著，連線恢復後依順序送出，每則只送一次；`ctrl+x` 把最後一則等著的訊息拿回輸入框。離開時，ktui 會印出始終沒有
到達伺服器的內容，方便你複製。

### 第一次執行

單獨執行 `kt` 會打開 `kt-ui`。還沒有連接模型時，它會啟動你的第一隻生物，並列出在這台電腦上找到的登入、金鑰與本機模型
伺服器，以及其他所有連接方式。你可以先輸入：訊息會等著，有模型可以回答時就送出。接著它會問，生物在改東西之前要不要先
問你。`/setup` 隨時可以打開同一份清單；`ctrl+k` 加上設定的名稱，或 `/login`，可以修改個別的供應商。

從原始碼執行時沒有任何套件，它會先問要不要安裝 `@kt-biome`。回答「n」就從一隻你自己的簡單生物開始；之後可以用
`kt install @kt-biome` 安裝。

## `kt-cli` 與 `kt-tui`

- **`kt-cli`** 以 `inline` 版面打開 `kt-ui`，對話就在終端機的捲動內容裡（你選過 `hybrid` 時就用它；不會打開全螢幕）。
- **`kt-tui`** 以全螢幕打開 `kt-ui`。

它們的參數和 `kt-ui` 相同。較早的前端，也就是 rich prompt-toolkit CLI 與 Textual TUI，在這一個版本裡仍可用
**`legacy-cli`** 與 **`legacy-tui`** 打開；沒有安裝 kohakutui 時，`kt-cli` / `kt-tui` 執行的也是它們。

## 其他安裝方式的指令：`kt shims`

```bash
kt shims status      # 指令在哪裡、有沒有在 PATH 上
kt shims install     # 把 kt / kt-ui / kt-cli / kt-tui / kt-link 放進 ~/.local/bin
kt shims uninstall   # 移除它建立的那些
```

用 pip 裝在虛擬環境時，指令在那個環境的 `bin/` 裡；`kt shims install` 會把它們連結到使用者的資料夾。它不會修改你的
shell 設定檔：資料夾不在 PATH 上時，它會印出要加的那一行。在 Windows 上建議用 pipx，它會替你管理 PATH。

### 安裝桌面應用程式時

打開 **設定 → 桌面應用程式 → 終端機指令**。這個開關會把指令寫進使用者的資料夾並加進 PATH（Windows 是使用者的登錄值，
macOS 是 `~/.zprofile` 裡一段有標記的設定），不需要管理員權限；關掉就會把兩者移除。這些指令使用應用程式內建的直譯器與
版本，所以會跟著應用程式更新。在 Windows 上解除安裝應用程式時，這些指令、它們的 PATH 設定和由應用程式在登入時
啟動的 worker 會一起移除；一行安裝的指令保持不變。`kt shims install` / `uninstall` 做同樣的事，但不動 PATH。

`kt doctor` 在其他檢查之外，也會列出這些指令的狀態。

---
title: 終端機指令（kt、kt ui、kt attach）
summary: 用一行指令替終端機裝 KohakuTerrarium、在 ktui 裡跟生物一起工作、讓對話在背景繼續，以及管理安裝。
tags:
  - guides
  - cli
  - tui
  - install
---

# 終端機指令

KT 的所有功能都在一個指令 `kt` 裡。只打 `kt` 打開[終端機介面](ktui.md) ktui；後面接別的詞就做那一件事：

| 想做什麼 | 指令 |
|---|---|
| 跟一隻生物或一個團隊一起工作 | `kt`、`kt ui <creature>`、`kt resume` |
| 連上本機或別處伺服器裡跑著的對話 | `kt attach` |
| 交代一件事、讀回答，[寫進 script 或 CI](scripts.md) | `kt run <creature> --task "..."` |
| 接上模型，查看和修改設定 | `kt setup`、`kt login`、`kt model`、`kt config` |
| 找以前講過的話、看花了多少 | `kt history search`、`kt usage` |
| 安裝生物和其他[套件](packages.md) | `kt install`、`kt update`、`kt marketplace` |
| 照顧 [Gems](gems.md)、[目標](goal.md)或[外面來的 agent](symbionts.md) | `kt gems`、`kt drive`、`kt link` |
| 跑[伺服器](serving.md)、[從手機連](use-from-outside.md)、加[另一台電腦](laboratory.md) | `kt serve`、`kt client`、`kt service`、`kt admin` |
| 查哪裡出問題 | `kt doctor` |

這一頁講安裝、啟動和移除；每個指令和選項見[指令參考](../reference/cli.md)。

## 用一行指令安裝

Linux 和 macOS：

```sh
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

Windows PowerShell：

```powershell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

它只替你的使用者安裝，不用管理員權限，也不需要你自己裝 Python：

| 內容 | 位置 |
|---|---|
| 終端機用的 Python 和啟動器，每個版本各放一個資料夾 | `~/.kohakuterrarium/runtime/terminal/` |
| 發佈版本本身（桌面應用程式用同一份） | `~/.kohakuterrarium/runtime/versions/` |
| `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` | `~/.local/bin/`（Windows：`%LOCALAPPDATA%\KohakuTerrarium\bin\`） |

Windows 上，安裝程式把指令資料夾加進使用者 PATH。Linux 和 macOS 上 `~/.local/bin` 通常已經在 PATH 裡；不在的話，安裝程式在你的 shell 啟動檔加一行有標記的設定。`kt self-uninstall` 會拿掉。

如果新開的終端機會先找到較舊的 `kt`，例如 conda 裡用 pip 裝的，安裝程式最後會告訴你它在哪裡、用什麼指令移除。在那之前，用完整路徑 `~/.local/bin/kt` 啟動新的。

最後安裝程式在同一個終端機打開 [`kt setup`](../reference/cli.md#kt-setup)。離開它不影響已經完成的安裝。

選項：

| | Linux / macOS（`... \| sh -s -- ...`） | Windows（寫在 `irm` 之前） |
|---|---|---|
| 發佈頻道（`stable`、`beta`、`nightly`） | `--channel nightly` | `$env:KT_CHANNEL = "nightly"` |
| 不改 PATH | `KT_NO_MODIFY_PATH=1` | `$env:KT_NO_MODIFY_PATH = "1"` |
| 不開設定流程 | `KT_NO_SETUP=1` | `$env:KT_NO_SETUP = "1"` |
| 不用 `~/.kohakuterrarium`，放別處 | `KT_CONFIG_DIR=...` | `$env:KT_CONFIG_DIR = "..."` |

有 Linux（x64、arm64）、Apple 晶片的 macOS 和 Windows x64 的版本。其他系統用 pip 裝（見下面）。

### 更新和移除

```sh
kt self-update             # 你的頻道裡最新的版本，裝在目前版本的旁邊
kt self-update --rollback  # 回到上一個版本
kt self-uninstall          # 移除 KT，對話、設定與金鑰會留下
kt self-uninstall --purge  # 連這些也移除
```

有新版本時 ktui 會告訴你。新舊版本並排安裝，一次切過去。

### 改用 pip、pipx 或 uv

```sh
pipx install "kohakuterrarium[ktui]"     # 或：uv tool install "kohakuterrarium[ktui]"
```

apt、dnf、Homebrew 和 winget 上也有 KT：見[套件管理工具](package-managers.md)。

`ktui` 這個 extra 帶來 `kt ui` 需要的 kohakutui；沒有的話 `kt cli` 和 `kt tui` 跑較早的介面。`kt self-update` 只管啟動器裝的；pip 裝的用 pip 更新。

### 移除 KT，以後再回來

不管 KT 怎麼裝的，都用 `kt self-uninstall`。它列出要移除和要留下的東西，問你一次；如果程式本身是 pip、uv、pipx、套件管理工具或桌面應用程式裝的，最後告訴你移除程式的那一行指令。

| | `kt self-uninstall` | 加 `--purge` |
|---|---|---|
| 背景伺服器，以及伺服器和 worker 的登入啟動 | 移除 | 移除 |
| KT 建的指令、它們在 `PATH` 裡的位置、一行安裝的執行環境 | 移除 | 移除 |
| KT 下載的東西：Chromium、`cloudflared`、`computer` 用的程式 | 移除；需要時 KT 再下載 | 移除 |
| 對話、設定、金鑰、套件、保留瀏覽器的登入 | 留在 `~/.kohakuterrarium` | 移除 |
| 生物的桌面 | 留下 | 移除 |
| [分化出來的生物](become-two.md)用的專案副本 | 留下 | 連同分支一起移除；裡面有別處沒有的成果就留下，KT 會列出來 |
| 系統鑰匙圈裡的金鑰和登入 | 留下 | 移除 |

再裝一次 KT（同樣或別的方式都行），它接著用留下的東西。原本有登入啟動的話，再打開一次。

請在 `pip uninstall`、`uv tool uninstall`、`apt remove` 這類指令之前跑：那些只移除程式。程式已經移掉的話，再裝一次跑 `kt self-uninstall`，或自己刪 `~/.kohakuterrarium/browser/program`、`~/.kohakuterrarium/computer` 和 `~/.kohakuterrarium/remote-access/programs`。

- `apt remove` 和 `dnf remove` 也會結束背景伺服器和 worker，更新時不會。
- 開在終端機裡的 KT 會繼續跑到你關掉它；指令會寫出它的 PID。
- Windows 會在指令結束後才在背景刪掉檔案，可能要一分鐘左右。這時就可以馬上再裝 KT。
- pip 會留下它替 KT 裝的函式庫。KT 有自己的虛擬環境時，刪掉那個資料夾就好。
- 同一台電腦上還有別的 KT 時，兩邊共用的東西會留下。
- `sudo kt service install` 建的服務只列出來，附給管理員的指令。

## `kt` 與 `kt ui`

```sh
kt                                            # 啟動畫面
kt ui @kt-biome/creatures/general             # 啟動一隻生物（或一個生態瓶）
kt ui general --add critic --channel reviews  # 臨時組成的團隊
kt resume [query | --last]                    # 已儲存的對話
kt attach [session]                           # 在 KT 伺服器裡執行的對話
```

啟動畫面在同一份清單列出：

- **這個專案**：你所在的資料夾屬於某個[專案](sessions.md#專案)時，先列出它執行中的對話，再列出存下的。其餘的在下面幾類。
- **執行中**：在背景 KT 伺服器裡跑的對話。`enter` 連上去，`→` 可以停掉。
- **最近**：存下的對話，用標題或裡面講過的話搜尋。`enter` 接著做，`→` 可以改名、釘選、封存或刪除。刪掉的 30 天內能從**最近刪除**復原。
- 每個套件的**生物和生態瓶**，可以直接啟動。

`kt ui` 的 `--inline`、`--hybrid`、`--fullscreen` 選這一次的版面，不寫就用記住的那個（用 `/renderer` 或在設定裡改）。其他選項（`--llm`、`--session` / `--no-session`、`--log-level`、`--log-stderr`）和 `kt run` 一樣。

### 關掉終端機後還繼續的對話

```sh
kt ui --daemon @kt-biome/creatures/general
```

這樣對話跑在背景的 KT 伺服器裡，不是終端機裡。`/exit` 離開後它繼續工作；`kt attach`（或啟動畫面的「執行中」）可以從任何終端機回到它，也能同時從幾個終端機或網頁連上。連著時 `/stop` 在伺服器裡停掉它；它仍存著，之後能接著做。

背景伺服器就是 `kt serve` 跑的那個。沒有伺服器時 `--daemon` 會啟動一個，最後一段對話結束兩分鐘後自己停。伺服器比目前安裝版本舊時（啟動後更新過），會在沒有對話時重啟。連著本機伺服器時，除錯頁的 log 也顯示伺服器的 log。

### 別處的伺服器

```sh
kt attach --url https://kt.example.org
```

會打開另一台電腦上的 KT 裡的對話。那個 KT 要 host token 或帳號時，ktui 問你，把登入和 API 金鑰一起記在這台電腦。要忘掉它：ktui 裡 `/logout`，或 `kt attach --forget --url https://kt.example.org`。伺服器不再接受時，ktui 會忘掉它、說原因、再問一次。

生物在伺服器那台電腦上工作，所以 `@` 補全的是那裡的檔案，`!` 指令也在那裡、在生物的資料夾跑，那一行會寫是哪台。不能跑指令的帳號會看到說明。`/attach`、貼上的路徑和 `alt+v` 用你眼前這台電腦的檔案，ktui 會隨訊息送過去。

網頁和其他終端機可以同時打開同一段對話。別人送出、回答、停止、選擇的，每一邊馬上看到；還沒送出的字只有你有。

連線中斷時可以繼續打字。輸入框上面一行說連線斷了、還有幾則沒送到伺服器。訊息、對詢問的回答、小工具裡的點擊和頻道發言都會等著，接上後按順序送，每則只送一次；`ctrl+x` 把最後一則等著的拿回輸入框。離開時 ktui 印出一直沒送到伺服器的內容，方便你複製。

### 第一次執行

單獨跑 `kt` 打開 ktui。還沒接模型時，它啟動你的第一隻生物，列出這台電腦上找到的登入、金鑰和本機模型伺服器，以及其他接法。可以先打字：訊息等著，有模型能回答時就送。接著它問生物改東西前要不要先問你。`/setup` 隨時打開同一份清單；`ctrl+k` 打設定名稱或 `/login` 改個別供應商。

從原始碼跑、沒有任何套件時，它先問要不要裝 `@kt-biome`。回「n」就從一隻你自己的簡單生物開始；之後可以 `kt install @kt-biome`。

## `kt cli` 與 `kt tui`

- **`kt cli`** 用 `inline` 版面打開 ktui，對話就在終端機的捲動內容裡（你選過 `hybrid` 時用它；不開全螢幕）。
- **`kt tui`** 用全螢幕打開 ktui。

它們的參數和 `kt ui` 一樣。較早的介面（rich prompt-toolkit CLI 和 Textual TUI）這個版本還能用 **`legacy-cli`** 和 **`legacy-tui`** 打開；沒裝 kohakutui 時 `kt cli` / `kt tui` 跑的也是它們。

## 其他安裝方式的指令：`kt shims`

```bash
kt shims status      # 指令在哪裡、有沒有在 PATH 上
kt shims install     # 把 kt / kt-ui / kt-cli / kt-tui / kt-link 放進 ~/.local/bin
kt shims uninstall   # 移除它建立的那些
```

用 pip 裝在虛擬環境時，指令在那個環境的 `bin/`；`kt shims install` 把它們連結到使用者資料夾。它不改你的 shell 設定檔：資料夾不在 PATH 時，它印出要加的那行。Windows 建議用 pipx，它幫你管 PATH。

### 安裝桌面應用程式時

打開「設定」→ **桌面應用程式** → **終端機指令**。開關會把指令寫進使用者資料夾並加進 PATH（Windows 是使用者的登入值，macOS 是 `~/.zprofile` 裡一段有標記的設定），不用管理員權限；關掉就兩個都移除。這些指令用應用程式內建的直譯器和版本，所以跟著應用程式更新。Windows 上解除安裝應用程式時，這些指令、PATH 設定和應用程式在登入時啟動的 worker 一起移除；一行安裝的指令不變。`kt shims install` / `uninstall` 做同樣的事，但不動 PATH；`kt shims install --add-to-path` 才會加進 PATH。

`kt doctor` 在其他檢查之外，也會列出這些指令的狀態。

---
title: 快速開始
summary: 安裝 KohakuTerrarium、安裝 kt-biome 展示套件，並在幾分鐘內跑起一個可用的 agent。
tags:
  - guides
  - install
  - getting-started
---

# 快速開始

給從未執行過 KohakuTerrarium、但想在幾分鐘內於自己電腦上跑起一個可用 agent 的讀者。

KohakuTerrarium 提供核心框架，以及可重用的生物／外掛套件安裝路徑。官方套件 `kt-biome` 提供可直接使用的軟體工程師、研究員、通用助手，以及三個團隊。你不需要自己寫任何東西就能試用。

概念預習：[什麼是生物](../concepts/foundations/what-is-an-agent.md)、[為什麼是這個框架](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安裝

### 一行指令安裝（建議）

一行指令，只裝給目前的使用者，不需要系統管理員權限，也不需要先裝 Python（下載約 150 MB，占用約 600 MB 磁碟空間）：

```bash
# Linux / macOS
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

裝完會接著開啟 `kt setup`，幫你連接模型並開始第一次對話。之後如果找不到 `kt`，請開一個新的終端機。用 `kt self-update` 更新，用 `kt self-uninstall` 移除；細節見[終端機指令](terminal-commands.md)。

目前提供 Linux x64 / arm64（需要 glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新；不含 Alpine）、Apple 晶片的 macOS、Windows x64。其他平台請用 pip。

### 用套件管理工具安裝

也可以用 apt、dnf、winget 或 Homebrew：見[套件管理工具](package-managers.md)。

### 用 pip 安裝（要在自己的 Python 程式裡使用 KT）

要把 KohakuTerrarium 當 Python 函式庫用，或已經有自己管理的環境？用 pip 裝進虛擬環境（只有 Python 3.12 以上經過測試；現在的 Linux 發行版不允許在虛擬環境之外 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 選用附加：pip install "kohakuterrarium[full]"；kt-ui 終端介面："kohakuterrarium[ktui]"
```

這會提供 `kt` 指令。請確認：

```bash
kt --version
```

### 從原始碼安裝（用於開發）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

如果你想讓 `kt web` 或 `kt app` 提供前端，請先建置一次：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

沒有建置的話，兩個都無法啟動。

## 2. 設定

```bash
kt setup
```

它會列出在你的電腦上找到的東西（Codex CLI 的 ChatGPT 登入、Grok 登入、環境變數裡的 key、Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX 等正在執行的模型伺服器、已登入的 Claude Code 或 Google Antigravity），以及其他方式：登入、貼上 key，或你自己的模型伺服器、其他供應商的位址（需要時加上它的 key 和 API 種類）。其他程式的登入，只有你選擇它或它的模型時才會讀取；`kt setup --forget` 可以收回。選用的 Codex CLI 登入仍留在 CLI 自己的檔案裡，KT 在那裡為雙方保持它有效。接著它送出一個簡短的請求，確認模型真的會回答，成功了才儲存。最後回答生物改東西前要不要先問你，再選擇用現成的生物或自己的生物，第一次對話就會開啟。

還沒有帳號的話，選「先看示範，不用模型」：在練習資料夾裡上五堂短課，回答是事先寫好的。用自己的模型上同樣的課：設定 → **設定與導覽** → **認識 KT**，或 `kt setup --tutorial`。

網頁介面與桌面應用程式在第一次對話得到回答之前，會在開始頁問同樣的事；那裡和「設定 → 供應商」頂端的「一步一步帶我做」會逐步帶你走完一種方式：ChatGPT 訂閱、從安裝開始的 Claude Code 或 Google Antigravity、OpenRouter 金鑰，或其他供應商。之後在「設定 → 設定與導覽」裡可以改。啟用帳號的伺服器只有管理員能設定，其他人會看到主機還沒準備好。

空的對話會在標題下面寫出生物工作的資料夾。送出第一則訊息之前，可以在那裡換另一個；旁邊還沒開始工作的生物會跟著換。之後在工作階段設定的「工作區」裡，可以更改單隻生物的資料夾。

接下來兩節是手動做同樣的事。

## 3. 安裝預設生物套件

`kt-biome` 內含生物 `general`、`swe`、`researcher`，以及團隊（生態瓶）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

已安裝套件會放在 `~/.kohakuterrarium/packages/<name>/`，並以 `@<package>/path` 語法引用。

## 4. 驗證模型供應商

選一種：

**Codex（ChatGPT 訂閱，無需 API key）**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

ChatGPT 的登入頁會在瀏覽器中開啟，完成後自動回到 KT；登入資訊存到 `~/.kohakuterrarium/codex-auth.json`。透過 SSH 或在沒有桌面的機器上，會改為給出一個網址和一個代碼，可在任何裝置上輸入；`kt login codex --device-auth` 可直接使用這種方式。

**相容 OpenAI 的供應商（API key）**
```bash
kt config key set openai          # 會提示你輸入 key
kt config llm add                 # 詢問模型與它的名稱
kt model default <name>
```

**其他供應商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等都是內建後端。詳情請見 `kt config provider list` 與[設定](configuration.md)。

## 5. 執行一隻生物

```bash
kt-ui @kt-biome/creatures/swe
```

你會進入[終端機介面](ktui.md)，裡面是 SWE 生物。輸入一個請求後，它會在目前工作目錄中使用 shell、檔案與編輯工具。按兩次 Esc 停止正在執行的這一輪。沒有東西在執行時，按兩次 Ctrl+C 或輸入 `/exit` 離開；ktui 會印出恢復這個工作階段的指令。`F1` 列出按鍵。只輸入 `kt` 會用設定時選的生物開啟同樣的介面。

沒有終端機時，例如腳本或 CI，可以直接給生物一件工作，回答會寫到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

覆寫單次執行的模型：

```bash
kt-ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 恢復

工作階段會自動儲存到 `~/.kohakuterrarium/sessions/*.kohakutr`（除非你傳入 `--no-session`）。重新啟動任何過去的工作階段：

```bash
kt resume --last                # 最近一次
kt resume                       # 互動式選擇器
kt resume 購物清單              # 依標題或檔名
```

agent 會根據儲存的設定重建、重播對話、重新註冊可恢復的觸發器，並還原記憶與頻道歷史。完整持久化模型請見[工作階段](sessions.md)。

## 7. 搜尋工作階段歷史（提示）

因為工作階段是以可操作的形式儲存，所以你可以像查詢小型本機知識庫一樣搜尋它們：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

完整教學請見[歷史搜尋](history-search.md)。

## 8. 開啟 Web UI 或桌面應用程式

```bash
kt web           # 本機 Web 伺服器，位於 http://127.0.0.1:8001
kt app           # 自己的視窗；用 pip 時：pip install "kohakuterrarium[desktop]"
```

若你需要比終端機生命週期更長的常駐行程：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

何時該用哪一種介面，請見 [Serving](serving.md)。

## 疑難排解

- **KT 說安裝的檔案缺了一部分，或彼此不相容。** 更新中斷了，或其他套件改了 KT 的函式庫。執行它寫出的指令即可，工作階段和設定都會保留。`kt doctor` 會列出所有問題。
- **資料夾搬動後或更新中斷後，找不到 `kt`，或它說找不到自己的 Python。** 這時 KT 完全無法執行，請用原來的方式重新安裝，例如 `<資料夾>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 為 `<資料夾>\Scripts\python.exe`）。
- **更新後沒有變化：`kt --version` 仍是舊版本。** `PATH` 上有另一個 KT 排在前面，例如 app 的排在 pip 的前面。`kt --version` 會列出全部，以及各自的移除指令。
- **`kt login codex` 沒有開啟瀏覽器。** 在同一台電腦的瀏覽器中開啟 CLI 印出的網址，或用 `kt login codex --device-auth`，在任何裝置上輸入代碼。瀏覽器會回到這台電腦的 1455 或 1457 埠；兩個都被占用時，KT 會自動改用代碼。
- **`kt web` 說找不到 `web_dist`。** 網頁還沒有建置。執行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。從 PyPI 安裝時通常已內建建置好的資產。
- **寫入 `~/.kohakuterrarium/` 時出現 `Permission denied`。** 框架會在首次執行時建立該目錄。若它已存在但屬於其他使用者（常見於 `sudo pip install` 之後），請修正權限：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 顯示 "no model set"。** 還沒有連接模型。請執行 `kt setup` 或 `kt model default <name>`，或傳入 `--llm <name>`。
- **生物說沒有可用的模型，或說你沒有登入 Codex。** 設定好 key 或執行 `kt login codex`，再送出一次訊息：已經開啟的工作階段會直接用上，對話會保留。
- **Claude Code 或 Antigravity 需要登入。** KT 沒有它們的登入。在生物所在的電腦上打開終端機，執行訊息裡寫的指令（`claude auth login`、`agy acp --login`），再回到聊天裡繼續。
- **方案的用量用完了。** 6 小時內會恢復時，生物會等，然後自己接著做。更晚的話，訊息裡會寫什麼時候恢復；在那之前可以換一個模型。
- **不確定模型能不能用。** `kt doctor` 檢查憑證是否存在；`kt doctor --ping` 會用它們發出一次真實請求。
- **`kt app` 說需要 pywebview。** 執行它寫出的指令。Linux 上的視窗還需要[系統的 webview](desktop-app.md#linux-上的-kt-app)，沒有時會改用瀏覽器打開。`kt web` 兩者都不需要。

## 另請參見

- [生物](creatures.md)：了解如何繼承或自訂 OOTB agent。
- [工作階段](sessions.md)：了解恢復語意與壓縮。
- [Serving](serving.md)：決定該用 `kt web`、`kt app` 還是 `kt serve`。
- [參考 / CLI](../reference/cli.md)：查看所有指令與旗標。

---
title: 快速開始
summary: 安裝 KohakuTerrarium，連接模型，幾分鐘內和第一隻生物說話。
tags:
  - guides
  - install
  - getting-started
---

# 快速開始

這一頁給第一次用 KohakuTerrarium 的人。幾分鐘後，你的電腦上就有一隻能工作的生物。

什麼都不用自己寫：官方套件 `kt-biome` 裡有現成的軟體工程師、研究員和通用助手，還有三個團隊。別人做的生物和外掛也是這樣裝。

想先知道它是什麼：[什麼是 agent](../concepts/foundations/what-is-an-agent.md)、[為什麼 KohakuTerrarium 會存在](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安裝

### 一行指令安裝（建議）

只裝給你自己這個使用者，不需要系統管理員權限，也不用先裝 Python（下載約 150 MB，占用約 600 MB 磁碟空間）：

```bash
# Linux / macOS
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

裝完會接著打開 `kt setup`，幫你連接模型，開始第一次對話。以後用 `kt-ui` 在終端機開啟 KT，用 `kt web` 在瀏覽器開啟。之後如果找不到 `kt`，請開一個新的終端機。用 `kt self-update` 更新，用 `kt self-uninstall` 移除；細節見[終端機指令](terminal-commands.md)。

目前提供 Linux x64 / arm64（需要 glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新；不含 Alpine）、Apple 晶片的 macOS、Windows x64。其他平台請用 pip。

### 用套件管理工具安裝

也可以用 apt、dnf、winget 或 Homebrew：見[套件管理工具](package-managers.md)。
在代理後面或公司網路裡：見[公司與學校網路](company-networks.md)。

### 用 pip 安裝（要在自己的 Python 程式裡使用 KT）

想在 Python 裡使用 KohakuTerrarium，或已經有自己管理的環境，就用 pip 裝進虛擬環境（只有 Python 3.12 以上經過測試；現在的 Linux 發行版不允許在虛擬環境之外 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 選用附加：pip install "kohakuterrarium[full]"；kt-ui 終端介面："kohakuterrarium[ktui]"
```

裝好後就有 `kt` 指令。試一下：

```bash
kt --version
```

### 從原始碼安裝（用於開發）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

要用 `kt web` 或 `kt app`，得先建置一次網頁：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

沒有建置，這兩個都無法啟動。

## 2. 設定

```bash
kt setup
```

它先找出你的電腦上已經有什麼：

- Codex CLI 的 ChatGPT 登入，或 Grok 的登入；
- 環境變數裡的金鑰；
- 正在執行的模型伺服器，例如 Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX；
- 已登入的 Claude Code 或 Google Antigravity。

接著是你可以用的訂閱：ChatGPT、Claude Code、Google Antigravity、Grok。再來是登入 OpenRouter、貼上金鑰，或填入自己的模型伺服器或其他供應商的位址（需要時加上金鑰和 API 種類）。

選好之後，它會送出一個簡短的請求，模型真的回答了才儲存。接著問你兩件事：生物改東西之前要不要先問你，要用現成的生物還是自己的。然後第一次對話就開始了。

別的程式的登入，只有你選了它或它的模型，KT 才會讀取；`kt setup --forget` 可以收回。Codex CLI 的登入一直留在 CLI 自己的檔案裡，KT 會在那裡更新它，兩邊都能繼續用。

還沒有帳號的話，選清單最後的示範：在練習資料夾裡上五堂短課，回答是事先寫好的。想用自己的模型上同樣的課，到設定 → **認識 KT**，或執行 `kt setup --tutorial`。上完課後，你一開始自己的工作階段，練習的那個就會自己結束，並留在歷史裡。

網頁介面、桌面應用程式和終端機介面會先問你想要什麼：一隻和你一起工作的生物，或一隻自己照看事情的 [Gems](gems.md)。需要什麼，走到那一步才問：沒有模型時問模型，選生物時再問上面那兩件事。開始頁會一直提供這些，直到你得到第一個回答。按那裡的**一步一步帶我做**，或設定 → **供應商**最上面的**連接模型**（已經有模型時是**連接其他模型**），KT 會陪你走完其中一種方式：ChatGPT 訂閱、Claude Code 或 Google Antigravity（從安裝開始）、OpenRouter 金鑰，或其他供應商。之後想改：模型在設定 → **供應商**，要不要先問你在設定 → **行為**。有帳號的伺服器只有管理員能設定，其他人會看到主機還沒準備好。

KT 推薦的套件就列在旁邊，有沒有模型都能裝：`kt-biome` 有現成的生物和團隊（應用程式已經附上），電腦上有 Claude Code 或
Google Antigravity 時，還有 `kt-claude-code` 或 `kt-agy`。`kt-biome` 按一下就裝好；程式的套件會在你[連接它](connect-agents.md)時一起裝好。還沒裝的，之後實驗室頁和終端機介面的一行字會提到，
直到你安裝或按**不用了**；終端機裡在 `/setup`。資源庫把它們排在最前面。

Android App 在這一切之前先問一件事：**連到我的電腦**，KT 在電腦上執行，手機是它的畫面；或**在這支手機上執行**，KT 和生物
都在 App 裡執行。兩邊可以都留著，見 [Android App](use-from-outside.md#android-app)。在自己執行 KT 的手機上，Claude Code 和
Antigravity 可以[裝在手機上](connect-agents.md#在-android-app-裡不用電腦)。Grok 要在電腦上執行：按**連接電腦上的 KT**，就會打開連過去的地方。

每個頁面在你第一次用到時會自己示範。Studio 會先問你要不要帶你養出第一隻生物，還是自己看。第一次打開有關係圖的工作階段、有了第二隻生物之後的頻道、畫布、資源庫，以及設定裡的
其他機器、從外面使用和電腦操作時，框線會指出要按哪裡，三到五步，做的都是真的操作。按**略過**、`Esc`，或去做別的事，它就結束，
之後不會自己再出現，換一台裝置也一樣。頁面上的燈泡可以再看一次，全部都在設定 → **認識 KT**。已經有工作階段的人只會看到燈泡。

還沒說過話的對話，標題下面寫著生物在哪個資料夾工作。送出第一則訊息之前可以在那裡換一個，旁邊還沒開始工作的生物也會跟著換。之後要換單隻生物的資料夾，到工作階段設定的**工作區**。

接下來兩節是自己動手做同樣的事。

## 3. 安裝預設生物套件

`kt-biome` 內含生物 `general`、`swe`、`researcher`，以及團隊（生態瓶）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

套件裝在 `~/.kohakuterrarium/packages/<name>/`。要用裡面的東西，就寫 `@<package>/path`。

<a id="4-驗證模型供應商"></a>

## 4. 連接模型供應商

選一種：

**Codex（用 ChatGPT 訂閱，不需要 API 金鑰）**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

瀏覽器會打開 ChatGPT 的登入頁，完成後自己回到 KT；登入存在 `~/.kohakuterrarium/codex-auth.json`。用 SSH 連線，或機器沒有桌面時，你會拿到一個網址和一個代碼，在任何裝置上輸入都行；`kt login codex --device-auth` 直接用這種方式。

**相容 OpenAI 的供應商（用 API 金鑰）**
```bash
kt config key set openai          # 會提示你輸入 key
kt config llm add                 # 詢問模型與它的名稱
kt model default <name>
```

**其他供應商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等也都內建。用 `kt config provider list` 看全部，做法見[設定檔](configuration.md)。

## 5. 執行一隻生物

```bash
kt-ui @kt-biome/creatures/swe
```

[終端機介面](ktui.md)會打開，裡面是寫程式的生物 `swe`。說你要什麼，它就在目前的資料夾裡執行指令、讀檔案、改檔案。按兩次 Esc 可以讓它停下來。它閒著的時候，按兩次 Ctrl+C 或輸入 `/exit` 離開；離開時會印出回到這次對話的指令。`F1` 列出所有按鍵。之後只要輸入 `kt`，就會用你在設定時選的生物打開同樣的介面。

[在腳本或 CI 裡](scripts.md)沒有人坐在終端機前面，就直接給它一件工作，回答會寫到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

只在這一次換別的模型：

```bash
kt-ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 恢復

工作階段會自動存到 `~/.kohakuterrarium/sessions/*.kohakutr`（加上 `--no-session` 就不存）。之後隨時可以接著做：

```bash
kt resume --last                # 最近一次
kt resume                       # 互動式選擇器
kt resume 購物清單              # 依標題或檔名
```

生物會照存下來的設定回來，之前的對話、記憶、頻道裡的訊息和觸發器也都在。細節見[工作階段](sessions.md)。

<a id="7-搜尋工作階段歷史提示"></a>

## 7. 搜尋以前的對話

存下來的對話都可以搜尋。第一行指令建立索引，第二行搜尋：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

做法見[歷史搜尋](history-search.md)。

<a id="8-開啟-web-ui-或桌面應用程式"></a>

## 8. 打開網頁介面或桌面應用程式

```bash
kt web           # 本機 Web 伺服器，位於 http://127.0.0.1:8001
kt app           # 自己的視窗；用 pip 時：pip install "kohakuterrarium[desktop]"
```

想在關掉終端機之後讓它繼續執行：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

哪一種適合你，見[用伺服器提供 KT](serving.md)。

## 疑難排解

- **KT 說安裝的檔案缺了一部分，或彼此不相容。** 更新中斷了，或其他套件改了 KT 的函式庫。執行它寫出的指令即可，工作階段和設定都會保留。`kt doctor` 會列出所有問題。
- **資料夾搬動後或更新中斷後，找不到 `kt`，或它說找不到自己的 Python。** 這時 KT 完全無法執行，請用原來的方式重新安裝，例如 `<資料夾>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 為 `<資料夾>\Scripts\python.exe`）。
- **更新後沒有變化：`kt --version` 仍是舊版本。** `PATH` 上有另一個 KT 排在前面，例如 app 的排在 pip 的前面。`kt --version` 會列出全部，以及各自的移除指令。
- **`kt login codex` 沒有開啟瀏覽器。** 在同一台電腦的瀏覽器中開啟 CLI 印出的網址，或用 `kt login codex --device-auth`，在任何裝置上輸入代碼。瀏覽器會回到這台電腦的 1455 或 1457 埠；兩個都被占用時，KT 會自動改用代碼。
- **`kt web` 說找不到 `web_dist`。** 網頁還沒有建置。執行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。用 pip 從 PyPI 裝的已經附上建置好的網頁。
- **寫入 `~/.kohakuterrarium/` 時出現 `Permission denied`。** KT 第一次執行時會建立這個資料夾。如果它已經在那裡，但屬於別的使用者（常見於 `sudo pip install` 之後），把它改回你的：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 顯示 "no model set"。** 還沒有連接模型。請執行 `kt setup` 或 `kt model default <name>`，或傳入 `--llm <name>`。
- **生物說沒有可用的模型，或說你沒有登入 Codex。** 設定好金鑰或執行 `kt login codex`，再送一次訊息就好：已經打開的工作階段會直接用上，對話也會保留。
- **Claude Code 或 Antigravity 需要登入。** KT 不能替你登入它們。在生物工作的那台電腦上打開終端機，執行訊息裡寫的指令（`claude auth login`、`agy acp --login`），再回到聊天裡繼續。在手機的 App 裡：設定 → **Claude Code、Codex、agy…** → **在團隊裡工作**，打開那一列按**登入**。
- **方案的用量用完了。** 6 小時內會恢復時，生物會等，然後自己接著做。更晚的話，訊息裡會寫什麼時候恢復；在那之前可以換一個模型。
- **不確定模型能不能用。** `kt doctor` 檢查有沒有登入或金鑰；`kt doctor --ping` 會用它們真的問模型一次。
- **`kt app` 說需要 pywebview。** 執行它寫出的指令。Linux 上的視窗還需要[系統的 webview](desktop-app.md#linux-上的-kt-app)，沒有時會改用瀏覽器打開。`kt web` 兩者都不需要。

<a id="另請參見"></a>

## 延伸閱讀

- [生物](creatures.md)：把現成的生物改成你要的樣子。
- [工作階段](sessions.md)：恢復時會帶回什麼，對話太長時怎麼壓縮。
- [用伺服器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 該用哪個。
- [命令列參考](../reference/cli.md)：所有指令與選項。

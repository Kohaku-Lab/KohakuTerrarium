---
title: 快速開始
summary: 安裝 KohakuTerrarium，加入供應商，幾分鐘內和第一隻生物說話。
tags:
  - guides
  - install
  - getting-started
---

# 快速開始

這一頁是給第一次用 KohakuTerrarium 的人看的。幾分鐘後，你的電腦上就會有一隻能幫你做事的生物。

不用自己寫任何東西：官方套件 `kt-biome` 裡有現成的軟體工程師、研究員和通用助手，還有三個團隊。別人做的生物和外掛也是這樣裝。

想先了解它是什麼：[什麼是 agent](../concepts/foundations/what-is-an-agent.md)、[為什麼要有 KohakuTerrarium](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安裝

### 一行指令安裝（建議）

只裝給目前的使用者，不需要系統管理員權限，也不用先裝 Python（下載約 150 MB，占硬碟約 600 MB）：

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

裝完會直接打開 `kt setup`，帶你接上模型、開始第一段對話。之後打 `kt` 在終端機用 KT；想在瀏覽器用就打 `kt serve start`，它會印出網址。如果找不到 `kt` 指令，開一個新的終端機就好。更新用 `kt self-update`，移除用 `kt self-uninstall`，細節見[終端機指令](terminal-commands.md)。

目前有 Linux x64 / arm64（需要 glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新；不支援 Alpine）、Apple 晶片的 macOS、Windows x64 的版本。其他平台請用 pip。

### 用套件管理工具安裝

從 KT 3.0 開始，也可以用 apt、dnf、Homebrew 或 winget（要等微軟審核通過）安裝：見[套件管理工具](package-managers.md)。在 proxy 後面或公司網路裡的話，見[公司與學校網路](company-networks.md)。下載很慢或連不上（例如在中國大陸）時，見[下載不動時](downloads.md)。

### 用 pip 安裝（要在自己的 Python 程式裡使用 KT）

想在 Python 程式裡用 KohakuTerrarium，或你本來就自己管理環境，就用 pip 裝進虛擬環境（只測試過 Python 3.12 以上；用 3.15 的話，請裝 3.15.2 以上，更早的版本可能讓 KT 在啟動時出錯；現在的 Linux 發行版也不允許在虛擬環境外直接 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 選用附加：pip install "kohakuterrarium[full]"；kt 打開的終端機介面："kohakuterrarium[ktui]"
```

裝完就有 `kt` 指令，確認一下：

```bash
kt --version
```

### 從原始碼安裝（用於開發）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

想用 `kt web` 或 `kt app`，要先 build 一次網頁：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

沒 build 的話，這兩個都打不開。

## 2. 設定

```bash
kt setup
```

它先看你電腦上已經有什麼：

- Codex CLI 的 ChatGPT 登入，或 Grok 的登入；
- 環境變數裡的金鑰；
- 正在跑的模型伺服器，例如 Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX；
- 已經登入的 Claude Code 或 Google Antigravity。

接著列出你可以用的訂閱：ChatGPT、Claude Code、Google Antigravity、Grok。再來是用 OpenRouter 登入、貼上金鑰，或填自己的模型伺服器、其他供應商的網址（需要時加上金鑰和 API 類型）。

選好之後，它會送一個很短的請求，模型真的回話了才存下來。接著問兩件事：生物改東西前要不要先問你，以及要用現成的生物還是自己做一隻。然後第一段對話就開始了。

其他程式存好的登入，要你選了它（或它的模型），KT 才會去讀；`kt setup --forget` 可以收回。Codex CLI 的登入一直留在 CLI 自己的檔案裡，KT 直接在那裡更新，兩邊都能繼續用。

還沒有帳號的話，選清單最下面的示範：在練習資料夾裡上五堂短課，回答是事先寫好的。想用自己的模型上同樣的課，到「設定」→ **認識 KT**，或打 `kt setup --tutorial`。上完課後，只要你開一段自己的對話，練習那段就會自己結束，紀錄還留在歷史裡。

網頁、桌面應用程式和終端機介面會先問你想要什麼：一隻跟你一起做事的生物，或一隻自己幫你顧東西的 [Gems](gems.md)。其他需要的東西，走到那一步才問：沒有模型時才問模型，選生物時再問上面那兩件事。路上要裝的東西（例如 Claude Code 或 `kt-biome`），離開頁面、重新整理或先去做別的都會繼續裝，開始頁有一行字告訴你還剩什麼。接上模型之後就是平常的開始頁，上面多了「你想怎麼開始？」：可以關掉，關了就不再出現，開過對話後也會消失。選現成的生物或自己的生物，會打開新對話的視窗讓你選資料夾；只想試試看，那裡有練習資料夾。按那裡的**一步一步帶我做**，或「設定」→ **供應商**裡的**加入供應商**，KT 會帶你走完其中一種方式：ChatGPT 訂閱、Claude Code 或 Google Antigravity（從安裝開始）、OpenRouter 金鑰，或其他供應商。之後想改：模型在「設定」→ **供應商**，要不要先問你在「設定」→ **行為**。有帳號功能的伺服器只有管理員能做設定，其他人會看到主機還沒準備好。

KT 推薦的套件也列在旁邊，有沒有接模型都能裝：`kt-biome` 是現成的生物和團隊（應用程式裡已經附了）；電腦上有 Claude Code 或 Google Antigravity 時，還有 `kt-claude-code` 或 `kt-agy`。`kt-biome` 按一下就裝好；那兩個程式用的套件，會在你[連接它](connect-agents.md)時一起裝。還沒裝的，之後實驗室頁和終端機介面的一行字會提醒你，直到你安裝或按**不用了**；在終端機裡用 `/setup`。資源庫會把它們排在最前面。

Android App 會在這一切之前先問一件事：**連到我的電腦**（KT 在電腦上跑，手機是它的畫面），還是**在這支手機上執行**（KT 和生物都在 App 裡跑）。兩種可以同時留著，見 [Android App](use-from-outside.md#android-app)。自己跑 KT 的手機上，Claude Code 和 Antigravity 可以[裝在手機上](connect-agents.md#在-android-app-裡不用電腦)。Grok 要在電腦上跑：按**連接電腦上的 KT**，就會打開連過去的方式。

每個頁面第一次用到時會自己示範。Studio 會先問你要不要帶你做出第一隻生物，還是自己逛逛。第一次打開有關係圖的對話、有第二隻生物後的頻道、畫布、資源庫，還有設定裡的「電腦」、「手機與遠端」、「電腦和瀏覽器」時，會框出該按哪裡，三到五步，做的都是真的操作。按**略過**、按 `Esc`，或直接去做別的事，它就結束了，之後不會自己再跳出來，換裝置也一樣。頁面上的燈泡可以再看一次，全部都在「設定」→ **認識 KT**。本來就有對話的人只會看到燈泡。

還沒講過話的對話，標題下面會寫生物在哪個資料夾工作。送出第一則訊息之前可以換，旁邊還沒開始工作的生物也會一起換。之後要換某隻生物的資料夾，到對話設定的**工作區**。

接下來兩節是自己手動做一樣的事。

## 3. 安裝預設生物套件

`kt-biome` 內含生物 `general`、`swe`、`researcher`，以及團隊（生態瓶）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

套件裝在 `~/.kohakuterrarium/packages/<name>/`，用 `@<package>/path` 指定裡面的東西。

<a id="4-驗證模型供應商"></a>

## 4. 接上模型供應商

挑一種：

**Codex（用 ChatGPT 訂閱，不需要 API 金鑰）**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

瀏覽器會打開 ChatGPT 的登入頁，登入完自己跳回 KT；登入資料存在 `~/.kohakuterrarium/codex-auth.json`。透過 SSH 連線、或電腦沒有桌面時，會給你一個網址和一組代碼，在任何裝置上輸入都行；`kt login codex --device-auth` 直接用這種方式。

**相容 OpenAI 的供應商（用 API 金鑰）**
```bash
kt config key set openai          # 會要你輸入金鑰
kt config llm add                 # 問你模型和要取的名稱
kt model default <name>
```

**其他供應商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等也都內建。`kt config provider list` 看全部，做法見[設定檔](configuration.md)。

## 5. 執行一隻生物

```bash
kt ui @kt-biome/creatures/swe
```

會打開[終端機介面](ktui.md)和寫程式的生物 `swe`。說你要什麼，它就在目前的資料夾裡跑指令、讀檔、改檔。按兩次 Esc 停下它正在做的事。它閒著時按兩次 Ctrl+C 或打 `/exit` 離開；離開時會印出回到這段對話的指令。`F1` 列出所有按鍵。之後直接打 `kt`，就會用你設定時選的生物打開同樣的介面。

沒有人坐在終端機前面時（[腳本或 CI](scripts.md)），就直接交給它一件事，回答會寫到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

只有這一次想換模型：

```bash
kt ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 接著做

對話紀錄會自動存到 `~/.kohakuterrarium/sessions/*.kohakutr`（加 `--no-session` 就不存）。之後隨時可以接著做：

```bash
kt resume --last                # 最近一次
kt resume                       # 從清單裡選
kt resume 購物清單              # 用標題或檔名
```

生物會照存下來的設定回來，之前的對話、記憶、頻道裡的訊息和觸發器也都在。細節見[工作紀錄](sessions.md)。

<a id="7-搜尋工作階段歷史提示"></a>

## 7. 搜尋以前的對話

存下來的對話都能搜尋。第一行建索引，第二行搜尋：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

做法見[歷史搜尋](history-search.md)。

<a id="8-開啟-web-ui-或桌面應用程式"></a>

## 8. 打開網頁介面或桌面應用程式

```bash
kt web           # 本機的網頁伺服器，網址 http://127.0.0.1:8001
kt app           # 自己的視窗；用 pip 裝的話要：pip install "kohakuterrarium[desktop]"
```

想在關掉終端機後讓它繼續跑：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

哪一種適合你，見[用伺服器提供 KT](serving.md)。

## 疑難排解

- **KT 說安裝的檔案缺了一部分，或彼此不相容。** 更新中途被打斷，或其他套件改了 KT 用的函式庫。照它印出的指令執行就好，對話紀錄和設定都會保留。`kt doctor` 會列出所有問題。
- **搬過資料夾，或更新中途被打斷後，找不到 `kt`，或它說找不到自己的 Python。** 這時 KT 完全跑不起來，照原本的方式重新安裝，例如 `<資料夾>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 是 `<資料夾>\Scripts\python.exe`）。
- **更新後沒變化：`kt --version` 還是舊版。** `PATH` 上有另一個 KT 排在前面，例如 App 裝的排在 pip 裝的前面。`kt --version` 會列出全部，以及各自怎麼移除。
- **`kt login codex` 沒有打開瀏覽器。** 在同一台電腦的瀏覽器打開 CLI 印出的網址，或改用 `kt login codex --device-auth`，在任何裝置上輸入代碼。瀏覽器會跳回這台電腦的 1455 或 1457 埠；兩個都被占用時，KT 會自動改用代碼。
- **`kt web` 說找不到 `web_dist`。** 網頁還沒 build。執行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。用 pip 從 PyPI 裝的已經附好了。
- **寫入 `~/.kohakuterrarium/` 時出現 `Permission denied`。** KT 第一次執行時會建立這個資料夾。如果它已經存在、但屬於別的使用者（常見於用過 `sudo pip install` 之後），改回你自己的：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 顯示 "no model set"。** 還沒有能用的模型。請執行 `kt setup` 或 `kt model default <name>`，或傳入 `--llm <name>`。
- **生物說沒有可用的模型，或你沒有登入 Codex。** 設好金鑰或執行 `kt login codex`，再送一次訊息就好：已經開著的對話會直接用上，內容也還在。
- **Claude Code 或 Antigravity 需要登入。** KT 沒辦法替你登入。到生物工作的那台電腦開終端機，打訊息裡寫的指令（`claude auth login`、`agy acp --login`），再回聊天裡按繼續。手機 App 裡：「設定」→ **Claude Code、Codex、agy…** → **在團隊裡工作**，打開那一列按**登入**。
- **方案用量用完了。** 6 小時內會恢復的話，生物會等，之後自己接著做。要更久的話，訊息裡會寫什麼時候恢復；在那之前可以換模型。
- **不確定模型能不能用。** `kt doctor` 檢查有沒有登入或金鑰；`kt doctor --ping` 會真的拿它們問模型一次。
- **`kt app` 說需要 pywebview。** 照它印出的指令裝。Linux 上的視窗還需要[系統的 webview](desktop-app.md#linux-上的-kt-app)，沒有的話改用瀏覽器打開。`kt web` 兩個都不需要。

<a id="另請參見"></a>

## 延伸閱讀

- [生物](creatures.md)：把現成的生物改成你要的樣子。
- [工作紀錄](sessions.md)：接著做時會帶回什麼，對話太長時怎麼壓縮。
- [用伺服器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 該用哪一個。
- [命令列參考](../reference/cli.md)：所有指令與選項。

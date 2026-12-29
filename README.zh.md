<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>一個生態瓶，養一整隊生物</b></p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-zh.svg">
  <img src="images/readme/story-wide-light-zh.svg" width="100%" alt="三隻生物分工。其中一隻開出一隻來測試，去問另一隊，最後回報。">
</picture>

<p align="center">
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/v/kohakuterrarium?color=5a4fcf&amp;labelColor=4a4038" alt="PyPI 上的最新版本"></a>
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/pyversions/kohakuterrarium?color=0f52ba&amp;labelColor=4a4038" alt="支援的 Python 版本"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-KohakuTerrarium%201.0-4c9989?labelColor=4a4038" alt="授權條款"></a>
</p>

<p align="center">
  <a href="https://terrarium.kohaku-lab.org/zh-TW">網站</a> ·
  <a href="https://terrarium.kohaku-lab.org/zh-TW/docs">文件</a> ·
  <a href="https://discord.gg/xWYrkyvJ2s">Discord</a> ·
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

KohakuTerrarium（KT）讓 AI agent 在你的電腦、伺服器或手機上幹活，一隻做、一隊做都行。一個 agent 就是一隻**生物**：一個模型，配上它自己的工具、記憶、sub-agent 和觸發器。生物之間開頻道講話、自己找幫手、做到一半併進別的團隊，你從瀏覽器、終端機、VS Code 或 app 看著它們，隨時插手帶方向。

KT 同時也是框架：生物的每個部件、每一輪的每一步都能換掉，改設定檔、寫 Python，或直接用講的。

1.0 做得出來，2.0 跑得起來，3.0 養得起來：[3.0 有什麼新東西](https://terrarium.kohaku-lab.org/zh-TW/whats-new/3.0)。

## 安裝

```bash
# macOS 與 Linux
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows，在 PowerShell 裡
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

安裝程式會帶你接上一個模型（API 金鑰、訂閱，或跑在自己電腦上的），然後開好第一段對話。之後：

```bash
kt                # 在終端機裡
kt serve start    # 在瀏覽器裡：會印出網址
```

想要一個有自己視窗的程式？[桌面應用程式](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)支援 Windows、macOS 和 Linux。另外還有 [Docker 映像](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-docker)和 [Android App](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside#android-app)。也可以用 [apt、dnf 和 Homebrew](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/package-managers) 安裝。

要裝進自己的 Python 環境，需要 3.10 以上（3.12 到 3.14 有跑測試）：

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # 接上模型
kt install @kt-biome      # 現成的生物和團隊，下面會用到
```

## 哪個畫面都能直接動手

**工作區。** 選幾行按 `Ctrl+I`，問它或叫它修。點綠色的行邊，看是誰改的、原本寫什麼，只復原那一處。SSH 伺服器和容器上的檔案也在這裡開。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/workspace-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/workspace-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/workspace-wide-dark-zh.webp">
  <img src="images/readme/page/workspace-wide-light-zh.webp" width="100%" alt="一段對話的工作區：檔案樹、retry.py 裡生物改過的行標成綠色，旁邊是和生物的聊天">
</picture>
</p>

**關係圖。** 從生物的圓點拉線是開頻道，從菱形拉是把回答交過去，馬上生效。頻道線接起兩段對話，就併成一段。**檢視器。** 「耗時」看哪個呼叫慢，費用頁列出最貴的幾輪，兩個分支可以放在一起比。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/graph-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/graph-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/graph-wide-dark-zh.webp">
  <img src="images/readme/page/graph-wide-light-zh.webp" width="410" alt="團隊的關係圖：五隻生物、兩個頻道和一條交接線，兩隻在工作，一隻在等你">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/inspector-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/inspector-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/inspector-wide-dark-zh.webp">
  <img src="images/readme/page/inspector-wide-light-zh.webp" width="410" alt="檢視器把一段對話畫成時間軸，輸入、模型、工具和 sub-agent 各一條，每一輪標著 token 和費用">
</picture>
</p>

**Studio。** 同一個問題拿兩代各問一次，留下比較好的；以前每一版都還在。**頻道。** 用 `@` 點名的馬上讀，其他的晚一點一起讀，一句話不會把每隻都叫醒。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/studio-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/studio-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/studio-wide-dark-zh.webp">
  <img src="images/readme/page/studio-wide-light-zh.webp" width="410" alt="Studio：一隻生物的喚醒條件、個性和組成，旁邊是剛改了一句話的飼育員">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/channel-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/channel-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/channel-wide-dark-zh.webp">
  <img src="images/readme/page/channel-wide-light-zh.webp" width="410" alt="像聊天室的頻道：你、審查的生物和組長敲定一個修改，其中一則訊息標成決定">
</picture>
</p>

**終端機。** 生物在伺服器或容器上做事，shell 就開在那邊。你打的東西生物看不到。**ktui。** SSH 進去打 `kt` 就能用。`F2` 打開正在等你回答的事。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/terminal-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/terminal-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/terminal-wide-dark-zh.webp">
  <img src="images/readme/page/terminal-wide-light-zh.webp" width="410" alt="聊天旁邊開著終端機，上面是改動的 diff 和兩個通過的測試">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/ktui-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/ktui-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/ktui-wide-dark-zh.webp">
  <img src="images/readme/page/ktui-wide-light-zh.webp" width="410" alt="同一個團隊在 KT 的終端機介面 ktui 裡">
</picture>
</p>

## 裡面有什麼

這裡挑重點講。[一行一項的完整清單](https://terrarium.kohaku-lab.org/zh-TW/docs/whats-in-kt)

### 網頁介面

- **[工作區](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/workspace)**：檔案樹、Monaco（VS Code 的編輯器）、左右並排的 diff。選幾行按 `Ctrl+I`，就能問它、叫它修或解釋。
- [**關係圖**](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/graph)有四種看法：網路、流向、誰開了誰，和一張「誰聽得到誰」的頻道表。四種都是即時的，也都能直接改。
- [**終端機**](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/terminal-in-the-page)開在生物的工作資料夾，資料夾在伺服器或容器裡也一樣。
- [**檢視器**](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/inspector)看進行中和存下來的對話：時間軸、對話內容、每輪費用、搜尋、兩段對話比較，匯出成 Markdown、HTML 或 JSONL。
- **[除錯](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/inspector#除錯)**：每個事件的 JSON、即時 log，還有模型實際收到的那份系統提示詞。
- **[畫布](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/canvas)**：生物做的網頁、文件、程式碼、圖片和影片，每一版都留著。點上面某個地方，說要怎麼改。
- **[等你決定](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/proposals)**：所有對話裡的提問、要你同意的事和做好的成果，全在同一張清單。按「是」之前，可以在某一行寫意見，或拿掉一部分。
- **[想看什麼直接說](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/conversation#叫生物打開給你看)**：「把關係圖放到旁邊」，生物就在你的視窗裡打開。

<details>
<summary><b>網頁介面還有</b>：回答裡的圖表、全域搜尋、語音、分割分頁</summary>

- [回答裡的 46 種元件](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/chat-widgets)：可排序的表格、九種圖表、示意圖、表單、測驗、計時器、相簿。你選了什麼，生物收得到。
- [頻道就是聊天室](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/channel-rooms)：引用、`@名字`、搜尋，還有一份決定清單。
- [兩個對話並排](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/conversation#兩個對話並排)、[分頁想切幾塊就切幾塊](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/interface#分頁)、對話能開成獨立視窗。
- [`Ctrl+K`](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/interface#搜尋與指令ctrlk) 能用說過的話找對話，也找得到設定、指令和生物做過的所有東西。
- 想順口問一句就用 `/btw`：它看得到前面的對話，原本那段不受影響。
- [語音](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/voice)：任何輸入框都能用講的，辨識模型可以跑在自己電腦上（Qwen3-ASR、Breeze ASR 25、Whisper）或用線上服務，回答也能唸給你聽。
- token 和[花費](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/cost)按回答、生物、對話、模型、日期分開算。
- 19 款手繪生物外型、[貼圖](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/stickers)、深色和淺色、六種語言。

</details>

### 工具

- **檔案**：`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`。`read` 連 PDF、圖片、Jupyter notebook、聲音和影片都開得了。
- **指令**：`bash`、zsh、fish、PowerShell 和 Python，在本機、[SSH 連過去的伺服器或容器](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/work-elsewhere)裡跑。跑很久的丟到背景，做完結果自己回來。
- **網路**：搜尋、把網頁讀成 Markdown，還有一個會記住登入狀態的[瀏覽器](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/browser)。
- **[它自己的螢幕](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/computer-use)**：Linux 桌面、在背景跑的 Windows 或 Mac 程式、Android 手機。你即時看著，想接手滑鼠就接手。
- **圖片和影片**：GPT Image、Nano Banana、Grok Imagine。
- **[`ask`](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/proposals)**：提問、選擇、交成果，都是一張卡片。你按「是」，執行的就是卡片上寫的那幾個指令。
- **[MCP](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp)**：stdio、HTTP、SSE 三種都接，可以只給一隻生物、給一個專案，或給全部。
- **[Skill](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/creatures#提示詞裡放多少工具說明)**：`SKILL.md`，`.claude/skills` 和 `.agents/skills` 裡的也直接用。

[內建的工具、sub-agent 和指令全列表](https://terrarium.kohaku-lab.org/zh-TW/docs/reference/builtins)

### 外掛和 sub-agent

- **[改東西前先問你](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/asking-before-changes)**：同意一次、這段對話都同意，或以後都不用問；一隻生物或全部都能設。
- **[沙盒](https://terrarium.kohaku-lab.org/zh-TW/docs/reference/builtin-plugins)**：限定生物能碰哪些檔案、主機和指令。macOS（Seatbelt）和 Linux（Landlock）上由核心層攔住它跑的指令。
- **[上限](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/cost#在上限停下來)**：用金額、呼叫次數或秒數，把一隻生物和它開出來的整批一起算。
- **[Sub-agent](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sub-agents)**：探路、挑毛病、寫摘要，或帶著整段對話分出去做支線。專案可以用 Markdown 檔帶自己的。
- **[自己寫外掛](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/plugins)**：每次模型呼叫、tool call、sub-agent 都能改、能擋、能旁觀，也能加工具、指令和提示詞。

### 模型

- **用訂閱**：ChatGPT、Grok、Claude Code、Google Antigravity、Kimi Code、GLM Coding Plan、OpenCode Go。
- **用金鑰**：OpenAI、Anthropic、Google Gemini、OpenRouter、DeepSeek、Qwen、Kimi、Z.ai、MiniMax、Xiaomi MiMo、xAI、Mistral AI、Groq 等等，或任何吃 OpenAI、Responses、Anthropic 格式的網址。
- **跑在自己電腦上**：Ollama、LM Studio、vLLM、llama.cpp、SGLang、MLX LM 和另外四種，有開著的 KT 自己找得到。
- **[一家供應商用好幾把金鑰](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/models-and-keys#一家供應商用好幾把金鑰)**：哪一把用完或被限流，KT 就改用下一把。
- **62 個模型已經設好**參數和 context 大小，其他的從供應商的清單挑。聊到一半也能換模型。
- **模型服務沒回應時**，生物自己等、自己重試。畫面上看得到它在等，也能換一個模型。

[模型與金鑰](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/models-and-keys)

### 記憶和長對話

- **[記憶](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/modules/history-and-compaction#生物的記憶)**：生物記下的筆記，對話壓縮再多次都一字不差地回來。可以只給這段對話、給整個團隊，或給之後的每一段。
- [**壓縮**](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/modules/history-and-compaction)在旁邊跑，工作照做；你講過的話和精確的數值都留著。
- **[歷史搜尋](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/history-search)**：用字詞、用語意，或兩種一起，你和生物都能搜。
- [**對話**](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sessions)一段一個檔案：接著做、開分支、從中間分岔、送給別人、換台電腦打開。

### 團隊

- [**頻道**](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/terrariums)裡的每個人都聽得到。被點名的馬上讀，其他的晚點一起讀，閒聊不會把整隊叫起來。
- **交接線**：一隻生物每次答完，結果自動交給下一隻。
- **開幫手**：生物自己開幫手、派工作、做完讓它走。團隊能長多大由你定。
- **[分化](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/become-two)**：帶著所有記得的事生出一個分身，在自己的 Git 分支上做，做完把心得交回來。
- **配方**：一個 YAML 檔寫下整個團隊，也能從跑著的團隊直接產生。

### 你不在的時候

- **[`/goal`](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/goal)**：一輪接一輪做到目標達成。**`/persistent`**：給沒有終點的工作，生物自己幫自己設鬧鐘。
- **[計時器和排程](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/creatures#觸發器)**：`/triggers daily 09:00 on mon,thu check the backups`。
- **[Gems](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/gems)**：幫你顧整個 KT 的生物，一天至少自己醒一次，會在 KT、Discord、Telegram 或 QQ 傳訊息給你。
- **[腳本和 CI](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/scripts)**：`kt run … --task "…" --json` 給你回答、exit code 和花費。

### 其他 agent

- **[Claude Code 和 Google Antigravity](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/connect-agents)** 可以當團隊裡的生物。
- **[Claude Code、Codex 或任何能跑 shell 的 agent](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/symbionts)** 從自己的視窗進來當共生者：貼一段文字給它，它就進頻道了。
- **[KT 當 MCP server](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp-server)**：ChatGPT、Claude 等在你指定的資料夾裡幹活。

### 打造和分享

- **[Studio](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/raising-creatures)**：講出需求，邊設計邊試用，新舊兩代回答同一個問題直接比。
- **[套件](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/packages)**：生物、團隊、工具、外掛、skill、模型、聊天軟體和網頁，從市集、Git、資料夾或 zip 檔安裝。
- **[kt-biome](https://github.com/Kohaku-Lab/kt-biome)**，官方套件：軟體工程師、研究員、通用助理、三個團隊、長期記憶和聊天軟體。

## 怎麼組起來的

一個 agent 是一隻**生物**，一隊生物住在一個**生態瓶**裡，它們住的那幾台電腦合起來是一個 **laboratory**：

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh.svg">
  <img src="images/readme/layers-wide-light-zh.svg" width="100%" alt="laboratory 裡有生態瓶，生態瓶裡有生物，生物的內部是提示詞、模型、工具、外掛、記憶、觸發器、sub-agent、輸入和輸出">
</picture>
</p>

### 一隻生物

有事發生它就醒：你傳訊息、計時器響、頻道或別的生物開口。控制器呼叫模型，執行它要的工具和 sub-agent，結果送到你指定的地方；外掛在每個環節之間都插得進手。在硬碟上，它是一個裝著設定檔和提示詞的資料夾，也可以拿另一隻生物當底，只改不一樣的部分。[生物的更多細節](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/foundations/what-is-an-agent)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh.webp">
  <img src="images/readme/body-wide-light-zh.webp" width="100%" alt="一隻生物，身上標著控制器、輸入、輸出、觸發器、記憶、sub-agent、工具、提示詞和外掛">
</picture>
</p>

### 一個生態瓶

生態瓶是一張圖（graph）：裡面有誰、哪些頻道和交接線把它們接起來。它跑著跑著就會變。在兩個團隊之間接一條頻道就併成一隊，兩邊的紀錄都帶著；剪斷以後各自拿一份副本繼續。[關於這張圖](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/multi-agent/dynamic-graph)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh.webp">
  <img src="images/readme/join-wide-light-zh.webp" width="100%" alt="店員的生態瓶和園丁的生態瓶，正要用 #care 這條頻道接起來">
</picture>
</p>

### 一個 laboratory

別台電腦貼一行指令就加進來，一個團隊就能鋪在所有電腦上：跑訓練的生物住在有顯卡那台，寫東西的住在你的筆電。每隻用自己那台的檔案和指令，你在同一張圖上看得到全部。有電腦離線時，給它的訊息先等著。[多台電腦怎麼用](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/laboratory)

### Karyo，核心

每隻生物的底層都是 [Karyo](https://github.com/Kohaku-Lab/Karyo)：agent 迴圈獨立做成的函式庫，Python、TypeScript、Rust、C 都能用。想要開箱就能養的 agent 和團隊，用 KT；想每件事自己決定，直接用 Karyo。

## 用 Python 寫

**一個工具、一隻生物。** 函式就是工具，它的說明文字會告訴模型這工具是幹嘛的：

```python
import asyncio
import kohakuterrarium as kt

RUNNING = {"api": "1.8.2", "web": "3.1.0"}

@kt.tool
def running_version(service: str) -> str:
    """Which version of a service runs in production."""
    return RUNNING.get(service, "no such service")

async def main():
    agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[running_version], io="headless")
    await agent.start()
    result = await agent.run("Which entries of CHANGELOG.md are not in production yet?")
    print(result.text)
    await agent.stop()

asyncio.run(main())
```

**一個團隊。** 兩隻生物、一條頻道，第二隻做的事用串流收：

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium(session_dir="sessions") as engine:
    coder = await engine.add_creature("@kt-biome/creatures/swe", name="coder", io="headless")
    reviewer = await engine.add_creature("@kt-biome/creatures/general", name="reviewer", io="headless")
    await engine.connect(coder, reviewer, channel="drafts")

    async with reviewer.attach() as events:
        await coder.run("Fix the date parser and describe the change. Send it to #drafts.")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

**一條流程。** 步驟由你決定的時候，用[組合代數](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/composition)：生物和你自己的函式用運算子串起來。

```python
from kohakuterrarium.compose import factory

swe = factory("@kt-biome/creatures/swe", io="headless")
general = factory("@kt-biome/creatures/general", io="headless")

files = swe.returns(list[str])
bugs = (lambda path: f"Look for bugs in {path}.") >> swe
gaps = (lambda path: f"What do the tests of {path} leave out?") >> swe

check = (bugs & gaps).within(300) * 2 | (lambda path: f"{path}: not checked")
report = files >> check.each(limit=4) >> (lambda found: ["Put the worst first:", *found]) >> general

trace = await report.trace("Which files below src/ read user input?")
print(trace.value, trace.tokens)
```

| 寫法 | 做的事 |
|---|---|
| `a >> b` | 先跑 `a`，結果交給 `b` |
| `a & b` | 兩個同時跑 |
| `a \| b` | `a` 失敗就換 `b` |
| `a * 2` | 最多試兩次 |
| `.returns(list[str])` | 回傳指定型別：一般型別或 pydantic model，不符合就再問 |
| `.within(300)` | 最多五分鐘 |
| `.each(limit=4)` | 清單逐項跑，一次四個 |
| `.until(done)` | 一直重跑到 `done` 說可以 |
| `.trace(x)` | 拿到結果，附上每一步的紀錄和 token |

另外還有：[從 Python 操作事件、對話和配方](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/programmatic-usage)、繼承 `KTError` 的錯誤型別、[寫測試用](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/programmatic-usage#測試你的整合)的腳本模型和假時鐘，以及 `kt validate`：檢查整個套件，指出哪個檔案哪一行。[附程式的範例](examples/)

## 想做什麼，就寫什麼

| 你想要 | 你要寫 | 從這裡開始 |
|---|---|---|
| 一隻別種生物 | 在 Studio 講一句話，或一個放提示詞的資料夾 | [養一隻](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/raising-creatures)、[手寫](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-creature) |
| 它多會做一件事 | 一個 Python 函式 | [第一個自訂工具](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-custom-tool) |
| 它做每件事都守的規矩 | 一個外掛 | [第一個外掛](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-plugin) |
| 多一種叫醒它的方式 | 一個觸發器 | [第一個觸發器](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-trigger) |
| 分工固定的團隊 | 一份 `terrarium.yaml` | [第一個生態瓶](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-terrarium) |
| 其他輸入輸出、sub-agent | 各寫一個 class | [自訂模組](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/custom-modules) |
| 別的聊天軟體或語音服務 | 套件裡的一個 class | [聊天應用程式](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/custom-modules#聊天應用程式) |
| 網頁裡多一個分頁、面板、圖表或按鈕 | 套件裡的 JavaScript 模組 | [UI 擴充](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/ui-extensions) |
| 把別的 agent 程式當生物 | 一個只要實作一個方法的子類別 | [外部生物](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/external-creatures) |
| 網站後面放一隻生物 | FastAPI app 裡的幾行 | [放進你的服務](https://karyo.kohaku-lab.org/zh-TW/terrarium#serve) |
| 用其他語言呼叫 KT | 打它的 API | [HTTP 和 WebSocket](https://terrarium.kohaku-lab.org/zh-TW/docs/reference/http) |

## 跑在哪裡

| 從哪裡連 | 怎麼用 |
|---|---|
| **瀏覽器** | `kt serve start` |
| **桌面** | [應用程式](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/desktop-app)支援 Windows、macOS、Linux，有系統匣、通知，和一顆叫它到最前面的快捷鍵 |
| **終端機** | `kt` 打開 [ktui](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/ktui)：聊天、關係圖、工作、除錯、設定 |
| **手機** | [掃 QR code](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside)，在家在外都連得到，通知上就能回 |
| **只有一支 Android 手機** | [App](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside#android-app) 在手機上直接跑 KT，附 shell 和 Git |
| **VS Code** | [擴充功能](extensions/vscode/README.md)：選幾行，提問、修正、解釋 |
| **Discord、Telegram、QQ** | [跟 Gems 聊](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/gems#在-discord-裡) |

| 讓它在哪裡做 | 怎麼做 |
|---|---|
| **伺服器或容器裡** | `kt run @kt-biome/creatures/swe --at me@server:/srv/app`：[指令和檔案在那邊](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/work-elsewhere)，KT 和金鑰留在你這邊 |
| **你的其他電腦上** | [laboratory](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/laboratory)：每台貼一行 |
| **一直開著，只給你** | `kt serve start`，加上 `kt serve at-login on` |
| **一直開著，給好幾個人** | [Docker](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-docker) 或 [systemd](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-systemd)，放在[你自己的網域](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-reverse-proxy)後面 |

```bash
docker run -d -p 127.0.0.1:8001:8001 -v kt-home:/home/kt/.kohakuterrarium ghcr.io/kohaku-lab/kohakuterrarium
```

打開[帳號](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/authentication)功能後，每個人有自己的對話、專案、資料夾和 Gems。帳號可以限定只能碰指定的資料夾、不能執行指令。

## 接下來

- [快速開始](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/getting-started)、[短篇教學](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/start-here)，和[可以直接試的現成團隊](https://terrarium.kohaku-lab.org/zh-TW/examples)
- [裡面怎麼運作](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts)，和[原始碼逐個套件的說明](src/kohakuterrarium/README.md)
- [一起做](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 聊聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 為基礎：衍生作品的名稱要保留「Kohaku」或「Terrarium」，並在看得見的地方註明來源。[Kohaku Lab](https://kohaku-lab.org) 出品。

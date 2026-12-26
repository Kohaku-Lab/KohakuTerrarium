---
title: KohakuTerrarium 文件
summary: 教學、指南、概念說明、參考和開發文件，都從這裡找。
tags:
  - overview
  - docs
---

# KohakuTerrarium 文件

KohakuTerrarium 是用來做 agent 的框架：agent 會自己決定下一步、呼叫工具、記得做過的事，不只是把模型包一層。

基本單位是**生物**：一隻能自己運作的 agent，有自己的模型、工具、sub-agent、觸發器、提示詞和輸入輸出。它可以單獨跑，可以拿另一隻來改，也可以放進套件給別人用。**生態瓶**讓生物持續活著、一起工作：它記住誰連著誰、有哪些對話，生物中途加入或離開也由它處理。**Studio** 在它上面，管理套件、模型和金鑰、進行中和存下的對話；網頁、桌面應用程式和 `kt` 指令都透過它做事。只用一隻生物時，這些都不用管。全部都是 Python，任何一層都能放進你自己的程式。

文件分四種：教學帶你一步步做出東西，指南回答「這件事我要怎麼做」，概念說明為什麼是這樣，參考列出每個欄位、指令和方法。

<a id="選擇你的路徑"></a>

## 從哪裡開始

| 你想…… | 看這些 |
|---|---|
| **先了解這個專案** | [快速開始](guides/getting-started.md) · [什麼是 agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **用指令或網頁** | [快速開始](guides/getting-started.md) · [用伺服器提供 KT](guides/serving.md) · [CLI 參考](reference/cli.md) |
| **自己做生物** | [生物](guides/creatures.md) · [設定檔](guides/configuration.md) · [自訂模組](guides/custom-modules.md) |
| **放進自己的 Python 程式** | [從 Python 使用](guides/programmatic-usage.md) · [組合代數](guides/composition.md) · [Python API](reference/python.md) |
| **幫忙開發框架本身** | [開發](dev/README.md) · [框架內部](dev/internals.md) · [測試](dev/testing.md) |

<a id="文件結構"></a>

## 有哪些文件

<a id="tutorials"></a>

### 教學

一步一步跟著做。

- [從這裡開始](tutorials/start-here.md)
- [從零組一隻生物](tutorials/creature-from-scratch.md)
- [行為該放在哪裡](tutorials/thinking-in-modules.md)
- [第一個觸發器](tutorials/first-trigger.md)
- [第一隻生物](tutorials/first-creature.md)
- [第一個生態瓶](tutorials/first-terrarium.md)
- [第一次從 Python 使用](tutorials/first-python-embedding.md)
- [第一個自訂工具](tutorials/first-custom-tool.md)
- [第一個外掛](tutorials/first-plugin.md)
- [第一個套件](tutorials/first-package.md)
- [在 Studio 做第一個套件](tutorials/first-package-in-studio.md)
- [分享套件](tutorials/sharing-a-package.md)
- [幫你的主機上鎖](tutorials/locking-down-your-host.md)

<a id="guides"></a>

### 使用指南

「這件事我要怎麼做」。這裡列常用的，全部在[使用指南](guides/README.md)。

**第一步**

- [快速開始](guides/getting-started.md)：安裝 KT 和 kt-biome，跑起第一隻生物。
- [模型與金鑰](guides/models-and-keys.md)：接上供應商、存金鑰或登入、選模型。
- [改東西前先問你](guides/asking-before-changes.md)：生物跑指令或改檔案前要不要先問你。
- [在伺服器或容器裡工作](guides/work-elsewhere.md)：生物留在這裡，指令和檔案在另一台電腦：用 SSH、在容器裡，或在自己連到 KT 的機器上。
- [應用程式的設定](guides/settings.md)：主題、語言、通知、log、資料夾，以及有哪些東西對外開放。
- [備份與搬家](guides/back-up-and-move.md)：複製 KT、換新電腦，以及搬了位置的資料夾。
- [費用](guides/cost.md)：一段對話花了多少，怎麼少花一點。
- [終端機介面](guides/ktui.md)：ktui 的頁面、按鍵和指令。
- [終端機指令](guides/terminal-commands.md)：一行指令安裝、`kt` 和它的啟動畫面、關掉終端機後還在跑的對話。
- [在腳本裡使用 KT](guides/scripts.md)：從 shell 腳本、CI、cron 或 PowerShell 交給生物一件事，拿回答和 exit code。
- [桌面應用程式](guides/desktop-app.md)：安裝版應用程式和 `kt app`、第一次打開時系統的警告、終端機指令，以及本機服務怎麼保護。
- [VS Code](guides/vscode.md)：在程式碼旁邊跟生物一起工作，從編輯器安裝和啟動。
- [畫布](guides/canvas.md)：看、比較、保存生物做出來的網頁、文件、程式碼和圖片。
- [提案](guides/proposals.md)：回答生物的問題、看它交出來的東西、指出要改的地方。
- [貼圖](guides/stickers.md)：傳貼圖、讓 Gems 用貼圖回你，以及自己做貼圖包。
- [語音](guides/voice.md)：在輸入框用講的（也可以用自己電腦上的模型），回答也能唸出來。
- [工作紀錄與恢復](guides/sessions.md)：`.kohakutr` 檔案裡有什麼、怎麼接著做、怎麼回頭看對話。
- [歷史搜尋](guides/history-search.md)：用關鍵字或意思搜以前的對話。

**自己會做事的生物**

- [Gems](guides/gems.md)：照看整個 KT、會自己醒來的生物。
- [Drive 與 /goal](guides/goal.md)：交給生物一件要做很多輪、做到達成目標為止的事。
- [電腦操作](guides/computer-use.md)：生物自己的螢幕，在 Docker、WSL 裡，或 Linux 上你的螢幕旁邊。
- [瀏覽器](guides/browser.md)：讓生物用真的瀏覽器，以及它能連哪些網站。
- [連接 Claude Code、Codex、agy 等](guides/connect-agents.md)：讓 KT 把它們啟動進團隊、讓它進某段對話，或讓它管理 KT；什麼時候用哪一種。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進某段對話，或讓它管理整個 KT。
- [外部生物](guides/external-creatures.md)：把別的 agent 程式當成 KT 的生物。

**用其他裝置，或放到伺服器上**

- [在外面使用](guides/use-from-outside.md)：手機掃 QR code，就能用你的 KT。
- [用伺服器提供 KT](guides/serving.md)：用 `kt web`、`kt app` 或 `kt serve` 打開網頁和 API。
- [登入與 token](guides/authentication.md)：誰能用、誰能改設定：host token、管理員 token 和使用者帳號。
- [使用多台電腦](guides/laboratory.md)：讓一個 KT 用好幾台電腦，不同電腦上的生物可以一起工作。
- [用 Docker 部署](guides/deployment-docker.md)：三種現成的 compose 設定，用官方的 image。
- [用 systemd 部署](guides/deployment-systemd.md)：用 `kt service install` 裝成系統服務。
- [反向代理與 TLS](guides/deployment-reverse-proxy.md)：用 nginx 或 Cloudflare Tunnel 加 HTTPS。

**自己動手做**

- [養一隻生物](guides/raising-creatures.md)：在 Studio 說你要它做什麼、試用、講哪裡不對，然後讓它上工。
- [做一隻生物](guides/creatures.md)：寫提示詞、選工具、sub-agent 和模型，再分享給別人。
- [生態瓶](guides/terrariums.md)：讓好幾隻生物一起工作：頻道、output wiring，以及在執行中增減成員。
- [設定檔](guides/configuration.md)：按你想做的事，講生物的設定檔怎麼寫。
- [自訂模組](guides/custom-modules.md)：自己寫工具、觸發器、輸入、輸出和 sub-agent。
- [外掛](guides/plugins.md)：不用改工具，就能在呼叫前後加自己的規則，或在提示詞裡加內容。
- [sub-agent](guides/sub-agents.md)：內建的和自己寫的 sub-agent、它們的額度和壓縮。
- [MCP](guides/mcp.md)：把 MCP 伺服器接給生物，用它們的工具。
- [套件](guides/packages.md)：安裝套件，以及發布自己的。
- [UI 擴充](guides/ui-extensions.md)：在網頁加自己的分頁和面板。

**從 Python 使用**

- [從 Python 使用](guides/programmatic-usage.md)：在自己的程式裡跑生物。
- [組合代數](guides/composition.md)：用 `>>`、`&`、`|`、`*` 把 agent 和函式串起來。
- [Studio](guides/studio.md)：在程式裡管理套件、模型、金鑰和對話。
- [從 Python 使用 Drive](guides/programmatic-drive.md)：建立和管理 Drive，以及恢復後會怎樣。
- [範例](guides/examples.md)：附帶的生物、生態瓶和程式，先看哪個、為什麼。

<a id="concepts"></a>

### 核心概念

講為什麼是這樣，想弄懂原理時再看。

- [總覽](concepts/README.md)
- [基礎](concepts/foundations/README.md)
- [模組](concepts/modules/README.md)：生物由哪些部分組成。
- [多隻生物](concepts/multi-agent/README.md)：什麼時候用 sub-agent，什麼時候用好幾隻生物。
- [Python 原生](concepts/python-native/README.md)：agent 就是 Python 物件，可以組合起來。
- [用法模式](concepts/patterns.md)：把 agent 放進外掛、放進工具，以及類似的用法。
- [適用範圍](concepts/boundaries.md)：什麼時候不必照這套做法，什麼時候不適合用這個框架。
- [實作筆記](concepts/impl-notes/README.md)：怎麼解析模型的輸出、怎麼組提示詞，以及其他內部細節。

<a id="reference"></a>

### 參考

要查確切寫法時用。

- [命令列](reference/cli.md)：每一個 `kt` 指令和選項。
- [設定檔](reference/configuration.md)：每一個欄位、類型和預設值。
- [HTTP API](reference/http.md)：REST 和 WebSocket。
- [Python API](reference/python.md)：類別和方法。
- [內建功能](reference/builtins.md)：所有內建的工具、sub-agent、觸發器、輸入和輸出。
- [內建外掛](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 等外掛的選項。
- [外掛 hook](reference/plugin-hooks.md)：每個 hook 什麼時候執行、收到什麼。

<a id="development"></a>

### 開發

給一起開發框架的人。

- [開發](dev/README.md)
- [測試](dev/testing.md)
- [框架內部](dev/internals.md)
- [前端架構](dev/frontend.md)

<a id="程式碼庫地圖"></a>

## 原始碼在哪裡

每個資料夾裡的 `README.md` 寫它負責什麼、依賴誰。

```
src/kohakuterrarium/
  core/             Agent 執行時、controller、executor、events、environment
  bootstrap/        LLM、tools、I/O、triggers 的初始化工廠
  cli/              CLI 指令（Studio 服務之上的介面）
  packages/         套件的安裝、manifest 與 @pkg 解析
  terrarium/        執行時引擎：生物、圖的拓樸、頻道、熱插拔
  studio/           管理層：目錄、身分、對話、儲存、attach、編輯器
  builtins/         內建工具、sub-agent、I/O 模組、TUI、使用者指令
  builtin_skills/   內建工具與 sub-agent 的說明文件，需要時才載入
  session/          對話儲存、格式轉換、歷史搜尋、embeddings
  serving/          網頁與桌面的啟動輔助
  api/              Studio 與 Terrarium 之上的 FastAPI HTTP 與 WebSocket 介面
  modules/          tools、inputs、outputs、triggers、sub-agents 的協定
  llm/              LLM 供應商、profiles、API 金鑰管理
  parsing/          工具呼叫解析與串流
  prompt/           提示詞組裝、聚合、plugins、skill 載入
  testing/          測試基礎設施

src/kohakuterrarium-frontend/   Vue 網頁前端
kt-biome (separate repo)        展示用套件：creatures、terrariums、plugins
examples/                       可執行範例
docs/                           這份文件
```

<a id="這份文件的承諾"></a>

## 每種文件該做到什麼

- **教學**帶你從零做出能用的東西。
- **指南**告訴你一件事怎麼做完。
- **概念**告訴你它為什麼是這樣。
- **參考**告訴你有哪些東西。

如果某一頁寫著 "comprehensive"、"powerful" 或 "seamless"，它大概已經過時了。歡迎送 PR。
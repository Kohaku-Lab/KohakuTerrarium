---
title: KohakuTerrarium 文件說明
summary: 概念模型、指南、教學、參考資料與開發說明的首頁。
tags:
  - overview
  - docs
---

# KohakuTerrarium 文件說明

KohakuTerrarium 是用來打造 agent 的框架：agent 會自己決定下一步、呼叫工具、記得做過的事，而不只是把模型包一層。

基本單位是**生物**：一隻能獨立運作的 agent，有自己的控制器、工具、子代理、觸發器、提示詞與輸入輸出。生物可以單獨執行、繼承另一隻生物，或隨套件一起發布。**生態瓶**是承載生物的執行引擎：只有一隻生物時，就是只有一個節點的圖；一隊生物，是用頻道連起來的圖。引擎記住誰連著誰、有哪些工作階段，生物中途加入或離開也由它處理。**Studio** 是引擎上面的管理層：套件、模型與金鑰、進行中與存下來的工作階段。網頁介面、桌面應用程式與 `kt` 指令都透過它做事。只用一隻生物時，你不必直接碰引擎。全部都是 Python，任何一層都能放進你自己的程式。

文件分成四種：教學帶你一步一步做，指南回答「我要怎麼完成某件事」，概念說明為什麼是這樣，參考列出每個欄位、指令與方法。

## 選擇你的路徑

| 你現在是... | 從這裡開始 |
|---|---|
| **想先了解這個專案** | [快速開始](guides/getting-started.md) · [什麼是 agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **使用指令或網頁介面** | [快速開始](guides/getting-started.md) · [用伺服器提供 KT](guides/serving.md) · [CLI 參考](reference/cli.md) |
| **自己做生物** | [生物](guides/creatures.md) · [設定檔](guides/configuration.md) · [自訂模組](guides/custom-modules.md) |
| **放進自己的 Python 程式** | [從 Python 使用](guides/programmatic-usage.md) · [組合代數](guides/composition.md) · [Python API](reference/python.md) |
| **幫忙開發框架本身** | [開發](dev/README.md) · [框架內部](dev/internals.md) · [測試](dev/testing.md) |

## 文件結構

### Tutorials

一步一步跟著做。

- [第一隻生物](tutorials/first-creature.md)
- [第一個生態瓶](tutorials/first-terrarium.md)
- [第一次 Python 嵌入](tutorials/first-python-embedding.md)
- [第一個自訂工具](tutorials/first-custom-tool.md)
- [第一個外掛](tutorials/first-plugin.md)
- [第一個套件](tutorials/first-package.md)
- [在 Studio 做第一個套件](tutorials/first-package-in-studio.md)
- [分享套件](tutorials/sharing-a-package.md)
- [給你的主機加鎖](tutorials/locking-down-your-host.md)

### Guides

「我要怎麼完成某件事」。完整清單在[使用指南](guides/README.md)。

**第一步**

- [快速開始](guides/getting-started.md)：安裝 KT 與 kt-biome，跑起第一隻生物。
- [模型與金鑰](guides/models-and-keys.md)：連接供應商、存放金鑰或登入、選擇模型。
- [改東西前先詢問](guides/asking-before-changes.md)：生物在執行指令或改檔案之前要不要先問你。
- [應用程式的設定](guides/settings.md)：主題、語言、通知、日誌、資料夾，以及哪些東西對外開放。
- [備份與搬家](guides/back-up-and-move.md)：複製 KT、換新電腦，以及換了位置的資料夾。
- [費用](guides/cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [終端機介面](guides/ktui.md)：ktui 的頁面、按鍵與指令。
- [終端機指令](guides/terminal-commands.md)：一行指令安裝、`kt-ui` 與它的啟動畫面、關掉終端機後仍繼續的工作階段。
- [桌面應用程式](guides/desktop-app.md)：安裝好的應用程式與 `kt app`、第一次開啟時系統的警告、終端機指令，以及本機服務怎麼受到保護。
- [VS Code](guides/vscode.md)：在程式碼旁邊和生物一起工作，從編輯器安裝與啟動。
- [畫布](guides/canvas.md)：查看、比較與保存生物做出來的網頁、文件、程式碼與圖片。
- [提案](guides/proposals.md)：回答生物的問題，看它交出來的東西，指出要改的地方。
- [貼圖](guides/stickers.md)：傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
- [工作階段與恢復](guides/sessions.md)：`.kohakutr` 檔案裡有什麼、怎麼恢復生物、怎麼回看對話。
- [歷史搜尋](guides/history-search.md)：用關鍵字或語意搜尋以前的工作階段，以及 embedding 供應商。

**自己工作的生物**

- [Gems](guides/gems.md)：照看你整個 KT、會自己醒來的生物。
- [驅力與 /goal](guides/goal.md)：生物會跨越許多輪持續進行、直到達成目標的事。
- [電腦操作](guides/computer-use.md)：生物自己的螢幕，在 Docker、WSL 裡，或 Linux 上你的螢幕旁邊。
- [瀏覽器](guides/browser.md)：`browser` 外掛：真正的 Chromium、六個工具，以及能連到哪些網站。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進入工作階段，或讓它管理整個 KT。
- [外部生物](guides/external-creatures.md)：把 KT 外面的 agent 程式當成生物執行：介面、KT 提供給它的服務、與後端的連接。

**從其他裝置與在伺服器上**

- [在外面使用](guides/use-from-outside.md)：用手機使用你的 KT，以 QR code 配對。
- [用伺服器提供 KT](guides/serving.md)：`kt serve` 提供 HTTP API、WebSocket 與網頁介面，`kt app` 開啟桌面版。
- [登入與權杖](guides/authentication.md)：主機權杖、管理員權杖與使用者帳號。
- [Laboratory](guides/laboratory.md)：一個 KT 用好幾台機器：`kt serve start --mode lab-host` 與 `kt lab-client`、每台機器的憑證、分散在多台機器的生態瓶與恢復。
- [Docker 部署](guides/deployment-docker.md)：三種 compose 設定（全部在一起、host 加 worker、分散式），都用 GHCR 上的官方映像。
- [systemd 部署](guides/deployment-systemd.md)：用 `kt service install` 裝成權限收緊的 systemd 服務。
- [反向代理部署](guides/deployment-reverse-proxy.md)：由 nginx 或 Cloudflare Tunnel 處理 TLS 的設定。

**打造自己的**

- [撰寫生物](guides/creatures.md)：寫提示詞、挑選工具與子代理、選擇模型，以及發布給別人用。
- [生態瓶](guides/terrariums.md)：讓好幾隻生物一起工作：頻道、輸出接線、特權節點、執行中增減成員、觀察。
- [設定檔](guides/configuration.md)：生物設定檔的結構、繼承、提示詞怎麼串接、日常會用到的欄位。
- [自訂模組](guides/custom-modules.md)：寫自己的輸入、觸發器、工具、輸出與子代理，並接到生物上。
- [外掛](guides/plugins.md)：有哪些 hook、怎麼在提示詞裡加內容、什麼時候該用外掛。
- [子代理](guides/sub-agents.md)：內建的與寫在設定檔裡的子代理、它們的額度與自動壓縮。
- [MCP](guides/mcp.md)：連接 Model Context Protocol 伺服器，讓生物使用它們的工具。
- [套件](guides/packages.md)：用 `kt install` 安裝、`kohaku.yaml` 怎麼寫、`@pkg/` 參照、發布自己的套件。
- [UI 擴充](guides/ui-extensions.md)：在網頁介面加入自己的分頁、面板與渲染器。

**從 Python 使用**

- [從 Python 使用](guides/programmatic-usage.md)：在自己的程式裡使用 `Terrarium`、`Creature`、`Studio` 與底層的 `Agent`。
- [組合代數](guides/composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 和 async 函式串起來。
- [Studio](guides/studio.md)：管理套件、模型與金鑰、工作階段、存檔與編輯器的那一層。
- [從 Python 使用驅力](guides/programmatic-drive.md)：建立與管理驅力、提議完成、它們怎麼存下來，以及恢復之後會怎樣。
- [範例](guides/examples.md)：附帶的生物、生態瓶與程式碼範例，先看哪個、為什麼。

### Concepts

說明事情為什麼是這樣。這裡講的是想法，不是欄位清單；想弄懂原理時再來看。

- [總覽](concepts/README.md)
- [基礎](concepts/foundations/README.md)
- [模組](concepts/modules/README.md)：控制器、輸入、觸發器、工具、子代理、輸出、頻道、外掛、記憶、工作階段。
- [多隻生物](concepts/multi-agent/README.md)：生態瓶、特權節點、會變動的圖、頻道怎麼連。
- [Python 原生](concepts/python-native/README.md)：agent 就是 Python 物件，以及組合代數。
- [用法模式](concepts/patterns.md)：把 agent 放進外掛、放進工具，以及類似的用法。
- [適用範圍](concepts/boundaries.md)：什麼時候可以不理會這套想法，什麼時候不適合用這個框架。
- [實作說明](concepts/impl-notes/README.md)：怎麼解析串流、怎麼組成提示詞，以及其他內部細節。

### Reference

每一項都列出來，用來查。

- [CLI 參考](reference/cli.md)：每一個 `kt` 指令與選項。
- [設定檔參考](reference/configuration.md)：每一個欄位、型別與預設值。
- [HTTP API](reference/http.md)：REST 與 WebSocket 端點。
- [Python API](reference/python.md)：類別、方法與協定。
- [內建項目](reference/builtins.md)：所有內建工具、子代理與輸入輸出模組。
- [內建外掛](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 等外掛的選項。
- [外掛 hook](reference/plugin-hooks.md)：每個 hook 的簽章。

### Development

給一起開發框架的人。

- [開發](dev/README.md)
- [測試](dev/testing.md)
- [框架內部](dev/internals.md)
- [前端架構](dev/frontend.md)

## 程式碼庫地圖

原始碼按執行時的子系統分資料夾，不照讀者的目的分。每個子套件裡的 `README.md` 說明它負責什麼、依賴誰。

```
src/kohakuterrarium/
  core/             Agent 執行時、controller、executor、events、environment
  bootstrap/        LLM、tools、I/O、triggers 的初始化工廠
  cli/              CLI 指令（Studio 服務之上的介面）
  packages/         套件的安裝、manifest 與 @pkg 解析
  terrarium/        執行時引擎：生物、圖的拓樸、頻道、熱插拔
  studio/           管理層：目錄、身分、工作階段、儲存、attach、編輯器
  builtins/         內建工具、子代理、I/O 模組、TUI、使用者指令
  builtin_skills/   內建工具與子代理的說明文件，需要時才載入
  session/          工作階段儲存、格式轉換、歷史搜尋、embeddings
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

## 這份文件的承諾

- **教學**帶你從零做出第一個能用的東西。
- **指南**告訴你怎麼完成一件事。
- **概念**告訴你它為什麼是這樣。
- **參考**告訴你有哪些東西。

如果某一頁寫著 "comprehensive"、"powerful" 或 "seamless"，它大概已經過時了。歡迎送 PR。
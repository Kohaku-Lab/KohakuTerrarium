---
title: KohakuTerrarium 文件說明
summary: 概念模型、指南、教學、參考資料與開發說明的首頁。
tags:
  - overview
  - docs
---

# KohakuTerrarium 文件說明

KohakuTerrarium 是一個用來建構真正代理的框架，而不只是 LLM 包裝器。

其中的一級抽象是 **生物**：一種可獨立運作的代理，擁有自己的控制器、工具、子代理、觸發器、提示詞與輸入/輸出。生物可以獨立執行、繼承自另一隻生物，或隨套件一同發布。**生態瓶** 是承載生物的執行引擎：一隻生物就是只有一個節點的圖，一隊生物是用頻道接起來的圖。只用一隻生物時，你不必直接操作引擎；要管理成員、接線與工作階段時再學它。所有內容都是 Python，你可以把其中任何部分嵌入自己的程式碼中。

這份文件分為四個層次：tutorials（教學式）、guides（任務導向）、concepts（心智模型）與 reference（完整查詢）。請依照你目前所在階段選擇適合的內容。

## 選擇你的路徑

| 你現在是... | 從這裡開始 |
|---|---|
| **正在評估這個專案** | [Getting Started](guides/getting-started.md) · [What is an agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **正在操作 CLI / 儀表板** | [Getting Started](guides/getting-started.md) · [Serving](guides/serving.md) · [CLI Reference](reference/cli.md) |
| **正在建立生物** | [生物](guides/creatures.md) · [Configuration](guides/configuration.md) · [Custom Modules](guides/custom-modules.md) |
| **正在嵌入到 Python** | [Programmatic Usage](guides/programmatic-usage.md) · [Composition](guides/composition.md) · [Python API](reference/python.md) |
| **正在為框架本身做出貢獻** | [Development](dev/README.md) · [Framework Internals](dev/internals.md) · [Testing](dev/testing.md) |

## 文件結構

### Tutorials

逐步式學習路徑。

- [從這裡開始](tutorials/start-here.md)
- [從零組一隻生物](tutorials/creature-from-scratch.md)
- [行為該放在哪裡](tutorials/thinking-in-modules.md)
- [第一個 Trigger](tutorials/first-trigger.md)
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

任務導向文件：「我要如何完成 X」。完整清單在[使用指南](guides/README.md)。

**第一步**

- [快速開始](guides/getting-started.md)：安裝框架、安裝 kt-biome、跑起一個 agent。
- [模型與金鑰](guides/models-and-keys.md)：連接供應商、存放金鑰或登入、選擇模型。
- [改東西前先詢問](guides/asking-before-changes.md)：生物在執行指令或改檔案之前要不要先問你。
- [應用程式的設定](guides/settings.md)：主題、語言、通知、記錄檔、資料夾，以及哪些東西對外開放。
- [備份與搬家](guides/back-up-and-move.md)：複製 KT、換新電腦，以及換了位置的資料夾。
- [費用](guides/cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [終端機介面](guides/ktui.md)：ktui 的頁面、按鍵與指令。
- [終端機指令](guides/terminal-commands.md)：一行指令安裝、`kt-ui` 與它的啟動畫面、關掉終端機後仍繼續的工作階段。
- [桌面應用程式](guides/desktop-app.md)：已安裝的應用程式與 `kt app`、終端機指令、本機服務如何受保護、首次執行的放行。
- [VS Code](guides/vscode.md)：在程式碼旁邊和生物一起工作，從編輯器安裝與啟動。
- [畫布](guides/canvas.md)：查看、比較與保存生物做出來的網頁、文件、程式碼與圖片。
- [提案](guides/proposals.md)：回答生物的問題，看它交出來的東西，指出要改的地方。
- [貼圖](guides/stickers.md)：傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
- [工作階段與恢復](guides/sessions.md)：`.kohakutr` 檔案怎麼運作、如何恢復生物、怎麼重播對話歷史。
- [歷史搜尋](guides/history-search.md)：工作階段上的 FTS5 + vector 搜尋、embedding 供應商、檢索模式。

**自己工作的生物**

- [Gems](guides/gems.md)：照看你整個 KT、會自己醒來的生物。
- [驅力與 /goal](guides/goal.md)：生物會跨越許多輪持續進行、直到達成目標的事。
- [電腦操作](guides/computer-use.md)：生物自己的螢幕，在 Docker、WSL 裡，或 Linux 上你的螢幕旁邊。
- [瀏覽器](guides/browser.md)：`browser` 外掛：真正的 Chromium、六個工具、網路政策、sandbox 與 permgate。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進入工作階段，或讓它管理整個 KT。
- [外部生物](guides/external-creatures.md)：把外部 agent harness 當作生物執行；介面、host 服務、後端綁定。

**從其他裝置與在伺服器上**

- [在外面使用](guides/use-from-outside.md)：用手機使用你的 KT，以 QR code 配對。
- [Serving](guides/serving.md)：`kt serve` 提供的 HTTP API + WebSocket + 網頁 dashboard、`kt app` 提供桌面版。
- [認證](guides/authentication.md)：主機權杖、管理權杖與使用者帳戶。
- [Laboratory](guides/laboratory.md)：多節點部署：`kt serve start --mode lab-host` + `kt lab-client`、每個 worker 的憑證、多節點生態瓶、cluster resume。
- [Docker 部署](guides/deployment-docker.md)：三種 compose 模式（AIO、host + worker、分散式），均使用 GHCR 官方映像。
- [systemd 部署](guides/deployment-systemd.md)：透過 `kt service install` 安裝為強化後的 systemd 服務。
- [反向代理部署](guides/deployment-reverse-proxy.md)：TLS 終止的 nginx 與 Cloudflare Tunnel 設定。

**打造自己的**

- [撰寫生物](guides/creatures.md)：提示詞設計、工具與子代理挑選、LLM 設定檔、發佈生物供他人重用。
- [生態瓶](guides/terrariums.md)：橫向多代理，頻道、輸出接線、特權節點、熱插拔、觀察。
- [設定檔](guides/configuration.md)：生物設定的結構、繼承、prompt 鏈、日常會用到的欄位。
- [自訂模組](guides/custom-modules.md)：自訂輸入、觸發器、工具、輸出、子代理的寫法與註冊。
- [外掛](guides/plugins.md)：lifecycle hook 與 prompt 貢獻的用法、組合、時機。
- [子代理](guides/sub-agents.md)：內建與內聯專家、執行期預算外掛和自動壓縮。
- [MCP](guides/mcp.md)：連接 Model Context Protocol 伺服器，把它們的工具暴露給生物。
- [套件](guides/packages.md)：透過 `kt install` 安裝、`kohaku.yaml` manifest、`@pkg/` 參照、發佈自己的套件。
- [UI 擴充](guides/ui-extensions.md)：在網頁介面加入自己的分頁、面板與渲染器。

**從 Python 使用**

- [程式化使用](guides/programmatic-usage.md)：在你自己的 Python 程式碼裡驅動 `Terrarium`、`Creature`、`Studio` 與底層 `Agent`。
- [組合代數](guides/composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 與 async callable 串起來。
- [Studio](guides/studio.md)：目錄、身分、工作階段、儲存與編輯器的管理層。
- [Programmatic Drive](guides/programmatic-drive.md)：長期工作背後的執行期，從 Python 使用：建立/管理 Drive、提議完成、sidecar 持久化、resume。
- [範例](guides/examples.md)：內附範例生物、生態瓶、程式碼的導覽：先看哪個、為什麼。

### Concepts

心智模型，說明事情為什麼會是這樣。Concept 文件教的是模型，而不是欄位清單；它假設你想理解，而不只是完成設定。

- [Overview](concepts/README.md)
- [Foundations](concepts/foundations/README.md)
- [Modules](concepts/modules/README.md)：controller、input、trigger、tool、sub-agent、output、channel、plugin、memory、session。
- [Multi-agent](concepts/multi-agent/README.md)：生態瓶、特權節點、動態圖、channel topology。
- [Python-native](concepts/python-native/README.md)：將代理視為 Python 值，以及組合代數。
- [Patterns](concepts/patterns.md)：agent-inside-plugin、agent-inside-tool 與相關用法。
- [Boundaries](concepts/boundaries.md)：何時該忽略這層抽象、何時這個框架不適合。
- [Implementation notes](concepts/impl-notes/README.md)：串流解析、提示詞聚合與其他內部細節。

### Reference

完整查詢資料。

- [CLI Reference](reference/cli.md)：每一個 `kt` 指令與旗標。
- [Configuration Reference](reference/configuration.md)：每一個設定欄位、型別與預設值。
- [HTTP API](reference/http.md)：REST 與 WebSocket 端點。
- [Python API](reference/python.md)：類別、方法與協定。
- [Built-ins Catalog](reference/builtins.md)：所有內建工具、子代理與 I/O 模組。
- [內建外掛](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 的參考。
- [Plugin Hooks](reference/plugin-hooks.md)：每個 hook 的簽章。

### Development

提供給框架本身的貢獻者。

- [Development home](dev/README.md)
- [Testing](dev/testing.md)
- [Framework Internals](dev/internals.md)
- [Frontend Architecture](dev/frontend.md)

## 程式碼庫地圖

原始碼是依執行時子系統組織，而不是依讀者意圖分類。每個子套件中的套件內 `README.md` 都會說明其內部職責與相依方向。

```
src/kohakuterrarium/
  core/             Agent 執行時、controller、executor、events、environment
  bootstrap/        LLM、tools、I/O、triggers 的初始化工廠
  cli/              CLI 指令（Studio 服務之上的介面）
  packages/         套件的安裝、manifest 與 @pkg 解析
  terrarium/        執行時引擎：生物、圖的拓樸、頻道、熱插拔
  studio/           管理層：目錄、身分、工作階段、儲存、attach、編輯器
  builtins/         內建工具、子代理、I/O 模組、TUI、使用者指令
  builtin_skills/   供按需文件化工具與子代理使用的 Markdown skill 清單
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
docs/                           這個目錄樹
```

## 這份文件的承諾

- **Guides** 告訴你如何完成 X。
- **Concepts** 告訴你為什麼 X 會這樣運作。
- **Reference** 告訴你有哪些 X 存在。
- **Tutorials** 帶你從零開始做出第一個可用的 X。

如果某個頁面寫著「comprehensive」、「powerful」或「seamless」，它大概已經過時了。請送出 PR。
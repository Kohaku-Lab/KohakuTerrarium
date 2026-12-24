---
title: 使用指南
summary: 怎麼完成某件事：做生物、讓它們一起工作、發布與部署。
tags:
  - guides
  - overview
---

# 使用指南

每一份指南回答一個具體的問題：「怎麼繼承另一隻生物？」、「怎麼讓生物記住東西？」、「怎麼放上伺服器？」。

教學從零開始，指南不會：這裡假設你已經有一隻能用的生物，現在想加點什麼或改點什麼。
要查每一個欄位，請看[參考](../reference/README.md)；指南只講怎麼選、怎麼做。

## 入門

- [快速開始](getting-started.md)：安裝 KT 與 kt-biome，跑起第一隻生物。
- [模型與金鑰](models-and-keys.md)：連接供應商、存放金鑰或登入、選擇模型。
- [改東西前先詢問](asking-before-changes.md)：生物在執行指令或改檔案之前要不要先問你。
- [應用程式的設定](settings.md)：主題、語言、通知、日誌、資料夾，以及哪些東西對外開放。
- [備份與搬家](back-up-and-move.md)：複製 KT、換新電腦，以及換了位置的資料夾。
- [費用](cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [終端機指令](terminal-commands.md)：一行指令安裝、`kt-ui` 與它的啟動畫面、關掉終端機後仍繼續的工作階段。
- [終端機介面](ktui.md)：ktui 的頁面、按鍵與指令。

## 撰寫

- [設定檔](configuration.md)：生物設定檔的結構、繼承、提示詞怎麼串接、日常會用到的欄位。
- [撰寫生物](creatures.md)：寫提示詞、挑選工具與子代理、選擇模型，以及發布給別人用。
- [生態瓶](terrariums.md)：讓好幾隻生物一起工作：頻道、輸出接線、特權節點、執行中增減成員、觀察。
- [組合代數](composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 和 async 函式串起來。
- [從 Python 使用](programmatic-usage.md)：在自己的程式裡使用 `Terrarium`、`Creature`、`Studio` 與底層的 `Agent`。
- [從 Python 使用驅力](programmatic-drive.md)：建立與管理驅力、提議完成、它們怎麼存下來，以及恢復之後會怎樣。
- [Studio](studio.md)：管理套件、模型與金鑰、工作階段、存檔與編輯器的那一層。
- [驅力與 /goal](goal.md)：生物會跨越許多輪持續進行、直到達成目標的事。
- [驅力與身分](drive-identity-recovery.md)：停止工作階段時驅力留下什麼，以及逾時後怎麼再停止一次。
- [Gems](gems.md)：照看你整個 KT、會自己醒來的生物。

## 存續

- [工作階段與恢復](sessions.md)：`.kohakutr` 檔案裡有什麼、怎麼恢復生物、怎麼回看對話。
- [歷史搜尋](history-search.md)：用關鍵字或語意搜尋以前的工作階段，以及 embedding 供應商。

## 擴充

- [外掛](plugins.md)：有哪些 hook、怎麼在提示詞裡加內容、什麼時候該用外掛。
- [子代理](sub-agents.md)：內建的與寫在設定檔裡的子代理、它們的額度與自動壓縮。
- [外部生物](external-creatures.md)：把 KT 外面的 agent 程式當成生物執行：介面、KT 提供給它的服務、與後端的連接。
- [共生者](symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進入工作階段，或讓它管理整個 KT。
- [自訂模組](custom-modules.md)：寫自己的輸入、觸發器、工具、輸出與子代理，並接到生物上。
- [MCP](mcp.md)：連接 Model Context Protocol 伺服器，讓生物使用它們的工具。
- [MCP 伺服器](mcp-server.md)：向外部 MCP 用戶端提供 KT 工具與本機任務委派。
- [瀏覽器](browser.md)：`browser` 外掛：真正的 Chromium、六個工具，以及能連到哪些網站。
- [電腦操作](computer-use.md)：讓生物操作畫面：它自己的螢幕（在 Docker、WSL 裡，或 Linux 上你的螢幕旁邊）、背景中的 Windows 程式，或 Android 手機。

## 發佈與部署

- [畫布](canvas.md)：查看、比較與保存生物做出來的網頁、文件、程式碼與圖片。
- [提案](proposals.md)：回答生物的問題，看它交出來的東西，指出要改的地方。
- [貼圖](stickers.md)：傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
- [聊天小工具](chat-widgets.md)：回答裡的介面、生物怎麼使用 `canvas`，以及套件自己的小工具。
- [UI 擴充](ui-extensions.md)：在網頁介面加入自己的分頁、面板與渲染器。
- [套件](packages.md)：用 `kt install` 安裝、`kohaku.yaml` 怎麼寫、`@pkg/` 參照、發布自己的套件。
- [用伺服器提供 KT](serving.md)：`kt serve` 提供 HTTP API、WebSocket 與網頁介面，`kt app` 開啟桌面版。
- [在外面使用](use-from-outside.md)：用手機使用你的 KT，以 QR code 配對。
- [登入與權杖](authentication.md)：主機權杖、管理員權杖與使用者帳號。
- [Laboratory](laboratory.md)：一個 KT 用好幾台機器：`kt serve start --mode lab-host` 與 `kt lab-client`、每台機器的憑證、分散在多台機器的生態瓶與恢復。
- [Docker 部署](deployment-docker.md)：三種 compose 設定（全部在一起、host 加 worker、分散式），都用 GHCR 上的官方映像。
- [systemd 部署](deployment-systemd.md)：用 `kt service install` 裝成權限收緊的 systemd 服務。
- [反向代理部署](deployment-reverse-proxy.md)：由 nginx 或 Cloudflare Tunnel 處理 TLS 的設定。
- [桌面應用程式](desktop-app.md)：安裝好的應用程式與 `kt app`、第一次開啟時系統的警告、終端機指令，以及本機服務怎麼受到保護。
- [VS Code](vscode.md)：在程式碼旁邊和生物一起工作，從編輯器安裝與啟動。
- [套件管理工具](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安裝與更新。
- [應用程式更新](app-update.md)：桌面應用程式與一行安裝怎麼更新自己。
- [前端版面](frontend-layout.md)：網頁介面裡一個工作階段的各個頁面。
- [同時看兩個對話](multi-chat.md)：在第一個對話旁邊打開第二個。
- [拆分分頁](split-tabs.md)：把好幾個分頁並排。
- [網頁聊天的斜線指令](web-chat-slash-commands.md)
- [CLI 與 UI 對照](cli-and-ui-equivalents.md)：每個 `kt` 指令在網頁介面的位置。
- [Rich CLI](cli-multi-creature.md)：較早的行內前端。
- [範例](examples.md)：附帶的生物、生態瓶與程式碼範例，先看哪個、為什麼。

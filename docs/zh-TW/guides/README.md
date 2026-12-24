---
title: 使用指南
summary: 任務導向的 how-to 文件：撰寫生物、把它們組合起來、部署 agent。
tags:
  - guides
  - overview
---

# 使用指南

指南是任務導向的 how-to。每一份指南回答一個具體問題：「我該怎麼設定繼承？」、「我該怎麼把記憶加到生物身上？」、「這隻生物怎麼上線？」。

和教學不同，指南不會從零開始；它假設你已經有一個可以動的 agent，現在要加功能或調整行為。
和參考也不同，指南的目的是「教你怎麼做出好的選擇」，而不是窮舉所有欄位。

## 入門

- [快速開始](getting-started.md)：安裝框架、安裝 kt-biome、跑起一個 agent。
- [模型與金鑰](models-and-keys.md)：連接供應商、存放金鑰或登入、選擇模型。
- [改東西前先詢問](asking-before-changes.md)：生物在執行指令或改檔案之前要不要先問你。
- [應用程式的設定](settings.md)：主題、語言、通知、記錄檔、資料夾，以及哪些東西對外開放。
- [備份與搬家](back-up-and-move.md)：複製 KT、換新電腦，以及換了位置的資料夾。
- [費用](cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [終端機指令](terminal-commands.md)：一行指令安裝、`kt-ui` 與它的啟動畫面、關掉終端機後仍繼續的工作階段。
- [終端機介面](ktui.md)：ktui 的頁面、按鍵與指令。

## 撰寫

- [設定檔](configuration.md)：生物設定的結構、繼承、prompt 鏈、日常會用到的欄位。
- [撰寫生物](creatures.md)：提示詞設計、工具與子代理挑選、LLM 設定檔、發佈生物供他人重用。
- [生態瓶](terrariums.md)：橫向多代理，頻道、輸出接線、特權節點、熱插拔、觀察。
- [組合代數](composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 與 async callable 串起來。
- [程式化使用](programmatic-usage.md)：在你自己的 Python 程式碼裡驅動 `Terrarium`、`Creature`、`Studio` 與底層 `Agent`。
- [Programmatic Drive](programmatic-drive.md)：目標與其他長期工作背後的執行期，從 Python 使用：建立/管理 Drive、提議完成、sidecar 持久化、resume。
- [Studio](studio.md)：目錄、身分、工作階段、儲存與編輯器的管理層。
- [Goal](goal.md)：`/goal`：生物會跨越許多輪持續進行、直到達成的事。
- [Drive 身分恢復](drive-identity-recovery.md)：停止工作階段時 Drive 保留什麼，以及逾時後怎麼再停止一次。
- [Gems](gems.md)：照看你整個 KT、會自己醒來的生物。

## 存續

- [工作階段與恢復](sessions.md)：`.kohakutr` 檔案怎麼運作、如何恢復生物、怎麼重播對話歷史。
- [歷史搜尋](history-search.md)：工作階段上的 FTS5 + vector 搜尋、embedding 供應商、檢索模式。

## 擴充

- [外掛](plugins.md)：lifecycle hook 與 prompt 貢獻的用法、組合、時機。
- [子代理](sub-agents.md)：內建與內聯專家、執行期預算外掛和自動壓縮。
- [外部生物](external-creatures.md)：把外部 agent harness 當作生物執行；介面、host 服務、後端綁定。
- [共生者](symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進入工作階段，或讓它管理整個 KT。
- [自訂模組](custom-modules.md)：自訂輸入、觸發器、工具、輸出、子代理的寫法與註冊。
- [MCP](mcp.md)：連接 Model Context Protocol 伺服器，把它們的工具暴露給生物。
- [MCP 伺服器](mcp-server.md)：向外部 MCP 用戶端提供 KT 工具與本機任務委派。
- [瀏覽器](browser.md)：`browser` 外掛：真正的 Chromium、六個工具、網路政策、sandbox 與 permgate。
- [電腦操作](computer-use.md)：讓生物操作畫面：Docker、WSL 裡或 Linux 上你的螢幕旁邊的自己的螢幕、背景中的 Windows 程式，或 Android 手機。

## 發佈與部署

- [畫布](canvas.md)：查看、比較與保存生物做出來的網頁、文件、程式碼與圖片。
- [提案](proposals.md)：回答生物的問題，看它交出來的東西，指出要改的地方。
- [貼圖](stickers.md)：傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
- [聊天小工具](chat-widgets.md)：行內 UI、生物怎麼使用 `canvas`，以及套件的小工具渲染器。
- [UI 擴充](ui-extensions.md)：在網頁介面加入自己的分頁、面板與渲染器。
- [套件](packages.md)：透過 `kt install` 安裝、`kohaku.yaml` manifest、`@pkg/` 參照、發佈自己的套件。
- [Serving](serving.md)：`kt serve` 提供的 HTTP API + WebSocket + 網頁 dashboard、`kt app` 提供桌面版。
- [在外面使用](use-from-outside.md)：用手機使用你的 KT，以 QR code 配對。
- [認證](authentication.md)：主機權杖、管理權杖與使用者帳戶。
- [Laboratory](laboratory.md)：多節點部署：`kt serve start --mode lab-host` + `kt lab-client`、每個 worker 的憑證、多節點生態瓶、cluster resume。
- [Docker 部署](deployment-docker.md)：三種 compose 模式（AIO、host + worker、分散式），均使用 GHCR 官方映像。
- [systemd 部署](deployment-systemd.md)：透過 `kt service install` 安裝為強化後的 systemd 服務。
- [反向代理部署](deployment-reverse-proxy.md)：TLS 終止的 nginx 與 Cloudflare Tunnel 設定。
- [桌面應用程式](desktop-app.md)：已安裝的應用程式與 `kt app`、終端機指令、本機服務如何受保護、首次執行的放行。
- [VS Code](vscode.md)：在程式碼旁邊和生物一起工作，從編輯器安裝與啟動。
- [套件管理工具](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安裝與更新。
- [應用更新](app-update.md)：桌面應用程式與一行安裝怎麼更新自己。
- [前端版面](frontend-layout.md)：網頁介面裡一個工作階段的各個頁面。
- [同時看兩個對話](multi-chat.md)：在第一個對話旁邊打開第二個。
- [拆分標籤頁](split-tabs.md)：並排多個分頁。
- [網頁聊天的 slash 指令](web-chat-slash-commands.md)
- [CLI 與 UI 對照](cli-and-ui-equivalents.md)：每個 `kt` 指令在網頁介面的位置。
- [Rich CLI](cli-multi-creature.md)：較早的行內前端。
- [範例](examples.md)：內附範例生物、生態瓶、程式碼的導覽：先看哪個、為什麼。

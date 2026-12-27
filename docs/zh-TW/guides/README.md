---
title: 使用指南
summary: 怎麼做某件事：做生物、讓它們一起工作、給別人用、架到伺服器上。
tags:
  - guides
  - overview
---

# 使用指南

每一份指南回答一個問題，例如「怎麼拿現成的生物改？」「怎麼找回以前講過的話？」「怎麼用手機用？」。

還沒用過的話，先看[教學](../tutorials/README.md)。要查每個欄位，看[參考](../reference/README.md)；指南只講怎麼選、怎麼做。

<a id="入門"></a>

## 第一步

- [快速開始](getting-started.md)：安裝 KT 和 kt-biome，跑起第一隻生物。
- [模型與金鑰](models-and-keys.md)：接上供應商、存金鑰或登入、選模型。
- [改東西前先問你](asking-before-changes.md)：生物跑指令或改檔案前要不要先問你。
- [在伺服器或容器裡工作](work-elsewhere.md)：生物留在這裡，指令和檔案在另一台電腦：用 SSH、在容器裡，或在自己連到 KT 的機器上。
- [應用程式的設定](settings.md)：主題、語言、通知、log、資料夾，以及有哪些東西對外開放。
- [備份與搬家](back-up-and-move.md)：複製 KT、換新電腦，以及搬了位置的資料夾。
- [費用](cost.md)：一段對話花了多少，怎麼少花一點。
- [終端機指令](terminal-commands.md)：一行指令安裝、`kt` 和它的啟動畫面、關掉終端機後還在跑的對話。
- [在腳本裡使用 KT](scripts.md)：從 shell 腳本、CI、cron 或 PowerShell 交給生物一件事，拿回答和 exit code。
- [終端機介面](ktui.md)：ktui 的頁面、按鍵和指令。

<a id="撰寫"></a>

## 做生物，讓它們工作

- [設定檔](configuration.md)：按你想做的事，講生物的設定檔怎麼寫。
- [養一隻生物](raising-creatures.md)：在 Studio 說你要它做什麼、試用、講哪裡不對，然後讓它上工。
- [做一隻生物](creatures.md)：寫提示詞、選工具、sub-agent 和模型，再分享給別人。
- [生態瓶](terrariums.md)：讓好幾隻生物一起工作：頻道、output wiring，以及在執行中增減成員。
- [一隻生物分化成兩隻](become-two.md)：第二隻知道第一隻知道的一切，有自己的一份專案副本。
- [組合代數](composition.md)：用 `>>`、`&`、`|`、`*` 把 agent 和函式串起來。
- [從 Python 使用](programmatic-usage.md)：在自己的程式裡跑生物。
- [從 Python 使用 Drive](programmatic-drive.md)：建立和管理 Drive，以及恢復後會怎樣。
- [Studio](studio.md)：在程式裡管理套件、模型、金鑰和對話。
- [Drive 與 /goal](goal.md)：交給生物一件要做很多輪、做到達成目標為止的事。
- [把 Drive 還給它的生物](drive-identity-recovery.md)：停掉對話時 Drive 留下什麼，逾時後怎麼再停一次。
- [Gems](gems.md)：照看整個 KT、會自己醒來的生物。

<a id="存續"></a>

## 保存與找回

- [工作紀錄與恢復](sessions.md)：`.kohakutr` 檔案裡有什麼、怎麼接著做、怎麼回頭看對話。
- [歷史搜尋](history-search.md)：用關鍵字或意思搜以前的對話。

<a id="擴充"></a>

## 加新能力

- [外掛](plugins.md)：不用改工具，就能在呼叫前後加自己的規則，或在提示詞裡加內容。
- [sub-agent](sub-agents.md)：內建的和自己寫的 sub-agent、它們的額度和壓縮。
- [連接 Claude Code、Codex、agy 等](connect-agents.md)：讓 KT 把它們啟動進團隊、讓它進某段對話，或讓它管理 KT；什麼時候用哪一種。
- [外部生物](external-creatures.md)：把別的 agent 程式當成 KT 的生物。
- [共生者](symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進某段對話，或讓它管理整個 KT。
- [自訂模組](custom-modules.md)：自己寫工具、觸發器、輸入、輸出和 sub-agent。
- [MCP](mcp.md)：把 MCP 伺服器接給生物，用它們的工具。
- [MCP 伺服器](mcp-server.md)：讓別的程式使用 KT 的工具，或把工作交給 KT。
- [瀏覽器](browser.md)：讓生物用真的瀏覽器，以及它能連哪些網站。
- [電腦操作](computer-use.md)：讓生物操作畫面：它自己的螢幕（Docker、WSL 裡，或 Linux 上你的螢幕旁邊）、背景裡的 Windows 程式，或 Android 手機。

<a id="發佈與部署"></a>

## 介面、分享和部署

- [畫布](canvas.md)：看、比較、保存生物做出來的網頁、文件、程式碼和圖片。
- [提案](proposals.md)：回答生物的問題、看它交出來的東西、指出要改的地方。
- [貼圖](stickers.md)：傳貼圖、讓 Gems 用貼圖回你，以及自己做貼圖包。
- [語音](voice.md)：在輸入框用講的（也可以用自己電腦上的模型），回答也能唸出來。
- [聊天小工具](chat-widgets.md)：回答裡的圖表和按鈕、生物怎麼用 `canvas`，以及套件自己的小工具。
- [從 2.2 到 3.0](from-2-to-3.md)：為 2.2 寫的套件、生物或程式要改什麼。
- [UI 擴充](ui-extensions.md)：在網頁加自己的分頁和面板。
- [套件](packages.md)：安裝套件，以及發布自己的。
- [用伺服器提供 KT](serving.md)：用 `kt web`、`kt app` 或 `kt serve` 打開網頁和 API。
- [在外面使用](use-from-outside.md)：手機掃 QR code，就能用你的 KT。
- [登入與 token](authentication.md)：誰能用、誰能改設定：host token、管理員 token 和使用者帳號。
- [使用多台電腦](laboratory.md)：讓一個 KT 用好幾台電腦，不同電腦上的生物可以一起工作。
- [用 Docker 部署](deployment-docker.md)：三種現成的 compose 設定，用官方的 image。
- [用 systemd 部署](deployment-systemd.md)：用 `kt service install` 裝成系統服務。
- [反向代理與 TLS](deployment-reverse-proxy.md)：用 nginx 或 Cloudflare Tunnel 加 HTTPS。
- [桌面應用程式](desktop-app.md)：安裝版應用程式和 `kt app`、第一次打開時系統的警告、終端機指令，以及本機服務怎麼保護。
- [VS Code](vscode.md)：在程式碼旁邊跟生物一起工作，從編輯器安裝和啟動。
- [套件管理工具](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安裝和更新。
- [公司與學校網路](company-networks.md)：proxy、網路自己的憑證、mirror、家目錄在網路共用資料夾上。
- [下載不動時](downloads.md)：GitHub 或 PyPI 連不上或很慢時怎麼辦，以及怎麼選下載來源。
- [應用程式更新](app-update.md)：桌面應用程式和一行指令安裝怎麼更新自己。
- [前端版面](frontend-layout.md)：網頁上一段對話有哪些頁面。
- [同時看兩個對話](multi-chat.md)：在第一個對話旁邊打開第二個。
- [把檔案交給生物](giving-files.md)：圖片、文件和其他檔案，模型各會收到什麼。
- [把副本送給別人](give-a-copy.md)：把對話或珍珠送給同一台伺服器上的另一個帳號。
- [並排顯示分頁](split-tabs.md)：好幾個分頁並排。
- [網頁聊天的斜線指令](web-chat-slash-commands.md)
- [命令列與網頁對照](cli-and-ui-equivalents.md)：每個 `kt` 指令在網頁上的位置。
- [較早的命令列介面](cli-multi-creature.md)：`kt run --mode cli`。
- [範例](examples.md)：附帶的生物、生態瓶和程式範例，先看哪個、為什麼。

## 延伸閱讀

- [核心概念](../concepts/README.md)：為什麼是這樣設計。
- [參考](../reference/README.md)：要查確切寫法的時候。
- [開發](../dev/README.md)：想參與框架本身的開發。

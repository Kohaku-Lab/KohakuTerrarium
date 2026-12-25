---
title: 使用指南
summary: 怎麼完成某件事：做生物、讓它們一起工作、給別人用、放上伺服器。
tags:
  - guides
  - overview
---

# 使用指南

每一份指南回答一個問題，例如「怎麼從現成的生物改起？」、「怎麼找回以前說過的話？」、「怎麼從手機使用？」。

還沒有用過的話，先看[教學](../tutorials/README.md)。要查每一個欄位，看[參考](../reference/README.md)；指南只講怎麼選、怎麼做。

<a id="入門"></a>

## 第一步

- [快速開始](getting-started.md)：安裝 KT 與 kt-biome，跑起第一隻生物。
- [模型與金鑰](models-and-keys.md)：連接供應商、存放金鑰或登入、選擇模型。
- [改東西前先詢問](asking-before-changes.md)：生物在執行指令或改檔案之前要不要先問你。
- [應用程式的設定](settings.md)：主題、語言、通知、日誌、資料夾，以及哪些東西對外開放。
- [備份與搬家](back-up-and-move.md)：複製 KT、換新電腦，以及換了位置的資料夾。
- [費用](cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [終端機指令](terminal-commands.md)：一行指令安裝、`kt-ui` 與它的啟動畫面、關掉終端機後仍繼續的工作階段。
- [在腳本裡使用 KT](scripts.md)：從 shell 腳本、CI、cron 或 PowerShell 交給生物一件任務，取得回答與結束碼。
- [終端機介面](ktui.md)：ktui 的頁面、按鍵與指令。

<a id="撰寫"></a>

## 做生物，讓它們工作

- [設定檔](configuration.md)：依你想做的事，說明生物的設定檔怎麼寫。
- [養一隻生物](raising-creatures.md)：在 Studio 說出它要做什麼、試用、說哪裡不對，然後執行。
- [做一隻生物](creatures.md)：寫提示詞、選工具、子代理和模型，再分享給別人。
- [生態瓶](terrariums.md)：讓好幾隻生物一起工作：頻道、輸出接線，以及在執行中增加或減少成員。
- [一隻生物分化成兩隻](become-two.md)：第二隻知道第一隻知道的一切，並有專案自己的一份副本。
- [組合代數](composition.md)：用 `>>`、`&`、`|`、`*` 把 agent 和函式串起來。
- [從 Python 使用](programmatic-usage.md)：在自己的程式裡執行生物。
- [從 Python 使用驅力](programmatic-drive.md)：建立和管理驅力，以及恢復之後會怎樣。
- [Studio](studio.md)：在程式裡管理套件、模型、金鑰和工作階段。
- [驅力與 /goal](goal.md)：交給生物一件要做好幾輪、做到達成目標為止的事。
- [驅力與身分](drive-identity-recovery.md)：停止工作階段時驅力留下什麼，以及逾時後怎麼再停止一次。
- [Gems](gems.md)：照看你整個 KT、會自己醒來的生物。

<a id="存續"></a>

## 保存與找回

- [工作階段與恢復](sessions.md)：`.kohakutr` 檔案裡有什麼、怎麼恢復生物、怎麼回看對話。
- [歷史搜尋](history-search.md)：用關鍵字或意思搜尋以前的對話。

<a id="擴充"></a>

## 加上新的能力

- [外掛](plugins.md)：不改工具，就能在呼叫前後加上自己的規則，或在提示詞裡加內容。
- [子代理](sub-agents.md)：內建的和自己寫的子代理、它們的額度和壓縮。
- [連接 Claude Code、Codex、agy 等](connect-agents.md)：由 KT 在團隊裡啟動、讓它進一個工作階段，或讓它管理 KT；什麼時候用哪一種。
- [外部生物](external-creatures.md)：把別的 agent 程式當成 KT 的生物。
- [共生者](symbionts.md)：用 `kt-link` 邀請 Claude Code、Codex 或其他 KT 外面的 agent 進入工作階段，或讓它管理整個 KT。
- [自訂模組](custom-modules.md)：自己寫工具、觸發器、輸入、輸出和子代理。
- [MCP](mcp.md)：把 MCP 伺服器接到生物，使用它們的工具。
- [MCP 伺服器](mcp-server.md)：讓別的程式使用 KT 的工具，或把工作交給 KT。
- [瀏覽器](browser.md)：讓生物用真正的瀏覽器，以及它能連到哪些網站。
- [電腦操作](computer-use.md)：讓生物操作畫面：它自己的螢幕（在 Docker、WSL 裡，或 Linux 上你的螢幕旁邊）、背景中的 Windows 程式，或 Android 手機。

<a id="發佈與部署"></a>

## 介面、分享與部署

- [畫布](canvas.md)：查看、比較與保存生物做出來的網頁、文件、程式碼與圖片。
- [提案](proposals.md)：回答生物的問題，看它交出來的東西，指出要改的地方。
- [貼圖](stickers.md)：傳送貼圖、讓 Gems 用貼圖回答，以及製作自己的貼圖包。
- [聊天小工具](chat-widgets.md)：回答裡的圖表和按鈕、生物怎麼使用 `canvas`，以及套件自己的小工具。
- [從 2.2 到 3.0](from-2-to-3.md)：為 2.2 寫的套件、生物或程式要改什麼。
- [UI 擴充](ui-extensions.md)：在網頁介面加入自己的分頁和面板。
- [套件](packages.md)：安裝套件，以及發布自己的。
- [用伺服器提供 KT](serving.md)：用 `kt web`、`kt app` 或 `kt serve` 打開網頁介面和 API。
- [在外面使用](use-from-outside.md)：用手機掃 QR code，使用你的 KT。
- [登入與權杖](authentication.md)：誰能用、誰能改設定：主機權杖、管理員權杖和使用者帳號。
- [使用多台機器](laboratory.md)：讓一個 KT 用好幾台機器，生物可以在不同的機器上一起工作。
- [用 Docker 部署](deployment-docker.md)：三種現成的 compose 設定，用官方的映像。
- [用 systemd 部署](deployment-systemd.md)：用 `kt service install` 裝成系統服務。
- [反向代理與 TLS](deployment-reverse-proxy.md)：用 nginx 或 Cloudflare Tunnel 加上 HTTPS。
- [桌面應用程式](desktop-app.md)：安裝好的應用程式與 `kt app`、第一次開啟時系統的警告、終端機指令，以及本機服務怎麼受到保護。
- [VS Code](vscode.md)：在程式碼旁邊和生物一起工作，從編輯器安裝與啟動。
- [套件管理工具](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安裝與更新。
- [公司與學校網路](company-networks.md)：代理、網路自己的憑證、鏡像、家目錄在網路共用資料夾上。
- [應用程式更新](app-update.md)：桌面應用程式與一行安裝怎麼更新自己。
- [前端版面](frontend-layout.md)：網頁介面裡，一個工作階段有哪些頁面。
- [同時看兩個對話](multi-chat.md)：在第一個對話旁邊打開第二個。
- [把檔案交給生物](giving-files.md)：圖片、文件和其他檔案，模型各會收到什麼。
- [把副本送給別人](give-a-copy.md)：把工作階段或珍珠送給同一台伺服器上的另一個帳號。
- [並排顯示分頁](split-tabs.md)：把好幾個分頁並排。
- [網頁聊天的斜線指令](web-chat-slash-commands.md)
- [命令列與網頁對照](cli-and-ui-equivalents.md)：每個 `kt` 指令在網頁上的位置。
- [較早的命令列介面](cli-multi-creature.md)：`kt run --mode cli`。
- [範例](examples.md)：附帶的生物、生態瓶與程式碼範例，先看哪個、為什麼。

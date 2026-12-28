---
title: KohakuTerrarium 文件
summary: 按你想做的事，找到 KohakuTerrarium 的每一篇說明。
tags:
  - overview
  - docs
---

# KohakuTerrarium 文件

KohakuTerrarium 是讓 agent 做事的地方：一隻在你的資料夾裡工作、一個團隊在聊天室裡討論，或一隻在你不在時幫你顧著事情。
你可以從網頁、應用程式、終端機、編輯器和手機使用它們。

<img class="when-light" src="pictures/chat-window-light.webp#gh-light-mode-only" alt="KT 的一段對話：左邊是清單，中間是聊天" width="800">
<img class="when-dark" src="pictures/chat-window-dark.webp#gh-dark-mode-only" alt="KT 的一段對話：左邊是清單，中間是聊天" width="800">

**[KT 裡有什麼](whats-in-kt.md)**把所有功能列在一頁，並標出 3.0 新增的部分。

## 你想做什麼？

| 你想要 | 從這裡開始 |
|---|---|
| 裝起來，先看到成果 | [快速開始](guides/getting-started.md) |
| 認識網頁和應用程式 | [認識介面](guides/interface.md) · [和生物對話](guides/conversation.md) · [等你決定的事](guides/proposals.md) |
| 讓幾隻生物一起做事 | [生態瓶](guides/terrariums.md) · [關係圖](guides/graph.md) · [頻道聊天室](guides/channel-rooms.md) |
| 把 Claude Code、Codex 或 agy 帶進來 | [連接 agent](guides/connect-agents.md) |
| 你不在時有人幫你顧著 | [Gems](guides/gems.md) · [目標，以及自己會繼續做的工作](guides/goal.md) |
| 做一隻自己的生物 | [Studio](guides/raising-creatures.md) · [第一隻生物（自己寫）](tutorials/first-creature.md) |
| 用手機用它，或放到伺服器上 | [在外面使用](guides/use-from-outside.md) · [用伺服器提供 KT](guides/serving.md) |
| 在終端機裡工作 | [終端機介面](guides/ktui.md) · [所有指令](reference/cli.md) |
| 在 Python 程式裡使用 | [從 Python 使用](guides/programmatic-usage.md) · [Python API](reference/python.md) |
| 開發 KT 本身 | [開發](dev/README.md) · [框架內部](dev/internals.md) · [測試](dev/testing.md) |

## 幾個詞

| 詞 | 是什麼 |
|---|---|
| **生物** | 一隻 agent：帶著指示的模型、工具、sub-agent，以及什麼會叫醒它 |
| **生態瓶** | 生物住的地方。連在一起的是一個團隊，畫成關係圖 |
| **頻道** | 一個聊天室，送出的訊息每個聽的成員都讀得到 |
| **對話** | 一隻生物或一個團隊說過、做過、花掉的，存在一個檔案裡 |
| **珍珠** | 生物做出來的網頁、文件、圖片或影片 |
| **Gems** | 照看你的 KT、自己醒來的生物 |
| **Studio** | 做生物的地方 |

更多詞見[詞彙表](concepts/glossary.md)。

## 使用指南

一份講一件事。每份各有一行說明：[使用指南](guides/README.md)。

- **第一步**：[快速開始](guides/getting-started.md) · [安裝和設定的各種方法](guides/setting-up.md) · [KT 在哪裡跑](guides/where-it-runs.md) · [模型與金鑰](guides/models-and-keys.md) · [改東西前先問你](guides/asking-before-changes.md) · [從 2.2 到 3.0](guides/from-2-to-3.md)
- **網頁和應用程式**：[認識介面](guides/interface.md) · [和生物對話](guides/conversation.md) · [把檔案交給生物](guides/giving-files.md) · [語音](guides/voice.md) · [貼圖](guides/stickers.md) · [頻道聊天室](guides/channel-rooms.md) · [關係圖](guides/graph.md) · [工作區](guides/workspace.md) · [網頁裡的終端機](guides/terminal-in-the-page.md) · [等你決定的事](guides/proposals.md) · [畫布和珍珠](guides/canvas.md) · [Studio：養一隻生物](guides/raising-creatures.md) · [檢視器與歷史](guides/inspector.md) · [手機和平板](guides/phone-and-tablet.md) · [設定](guides/settings.md) · [按鍵與螢幕報讀](guides/keyboard.md)
- **自己做下去的工作**：[Gems](guides/gems.md) · [目標，以及自己會繼續做的工作](guides/goal.md) · [電腦操作](guides/computer-use.md) · [瀏覽器](guides/browser.md) · [在伺服器或容器裡工作](guides/work-elsewhere.md)
- **團隊**：[生態瓶](guides/terrariums.md) · [一隻生物分化成兩隻](guides/become-two.md) · [連接 Claude Code、Codex、agy 等](guides/connect-agents.md) · [共生者](guides/symbionts.md) · [外部生物](guides/external-creatures.md)
- **對話、費用和維護**：[對話紀錄](guides/sessions.md) · [歷史搜尋](guides/history-search.md) · [費用](guides/cost.md) · [把副本送給別人](guides/give-a-copy.md) · [備份與搬家](guides/back-up-and-move.md) · [應用程式更新](guides/app-update.md)
- **終端機、應用程式和編輯器**：[終端機介面](guides/ktui.md) · [終端機指令](guides/terminal-commands.md) · [在腳本裡使用 KT](guides/scripts.md) · [網頁、ktui 和 kt 做同一件事](guides/cli-and-ui-equivalents.md) · [較早的命令列介面](guides/cli-multi-creature.md) · [桌面應用程式](guides/desktop-app.md) · [VS Code](guides/vscode.md)
- **其他裝置和伺服器**：[在外面使用](guides/use-from-outside.md) · [使用多台電腦](guides/laboratory.md) · [用伺服器提供 KT](guides/serving.md) · [登入與 token](guides/authentication.md) · [用 Docker 部署](guides/deployment-docker.md) · [用 systemd 部署](guides/deployment-systemd.md) · [反向代理與 TLS](guides/deployment-reverse-proxy.md) · [套件管理工具](guides/package-managers.md) · [公司與學校網路](guides/company-networks.md) · [下載不動時](guides/downloads.md)
- **自己動手做**：[做一隻生物](guides/creatures.md) · [設定檔](guides/configuration.md) · [自訂模組](guides/custom-modules.md) · [外掛](guides/plugins.md) · [sub-agent](guides/sub-agents.md) · [MCP](guides/mcp.md) · [MCP 伺服器](guides/mcp-server.md) · [套件](guides/packages.md) · [聊天小工具](guides/chat-widgets.md) · [UI 擴充](guides/ui-extensions.md)
- **從 Python 使用**：[從 Python 使用](guides/programmatic-usage.md) · [用 Python 寫流程](guides/composition.md) · [在 Python 裡使用 Studio](guides/studio.md) · [給程式用的對話紀錄檔](guides/session-files.md) · [從 Python 使用 Drive](guides/programmatic-drive.md) · [把 Drive 還給它的生物](guides/drive-identity-recovery.md) · [範例](guides/examples.md)

## 教學

從零開始，一步步做出能用的東西。

- [從這裡開始](tutorials/start-here.md)
- **一隻生物**：[從零組一隻生物](tutorials/creature-from-scratch.md) · [第一隻生物](tutorials/first-creature.md) · [行為該放在哪裡](tutorials/thinking-in-modules.md) · [第一個觸發器](tutorials/first-trigger.md)
- **一個團隊**：[第一個生態瓶](tutorials/first-terrarium.md)
- **擴充它**：[第一個自訂工具](tutorials/first-custom-tool.md) · [第一個外掛](tutorials/first-plugin.md)
- **一個套件**：[在 Studio 做](tutorials/first-package-in-studio.md) · [自己寫](tutorials/first-package.md) · [分享出去](tutorials/sharing-a-package.md)
- **其他**：[第一次從 Python 使用](tutorials/first-python-embedding.md) · [幫你的主機上鎖](tutorials/locking-down-your-host.md)

## 核心概念

為什麼是這樣運作：[總覽](concepts/README.md) · [基礎](concepts/foundations/README.md) · [模組](concepts/modules/README.md) ·
[多隻生物](concepts/multi-agent/README.md) · [Python 原生](concepts/python-native/README.md) · [用法模式](concepts/patterns.md) ·
[適用範圍](concepts/boundaries.md) · [實作筆記](concepts/impl-notes/README.md)

## 參考

每個欄位、選項和函式簽名。

- [`kt` 指令](reference/cli.md)
- [設定檔](reference/configuration.md)
- [內建工具、sub-agent、輸入和輸出](reference/builtins.md)
- [內建外掛](reference/builtin-plugins.md)和[外掛 hook](reference/plugin-hooks.md)
- [Python API](reference/python.md)
- [HTTP API](reference/http.md)

## 原始碼在哪裡

每個資料夾裡各有自己的 `README.md`。

```
src/kohakuterrarium/

  一隻生物
  core/             agent 本身：事件、controller、輪次、對話、工具、工作、壓縮
  bootstrap/        依設定組出 agent 的各個部分
  modules/          擴充要實作的介面：輸入、輸出、工具、觸發器、sub-agent、指令、外掛、聊天軟體
  builtins/         內建工具、sub-agent、輸入、輸出、外掛、指令
  builtin_skills/   內建工具的說明，模型需要時才讀
  skills/           使用者、專案和套件的 skill
  llm/              模型服務：供應商、預設組合、價格、金鑰、重試
  parsing/          沒有原生工具呼叫的模型，從文字裡解析
  prompt/           系統提示詞，由段落組成
  commands/         使用文字格式的生物用的框架指令
  mcp/              生物使用的 MCP 伺服器

  畫面和地方
  browser/          生物的瀏覽器
  computer/         生物工作用的桌面：Linux、Windows、macOS、Android
  screen/           即時顯示給使用者看的桌面或瀏覽器
  hypha/            生物在這裡、工具在別處：SSH、容器、自己連過來的電腦

  好幾隻生物、好幾台電腦
  terrarium/        引擎：圖、頻道、交接線、配方、Drive
  laboratory/       主機和 worker 之間的連線
  machines/         連線兩端各自執行的東西
  session/          存下的對話：儲存、歷史、接著做、搜尋

  管理 KT
  studio/           目錄、身分、對話、編輯器、Gems、共生者、聊天軟體
  packages/         安裝、尋找和讀取套件；套件市集
  package_check/    套件、生物或配方能不能用
  looks/            哪個形象代表哪隻生物
  stickers/         貼圖包

  進來的方式
  api/              伺服器：HTTP、WebSocket、帳號、其他裝置
  cli/              終端機裡的指令 kt
  terminal/         終端機裡的介面
  serving/          網頁伺服器和桌面應用程式
  hosting/          這台電腦上的 KT：安裝、登入時啟動、tunnel
  launcher/         打包版應用程式的啟動、版本和更新
  mcp_server/       把 KT 當 MCP 伺服器
  external/         參與對話的 KT 外面的 agent
  link/             kt-link，那些 agent 用的指令
  compose/          給你自己程式用的 >>、&、|、*

  最底層
  utils/            log、檔案、process、路徑
  testing/          測試用的假模型、記錄器和建構工具
  app_icons/        應用程式圖示

src/kohakuterrarium-frontend/   網頁（Vue）
packaging/desktop/              桌面應用程式（Tauri）
extensions/vscode/              VS Code 擴充套件
examples/                       可以照抄的生物、團隊、外掛和程式
docs/                           這些文件
site/                           網站
```

現成的生物和團隊另外是一個套件：[`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)。

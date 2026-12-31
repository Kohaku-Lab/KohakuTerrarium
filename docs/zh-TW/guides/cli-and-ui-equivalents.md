---
title: 網頁、ktui 和 kt 做同一件事
summary: "每件想做的事，在網頁、終端機介面和指令裡各在哪裡。"
tags:
  - guides
  - cli
  - ktui
  - desktop
  - reference
---

# 網頁、ktui 和 kt 做同一件事

在其中一邊會做的事，在這裡查另外兩邊在哪。**網頁**指網頁和桌面應用程式，**ktui** 是 `kt` 打開的[終端機介面](ktui.md)，最後一欄是給終端機或腳本用的指令。空格表示那一邊沒有這個功能。在 ktui 裡，按 `ctrl+k` 打一個字就找得到所有指令和設定；只有網頁有的項目標著 `↗`，選了就打開網頁。

## 對話

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 開始一隻生物或一個團隊 | **新對話** | 啟動畫面；對話裡打 `/new` | `kt run <creature>`、`kt ui <creature>` |
| 接著做存下的對話 | **歷史** → **繼續** | 啟動畫面、`/resume` | `kt resume`、`kt resume --last` |
| 加入伺服器裡正在跑的對話 | 直接打開 | 啟動畫面 | `kt attach` |
| 改名、釘選、封存、刪除、復原刪掉的 | 對話的 `···` | 啟動畫面裡按 `→`、`/sessions`、`/rename`、`/deleted` | |
| 搜尋講過的話 | **歷史**的搜尋、`Ctrl+K`；單一對話用 **檢視** → **搜尋** | 啟動畫面、`/resume` | `kt history search <session> <words>` |
| 讓對話能照意思搜尋 | **歷史** → **檢視** → **搜尋** → **建立向量索引** | | `kt history index <session>` |
| 重建全文索引 | | | `kt history rebuild <session>` |
| 從較早的地方接著做 | 回答下面的分支按鈕 | `ctrl+↑` 移到那裡；`/fork` | |
| 存成檔案 | `···` → **匯出** | `/export` | |
| 把副本送給另一個帳號 | **把副本送給…** | `/give` | `kt admin users give` |
| 交一個任務做完就結束 | | | `kt run --task`、`kt resume <session> --task` |

## 對話裡面

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 換模型 | 輸入框旁的模型名稱 | `/model` | `--llm` |
| 回答問題或請求 | 聊天裡的卡片、**等你決定** | `F2`，下一個按 `alt+j` | |
| 停止 | **停止** | 按兩次 `esc` | `ctrl+c` |
| 讓生物改東西前先問，或直接做 | 模型旁邊 | 關係圖頁按 `b` | |
| 開關工具或外掛 | 對話的**設定** → **工具與外掛** | 設定頁（`alt+5`）、`/plugin`、`/module` | |
| 加生物和頻道、接起來 | **關係圖** | 關係圖頁（`alt+2`） | `--add`、`--channel` |
| 讓一隻生物分化成兩隻 | 它的選單 → **分化成兩隻…** | 關係圖頁按 `d`、`/bud` | |
| 看什麼在跑、停掉某一個 | 聊天的**狀態** | 工作頁（`alt+3`） | |
| 朝一個目標做 | `/goal`、**Drive** | `/goal`、工作頁 | `kt drive`（用在存下的對話） |
| 在伺服器或容器裡工作 | **在哪裡工作** | `/at` | `kt run --at <place>` |
| 看 log、事件、系統提示詞、工具呼叫 | **除錯** | 除錯頁（`alt+4`） | `kt serve logs` |
| 終端機、檔案、Git 改動、螢幕、畫布 | 聊天旁邊 | `!` 跑一個指令；`/pearls` 看做出來的東西 | |

## 生物、agent 和套件

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 養自己的生物或改它 | **Studio** | `/studio` | |
| 設定 Gems、跟它說話 | 側邊欄的 **Gems** | `/gems` | `kt gems` |
| 連接 Claude Code、Codex、agy 或其他 agent | agent 清單旁的 **+** → **連接 Claude Code、Codex、agy…** | `/invite`、關係圖頁按 `i` | `kt link add`、`kt link invite`、`kt link list`、`kt link remove` |
| 找套件、安裝 | **資源庫** → **瀏覽**、**從來源安裝** | `/setup` 安裝推薦的 | `kt marketplace search`、`kt install` |
| 看裝了什麼 | **資源庫** → **已安裝** | 設定 → **套件** | `kt list`、`kt info` |
| 更新、解除安裝 | **資源庫** → **已安裝** | | `kt update`、`kt uninstall` |
| 改套件的檔案 | **資源庫** → **已安裝** → **編輯檔案** | | `kt edit` |
| 看套件帶來的工具、外掛和模型 | **資源庫** → **模組** | `ctrl+k` | `kt extension list`、`kt extension info` |
| 選市集來源 | **資源庫** → **市集來源** | | `kt marketplace list`、`add`、`remove`、`reset`、`refresh` |
| 開一個新套件、檢查套件 | **Studio** 把你做的東西打包成套件 | | `kt extension new`、`kt validate` |

## 模型、金鑰和設定

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 接上第一個模型 | 第一次打開的頁面，或「設定」→ **供應商** | `/setup` | `kt setup` |
| 用訂閱登入 | 「設定」→ **供應商** | `/login <provider>` | `kt login <provider>` |
| 新增、修改、刪除供應商或金鑰 | 「設定」→ **供應商** | `ctrl+k` → **供應商** | `kt config provider`、`kt config key` |
| 新增模型、選預設模型 | 「設定」→ **模型** | `ctrl+k` → **預設模型** | `kt model list`、`kt model default <name>`、`kt config llm` |
| 壓縮和畫圖用的模型 | 「設定」→ **模型** | `ctrl+k` → **壓縮用的模型**、**畫圖用的預設模型** | `kt config compaction`、`kt config pictures` |
| 把你講的話寫成文字的模型 | 「設定」→ **模型**、**語音** | | `kt config voice` |
| 模型服務沒回應時，KT 要再問多久 | 「設定」→ **供應商** | `ctrl+k` → **等待並重試** | `kt config provider outage` |
| MCP 伺服器 | 「設定」→ **MCP 伺服器** | `ctrl+k` → **MCP 伺服器** | `kt config mcp`、`kt mcp list`、`kt mcp logout` |
| 整個 KT 改東西前先問 | 「設定」→ **行為** | `ctrl+k` → **改東西前先問我** | `kt setup --approvals ask` 或 `free` |
| 一隻生物能開幾隻幫手 | 「設定」→ **行為** | `ctrl+k` → **開出來的幫手** | `kt config spawn` |
| 頻道訊息什麼時候讀 | 「設定」→ **行為** | `ctrl+k` → **頻道訊息**；關係圖頁按 `e` | `kt config attention` |
| 有哪幾種 Drive | 「設定」→ **行為** → **進階** → **Drive** | | `kt config drive` |
| 讓生物跑在自己的 process 裡 | 「設定」→ **行為** → **進階** → **生物在哪裡執行** | `ctrl+k` → **生物獨立在自己的 process 裡跑** | `kt config node` |
| log 檔、下載來源 | 「設定」→ **檔案**、**版本與更新** | `ctrl+k` → **log 檔**、**下載來源** | `kt config logs`、`kt config downloads` |
| 主題、語言 | 「設定」→ **外觀** | `/theme`；`ctrl+k` → **外觀** | |
| 看和改設定檔 | 「設定」→ **檔案** | | `kt config show`、`path`、`edit` |
| 資料夾搬走後告訴 KT 新位置 | | | `kt config moved` |

## 費用、空間和健康檢查

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 這段對話花了多少 | 對話的**設定** → **費用** | 設定（`alt+5`）→ **費用** | |
| 所有對話花了多少、訂閱還剩多少 | **實驗室** → **開啟統計**；「設定」→ **供應商** | `/usage` | `kt usage` |
| 硬碟上放了什麼 | 「設定」→ **檔案** | `/space` | |
| 更新 KT、退回舊版 | 「設定」→ **版本與更新** | | `kt self-update`、`--rollback` |
| 檢查模型、網路和套件 | | | `kt doctor` |
| 看有什麼對外開放 | 「設定」→ **安全檢查** | | `kt doctor` |
| 移除 KT | 系統的應用程式清單 | | `kt self-uninstall` |

## 伺服器、裝置和人

| 要做的事 | 網頁 | ktui | `kt` |
|---|---|---|---|
| 啟動、停止、重啟伺服器 | 「設定」→ **版本與更新**可以重啟 | | `kt serve start`、`stop`、`restart`、`status` |
| 登入電腦時自動啟動 | 「設定」→ **啟動** | | `kt serve at-login on` |
| 打開網頁或應用程式 | | `ctrl+k`，標 `↗` 的項目 | `kt web`、`kt app`、`kt open` |
| 用手機使用 | 「設定」→ **手機與遠端** | | `kt serve tunnel` |
| 讓 ChatGPT 或別的 agent 在這裡工作 | 「設定」→ **手機與遠端** → **agent** | | `kt mcp-serve` |
| 讓別台電腦加入 | 「設定」→ **電腦** | `/machines` | `kt host`、`kt client`、`kt service` |
| 帳號和邀請 | **管理** → **帳號**、**邀請** | | `kt admin users`、`kt admin invitations` |
| 主機 token 和管理員 token | **管理** → **安全** | | `kt admin set-host-token`、`set-admin-token` |
| 把存下的對話搬給某個帳號 | | | `kt admin migrate` |
| 把 `kt` 放進 PATH | 「設定」→ **桌面應用程式** → **終端機指令** | | `kt shims` |

有些事只放在一個地方：腳本用不到網頁，所以 `--task` 只有指令；看螢幕和在畫布上畫東西需要網頁；移除 KT，或在 KT 停著時搬對話，都在終端機做。

## 延伸閱讀

- [終端機介面](ktui.md)：每一頁和每一個按鍵。
- [設定](settings.md)：「設定」頁的每一部分。
- [`kt`](../reference/cli.md)：每個指令和選項。

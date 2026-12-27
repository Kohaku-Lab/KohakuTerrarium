---
title: CLI 與 UI 對照表
summary: 每個 `kt` 子指令在網頁上的位置（或刻意只在命令列的原因）。
tags:
  - guides
  - cli
  - desktop
  - reference
---

# CLI 與 UI 對照表

KohakuTerrarium 的 `kt` 命令列和網頁介面是同一個引擎的兩種介面。本頁是**完整對照表**，讓你在兩邊切換時不用猜。

圖例：

- ✅：網頁上有，不用離開桌面應用程式。
- ⚠️：部分支援；網頁涵蓋常用的部分，少數情況還是要用命令列（見*備註*）。
- 🔧：只有命令列有（部署、維運用），網頁不提供。

## 身分和設定

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt config provider list/add/edit/delete/outage` | 設定 → **供應商** | ✅ |
| `kt config llm list/show/add/edit/delete` | 設定 → **模型** | ✅ |
| `kt config llm default <name>` | 設定 → 模型 → **預設模型** | ✅ |
| `kt model list/show/default` | 設定 → **模型**（`config llm *` 的別名） | ✅ |
| `kt config key list/set` | 設定 → 供應商 → 那家公司，或 **···** → **更換金鑰** | ✅ |
| `kt config key delete` | 設定 → 供應商 → 那個供應商的 **···** → **刪除 API 金鑰** | ✅ |
| `kt login codex` | 設定 → 供應商 → **ChatGPT** → **登入** | ✅ |
| `kt login <openai/anthropic/...>` | 設定 → 供應商 → 那家公司（這些供應商用 API 金鑰，沒有 OAuth） | ✅ |
| `kt config mcp list/add/delete` | 設定 → **MCP 伺服器** | ✅ |
| `kt config mcp edit` | 設定 → MCP 伺服器 → 那一列的**編輯** → 彈出視窗 | ✅ |
| `kt config spawn show/set` | 設定 → **行為** → 生物能開多少幫手 | ✅ |
| `kt config attention show/set` | 設定 → **行為** → 頻道裡的訊息 | ✅ |
| `kt config node show/set` | 設定 → **行為** → **進階** → 生物在哪裡執行 | ✅ |
| `kt config logs show/set` | 設定 → **檔案** → log 檔案 | ✅ |
| `kt config downloads show/set` | 設定 → **版本與更新** → 下載來源 | ✅ |
| `kt config compaction show/set` | 設定 → **模型** → 壓縮用的模型、閒置時壓縮 | ✅ |
| `kt config pictures show/list/set/add/delete` | 設定 → **模型** → 畫圖用的模型 | ✅ |
| `kt config voice show/list/set/add/words/download/delete` | 設定 → 語音、模型 | 只說在哪裡用 |
| `kt config moved` | **資源庫** → **已安裝**會標出資料夾不在了的連結套件 | 只有命令列 |
| `kt config show / path` | 設定 → **檔案** → 檔案表格 | ✅ |
| `kt config edit <name>` | 設定 → 檔案 → 那一列的**編輯** | ✅ |
| `kt setup` | 設定 → **供應商**；課程在設定 → **認識 KT** | ✅ |
| `kt config drive` | 設定 → 行為 → **進階** → **Drive** | ✅ |

## 對話（sessions）

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt resume`（清單） | **歷史** | ✅ |
| `kt resume <session>` | 歷史 → 那一列 → **繼續** | ✅ |
| `kt search <session> <query> --mode --agent -k` | 對話檢視 → **搜尋** 分頁 | ✅ |
| `kt embedding <session> --provider --model --dimensions` | 歷史 → 那一列的選單 → **建立向量索引**（或搜尋分頁裡的提示） | ✅ |
| `kt history search/index` | 和 `kt search`、`kt embedding` 相同 | ✅ |
| `kt history rebuild` | 沒有：對話要先在所有地方關掉 | 🔧 |
| `kt drive ...` | 開著的對話裡的 **Drive**；存下的在 歷史 → **檢視** → **Drive** | ✅ |
| `kt link add/invite/list/remove` | agent 清單旁的 **+** → **Claude Code、Codex、agy…**，見[連接 Claude Code、Codex、agy 等](connect-agents.md) | ✅ |
| `kt gems ...` | 側邊欄的 **Gems**，見 [Gems](gems.md) | ✅ |

## 套件

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt list` | **資源庫** → **已安裝** | ✅ |
| `kt info <agent_path>` | 資源庫 → 已安裝 → 該套件 | ✅ |
| `kt install <git/local/pypi>` | 資源庫 → **瀏覽**，網址或資料夾用 **從來源安裝** | ✅ |
| `kt uninstall <name>` | 資源庫 → 已安裝 → **解除安裝** | ✅ |
| `kt update [target] [--all]` | 資源庫 → 已安裝 → **更新**，或 **全部更新** | ✅ |
| `kt edit @pkg/...` | 資源庫 → 已安裝 → **編輯檔案**；連結安裝的套件用**在 Studio 開啟** | ✅ |
| `kt extension list` | 資源庫 → **模組** | ✅ |
| `kt extension info <name>` | 資源庫 → 模組 → 該模組 | ✅ |
| `kt mcp list --agent <path>` | 設定 → MCP 伺服器 → 那一列的**編輯** → 使用中的生物 | ✅ |
| `kt marketplace search/info/refresh` | 資源庫 → **瀏覽** | ✅ |
| `kt marketplace list/add/remove/reset` | 資源庫 → **市集來源** | ✅ |
| `kt mcp logout <name>` | 沒有 | 🔧 |

## 更新和自我更新

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt self-update` | 設定 → **版本與更新** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | 設定 → 版本與更新 → 發佈來源 | ✅ |
| `kt self-update --check-only / --dry-run` | 設定 → 版本與更新 → **檢查更新** | ⚠️（網頁沒有 dry-run；很少用到，只留在命令列） |
| `kt self-uninstall` | 沒有：它會結束顯示頁面的伺服器 | 🔧 |

## 關於和診斷

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt --version --verbose` | 設定 → **版本與更新** → 詳情 | ✅ |
| `kt serve logs --follow --lines` | 設定 → 版本與更新 → **看 log** | ✅ |
| `kt serve status` | 設定 → 版本與更新 → 詳情 | ✅ |
| `kt serve start/stop/restart` | 應用程式**本身就是** daemon，自動處理 | ✅ |
| `kt doctor` | 設定 → **安全檢查** 列出對外開放和不問就執行的事；模型和資料夾的檢查只有命令列有 | ⚠️ |
| `kt serve at-login` | 設定 → **啟動** | ✅ |
| `kt serve tunnel` | 設定 → **手機與遠端** | ✅ |
| `kt mcp-serve` | 設定 → 手機與遠端 → **agent** | ✅ |
| `kt shims` | 設定 → 桌面應用程式 → **終端機指令** | ✅ |

## 多台電腦（Lab）

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | 設定 → **電腦** → **讓別台電腦加入** | ✅ |
| `kt client` / `kt lab-client` | 設定 → 電腦 → **複製指令** | ⚠️（要貼到 worker 那台的終端機） |
| 中斷 worker | 設定 → 電腦 → 那一列的選單 → **中斷連線** | ✅ |
| 封鎖 worker | 設定 → 電腦 → 那一列的選單 → **封鎖** | ✅ |
| 重新連上已中斷連線的 worker | 設定 → 電腦 → 那一列 → **重新連線**；或在那台電腦執行 `kt service join` | ✅ |
| 解除封鎖 worker | 設定 → 電腦 → 被封鎖的那一列 → **解除封鎖** | ✅ |
| 換新的通行碼 | 設定 → 電腦 → 更多 → **換一個新的** | ✅ |

## 部署和作業系統服務

| `kt` 指令 | 網頁上在哪 | 狀態 |
|---|---|---|
| `kt admin users/invitations` | **管理** → **帳號**、**邀請** | ✅ |
| `kt admin set-host-token/set-admin-token` | 管理 → **安全** | ✅ |
| `kt admin migrate` | 沒有：期間 KT 不能執行 | 🔧 |
| `kt service install/uninstall/status/join/edit` | 設定 → **電腦**，worker 的開關 | 🔧 其餘是刻意的：裝 systemd unit 要在伺服器上用 root。維運用命令列或 Ansible / Docker。 |

## 延伸閱讀

- [前端版面](frontend-layout.md)：對話的各個頁面，以及能在聊天旁打開的內容。
- [應用程式更新](app-update.md)：完整更新流程的內部細節。
- [用伺服器提供 KT](serving.md)：daemon 怎麼串起來。
- [`kt --help`](../reference/cli.md)：命令列端的參考。

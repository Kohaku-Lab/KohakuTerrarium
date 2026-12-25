---
title: CLI 與 UI 對照表
summary: 每個 `kt` 子指令在前端的位置（或刻意保持 CLI-only 的原因）。
tags:
  - guides
  - cli
  - desktop
  - reference
---

# CLI 與 UI 對照表

KohakuTerrarium 的 `kt` CLI 和 網頁介面是同一個引擎的兩種介面。
本頁是**完整的對照參考**，讓你在兩者之間切換時無需猜測。

圖例：

- ✅：已在 UI 提供，無須離開桌面 app。
- ⚠️：部分支援；UI 涵蓋常用路徑，少數邊緣場景仍需 CLI（見 *備註*）。
- 🔧：只有命令列有（部署、維運用），網頁不提供。

## 身份 / 設定

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt config provider list/add/edit/delete/outage` | 設定 → **供應商** | ✅ |
| `kt config llm list/show/add/edit/delete` | 設定 → **模型** | ✅ |
| `kt config llm default <name>` | 設定 → 模型 → **預設模型** | ✅ |
| `kt model list/show/default` | 設定 → **模型**（`config llm *` 的別名） | ✅ |
| `kt config key list/set` | 設定 → 供應商 → 行內金鑰欄位 | ✅ |
| `kt config key delete` | 設定 → 供應商 → 金鑰旁的 **···** → **刪除 API 金鑰** | ✅ |
| `kt login codex` | 設定 → 供應商 → Codex 列 → **登入** | ✅ |
| `kt login <openai/anthropic/...>` | 設定 → 供應商 → 行內金鑰欄位（這些供應商使用 API 金鑰，沒有 OAuth） | ✅ |
| `kt config mcp list/add/delete` | 設定 → **MCP 伺服器** | ✅ |
| `kt config mcp edit` | 設定 → MCP 伺服器 → 列 **編輯** 按鈕 → 彈窗 | ✅ |
| `kt config spawn show/set` | 設定 → **行為** → 生物能生成多少生物 | ✅ |
| `kt config attention show/set` | 設定 → **行為** → 頻道裡的訊息 | ✅ |
| `kt config node show/set` | 設定 → **行為** → **進階** → 生物在哪裡執行 | ✅ |
| `kt config logs show/set` | 設定 → **檔案** → 日誌檔案 | ✅ |
| `kt config compaction show/set` | 設定 → **模型** → 壓縮用的模型、閒置時壓縮 | ✅ |
| `kt config pictures show/list/set/add/delete` | 設定 → **模型** → 圖片用的模型 | ✅ |
| `kt config moved` | **資源庫** → **已安裝**會標出資料夾不在了的連結套件 | 只有命令列 |
| `kt config show / path` | 設定 → **檔案** → 檔案表格 | ✅ |
| `kt config edit <name>` | 設定 → 檔案 → 列 **編輯** | ✅ |
| `kt setup` | 設定 → **供應商** → **連接模型**；課程在設定 → **認識 KT** | ✅ |
| `kt config drive` | 設定 → 行為 → **進階** → **驅力** | ✅ |

## 工作階段（Sessions）

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt resume`（清單） | **歷史** | ✅ |
| `kt resume <session>` | 歷史 → 列 → **繼續** | ✅ |
| `kt search <session> <query> --mode --agent -k` | 工作階段檢視 → **搜尋** 分頁 | ✅ |
| `kt embedding <session> --provider --model --dimensions` | 歷史 → 列的選單 → **建立向量索引**（或搜尋分頁裡的提示） | ✅ |
| `kt history search/index` | 和 `kt search`、`kt embedding` 相同 | ✅ |
| `kt history rebuild` | 沒有：工作階段必須在各處都關閉 | 🔧 |
| `kt drive ...` | 開著的工作階段的 **驅力**；已儲存的在 歷史 → **檢視** → **驅力** | ✅ |
| `kt link add/invite/list/remove` | agent 清單旁的 **+** → **Claude Code、Codex、agy…**，見[連接 Claude Code、Codex、agy 等](connect-agents.md) | ✅ |
| `kt gems ...` | 側邊欄的 **Gems**，見 [Gems](gems.md) | ✅ |

## 套件（Packages）

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt list` | **資源庫** → **已安裝** | ✅ |
| `kt info <agent_path>` | 資源庫 → 已安裝 → 該套件 | ✅ |
| `kt install <git/local/pypi>` | 資源庫 → **瀏覽**，網址或資料夾用 **從來源安裝** | ✅ |
| `kt uninstall <name>` | 資源庫 → 已安裝 → **解除安裝** | ✅ |
| `kt update [target] [--all]` | 資源庫 → 已安裝 → **更新**，或 **全部更新** | ✅ |
| `kt edit @pkg/...` | 資源庫 → 已安裝 → **編輯檔案**；連結安裝的套件用**在 Studio 開啟** | ✅ |
| `kt extension list` | 資源庫 → **模組** | ✅ |
| `kt extension info <name>` | 資源庫 → 模組 → 該模組 | ✅ |
| `kt mcp list --agent <path>` | 設定 → MCP 伺服器 → 列 **編輯** → 使用中的生物 | ✅ |
| `kt marketplace search/info/refresh` | 資源庫 → **瀏覽** | ✅ |
| `kt marketplace list/add/remove/reset` | 資源庫 → **市集來源** | ✅ |
| `kt mcp logout <name>` | 沒有 | 🔧 |

## 更新 / 自我更新

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt self-update` | 設定 → **版本與更新** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | 設定 → 版本與更新 → 發佈來源 | ✅ |
| `kt self-update --check-only / --dry-run` | 設定 → 版本與更新 → **檢查更新** | ⚠️（無 dry-run UI；罕見到保留 CLI-only） |
| `kt self-uninstall` | 沒有：它會結束顯示頁面的伺服器 | 🔧 |

## 關於 / 診斷

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt --version --verbose` | 設定 → **版本與更新** → 詳情 | ✅ |
| `kt serve logs --follow --lines` | 設定 → 版本與更新 → **查看日誌** | ✅ |
| `kt serve status` | 設定 → 版本與更新 → 詳情 | ✅ |
| `kt serve start/stop/restart` | app **本身就是** daemon；隱式執行 | ✅ |
| `kt doctor` | 設定 → **安全檢查** 列出對外開放和不問就執行的事；模型與資料夾的檢查只在 CLI | ⚠️ |
| `kt serve at-login` | 設定 → **啟動** | ✅ |
| `kt serve tunnel` | 設定 → **手機與遠端** | ✅ |
| `kt mcp-serve` | 設定 → 手機與遠端 → **agent** | ✅ |
| `kt shims` | 設定 → 桌面應用程式 → **終端機指令** | ✅ |

## Lab / 多節點

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | 設定 → **機器** → **讓別台機器加入** | ✅ |
| `kt client` / `kt lab-client` | 設定 → 機器 → **複製指令** | ⚠️（你需貼到 worker 主機的終端機） |
| 中斷 worker | 設定 → 機器 → 列的選單 → **中斷連線** | ✅ |
| 封鎖 worker | 設定 → 機器 → 列的選單 → **封鎖** | ✅ |
| 解除封鎖 worker | 設定 → 機器 → 被封鎖 worker 的列 → **解除封鎖** | ✅ |
| 換新的通行碼 | 設定 → 機器 → 更多 → **換一個新的** | ✅ |

## 部署 / OS 服務

| `kt` 指令 | UI 入口 | 狀態 |
|---|---|---|
| `kt admin users/invitations` | **管理** → **帳號**、**邀請** | ✅ |
| `kt admin set-host-token/set-admin-token` | 管理 → **安全性** | ✅ |
| `kt admin migrate` | 沒有：期間 KT 不能執行 | 🔧 |
| `kt service install/uninstall/status/edit` | 設定 → **機器**，worker 的開關 | 🔧 其餘刻意如此：systemd unit 安裝需在伺服器上以 root 執行。維運使用 CLI 或 Ansible / Docker。 |

## 另請參閱

- [前端版面](frontend-layout.md)：工作階段的各個頁面，以及可以在聊天旁邊打開的內容。
- [應用更新](app-update.md)：完整更新流程內部細節。
- [用伺服器提供 KT](serving.md)：daemon 的串接方式。
- [`kt --help`](../reference/cli.md)：終端機側參考。

---
title: 模型與金鑰
summary: 連接模型提供者、存放金鑰或登入、選擇預設模型，以及更換單一工作階段的模型。
tags:
  - guides
  - models
  - keys
---

# 模型與金鑰

生物需要模型，而多數模型需要金鑰或登入。這一頁說明怎麼連接提供者、選擇新生物使用的模型，以及更換現有生物的模型。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 連接第一個模型 | 設定 → **設定與導覽** | `/setup` | `kt setup` |
| 輸入金鑰 | 設定 → **提供者** | Settings（`alt+5`）→ **API keys** | `kt config key set <provider>` |
| 用訂閱登入 | 設定 → **提供者** | `/login <provider>` | `kt login codex` |
| 加入提供者，或自己的模型伺服器 | 設定 → **提供者** | Settings → **Providers** | `kt config provider add` |
| 刪除提供者；每個地方都會問要不要連它的 preset 一起刪 | 設定 → **提供者** | Settings → **Providers** | `kt config provider delete <name>` |
| 把模型存成 preset | 設定 → **自訂模型** | Settings → **Your models** | `kt config llm add` |
| 選擇預設模型 | 設定 → **自訂模型** → 那個 preset → **設為預設** | Settings → **Default model** | `kt model default <name>` |
| 更換執行中生物的模型 | 聊天裡的模型名稱 | `/model` | |
| 只這一次用別的模型啟動 | | | `kt-ui`、`kt run` 或 `kt resume` 加上 `--llm <name>` |
| 檢查能不能用 | | | `kt doctor`；`kt doctor --ping` 會送出一次真正的請求 |

啟用[帳戶](authentication.md)時，只有管理員看得到「提供者」與「自訂模型」。KT 有[多台機器](laboratory.md)時，「提供者」裡的 **管理位置** 決定你改的是哪一台的金鑰。

## 生物使用哪個模型

依序採用第一個有設定的：

1. 以 `--llm` 指定，或在工作階段裡選的模型；
2. 生物[設定](configuration.md#怎麼換-model)裡的 `controller.llm`（或 `controller.model`）；
3. 預設模型。

在工作階段裡選模型只改那一隻生物；工作階段裡的其他生物與新的工作階段都不變。

模型寫成 `provider/name`，例如 `codex/gpt-6-sol`。`kt model list` 列出全部；推理強度這類變體接在 `@` 後面：`anthropic/claude-opus-4.7@reasoning=xhigh`。

## 金鑰放在哪裡

| 內容 | 位置 |
|---|---|
| 金鑰 | `~/.kohakuterrarium/api_keys.yaml`，或[系統鑰匙圈](desktop-app.md#系統鑰匙圈中的-api-金鑰) |
| Codex 登入 | `~/.kohakuterrarium/codex-auth.json` |
| preset、提供者、預設模型 | `~/.kohakuterrarium/llm_profiles.yaml` |

你存下的金鑰優先於環境變數裡的（例如 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`）。`kt config key list` 顯示哪些提供者已有金鑰。

## 模型沒有回答時

- **沒有設定模型。** 選一個預設模型，或以 `--llm` 啟動。
- **提供者拒絕金鑰。** 重新輸入，再送一次訊息：已打開的工作階段會使用新的金鑰，並保留對話。
- **不確定哪裡有問題。** `kt doctor` 檢查金鑰與登入；`kt doctor --ping` 送出一次真正的請求，提供者會計費。

## 延伸閱讀

- [設定](configuration.md)：瀏覽提供者的模型、preset、透過 Codex 使用 GPT-6。
- [費用](cost.md)：一個工作階段花了多少，以及怎麼少花一點。
- [設定參考](../reference/configuration.md)：提供者與 preset 的每個欄位。

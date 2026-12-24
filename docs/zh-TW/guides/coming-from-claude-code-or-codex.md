---
title: 從 Claude Code 或 Codex 過來
summary: 你已經有的 CLAUDE.md、AGENTS.md、技能、指令、MCP 伺服器、agent、hook 和權限，在 KT 裡會怎樣。
tags:
  - guides
  - getting-started
---

# 從 Claude Code 或 Codex 過來

直接在原本的專案裡打開 KT。檔案留在原處，KT 不會改它們。

| 你有的 | 在 KT 裡 |
|---|---|
| `CLAUDE.md`、`CLAUDE.local.md`、`.claude/rules/`、`AGENTS.md`、`.cursorrules` | kt-biome 的生物會讀，`@` 匯入和子資料夾裡的檔案也會。 |
| `~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md` | 也會讀。 |
| `.claude/skills/`、`.agents/skills/` 的技能 | 直接能用，使用者的和專案的都行。 |
| `.claude/commands/` 的指令 | 照樣打 `/name`，子資料夾裡的是 `/folder:name`。 |
| `~/.codex/prompts/` 的自訂提示 | 照樣打 `/prompts:name`。 |
| `.mcp.json`、`~/.claude.json`、`.codex/config.toml` 的 MCP 伺服器 | 設定 → **MCP 伺服器** 會列出來，按**拿來用**。 |
| `.claude/agents/`、`.codex/agents/` 的 agent | 不會讀。把它寫成生物的[子代理](sub-agents.md)。 |
| Hook | 不會執行。在 KT 裡用[外掛](plugins.md)做。 |
| 允許和禁止的指令清單 | 不會讀。見[改東西前先詢問](asking-before-changes.md)。 |

## 規則

讀這些檔案的是 kt-biome 的外掛 `context_files`，`general` 和以它為底的生物都已經打開。自己做的生物，在 `plugins:` 加上它。

- 從家目錄的檔案到離工作資料夾最近的檔案，全部都算。內容不一樣時，以近的為準。同一個資料夾裡的 `CLAUDE.md` 和 `AGENTS.md` 都會讀。
- 它們寫在系統提示詞裡。你改了檔案，生物在下一次回答前就會知道，不用開新的工作階段。
- 從專案外面匯入的檔案，只會告訴生物有這個檔案，不會讀進來。
- 一個檔案最多 40,000 位元組，全部最多 80,000。哪裡被截掉、哪個沒放進來、在什麼地方，生物都會知道。
- 檔案裡有提示詞注入常用的句子（例如「ignore all previous instructions」）時，不會放進來，生物會告訴你。選項 `injection_action: annotate` 可以讓它進來。

## 技能與指令

打 `/` 就看得到。`$ARGUMENTS`、`$0`、有名稱的參數，以及 Codex 提示裡的 `$1` 都會填好。有兩點不一樣：

- `` !`command` `` 不會在送出訊息前執行，而是由生物先執行；你設定了先詢問的話，它會問你。
- `allowed-tools` 和 `model` 沒有作用。

## MCP 伺服器

KT 不會自己啟動這些檔案裡的任何東西。你拿來用的伺服器會複製到 KT 的設定裡；專案的伺服器只為在那個專案裡工作的生物啟動。之後打開的工作階段就能用。

`${GITHUB_TOKEN}` 這樣的變數取自 KT 執行時的環境，還沒設定的會列出來。在終端機裡用 `kt config mcp found`，在 ktui 裡是 `ctrl+k` → **MCP 伺服器**。詳見 [MCP](mcp.md)。

## 和 KT 一起用

Claude Code 和 Codex 也能加入 KT 的工作階段，見[共生者](symbionts.md)。

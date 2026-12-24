---
title: 第一隻生物
summary: 拿一隻現成的生物來執行，再換上自己的提示詞、加上工具，變成自己的。
tags:
  - tutorials
  - creature
  - getting-started
---

# 第一隻生物

**問題：** 你已經安裝好 KohakuTerrarium，現在想要一隻自己的生物。最快的做法是拿一隻現成的來改，這一頁就這樣做。

做完之後，你執行過一隻現成的生物、恢復過工作階段，也有了自己的一隻：放在你的資料夾、用你寫的系統提示詞、多了兩個工具。

**先決條件：** 終端機裡能執行 `kt`（發布的版本，或在 repo 裡 `uv pip install -e .`），電腦能連到模型的 API。用 `pip` 安裝時，`kt ui` 需要額外的 `ktui`：`pip install "kohakuterrarium[ktui]"`。

生物是一隻能獨立運作的 agent：控制器、輸入、輸出、工具，還可以有觸發器、子代理和外掛。這一頁走最短的路，每一樣都會碰到。

## 步驟 1：安裝預設套件

目標：把現成的生物（general、swe、researcher）裝到電腦上，之後用 `@kt-biome/...` 就能叫出它們。

```bash
kt install https://github.com/Kohaku-Lab/kt-biome.git
```

`kt install` 後面接 git URL 或本機路徑。裝好的套件在 `~/.kohakuterrarium/packages/kt-biome/`，任何設定檔都能用 `@kt-biome/...` 指到它。

確認一下：

```bash
kt list
```

清單裡會有 `kt-biome` 和它帶來的生物（`general`、`swe`、`researcher`）。

## 步驟 2：驗證 LLM

目標：選一個供應商，登入或存放金鑰。SWE 生物用的是預設模型，所以你需要能用那個模型的登入或金鑰。

有 ChatGPT 訂閱的話，直接登入：

```bash
kt login codex
```

用其他供應商（OpenAI、Anthropic、OpenRouter……）就存放金鑰：

```bash
kt config key set openai
```

也可以選好預設模型，之後就不用每次都寫 `--llm`：

```bash
kt model list
kt model default codex/gpt-6.2-sol
```

## 步驟 3：執行現成生物

目標：改任何東西之前，先看一隻完整的生物怎麼工作。

```bash
kt ui @kt-biome/creatures/swe
```

問它一件簡單的事：

```text
> 列出這個目錄中的 python 檔案
```

它會呼叫工具（`glob`、`read`），一邊想一邊把回答寫出來。輸入 `/exit`，或在它閒著時按兩次 Ctrl+C 離開。離開時 `kt` 會寫出恢復用的指令，像 `kt resume <session-name>`；工作階段自動存在 `~/.kohakuterrarium/sessions/*.kohakutr`。

## 步驟 4：恢復工作階段

目標：看看關掉之後能不能接著聊。

```bash
kt resume --last
```

這會打開最近一次的工作階段：同一段對話，記得的事、用過的工具和模型都還在。看過之後離開就好。

## 步驟 5：將生物 fork 到本機資料夾

目標：有一隻自己的生物，它以 SWE 為底，只寫你要改的部分。

```bash
mkdir -p creatures/my-swe/prompts
```

`creatures/my-swe/config.yaml`：

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md
```

`creatures/my-swe/prompts/system.md`：

```markdown
# My SWE

You are a careful repo-surgery agent.

House rules:
- read before editing, always
- keep diffs small and obvious
- when unsure, ask rather than guess
```

`base_config` 會帶來 SWE 的一切：模型設定、工具、子代理和系統提示詞。你的 `system.md` 接在繼承來的提示詞後面。沒有寫的，都跟 SWE 一樣。

## 步驟 6：加入工具

目標：在繼承來的工具之外再加幾個。SWE 沒有處理 Jupyter notebook 的工具，這裡把兩個都加上。

編輯 `creatures/my-swe/config.yaml`：

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md

tools:
  - { name: notebook_read, type: builtin }
  - { name: notebook_edit, type: builtin }
```

`tools:` 和 `subagents:` 這類清單會**加在**繼承來的清單後面，`name` 相同的只留一個；想從頭來過，才寫 `no_inherit:`。所以這裡只要寫這兩個工具，SWE 原本的都還在。

## 步驟 7：執行你的生物

```bash
kt ui creatures/my-swe
```

請它做一件需要新工具的事：

```text
> 建立 demo.ipynb，放一個印出 1 到 5 的平方的儲存格
```

它會照你寫的規則做事，並呼叫新工具 `notebook_edit`。生物要改東西之前，KT 會先問你：按 `F2`，用方向鍵選**允許一次**，再按 Enter。哪些事會問、怎麼關掉，見[改東西前先詢問](../guides/asking-before-changes.md)。做完離開就好，工作階段會自動儲存。

## 你學到了什麼

- 生物是**一個有設定檔的資料夾**，不只是一段提示詞。
- `kt install`、`kt login`、`kt ui`，三個指令就能用現成的生物。要在腳本裡用同一隻生物，寫 `kt run creatures/my-swe --task "..."`：做完一件任務就結束。
- `kt resume` 把整個工作階段從磁碟接回來。
- `base_config: "@pkg/creatures/<name>"` 繼承全部內容：單一的值會被你寫的取代，`tools:` 和 `subagents:` 則是加在後面。
- 每一層的 `system_prompt_file` 依序接在一起。

## 接下來讀什麼

- [行為該放在哪裡](thinking-in-modules.md)：讓一隻生物待在群組裡，每則訊息都讀，但不必每則都回。
- [從零組一隻生物](creature-from-scratch.md)：想知道每個部分各管什麼，從一個空檔案開始。
- [生物](../guides/creatures.md)：生物的設定檔能寫什麼，以及為什麼。
- [設定檔](../guides/configuration.md)：確切的欄位與繼承規則。
- [第一個自訂工具](first-custom-tool.md)：內建工具不夠用的時候。
- [什麼是 agent](../concepts/foundations/what-is-an-agent.md)：設定檔為什麼長這樣。

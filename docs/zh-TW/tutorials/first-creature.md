---
title: 第一隻生物
summary: 拿一隻現成的生物來執行，再換上自己的提示詞、加上工具，變成自己的。
tags:
  - tutorials
  - creature
  - getting-started
---

# 第一隻生物

**問題：** 你已經裝好 KohakuTerrarium，現在想要一隻自己的生物。最快的做法是拿一隻現成的來改，這一頁就這樣做。

**做完之後：** 你執行過一隻現成的生物、接著做過之前的對話，也有了自己的一隻：放在你的資料夾、用你寫的系統提示詞、多了兩個工具。

**需要先有：** 終端機裡能執行 `kt`（發布的版本，或在 repo 裡執行 `uv pip install -e .`），電腦連得到模型的 API。用 `pip` 安裝的話，`kt ui` 需要額外的 `ktui`：`pip install "kohakuterrarium[ktui]"`。

生物是一隻能自己運作的 agent：控制器、輸入、輸出、工具，還可以有觸發器、sub-agent 和外掛。這一頁走最短的路，把相關的部分都碰一遍。

## 步驟 1：安裝預設套件

目標：把現成的生物（general、swe、researcher）裝到電腦上，之後用 `@kt-biome/...` 就能叫出它們。

```bash
kt install https://github.com/Kohaku-Lab/kt-biome.git
```

`kt install` 後面接 git URL 或本機路徑。裝好的套件放在 `~/.kohakuterrarium/packages/kt-biome/`，任何設定檔都能用 `@kt-biome/...` 指到它。

確認一下：

```bash
kt list
```

清單裡會有 `kt-biome` 和它帶來的生物（`general`、`swe`、`researcher`）。

## 步驟 2：連接模型

目標：選一個供應商，登入或存放金鑰。SWE 生物用的是預設模型，所以你需要那個模型能用的登入或金鑰。

有 ChatGPT 訂閱的話，直接用 OAuth 登入：

```bash
kt login codex
```

用其他供應商（OpenAI、Anthropic、OpenRouter……）就存放金鑰：

```bash
kt config key set openai
```

也可以先選好預設模型，之後就不用每個指令都寫 `--llm`：

```bash
kt model list
kt model default codex/gpt-6.2-sol
```

## 步驟 3：執行現成的生物

目標：改任何東西之前，先看一隻完整的生物怎麼工作。

```bash
kt ui @kt-biome/creatures/swe
```

問它一件簡單的事：

```text
> 列出這個目錄中的 python 檔案
```

回答會一邊產生一邊顯示，中間它會呼叫工具（`glob`、`read`）。輸入 `/exit`，或在它閒著的時候按兩次 Ctrl+C 就能離開。離開時 `kt` 會印出接著做的指令，長得像 `kt resume <session-name>`。對話會自動存成紀錄檔，放在 `~/.kohakuterrarium/sessions/*.kohakutr`。

## 步驟 4：接著做剛才的對話

目標：確認對話有存下來，關掉之後接得回去。

```bash
kt resume --last
```

這會打開最近的那一段。你回到同一段對話，它記得的事、用過的工具和模型都還在。看過之後離開就好。

## 步驟 5：在本機資料夾做一隻自己的

目標：有一隻屬於你的生物，它以 SWE 為底，你只寫要改的部分。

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

`base_config` 會把 SWE 的一切帶進來：模型的預設值、工具、sub-agent 和原本的系統提示詞。你的 `system.md` 接在繼承來的提示詞後面（提示詞會沿著繼承的順序串起來）。其他你沒寫的，都照 SWE 的。

供應商自己提供的工具也一樣。繼承來的生物如果跑在有內建能力的後端上，那些工具可能會自動出現，不用寫在 `tools:` 裡。

## 步驟 6：加上工具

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

`tools:` 和 `subagents:` 這類清單會**加在**繼承來的清單後面，`name` 相同的只留一個；想不要繼承，才寫 `no_inherit:`。所以這裡只要寫這兩個工具，SWE 原本的都還在。

## 步驟 7：執行你的生物

```bash
kt ui creatures/my-swe
```

請它做一件需要新工具的事：

```text
> 建立 demo.ipynb，放一個印出 1 到 5 的平方的儲存格
```

它應該會照你在系統提示詞裡寫的規則做事，並呼叫新工具 `notebook_edit`。生物要改東西之前，KT 會先問你：按 `F2`，用方向鍵選**允許一次**，再按 Enter。哪些事會問、怎麼關掉，見[改東西前先問你](../guides/asking-before-changes.md)。做完正常離開就好，對話會自動存下來。

## 你學到了什麼

- 生物是**一個有設定檔的資料夾**，不只是一段提示詞。
- `kt install`、`kt login`、`kt ui`，三個指令就能用現成的生物。要在腳本裡用同一隻生物，寫 `kt run creatures/my-swe --task "..."`：做完一件任務就結束。
- `kt resume` 把整段對話從磁碟接回來。
- `base_config: "@pkg/creatures/<name>"` 繼承全部內容：單一的值會被你寫的取代，`tools:` 和 `subagents:` 則是加在後面。
- 每一層的 `system_prompt_file` 沿著繼承的順序接在一起。
- 有些工具是目前的供應商自動放進來的，所以看得到的工具不一定只有 YAML 裡寫的那些。

## 接下來讀什麼

- [行為該放在哪裡](thinking-in-modules.md)：讓一隻生物待在群組裡，每則訊息都讀，但不必每則都回。
- [從零組一隻生物](creature-from-scratch.md)：想知道每個部分各管什麼，從一個空檔案開始。
- [做一隻生物](../guides/creatures.md)：每一個設定欄位，以及它用在哪裡。
- [設定檔](../guides/configuration.md)：確切的格式和繼承規則。
- [第一個自訂工具](first-custom-tool.md)：內建工具不夠用的時候。
- [什麼是 agent](../concepts/foundations/what-is-an-agent.md)：設定檔為什麼長這樣。

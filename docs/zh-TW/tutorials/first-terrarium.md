---
title: 第一個生態瓶
summary: 用頻道和輸出接線讓兩隻生物合作，再加一隻和你對話的生物。
tags:
  - tutorials
  - terrarium
  - multi-agent
---

# 第一個生態瓶

**問題：** 你想讓兩隻生物合作，一隻寫（writer），一隻看稿給意見（reviewer），還想看到訊息怎麼在它們之間來回。

做完之後，你會有一份生態瓶設定檔，裡面是兩隻生物和幾個頻道。在終端機介面裡執行，就看得到訊息從一隻傳到另一隻。

**先決條件：** [第一隻生物](first-creature.md)。你已經安裝好
`kt-biome`，也能用 `kt ui` 啟動一隻生物。

生態瓶是**執行引擎**：誰連著誰、輸出送到哪裡、生物什麼時候開始和結束、工作階段存在哪裡，都由它管。它自己不問模型，也不做判斷；思考的是裡面的生物。詳細的說明在
[生態瓶](../concepts/multi-agent/terrarium.md)。

## 步驟 1：建立資料夾

```bash
mkdir -p terrariums
```

設定檔放哪裡都可以，習慣上放在生物旁邊的
`terrariums/` 資料夾。

## 步驟 2：撰寫生態瓶設定

`terrariums/writer-team.yaml`：

```yaml
# Writer + reviewer team.
#   tasks    -> writer  -> review  -> reviewer
#                       <- feedback <- reviewer

terrarium:
  name: writer_team

  creatures:
    - name: writer
      base_config: "@kt-biome/creatures/general"
      system_prompt: |
        You are a concise writer. When you receive a message on
        `tasks`, write a short draft and send it to `review` using
        send_channel. When you receive feedback, revise and resend.
      channels:
        listen:    [tasks, feedback]
        can_send:  [review]

    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      system_prompt: |
        You critique drafts. When you receive a message on `review`,
        send one or two concrete improvement suggestions on `feedback`
        using send_channel. If the draft is good, say so in your answer
        and send nothing.
      channels:
        listen:    [review]
        can_send:  [feedback]

  channels:
    tasks:    "Incoming work for the writer"
    review:   "Drafts sent to the reviewer"
    feedback: "Review notes sent back"
```

這段設定的意思：

- `listen`：這隻生物收聽的頻道。有訊息進來，它就醒來處理。
- `can_send`：這隻生物的 `send_channel` 工具能送到哪些頻道。沒寫在這裡的，一般生物送不進去；特權生物哪裡都能送。
- 頻道只在 `channels:` 裡寫一次，可以加一行說明。每一則訊息，所有收聽的生物都會收到。

`system_prompt:` 會接在繼承來的提示詞後面。這裡直接寫在設定檔裡，是為了讓整個例子在同一頁；平常建議用
`system_prompt_file:`。

## 步驟 3：執行它

```bash
kt ui terrariums/writer-team.yaml
```

ktui 裡每隻生物、每個頻道都是一個對話，用 `alt+↑` 與 `alt+↓` 切換（在 Mac 上要先[讓終端機送出 Option 鍵](../guides/ktui.md)，或改用 `ctrl+k`）。在生物的對話裡輸入 `/channels`，會列出它收聽哪些頻道、能送到哪些頻道，正好拿來檢查接得對不對。

## 步驟 4：給團隊一個任務

切換到 `tasks` 頻道，或用 `ctrl+k` 找到它，輸入需求：

```text
write a one-paragraph product description for a smart kettle
```

你在頻道裡寫的話，會以 `human` 的名字送出。writer 醒來寫草稿，送到 `review`；reviewer 醒來看稿，把意見送到 `feedback`；writer 再醒來修改。

頻道裡看得到來往的訊息，每隻生物的對話裡看得到它自己怎麼想。

## 步驟 5：用輸出接線讓交接更可靠

要看情況決定的事，適合用頻道，例如 reviewer 要說「可以了」還是「再改」。但 writer 到 reviewer 這一段**每次都一樣**：writer 一寫完，reviewer 就該看到。如果要靠模型記得呼叫
`send_channel("review", ...)`，團隊最常就是在這裡卡住。

這種時候用**輸出接線**：在設定檔裡寫明這條線，writer 每一輪結束，引擎就把它的回答直接交給 reviewer（一個 `creature_output` 事件），兩邊都不用呼叫 `send_channel`。

把 `terrariums/writer-team.yaml` 改成：

```yaml
terrarium:
  name: writer_team
  creatures:
    - name: writer
      base_config: "@kt-biome/creatures/general"
      system_prompt: |
        You write short product copy. You receive a brief on `tasks`
        and a critique on `feedback`. When you receive feedback, revise
        your draft based on it.
      output_wiring:
        - reviewer                # every writer turn-end → reviewer
      channels:
        listen: [tasks, feedback]
        can_send: []              # no longer needs to send on `review`
    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      system_prompt: |
        You are a strict reviewer. The writer's draft will arrive as a
        creature_output event. If the draft is good, send it on
        `approved`. If not, send specific revision requests on
        `feedback`.
      channels:
        listen: []                # receives writer's output via wiring
        can_send: [feedback, approved]  # the decision is conditional; keep it on channels
  channels:
    tasks:    "Incoming work for the writer"
    feedback: "Review notes sent back"
    approved: "Finished copy"
```

改了什麼：

- writer 的 `output_wiring: [reviewer]` 取代了它自己往 `review` 送訊息。
- `review` 頻道不見了，這一段改由接線負責。
- reviewer 還是用頻道，因為「可以了」還是「再改」要看情況，接線不會選。
- 沒有人收聽 `approved`，來回到這裡就停。如果把「可以了」送到 `feedback`，writer 又會醒來，寫完又送給 reviewer，永遠停不下來。

重新執行，再到 `tasks` 給一次任務。這次 writer 不用記得送，草稿也會到 reviewer 那裡，完成的文字出現在 `approved`。

<a id="步驟-6為互動式使用加入-root可選"></a>

## 步驟 6：加一隻和你對話的 root（可選）

到這裡，團隊自己就能工作。如果你想只跟一隻生物說話，由它去帶整個團隊，就加一個 **root**：

```yaml
terrarium:
  name: writer_team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # team-specific delegation prompt
  creatures:
    # 步驟 5 的 writer 與 reviewer
```

在設定檔旁邊建立 `prompts/root.md`，只要寫它怎麼分派工作；團隊裡有哪些生物和頻道，引擎會自己告訴它。每隻生物都有管理自己團隊的[群組工具](../concepts/glossary.md#group-tools--群組工具)（`group_add_node`、`group_status`、`group_channel`、`group_wire` 等）；root 是特權節點，這些工具對整張圖都能用。

打開 ktui 就是 root：你跟它說，它再跟團隊說。更多說明在[特權節點](../concepts/multi-agent/privileged-node.md)。

## 你學到了什麼

- 生態瓶是執行引擎：它管誰連著誰、頻道、接線和工作階段，自己不問模型。
- 每隻生物還是獨立的；引擎只決定它聽得到什麼、能送到哪裡、每一輪的輸出交給誰。
- 合作的方式有兩種，可以一起用：
  - **頻道**：看情況。送不送、送到哪裡，由生物決定；所有收聽的都收到。
  - **輸出接線**：每次都一樣。每一輪結束就送，不靠生物記得。
- root 可有可無。團隊自己跑就不用；想有一個說話的對象就加。

## 接下來讀什麼

- [生態瓶](../concepts/multi-agent/terrarium.md)：它負責什麼、不負責什麼。
- [特權節點](../concepts/multi-agent/privileged-node.md)：`root:` 指定的那隻、和你說話的生物。
- [生態瓶指南](../guides/terrariums.md)：實際怎麼用。
- [頻道](../concepts/modules/channel.md)：訊息怎麼送到每個收聽者、怎麼從旁邊看，以及頻道怎麼連到其他模組。

---
title: 第一个生态瓶
summary: 用频道和输出接线让两只生物合作，再加一只和你对话的生物。
tags:
  - tutorials
  - terrarium
  - multi-agent
---
# 第一个生态瓶

**问题：** 你想让两只生物合作，一只写（writer），一只看稿给意见（reviewer），还想看到消息怎么在它们之间来回。

做完之后，你会有一份生态瓶配置文件，里面是两只生物和几个频道。在终端界面里运行，就看得到消息从一只传到另一只。

**先决条件：** [第一只生物](first-creature.md)。你已经安装好 `kt-biome`，也能用 `kt ui` 启动一只生物。

生态瓶是**运行引擎**：谁连着谁、输出送到哪里、生物什么时候开始和结束、会话存在哪里，都由它管。它自己不问模型，也不做判断；思考的是里面的生物。详细的说明在[生态瓶](../concepts/multi-agent/terrarium.md)。

## 第 1 步：创建文件夹

```bash
mkdir -p terrariums
```

配置文件放哪里都可以，习惯上放在生物旁边的 `terrariums/` 文件夹。

## 第 2 步：编写生态瓶配置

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
    tasks:    "送给作者的待办工作"
    review:   "发给审阅者的草稿"
    feedback: "送回作者的审阅意见"
```

这段配置的意思：

- `listen`：这只生物收听的频道。有消息进来，它就醒来处理。
- `can_send`：这只生物的 `send_channel` 工具能送到哪些频道。没写在这里的，一般生物送不进去；特权生物哪里都能送。
- 频道只在 `channels:` 里写一次，可以加一行说明。每一条消息，所有收听的生物都会收到。

`system_prompt:` 会接在继承来的提示词后面。这里直接写在配置文件里，是为了让整个例子在同一页；平常建议用 `system_prompt_file:`。

## 第 3 步：运行起来

```bash
kt ui terrariums/writer-team.yaml
```

ktui 里每只生物、每个频道都是一个对话，用 `alt+↑` 与 `alt+↓` 切换（在 Mac 上要先[让终端送出 Option 键](../guides/ktui.md)，或改用 `ctrl+k`）。在生物的对话里输入 `/channels`，会列出它收听哪些频道、能送到哪些频道，正好拿来检查接得对不对。

## 第 4 步：给团队一个任务

切换到 `tasks` 频道，或用 `ctrl+k` 找到它，输入需求：

```text
write a one-paragraph product description for a smart kettle
```

你在频道里写的话，会以 `human` 的名字发出。writer 醒来写草稿，送到 `review`；reviewer 醒来看稿，把意见送到 `feedback`；writer 再醒来修改。

频道里看得到来往的消息，每只生物的对话里看得到它自己怎么想。

<a id="第-5-步把交接改成更稳妥的输出路由"></a>

## 第 5 步：用输出接线让交接更可靠

要看情况决定的事，适合用频道，例如 reviewer 要说“可以了”还是“再改”。但 writer 到 reviewer 这一段**每次都一样**：writer 一写完，reviewer 就该看到。如果要靠模型记得调用 `send_channel("review", ...)`，团队最常就是在这里卡住。

这种时候用**输出接线**：在配置文件里写明这条线，writer 每一轮结束，引擎就把它的回答直接交给 reviewer（一个 `creature_output` 事件），两边都不用调用 `send_channel`。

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
        - reviewer                # writer 每一轮结束 -> reviewer
      channels:
        listen: [tasks, feedback]
        can_send: []              # 不再需要自己往 `review` 发
    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      system_prompt: |
        You are a strict reviewer. The writer's draft will arrive as a
        creature_output event. If the draft is good, send it on
        `approved`. If not, send specific revision requests on
        `feedback`.
      channels:
        listen: []                # writer 的输出通过接线收到
        can_send: [feedback, approved]  # reviewer 的决定要看情况，继续使用频道
  channels:
    tasks:    "送给作者的待办工作"
    feedback: "送回作者的审阅意见"
    approved: "完成的文案"
```

改了什么：

- writer 的 `output_wiring: [reviewer]` 取代了它自己往 `review` 发消息。
- `review` 频道不见了，这一段改由接线负责。
- reviewer 还是用频道，因为“可以了”还是“再改”要看情况，接线不会选。
- 没有人收听 `approved`，来回到这里就停。如果把“可以了”送到 `feedback`，writer 又会醒来，写完又送给 reviewer，永远停不下来。

重新运行，再到 `tasks` 给一次任务。这次 writer 不用记得送，草稿也会到 reviewer 那里，完成的文字出现在 `approved`。

<a id="第-6-步如果需要交互入口再加-root可选"></a>

## 第 6 步：加一只和你对话的 root（可选）

到这里，团队自己就能工作。如果你想只跟一只生物说话，由它去带整个团队，就加一个 **root**：

```yaml
terrarium:
  name: writer_team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # 这个团队专用的委派 prompt
  creatures:
    # 第 5 步的 writer 与 reviewer
```

在配置文件旁边建立 `prompts/root.md`，只要写它怎么分派工作；团队里有哪些生物和频道，引擎会自己告诉它。每只生物都有管理自己团队的[组工具](../concepts/glossary.md#group-tools--组工具)（`group_add_node`、`group_status`、`group_channel`、`group_wire` 等）；root 是特权节点，这些工具对整张图都能用。

打开 ktui 就是 root：你跟它说，它再跟团队说。更多说明在[特权节点](../concepts/multi-agent/privileged-node.md)。

## 你学到了什么

- 生态瓶是运行引擎：它管谁连着谁、频道、接线和会话，自己不问模型。
- 每只生物还是独立的；引擎只决定它听得到什么、能送到哪里、每一轮的输出交给谁。
- 合作的方式有两种，可以一起用：
  - **频道**：看情况。送不送、送到哪里，由生物决定；所有收听的都收到。
  - **输出接线**：每次都一样。每一轮结束就送，不靠生物记得。
- root 可有可无。团队自己跑就不用；想有一个说话的对象就加。

<a id="接下来可以看什么"></a>

## 接下来读什么

- [生态瓶](../concepts/multi-agent/terrarium.md)：它负责什么、不负责什么。
- [特权节点](../concepts/multi-agent/privileged-node.md)：`root:` 指定的那只、和你说话的生物。
- [生态瓶指南](../guides/terrariums.md)：实际怎么用。
- [频道](../concepts/modules/channel.md)：消息怎么送到每个收听者、怎么从旁边看，以及频道怎么连到其他模块。

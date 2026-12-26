---
title: 第一个生态瓶
summary: 用频道和输出转发把两只生物组起来，再加一只 root 当你的对话入口。
tags:
  - tutorials
  - terrarium
  - multi-agent
---

# 第一个生态瓶

**问题：** 你想让两只生物配合干活（writer 写东西，reviewer 挑毛病），还想看到消息在它们之间怎么流动。

**做完之后：** 一份有两只生物、两个频道的生态瓶配置，在终端界面里跑起来，能看着消息从一只传到另一只。

**前提：** 看过[第一只生物](first-creature.md)。你应该已经装好 `kt-biome`，能用 `kt ui` 启动单只生物。

生态瓶是**运行引擎**：频道连成的图、生物的生命周期、输出转发（output wiring），以及团队结构变化时要跟着做的拓扑和对话记录管理，都归它管。它不跑 LLM，也没有推理循环；LLM 和推理都在它里面的生物身上。完整的约定见[生态瓶这个概念](../concepts/multi-agent/terrarium.md)。

## 第 1 步：建文件夹

```bash
mkdir -p terrariums
```

生态瓶配置放哪儿都行，习惯上放在生物旁边的 `terrariums/` 文件夹里。

## 第 2 步：写生态瓶配置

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

这些连接是什么意思：

- `listen`：给这只生物注册一个 `ChannelTrigger`。这些频道上来了消息，它就醒过来看到消息。
- `can_send`：列出这只生物的 `send_channel` 工具可以写入的频道。普通生物写不了列表之外的频道；特权生物所有频道都能发。
- 频道在 `channels:` 里声明一次，可以带一行说明。所有频道都是广播的：每次发言，所有收听者都看得到。

写在配置里的 `system_prompt:` 会接在继承来的基础提示词后面。这里这么写是为了让教程自成一体；实际使用时更推荐 `system_prompt_file:`。

## 第 3 步：跑起来

```bash
kt ui terrariums/writer-team.yaml
```

ktui 打开后，每只生物、每个频道各有一个聊天页，用 `alt+↑` 和 `alt+↓` 依次切换（Mac 上要先[让终端把 Option 键传进来](../guides/ktui.md)，或者用 `ctrl+k`）。在某只生物的聊天里输入 `/channels`，会打印它收听哪些频道、能往哪些频道发言：想快速确认连接是不是你想要的样子，看这个就行。

## 第 4 步：给团队派个活

切到 `tasks` 频道，或者用 `ctrl+k` 找到它，输入需求：

```text
write a one-paragraph product description for a smart kettle
```

你在频道里打的字，会以 `human` 的身份发到这个频道。writer 醒来写草稿，发到 `review`；reviewer 醒来审稿，发到 `feedback`；writer 再次醒来修改。

频道里看到的是原始的消息流，各只生物的聊天里看到的是它自己想了什么、做了什么。

<a id="第-5-步把交接改成更稳妥的输出路由"></a>

## 第 5 步：用输出转发让交接靠得住

有条件的、可选的、广播式的消息，就该走频道；reviewer 是“通过”还是“打回去改”，是个真正要做的选择，应该放在频道上。但 writer → reviewer 这一段是**确定的**：writer 每结束一轮，reviewer 都应该看到。指望 writer 的 LLM 记得调用 `send_channel("review", ...)`，这种团队就栽在这儿。

框架提供了更直接的办法：**输出转发**。在生物的配置里声明这条流水线，运行时就会在一轮结束时，把一个 `creature_output` 事件直接放进目标生物的事件队列，两边都不用调 `send_channel`。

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

改了什么：

- writer 的 `output_wiring: [reviewer]` 代替了它自己往 `review` 频道发。
- `review` 频道整个去掉了，这条线由转发承担。
- reviewer 仍然用频道，因为“通过还是打回”是条件分支，输出转发表达不了。
- 没有人收听 `approved`，对话到这儿就结束。要是把“通过”发到 `feedback`，writer 会被叫醒，它下一轮的输出又交给 reviewer，如此循环没个完。

重新运行，再往 `tasks` 派一次活：不用 writer 记得 `send_channel`，草稿也会到 reviewer 手里，定稿出现在 `approved` 频道。

<a id="第-6-步如果需要交互入口再加-root可选"></a>

## 第 6 步：加一个 root 用来交互（可选）

频道加输出转发，你就有了一支不用人盯着的协作团队。如果还想要一个单一的对话入口（你只跟一个 Agent 说话，由它带团队），就加一个 **root**：

```yaml
terrarium:
  name: writer_team
  root:
    base_config: "@kt-biome/creatures/general"
    system_prompt_file: prompts/root.md   # team-specific delegation prompt
  creatures:
    # writer and reviewer as in step 5
```

在生态瓶 yaml 旁边创建 `prompts/root.md`，里面只需要写怎么分派任务的风格；团队有哪些生物和频道，框架会自动生成一段拓扑说明告诉它。每只生物都有管自己团队的[团队工具](../concepts/glossary.md#group-tools--团队工具)（`group_add_node`、`group_status`、`group_channel`、`group_wire` 等）；root 是特权生物，这些工具对它作用于整个团队。

ktui 打开时停在 root 上：你跟 root 说话，root 跟团队说话。更多内容见[特权生物](../concepts/multi-agent/privileged-node.md)。

## 你学到了什么

- 生态瓶是运行引擎。它掌管结构（频道图、拓扑、对话记录、输出转发），自己不跑任何 LLM。
- 生物仍然各自独立；引擎告诉它们谁听得到什么、谁能往哪儿发言、一轮结束时的输出流向哪里。
- 两种协作机制可以自由组合：
  - **频道**：有条件、可选、广播。发不发、发到哪儿，由生物决定。
  - **输出转发**：确定的流水线连接。不管生物做了什么，每轮结束都触发。
- root 是可选的。无人值守的流程不需要它；想要一个单一对话入口时再加。

<a id="接下来可以看什么"></a>

## 接下来读什么

- [生态瓶这个概念](../concepts/multi-agent/terrarium.md)：它的约定和边界。
- [特权生物](../concepts/multi-agent/privileged-node.md)：`root:` 指定的那个面向用户的特权生物。
- [生态瓶指南](../guides/terrariums.md)：实操参考。
- [频道](../concepts/modules/channel.md)：广播语义、观察者，以及频道在哪里跨过模块的界线。

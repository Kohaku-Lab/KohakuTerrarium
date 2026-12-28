---
title: 等你决定
summary: "生物向你提出的所有事情，汇在一张清单里：批准、提问、选择和做完的活。怎么回答，怎么告诉它哪里要改。"
tags:
  - guides
  - interface
  - approvals
---

# 等你决定

需要你的生物会在一个地方告诉你，所有对话都汇在这里：左侧列表最上面的 **等你决定**。
有事没处理时这一行才出现，旁边带数字。

<img class="when-light" src="../pictures/ask-waiting-light.webp#gh-light-mode-only" alt="“等你决定”清单，里面有三个对话提出的三个问题" width="360">
<img class="when-dark" src="../pictures/ask-waiting-dark.webp#gh-dark-mode-only" alt="“等你决定”清单，里面有三个对话提出的三个问题" width="360">

| 等你的是什么 | 你怎么做 |
|---|---|
| **批准**：它要执行一条命令，或改一个文件 | **允许一次**、**在本对话里一律允许……**、**拒绝**。见[改东西前先询问](asking-before-changes.md) |
| **一个问题** | 选一个答案，或自己写 |
| 在几个能看的东西里**做选择** | 看一看，挑一个 |
| **做完的活** | 读一读，提意见，说行或不行 |
| **停下的 Drive、被中断的一轮** | 让它继续，或者就这样 |

有生物停下来等你的排最前，其余按从新到旧。在清单里、聊天里、手机上、ktui 或普通终端里回答都行。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui、终端 |
|---|---|---|
| 查看所有对话里等你决定的事 | 左侧列表的 **等你决定** | `kt` 和 `/resume` 的列表里，每个对话旁边写着有几件在等你：提问、停下的 Drive、被中断的轮次；打开它就能回答 |
| 回答某一件 | 卡片在聊天里、聊天旁边或那个列表里；管理 KT 的 Agent 的卡片在它自己的页面上也有 | 聊天里的卡片；[Gems](gems.md) 或管理 KT 的 Agent 的卡片，在任何用 `kt attach` 打开的对话旁边 |
| 设置生物改东西前要不要先问 | 见[改东西前先询问](asking-before-changes.md) | 同一页 |

## 回答

- 按 **是** 或 **不要，或先不要**，选一个选项，或者用自己的话说。自己的话永远算回答。
- `Enter` 发送，`Shift+Enter` 换行。用屏幕键盘时 `Enter` 是换行，点 **发送** 才发出去。
- 有些选项要你补一句话，比如费用由谁出：选它就打开输入框，点 **发送** 一起发出。
- 没有答案就干不下去的生物会停下来等你。直接在聊天里打字也算回答。
- 其他情况它接着干，你想到了再回。回答会作为一条消息送给它。只回一个“不要”不会开启新的一轮：它等你下一条消息时一起读到。

<img class="when-light" src="../pictures/ask-choice-light.webp#gh-light-mode-only" alt="一个问题：为面包店从三块招牌里挑一块，每块都带图" width="360">
<img class="when-dark" src="../pictures/ask-choice-dark.webp#gh-dark-mode-only" alt="一个问题：为面包店从三块招牌里挑一块，每块都带图" width="360">

## 做完的活

下一步该由你拍板时，生物才会把东西交上来：它自己分支上可以合进 main 的改动、要发给别人的消息、要花钱买的东西。
你让它直接改你文件的活，它改就是了。

<img class="when-light" src="../pictures/ask-proposal-light.webp#gh-light-mode-only" alt="一张问要不要合并一处修复的卡片，带 diff、点是意味着什么、要执行的命令和怎么撤销" width="360">
<img class="when-dark" src="../pictures/ask-proposal-dark.webp#gh-dark-mode-only" alt="一张问要不要合并一处修复的卡片，带 diff、点是意味着什么、要执行的命令和怎么撤销" width="360">

卡片上写明改了什么、哪里拿不准、按“是”会发生什么、怎么撤销。它在聊天旁边打开，能看的全在里面：diff、文件、图片、链接和
[珍珠](canvas.md)。分支显示成一个 diff，包含它比 main 多出来的全部内容，没提交的和新建的文件也算。生物提问时文件就复制了一份，
所以你看到的就是它交上来的版本。

### 就某一处提意见

<img class="when-light" src="../pictures/ask-remark-light.webp#gh-light-mode-only" alt="写在 diff 某一行上的一条意见，下面是“是”和“不要”两个按钮" width="460">
<img class="when-dark" src="../pictures/ask-remark-dark.webp#gh-dark-mode-only" alt="写在 diff 某一行上的一条意见，下面是“是”和“不要”两个按钮" width="460">

选一行、一段、文字里标出的几个词，或者图上的一个位置，写下你对这一处的看法。这些意见会和任何一种回答一起发给生物。

- **不放进去**：从好几个文件或图片里去掉其中一个。
- **是，附上 1 条意见**：生物先照你的意见做。
- 新版本会取代原来的卡片；**只看新的部分** 显示改了哪里。
- 在 ktui 里，按 `alt+3` 到“工作”页看全部内容，按 `F2` 回答；**对某一行提意见** 和 **去掉其中一部分** 在那里做同样的事。

生物可以列出它跑过的命令作为证明。KT 在对话里查每条命令最近一次的运行，标上成功或失败；查不到结果的没有标记。

### 过时了怎么办

列表会告诉你：目标分支已经包含全部改动时，写 **已经在 main 里了**；分支或文件已经没了，就写 **已经不在了**。
按 **不用了** 可以当场结束这张卡片。

## 按“是”会放行什么

卡片可以写明按“是”之后立即执行的调用。只要和卡片上写的一模一样，每个调用执行一次，不再问你。
其他的仍按[你的设置](asking-before-changes.md)来。在聊天里打一个“是”不会放行其中任何一个。
普通终端没有按钮：卡片会写明要输入什么，只输入“是”（或 `yes`）就相当于按按钮。
KT 外面的 Agent，也就是[共生者](symbionts.md)，卡片上的命令由它在自己的程序里执行。

## 还有谁能回答

普通问题，[Gems](gems.md) 和管理 KT 的外部 Agent 可以替你回答。做完的活始终由你决定：它们的意见会署名写在卡片上，
卡片继续开着。KT 外面的 Agent 通过 [`kt-link ask user`](symbionts.md#它交给你决定的事) 找你时，用的也是这张卡片。

生物所在的机器离线时照样可以回答，机器回来就送过去。

## 在配置里

包里的生物都带这个工具。自己写的配置里这样加：

```yaml
tools:
  - { name: ask, type: builtin }
```

配置里的 `ask_user` 就是这个工具。`show_card` 会被忽略，不报错。参数见[参考](../reference/builtins.md#互动与记忆)。

## 另请参阅

- [没开着 KT 时的通知](use-from-outside.md#notifications-while-kt-is-closed)
- [改东西前先询问](asking-before-changes.md)

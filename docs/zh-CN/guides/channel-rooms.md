---
title: 频道聊天室
summary: 把团队的频道当聊天室用：发给所有人或按名字点某只生物，决定谁马上看，回复、标记决定、增减成员。
tags:
  - guides
  - interface
  - channel
  - team
---

# 频道聊天室

[团队](terrariums.md)里的生物在频道里说话。每个频道就是一个聊天室，你也在里面：在聊天页左侧列表的**频道**下面点开它。

<img class="when-light" src="../pictures/chat-room-light.webp#gh-light-mode-only" alt="一个聊天室：你点名问 reviewer，它引用着回答；lead 的回答被标记为决定；每条下面写着谁稍后再读" width="412">
<img class="when-dark" src="../pictures/chat-room-dark.webp#gh-dark-mode-only" alt="一个聊天室：你点名问 reviewer，它引用着回答；lead 的回答被标记为决定；每条下面写着谁稍后再读" width="412">

你的消息在右边，生物的在左边，带头像和名字。谁进来、谁离开，聊天室里都看得到。你不在时来的消息从**新消息**那条线开始，每台设备上都一样。

## 点名

输入 `@`，列出成员、**全部**和文件。

<img class="when-light" src="../pictures/chat-room-names-light.webp#gh-light-mode-only" alt="输入 @ 后的列表：成员和它们在频道里的角色、all，以及刚改过的文件" width="432">
<img class="when-dark" src="../pictures/chat-room-names-dark.webp#gh-dark-mode-only" alt="输入 @ 后的列表：成员和它们在频道里的角色、all，以及刚改过的文件" width="432">

- **`@名字`**：这只生物马上看消息并回答，其他成员也收得到。
- **`@all`**：所有生物马上看。
- **不点名**：正在聊的那几只回答；没人在聊时，所有生物都看。
- 消息下面的**回复**会引用它，等同于发给原作者。

要把活交给某一只生物，就点它的名。不点名的话，可能好几只一起接手。

## 谁马上看

每条消息所有成员都收得到。马上看一次要花一轮，所以多数成员先攒着：消息下面的**稍后读：**列出谁会等到频道安静一分钟、或者攒够几条时一起看。
点某个名字，可以让那只生物现在就看。

在成员列表下面，可以针对整个频道或某一只生物设置（**什么时候读…**）：

| 选项 | 什么时候开始一轮 |
|---|---|
| **消息发给的生物** | 带它名字的消息、对它的回复、`@all` |
| **所有生物** | 每条消息，每个成员 |
| **只有被点名的** | 只有点到它名字时；其余的等它下一轮顺带看 |

对整个 KT 生效的设置在设置 → **行为** → **频道里的消息**；写配方时用 [`attention`](../reference/configuration.md#when-a-channel-message-is-read)。

## 成员

右上角的按钮打开聊天室的侧栏。

<img class="when-light" src="../pictures/chat-room-decisions-light.webp#gh-light-mode-only" alt="聊天室侧栏：搜索框、一条决定、三个成员、谁马上看的设置，以及新建生物" width="238">
<img class="when-dark" src="../pictures/chat-room-decisions-dark.webp#gh-dark-mode-only" alt="聊天室侧栏：搜索框、一条决定、三个成员、谁马上看的设置，以及新建生物" width="238">

- **收听和发言**、**只收听**、**只发言**：在成员的菜单里切换，也可以停掉这只生物或把它移出频道。移出可以撤销。
- 对话里还没进这个聊天室的生物，点一下就加进来。**新建生物…**另开一只。
- 新成员会读到之前还没人回答的消息。

输入框旁的红色方块按钮把聊天室里正在干活的生物全部停掉。

## 决定和搜索

- 消息菜单里的**标记为决定**。生物也会标记自己的消息。侧栏的**决定**把它们列在一起。
- **在 #频道名 里找**：按内容或发送者查找，点结果跳到那条消息。

## 频道和聊天并排

按住 `Ctrl`（`Cmd`）点频道，它就在[聊天旁边](conversation.md#two-conversations-at-once)打开。在[关系图](graph.md)上，频道可以直接在图里点开。
ktui 里它是[聊天列表](ktui.md#several-creatures)中的一项。

## 相关页面

- [生态瓶](terrariums.md)：频道和交接线怎么声明。
- [Channel](../concepts/modules/channel.md)：频道是什么。

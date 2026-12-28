---
title: 关系图
summary: 关系图页面：用四种视图实时查看团队，在节点里直接聊天，拉一根线连接生物，添加和移除生物。
tags:
  - guides
  - interface
  - graph
  - team
---

# 关系图

对话的**关系图**页面（`Ctrl+2`）实时画出团队里的生物、频道和连线，团队结构也在这里改。[实验室](interface.md#lab)页的**关系图**按钮把所有运行中的对话画在一张图里。

<img class="when-light" src="../../en/pictures/graph-network-light.webp#gh-light-mode-only" alt="网络视图：六只生物、两个绿色的频道，生物之间有蓝色连线" width="800">
<img class="when-dark" src="../../en/pictures/graph-network-dark.webp#gh-dark-mode-only" alt="网络视图：六只生物、两个绿色的频道，生物之间有蓝色连线" width="800">

- **方框**是一只生物：现在在做什么、用什么模型、有哪些子代理和工具。琥珀色边框表示它在等你。
- **绿色胶囊**是一个频道，上面的数字是你的未读消息数。
- **绿线**连接生物和频道：它在这里发言、收听，或两者都有。
- **蓝线**是交接线：一只生物做完一轮，回答自动交给另一只。

## 四种视图

| 视图 | 适合看什么 |
|---|---|
| **网络** | 谁和谁相连。连线主要在这里做 |
| **流向** | 活怎么从团队领头往下传，频道写在路径上 |
| **谁创建了谁** | 从你开始的创建关系。每张卡片列出这只生物收听什么、往哪里发言、回答交给谁 |
| **频道表** | 一张表：行是频道和交接线，列是生物。点交叉处在收听、发言、两者、无之间切换 |

<img class="when-light" src="../../en/pictures/graph-tree-light.webp#gh-light-mode-only" alt="谁创建了谁视图：最上面是你，下面是 lead，再下面是它创建的生物" width="800">
<img class="when-dark" src="../../en/pictures/graph-tree-dark.webp#gh-dark-mode-only" alt="谁创建了谁视图：最上面是你，下面是 lead，再下面是它创建的生物" width="800">

<img class="when-light" src="../../en/pictures/graph-bus-light.webp#gh-light-mode-only" alt="频道表视图：每个频道一行，生物发言或收听的位置有标记" width="800">
<img class="when-dark" src="../../en/pictures/graph-bus-dark.webp#gh-dark-mode-only" alt="频道表视图：每个频道一行，生物发言或收听的位置有标记" width="800">

## 在图里聊天

点一只生物，它就地展开，有**聊天**和**详情**两页；拖右下角调大小，可以同时展开好几只。点频道打开它的[聊天室](channel-rooms.md)。

<img class="when-light" src="../pictures/graph-chat-light.webp#gh-light-mode-only" alt="在关系图里展开的一只生物：状态、聊天记录和输入框" width="530">
<img class="when-dark" src="../pictures/graph-chat-dark.webp#gh-dark-mode-only" alt="在关系图里展开的一只生物：状态、聊天记录和输入框" width="530">

**详情**里有它的模型、Token 和上下文，各频道的**发**和**听**开关、交接线、谁创建了它，以及它最多能创建几个帮手。

## 连线

每个方框有两种端口：圆形接频道，菱形传回答。输入在上边或左边，输出在下边或右边。从端口拉一根线出来：

<img class="when-light" src="../pictures/graph-connect-light.webp#gh-light-mode-only" alt="从一只生物拉线到另一只，旁边写着连上之后会怎样" width="522">
<img class="when-dark" src="../pictures/graph-connect-dark.webp#gh-dark-mode-only" alt="从一只生物拉线到另一只，旁边写着连上之后会怎样" width="522">

| 从 | 拉到 | 结果 |
|---|---|---|
| 生物的圆形端口 | 频道 | 它在这个频道发言 |
| 频道 | 生物的圆形端口 | 它收听这个频道 |
| 生物的圆形端口 | 另一只的圆形端口 | 新建一个频道：一只发言，一只收听 |
| 生物的菱形端口 | 另一只的菱形端口 | 后者收到前者的回答 |
| 发言用的圆形端口 | 空白处 | 新建一个频道，它在里面发言 |
| 输出回答的菱形端口 | 空白处 | 新建一只生物，接收它的回答 |

松手之前，指针旁的几个字会告诉你接上后会怎样。把两个对话连起来，它们就合成一个。

右键点连线可以改它：传内容，还是只发一个做完了的**仅通知**；交接时用的提示词模板；反转方向；断开连接。

## 改团队

右上角的**添加**，或者右键点图的空白处，可以添加生物、频道，或者 [Claude Code、Codex 等](connect-agents.md)。右键点生物有：

- **聊天**、**打开标签页**、**查看**、**中断**、**启动**、**停止**、**重命名**、**换形象**
- [**分化成两只…**](become-two.md)，分出来的那只有**收回**
- **从这里创建新频道…**、**新建一只接收这里回答的生物…**
- **用这个做一只生物**：它的文件进入 [Studio](raising-creatures.md)
- **移除生物**：KT 会问它创建的生物怎么处理；对话会因此分成两个时，也会先说明

## 大团队

- **查找**找生物或频道。**聚焦**把和选中节点无关的部分淡化。
- **分组**按对话或机器把生物框起来，框可以折叠。
- **显示**选择画哪几种线、线的样式、要不要小地图，以及频道画成节点还是写在线上。
- 圆箭头按钮重新布局，它旁边的方框按钮让整张图适配视图。

键盘操作：方向键在节点间移动，`Enter` 打开，`Delete` 移除，`F` 适配视图，`/` 查找。[全部按键](keyboard.md#on-the-graph)。

## 相关页面

- [生态瓶](terrariums.md)：用文件描述团队、频道和交接线。
- [一只生物分成两只](become-two.md)
- [终端界面](ktui.md)：它的关系图页以表格呈现同样的内容。

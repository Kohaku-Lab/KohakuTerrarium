---
title: 检查器和保存的对话
summary: 把一个对话看个透：时间线上的每一轮、花费、搜索、两个对话比较，列出所有保存对话的历史页，以及状态页和调试页。
tags:
  - guides
  - interface
  - session
  - history
  - debug
  - cost
---

# 检查器和保存的对话

一个对话说过、做过、花掉的东西，KT 全部记着。有四个地方可以看：

| 地方 | 用来做什么 |
|---|---|
| [**检查器**](#the-record-of-a-session) | 运行中对话的完整记录，开在聊天旁边 |
| [**历史**](#history) | 所有保存过的对话，不用启动就能看到同样的记录 |
| [**状态**](#status) | 当前对话的现状：上下文、Token、费用、任务 |
| [**调试**](#debug) | 实时的事件、日志、系统提示词和工具调用 |

## 一个对话的完整记录

**运行中的对话**：在左侧列表里右键点它 → **打开检查器**，或者点它在**运行中**那一行上的圆按钮。标签名后面写着*检查器*，对话在跑时内容跟着更新。
**保存的对话**：**历史** → **查看**。

它有这些页面：

### 概览

名称和摘要（两个都能在这里改）、最近一轮问答、开始和最后活动时间、轮数、工具调用数、错误数、压缩次数、Token 和费用，以及最大的几轮。
左边一栏是**对话树**：它从哪里分出来、它的分支、并进来的对话，以及插件运行过的 Agent。

### 轨迹

<img class="when-light" src="../../en/pictures/trace-light.webp#gh-light-mode-only" alt="轨迹页：输入、模型、工具、子代理四条泳道，下面是某一轮的耗时、Token、费用和事件" width="800">
<img class="when-dark" src="../../en/pictures/trace-dark.webp#gh-dark-mode-only" alt="轨迹页：输入、模型、工具、子代理四条泳道，下面是某一轮的耗时、Token、费用和事件" width="800">

一条时间线，分输入、模型、工具、子代理四条泳道。刻度可以选：

- **顺序**：每个事件画成等宽的一格，按先后排。看发生的次序。
- **时长**：按实际长短画，去掉停顿。看哪里慢。
- **时间**：按发生时刻排，去掉停顿。
- **实际**：按时钟画，停顿也保留。看对话卡在哪里等。

拖选一段只看这一段，滚轮缩放，双击还原。下面逐轮列出耗时、Token、费用和工具数；点开一轮看它的事件，再点开事件看输入、输出、Token 和原始 JSON。
用**生物**、**事件类型**、**只看错误**和搜索框缩小范围。

### 聊天记录

从头读到尾，每只生物、每个频道各自分开，和聊天页画法一样，文件和珍珠都在。回答下面同样有**从这里开个新对话继续**。

### 费用

<img class="when-light" src="../../en/pictures/cost-light.webp#gh-light-mode-only" alt="费用页：总计、每轮一根柱子，以及列出各轮 Token 和费用的表格" width="800">
<img class="when-dark" src="../../en/pictures/cost-dark.webp#gh-dark-mode-only" alt="费用页：总计、每轮一根柱子，以及列出各轮 Token 和费用的表格" width="800">

每一轮的费用或 Token 画成柱状图，配一张表，并列出最贵的几轮。可以看某一只生物，也可以看**合计所有生物**。怎么省钱见[费用](cost.md)。

### 搜索

在这个对话的全部内容里按关键词、语义或两者一起搜。点结果跳到聊天记录里的原处，结果上的小按钮跳到**轨迹**里的那一轮。语义搜索需要索引，用**建立向量索引**生成。
见[搜索历史](history-search.md)。

### Drive

这个对话里的 [Drive](goal.md)：各自的目标、归谁、步骤和当前状态。

### 比较

把另一个对话放在旁边对照：先是两者共有的开头，然后是改过的和各自独有的部分。适合比较同一个对话的两个分支。

顶部的**导出**把对话存成 Markdown、HTML、JSONL，或者一个[能在另一个 KT 里打开的文件](sessions.md#copying-or-archiving-sessions)。**继续**接着做。

## 历史

所有对话，最近用过的排在前面。

<img class="when-light" src="../../en/pictures/history-light.webp#gh-light-mode-only" alt="历史页：六个对话，各有标题、最后一句话、生物、轮数和文件夹，以及查看和继续按钮" width="800">
<img class="when-dark" src="../../en/pictures/history-dark.webp#gh-dark-mode-only" alt="历史页：六个对话，各有标题、最后一句话、生物、轮数和文件夹，以及查看和继续按钮" width="800">

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="在历史里搜 3 a.m.：按聊过的内容找到了对话，带查看和继续" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="在历史里搜 3 a.m.：按聊过的内容找到了对话，带查看和继续" width="536">

- **搜索**标题、摘要，以及你和生物说过的话。按内容搜到的行会显示命中的那一处。
- 可以只看某个项目、某个月或某只生物的。**按项目而非日期分组**换一种分组标题。
- 行上的箭头展开最后一轮问答。
- **查看**只看不启动。**继续**接着做，可以在这台机器，也可以换一台；已经在运行的用**打开**。
- 菜单（`···`）：**置顶**、**隐藏**、重命名、摘要、导出、[发给另一个账号一份副本](give-a-copy.md)、删除。
- **选择多个**可以批量置顶、隐藏或删除。
- **打开记录文件**用来打开别人给你的那种文件。

继续一个对话时会还原哪些东西、文件存在哪里，见[对话](sessions.md)。

## 状态

对话的第三个页面（`Ctrl+3`）。

<img class="when-light" src="../../en/pictures/status-light.webp#gh-light-mode-only" alt="状态页：对话信息、Token 和费用、每只生物的上下文（标着压缩位置），以及生物表格" width="800">
<img class="when-dark" src="../../en/pictures/status-dark.webp#gh-dark-mode-only" alt="状态页：对话信息、Token 和费用、每只生物的上下文（标着压缩位置），以及生物表格" width="800">

- **对话**：运行了多久、在哪台机器、模型、供应商、Session ID。
- **用量**：输入、缓存、输出的 Token，费用，以及每只生物的上下文。条上的刻度是触发压缩的位置。
- **生物**：换模型、启动、停止、打开聊天、分化、移除。已经离开的仍然列着，带它的用量，聊天记录也能看。
- **频道**、**Drive**、**运行中的任务**。
- **压缩记录**：每次替换掉了什么，以及完整的摘要。

## 调试

第五个页面（`Ctrl+5`），生物做出你没料到的事时用。

<img class="when-light" src="../../en/pictures/debug-light.webp#gh-light-mode-only" alt="调试页列出一段聊天的事件，点开一行，右侧显示它的 JSON" width="800">
<img class="when-dark" src="../../en/pictures/debug-dark.webp#gh-dark-mode-only" alt="调试页列出一段聊天的事件，点开一行，右侧显示它的 JSON" width="800">

- **事件**：所有聊天的每条消息，可按文字和类型过滤。点开一行看 JSON。
- **日志**：KT 和运行生物的进程实时写出的日志，可以暂停、下载。
- **提示词**：模型实际收到的系统提示词原文。**与上次比较**显示从你上次看过之后改了什么。
- **轨迹**：某只生物的工具调用和子代理调用，以及插件在旁边启动的 Agent 运行记录。

**完整记录**打开检查器。

## 相关页面

- [费用](cost.md)：所有对话一共花了多少。
- [对话](sessions.md)：文件、继续、分支。
- [用 Python 读对话记录](session-files.md#reading-sessionreader)

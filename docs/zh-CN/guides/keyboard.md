---
title: 按键和读屏软件
summary: KT 页面的快捷键、Enter 的行为，以及不用鼠标、用读屏软件时怎么用 KT。
tags:
  - guides
  - interface
  - keyboard
  - accessibility
---

# 按键和读屏软件

按 `?` 列出当前页面可用的按键。Mac 上搜索和发送用 `Cmd` 代替 `Ctrl`。

## 全局

| 按键 | 作用 |
|---|---|
| `Ctrl+K` | [搜索 KT、执行命令](interface.md#search-and-commands-ctrlk) |
| `Ctrl+1` … `Ctrl+6` | [对话的各个页面](interface.md#the-six-pages-of-a-session) |
| `F6`、`Shift+F6` | 窗口里的下一个、上一个区域：列表、标签页、聊天、旁边打开的内容 |
| 方向键 | 在标签页、菜单、文件树和关系图里移动 |
| 在标签页上按 `F2`、`Delete` | 重命名、关闭 |
| `Ctrl+Shift+>`、`<`、`0` | 放大、缩小、还原 |
| `Ctrl` 加 `+`、`-`、`0` 或滚轮 | 指针所在区域的文字大小：聊天、文件树、文件、文档 |
| `Ctrl+Alt` 按下再松开 | 从[终端](terminal-in-the-page.md)或实时[画面](computer-use.md)里把按键拿回来 |

分屏的按键见[标签页](interface.md#tabs)。焦点在两块之间的分隔线上时，方向键让一块变宽或变窄，`Home` 和 `End` 调到最窄和最宽，`Enter` 恢复默认宽度。

## 输入

| 按键 | 作用 |
|---|---|
| `Enter` | 发送；屏幕键盘上是换行 |
| `Ctrl+Enter`、`Cmd+Enter` | 一定发送 |
| `Shift+Enter` | 一定换行 |
| `Esc` | 停止生物 |
| `Ctrl+Shift+Space` | 对输入框[语音输入](voice.md) |
| `/`、`@` | [命令和技能](conversation.md#commands)、[文件和生物](conversation.md#name-a-file-or-a-creature) |

单按 `Enter` 做什么，每台设备单独设：设置 → **外观** → **这台设备的 Enter 键**。所有给生物发消息的地方都按这个来。

## 工作区

| 按键 | 作用 |
|---|---|
| `Ctrl+S` | 保存文件 |
| `Ctrl+I` | [就选中的行提问](workspace.md#ask-about-lines)，没选中时是光标所在行 |

编辑器里的查找、替换、移动行沿用 VS Code 的按键。

## 关系图

| 按键 | 作用 |
|---|---|
| 方向键 | 在节点之间移动 |
| 在节点或连线上按 `Enter` | 打开节点里的聊天，或连线的卡片 |
| 在端口上按 `Enter`、方向键、`Enter` | 连接两个节点 |
| `Delete` | 移除选中的东西 |
| `F`、`/` | 适配视图、在图里查找 |

## 读屏软件

每个控件都有名称，`F6` 在窗口的各个区域之间切换。生物写回答时，读屏软件一段一段地读；时间长了，会告诉你它还在干活、在干什么。提问和确认请求马上播报，连同可选的回答。列表里的一行先读名称，再读状态。

关系图上用方向键在节点间移动，每个节点会读出它有哪些频道和连线。用 Tab 进到图里之后，读屏软件会自动把方向键交给页面。
如果你的读屏软件在这里还是逐行读，手动切到焦点模式：Orca 按 `Insert+A`，NVDA 按 `Insert+Space`。

## 相关页面

- [终端界面](ktui.md)：ktui 的按键。
- [设置](settings.md)：文字大小、缩放、布局。

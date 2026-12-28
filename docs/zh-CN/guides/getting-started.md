---
title: 快速开始
summary: 安装 KohakuTerrarium，连接模型，交给生物第一个任务。
tags:
  - guides
  - install
  - getting-started
---

# 快速开始

三步：安装、连接模型、说出你要做什么。

## 1. 安装

**带窗口的应用。** 从[下载页](https://terrarium.kohaku-lab.org/download)下载：Windows、Apple 芯片的 macOS、Linux。

**终端，加浏览器里的网页。** 一行命令，只装给当前用户：

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

apt、dnf、Homebrew、winget、pip、Docker、Android 的装法见[各种安装和设置方式](setting-up.md)。

## 2. 连接模型

应用第一次启动时会问你要模型，一行命令装完会打开 `kt setup`。两处都先列出你电脑上已经有的，以及你能用的：

- **已有的订阅**：ChatGPT、Claude Code、Google Antigravity、Grok。
- **一个密钥**：粘进去，KT 认得出是哪家的。
- **自己电脑上的模型**：Ollama、LM Studio、vLLM、llama.cpp 等。
- **什么都还没有**：演示模式里有五节短课，回答是事先写好的。

然后决定：生物运行命令或改文件之前，要不要先问你。

<img class="when-light" src="../pictures/start-found-light.webp#gh-light-mode-only" alt="第一次启动：KT 列出在电脑上找到的东西，从里面选一个模型" width="400">
<img class="when-dark" src="../pictures/start-found-dark.webp#gh-dark-mode-only" alt="第一次启动：KT 列出在电脑上找到的东西，从里面选一个模型" width="400">

每一项的细节见[模型与密钥](models-and-keys.md)。

## 3. 说出你要做什么

**在网页或应用里：** 点左上角的 **新对话**。选它干活的文件夹和一只生物，比如 **general**，然后写：

> 看一下这个文件夹，告诉我里面有什么、哪些已经过时了。

<img class="when-light" src="../pictures/chat-window-light.webp#gh-light-mode-only" alt="一个对话：左边是列表，中间是聊天内容" width="800">
<img class="when-dark" src="../pictures/chat-window-dark.webp#gh-dark-mode-only" alt="一个对话：左边是列表，中间是聊天内容" width="800">

**在终端里：** 进到那个文件夹，敲 `kt`。它打开[终端界面](ktui.md)，用的是你设置时选的生物。`F1` 查看按键，按两下 `Esc` 停掉当前一轮，`/exit` 退出。

你会看到：

- **它做的每件事占一行**，比如读了哪个文件、运行了哪条命令。点一下展开。
- **改东西之前它会问你**，如果你选了这样。点 **允许一次** 放行。
- **它改过的文件**列在回答下面，旁边是 **撤销这一轮**。
- **它干活时你可以接着写。** 它走到下一步就会读到。

对话会保存下来。它在 **历史** 里，`kt resume` 也能列出它。

`kt serve start` 为浏览器启动 KT，只装了终端版也行；它会打印出网址。

## 接下来去哪

| 你想 | 看这里 |
|---|---|
| 认识网页 | [认识界面](interface.md)、[聊天](conversation.md) |
| 让几只生物一起干活 | [生态瓶](terrariums.md)、[关系图](graph.md) |
| 做一只自己的生物 | [Studio](raising-creatures.md) |
| 不在的时候让它照看某件事 | [Gems](gems.md) |
| 在手机上用 | [在外面使用](use-from-outside.md) |
| 从脚本里交一个任务 | [在脚本里用 KT](scripts.md) |
| 看看全部有什么 | [KT 里有什么](../whats-in-kt.md) |
| 启动不了 | [出问题的时候](setting-up.md#when-something-does-not-work) |

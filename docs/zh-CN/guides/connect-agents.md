---
title: 连接 Claude Code、Codex、agy 等
summary: 你已经在用的 Agent 进 KT 的三种方式（由 KT 启动、进一个会话、管理整个 KT），以及什么时候用哪一种。
tags:
  - guides
  - creature
  - multi-agent
---

# 连接 Claude Code、Codex、agy 等

入口只有一个：**连接 Claude Code、Codex、agy…**，它只问一件事：要它做什么？你的回答决定它怎么进来。

| 要它做什么 | 谁启动 | 在哪里工作 | 在其他文档里的名称 |
|---|---|---|---|
| **在团队里工作** | KT | 在 KT 里，和每只生物一样 | 生物；agy 是[外部生物](external-creatures.md) |
| **进一个会话** | 你，在它自己的窗口 | 在它自己的窗口；在会话里读写消息 | [共生者](symbionts.md) |
| **管理整个 KT** | 你，在它自己的窗口 | 在它自己的窗口；开会话并照看它们 | [管理 KT 的共生者](symbionts.md#整个-kt) |

## 什么时候用哪一种

- **在团队里工作**：要它和其他生物分工，而且会话在它就在。KT 启动它、随会话一起恢复，并显示它做的每件事。
- **进一个会话**：你已经在它自己的窗口里和它一起工作，想让它和你的生物说话。它保留自己的对话、设置和工具。
- **管理整个 KT**：你想只告诉一个 Agent 要做什么，由它开会话、分派工作、向你汇报，就像 [Gems](gems.md) 一样。

## 每个程序能做什么

| | 在团队里工作 | 进一个会话 | 管理整个 KT |
|---|---|---|---|
| Claude Code | 可以：用 Claude Code 思考的生物，通过包 `kt-claude-code` | 可以 | 可以 |
| Codex | 可以用它的模型：使用你的 ChatGPT 订阅模型的生物。Codex 本身则用另外两种方式进来 | 可以 | 可以 |
| agy（Google Antigravity） | 可以：agy 本身就是那只生物，通过包 `kt-agy` | 可以 | 可以 |
| 其他能跑命令的 Agent | 不行 | 可以 | 可以 |

## 在哪里设置

| 位置 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 随时 | 设置 → **Claude Code、Codex、agy…**；或 `Ctrl+K` → **连接 Claude Code** | `/invite` 或 `/setup` | `kt link` |
| 在会话里 | Agent 列表的 **+** → **Claude Code、Codex、agy…** | `/invite` | `kt link add`、`kt link invite` |
| 在关系图 | **添加** → **连接 Claude Code、Codex、agy…** | 在关系图页按 `i` | |
| 管理 KT | 设置 [Gems](gems.md) 的第一步 | `/invite` → **管理整个 KT** | `kt link invite --kt` |
| 第一次启动 | “用你的订阅”的最后一行 | `/setup`，接好模型之后在同一个位置 | `kt link` |
| KT 发现电脑上有时 | 实验室页的**连接** | 提到它的那一行：`/setup` | `kt link` |

## 在团队里工作

1. 选一个程序。那一行会说它在不在这台电脑上、有没有登录，以及没有时该怎么做。有[多台机器](laboratory.md)时，先选在哪一台运行。
2. **使用**会在缺少包时安装它，并检查那个程序。这一步不会问任何模型。
3. 选模型和名称，加入。没有会话时，选一个文件夹，就会用它开始新的会话。

在终端：

```
kt link add                          # 会问是哪一个、用哪个模型
kt link add claude-code --model claude-code/opus
kt link add codex --session harbour
```

`kt link add` 需要 KT 服务器（`kt serve` 或桌面应用）。没有打开的会话时，它会在当前文件夹开一个。

Claude Code 和 agy 用它们自己在那台电脑上的登录。Codex 用 KT 的登录：在那一行点**登录 ChatGPT**，或运行 `kt login codex`。

### 在 Android App 里，不用电脑

KT 的 Android App 不需要电脑，也能有 Claude Code 和 Antigravity。iPhone 不行：iOS 不让 App 启动其他程序。

1. 打开那一行，点**在这里安装**。KT 会从原厂获取程序、检查，并启动一次。Claude Code 大约下载 126 MB，在手机上占 342 MB；Antigravity 是 89 MB 和 288 MB。**停止**会中断下载，之后从断掉的地方继续。
2. 点**登录**，程序本身会在终端里打开，要你登录。点**打开页面**，在那里登录，复制页面显示的代码，回来点**粘贴代码**。你登录的是程序，不是 KT：登录信息由程序自己保存，KT 什么都不留。
3. 接着点**使用**，和在电脑上一样。

那一行会显示版本和大小；原厂有新版本时有**更新**，还有**移除**，移除会保留程序的登录和设置。那里的生物也有 `bash` 和 `git`。

只要 KT 的通知还在，App 不在前台、屏幕关着时也会继续工作。Android 15 会在后台六小时后结束它；再打开 KT，会话还在。如果手机更早就结束它，请关掉 KT 的省电限制。

## 进一个会话，或管理整个 KT

你会得到一小段文字，把它贴进你和那个 Agent 的对话。接下来怎么进行、它能做什么、Codex 需要的设置，都在[共生者](symbionts.md)。

## 延伸阅读

- [模型与密钥](models-and-keys.md)：各种订阅，以及任何生物都能用的模型。
- [生物](creatures.md)：改变一只生物是什么、做什么。

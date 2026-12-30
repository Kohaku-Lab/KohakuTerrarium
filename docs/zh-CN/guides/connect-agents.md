---
title: 连接 Claude Code、Codex、agy 等
summary: 你已经在用的 Agent 接入 KT 的三种方式（KT 启动它、它加入一个对话、它管理整个 KT），以及各自适合什么场合。
tags:
  - guides
  - creature
  - multi-agent
---

# 连接 Claude Code、Codex、agy 等

你已经在用的 Agent 可以成为团队里的一员：在频道里和你的生物说话、把做完的活交给你过目，或者在它自己的窗口里管理整个 KT，用的是它自己的订阅。入口只有一个：**连接 Claude Code、Codex、agy…**，要它做什么决定了它怎么接进来：

| 要它做什么 | 谁启动它 | 它在哪里工作 | 文档其他地方叫它 |
|---|---|---|---|
| **在团队里工作** | KT | 在 KT 里，和别的生物一样 | 生物；agy 是[外部生物](external-creatures.md) |
| **加入一个对话** | 你，在它自己的窗口里 | 在它自己的窗口里；往对话里读写消息 | [共生者](symbionts.md) |
| **管理整个 KT** | 你，在它自己的窗口里 | 在它自己的窗口里；开对话、照看对话 | [管理 KT 的共生者](symbionts.md#整个-kt) |

## 什么时候用哪一种

- **在团队里工作**：要它和别的生物分担一部分活，并且对话在它就在。KT 启动它，继续对话时一起继续，它做的事全都看得到。
- **加入一个对话**：你本来就在它自己的窗口里和它干活，想让它和你的生物互相说话。它保留自己的上下文、设置和工具。
- **管理整个 KT**：你想只对一个 Agent 说要做什么，由它开对话、派活、向你汇报，就像 [Gems](gems.md) 那样。

## 各个程序能做什么

| | 在团队里工作 | 加入一个对话 | 管理整个 KT |
|---|---|---|---|
| Claude Code | 可以：通过 `kt-claude-code` 扩展包，做一只用 Claude Code 思考的生物 | 可以 | 可以 |
| Codex | 只能用它的模型：一只使用你 ChatGPT 订阅里模型的生物。Codex 程序本身走另外两种方式 | 可以 | 可以 |
| agy（Google Antigravity） | 可以：通过 `kt-agy` 扩展包，agy 本身就是那只生物 | 可以 | 可以 |
| 其他能执行命令的 Agent | 不行 | 可以 | 可以 |

## 在哪里设置

| 场合 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 任何时候 | 设置 → **Claude Code、Codex、agy…**；或 `Ctrl+K` → **连接 Claude Code、Codex、agy…** | `/invite` 或 `/setup` | `kt link` |
| 在对话里 | Agent 列表里的 **+** → **Claude Code、Codex、agy…** | `/invite` | `kt link add`、`kt link invite` |
| 在关系图上 | **添加** → **连接 Claude Code、Codex、agy…** | 关系图页上按 `i` | |
| 管理 KT | 设置 [Gems](gems.md) 的第一步 | `/invite` → **管理整个 KT** | `kt link invite --kt` |
| 第一次启动时 | **使用现有订阅** 下面的最后一行 | `/setup`，连好模型之后同一个位置 | `kt link` |
| KT 在电脑上发现它时 | 实验室页上的 **连接** | 提到它的那一行：`/setup` | `kt link` |

## 在团队里工作

1. 选程序。那一行会写它是否装在这台电脑上、有没有登录，以及没有时该怎么办。有[多台机器](laboratory.md)时，先选它跑在哪一台。
2. 点 **使用**：检查这个程序。还缺扩展包时，按钮写的是 **安装…并启用**：KT 会装上扩展包、检查程序，再向模型发一个很短的请求。登录之后，KT 会自己做完这些。已经有默认模型的话，不会改它。
3. 选模型、起名字，添加。当前没有对话时，选一个文件夹，就用它开一个新对话。

在终端里：

```
kt link add                          # asks which one, and for the model
kt link add claude-code --model claude-code/opus
kt link add codex --session harbour
```

`kt link add` 需要 KT 服务器在运行（`kt serve` 或桌面应用）。没有打开的对话时，它在当前文件夹开一个。

Claude Code 和 agy 用它们自己在那台电脑上的登录状态。Codex 用的是 KT 的登录：点那一行里的 **登录 ChatGPT**，或运行 `kt login codex`。

<a id="在-android-app-里不用电脑"></a>

### 在 Android 应用里，不需要电脑

KT 的 Android 应用不靠电脑就能用 Claude Code 和 Antigravity。iPhone 做不到：iOS 不允许任何应用启动别的程序。

1. 打开对应那一行，点 **在这里安装**。KT 从厂商处获取程序，校验并试启动一次：Claude Code 大约下载 126 MB，在手机上占 342 MB；Antigravity 是 89 MB 和 288 MB。**停止** 会中断下载，之后从断点继续。切到别的应用，安装照常继续，通知里能看到进度。网络断过，或者 Android 把 KT 结束了，之后它也会自己接着装。
2. 点 **登录**。程序本身在一个终端里打开，向你要登录信息。点 **打开页面**，在页面上登录，复制页面给出的验证码，回来点 **粘贴验证码**。你登录的是这个程序，不是 KT：登录状态由程序保存，KT 什么都不存。
3. 之后 KT 会自己继续：安装包、检查程序、试一次模型。哪一步失败，原因和 **重试** 就写在那里。

那一行显示版本和占用大小；厂商出了新版本时有 **更新**；**移除** 会删掉程序，但保留它的登录状态和设置。这里的生物也有 `bash` 和 `git`。

只要 KT 的通知还在，应用不在前台、屏幕关掉时它也继续工作。没插电时，手机休眠期间工作可能会暂停。如果你的手机把 KT 结束了，关掉对它的省电限制。

## 加入一个对话，或管理整个 KT

你会拿到一小段文字，把它粘贴到你和那个 Agent 的聊天里。之后怎么进行、Agent 能做什么、Codex 要在设置里改什么，见[共生者](symbionts.md)。

## 延伸阅读

- [模型与密钥](models-and-keys.md)：各种订阅，以及其中能给任何生物用的模型。
- [生物](creatures.md)：改变一只生物是什么、做什么。

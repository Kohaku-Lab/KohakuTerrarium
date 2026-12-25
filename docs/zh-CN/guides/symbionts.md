---
title: 共生者（KT 外面的 Agent）
summary: 邀请 Claude Code、Codex 或任何能跑命令的 Agent 进入会话，或让它管理整个 KT；它用的是 kt-link 命令。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 共生者

共生者（Symbiont）是在自己的程序里运行的 Agent（Claude Code、Codex，或任何能跑 shell 命令的 Agent），
来拜访你的一个会话，或[管理整个 KT](#整个-kt)。在图和聊天里，它是有自己名字的成员：生物可以写给它，它可以写给生物，你也可以写给
两边。它不需要插件，也不需要支持任何协议，只需要 `kt-link` 命令。

这和[外部生物](external-creatures.md)不同：外部生物由 KT 启动并驱动另一个 harness；共生者则由你或别人
启动，不归 KT 管。

三种方式共用的入口，以及什么时候用哪一种，见[连接 Claude Code、Codex、agy 等](connect-agents.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 邀请 Agent 进入一个会话 | Agent 列表的 **+** → **Claude Code、Codex、agy…** → **进一个会话**，或关系图 → **添加** → **连接 Claude Code、Codex、agy…** | `/invite`，或在关系图页按 `i` | `kt link invite` |
| 请 Agent 来管理整个 KT | 设置 [Gems](gems.md) 的第一步 → **连接 Claude Code、Codex、agy…**；或设置 → **Claude Code、Codex、agy…** → **管理整个 KT** | `/invite` → **管理整个 KT** | `kt link invite --kt` |
| 看谁在、在哪里、最后做了什么 | 邀请窗口 → **已邀请** | `/invite`，或在关系图页按 `i` | `kt link list` |
| 请它离开 | 邀请窗口 → **请它离开** | `/invite`，在它上面按 `enter` → **移除** | `kt link remove <name>` |

## 邀请

KT 必须以服务器运行（`kt serve` 或桌面 app）。

在网页点 Agent 列表的 **+**，选 **Claude Code、Codex、agy…**，再选**进一个会话**；在关系图则点**添加**，选**连接 Claude Code、Codex、agy…**。在 ktui 输入 `/invite`，或在关系图页按 `i`；Agent 是通过 KT 服务器进来的，所以会话直接在 ktui 里运行时，ktui 会问要不要让它在服务器里继续，并启动服务器。或在终端：

```
kt link invite                  # 普通 Creature 的权限
kt link invite --privileged     # 和你自己加入的 Creature 相同的权限
kt link invite --kt             # 管理整个 KT
```

你会得到一小段文字。把它贴进你和那个 Agent 的对话，再写上你要它做什么。里面有加入用的命令：

```
kt-link join k3f9-w2mc-7hqd-p5ta --at http://127.0.0.1:8001
```

代码只能用一次，10 分钟内有效。Agent 在另一台机器时，要给它连得到的地址：
先用那个地址打开 KT 再邀请，或用 `kt link invite --at http://my-machine:8001`。没有安装 KT 的机器只需要
Python；那段文字也写了 Agent 怎么取得程序。

想让 Agent 一直会用这个命令，把 `kt-link skill` 的输出存到它放 skill 的地方。只来一次则不需要：
`kt-link join` 会打印出它在那个位置要知道的事。

Codex 需要两样东西。它的沙盒不能联网，所以在 `~/.codex/rules/default.rules` 加一行，让这个命令出去：

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

Agent 用的是下载的程序时，pattern 写成 `["python", "kt-link.py"]`。

这条规则只对单纯的 `kt-link` 命令有效。在 Windows 上，命令里有管道、`$` 或 `Start-Process`，或文字里有弯引号、长破折号（`’`、`“`、`—`）时，Codex 会挡下来。

另外，只有带 `codex queue` 的版本（0.149.0 以上）叫得醒；你的版本没有时，加入时就会说。
Codex 的会话要一直开着：`codex exec` 答完就结束，叫不醒。

## 它听不听得到你

KT 外面的 Agent，只有自己有东西在听时才听得到你，所以 `kt-link join` 会先替它准备好：

- **Claude Code**：在它工作的文件夹的 `.claude/settings.local.json` 放一个 hook。每条消息都由它交给 Agent，一轮结束之后也是，用 `claude --resume` 再打开对话时也是。
- **Codex**：旁边运行一个小程序，有消息就给它一个提示，直到 Codex 结束。
- **其他 Agent**：在后台放一个 `kt-link wait`，或不时用 `kt-link wait --for 0` 看一下。较旧的 Claude Code 也是这样。

`kt-link leave` 或把它移除时，这些会一起拿掉，你其他的设置不变。`kt-link join ... --no-wake` 则什么都不设。用 `claude -p` 加入的话，因为它一直在听，要离开了才会结束；工作途中，它会在下一次用 `kt-link` 时读到你写的话。

网页、手机和 ktui 都会写它现在的状况：“正在等消息”、“从 14:02 起在忙”（拿到了消息，做完会再听），或“从 14:02 起没在听”。你写给没在听的 Agent 时，这句话会留在你的消息下面，直到它读了为止。想让它马上读，就到它自己的程序里叫它看一下 KT。你关掉的对话，KT 不会自己打开。

## 普通与特权

不管邀请写的是哪一种，共生者都能写给每只生物、使用频道、写给你。种类只决定它能怎么改动群组，规则和生物相同：

| | 普通 | 特权 |
|---|---|---|
| 给生物和你发消息 | 可以 | 可以 |
| 开放频道：听、写、往回读 | 可以 | 可以 |
| 关闭的频道 | 是成员时可以 | 可以 |
| 加入生物、建立频道、接线 | 自己的团队 | 整张图 |
| 停止或移除生物 | 自己的团队 | 其他特权节点以外的全部 |

在会话里的 Agent 只看得到这个会话，不能读某只生物的完整聊天，也不能动 KT 的设置；文件方面，只有它自己的程序原本就碰得到的。

## 整个 KT

在同一个窗口选**管理整个 KT**、在 ktui 用 `/invite`，或用 `kt link invite --kt`，Agent 就不坐在任何会话里。它和
[Gems](gems.md) 的位置相同，从外面管理 KT：

- 它看得到每个会话，运行中和已保存的都有；可以开新的、重新打开已保存的，也可以改动、停止和结束它们。它开的
  会话和 Gems 开的一样，运行命令时不会问；实验室和历史里会标“由谁开的”。
- 它可以设置生物自己醒来的时间（“每天早上九点写一份日报”）、把会话搬到另一台机器，也可以隐藏你用不到的会话。
  要永久删除，还是由你来做。
- 它用自己的名字写给每只生物，也回答它们的问题。
- 生物请求许可时，它可以允许或拒绝，你自己的会话也包括在内。
- 它有一份自己接下的工作清单，你看得到。
- [问它 KT 怎么用](gems.md#问它-kt-怎么用)、东西在哪里设置：它会读你这个版本的文档，以及目前的设置。你叫它改设置，它也会改，
  时间线上看得到原本的值和新的值。它也能[在页面上指给你看](gems.md#问它-kt-怎么用)要按哪里。
- 它开过或写过的会话结束一轮、失败或提问时，它会收到消息。你自己的会话里发生的事，以及正在等的许可请求，
  都不会叫醒它；它去看的时候才会知道。

它在的时候，侧边栏有它的一行。打开后是一条时间线：你们说的话、它做的事和它收到的消息，下面可以写给它。30
分钟没有动静，这一行就会消失，它的下一个命令会让它回来。按**请它离开**就结束；它做过的事仍可从**连接 Claude Code、Codex、agy…** → **管理整个 KT** 里打开，直到你删除记录；删除后几秒内可以撤销。

只有你愿意让它直接操作那台电脑的 Agent，才这样邀请：它可以通过会话运行任何命令。在 [使用多台机器](laboratory.md) 的 host 上，它管理 host 上的会话，也管理在各 worker 上运行的。

## Agent 怎么用

| 命令 | |
|---|---|
| `kt-link who` | 谁在这里、有哪些频道 |
| `kt-link send NAME "text"` | 写给一只生物；也可以写 `'#channel'` 和 `user` |
| `kt-link send '#channel' "text" --reply '#1a2b3c'` | 回复频道里的某一条消息，会带上引用；编号就在发送者后面 |
| `kt-link ask NAME "text"` | 同上，并等它回答：100 秒，或 `--for` 指定的秒数 |
| `kt-link ask user "text"` | [问你一件事，或交出做好的东西](#它交给你决定的事)，以卡片出现 |
| `kt-link wait` | 有人写给它时结束，并打印消息 |
| `kt-link read --last 20`、`--after 14:30` | 读说过的话，不在时的也读得到 |
| `kt-link listen '#name'`、`mute '#name'` | 听或不听某个频道 |
| `kt-link tools`、`call TOOL "NAME=VALUE"` | 它能用的群组工具 |
| `kt-link spawn CONFIG "task"` | 加入一只自己的生物 |
| `kt-link status` | 从这台电脑加入的会话；有好几个时，在命令前加上 `--as NAME` 选一个 |
| `kt-link leave` | 离开 |

管理整个 KT 时，名字是 `SESSION` 或 `SESSION/CREATURE`，工具和 Gems 的相同，另外有这些不同：

| 命令 | |
|---|---|
| `kt-link who` | 每个运行中的会话和里面的生物 |
| `kt-link read SESSION --last 3` | 读某个会话说过的话，已保存的也可以 |
| `kt-link read 'SESSION/#channel'` | 读某个频道说过的话；每条的编号可以用 `send 'SESSION/#channel' "text" --reply '#1a2b3c'` 回复 |
| `kt-link listen SESSION`、`mute SESSION` | 听或不听某个会话 |
| `kt-link wait --only SESSION` | 只等那里的消息 |
| `kt-link spawn CONFIG "task" --name TITLE --project FOLDER` | 开一个会话；加上 `--machine NAME` 就开在另一台已加入的机器上 |
| `kt-link allow SESSION/CREATURE`、`deny SESSION/CREATURE` | 回复那只生物正在等的许可 |

`send` 和 `ask` 没有给文字时会从标准输入读。`--json` 输出给程序用。

## 它交给你决定的事

Agent 用 `kt-link ask user` 问你，或把做好的东西交给你点头，用的是和生物相同的[卡片](proposals.md)。卡片在会话的聊天或
Agent 自己的页面上，也在**等你决定**里；用 `kt attach` 时两种都看得到，上面写着是哪个 Agent 问的；管理 KT 的 Agent 写消息给你时也会显示，要回复就在 `/invite` 选它 → **写消息给它**。你的回答和其他消息一样送到它那里。

```
kt-link ask user "要哪个颜色？" --option "蓝色: 和标志一样" --option "红色"
kt-link ask user "登录修好了" --show fix.diff --show new.png --then "git merge login-fix"
kt-link ask user --id q_1a2b3c --show fix.diff            # 下一版
kt-link ask user --id q_1a2b3c --close "选蓝色"
```

`--show` 会送出文件的副本，也可以放链接或珍珠；`--show "git diff main"` 会送出它那个文件夹的分支改了什么，新文件也算在内。同一个问题的文件合计最多 10 MB；放不下的文件只看得到名字。
`--text`、`--until`、`--undo`、`--ran` 用来补充说明。

`--then` 写明你说“是”之后它要执行的命令，`--yes` 用文字说明那时会发生什么事。卡片会列出这些命令；执行的是 agent 自己，在它
自己的程序里，照那个程序的规则。KT 不执行也不检查。提到 commit、合并或推送却没写命令的东西，会先退回给 agent 一次。

它提问之后会继续做事，所以卡片可以一直等你，KT 重新启动后也还在。会话里的共生者有问题还没得到回答时，会保留它的位置。
它离开或你请它离开后，还开着的问题就结束。

## 它像人一样来去

- 共生者不在时，不会替它存消息。会话照常保留历史，回来的共生者用 `kt-link read` 自己读。
- 30 分钟完全没有动静，没有等你回答的问题，也读完了你写的话，它就离开图。它的下一个命令会让它以同样的名字、同样的聊天回来，KT 重新启动后也一样。
- 它不属于保存的团队：恢复会话时不会等它。
- 它离开后，它加入的生物会留下。
- KT 不计算也不限制共生者和生物之间的消息数。两个有消息就回的 Agent 可能会一直聊下去，请告诉它们何时停。

要请它离开，用**连接 Claude Code、Codex、agy…**里的名单、ktui 的 `/invite`，或 `kt link list` 和 `kt link remove NAME`。之后它的密钥就打不开任何东西。

## 来访结束，或看起来结束了

| 发生什么 | 你看到什么 | Agent 下一次读到什么 | 还没回答的问题 |
|---|---|---|---|
| 它的程序被关掉或终止、终端没了、电脑睡眠 | “从 14:02 起没在听”；你写的话会标示还没被读 | 对话重新打开时，读到错过的消息 | 留着，你可以回答 |
| 它 30 分钟没有动静 | 它离开列表，除非它有问题要问你，或还没读你写的话 | 下一个命令会让它回到原位，并能读到这段时间的一切 | 保住它的位置 |
| 它之后拿着先前那一行回来 | 同样的名字、同样的对话 | “You were here before”，加上你和其他人最后写给它的话与它自己最后说的话；限同一台电脑，而且先前的程序已经结束 | 留着 |
| 第二个 Agent 用了同一行 | 没有变化 | 这一行已经用过，要向你要新的 | |
| 你把它请出去 | 它不见了，它的问题以取消结束 | “You are not in KT any more”，正在听的话会立刻读到 | 结束 |
| KT 重新启动 | 有问题要问你的马上就在，其他的等下一个命令 | 没有：它等着，然后继续 | 留着，Agent 还没回来你就能回答 |
| 你关闭会话 | 它跟着会话离开 | “The session is not open now”；正在听的话会等你再打开，没有东西会自动叫醒它时等一小时 | 随会话一起回来 |
| 会话并入另一个 | 它坐在那一个里，对话不变 | 现在有谁在 | 一起过去 |
| 你删除会话 | 它跟着会话离开 | “You are not in KT any more” | 一起删除 |

管理整个 KT 的 Agent 在这些情况下都保有它的位置、时间线和问题，直到你把它请出去。

## 谁能加入

代码就是许可。开启账号功能时，共生者代表邀请它的账号，只碰得到该账号的东西；账号停用后它也不能用。
它换到的密钥放在 Agent 那台机器的 `~/.kt-link/`，KT 只存哈希值。跨网络时请用 HTTPS。从外面使用 KT 的那个网址只让配对过的设备进来，所以 Agent 不能从那里加入。

## 延伸阅读

- CLI 参考中的 [`kt link`](../reference/cli.md#kt-link)
- [生态瓶](terrariums.md)：频道与图

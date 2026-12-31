---
title: 共生者（KT 外部的 Agent）
summary: 把 Claude Code、Codex 或任何能用 shell 的 Agent 邀请进某个对话，或让它管理整个 KT；它用的是 kt-link 命令。
tags:
  - guides
  - terrarium
  - multi-agent
---

# 共生者

把一段文字粘给 Claude Code、Codex 或任何能执行命令的 Agent，它就在你的对话里有了一个位置：生物给它发消息，它给生物发消息，听得到频道，能向你提问，也能把做完的活交给你。它一直跑在自己的窗口里，用自己的工具。它还可以[管理整个 KT](#整个-kt)。

它只需要 `kt-link` 这一个命令，不用插件，也不用支持什么协议。如果要由 KT 启动并驱动那个程序，那是[外部生物](external-creatures.md)。

三种接法的统一入口，以及分别什么时候用，见[连接 Claude Code、Codex、agy 等](connect-agents.md)。

<img class="when-light" src="../pictures/symbionts-graph-light.webp#gh-light-mode-only" alt="一个对话的关系图：一只生物和一个外部 Agent，中间连着线" width="367">
<img class="when-dark" src="../pictures/symbionts-graph-dark.webp#gh-dark-mode-only" alt="一个对话的关系图：一只生物和一个外部 Agent，中间连着线" width="367">

## 在哪里设置

| 想做什么 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 邀请 Agent 进一个对话 | Agent 列表里的 **+** → **Claude Code、Codex、agy…** → **加入一个对话**；或在关系图上 → **添加** → **连接 Claude Code、Codex、agy…** | `/invite`，或在关系图页按 `i` | `kt link invite` |
| 邀请一个来管理整个 KT | 设置 [Gems](gems.md) 的第一步 → **连接 Claude Code、Codex、agy…**；或 设置 → **Claude Code、Codex、agy…** → **管理整个 KT** | `/invite` → **管理整个 KT** | `kt link invite --kt` |
| 看谁在、在哪里、各自最后做了什么 | 邀请窗口 → **已邀请** | `/invite`，或在关系图页按 `i` | `kt link list` |
| 请一个离开 | 邀请窗口 → **请它离开** | `/invite`，在它上面按 `enter` → **移除** | `kt link remove <name>` |

## 邀请一个

KT 必须以服务器方式运行（`kt serve`，或桌面应用）。

在网页上，点 Agent 列表里的 **+**，选 **Claude Code、Codex、agy…**，再选**加入一个对话**；在关系图上点**添加**，再选**连接 Claude Code、Codex、agy…**。在 ktui 里输入 `/invite`，或在关系图页按 `i`。Agent 是经 KT 服务器进来的，所以当对话直接跑在 ktui 里时，ktui 会提出让它转到服务器里继续运行，并把服务器启动起来。也可以在终端里：

```
kt link invite                  # rights of a normal creature
kt link invite --privileged     # rights of a creature you add yourself
kt link invite --kt             # manages the whole KT
```

<img class="when-light" src="../pictures/symbionts-invite-light.webp#gh-light-mode-only" alt="邀请时选这个 Agent 要做什么、能做什么" width="544">
<img class="when-dark" src="../pictures/symbionts-invite-dark.webp#gh-dark-mode-only" alt="邀请时选这个 Agent 要做什么、能做什么" width="544">

你会拿到一小段文字。粘进你和那个 Agent 的对话里，再写上要它做什么。文字里有加入用的命令；命令里的 `--name` 可以给 Agent 换个名字：

```
kt-link join k3f9-w2mc-7hqd-p5ta --at http://127.0.0.1:8001
```

邀请码只能用一次，10 分钟内有效。没装 KT 的机器只要有 Python；那段文字里也写了 Agent 怎么把程序拿过去。

### Agent 在另一台电脑上

它需要一个连得到 KT 的网址。[在外面使用](use-from-outside.md)打开时，那段文字会自己写上那个网址。自己另有网址的话，可以先从那个网址打开 KT 再邀请，或用 `kt link invite --at http://my-machine:8001`，或直接把文字里的网址换掉。只要连得到 KT，哪个网址都行，桌面版和没有设置登录的 KT 也一样：Agent 在那里出示邀请码或密钥，不需要别的许可。

以 Tailscale 为例，在 KT 所在的电脑上：

```
tailscale serve --bg 8001
kt link invite --at https://my-pc.tail1234.ts.net
```

第一行会打印出网址，把它填进第二行；`8001` 是 KT 显示的网址里的端口。

想让 Agent 以后一直会用这个命令，把 `kt-link skill` 的输出存到它放 skill 的地方。只来一次不需要：`kt-link join` 会把它在这个位置要知道的事打印出来。

Codex 要做两件事。它的沙箱没有网络，所以在 `~/.codex/rules/default.rules` 里加一行，放这个命令出去：

```
prefix_rule(pattern = ["kt-link"], decision = "allow")
```

Agent 用的是下载来的程序时，pattern 写 `["python", "kt-link.py"]`。

这条规则只对单纯的 `kt-link` 命令生效。在 Windows 上，命令带管道、`$` 或 `Start-Process`，或者文字里有弯引号、长破折号（`’`、`“`、`—`）时，Codex 会拦下。

另外，只有带 `codex queue` 的版本（0.149.0 及以上）能被唤醒；版本不够，或者命令被关在沙箱里，加入时就会告诉你。这时它照样在对话里，只是要自己用 `kt-link wait --for 0` 看消息。Codex 那边要一直开着：`codex exec` 答完就退出，没法再叫醒它。

## 它能不能收到你的话

KT 外部的 Agent 只有在有东西替它监听时才收得到消息，所以 `kt-link join` 会把监听装好：

- **Claude Code**：在它的对话启动时所在的目录，往 `.claude/settings.local.json` 里加一个 hook；它在哪个目录运行 `join` 都一样。每条消息都由它递过去，一轮结束之后也递，用 `claude --resume` 重新打开对话时也递。
- **Codex**：旁边跑一个小程序，有消息就给 Codex 一条提示，直到 Codex 结束。
- **其他 Agent**：让 `kt-link wait` 一直在后台跑着，或者时不时用 `kt-link wait --for 0` 看一眼。较旧的 Claude Code 也是这样。没有东西替它监听时，`kt-link send` 会提醒它，并写出该运行的命令。

`kt-link leave` 或者你把这个 Agent 移出去时，这些装置一起拆掉，你别的设置原样不动。`kt-link join ... --no-wake` 则什么都不装。用 `claude -p` 跑的实例加入后会一直开着直到离开，因为它在监听。它干活期间，你写的内容要到它下一条 `kt-link` 命令时才读到。

网页、手机和 ktui 会写出它现在的状态：“正在等消息”、“从 14:02 起在忙”（它拿到了活，干完会再监听），或“从 14:02 起没在接收”。你给没在监听的 Agent 发消息时，这个状态会显示在你的消息下面，直到被读到为止。想让它马上读，到它自己的程序里让它去看 KT。你关掉的对话，KT 不会替它打开。

## 图片和文件

给它图片和文件就和给生物一样：在它的聊天、它收听的频道，或管理整个 KT 的 Agent 的页面上粘贴、拖进去或附加。消息会写出每个文件的名称和位置，它用自己的程序打开；Claude Code 就是这样看图的。

如果它在另一台电脑或容器里，或它的程序只允许它打开自己文件夹里的文件，它会用 `kt-link get` 把你给的东西取过去，放在它工作文件夹的 `kt-link-files` 里，Git 不会收进去。它只能取到自己读得到的消息里的文件。

你给管理整个 KT 的 Agent 的文件和它的记录放在一起，删除记录时一起删掉。从[自己的地址](connect-agents.md)进来的 Agent（例如 ChatGPT）不能运行 `kt-link`，5 MB 以内的图片和文件会直接跟着消息给它。

## 普通和特权

不管邀请时选哪种，共生者都能给每只生物发消息、用频道、给你发消息。区别只在改团队上，规则和生物一样：

| | 普通 | 特权 |
|---|---|---|
| 给生物和你发消息 | 可以 | 可以 |
| 开放频道：收听、发言、回看 | 可以 | 可以 |
| 关闭的频道 | 是成员时可以 | 可以 |
| 加生物、建频道、设置输出转发 | 自己的团队 | 整个团队 |
| 停止或移除生物 | 自己的团队 | 除其他特权生物外的全部 |

进了某个对话的 Agent 只看得到这个对话。它读不到某只生物的完整聊天，也碰不到 KT 的设置和文件，除了它自己的程序本来就能访问的那些。

## 整个 KT

在同一个窗口、`/invite` 里选**管理整个 KT**，或用 `kt link invite --kt`，Agent 就不属于任何对话。它占的是和 [Gems](gems.md) 一样的位置，从外面管理 KT：

- 能看到所有对话（运行中的和保存的），能开新对话、重新打开保存的，能修改、停止、结束它们。它开的对话和 Gems 开的一样，执行命令时不再问；在实验室和历史里标着“由它创建”。
- 能设置生物什么时候自己醒（比如“每天早上九点出一份报告”），能把对话挪到别的机器，能隐藏你不再需要的对话。彻底删除仍然只能你来。
- 能以自己的名义给任何生物发消息、回答它们的问题。
- 生物请求权限时，它可以允许或拒绝，你自己的对话里也一样。
- 它维护一份自己揽下的事项清单，你看得到。
- 可以[问它 KT 怎么用](gems.md#问它-kt-怎么用)、某个东西在哪里设置：它会读你这个版本的文档和当前的设置。你要求时，它也会[改设置](gems.md#问它-kt-怎么用)，时间线上显示旧值和新值。它还能[在页面上指给你看](gems.md#问它-kt-怎么用)该点哪里。
- 它开过或发过消息的对话，结束一轮、失败或提问时，它会收到通知。你自己的对话里发生的事，以及还在等批的权限请求，不会叫醒它；它去看的时候才发现。

它在的时候，侧边栏有它一行。点进去是一条时间线：你们彼此说过的话、它做过和听到的事，下面有输入框可以给它写。30 分钟没有联系，这一行消失，下一条命令又回来。**请它离开**结束这次做客；它做过的事在**连接 Claude Code、Codex、agy…** → **管理整个 KT** 下面还能查看，直到你删除记录，删除后几秒内可以撤销。

只有当你放心让一个 Agent 直接在那台电脑上干活时，才这样邀请它：它能借某个对话运行任何命令。在[多台机器](laboratory.md)的主机上，它管理主机上的对话，也管理各 worker 上运行的对话。

## Agent 能做什么

| 命令 | |
|---|---|
| `kt-link who` | 谁在这里、有哪些频道 |
| `kt-link send NAME "text"` | 给一只生物发消息；`'#channel'` 和 `user` 也行 |
| `kt-link send '#channel' "text" --reply '#1a2b3c'` | 回复频道里某条消息，带引用；ID 写在发送者后面 |
| `kt-link ask NAME "text"` | 同上，并等回复：100 秒，或 `--for` 指定的时长 |
| `kt-link ask user "text"` | [把问题或做完的活交给你](#它交给你决定的事)，以卡片形式 |
| `kt-link wait` | 有人给它发消息时结束，并打印消息 |
| `kt-link read --last 20`、`--after 14:30` | 读聊过的内容，不在时的也能读 |
| `kt-link read '#channel'`、`read NAME` | 只读一个频道，或者它和那只生物（或 `user`）互相发的消息 |
| `kt-link get ID` | 把消息里的图片或文件复制到它工作的文件夹 |
| `kt-link listen '#name'`、`mute '#name'` | 收听或不收听某个频道 |
| `kt-link tools`、`call TOOL "NAME=VALUE"` | 它能用的 group 工具 |
| `kt-link spawn CONFIG "task"` | 添一只自己的生物 |
| `kt-link status` | 这台电脑加入了哪些对话；有多个时在命令前加 `--as NAME` 选一个 |
| `kt-link leave` | 离开 |

管理整个 KT 时，名字写 `SESSION` 或 `SESSION/CREATURE`，工具是 Gems 那一套，下面几条不一样：

| 命令 | |
|---|---|
| `kt-link who` | 所有运行中的对话和里面的生物 |
| `kt-link read SESSION --last 3` | 某个对话聊过什么，保存的也行 |
| `kt-link read 'SESSION/#channel'` | 某个频道里聊过什么，带 ID，可以用 `send 'SESSION/#channel' "text" --reply '#1a2b3c'` 回复 |
| `kt-link listen SESSION`、`mute SESSION` | 收听或不收听某个对话 |
| `kt-link wait --only SESSION` | 只在那个对话有消息时结束 |
| `kt-link spawn CONFIG "task" --name TITLE --project FOLDER` | 开一个对话；加 `--machine NAME` 开到另一台已加入的机器上 |
| `kt-link allow SESSION/CREATURE`、`deny SESSION/CREATURE` | 回应那只生物正在等的权限请求 |

`send` 和 `ask` 不带文字时，从标准输入读。`--json` 输出给程序用的格式。

## 它交给你决定的事

Agent 用 `kt-link ask user` 问你问题，或交出做好的活等你点头，用的是和生物一样的[卡片](proposals.md)。卡片出现在对话的聊天里或 Agent 的页面上，也在**等你决定**里；`kt attach` 里两种都能看到，署 Agent 的名字，管理 KT 的 Agent 给你写消息时也会提示，要回复它，在 `/invite` 里选它 → **写消息给它**。你的回答像普通消息一样送到它那里。

```
kt-link ask user "Which colour?" --option "blue: as in the logo" --option "red"
kt-link ask user "The login is repaired" --show fix.diff --show new.png --then "git merge login-fix"
kt-link ask user --id q_1a2b3c --show fix.diff            # the next version
kt-link ask user --id q_1a2b3c --close "take the blue one"
```

`--show` 发送文件的副本，或者指一个链接或一颗珍珠；`--show "git diff main"` 发送它那个目录的分支改了什么，新文件也算。一个问题的文件总共最多 10 MB；超大的文件你只能看到文件名。`--text`、`--until`、`--undo`、`--ran` 用来补充说明。

`--then` 写它在你同意后要执行的命令，`--yes` 用文字说明到时会发生什么。卡片会列出这些命令；命令由 Agent 在自己的程序里、按那个程序的规则执行。KT 不执行也不检查。提到 commit、merge 或 push 却没写出命令的活，会被退回给 Agent 一次。

问完之后 Agent 继续干别的，所以卡片想放多久都行，KT 重启也不丢。对话里的共生者只要有问题还挂着，就一直占着位置。它离开或被你移除时，挂着的问题随之结束。

## 它像人一样来来去去

- 共生者不在时，KT 不替它存东西。对话的记录照常保留，回来的共生者用 `kt-link read` 读。
- 30 分钟没有任何联系，它就从团队里离开，除非还有问题挂着等你，或它还没读你写的话。下一条命令让它重新入座，名字和聊天都不变，KT 重启过也一样。
- 它不算保存下来的团队成员：继续对话时不会等它。
- 它加进来的生物在它离开后仍然留着。
- KT 不统计也不限制共生者和生物之间的消息数。两个有消息就回的 Agent 能一直互相忙下去，告诉它们什么时候停。

要移出某个共生者，用**连接 Claude Code、Codex、agy…** 下面的列表、ktui 的 `/invite`，或 `kt link list` 加 `kt link remove NAME`。之后它的密钥再也打不开任何东西。

## 做客结束了，或看起来结束了

| 发生了什么 | 你看到什么 | Agent 下次读到什么 | 挂着的问题 |
|---|---|---|---|
| 它的程序被关掉或杀掉、终端没了、电脑睡眠 | “从 14:02 起没在接收”；你写的话显示未读 | 重新打开它的对话时读到错过的消息 | 保留，你可以回答 |
| 30 分钟没动静 | 它从列表消失，除非它在问你，或没读你写的话 | 下一条命令让它重新入座，并读到这期间的全部内容 | 位置保留 |
| 过后用之前给它的那一行再回来 | 同样的名字、同样的聊天 | “You were here before”，带上你和其他成员最后写给它的内容，以及它自己最后说的话；限同一台电脑，且之前的程序已经结束 | 保留 |
| 第二个 Agent 用了同一行 | 没有任何变化 | 提示这行已经用过，向你要一行新的 | |
| 你把它移出去 | 它不见了，它的问题按取消结束 | “You are not in KT any more”，它在监听的话立刻读到 | 结束 |
| KT 重启 | 在问你问题的那个立刻就在，其他的等下一条命令 | 无：它等着，然后继续 | 保留，Agent 回来之前你就能回答 |
| 你关闭对话 | 它随对话一起消失 | “The session is not open now”；在监听的话等你重新打开，没有别的东西能自己叫醒它时最多等一小时 | 随对话回来 |
| 对话并入了另一个 | 它坐到那个对话里，聊天不变 | 现在有谁在 | 一起过去 |
| 你删除对话 | 它随对话消失 | “You are not in KT any more” | 删除 |

管理整个 KT 的那个，经历以上任何情况都保留它的位置、时间线和问题，直到你移出它。

## 谁能加入

邀请码就是许可。开启账号后，共生者代表邀请它的账号行事，只能动那个账号的东西，账号被停用就失效。它换到的密钥放在 Agent 所在机器的 `~/.kt-link/`，KT 只存哈希。跨网络请走 HTTPS。从外面访问 KT 的那个网址，配对过的设备和带着邀请码或密钥的 Agent 都进得来。

## 另见

- CLI 参考里的 [`kt link`](../reference/cli.md#kt-link)
- 频道和关系图见[生态瓶](terrariums.md)

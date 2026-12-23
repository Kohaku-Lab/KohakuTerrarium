---
title: Gem
summary: 照看你整个 KohakuTerrarium 的生物。它自己醒来、开启并检查会话、记着自己的清单，并把结果告诉你。
tags:
  - guides
  - gems
---

# Gem

Gem 是照看你整个 KohakuTerrarium 的生物，而不是只在一个会话里。它自己醒来，看看发生了
什么，把较大的工作交给新的会话，检查结果，并告诉你值得知道的事。没有事做时它什么也不做：
一整周只有两三条消息是正常的。

```bash
kt gem new Ruby --for "整理我的项目"
kt gem list
kt gem open Ruby
```

Gem 看得到你 KT 里的每个会话和每个项目，以后新增的也是，这台电脑上任何地方的文件它都能读，
不需要指定文件夹。想让它先看某个地方，可以请它特别留意：`--folder ~/code/project`，或它页面上的
**特别留意**；其他的它一样看得到。启用账户时，Gem 看得到的是自己账户的会话，以及那个账户能打开的文件。

Gem 住在 KT server 里（`kt serve`、`kt web` 或桌面应用）。server 停了它就停；再次启动时
它会继续，中间错过的时间合成一次醒来，并告诉它晚了多久。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 设置一只 Gem | 侧边栏的 **Gem** 那一行 → **设置一只** | | `kt gem new <name> --for "<what>"` |
| 看它的日记与清单 | 它那一行 → **日记**、**清单** | | `kt gem diary <name>`、`kt gem work <name>` |
| 和它聊天 | 它那一行 → **聊天** | | `kt gem open <name>` |
| 叫醒它，或让它今天休息 | 它那一行 → **现在醒来**、**今天休息** | | `kt gem wake <name>`、`kt gem rest <name>` |
| 改模型、节奏、时间或安静时段 | 它那一行 → **设置** | | `kt gem set <name> <key>=<value>` |
| 从聊天软件联系它 | 它那一行 → **设置** → **聊天软件** | | `kt gem connect <name>`、`kt gem chat <name>` |
| 移除 | 它那一行 → **设置** → **移除** | | `kt gem remove <name>` |

## 什么时候醒来

永远有下一次，最晚在第二天。节奏决定平常的时间：

| 节奏 | 平常的时间 |
|---|---|
| `day`（默认） | 早上与晚上：计划一天，收尾一天。 |
| `patrol` | 09:00、13:00、17:00、21:00。 |
| `steady` | 早上与晚上；清单上有未完成项目时大约每小时一次。 |

另外在这些时候也会醒来：

- 它开启的、或选择关注的会话结束回合、失败或提问；
- 清单上某一项到时间，或它自己选的时间到了；
- 你在它的清单上加了一件事：大约一分钟后醒来，连续加好几件也只醒一次。休息中则等休息结束才看；
- 有生物写消息给它。每只生物都能在 `group_status` 看到 Gem，用 `group_send` 写给它；
- 你叫醒它。

你自己开的会话不会叫醒它。醒来失败时（例如连不上模型），会在 5、30、120 分钟后再试，之后
照平常的时间。

`kt gem rest Ruby` 会中断它与它开启的会话正在做的事，让它睡到第二天早上。

## 它能做什么

Gem 有六个针对整个 KT 的工具：`kt_look`（什么在运行、什么已保存、谁在等回答、文档与设置、用了多少 token）、`kt_start`
（开启或继续会话）、`kt_send`（写给生物、频道或你）、`kt_change`（中断、停止、结束、改名、
加入生物、频道与接线）、`kt_set`（照你说的改设置）、`kt_work`（它的清单与下一次时间）。此外还有它所用的生物本来的工具。

Gem 的任何事都不会等你。它自己的会话与它开启的会话都关闭工具批准；你在其中一个开启
`permgate` 插件的话，就保持开启。30 分钟没有回答的问题会关闭，由生物自己决定。你自己的
会话里的批准仍由你决定：Gem 看不到，也不会回答。

它自己想到的修改放在分支 `gem/<name>`。这是提示词里的指示，不是强制的限制。

## 问它 KT 怎么用

“怎么加一个模型？”“为什么每件事都先问我？”“想用手机操作”：Gem 会查你这个版本的文档，看目前是怎么设置的，
再一起回答你。需要你设置的地方，它会给一个链接，点了就打开那个设置；在 ktui 和聊天软件里则说出位置。密钥、令牌与密码，
它只知道有没有设置。

叫它改设置，它就会改：主题、语言、缩放、通知、默认模型、压缩用的模型、谁写摘要、日志保留多久、工具与插件的选项、改东西前先询问、
一个团队可以有几只生物、套件，以及 MCP 服务器。打开着的页面和 ktui 几秒内就跟着变。它会告诉你原本是什么、现在是什么、
怎么改回来，日记里也留着前后两个值。开了账号时，它能改的就是你自己在页面上能改的。密钥、登录、从外面使用、账号，
以及 KT 里的机器由你自己设置，这些它会给你链接。

管理整个 KT 的[外部 Agent](symbionts.md#整个-kt)也一样。

## 它怎么告诉你

Gem 得到的结果一定写在日记里。KT 开着或留在系统托盘时，允许通知的每台设备也会跳出通知，
点一下就打开这只 Gem。安静时间内的结果等时间过了才通知。这两项在设置的最后一步和 Gem 的
设置里，聊天软件也在同一处。

在安装版的桌面应用里，只要住着 Gem，关闭窗口后 KT 就会留在系统托盘。设置 Gem 时也可以选择电脑开机时一起启动 KT；之后在[设置 → 桌面应用](desktop-app.md)的**登录时启动**更改。

用 `kt app` 时，关闭窗口后 KT 会继续运行，但没有托盘图标。再运行一次 `kt app` 就能打开它；要结束它，按 Gem 设置里的**退出 KT**，或运行 `kt app --quit`。

## 在 Discord 里

可以在 Discord 里和 Gem 说话，用的是你自己的机器人。Discord 支持由 `kt-biome`
提供（`kt install @kt-biome`）。

```
kt gem connect Ruby
```

1. 打开 [Discord 的机器人页面](https://discord.com/developers/applications)，登录后按
   **New Application**。这里取的名字就是大家看到的名字。
2. 在左侧选 **Bot**，按 **Reset Token**，再按 **Copy**。
3. 把 token 贴进 KT。它存在 KT 的密钥库里；KT 会替机器人打开“Message Content Intent”，
   这样它才读得到你写的内容。
4. 打开 KT 显示的邀请链接，把机器人加进你的服务器。只有你一个人的服务器也可以。
5. 在 Discord 里写给机器人：私信，或在频道里写 `@Ruby 你好`。

你在哪个频道或私信里做了第 5 步，那里就成为一个**地点**。地点有两种，KT 会先选比较可能的
那一种，你可以改：

- `mine`：只给你。整段对话都会出现在那里，你在 KT 里写给 Gem 的话也会以你的名字出现。
  Gem 自己醒来时做的事留在日记里；它的结果在该响铃的时间送到。
- `group`：别人也看得到。你们的对话绝不会出现在那里。Gem 会读那里的消息，想说话时才说。

你在每个地点都会被听到；别人只有在你加入之后才会，在群组里也可以让所有人都被听到。没有被
听到的人不会得到回答。

```
kt gem chat Ruby                                 # 有哪些地点，谁会被听到
kt gem chat Ruby --place work --hear Eve         # Eve 在那里写过，让它听 Eve 的
kt gem chat Ruby --place work --everybody on
kt gem chat Ruby --place ruby --kind mine
kt gem chat Ruby --place work --collect 30       # 等 30 秒，看还有没有话
kt gem chat Ruby --place work --typing off
kt gem chat Ruby --disconnect Rubybot            # 移除机器人与它的 token
```

接连写来的几条消息会一起回答。在 `mine` 的地点，Gem 等到 2 秒内没有新消息为止，你还在输入时会等
久一点；群组则收集 10 秒。Gem 一开始处理，应用里就会显示它正在输入；在群组里只有有人对它说话时
才显示。

KT 关着时你写的话，启动后会读到。模型连不上时，机器人只说一次，恢复后马上回答。Gem 做的图片
会跟着回答一起送出，文件最大 10 MB。其他聊天应用可以由扩展包加入，见
[自定义模块](custom-modules.md#聊天应用)。

## 在 Telegram 里

Telegram 支持也由 `kt-biome` 提供。连接由你的电脑向外建立，不需要公开的地址。

```
kt gem connect Ruby --app telegram
```

1. 在 Telegram 打开 [@BotFather](https://t.me/BotFather)，发送 `/newbot`，回答它的两个
   问题：名字，以及以 `bot` 结尾的用户名。
2. 复制它给你的 token，贴进 KT。KT 会替机器人关闭“Group Privacy”，这样它才读得到你把它
   加进去的群组。
3. 打开 KT 显示的链接，按 **Start**。KT 由此知道机器人是你的，并连上你的私聊。
4. 要用在群组里，就打开第二个链接并选择群组。群组里的每个话题是一个单独的地点。

地点、谁会被听到、`kt gem chat` 都和 Discord 一样。不同的是：

- 你在 KT 里写给 Gem 的话，由机器人以引用的形式发出，上面是你的名字。
- Telegram 不告诉机器人有人正在输入，也不让它回头查看：发送回答时如果断线，同一条可能会
  出现两次。
- KT 关着时你写的话，Telegram 会保留 24 小时。
- Gem 可以发送最大 50 MB 的文件，读取最大 20 MB 的文件。
- 一个机器人只能有一个读取者。请用没有被其他程序使用的机器人。

## 设置

`kt gem set Ruby rhythm=patrol quiet_from=23:00`。除了 `name`、`purpose`、`looks_after`（特别留意的文件夹）、
`creature`、`model` 之外：

| 设置 | 默认 | 意义 |
|---|---|---|
| `rhythm` | `day` | 见上。 |
| `slots` | 节奏的时间 | 平常的时间，例如 `09:00,21:00`。 |
| `timezone` | 这台电脑的 | IANA 名称。 |
| `steady_minutes` | 60 | `steady` 两次醒来的间隔。 |
| `own_ideas` | `branch` | `in_place`：自己想到的修改可以直接进项目。 |
| `worker` | 通用生物 | 开启会话而没有指定生物时使用。 |
| `app_notices` | `on` | `off`：不跳出应用的通知，只用聊天软件。 |
| `quiet_from`、`quiet_to` | `22:00`、`08:00` | 这段时间结果不响铃。两个时间相同就没有安静时间。 |
| `unanswered_minutes` | 30 | 未回答的问题多久后关闭；0 表示一直开着。 |
| `collect_seconds` | 10 | 收集一个会话的消息多久才醒来。 |
| `calm_wakes_per_hour` | 6 | 同一个会话一小时内叫醒它达到这个次数后，间隔每次加倍， |
| `longest_collect_seconds` | 300 | 最多到这里。 |
| `merge_minutes` | 15 | 相隔这么近的时间合成一次醒来。 |
| `retry_minutes` | `5,30,120` | 醒来失败后的间隔。 |
| `longest_turn_hours` | 12 | 更久的回合会被停止并重试。 |
| `unopened_results` | 3 | 未读结果达到这个数量后，新的等到晚上。 |
| `keep_done_days` | 14 | 完成的项目在清单上保留多久。 |
| `quote_chars` | 600 | 醒来时读到会话回答的多少字。 |

## 存在哪里

一个 Gem 是会话旁边的文件夹 `gems/<id>/`：`gem.json`（描述、设置、状态）、清单、结果与
日记。它的对话是普通的会话，在历史里带有 Gem 的标记。`kt gem remove` 删除文件夹，所有会话都留着。

开启账号时，每个账号有自己的 Gem。在 [laboratory](laboratory.md) 的 host 上，它们住在 host，
照看那里的会话，不照看 worker 的会话。

## 另见

- [`kt gem`](../reference/cli.md#gemkt-gem)
- [HTTP API](../reference/http.md#gem)

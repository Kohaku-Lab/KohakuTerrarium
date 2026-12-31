---
title: 页面、ktui 和 kt 里的同一件事
summary: "每件要做的事，在页面上、终端界面里和命令行里各在哪里。"
tags:
  - guides
  - cli
  - ktui
  - desktop
  - reference
---

# 页面、ktui 和 kt 里的同一件事

三处里熟悉任何一处，都能在这里找到另外两处的对应做法。**页面**指网页和桌面应用，**ktui** 是 `kt` 打开的[终端界面](ktui.md)，最后一列是在终端或脚本里用的命令。空着的格子表示这条路上没有。在 ktui 里按 `ctrl+k` 再输入一个词，能找到所有命令和设置；只有页面上有的项目在那里标着 `↗`，选它就打开页面。

## 对话

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 启动一只生物或一个团队 | **新对话** | 启动界面；对话里用 `/new` | `kt run <creature>`、`kt ui <creature>` |
| 接着做保存过的对话 | **历史** → **继续** | 启动界面、`/resume` | `kt resume`、`kt resume --last` |
| 加入正在服务器里运行的对话 | 打开它 | 启动界面 | `kt attach` |
| 重命名、置顶、归档、删除、恢复删掉的 | 对话的 `···` | 启动界面里按 `→`、`/sessions`、`/rename`、`/deleted` | |
| 搜索说过的话 | **历史** 里的搜索、`Ctrl+K`；单个对话里 **查看** → **搜索** | 启动界面、`/resume` | `kt history search <session> <words>` |
| 让对话能按语义搜索 | **历史** → **查看** → **搜索** → **建立向量索引** | | `kt history index <session>` |
| 重建全文索引 | | | `kt history rebuild <session>` |
| 从更早的某一点接着做 | 回答下面的分支按钮 | `ctrl+↑` 选到它；`/fork` | |
| 存成文件 | `···` → **导出为记录文件** | `/export` | |
| 发一份副本给另一个账号 | **发一份副本给…** | `/give` | `kt admin users give` |
| 交给它一个任务，做完就结束 | | | `kt run --task`、`kt resume <session> --task` |

## 在对话里

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 换模型 | 输入框旁的模型名 | `/model` | `--llm` |
| 回答提问或请求 | 聊天里的卡片、**等你决定** | `F2`，`alt+j` 看下一个 | |
| 停下 | **停止** | 按两次 `esc` | `ctrl+c` |
| 让生物改东西前先问，或直接做 | 模型旁边 | 关系图页上按 `b` | |
| 开关工具或插件 | 对话的**设置** → **工具与插件** | 设置页（`alt+5`）、`/plugin`、`/module` | |
| 添加生物和频道，把它们连起来 | **关系图** | 关系图页（`alt+2`） | `--add`、`--channel` |
| 让生物分化成两只 | 它的菜单 → **分化成两只…** | 关系图页上按 `d`、`/bud` | |
| 看什么在运行，停掉其中一样 | 聊天、**状态** | 工作页（`alt+3`） | |
| 朝一个目标干活 | `/goal`、**Drive** | `/goal`、工作页 | 保存过的对话用 `kt drive` |
| 在服务器或容器里干活 | **它在哪里干活** | `/at` | `kt run --at <place>` |
| 看日志、事件、系统提示词、工具调用 | **调试** | 调试页（`alt+4`） | `kt serve logs` |
| 终端、文件、Git 改动、屏幕、画布 | 聊天旁边 | `!` 执行命令；`/pearls` 读做出来的东西 | |

## 生物、Agent 和扩展包

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 培养或修改自己的生物 | **Studio** | `/studio` | |
| 设置 Gems 并和它聊天 | 侧边栏的 **Gems** | `/gems` | `kt gems` |
| 接入 Claude Code、Codex、agy 或别的 Agent | Agent 列表里的 **+** → **Claude Code、Codex、agy…** | `/invite`、关系图页上按 `i` | `kt link add`、`kt link invite`、`kt link list`、`kt link remove` |
| 找扩展包、安装包 | **资源库** → **浏览**、**从来源安装** | `/setup` 安装推荐的那些 | `kt marketplace search`、`kt install` |
| 看装了哪些 | **资源库** → **已安装** | 设置 → **扩展包** | `kt list`、`kt info` |
| 更新、卸载 | **资源库** → **已安装** | | `kt update`、`kt uninstall` |
| 改扩展包里的文件 | **资源库** → **已安装** → 铅笔按钮 | | `kt edit` |
| 看各个扩展包带来的工具、插件和模型 | **资源库** → **模块** | `ctrl+k` | `kt extension list`、`kt extension info` |
| 选市场 | **资源库** → **市场来源** | | `kt marketplace list`、`add`、`remove`、`reset`、`refresh` |
| 开始做一个扩展包、检查一个扩展包 | **Studio** 把你做好的东西打成扩展包 | | `kt extension new`、`kt validate` |

## 模型、密钥和设置

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 连接第一个模型 | 第一页，或 设置 → **供应商** | `/setup` | `kt setup` |
| 登录订阅 | 设置 → **供应商** | `/login <provider>` | `kt login <provider>` |
| 添加、修改、删除供应商或密钥 | 设置 → **供应商** | `ctrl+k` → **供应商** | `kt config provider`、`kt config key` |
| 添加模型、选默认模型 | 设置 → **模型** | `ctrl+k` → **默认模型** | `kt model list`、`kt model default <name>`、`kt config llm` |
| 压缩和画图用的模型 | 设置 → **模型** | `ctrl+k` → **压缩用的模型**、**画图用的默认模型** | `kt config compaction`、`kt config pictures` |
| 把你说的话转成文字的模型 | 设置 → **模型**、**语音** | | `kt config voice` |
| 服务没响应时 KT 再问多久 | 设置 → **供应商** | `ctrl+k` → **等待并重试** | `kt config provider outage` |
| MCP 服务器 | 设置 → **MCP 服务器** | `ctrl+k` → **MCP 服务器** | `kt config mcp`、`kt mcp list`、`kt mcp logout` |
| 整个 KT 里改东西前先问 | 设置 → **行为** | `ctrl+k` → **改东西前先问我** | `kt setup --approvals ask` 或 `free` |
| 一只生物最多能添加几只生物 | 设置 → **行为** | `ctrl+k` → **帮手生物** | `kt config spawn` |
| 频道消息什么时候读 | 设置 → **行为** | `ctrl+k` → **频道消息**；关系图页上按 `e` | `kt config attention` |
| 有哪几种 Drive | 设置 → **行为** → **高级** → **Drive** | | `kt config drive` |
| 让生物放在自己的进程里 | 设置 → **行为** → **高级** → **生物在哪里运行** | `ctrl+k` → **生物放在自己的进程里** | `kt config node` |
| 日志文件、下载来源 | 设置 → **文件**、**版本与更新** | `ctrl+k` → **日志文件**、**下载来源** | `kt config logs`、`kt config downloads` |
| 主题、语言 | 设置 → **外观** | `/theme`；`ctrl+k` → **外观** | |
| 查看和编辑配置文件 | 设置 → **文件** | | `kt config show`、`path`、`edit` |
| 文件夹搬走后告诉 KT 现在在哪 | | | `kt config moved` |

## 费用、空间和状况

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 这个对话花了多少 | 对话的**设置** → **费用** | 设置（`alt+5`） → **费用** | |
| 所有对话花了多少、订阅还剩多少 | **实验室** → **打开统计**；设置 → **供应商** | `/usage` | `kt usage` |
| 磁盘上放着什么 | 设置 → **文件** | `/space` | |
| 更新 KT、退回旧版本 | 设置 → **版本与更新** | | `kt self-update`、`--rollback` |
| 检查模型、网络和扩展包 | | | `kt doctor` |
| 看什么对别人开放 | 设置 → **安全检查** | | `kt doctor` |
| 卸载 KT | 系统的应用列表 | | `kt self-uninstall` |

## 服务器、设备和使用的人

| 要做的事 | 页面 | ktui | `kt` |
|---|---|---|---|
| 启动、停止、重启服务器 | 设置 → **版本与更新** 可以重启它 | | `kt serve start`、`stop`、`restart`、`status` |
| 登录系统时自动启动 | 设置 → **启动** | | `kt serve at-login on` |
| 打开页面或应用 | | `ctrl+k`，带 `↗` 的项目 | `kt web`、`kt app`、`kt open` |
| 从手机上用 | 设置 → **手机与远程** | | `kt serve tunnel` |
| 让 ChatGPT 或别的 Agent 在这里干活 | 设置 → **手机与远程** → **Agent** | | `kt mcp-serve` |
| 让别的电脑加入 | 设置 → **机器** | `/machines` | `kt host`、`kt client`、`kt service` |
| 账号和邀请 | **管理** → **账号**、**邀请** | | `kt admin users`、`kt admin invitations` |
| 主机 Token 和管理员 Token | **管理** → **安全** | | `kt admin set-host-token`、`set-admin-token` |
| 把保存过的对话移到某个账号下 | | | `kt admin migrate` |
| 让 `kt` 在 PATH 里 | 设置 → **桌面应用** → **终端命令** | | `kt shims` |

有些事只在一处做，是有原因的：脚本用不着页面，所以 `--task` 只是命令；看屏幕、在画布上画要有页面；卸载 KT，或者在 KT 停着时移动对话，在终端里做。

## 另见

- [终端界面](ktui.md)：每个页面和按键。
- [设置](settings.md)：设置页面逐个分区讲解。
- [`kt`](../reference/cli.md)：每个命令和它的选项。

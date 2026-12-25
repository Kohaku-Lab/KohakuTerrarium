---
title: CLI 与 UI 对照表
summary: 每个 `kt` 子命令在前端的位置（或刻意保持 CLI-only 的原因）。
tags:
  - guides
  - cli
  - desktop
  - reference
---

# CLI 与 UI 对照表

KohakuTerrarium 的 `kt` CLI 和 网页界面是同一个引擎的两种界面。
本页面是**完整的对照参考**，让你在二者之间切换时无需猜测。

图例：

- ✅：已在 UI 提供，无需离开桌面应用。
- ⚠️：部分支持；UI 覆盖常用路径，少数边缘场景仍需 CLI（见 *备注*）。
- 🔧：只有命令行有（部署、运维用），网页不提供。

## 身份 / 配置

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt config provider list/add/edit/delete/outage` | 设置 → **供应商** | ✅ |
| `kt config llm list/show/add/edit/delete` | 设置 → **模型** | ✅ |
| `kt config llm default <name>` | 设置 → 模型 → **默认模型** | ✅ |
| `kt model list/show/default` | 设置 → **模型**（`config llm *` 的别名） | ✅ |
| `kt config key list/set` | 设置 → 供应商 → 内联密钥字段 | ✅ |
| `kt config key delete` | 设置 → 供应商 → 密钥旁的 **···** → **删除 API 密钥** | ✅ |
| `kt login codex` | 设置 → 供应商 → Codex 行 → **登录** | ✅ |
| `kt login <openai/anthropic/...>` | 设置 → 供应商 → 内联密钥字段（这些供应商使用 API 密钥，无 OAuth） | ✅ |
| `kt config mcp list/add/delete` | 设置 → **MCP 服务器** | ✅ |
| `kt config mcp edit` | 设置 → MCP 服务器 → 行 **编辑** 按钮 → 弹窗 | ✅ |
| `kt config spawn show/set` | 设置 → **行为** → 生物能生成多少生物 | ✅ |
| `kt config attention show/set` | 设置 → **行为** → 频道里的消息 | ✅ |
| `kt config node show/set` | 设置 → **行为** → **高级** → 生物在哪里运行 | ✅ |
| `kt config logs show/set` | 设置 → **文件** → 日志 | ✅ |
| `kt config compaction show/set` | 设置 → **模型** → 压缩用的模型、闲置时压缩 | ✅ |
| `kt config pictures show/list/set/add/delete` | 设置 → **模型** → 图片用的模型 | ✅ |
| `kt config moved` | **资源库** → **已安装**会标出文件夹不在了的链接包 | 只有命令行 |
| `kt config show / path` | 设置 → **文件** → 文件表 | ✅ |
| `kt config edit <name>` | 设置 → 文件 → 行 **编辑** | ✅ |
| `kt setup` | 设置 → **供应商** → **连接模型**；课程在设置 → **认识 KT** | ✅ |
| `kt config drive` | 设置 → 行为 → **高级** → **驱力** | ✅ |

## 会话（Sessions）

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt resume`（列表） | **历史** | ✅ |
| `kt resume <session>` | 历史 → 行 → **继续** | ✅ |
| `kt search <session> <query> --mode --agent -k` | 会话 → **查看** → **搜索** 标签 | ✅ |
| `kt embedding <session> --provider --model --dimensions` | 历史 → 行的菜单 → **建立向量索引**（或搜索标签里的提示） | ✅ |
| `kt history search/index` | 和 `kt search`、`kt embedding` 相同 | ✅ |
| `kt history rebuild` | 没有：会话必须在各处都关闭 | 🔧 |
| `kt drive ...` | 打开的会话的 **驱力**；已保存的在 历史 → **查看** → **驱力** | ✅ |
| `kt link add/invite/list/remove` | Agent 列表旁的 **+** → **Claude Code、Codex、agy…**，见[连接 Claude Code、Codex、agy 等](connect-agents.md) | ✅ |
| `kt gems ...` | 侧边栏的 **Gems**，见 [Gems](gems.md) | ✅ |

## 包管理（Packages）

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt list` | **资源库** → **已安装** | ✅ |
| `kt info <agent_path>` | 资源库 → 已安装 → 该包 | ✅ |
| `kt install <git/local/pypi>` | 资源库 → **浏览**，网址或文件夹用 **从来源安装** | ✅ |
| `kt uninstall <name>` | 资源库 → 已安装 → **卸载** | ✅ |
| `kt update [target] [--all]` | 资源库 → 已安装 → **更新**，或 **全部更新** | ✅ |
| `kt edit @pkg/...` | 资源库 → 已安装 → **编辑文件**；链接安装的包用**在 Studio 打开** | ✅ |
| `kt extension list` | 资源库 → **模块** | ✅ |
| `kt extension info <name>` | 资源库 → 模块 → 该模块 | ✅ |
| `kt mcp list --agent <path>` | 设置 → MCP 服务器 → 行 **编辑** → 使用中的生物 | ✅ |
| `kt marketplace search/info/refresh` | 资源库 → **浏览** | ✅ |
| `kt marketplace list/add/remove/reset` | 资源库 → **市场来源** | ✅ |
| `kt mcp logout <name>` | 没有 | 🔧 |

## 更新 / 自更新

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt self-update` | 设置 → **版本与更新** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | 设置 → 版本与更新 → 发布来源 | ✅ |
| `kt self-update --check-only / --dry-run` | 设置 → 版本与更新 → **检查更新** | ⚠️（无 dry-run UI；罕见到保持 CLI-only） |
| `kt self-uninstall` | 没有：它会结束显示页面的服务器 | 🔧 |

## 关于 / 诊断

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt --version --verbose` | 设置 → **版本与更新** → 详情 | ✅ |
| `kt serve logs --follow --lines` | 设置 → 版本与更新 → **查看日志** | ✅ |
| `kt serve status` | 设置 → 版本与更新 → 详情 | ✅ |
| `kt serve start/stop/restart` | 应用 **本身就是** 守护进程；隐式运行 | ✅ |
| `kt doctor` | 设置 → **安全检查** 列出对外开放和不问就运行的事；模型与文件夹的检查只在 CLI | ⚠️ |
| `kt serve at-login` | 设置 → **启动** | ✅ |
| `kt serve tunnel` | 设置 → **手机与远程** | ✅ |
| `kt mcp-serve` | 设置 → 手机与远程 → **Agent** | ✅ |
| `kt shims` | 设置 → 桌面应用 → **终端命令** | ✅ |

## Lab / 多节点

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | 设置 → **机器** → **让别的机器加入** | ✅ |
| `kt client` / `kt lab-client` | 设置 → 机器 → **复制命令** | ⚠️（你需将其粘贴到 worker 主机的终端） |
| 断开 worker | 设置 → 机器 → 行的菜单 → **断开连接** | ✅ |
| 封锁 worker | 设置 → 机器 → 行的菜单 → **封禁** | ✅ |
| 解除封锁 worker | 设置 → 机器 → 被封锁 worker 的行 → **解除封禁** | ✅ |
| 换新的通行码 | 设置 → 机器 → 更多 → **换一个新的** | ✅ |

## 部署 / 系统服务

| `kt` 命令 | UI 入口 | 状态 |
|---|---|---|
| `kt admin users/invitations` | **管理** → **账号**、**邀请** | ✅ |
| `kt admin set-host-token/set-admin-token` | 管理 → **安全** | ✅ |
| `kt admin migrate` | 没有：期间 KT 不能运行 | 🔧 |
| `kt service install/uninstall/status/edit` | 设置 → **机器**，worker 的开关 | 🔧 其余故意为之：systemd 单元安装需要在服务器上以 root 运行。运维使用 CLI 或 Ansible / Docker。 |

## 另见

- [前端布局](frontend-layout.md)：会话的各个页面，以及可以在聊天旁边打开的内容。
- [应用更新](app-update.md)：完整更新流程内部细节。
- [用服务器提供 KT](serving.md)：守护进程如何接线。
- [`kt --help`](../reference/cli.md)：终端侧参考。

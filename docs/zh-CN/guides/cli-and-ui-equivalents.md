---
title: CLI 和 UI 对照
summary: 每个 `kt` 子命令在界面里对应哪里（或者为什么特意只留在命令行）。
tags:
  - guides
  - cli
  - desktop
  - reference
---

# CLI 和 UI 对照

`kt` 命令行和网页界面是同一个引擎的两张脸。这一页是**完整的对照表**，两边来回换不用猜。

图例：

- ✅：界面里有，不用离开桌面应用。
- ⚠️：部分支持；界面覆盖常见用法，边角情况还得用命令行（见*备注*）。
- 🔧：特意只做命令行（部署、运维用），界面上没有。

## 身份和配置

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt config provider list/add/edit/delete/outage` | 设置 → **供应商** | ✅ |
| `kt config llm list/show/add/edit/delete` | 设置 → **模型** | ✅ |
| `kt config llm default <name>` | 设置 → 模型 → **默认模型** | ✅ |
| `kt model list/show/default` | 设置 → **模型**（`config llm *` 的别名） | ✅ |
| `kt config key list/set` | 设置 → 供应商 → 那家公司，或 **···** → **更换密钥** | ✅ |
| `kt config key delete` | 设置 → 供应商 → 那个供应商的 **···** → **删除 API 密钥** | ✅ |
| `kt login codex` | 设置 → 供应商 → **ChatGPT** → **登录** | ✅ |
| `kt login <openai/anthropic/...>` | 设置 → 供应商 → 那家公司（这些供应商用 API 密钥，不用 OAuth） | ✅ |
| `kt config mcp list/add/delete` | 设置 → **MCP 服务器** | ✅ |
| `kt config mcp edit` | 设置 → MCP 服务器 → 那一行的**编辑**按钮 → 弹窗 | ✅ |
| `kt config spawn show/set` | 设置 → **行为** → 生物能创建多少帮手 | ✅ |
| `kt config attention show/set` | 设置 → **行为** → 频道里的消息 | ✅ |
| `kt config node show/set` | 设置 → **行为** → **高级** → 生物在哪里运行 | ✅ |
| `kt config logs show/set` | 设置 → **文件** → 日志文件 | ✅ |
| `kt config downloads show/set` | 设置 → **版本与更新** → 下载来源 | ✅ |
| `kt config compaction show/set` | 设置 → **模型** → 压缩用的模型、闲置时压缩 | ✅ |
| `kt config pictures show/list/set/add/delete` | 设置 → **模型** → 画图用的模型 | ✅ |
| `kt config voice show/list/set/add/words/download/delete` | 设置 → 语音、模型 | 只说在哪里用 |
| `kt config moved` | **资源库** → **已安装**会标出文件夹找不到了的链接包 | 只有命令行 |
| `kt config show / path` | 设置 → **文件** → 文件表 | ✅ |
| `kt config edit <name>` | 设置 → 文件 → 文件行上的**编辑** | ✅ |
| `kt setup` | 设置 → **供应商**；教程在设置 → **认识 KT** 里 | ✅ |
| `kt config drive` | 设置 → 行为 → **高级** → **Drive** | ✅ |

## 对话

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt resume`（列出对话） | **历史** | ✅ |
| `kt resume <session>` | 历史 → 那一行 → **继续** | ✅ |
| `kt search <session> <query> --mode --agent -k` | 对话查看页 → **搜索**标签 | ✅ |
| `kt embedding <session> --provider --model --dimensions` | 历史 → 行菜单 → **建立向量索引**（或搜索标签空白时的提示条） | ✅ |
| `kt history search/index` | 和 `kt search`、`kt embedding` 一样 | ✅ |
| `kt history rebuild` | 没有：这时不能有任何东西开着这个对话 | 🔧 |
| `kt drive ...` | 打开中的对话里的 **Drive**；保存的对话在历史 → **查看** → **Drive** | ✅ |
| `kt link add/invite/list/remove` | Agent 列表里的 **+** → **Claude Code、Codex、agy…**，见[连接 Claude Code、Codex、agy 等](connect-agents.md) | ✅ |
| `kt gems ...` | 侧边栏的 **Gems** 一行，见 [Gems](gems.md) | ✅ |

## 包

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt list` | **资源库** → **已安装** | ✅ |
| `kt info <agent_path>` | 资源库 → 已安装 → 那个包 | ✅ |
| `kt install <git/local/pypi>` | 资源库 → **浏览**；网址或文件夹用**从来源安装** | ✅ |
| `kt uninstall <name>` | 资源库 → 已安装 → **卸载** | ✅ |
| `kt update [target] [--all]` | 资源库 → 已安装 → **更新**，或**全部更新** | ✅ |
| `kt edit @pkg/...` | 资源库 → 已安装 → **编辑文件**；链接安装的包用**在 Studio 打开** | ✅ |
| `kt extension list` | 资源库 → **模块** | ✅ |
| `kt extension info <name>` | 资源库 → 模块 → 那个模块 | ✅ |
| `kt mcp list --agent <path>` | 设置 → MCP 服务器 → 那一行的**编辑** → 使用它的生物 | ✅ |
| `kt marketplace search/info/refresh` | 资源库 → **浏览** | ✅ |
| `kt marketplace list/add/remove/reset` | 资源库 → **市场来源** | ✅ |
| `kt mcp logout <name>` | 没有 | 🔧 |

## 更新与自更新

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt self-update` | 设置 → **版本与更新** | ✅ |
| `kt self-update --channel/--feed-url/--pin` | 设置 → 版本与更新 → 发布来源 | ✅ |
| `kt self-update --check-only / --dry-run` | 设置 → 版本与更新 → **检查更新** | ⚠️（界面没有 dry-run；很少用到，只留在命令行） |
| `kt self-uninstall` | 没有：它会关掉正在显示页面的服务器 | 🔧 |

## 关于与诊断

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt --version --verbose` | 设置 → **版本与更新** → 详情 | ✅ |
| `kt serve logs --follow --lines` | 设置 → 版本与更新 → **查看日志** | ✅ |
| `kt serve status` | 设置 → 版本与更新 → 详情 | ✅ |
| `kt serve start/stop/restart` | 应用**本身就是**那个后台服务，自动运行 | ✅ |
| `kt doctor` | 设置 → **安全检查**列出对外开放或不询问就执行的项目；模型和文件夹的检查只在命令行 | ⚠️ |
| `kt serve at-login` | 设置 → **启动** | ✅ |
| `kt serve tunnel` | 设置 → **手机与远程** | ✅ |
| `kt mcp-serve` | 设置 → 手机与远程 → **Agent** | ✅ |
| `kt shims` | 设置 → 桌面应用 → **终端命令** | ✅ |

## 实验室与多机器

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt host` / `kt serve start --mode lab-host` | 设置 → **机器** → **让别的机器加入** | ✅ |
| `kt client` / `kt lab-client` | 设置 → 机器 → **复制命令** | ⚠️（要你自己粘到 worker 机器的终端里） |
| 断开一个 worker | 设置 → 机器 → 行菜单 → **断开连接** | ✅ |
| 封禁一个 worker | 设置 → 机器 → 行菜单 → **封禁** | ✅ |
| 重新连接已断开的 worker | 设置 → 机器 → 它那一行 → **重新连接**；或在那台机器上运行 `kt service join` | ✅ |
| 解除封禁 | 设置 → 机器 → 被封禁 worker 那一行 → **解除封禁** | ✅ |
| 换一个新的通行码 | 设置 → 机器 → 更多 → **换一个新的** | ✅ |

## 部署与系统服务

| `kt` 命令 | 界面位置 | 状态 |
|---|---|---|
| `kt admin users/invitations` | **管理** → **账号**、**邀请** | ✅ |
| `kt admin set-host-token/set-admin-token` | 管理 → **安全** | ✅ |
| `kt admin migrate` | 没有：执行期间 KT 不能运行 | 🔧 |
| `kt service install/uninstall/status/join/edit` | 设置 → **机器**里某个 worker 的开关 | 🔧 其余部分是有意不做：安装 systemd 单元要在服务器上用 root 运行，运维用命令行或 Ansible / Docker。 |

## 另见

- [前端布局](frontend-layout.md)：对话有哪些页面，聊天旁边能打开什么。
- [应用更新](app-update.md)：完整更新流程的内部细节。
- [用服务器提供 KT](serving.md)：后台服务是怎么接起来的。
- [`kt --help`](../reference/cli.md)：终端侧参考。

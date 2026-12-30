---
title: KT 能在哪里运行
summary: KT 装在哪些电脑上、生物能在哪里干活、你能从哪里找到它：网页、应用、终端、VS Code、手机、聊天软件、脚本或别的 Agent。
tags:
  - guides
  - install
  - remote
---

# KT 能在哪里运行

一个 KT 跑在你的一台电脑上。它的生物就在那里干活，也能去别处干活：服务器、容器、第二台电脑、自己的屏幕。下面的每种设备和程序连到的都是同一批对话，可以同时开几个。

| 你从哪里找它 | KT 装在哪 | 生物在哪里干活 |
|---|---|---|
| 浏览器、桌面应用、终端、VS Code | Windows、macOS、Linux | 那台电脑的某个文件夹 |
| 手机、平板 | 服务器、Docker | SSH 连的服务器、容器 |
| Discord、Telegram、QQ | Android 手机 | 装了 KT 的其他电脑上，同属一个团队 |
| 脚本、HTTP、Python | | 桌面环境、Windows 或 Mac 程序、Android 手机 |
| Claude Code、Codex、ChatGPT 等 Agent | | 浏览器 |

每一列可以任意搭配：KT 装在家里的台式机上，生物在服务器上干活，你用手机回答它。

## 装 KT 的电脑

| 系统 | 安装方式 |
|---|---|
| Windows，x64 | [一行命令](terminal-commands.md#用一行命令安装)、[桌面应用](desktop-app.md)（`.exe`、`.msi`）、[winget](package-managers.md#windows)、pip |
| macOS 11 或更新版本，Apple 芯片 | 一行命令、桌面应用（`.dmg`）、[Homebrew](package-managers.md#macos)、pip |
| Linux，x64 和 arm64，glibc 2.28 或更新版本 | 一行命令、桌面应用（`.AppImage`、`.deb`、`.rpm`）、[apt](package-managers.md#debian-和-ubuntu)、[dnf](package-managers.md#fedora)、pip |
| Intel 处理器的 Mac、Alpine Linux | [pip、pipx 或 uv](terminal-commands.md#改用-pippipx-或-uv)，需要 Python 3.10 或更新版本 |
| Docker，amd64 和 arm64 | [一个带全套的镜像，或主机和 worker 分开](deployment-docker.md) |
| Android 8 或更新版本 | [应用](use-from-outside.md#android-应用)：让 KT 直接跑在手机上，或者打开你电脑上的页面 |

这些装法里，对话记录、设置和扩展包都在一个文件夹 `~/.kohakuterrarium` 里，可以[整个拷到另一台电脑](back-up-and-move.md)。不开任何窗口它也能一直工作：用[后台服务器](serving.md#kt-serve)（可以登录时自动启动），或者用桌面应用的[托盘](desktop-app.md#托盘与提醒)。

## 生物在哪里干活

| 地方 | 那边需要什么 | 怎么设 |
|---|---|---|
| KT 所在电脑的某个文件夹 | 什么都不用 | **新对话**里选它，或者在那个文件夹里启动 `kt` |
| SSH 连的服务器 | 你的 SSH 登录；KT 和密钥留在本机 | 新对话里的**在哪里工作**、`/at`、`kt run --at`（[指南](work-elsewhere.md)） |
| 这台电脑上的容器 | Docker | 同上；容器由 KT 建好 |
| 没有 SSH 或在路由器后面的电脑 | 在那边粘贴一行命令 | 同上，**让那台机器连过来** |
| 你的另一台电脑，手机也行 | 装 KT | [设置 → **机器**](laboratory.md)：一个团队的生物分布在几台电脑上 |
| 带窗口的程序 | 在后台使用 Windows 或 macOS 程序、Linux 桌面、Android 手机、第二个 Windows 座位 | 设置 → **电脑和浏览器**（[指南](computer-use.md)） |
| 网站 | KT 保留的一个浏览器，带着你的登录状态 | 同一页（[指南](browser.md)） |

“地点”只承接一只生物的工具所做的事。“机器”上跑的是完整的生物，还可以有自己的模型和登录。[什么时候用哪个](work-elsewhere.md#地点和机器的区别)。

## 从哪里找到它

| 从哪里 | 怎么开始 |
|---|---|
| 浏览器：Chrome 或 Edge 97、Firefox 104、Safari 16.4 及更新版本 | `kt web`，或 `kt serve start`；页面在 `http://127.0.0.1:8001` |
| [桌面应用](desktop-app.md) | 打开它 |
| [终端](ktui.md) | `kt`；跑在服务器里的对话用 [`kt attach`](terminal-commands.md#关掉终端也不停的对话)，从另一台电脑连也行 |
| [VS Code](vscode.md) | 扩展 **KohakuTerrarium**：页面就在代码旁边 |
| [手机或平板](use-from-outside.md) | 设置 → **手机与远程**：扫码，核对数字 |
| [Discord、Telegram 或 QQ](gems.md#在-discord-里) | 给一只 Gems 接一个机器人 |
| [你的声音](voice.md) | 每个输入框里的麦克风 |
| [脚本或 CI](scripts.md) | `kt run --task "…"`，带 `--json` 和退出码 |
| [你自己的程序](programmatic-usage.md) | Python，或 [HTTP 和 WebSocket](../reference/http.md) |
| [Claude Code、Codex、agy 或别的 Agent](connect-agents.md) | 把 `kt link invite` 给出的文字粘给它 |
| [ChatGPT、Claude 或其他 MCP 客户端](use-from-outside.md#让-agent-使用这台电脑) | 设置 → **手机与远程** → **Agent**，或 `kt mcp-serve` |

从别的网络进来，可以用临时网址、你自己的域名或 ngrok，三种 KT 都能帮你设好（[连接方式](use-from-outside.md#连接方式)）。在别人能访问到你的 KT 之前，先给它[加上登录](authentication.md)。

## 相关页面

- [终端命令](terminal-commands.md)：安装、更新、卸载。
- [使用多台机器](laboratory.md)：一个团队跨多台电脑。
- [用服务器提供 KT](serving.md)：启动和停止服务器。
- [公司网络](company-networks.md)和[下载不动时](downloads.md)：网络代理、镜像、访问不了 GitHub。

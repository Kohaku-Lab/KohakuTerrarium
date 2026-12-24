---
title: 快速开始
summary: 安装 KohakuTerrarium、安装 kt-biome 展示包，并在几分钟内启动一个可用的 agent。
tags:
 - guides
 - install
 - getting-started
---

# 快速开始

给从未执行过 KohakuTerrarium、但想在几分钟内于自己电脑上启动一个可用 agent 的读者。

KohakuTerrarium 提供核心框架，以及可复用的生物 / 插件包安装方式。官方包 `kt-biome` 提供可直接使用的软件工程师、研究员、通用助手，以及三个团队。你无需编写任何内容即可开始试用。

概念预习：[什么是生物](../concepts/foundations/what-is-an-agent.md)、[为什么是这个框架](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安装

### 一行命令安装（推荐）

一行命令，只装给当前用户，不需要管理员权限，也不需要先装 Python（下载约 150 MB，占用约 600 MB 磁盘空间）：

```bash
# Linux / macOS
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

装完会接着打开 `kt setup`，帮你连接模型并开始第一次对话。之后如果找不到 `kt`，请打开一个新的终端。用 `kt self-update` 更新，用 `kt self-uninstall` 卸载；细节见[终端命令](terminal-commands.md)。

目前提供 Linux x64 / arm64（需要 glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新；不含 Alpine）、Apple 芯片的 macOS、Windows x64。其他平台请用 pip。

### 用包管理器安装

也可以用 apt、dnf、winget 或 Homebrew：见[包管理器](package-managers.md)。

### 用 pip 安装（要在自己的 Python 程序里使用 KT）

要把 KohakuTerrarium 当 Python 库用，或者已经有自己管理的环境？用 pip 装进虚拟环境（只有 Python 3.12 以上经过测试；现在的 Linux 发行版不允许在虚拟环境之外 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 可选附加：pip install "kohakuterrarium[full]"；kt-ui 终端界面："kohakuterrarium[ktui]"
```

这会提供 `kt` 指令。请确认：

```bash
kt --version
```

### 从原始码安装（用于开发）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

如果你想让 `kt web` 或 `kt app` 提供前端，请先建置一次：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

没有构建的话，两个都无法启动。

## 2. 设置

```bash
kt setup
```

它会列出在你的电脑上找到的东西（Codex CLI 的 ChatGPT 登录、Grok 登录、环境变量里的 key、Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX 等正在运行的模型服务器、已登录的 Claude Code 或 Google Antigravity），以及其他方式：登录、粘贴 key，或你自己的模型服务器、其他供应商的地址（需要时加上它的 key 和 API 种类）。其他程序的登录，只有你选择它或它的模型时才会读取；`kt setup --forget` 可以收回。选用的 Codex CLI 登录仍留在 CLI 自己的文件里，KT 在那里为双方保持它有效。接着它发出一个简短的请求，确认模型真的会回答，成功了才保存。最后回答生物改东西前要不要先问你，再选择用现成的生物或自己的生物，第一次对话就会打开。

还没有账号的话，选「先看演示，不用模型」：在练习文件夹里上五堂短课，回答是事先写好的。用自己的模型上同样的课：设置 → **设置与导览** → **认识 KT**，或 `kt setup --tutorial`。

网页界面与桌面应用在第一次对话得到回答之前，会在开始页问同样的事；那里和「设置 → 供应商」顶端的「一步一步带我做」会逐步带你走完一种方式：ChatGPT 订阅、从安装开始的 Claude Code 或 Google Antigravity、OpenRouter 密钥，或其他供应商。之后在「设置 → 设置与导览」里可以改。启用账号的服务器只有管理员能设置，其他人会看到主机还没准备好。

空的对话会在标题下面写出生物工作的文件夹。发出第一条消息之前，可以在那里换另一个；旁边还没开始工作的生物会跟着换。之后在会话设置的「工作区」里，可以更改单只生物的文件夹。

接下来两节是手动做同样的事。

## 3. 安装默认生物包

`kt-biome` 内含生物 `general`、`swe`、`researcher`，以及团队（Terrarium）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

已安装的包会存放在 `~/.kohakuterrarium/packages/<name>/`，并以 `@<package>/path` 语法引用。

## 4. 验证模型供应商

选一种：

 **Codex（ChatGPT 订阅，无需 API key）** 
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

ChatGPT 的登录页会在浏览器中打开，完成后自动回到 KT；登录信息存到 `~/.kohakuterrarium/codex-auth.json`。通过 SSH 或在没有桌面的机器上，会改为给出一个网址和一个代码，可在任何设备上输入；`kt login codex --device-auth` 可直接使用这种方式。

 **兼容 OpenAI 的供应商（API key）** 
```bash
kt config key set openai          # 会提示你输入 key
kt config llm add                 # 询问模型与它的名称
kt model default <name>
```

 **其他供应商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等都是内置后端。详情请见 `kt config provider list` 与 [配置](configuration.md)。

## 5. 运行一只生物

```bash
kt-ui @kt-biome/creatures/swe
```

你会进入[终端界面](ktui.md)，里面是 SWE 生物。输入一个请求后，它会在当前工作目录中使用 shell、文件与编辑工具。按两次 Esc 停止正在运行的这一轮。没有东西在运行时，按两次 Ctrl+C 或输入 `/exit` 离开；ktui 会打印恢复这个会话的命令。`F1` 列出按键。只输入 `kt` 会用设置时选的生物打开同样的界面。

没有终端时，例如脚本或 CI，可以直接给生物一件工作，回答会写到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

覆盖单次执行的模型：

```bash
kt-ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 恢复

会话会自动储存到 `~/.kohakuterrarium/sessions/*.kohakutr`（除非你传入 `--no-session`）。重新启动任何过去的会话：

```bash
kt resume --last                # 最近一次
kt resume                       # 交互式选择器
kt resume 购物清单              # 依标题或文件名
```

agent 会根据储存的设置重建、回放对话、重新注册可恢复的触发器，并还原记忆与频道历史。完整持久化模型请见[会话](sessions.md)。

## 7. 搜索会话历史（提示）

因为会话是以可操作的形式储存，所以你可以像查询小型本地知识库一样搜索它们：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

完整教学请见[历史搜索指南](history-search.md)。

## 8. 开启 Web UI 或桌面应用程式

```bash
kt web           # 本地 Web 服务器，位于 http://127.0.0.1:8001
kt app           # 自己的窗口；用 pip 时：pip install "kohakuterrarium[desktop]"
```

若你需要比终端机生命周期更长的常驻行程：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

何时该用哪一种介面，请见 [服务部署指南](serving.md)。

## 疑难排解

- **KT 说安装的文件缺了一部分，或彼此不兼容。** 更新中断了，或其他包改了 KT 的库。执行它写出的命令即可，会话和设置都会保留。`kt doctor` 会列出所有问题。
- **文件夹移动后或更新中断后，找不到 `kt`，或它说找不到自己的 Python。** 这时 KT 完全无法运行，请用原来的方式重新安装，例如 `<文件夹>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 为 `<文件夹>\Scripts\python.exe`）。
- **更新后没有变化：`kt --version` 仍是旧版本。** `PATH` 上有另一个 KT 排在前面，例如 app 的排在 pip 的前面。`kt --version` 会列出全部，以及各自的移除命令。
- **`kt login codex` 没有开启浏览器**。 在同一台电脑的浏览器中打开 CLI 打印的网址，或用 `kt login codex --device-auth`，在任何设备上输入代码。浏览器会回到这台电脑的 1455 或 1457 端口；两个都被占用时，KT 会自动改用代码。
- **`kt web` 说找不到 `web_dist`。** 网页还没有构建。执行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。从 PyPI 安装时通常已内置建置好的资产。
- **写入 `~/.kohakuterrarium/` 时出现 `Permission denied`**。 框架会在首次执行时建立该目录。若它已存在但属于其他用户（常见于 `sudo pip install` 之后），请修正权限：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 显示 "no model set"**。 还没有连接模型。请执行 `kt setup` 或 `kt model default <name>`，或传入 `--llm <name>`。
- **生物说没有可用的模型，或说你没有登录 Codex**。 设置好 key 或执行 `kt login codex`，再发送一次消息：已经打开的会话会直接用上，对话会保留。
- **Claude Code 或 Antigravity 需要登录。** KT 没有它们的登录。在生物所在的电脑上打开终端，执行消息里写的命令（`claude auth login`、`agy acp --login`），再回到聊天里继续。
- **方案的额度用完了。** 6 小时内会恢复时，生物会等，然后自己接着做。更晚的话，消息里会写什么时候恢复；在那之前可以换一个模型。
- **不确定模型能不能用**。 `kt doctor` 检查凭证是否存在；`kt doctor --ping` 会用它们发出一次真实请求。
- **`kt app` 说需要 pywebview。** 执行它写出的命令。Linux 上的窗口还需要[系统的 webview](desktop-app.md#linux-上的-kt-app)，没有时会改用浏览器打开。`kt web` 两者都不需要。

## 另请参见

- [生物指南](creatures.md)：了解如何继承或自定义 OOTB agent。
- [会话](sessions.md)：了解恢复语意与压缩。
- [服务部署指南](serving.md)：决定该用 `kt web`、`kt app` 还是 `kt serve`。
- [参考 / CLI](../reference/cli.md)：查看所有指令与旗标。

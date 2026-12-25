---
title: 快速开始
summary: 安装 KohakuTerrarium，连接模型，几分钟内和第一只生物说话。
tags:
 - guides
 - install
 - getting-started
---

# 快速开始

这一页给第一次用 KohakuTerrarium 的人。几分钟后，你的电脑上就有一只能工作的生物。

什么都不用自己写：官方包 `kt-biome` 里有现成的软件工程师、研究员和通用助手，还有三个团队。别人做的生物和插件也是这样装。

想先知道它是什么：[什么是 Agent](../concepts/foundations/what-is-an-agent.md)、[为什么 KohakuTerrarium 存在](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安装

### 一行命令安装（推荐）

只装给你自己这个用户，不需要管理员权限，也不用先装 Python（下载约 150 MB，占用约 600 MB 磁盘空间）：

```bash
# Linux / macOS
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

装完会接着打开 `kt setup`，帮你连接模型，开始第一次对话。以后用 `kt-ui` 在终端打开 KT，用 `kt web` 在浏览器打开。之后如果找不到 `kt`，请打开一个新的终端。用 `kt self-update` 更新，用 `kt self-uninstall` 卸载；细节见[终端命令](terminal-commands.md)。

目前提供 Linux x64 / arm64（需要 glibc 2.28 以上：Debian 10、Ubuntu 20.04、RHEL 8 或更新；不含 Alpine）、Apple 芯片的 macOS、Windows x64。其他平台请用 pip。

### 用包管理器安装

也可以用 apt、dnf、winget 或 Homebrew：见[包管理器](package-managers.md)。
在代理后面或公司网络里：见[公司与学校网络](company-networks.md)。

### 用 pip 安装（要在自己的 Python 程序里使用 KT）

想在 Python 里使用 KohakuTerrarium，或者已经有自己管理的环境，就用 pip 装进虚拟环境（只有 Python 3.12 以上经过测试；现在的 Linux 发行版不允许在虚拟环境之外 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# 可选附加：pip install "kohakuterrarium[full]"；kt-ui 终端界面："kohakuterrarium[ktui]"
```

装好后就有 `kt` 命令。试一下：

```bash
kt --version
```

<a id="从原始码安装用于开发"></a>

### 从源代码安装（用于开发）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

要用 `kt web` 或 `kt app`，得先构建一次网页：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

没有构建，这两个都无法启动。

## 2. 设置

```bash
kt setup
```

它先找出你的电脑上已经有什么：

- Codex CLI 的 ChatGPT 登录，或 Grok 的登录；
- 环境变量里的密钥；
- 正在运行的模型服务器，例如 Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX；
- 已登录的 Claude Code 或 Google Antigravity。

接着是你可以用的订阅：ChatGPT、Claude Code、Google Antigravity、Grok。再来是登录 OpenRouter、粘贴密钥，或填入自己的模型服务器或其他供应商的地址（需要时加上密钥和 API 种类）。

选好之后，它会发出一个简短的请求，模型真的回答了才保存。接着问你两件事：生物改东西之前要不要先问你，要用现成的生物还是自己的。然后第一次对话就开始了。

别的程序的登录，只有你选了它或它的模型，KT 才会读取；`kt setup --forget` 可以收回。Codex CLI 的登录一直留在 CLI 自己的文件里，KT 会在那里更新它，两边都能继续用。

还没有账号的话，选清单最后的演示：在练习文件夹里上五堂短课，回答是事先写好的。想用自己的模型上同样的课，到设置 → **认识 KT**，或执行 `kt setup --tutorial`。上完课后，你一开始自己的会话，练习的那个就会自己结束，并留在历史里。

网页界面、桌面应用和终端界面会先问你想要什么：一只和你一起工作的生物，或一只自己照看事情的 [Gems](gems.md)。需要什么，走到那一步才问：没有模型时问模型，选生物时再问上面那两件事。开始页会一直提供这些，直到你得到第一个回答。按那里的**一步一步带我做**，或设置 → **供应商**最上面的**连接模型**（已经有模型时是**连接其他模型**），KT 会陪你走完其中一种方式：ChatGPT 订阅、Claude Code 或 Google Antigravity（从安装开始）、OpenRouter 密钥，或其他供应商。之后想改：模型在设置 → **供应商**，要不要先问你在设置 → **行为**。有账号的服务器只有管理员能设置，其他人会看到主机还没准备好。

KT 推荐的包就列在旁边，有没有模型都能装：`kt-biome` 有现成的生物和团队（应用已经附上），电脑上有 Claude Code 或
Google Antigravity 时，还有 `kt-claude-code` 或 `kt-agy`。`kt-biome` 按一下就装好；程序的包会在你[连接它](connect-agents.md)时一起装好。还没装的，之后实验室页和终端界面的一行字会提到，
直到你安装或按**不用了**；终端里在 `/setup`。资源库把它们排在最前面。

Android App 在这一切之前先问一件事：**连到我的电脑**，KT 在电脑上运行，手机是它的屏幕；或**在这部手机上运行**，KT 和生物
都在 App 里运行。两边可以都留着，见 [Android App](use-from-outside.md#android-app)。在自己运行 KT 的手机上，Claude Code 和
Antigravity 可以[装在手机上](connect-agents.md#在-android-app-里不用电脑)。Grok 要在电脑上运行：按**连接电脑上的 KT**，就会打开连过去的地方。

每个页面在你第一次用到时会自己演示。Studio 会先问你要不要带你养出第一只生物，还是自己看。第一次打开有关系图的会话、有了第二只生物之后的频道、画布、资源库，以及设置里的
其他机器、从外面使用和电脑操作时，框线会指出要按哪里，三到五步，做的都是真的操作。按**跳过**、`Esc`，或去做别的事，它就结束，
之后不会自己再出现，换一台设备也一样。页面上的灯泡可以再看一次，全部都在设置 → **认识 KT**。已经有会话的人只会看到灯泡。

还没说过话的对话，标题下面写着生物在哪个文件夹工作。发出第一条消息之前可以在那里换一个，旁边还没开始工作的生物也会跟着换。之后要换单只生物的文件夹，到会话设置的**工作区**。

接下来两节是自己动手做同样的事。

## 3. 安装默认生物包

`kt-biome` 内含生物 `general`、`swe`、`researcher`，以及团队（生态瓶）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

包装在 `~/.kohakuterrarium/packages/<name>/`。要用里面的东西，就写 `@<package>/path`。

<a id="4-验证模型供应商"></a>

## 4. 连接模型供应商

选一种：

**Codex（用 ChatGPT 订阅，不需要 API 密钥）**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

浏览器会打开 ChatGPT 的登录页，完成后自己回到 KT；登录存在 `~/.kohakuterrarium/codex-auth.json`。用 SSH 连接，或机器没有桌面时，你会拿到一个网址和一个代码，在任何设备上输入都行；`kt login codex --device-auth` 直接用这种方式。

**兼容 OpenAI 的供应商（用 API 密钥）**
```bash
kt config key set openai          # 会提示你输入 key
kt config llm add                 # 询问模型与它的名称
kt model default <name>
```

**其他供应商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等也都内置。用 `kt config provider list` 看全部，做法见[配置文件](configuration.md)。

## 5. 运行一只生物

```bash
kt-ui @kt-biome/creatures/swe
```

[终端界面](ktui.md)会打开，里面是写代码的生物 `swe`。说你要什么，它就在当前的文件夹里运行命令、读文件、改文件。按两次 Esc 可以让它停下来。它闲着的时候，按两次 Ctrl+C 或输入 `/exit` 离开；离开时会打印回到这次对话的命令。`F1` 列出所有按键。之后只要输入 `kt`，就会用你在设置时选的生物打开同样的界面。

[在脚本或 CI 里](scripts.md)没有人坐在终端前面，就直接给它一件工作，回答会写到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

只在这一次换别的模型：

```bash
kt-ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 恢复

会话会自动存到 `~/.kohakuterrarium/sessions/*.kohakutr`（加上 `--no-session` 就不存）。之后随时可以接着做：

```bash
kt resume --last                # 最近一次
kt resume                       # 交互式选择器
kt resume 购物清单              # 依标题或文件名
```

生物会照存下来的配置回来，之前的对话、记忆、频道里的消息和触发器也都在。细节见[会话](sessions.md)。

<a id="7-搜索会话历史提示"></a>

## 7. 搜索以前的对话

存下来的对话都可以搜索。第一行命令建立索引，第二行搜索：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

做法见[历史搜索](history-search.md)。

<a id="8-开启-web-ui-或桌面应用程式"></a>

## 8. 打开网页界面或桌面应用

```bash
kt web           # 本地 Web 服务器，位于 http://127.0.0.1:8001
kt app           # 自己的窗口；用 pip 时：pip install "kohakuterrarium[desktop]"
```

想在关掉终端之后让它继续运行：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

哪一种适合你，见[用服务器提供 KT](serving.md)。

## 疑难排解

- **KT 说安装的文件缺了一部分，或彼此不兼容。** 更新中断了，或其他包改了 KT 的库。执行它写出的命令即可，会话和设置都会保留。`kt doctor` 会列出所有问题。
- **文件夹移动后或更新中断后，找不到 `kt`，或它说找不到自己的 Python。** 这时 KT 完全无法运行，请用原来的方式重新安装，例如 `<文件夹>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 为 `<文件夹>\Scripts\python.exe`）。
- **更新后没有变化：`kt --version` 仍是旧版本。** `PATH` 上有另一个 KT 排在前面，例如 app 的排在 pip 的前面。`kt --version` 会列出全部，以及各自的移除命令。
- **`kt login codex` 没有打开浏览器。** 在同一台电脑的浏览器中打开 CLI 打印的网址，或用 `kt login codex --device-auth`，在任何设备上输入代码。浏览器会回到这台电脑的 1455 或 1457 端口；两个都被占用时，KT 会自动改用代码。
- **`kt web` 说找不到 `web_dist`。** 网页还没有构建。执行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。用 pip 从 PyPI 装的已经附上构建好的网页。
- **写入 `~/.kohakuterrarium/` 时出现 `Permission denied`。** KT 第一次运行时会建立这个文件夹。如果它已经在那里，但属于别的用户（常见于 `sudo pip install` 之后），把它改回你的：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 显示 "no model set"。** 还没有连接模型。请执行 `kt setup` 或 `kt model default <name>`，或传入 `--llm <name>`。
- **生物说没有可用的模型，或说你没有登录 Codex。** 设置好密钥或执行 `kt login codex`，再发送一次消息就好：已经打开的会话会直接用上，对话也会保留。
- **Claude Code 或 Antigravity 需要登录。** KT 不能替你登录它们。在生物工作的那台电脑上打开终端，执行消息里写的命令（`claude auth login`、`agy acp --login`），再回到聊天里继续。在手机的 App 里：设置 → **Claude Code、Codex、agy…** → **在团队里工作**，打开那一行点**登录**。
- **方案的额度用完了。** 6 小时内会恢复时，生物会等，然后自己接着做。更晚的话，消息里会写什么时候恢复；在那之前可以换一个模型。
- **不确定模型能不能用。** `kt doctor` 检查有没有登录或密钥；`kt doctor --ping` 会用它们真的问模型一次。
- **`kt app` 说需要 pywebview。** 执行它写出的命令。Linux 上的窗口还需要[系统的 webview](desktop-app.md#linux-上的-kt-app)，没有时会改用浏览器打开。`kt web` 两者都不需要。

<a id="另请参见"></a>

## 延伸阅读

- [生物](creatures.md)：把现成的生物改成你要的样子。
- [会话](sessions.md)：恢复时会带回什么，对话太长时怎么压缩。
- [用服务器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 该用哪个。
- [命令行参考](../reference/cli.md)：所有命令与选项。

---
title: 快速开始
summary: 安装 KohakuTerrarium 和示例包 kt-biome，几分钟跑起一只能干活的 Agent。
tags:
 - guides
 - install
 - getting-started
---

# 快速开始

第一次用 KohakuTerrarium？跟着这一页走，几分钟后你电脑上就有一只能干活的 Agent。

KohakuTerrarium 分两部分：核心框架，以及一套安装现成生物包、插件包的机制。官方包 `kt-biome` 里有拿来就能用的软件工程师、研究员、通用助手，还有三个团队。想试一下，一行代码都不用写。

想先弄懂概念：[什么是生物](../concepts/foundations/what-is-an-agent.md)、[为什么要做这个框架](../concepts/foundations/why-kohakuterrarium.md)。

## 1. 安装

### 一行命令安装（推荐）

只要一行命令。只装给当前用户，不要管理员权限，也不用自己先装 Python（下载约 150 MB，装好约占 600 MB 磁盘）：

```bash
# Linux / macOS
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

装完会直接进入 `kt setup`：添加供应商，开始第一个对话。以后敲 `kt` 在终端里打开 KT；想在浏览器里用就敲 `kt serve start`，它会打印出网址。如果装完提示找不到 `kt`，新开一个终端就好。更新用 `kt self-update`，卸载用 `kt self-uninstall`，细节见[终端命令](terminal-commands.md)。

有现成安装版的平台：Linux x64 / arm64（需要 glibc 2.28 及以上，即 Debian 10、Ubuntu 20.04、RHEL 8 或更新版本；Alpine 不行）、Apple 芯片的 macOS、Windows x64。其他平台请用 pip。

### 用包管理器安装

从 KT 3.0 起，也可以用 apt、dnf、Homebrew 或 winget 安装（winget 要等微软审核通过）：见[包管理器](package-managers.md)。要走网络代理，或在公司内网：见[公司与学校网络](company-networks.md)。下载很慢或连不上（例如在中国大陆）时，见[下载不动时](downloads.md)。

### 用 pip 安装（在自己的 Python 代码里用 KT）

要把 KohakuTerrarium 当 Python 库用，或者运行环境本来就由你自己管？那就用 pip 装进虚拟环境（只测试过 Python 3.12 及以上；如果用 3.15，请装 3.15.2 或更新版本，更早的版本可能让 KT 在启动时出错；现在的 Linux 发行版不让你在虚拟环境外面 `pip install`）：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
# optional extras: pip install "kohakuterrarium[full]"; the terminal front end that kt opens: "kohakuterrarium[ktui]"
```

装好就有 `kt` 命令了，验证一下：

```bash
kt --version
```

<a id="从原始码安装用于开发"></a>

### 从源代码安装（开发用）

```bash
git clone https://github.com/Kohaku-Lab/KohakuTerrarium.git
cd KohakuTerrarium
uv pip install -e ".[dev]"
```

要让 `kt web` 或 `kt app` 能提供网页界面，先把前端构建一次：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

不构建的话，这两个命令都启动不了。

## 2. 设置

```bash
kt setup
```

它会依次列出几类接法：

1. 这台电脑上已经有的：Codex CLI 的 ChatGPT 登录、Grok 登录、环境变量里的密钥、正在运行的模型服务器（比如 Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX）、已登录的 Claude Code 或 Google Antigravity；
2. 你能用的订阅：ChatGPT、Claude Code、Google Antigravity、Grok；
3. OpenRouter、粘贴密钥，或者填你自己的模型服务器、其他供应商的地址（需要的话再填密钥和 API 类型）。

别的程序的登录信息，只有你选了这个登录或它的某个模型时，KT 才会去读；`kt setup --forget` 可以撤销。选了 Codex CLI 的登录后，它仍然存在 CLI 自己的文件里，KT 在那里给它续期，两边都能一直用。

选好之后，KT 发一个很短的请求，看模型是不是真能回话，能回话才保存全部设置。接着问两件事：生物改东西之前要不要先问你；用现成的生物，还是自己的。然后第一个对话就打开了。

还没有任何账号？选列表末尾的演示：在练习文件夹里上五节短课，回答是事先写好的。想用自己的模型上同样的课，到设置 → **认识 KT**，或者运行 `kt setup --tutorial`。课上完后，等你开了自己的对话，练习对话会自动结束，记录还留在历史里。

网页仪表盘、桌面应用和终端界面打开后，先问你要哪一种：一只陪你干活的生物，还是一只自己照看事情的 [Gems](gems.md)。走哪条路，用到什么才问什么：还没有模型就问模型；选生物的话，再问上面那两件事。路上要装的东西（比如 Claude Code 或 `kt-biome`），离开页面、刷新或先去做别的都会接着装，开始页有一行字告诉你还剩什么。接上模型以后就是平常的开始页，上面多了“你想怎么开始？”：可以关掉，关了就不再出现，开过对话后也会消失。选现成的生物或自己的生物，会打开新对话的窗口让你选文件夹；只想试试，那里有练习文件夹。点开始页上的**一步一步带我做**，或者设置 → **供应商**里的**添加供应商**，KT 一次带你走通一种接法：ChatGPT 订阅、Claude Code 或 Google Antigravity（从安装开始）、OpenRouter 密钥，或其他供应商。以后想改：模型在设置 → **供应商**，要不要先问你在设置 → **行为**。开了账号的服务器只有管理员能做设置，其他人只会看到提示：主机还没设置好。

旁边还会推荐几个包，有没有模型都能装：带现成生物和团队的 `kt-biome`（应用里自带）；电脑上装了 Claude Code 或 Google Antigravity 时，还有 `kt-claude-code` 或 `kt-agy`。`kt-biome` 点一下就装好；对应某个程序的包，在你[连接它](connect-agents.md)的地方安装。之后实验室页面和终端界面里的一行提示会列出还没装的包，直到你装上，或者点**不用了**；在终端里，这个操作在 `/setup`。资源库把它们排在最前面。

Android 应用在这一切之前先问一件事：**连到我的电脑**（KT 跑在电脑上，手机只当它的屏幕），还是**在这部手机上运行**（KT 和生物都跑在应用里）。两种可以并存，见 [Android 应用](use-from-outside.md#android-应用)。如果 KT 就跑在手机上，Claude Code 和 Antigravity 可以[直接装在手机里](connect-agents.md#在-android-应用里不需要电脑)。Grok 只能在电脑上运行：点**连接电脑上的 KT** 就能连过去。

各个页面会在你第一次用到时自己教你。Studio 先问：要它带你养出第一只生物，还是你自己逛。第一次打开带关系图的对话，第一次看到有第二只生物后的频道、画布、资源库，或者其他机器、从外面使用、电脑操作这几项设置时，会有个框指出该点哪里，一共三到五步，做的都是真操作。点**跳过**、按 `Esc` 或转头做别的事，引导就结束，以后不会自己再弹出来，换一台设备也一样。想再看一遍，点页面上的灯泡；全部引导都在设置 → **认识 KT**。已经有对话的老用户只会看到灯泡。

空白的聊天页上，“要让 … 做什么？”下面写着这只生物在哪个工作目录干活。发出第一条消息之前，可以在那儿换一个目录，旁边还没干过活的生物会跟着换。之后想改某一只生物的目录，到对话设置的工作区里改。

接下来两节，是把同样的事手动做一遍。

## 3. 安装默认生物包

`kt-biome` 里有生物 `general`、`swe`、`researcher`，以及团队（生态瓶）`swe_team`、`deep_research`、`adaptive_team`。

```bash
kt install @kt-biome
kt list
```

装好的包在 `~/.kohakuterrarium/packages/<name>/`，用 `@<package>/path` 这种写法引用。

<a id="4-验证模型供应商"></a>

## 4. 添加供应商

选一种：

**Codex（ChatGPT 订阅，不用 API 密钥）**
```bash
kt login codex
kt model default codex/gpt-6.2-sol
```

浏览器会打开 ChatGPT 的登录页，登录完自己跳回 KT；登录信息存到 `~/.kohakuterrarium/codex-auth.json`。如果是 SSH 连过来的，或者机器没有桌面环境，你拿到的会是一个网址和一个验证码，在任何设备上输入都行；想直接用这种方式，运行 `kt login codex --device-auth`。

**兼容 OpenAI 的供应商（API 密钥）**
```bash
kt config key set openai          # prompts for key
kt config llm add                 # asks for the model and its name
kt model default <name>
```

**其他供应商**：`anthropic`、`openrouter`、`gemini`、`kimi-code`、`glm-coding` 等都是内置后端。完整列表看 `kt config provider list`，细节见[配置文件](configuration.md)。

## 5. 运行一只生物

```bash
kt ui @kt-biome/creatures/swe
```

你会进到[终端界面](ktui.md)，对面是写代码的生物 SWE。直接打字提要求，它会在当前工作目录里用 shell、文件和编辑工具干活。一轮正在跑的时候，按两下 Esc 让它停下。没有东西在跑时，按两下 Ctrl+C 或输入 `/exit` 退出，ktui 会打印出继续这个对话的命令。`F1` 查看所有按键。只敲 `kt` 打开的是同一个界面，用的是你在设置时选的生物。

没有人守在终端前的场合（[脚本或 CI](scripts.md)），直接交给生物一个任务，回答输出到 stdout：

```bash
kt run @kt-biome/creatures/swe --task "summarize the README"
```

只在这一次换个模型：

```bash
kt ui @kt-biome/creatures/swe --llm anthropic/claude-opus-5.6
```

## 6. 继续对话

对话会自动保存到 `~/.kohakuterrarium/sessions/*.kohakutr`（加了 `--no-session` 除外）。任何一个旧对话都能接着做：

```bash
kt resume --last                # most recent
kt resume                       # interactive picker
kt resume "Shopping list"       # by title or file name
```

KT 按保存的配置重建生物，重放聊天记录，重新注册可恢复的触发器，并恢复记忆和频道历史。完整的保存机制见[对话与继续](sessions.md)。

<a id="7-搜索会话历史提示"></a>

## 7. 搜索历史对话（提示）

对话记录是按结构存下来的，可以当成一个小型本地知识库来搜：

```bash
kt embedding ~/.kohakuterrarium/sessions/<name>.kohakutr
kt search <name> "auth bug"
```

完整步骤见[历史搜索](history-search.md)。

<a id="8-开启-web-ui-或桌面应用程式"></a>

## 8. 打开网页界面或桌面应用

```bash
kt web           # local web server at http://127.0.0.1:8001
kt app           # a window of its own; with pip: pip install "kohakuterrarium[desktop]"
```

想让它在终端关掉后继续运行，就用守护进程：

```bash
kt serve start
kt serve status
kt serve logs --follow
kt serve stop
```

什么时候用哪一种，见[用服务器提供 KT](serving.md)。

## 常见问题

- **KT 提示自己缺了文件，或各部分对不上。** 可能是更新中途断了，也可能是别的包动了 KT 依赖的某个库。运行它给出的命令就行，对话和设置不会丢。`kt doctor` 会列出所有问题。
- **挪过安装目录或更新中途断掉之后，找不到 `kt`，或它说找不到自己的 Python。** 这时 KT 的任何部分都跑不起来，按当初的方式重装一遍，比如 `<folder>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 上是 `<folder>\Scripts\python.exe`）。
- **更新了却没变化，`kt --version` 还是旧版本号。** `PATH` 里还有另一个 KT 排在前面，比如应用带的那个排在 pip 装的前面。`kt --version` 会把它们全列出来，并给出删掉每一个的命令。
- **`kt login codex` 没弹出浏览器。** 在同一台电脑的浏览器里打开命令行打印的网址；或者用 `kt login codex --device-auth`，在任意设备上输入验证码。浏览器要回调这台电脑的 1455 或 1457 端口；两个都被占了，KT 会自动改用验证码。
- **`kt web` 提示找不到 `web_dist`。** 前端没构建。运行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。从 PyPI 装的版本已经带了构建好的文件。
- **写 `~/.kohakuterrarium/` 时报 `Permission denied`。** 这个目录是框架第一次运行时创建的。如果它已经存在但属于别的用户（`sudo pip install` 之后常见），把属主改回来：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 提示还没有模型。** 因为没连接任何模型。运行 `kt setup` 或 `kt model default <name>`，或者加上 `--llm <name>`。
- **生物说没有可用的模型，或说你没登录 Codex。** 设好密钥或运行 `kt login codex`，然后把消息再发一次：已经打开的对话会直接用上，聊天记录也还在。
- **Claude Code 或 Antigravity 要你登录。** KT 不能替你登录它们。在生物干活的那台电脑上开个终端，运行提示里给出的命令（`claude auth login`、`agy acp --login`），再回聊天里继续。在手机应用里：设置 → **Claude Code、Codex、agy…** → **在团队里工作**，展开对应那一行，点**登录**。
- **订阅套餐的额度用完了。** 如果 6 小时内能恢复，生物会等着，到时自己接着做。否则提示里会写什么时候恢复，在那之前先换个模型。
- **不确定模型到底能不能用。** `kt doctor` 检查凭据在不在；`kt doctor --ping` 拿这些凭据实际请求一次。
- **`kt app` 说需要 pywebview。** 运行它给出的命令。Linux 上开窗口还需要[系统的 webview](desktop-app.md#linux-上的-kt-app)，没有的话 `kt app` 会改用浏览器打开。`kt web` 两样都不需要。

<a id="另请参见"></a>

## 延伸阅读

- [生物](creatures.md)：怎么继承或改造开箱即用的 Agent。
- [对话与继续](sessions.md)：继续对话的规则和压缩。
- [用服务器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 怎么选。
- [命令行参考](../reference/cli.md)：全部命令和选项。

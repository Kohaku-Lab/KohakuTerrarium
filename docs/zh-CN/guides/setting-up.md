---
title: 各种安装和设置方式
summary: "安装 KohakuTerrarium 的所有方式、第一次设置会问什么和找什么、入门课，以及 KT 启动不了怎么办。"
tags:
  - guides
  - install
  - setup
---

# 各种安装和设置方式

最短的路在[快速开始](getting-started.md)。这里是其他装法，以及哪里不对时该怎么办。

## 选哪一种

| 你想要 | 用这个 |
|---|---|
| 带窗口、图标和自动更新 | 从[下载页](https://terrarium.kohaku-lab.org/download)下载桌面应用。见[桌面应用](desktop-app.md) |
| 终端，加浏览器里的网页 | [一行命令](terminal-commands.md#用一行命令安装) |
| 跟系统一起更新 | apt、dnf、Homebrew、winget。见[包管理器](package-managers.md) |
| 在自己的 Python 代码里用 KT | [pip](#用-pip-安装) |
| 装在服务器上 | [用服务器提供 KT](serving.md)、[Docker](deployment-docker.md) |
| 让 KT 直接跑在手机上 | [Android 应用](use-from-outside.md#android-应用) |

一行命令的装法不需要管理员权限，也不用自己先装 Python。下载约 150 MB，装好约占 600 MB 磁盘。有现成版本的平台：Linux x64 和 arm64
（glibc 2.28 及以上，即 Debian 10、Ubuntu 20.04、RHEL 8 或更新版本）、Apple 芯片的 macOS、Windows x64。其他平台（包括 Alpine）请用 pip。

要走网络代理或在公司内网：见[公司与学校网络](company-networks.md)。下载很慢或连不上（例如在中国大陆）：见[下载不动时](downloads.md)。

## 用 pip 安装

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

## 从源代码安装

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

## `kt setup` 找什么、问什么

它先列出在你电脑上找到的东西：

- Codex CLI 的 ChatGPT 登录、Grok 登录、已登录的 Claude Code 或 Google Antigravity，
- 环境变量里的密钥，
- 正在运行的模型服务器，比如 Ollama、LM Studio、vLLM、llama.cpp、Rapid-MLX。

然后是你能用的订阅（ChatGPT、Claude Code、Google Antigravity、Grok）、OpenRouter、粘贴密钥，以及填你自己的模型服务器或其他供应商的地址。

它发一个很短的请求，看模型是不是真能回话，能回话才保存全部设置。接着你决定生物改东西之前要不要先问你，选现成的生物还是自己的，然后第一个对话就打开了。

别的程序的登录信息，只有你选了这个登录或它的某个模型时，KT 才会去读；`kt setup --forget` 可以撤销。选了 Codex CLI 的登录后，它仍然存在 CLI 自己的文件里，KT 在那里给它续期，两边都能一直用。

旁边还会推荐几个扩展包：带现成生物和团队的 `kt-biome`（应用里自带）；电脑上装了 Claude Code 或 Google Antigravity 时，还有 `kt-claude-code` 或 `kt-agy`。之后实验室页面和终端界面里的一行提示会列出还没装的扩展包，直到你装上，或者点 **暂不需要**。手动装：`kt install @kt-biome`，再 `kt list`。

## 在网页里第一次启动

网页、桌面应用和终端界面打开后，先问你要哪一种：一只陪你干活的生物，还是一只自己照看事情的 [Gems](gems.md)。走哪条路，用到什么才问什么：还没有模型就问模型；选生物的话，还问它改东西之前要不要先问你。KT 这期间在装的东西，你离开页面也会接着装。接上模型以后就是平常的开始页，上面多了几种开始的办法，可以关掉。

**一步一步带我做** 一次带你走通一种接法：ChatGPT 订阅、Claude Code 或 Google Antigravity（从安装开始）、OpenRouter 密钥，或其他供应商。开了账号的服务器只有管理员能做设置，其他人会看到提示：主机还没设置好。

如果 KT 就跑在手机上，Claude Code 和 Antigravity 可以[直接装在手机里](connect-agents.md#在-android-应用里不需要电脑)。Grok 只能在电脑上运行：点 **连接电脑上的 KT** 就能连过去。

以后想改这些回答：

| 回答 | 在哪里 |
|---|---|
| 供应商 | 设置 → **供应商** |
| 默认模型 | 设置 → **模型** |
| 生物要不要先问你 | 设置 → **行为** |

## 入门课和演示

还没有账号，就选列表末尾的演示：在练习文件夹里上五节短课，回答是事先写好的。想用自己的模型上同样的课：设置 → **认识 KT**，或运行 `kt setup --tutorial`。课上完后，等你开了自己的对话，练习对话会自动结束；它还留在历史里。

各个页面会在你第一次用到时自己教你。Studio 会问：要它带你养出第一只生物，还是你自己逛。第一次打开带关系图的对话，第一次看到第二只生物的频道、画布、资源库，或者其他机器、从外面使用、电脑操作这几项设置时，会有个框指出该点哪里，一共三到五步，做的都是真操作。点 **跳过**、按 `Esc` 或转头做别的事，引导就结束，以后不会自己再弹出来，换一台设备也一样。想再看一遍，点页面上的灯泡；全部引导都在设置 → **认识 KT**。已经有对话的老用户只会看到灯泡。

## 出问题的时候

电脑上有 Claude Code、Codex 或 Antigravity 的话，可以让它来找原因：[`kt triage`](../reference/cli.md#kt-triage) 会启动它，并告诉它你这个 KT 的情况。KT 本身启动不了时也能用。

- **KT 提示自己缺了文件，或各部分对不上。** 可能是更新中途断了，也可能是别的扩展包动了 KT 依赖的某个库。运行它给出的命令就行，对话和设置不会丢。`kt doctor` 会列出所有问题。
- **挪过安装目录或更新中途断掉之后，找不到 `kt`，或它说找不到自己的 Python。** 这时 KT 的任何部分都跑不起来，按当初的方式重装一遍，比如 `<folder>/bin/python -m pip install --force-reinstall --no-deps kohakuterrarium`（Windows 上是 `<folder>\Scripts\python.exe`）。
- **更新了却没变化，`kt --version` 还是旧版本号。** `PATH` 里还有另一个 KT 排在前面，比如应用带的那个排在 pip 装的前面。`kt --version` 会把它们全列出来，并给出删掉每一个的命令。
- **用一行命令装好了，`kt` 启动的却还是旧的。** 旧的那一个排在 `PATH` 前面，常见的是 conda 里用 pip 装的。`~/.local/bin/kt shims check` 会说出它在哪里、用什么命令卸载（Windows 上是 `& "$env:LOCALAPPDATA\KohakuTerrarium\bin\kt.cmd" shims check`）。
- **`kt login codex` 没弹出浏览器。** 在同一台电脑的浏览器里打开命令行打印的网址；或者用 `kt login codex --device-auth`，在任意设备上输入验证码。浏览器要回调这台电脑的 1455 或 1457 端口；两个都被占了，KT 会自动改用验证码。
- **`kt web` 提示找不到 `web_dist`。** 前端没构建。运行 `npm install --prefix src/kohakuterrarium-frontend && npm run build --prefix src/kohakuterrarium-frontend`。从 PyPI 装的版本已经带了构建好的文件。
- **写 `~/.kohakuterrarium/` 时报 `Permission denied`。** 这个目录是框架第一次运行时创建的。如果它已经存在但属于别的用户（`sudo pip install` 之后常见），把属主改回来：`chown -R $USER ~/.kohakuterrarium`。
- **`kt run` 提示还没有模型。** 因为没连接任何模型。运行 `kt setup` 或 `kt model default <name>`，或者加上 `--llm <name>`。
- **生物说没有可用的模型，或说你没登录 Codex。** 设好密钥或运行 `kt login codex`，然后把消息再发一次：已经打开的对话会直接用上，聊天记录也还在。
- **Claude Code 或 Antigravity 要你登录。** KT 不能替你登录它们。在生物干活的那台电脑上开个终端，运行提示里给出的命令（`claude auth login`、`agy login`），再回聊天里继续。1.5.28 之前的 agy 要改用 `agy acp --login`。在手机应用里：设置 → **Claude Code、Codex、agy…** → **在团队里工作**，展开对应那一行，点 **登录**。
- **订阅套餐的额度用完了。** 如果 6 小时内能恢复，生物会等着，到时自己接着做。否则提示里会写什么时候恢复，在那之前先换个模型。
- **不确定模型到底能不能用。** `kt doctor` 检查凭据在不在；`kt doctor --ping` 拿这些凭据实际请求一次。
- **`kt app` 说需要 pywebview。** 运行它给出的命令。Linux 上开窗口还需要[系统的 webview](desktop-app.md#linux-上的-kt-app)，没有的话 `kt app` 会改用浏览器打开。`kt web` 两样都不需要。

## 延伸阅读

- [模型与密钥](models-and-keys.md)
- [应用更新](app-update.md)
- [命令行参考](../reference/cli.md)：全部命令和选项。

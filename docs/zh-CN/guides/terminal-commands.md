---
title: 终端命令（kt、kt ui、kt attach）
summary: 一行命令把 KohakuTerrarium 装到终端里，在 ktui 里和生物一起干活，让对话在后台继续跑，以及管理这份安装。
tags:
  - guides
  - cli
  - tui
  - install
---

# 终端命令

KT 的所有功能都在一个命令里：`kt`。单独敲它，打开终端界面 [ktui](ktui.md)；后面跟别的词，就做某一件事：

| 要做什么 | 命令 |
|---|---|
| 和一只生物或一个团队一起干活 | `kt`、`kt ui <生物>`、`kt resume` |
| 连上跑在服务器里的对话（本机或远程） | `kt attach` |
| 交一个任务、读回答，[用在脚本或 CI 里](scripts.md) | `kt run <生物> --task "..."` |
| 连接模型，查看和修改设置 | `kt setup`、`kt login`、`kt model`、`kt config` |
| 找以前说过的话，看花了多少 | `kt history search`、`kt usage` |
| 安装生物和其他[扩展包](packages.md) | `kt install`、`kt update`、`kt marketplace` |
| 照看 [Gems](gems.md)、[目标](goal.md)或[外部 Agent](symbionts.md) | `kt gems`、`kt drive`、`kt link` |
| 运行[服务器](serving.md)、[用手机](use-from-outside.md)连它、添加[另一台电脑](laboratory.md) | `kt serve`、`kt client`、`kt service`、`kt admin` |
| 查哪里出了问题 | `kt doctor` |

这一页讲安装、启动和卸载；全部命令和选项见[命令参考](../reference/cli.md)。

## 用一行命令安装

Linux 和 macOS：

```sh
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

Windows PowerShell：

```powershell
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

它只装给当前用户，不需要管理员权限，也不要求你自己装过 Python：

| 装了什么 | 装在哪 |
|---|---|
| 终端用的一份 Python 和启动器；每个版本各在自己的文件夹里 | `~/.kohakuterrarium/runtime/terminal/` |
| 发布版本本身（桌面应用用的也是这些） | `~/.kohakuterrarium/runtime/versions/` |
| `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` | `~/.local/bin/`（Windows：`%LOCALAPPDATA%\KohakuTerrarium\bin\`） |

在 Windows 上，安装程序会把命令所在的目录加到你的用户 PATH 里。Linux 和 macOS 上 `~/.local/bin` 通常本来就在 PATH 里；不在的话，安装程序会往你的 shell 启动文件里加一行带标记的配置。这两种改动，`kt self-uninstall` 都会撤掉。

如果新开的终端会先找到旧的 `kt`，比如 conda 里用 pip 装的，安装程序最后会告诉你它在哪里、用什么命令卸载。在那之前，用完整路径 `~/.local/bin/kt` 启动新的。

装完后，安装程序会在同一个终端里打开 [`kt setup`](../reference/cli.md#kt-setup)。中途退出它，装好的东西不受影响。

可选项：

| | Linux / macOS（`... \| sh -s -- ...`） | Windows（在 `irm` 之前设置） |
|---|---|---|
| 发布渠道（`stable`、`beta`、`nightly`） | `--channel nightly` | `$env:KT_CHANNEL = "nightly"` |
| 不改 PATH | `KT_NO_MODIFY_PATH=1` | `$env:KT_NO_MODIFY_PATH = "1"` |
| 装完不打开设置向导 | `KT_NO_SETUP=1` | `$env:KT_NO_SETUP = "1"` |
| 不用 `~/.kohakuterrarium`，换一个目录 | `KT_CONFIG_DIR=...` | `$env:KT_CONFIG_DIR = "..."` |

现成的构建有 Linux（x64、arm64）、Apple 芯片的 macOS 和 Windows x64。其他平台请用 pip 安装（见下文）。

### 更新和卸载

```sh
kt self-update             # the newest release of your channel, installed beside the current one
kt self-update --rollback  # back to the previous one
kt self-uninstall          # remove KT; sessions, settings and keys stay
kt self-uninstall --purge  # remove those too
```

有新版本时 ktui 会提示你。新版本装在旧版本旁边，装好后一下子切过去。

### 改用 pip、pipx 或 uv

```sh
pipx install "kohakuterrarium[ktui]"     # or: uv tool install "kohakuterrarium[ktui]"
```

apt、dnf、Homebrew 和 winget 里也有 KT：见[包管理器](package-managers.md)。

`ktui` 这个可选依赖会带上 `kt ui` 需要的 kohakutui；没装它时，`kt cli` 和 `kt tui` 运行的是旧版前端。`kt self-update` 只管由启动器管理的安装；pip 装的请用 pip 更新。

### 卸载 KT，以后再回来

不管 KT 是怎么装的，`kt self-uninstall` 都能用。它先列出哪些删、哪些留，问你一次确认；如果程序本身是 pip、uv、pipx、包管理器或桌面应用装的，最后会给出删掉程序本体的那一条命令。

| | `kt self-uninstall` | 加上 `--purge` |
|---|---|---|
| 后台服务器，以及服务器和 worker 的登录时自启 | 删除 | 删除 |
| KT 生成的命令、它们加到 `PATH` 里的目录、一行安装带的运行环境 | 删除 | 删除 |
| KT 下载的东西：Chromium、`cloudflared`、`computer` 用的程序 | 删除；以后用到时 KT 会重新下载 | 删除 |
| 对话记录、设置、密钥、扩展包、常驻浏览器里的登录状态 | 留在 `~/.kohakuterrarium` | 删除 |
| 生物的桌面 | 保留 | 删除 |
| [分化出来的生物](become-two.md)用的项目副本 | 保留 | 连同分支一起删除；里面有别处没有的工作成果时保留，KT 会列出来 |
| 系统钥匙串里的密钥和登录信息 | 保留 | 删除 |

以后重装 KT，用原来的方式或换一种都行，它会接着用留下的数据。之前开了登录时自启的话，要重新打开。

要先运行它，再执行 `pip uninstall`、`uv tool uninstall`、`apt remove` 这类命令：那些命令只删程序。程序已经删掉了的话，重装一次再运行 `kt self-uninstall`，或者手动删除 `~/.kohakuterrarium/browser/program`、`~/.kohakuterrarium/computer` 和 `~/.kohakuterrarium/remote-access/programs`。

- `apt remove` 和 `dnf remove` 还会结束后台运行的服务器和 worker；更新不会。
- 终端里开着的 KT 会一直运行到你关掉它；命令会告诉你是哪个进程。
- 在 Windows 上，命令结束后文件会在后台删除，可能需要一分钟左右。这时就可以马上再装 KT。
- pip 不会删掉它给 KT 装的依赖库。如果 KT 单独用了一个虚拟环境，直接删那个目录。
- 同一台电脑上还有别的 KT 时，两边共用的东西会保留。
- `sudo kt service install` 装的服务只会列出来，并给出要让管理员执行的命令。

## `kt` 与 `kt ui`

```sh
kt                                            # the launcher
kt ui @kt-biome/creatures/general             # start a creature (or a terrarium)
kt ui general --add critic --channel reviews  # an ad-hoc team
kt resume [query | --last]                    # a saved session
kt attach [session]                           # a session running in the KT server
```

启动界面把这些列在同一个选择列表里：

- **这个项目**：当前文件夹属于某个[项目](sessions.md#项目)时，先列出它正在运行的对话，再列出保存过的。其余的在下面几类里。
- **运行中**：后台 KT 服务器里正在跑的对话。按 `enter` 连上去，按 `→` 可以选择停掉它。
- **最近**：保存过的对话，可以按标题或里面说过的内容搜。`enter` 接着聊，`→` 可以重命名、置顶、隐藏或删除。对话里的图片、视频和其他文件，只有你明确选了才会一起删。
- 各个扩展包里的**生物和生态瓶**，选中就能启动。

用 `kt ui` 时，`--inline`、`--hybrid`、`--fullscreen` 只决定这一次用哪种布局；不加就用上次记住的（用 `/renderer` 或在设置里改）。其余选项（`--llm`、`--session` / `--no-session`、`--log-level`、`--log-stderr`）和 `kt run` 一样。

### 关掉终端也不停的对话

```sh
kt ui --daemon @kt-biome/creatures/general
```

这样对话跑在后台的 KT 服务器里，而不是跑在终端里。这时 `/exit` 只是离开，它照常干活；之后在任何终端里用 `kt attach`（或启动界面的“运行中”一组）都能回来，多个终端可以同时连，网页界面也可以。连上后用 `/stop` 会在服务器里停掉它；记录还在，以后可以继续。

后台服务器就是 `kt serve` 运行的那个。当前没有在跑的话，`--daemon` 会启动一个；这样启动的服务器在最后一个对话结束两分钟后自动退出。如果服务器比你装的版本旧（它启动之后 KT 更新过），它会在没有任何对话时重启。连的是本机服务器时，“调试”页面的“日志”视图里也能看到服务器的日志。

### 别处的服务器

```sh
kt attach --url https://kt.example.org
```

打开另一台电脑上某个 KT 里的对话。那个 KT 要求主机 Token 或账号时，ktui 会向你要，并把登录信息和你的 API 密钥一起存在本机。要清掉它：在 ktui 里用 `/logout`，或运行 `kt attach --forget --url https://kt.example.org`。服务器不再认这份登录信息时，ktui 会删掉它、告诉你，然后重新问。

生物是在服务器那台电脑上干活的，所以 `@` 补全的是那边的文件，`!` 命令也在那边、在生物的工作目录里执行，命令那一行会写明是哪台电脑。没有执行命令权限的账号会收到提示。`/attach`、粘贴的路径和 `alt+v` 取的则是你面前这台电脑上的文件，ktui 会随消息一起传过去。

网页和其他终端可以同时打开同一个对话。任何一边发消息、回答、停止、做选择，其他各边立刻看到；还没发出去的草稿只有你自己看得到。

连接断了也可以继续打字。输入框上方会有一行提示连接已断开，以及还有几条消息没送到服务器。消息、对确认请求的回答、小组件里的点击、频道里的发言都先排着，连上后按原顺序发出，每条只发一次；`ctrl+x` 把最后一条排着的消息撤回到输入框。离开时，ktui 会把始终没送到服务器的内容打印出来，方便你复制。

### 第一次运行

直接运行 `kt` 就进 ktui。还没连接模型时，它会启动你的第一只生物，列出在本机找到的东西（登录状态、密钥、本地模型服务）以及其他所有连接方式。这时就可以打字了：消息先排着，有模型能回答了再发出去。接着它会问你，生物改东西之前要不要先问你。`/setup` 随时能打开同一个列表；要改某一个供应商，按 `ctrl+k` 输入设置项的名称，或用 `/login`。

从源码检出目录运行时不带任何扩展包，它会先问要不要装 `@kt-biome`。回答“n”就从一只你自己的基础生物开始；以后可以用 `kt install @kt-biome` 补装。

## `kt cli` 与 `kt tui`

- **`kt cli`** 以 inline 布局打开 ktui，内容直接进终端的回滚记录（如果你选过 hybrid 布局就用 hybrid；它不会以全屏打开）。
- **`kt tui`** 全屏打开 ktui。

参数和 `kt ui` 一样。原来的两个前端（rich prompt-toolkit CLI 和 Textual TUI）还会保留一个版本，命令名是 **`legacy-cli`** 和 **`legacy-tui`**；没装 kohakutui 时，`kt cli` / `kt tui` 跑的也是它们。

## 其他安装方式的 PATH 命令：`kt shims`

```bash
kt shims status      # where the commands are and whether they are on PATH
kt shims install     # kt / kt-ui / kt-cli / kt-tui / kt-link into ~/.local/bin
kt shims uninstall   # remove the ones it created
```

用 pip 装进虚拟环境时，命令在那个环境的 `bin/` 下；`kt shims install` 把它们链接到一个用户目录。它从不改你的 shell 配置文件：那个目录不在 PATH 上时，只打印出需要你加的那一行。Windows 上更推荐 pipx，PATH 由它替你管。

<a id="安装桌面应用时"></a>
### 装的是桌面应用时

打开 **设置 → 桌面应用 → 终端命令**。这个开关会把包装脚本写进一个当前用户的目录，并把该目录加进 PATH（Windows 上写用户级的注册表值，macOS 上是在 `~/.zprofile` 里加一段带标记的内容），不需要管理员权限；关掉开关，两样都删掉。这些脚本用的是应用自带的解释器和版本，所以应用更新，命令也跟着更新。在 Windows 上卸载应用时，这些脚本、对应的 PATH 项，以及应用设置为登录时启动的 worker 会一起移除；一行安装装的命令保持原样。`kt shims install` / `uninstall` 做同样的事，但不动 PATH；`kt shims install --add-to-path` 会把它加进 PATH。

`kt doctor` 做各项检查时，也会报告这些命令的状态。

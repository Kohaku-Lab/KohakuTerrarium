---
title: 终端命令（kt-ui、kt-cli、kt-tui）
summary: 用一行命令为终端安装 KohakuTerrarium，在 kt-ui 里和生物一起工作，让会话在后台继续，以及管理安装。
tags:
  - guides
  - cli
  - tui
  - install
---

# 终端命令

在终端里，你会用到两个命令：

- **`kt-ui`**：和生物一起工作。它打开 KohakuTerrarium 的[终端界面](ktui.md) ktui。
- **`kt`**：管理其他的事，例如设置、登录、包、`kt serve` 与更新。

`kt-cli` 与 `kt-tui` 是用固定布局打开的 `kt-ui`（见下方）；`kt ui`、`kt cli`、`kt tui` 是同样的命令，写成 `kt`
的子命令。

## 用一行命令安装

Linux 与 macOS：

```sh
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

Windows PowerShell：

```powershell
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

它只为你的用户安装，不需要管理员权限，也不需要你自己有 Python：

| 内容 | 位置 |
|---|---|
| 终端用的 Python 与启动器 | `~/.kohakuterrarium/runtime/terminal/` |
| 发布版本本身（桌面应用用的是同一份） | `~/.kohakuterrarium/runtime/versions/` |
| `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` | `~/.local/bin/`（Windows：`%LOCALAPPDATA%\KohakuTerrarium\bin\`） |

在 Windows 上，安装程序会把命令所在的文件夹加进你的用户 PATH。在 Linux 与 macOS 上，`~/.local/bin` 通常已经在
PATH 里；不在的话，安装程序会在你的 shell 启动文件加上一行有标记的设置。`kt self-uninstall` 会把它们删除。

最后，安装程序会在同一个终端打开 [`kt setup`](../reference/cli.md#kt-setup)。离开它不会影响已经完成的安装。

选项：

| | Linux / macOS（`... \| sh -s -- ...`） | Windows（写在 `irm` 之前） |
|---|---|---|
| 发布频道（`stable`、`beta`、`nightly`） | `--channel nightly` | `$env:KT_CHANNEL = "nightly"` |
| 不修改 PATH | `KT_NO_MODIFY_PATH=1` | `$env:KT_NO_MODIFY_PATH = "1"` |
| 不打开设置流程 | `KT_NO_SETUP=1` | `$env:KT_NO_SETUP = "1"` |
| 不使用 `~/.kohakuterrarium`，改放别处 | `KT_CONFIG_DIR=...` | `$env:KT_CONFIG_DIR = "..."` |

提供的版本有 Linux（x64、arm64）、Apple 芯片的 macOS 与 Windows x64。其他系统请用 pip 安装（见下方）。

### 更新与删除

```sh
kt self-update             # 你的频道里最新的版本，装在当前版本的旁边
kt self-update --rollback  # 回到上一个版本
kt self-uninstall          # 卸载 KT，会话、设置与密钥会留下
kt self-uninstall --purge  # 连这些也删除
```

有新版本时，`kt-ui` 会告诉你。新旧版本并排安装，一次切换过去。

### 改用 pip、pipx 或 uv

```sh
pipx install "kohakuterrarium[ktui]"     # 或：uv tool install "kohakuterrarium[ktui]"
```

`ktui` 这个可选包会带来 `kt-ui` 需要的 kohakutui；没有它时，`kt-cli` 与 `kt-tui` 会运行较早的前端。
`kt self-update` 只用于启动器管理的安装；用 pip 安装的请用 pip 更新。

### 卸载 KT，以后再回来

不管 KT 是怎么安装的，都用 `kt self-uninstall`。它会列出要删除和要留下的东西，问你一次；如果程序本身是 pip、uv、pipx、包管理器或桌面应用装的，最后会告诉你删除程序的那一行命令。

| | `kt self-uninstall` | 加上 `--purge` |
|---|---|---|
| 后台服务器，以及服务器与 worker 的登录启动 | 删除 | 删除 |
| KT 做的命令、它们在 `PATH` 里的位置、一行安装的运行环境 | 删除 | 删除 |
| KT 下载的东西：Chromium、`cloudflared`、`computer` 用的程序 | 删除；需要时 KT 会再下载 | 删除 |
| 会话、设置、密钥、包、保留浏览器的登录 | 留在 `~/.kohakuterrarium` | 删除 |
| 生物的桌面 | 留下 | 删除 |
| 系统密钥链里的密钥与登录 | 留下 | 删除 |

再装一次 KT，用同样或别的方式都行，它会接着用留下的东西。原本有登录启动的话，请再打开一次。

请在 `pip uninstall`、`uv tool uninstall`、`apt remove` 之类的命令之前运行：那些只删除程序。程序已经删掉的话，再装一次并运行 `kt self-uninstall`，或自己删除 `~/.kohakuterrarium/browser/program`、`~/.kohakuterrarium/computer` 和 `~/.kohakuterrarium/remote-access/programs`。

- `apt remove` 和 `dnf remove` 也会结束后台的服务器与 worker，更新时不会。
- 开在终端里的 KT 会继续运行，直到你关掉它；命令会写出它的进程编号。
- pip 会留下它为 KT 安装的库。KT 有自己的虚拟环境时，删除那个文件夹即可。
- 同一台电脑上还有别的 KT 时，两者共用的东西会留下。
- `sudo kt service install` 建立的服务只会列出来，并附上给管理员的命令。

## `kt-ui`

```sh
kt-ui                                         # 启动画面
kt-ui @kt-biome/creatures/general             # 启动一只生物（或一个生态瓶）
kt-ui general --add critic --channel reviews  # 临时组成的团队
kt-ui resume [query | --last]                 # 已保存的会话
kt-ui attach [session]                        # 在 KT 服务器里运行的会话
```

启动画面在同一份列表里列出：

- **运行中**：在后台的 KT 服务器里运行的会话。`enter` 连上去，`→` 可以停止它。
- **最近**：已保存的会话，用标题或你在里面说过的话搜索。`enter` 继续，`→` 可以重命名或删除。只有在你选择时，才会一起删除它的
  图片、视频与其他文件。
- 每个包的**生物与生态瓶**，可以直接启动。

`--inline`、`--hybrid`、`--fullscreen` 选择这一次的布局，不写就用记住的那一个（用 `/renderer` 或在设置
里修改）。其他选项（`--llm`、`--session` / `--no-session`、`--log-level`、`--log-stderr`）和 `kt run` 相同。

### 关掉终端后仍继续的会话

```sh
kt-ui --daemon @kt-biome/creatures/general
```

这会让会话在后台的 KT 服务器里运行，而不是在终端里。`/exit` 离开后它会继续工作；`kt-ui attach`（或启动画面的
“运行中”）可以从任何终端回到它，也可以同时从好几个终端或网页界面连上。连着的时候，`/stop` 会在服务器里停止
它；它仍然保存着，可以恢复。

后台服务器就是 `kt serve` 运行的那一个。没有服务器时，`--daemon` 会启动一个，并在最后一个会话结束两分钟后自行
停止。服务器比当前安装的版本旧时（启动之后更新过），会在没有会话时重新启动。连着这台机器上的服务器时，调试
页面的日志也会显示服务器的日志。

### 别处的服务器

```sh
kt-ui attach --url https://kt.example.org
```

会打开另一台电脑上的 KT 里的会话。那个 KT 要求 host token 或账号时，ktui 会问你，并把登录和
API 密钥一起记在这台电脑上。要忘记它：在 ktui 里用 `/logout`，或运行 `kt attach --forget --url https://kt.example.org`。
服务器不再接受时，ktui 会忘记它、说明原因，再问一次。

生物在服务器那台电脑上工作，所以 `@` 补全的是那里的文件，`!` 命令也在那里、在生物的文件夹运行，那一行会写出是哪台电脑。
不能运行命令的账号会看到说明。`/attach`、粘贴的路径和 `alt+v` 用的是你面前这台电脑的文件，ktui 会随消息一起发过去。

网页和其他终端可以同时打开同一个会话。别人发送、回答、停止和选择的，每一边都会马上显示；还没发送的文字只有你自己有。

连接中断时可以继续输入。输入框上方有一行会说连接中断了，还有几条消息没有到服务器。消息、对询问的回答、小工具里的点击和频道里的发言
都会等着，连接恢复后按顺序发出，每条只发一次；`ctrl+x` 把最后一条等着的消息拿回输入框。离开时，ktui 会打印始终没有
到达服务器的内容，方便你复制。

### 第一次运行

单独运行 `kt` 会打开 `kt-ui`。还没有连接模型时，它会启动你的第一只生物，并列出在这台电脑上找到的登录、密钥与本机模型
服务器，以及其他所有连接方式。你可以先输入：消息会等着，有模型可以回答时就送出。接着它会问，生物在改东西之前要不要先
问你。`/setup` 随时可以打开同一份列表；`ctrl+k` 加上设置的名称，或 `/login`，可以修改个别的供应商。

从源码运行时没有任何包，它会先问要不要安装 `@kt-biome`。回答「n」就从一只你自己的简单生物开始；之后可以用
`kt install @kt-biome` 安装。

## `kt-cli` 与 `kt-tui`

- **`kt-cli`** 以 `inline` 布局打开 `kt-ui`，对话就在终端的滚动内容里（你选过 `hybrid` 时就用它；不会打开全屏）。
- **`kt-tui`** 以全屏打开 `kt-ui`。

它们的参数和 `kt-ui` 相同。较早的前端，也就是 rich prompt-toolkit CLI 与 Textual TUI，在这一个版本里仍可用
**`legacy-cli`** 与 **`legacy-tui`** 打开；没有安装 kohakutui 时，`kt-cli` / `kt-tui` 运行的也是它们。

## 其他安装方式的命令：`kt shims`

```bash
kt shims status      # 命令在哪里、有没有在 PATH 上
kt shims install     # 把 kt / kt-ui / kt-cli / kt-tui / kt-link 放进 ~/.local/bin
kt shims uninstall   # 删除它创建的那些
```

用 pip 装在虚拟环境时，命令在那个环境的 `bin/` 里；`kt shims install` 会把它们链接到用户的文件夹。它不会修改你的
shell 配置文件：文件夹不在 PATH 上时，它会打印出要加的那一行。在 Windows 上建议用 pipx，它会替你管理 PATH。

### 安装桌面应用时

打开 **设置 → 桌面应用 → 终端命令**。这个开关会把命令写进用户的文件夹并加进 PATH（Windows 是用户的注册表值，
macOS 是 `~/.zprofile` 里一段有标记的设置），不需要管理员权限；关掉就会把两者删除。这些命令使用应用内置的解释器与
版本，所以会跟着应用更新。在 Windows 上卸载应用时，这些命令、它们的 PATH 设置和由应用在登录时启动的工作节点
会一起移除；一行安装的命令保持不变。`kt shims install` / `uninstall` 做同样的事，但不动 PATH。

`kt doctor` 在其他检查之外，也会列出这些命令的状态。

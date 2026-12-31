---
title: 命令行参考
summary: kt 的每个子命令和选项：运行、继续、连接、扩展包、模型、搜索、Drive 记录、网页服务器、多台机器、管理、扩展和 MCP。
tags:
  - reference
  - cli
---

# 命令行参考

这里列出 `kt` 的每个命令、子命令和选项。命令行是给使用和运维 KT 的人操作框架用的：启动生物和生态瓶、管理扩展包、配置 LLM、提供网页界面、搜索保存下来的对话记录。

生物、生态瓶和特权生物分别是什么，看[适用范围](../concepts/boundaries.md)。想按任务上手，看[快速开始](../guides/getting-started.md)和[生物](../guides/creatures.md)。

## 入口

- `kt`：安装后就有的命令。
- `python -m kohakuterrarium`：效果一样。
- 只输 `kt`、不带子命令，会打开终端界面（[`kt ui`](#kt-uikt-clikt-tui)）。刚装好时它会先让你添加供应商。没有终端时（脚本、管道）则打印帮助。`kt app` 打开桌面窗口；双击图标打开打包版应用也一样。

## 全局选项

| 选项 | 用途 |
|---|---|
| `--version` | 打印版本、安装来源、扩展包路径、Python 版本、Python 可执行文件和 git commit（在 git 检出的代码里还带分支）。 |
| `--verbose` | 和 `--version` 一起用，再打印完整的 commit、系统、处理器、当前文件夹和 `$VIRTUAL_ENV`。 |

## 语言

`kt` 连同它的帮助和提问，都用这台电脑的语言：英文、繁体或简体中文、日文、韩文或德文，[判断方式和斜杠命令一样](builtins.md#用户命令)。只想让某一条命令换一种语言，设置 `LC_ALL`：

```bash
LC_ALL=en_US.UTF-8 kt serve status
```

PowerShell 里写 `$env:LC_ALL = "en_US.UTF-8"`，对之后的所有命令都生效。退出码、`--json` 的字段和日志在任何语言下都一样。

---

## 核心命令

### `kt run`

运行一只生物，或一份生态瓶配方。

```
kt run <agent_path> [flags]
```

位置参数：

- `agent_path`：生物文件夹（里面有 `config.yaml`）、生态瓶配方（含 `terrarium.yaml` 的文件夹，或这个文件本身），或 `@kt-biome/creatures/swe` 这样的扩展包引用。

选项：

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--log-level` | `DEBUG\|INFO\|WARNING\|ERROR` | `INFO` | 根日志记录器的级别。 |
| `--log-stderr` | `auto\|on\|off` | `auto` | 让日志也显示在终端（stderr）；不管怎样，日志都会写进 `~/.kohakuterrarium/logs/` 下的文件。`auto` = 给了 `--log-level` 且 `--mode` 不是 `cli`、`tui`、`ktui` 时显示；没给 `--log-level` 就只显示错误，而跑任务、手动输入或用管道送入文字时，连错误日志也不显示，因为运行本身会把错误打印出来。`on` = 总是显示；`off` = 从不显示。需要在 stderr 拿到完整日志的服务，用 `--log-stderr on` 启动。 |
| `--session` | path | 自动 | 要写入的记录文件；相对路径从当前文件夹算起。不给路径时，在记录文件夹里新建一个。 |
| `--no-session` | flag | （无） | 什么都不保存。 |
| `--llm` | str | （无） | 换一个模型配置，对配方里的每只生物都生效（例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`）。可以带上变体选择器，见[配置文件参考](configuration.md#变体选择器)。模型的其他设置也这样只对一次运行生效，例如[回答的最大长度](configuration.md#codex-后端的输出上限)。 |
| `--mode` | `cli\|plain\|tui\|ktui\|none` | 配置里的 I/O | `cli`：直接在终端滚动区里的 rich CLI。`tui`：全屏 TUI，配方里的每只生物、每个频道各占一个标签页。`ktui`：`kt ui` 用的前端。`plain`：一行行输入文字，输出纯文本，不管配置里写的是什么输入输出；工具调用前的询问，或队友提出的问题，用你输入的下一行回答；运行配方时，由 root（或第一只生物）和你对话。不给这个选项或给 `none` 时不挂任何界面，由生物自己配置的输入和输出驱动，机器人和监听程序需要这样。配方里的生物同样用各自配置的输入，读终端的那种除外。不给这个选项、又是在终端里运行，而且没有哪个成员带触发器、启动提示词或这类输入时，你输入的文字交给 root（或第一只生物），除非它自己的 `input` 不是终端类的；想看到整个团队就指定一种模式。`none` 从不读终端。在终端里，`/exit` 或输入结束会结束运行；没有终端时见下文。 |
| `--add` | path or package ref | （无） | 往同一个团队里再加一只生物；和你自己添加的生物一样，它是特权生物。可重复使用。 |
| `--at` | 地点 | （无） | 让生物[在服务器或容器里工作](../guides/work-elsewhere.md)：`user@host:/folder`、SSH 配置文件里的名称、`container:NAME:/folder`，或你保存过的地点。用在团队时，没有自己指定地点的成员都按这个来。 |
| `--package-tools` | flag | （无） | 搭配 `--at`：也使用扩展包里没有说明在哪里工作的工具。它们在这台电脑上运行。 |
| `--channel` | str | （无） | 创建一个公共频道，团队里的每只生物都收听它，也都能往里发言。可重复使用。 |
| `--task` | str | （无） | 把这段输入交给生物（配方则交给 root），做完就退出。见下文和[在脚本里使用 KT](../guides/scripts.md)。 |
| `--task-file` | path | （无） | 和 `--task` 一样，只是从文件读输入（`-` = stdin）。按 UTF-8 读，读不了就按系统编码。同时给了 `--task` 时，文件内容接在它的文字后面。 |
| `--task-foreground` | flag | （无） | 配合 `--task`：所有工具和子代理调用都在前台执行，也不向模型提供后台执行。等同于在生物配置里写 `background_jobs: false`。 |
| `--task-timeout` | 秒 | （无） | 超过这个时间就放弃任务，后台任务和它们引出的后续几轮都算在内。等一个没人能回答的问题也算时间。`inf` 表示不限时间。 |
| `--task-background-wait` | 秒 | 见下文 | 只剩后台任务在跑的时间超过这个值就放弃。`0` 表示第一轮结束就退出，`inf` 表示不管多久都等每个任务跑完。 |
| `--json` | flag | （无） | 跑任务时用：[以 JSON 打印回答](../guides/scripts.md#json-格式的回答)，附带退出码、错误、Session ID、模型、提问、工具、Token（不含子代理和含子代理两种）和耗时秒数。 |

行为：

- `@package/...` 会解析到 `~/.kohakuterrarium/packages/<pkg>/...`；可编辑安装的扩展包，会顺着 `.link` 指针找过去。
- 除非给了 `--no-session`，否则会在 `~/.kohakuterrarium/sessions/` 下自动建一个 `.kohakutr` 记录文件。
- 退出时打印继续这个对话的命令，对话有标题就用标题。什么都没发生过的对话不会保留，也就不打印这条提示。
- 在 Rich CLI 模式下，Ctrl+C 打断当前这一轮；空闲时连按两次 Ctrl+C（或 Ctrl+D / `/exit`）正常退出。

没有终端时（脚本、定时任务、管道）：

```bash
printf 'What changed?\nWrite it down.\n' | kt run @kt-biome/creatures/general > answers.txt
```

- 本来由人一行行输入的地方，改读标准输入：每一行是单独的一轮，空行跳过，`/` 命令照常可用。
- 读到末尾后，正在进行的那一轮和后台任务会先做完（和 `--task` 一样，只在等请求的服务器除外），然后命令退出：退出码 `0`；如果有某一轮失败，或输入读不了，则是 `1`。`/exit` 在它前面那一轮结束后立刻退出。
- 还会被触发器唤醒的生物，或团队另有自己的输入来源时，会一直运行到你停掉它，除非那些行里有 `/exit`。
- 模型服务没有响应时，这一轮直接失败，除非有设置让它[等](configuration.md#服务没有响应时)。
- 回答写到 stdout；错误和继续对话的提示写到 stderr。`ask` 发出的提问会被告知这里没有人；`permgate` 的询问会一直等着，stderr 里写明是哪一个。

跑一个任务然后退出（`--task` / `--task-file`）：

```bash
kt run @kt-biome/creatures/swe --llm anthropic/claude-sonnet-5.6 \
  --no-session --task-file task.md > result.md
```

- 生物把输入当作一轮来执行，工具和子代理都算在内。只要还有后台任务在跑，进程就不退出：任务的结果会引出新的一轮，这类任务全部结束后进程才退出。只剩后台任务在跑时，它们的名字会打印到 stderr，之后每小时再打印一次。
- 生物启动的服务器（比如开发服务器）不会把进程一直拖住：别的事都做完了，而它已经有一分钟只在端口上监听、没有任何连接、也没有任何输出，stderr 就写出它的名字，运行以 `0` 结束，服务器也随之结束。加上 `--task-background-wait inf` 则连它也等，直到你停掉它。其他永远不会结束的命令（比如监视文件的）一律会等；服务器旁边还有别的程序在跑的命令（比如自带服务器的测试）也一样。
- 以 `/` 开头的 `--task` 是命令或技能，和在聊天里一样：`--task "/release 1.2"`。命令的输出写到 stdout。在 Git Bash 里要先设 `MSYS_NO_PATHCONV=1`，否则 `/release` 会被改成一个路径。`--task-file` 里的文字永远不会当成命令。
- 写到 stdout 的只有最后一条有内容的回复。错误、没人能回答的问题和继续对话的提示写到 stderr。生物配置的输入和默认输出不会挂载。
- 配方也能这样跑：任务交给 root，所有成员都不再干活时运行结束，root 的最后一条回复就是答案。各项上限按 root 计，`--task-timeout` 则管整个团队。
- 退出码：`0` 运行完成；`1` 运行失败（或生物启动不了，包括模型没有凭据）；`124` 超过了 `--task-timeout` 或 `--task-background-wait`；`130` 被中断；`143`、`129` 分别是被 `SIGTERM`、`SIGHUP` 结束；`2` 参数无法使用。
- 模型服务没有响应时，运行以 `1` 失败。想让它改为[等待](configuration.md#服务没有响应时)，运行 `kt config provider outage NAME on`，或在生物配置的 `controller:` 下写 `outage: true`。
- 不能和 `--mode cli|tui|ktui` 一起用。
- 超过上限时，或用 `--task-background-wait 0` 结束运行时，还在跑的后台任务随进程一起停掉。

### `kt resume`

继续之前的对话。是单只 Agent 还是生态瓶，从记录文件里自动判断。

```
kt resume [session] [flags]
```

位置参数：

- `session`：标题（没标题的，用列表里显示的那段文字）、文件名、二者的一部分，或完整路径。不给时弹出交互式选择列表，列出最近的 10 个对话。在某个[项目](../guides/sessions.md#项目)的文件夹里，先列出这个项目的，最多 10 个，再列出至少 3 个其他的。

选项：

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--pwd` | path | 记录里存的 cwd | 换一个工作目录。原来的文件夹没了时，在终端里会问你换哪个；没有终端时必须给这个选项。 |
| `--last` | flag | （无） | 不询问，直接继续最近的那个。 |
| `--log-level` | 同 `kt run` | | |
| `--log-stderr` | 同 `kt run` | `auto` | `on` 让日志也显示在终端。 |
| `--mode` | `cli\|plain\|tui\|ktui` | `ktui` | `ktui` 打开 `kt ui` 的前端，`cli` 和 `plain` 打开 rich CLI，`tui` 打开全屏 TUI。没有终端时，`plain` 或不给这个选项会逐行读标准输入，和 `kt run` 一样。 |
| `--here` | flag | （无） | 对话原本在某个 worker 上，改到这台电脑上继续。不加时仍在那个 worker 上继续。 |
| `--task`、`--task-file`、`--task-timeout`、`--task-background-wait`、`--json` | 同 `kt run` | | 在这个对话里给生物一个任务，做完就退出。 |
| `--missing-images` | `ignore\|warn\|error` | 询问 | 保存的聊天记录里有图片找不到了时怎么办。不给时，在终端里会问你。 |
| `--all-parts` | flag | （无） | [从别处来的对话](../guides/sessions.md#从别处来的记录)里，有些程序、代码、地址和文件夹只在它的记录文件里写着，加这个选项就一并使用，并随这个对话记住。不加时，在终端里会问一次。 |
| `--llm` | str | | 继续时换一个模型配置。支持变体选择器的简写。 |

行为：

- `.kohakutr` 和旧的 `.kt` 扩展名都接受，并自动去掉。
- 匹配到好几个时（比如两个标题相同），会列出来让你选。列表和提问都写到 stderr，所以 stdout 上只有 `--json` 的结果。不在终端里运行时不会问，也不会读标准输入：命令只把匹配到的列到 stderr，然后以 `2` 退出。其他要指定对话的命令也一样。
- 别人送你的珍珠没有对话，所以不会出现在这个列表里。
- worker 上的对话也在列表里，并标着它在哪台机器（`在 bay 上`）。它由这台电脑上运行着的 KT（`kt serve` 或应用）在那个 worker 上继续，ktui 里的显示方式和 `kt attach` 一样：离开 ktui 后它接着运行。`cli` 和 `plain` 以行内布局打开 ktui，`tui` 打开全屏；任务和标准输入的各行也在那边执行。`--pwd` 指的是 worker 上的文件夹。worker 离线或没有 KT 在运行时，打印一句话说明，退出码为 `1`。
- 如果这台电脑上的某个 KT 正开着这个对话，`--task` 或标准输入的各行就交给那个 KT 执行，输出和退出码与 `kt run` 相同。对话保持打开；Ctrl+C 停掉这次的工作。

### `kt list`

列出已安装的扩展包和本地生物。落后版本的扩展包会多一行，写着新版本号和升级用的命令（[有新版的时候](../guides/packages.md#有新版的时候)）。

```
kt list [--path agents]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--path` | str | `agents` | 除已安装的扩展包外，再扫描一个本地文件夹。主要用于当前目录是带 `agents/` 文件夹的项目；不管 `--path` 是什么，已安装的扩展包总会列出来。 |

### `kt info`

打印一份生物配置的名称、描述、模型、工具、子代理、插件和文件。

```
kt info <agent_path>
```

---

<a id="kt-ui-kt-cli-kt-tui"></a>

### `kt ui`、`kt cli`、`kt tui`

在终端前端 ktui 里和 Agent 一起干活：`kt ui` 用上次记住的布局打开，`kt cli` 用行内或混合布局，`kt tui` 用全屏。命令 `kt-ui`、`kt-cli`、`kt-tui` 就是这三条的连写版本。见[终端命令](../guides/terminal-commands.md)。

```
kt ui [creature or recipe] [flags]
kt ui resume [session] [flags]
kt ui attach [session] [flags]
```

不指定生物时打开启动器。

| 选项 | 适用于 | 说明 |
|---|---|---|
| `--llm`、`--log-level`、`--log-stderr` | 启动、`resume` | 同 `kt run`。 |
| `--session`、`--no-session`、`--add`、`--channel`、`--at`、`--package-tools` | 启动 | 同 `kt run`。 |
| `--daemon` | 启动 | 让对话在这台电脑的后台 KT 服务器里运行。`/exit` 只是离开，对话继续；用 `kt ui attach` 回来。必须给出生物或配方，不接受 `--add` 和 `--channel`，并忽略 `--session` 和 `--no-session`。加 `--url` 时对话在那个服务器里运行；如果服务器要求认证身份，会先让你登录。为此启动的服务器，两分钟没人用就自己停掉。 |
| `--url` | 启动、`attach` | 启动器里一并列出这个 KT 服务器上的对话；`attach` 时则连接它。默认取 `KT_SERVER_URL`，否则用这台电脑上的服务器。 |
| `--pwd`、`--last`、`--here`、`--missing-images`、`--all-parts` | `resume` | 同 `kt resume`。 |
| `--creature` | `attach` | 一进去先看哪只生物。不给时：root，否则特权生物，否则第一只。 |
| `--inline`、`--hybrid`、`--fullscreen` | 全部 | 本次运行用的布局。 |

### `kt attach`

在 ktui 里打开某个 KT 服务器（`kt serve`、`kt web`、应用）里正在运行的对话。离开只是断开连接，对话继续。`session` 是它的标题或 ID。

```
kt attach [session] [--url URL] [--creature NAME] [--mode inline|hybrid|fullscreen]
kt attach --forget [--url URL]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--url` | str | `KT_SERVER_URL`，否则用这台机器上的服务器 | 要连接的 KT 服务器。 |
| `--creature` | str | （无） | 一进去先看哪只生物。不给时：root，否则特权生物，否则第一只。 |
| `--mode` | `inline\|hybrid\|fullscreen` | 上次记住的 | 本次运行用的布局。 |
| `--forget` | flag | 关 | 忘掉为 `--url` 那个服务器保存的登录；不给 `--url` 时，忘掉唯一保存过登录的那个。 |

服务器要你认证身份时，直接在终端里回答：先是主机 Token，再是账号和密码。登录信息按服务器地址和 API 密钥一起存在这台电脑上，直到你让它忘掉，或服务器不再认它。设置了 `KT_HOST_TOKEN` 就不会再问 Token。和服务器的连接断掉时会怎样，见[别处的服务器](../guides/terminal-commands.md#别处的服务器)。

### `kt setup`

添加供应商，也就是 KT 的模型来源。在终端里它会一步步问你，下面还可以顺便装 `kt-biome`；其他要了还没完成的，比如装好但还没登录的程序，会接着列出来。带上 `--source` 就什么都不问，适合写在脚本里。

```
kt setup
kt setup --source key --key-env OPENAI_API_KEY [--provider openai] [--model NAME]
kt setup --source env --provider openai
kt setup --source server --url http://127.0.0.1:11434/v1 --model qwen3:8b
kt setup --source server --url https://api.example.com/v1 --key-env EXAMPLE_KEY [--api anthropic]
kt setup --source codex-cli
kt setup --approvals free
kt setup --tutorial
kt setup --check [--json]
```

- `--source`：`key`、`env`、`server`、`codex`、`openrouter`、别的程序的登录（`codex-cli`、`grok-cli`、`opencode`），或自带登录的程序（`claude-code`、`agy`）。写上某个登录，就是允许 KT 读取它；`codex-cli` 还允许 KT 把续期后的登录写回那个 CLI 的文件。写上某个程序，会安装它对应的扩展包。
- `--provider`：密钥是哪家公司的。
- `--key-env NAME`：存着密钥的环境变量。`key` 把密钥复制进 KT；`env` 每次读这个变量，什么都不复制。
- `--url`：模型服务器的地址，或列表里没有的供应商的地址；密钥从 `--key-env` 取。
- `--api`：`--url` 背后是哪种 API：`openai`（chat completions）、`responses` 或 `anthropic`。不给时按地址判断，多数是 `openai`。
- `--model`：用来测试的模型。服务器上有好几个模型时必填。还没有能用的默认模型时，它会成为默认模型；已经有的话，默认模型保持原样，要改用 `kt model default`。
- `--start`：`ready` 从 kt-biome 的生物开始，`own` 给你新建一只简单的生物。
- `--approvals`：`ask` 或 `free`，即生物改东西之前要不要先问你；见[改东西前先询问](../guides/asking-before-changes.md)。
- `--tutorial`：在练习文件夹（配置文件夹下的 `practice`）里上五节短课：一只生物、改动前的询问、一个频道、后台工作，以及关掉后又继续的对话。没有模型时以演示方式运行，回答是事先写好的；工具、文件和询问都是真的。
- `--check`：只告诉你有没有连上模型。连上了退出码为 `0`。
- `--if-needed`：KT 已经设置过或用过，就什么都不做。
- `--json`：以 JSON 打印结果。
- `--forget NAME`：不再使用另一个程序的登录，直到你重新选它。
- `--home-dir`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。
- `--lang`：`en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。默认跟随系统语言。

保存任何东西之前，KT 会先给模型发一个很短的请求；收不到回答就什么都不改。退出码：`0` 已连接，`1` 失败或中途退出，`2` 缺少信息。

### `kt doctor`

检查安装是否正常：配置文件夹、已安装的扩展包、KT 自己依赖的库、终端命令、桌面窗口支持和默认模型。只有没有任何检查失败时，退出码才是 `0`；只是还没配置的项（比如新装好还没有模型）标 `–`，不算失败。检查完后还会列出目前对外开放了什么，和 **设置 → 安全检查** 是同一份清单：从这台电脑上运行着的服务器读取；没有服务器在运行时，直接查这台电脑本身。这份清单从不影响退出码。

KT 依赖的某个库缺失、版本对不上或缺文件时，会指出是哪个，并给出修好当前安装的那一条命令。`PATH` 上有不止一个 KT 时，全部列出，每个都附上移除它的命令；`kt --version` 也会列出它们。落后版本的扩展包用 `!` 标出。

```
kt doctor [target] [--llm NAME] [--ping] [--home-dir PATH]
```

- `target`：生物文件夹、配方、扩展包或扩展包引用，对它做严格检查。KT 不认识但很像某个已知键名的键、没有任何意义的子代理设置、KT 没有的内置子代理，都用 `!` 列出，不算失败。配方里点名了、团队里却没有的频道或生物也一样。
- `--llm`：检查这个模型，而不是默认模型。
- `--ping`：再发一次真实的、会计费的模型调用。
- `--home-dir`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt triage`

把 KT 的问题交给这台电脑上的 Claude Code、Codex 或 Antigravity。Agent 会问你出了什么问题，查看日志、安装情况和你这个版本的源代码，告诉你找到了什么；要动手修或提交 issue 之前，都会先问你。

```
kt triage [--agent claude|codex|agy] [--model NAME] [--home-dir PATH]
```

- `--agent`：用哪个 Agent；`agy` 也可以写成 `antigravity`。不写就启动已安装的那一个；有好几个时会问你。
- `--model`：Agent 使用的模型。
- `--home-dir`：配置文件夹不在 `~/.kohakuterrarium` 时，在这里指定。

就算 KT 因为缺少库或文件损坏而启动不了，这个命令还是能用，也会把原因告诉 Agent。

KT 会在 `~/.kohakuterrarium/triage/` 下建一个文件夹，并在里面启动 Agent。`context.md` 写着版本、安装方式、服务器有没有在运行、日志和设置放在哪里，以及哪些文件存有密钥、token 或登录信息，Agent 不可以读；`triage-playbook.md` 写着该怎么查。这三个 Agent 都没装时，`kt triage` 会打印一段话，你可以交给任何其他 Agent。Agent 读到的内容会发给它的厂商，和你平时跟它对话一样。

### `kt validate`

分享扩展包、生物或配方之前检查一遍，不需要模型。

```
kt validate [target]
```

- `target`：扩展包的文件夹（默认当前文件夹）、生物或配方的文件夹，或 `@package`、`@package/creatures/name` 这样的引用。不需要先安装。

每个问题占一行，格式是 `文件:行号: 哪里不对`。以“提醒：”标出的行不算问题。没有问题时退出码为 `0`，否则为 `1`。检查时会导入扩展包里的代码。`kt doctor PACKAGE` 除了检查这台电脑，也做同样的检查。见[检查扩展包](../guides/packages.md#检查扩展包)。

### `kt open`

用桌面应用打开文件夹或 `.kohakutr` 记录文件。这台机器上的应用必须启动过一次。

```
kt open <path>...
```

### `kt link`

把 Claude Code、Codex、agy 等接到运行中的服务器上：让 KT 在团队里启动一个，让它从自己的窗口加入某个对话，或让它管理整个 KT。只输 `kt link` 会问你要哪一种。见[连接 Claude Code、Codex、agy 等](../guides/connect-agents.md)。

```
kt link add [PROGRAM] [--model MODEL] [--name NAME] [--session NAME] [--url URL] [--home-dir PATH]
kt link invite [--privileged] [--at URL] [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link list [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link remove NAME [--session NAME | --kt] [--url URL] [--home-dir PATH]
```

- `add`：KT 在对话里启动 Claude Code（`claude-code`）、一只用你的 ChatGPT 订阅里模型的生物（`codex`）或 Antigravity（`agy`）；没有打开的对话时，在当前文件夹新开一个。不写 `PROGRAM` 就问你。缺少的扩展包会自动安装。
- `invite`：打印一行内容，交给那个 Agent。里面的验证码只能用一次，10 分钟内有效。
- `list`：邀请过谁、加入了哪个对话还是管理整个 KT、现在有没有在收听，没有的话从什么时候起。
- `remove`：把某个 Agent 移出去；它的密钥随即失效。
- `--privileged`：这个 Agent 可以改动整个团队，和你自己添加的生物一样。
- `--at`：Agent 在另一台机器上时，它访问这个服务器用的地址。
- `--session`：对话的 ID 或名称；开着好几个时，`invite` 必须指定。
- `--kt`：面向整个 KT 而不是某个对话：这个 Agent 像 Gems 那样管理 KT。
- `--url`：要找的 KT 服务器；默认是这里用 `kt serve` 启动的那个。
- `--home-dir`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

Agent 自己用的是 `kt-link`（`kt link` 后面接 `join`、`who`、`send`、`ask`、`wait`、`read` 等是同一个程序）；`kt-link --help` 列出它的命令。

### `kt shims`

有些安装方式没有把命令放进 PATH，用它补上 `kt`、`kt-ui`、`kt-cli`、`kt-tui` 和 `kt-link`。

```
kt shims {install | status | check | uninstall}
```

- `install`：在 PATH 上的某个文件夹里创建这些命令。加上 `--add-to-path`，文件夹还不在 PATH 上时，
  会一并加进当前用户的 PATH。
- `status`：它们在哪里，那个文件夹在不在 PATH 上。
- `check`：新开的终端会不会启动另一个 `kt`。会的话，它说出那一个在哪里、用什么命令卸载，并以 3 退出。
  `--shell` 是那个终端用的 shell，默认是你的。
- `uninstall`：删掉它创建的那些。

在 Windows 上用 pip 安装的，它什么都不创建，只告诉你改用哪条命令：`pipx install kohakuterrarium`。

---

## 扩展包

### `kt install`

从市场、git 地址、文件夹或 zip 文件安装一个扩展包，连同它需要的其他扩展包。

```
kt install <source> [-e|--editable] [--name <name>] [--no-deps]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `-e`、`--editable` | flag | （无） | 不复制，只写一个指向来源的 `<name>.link`。 |
| `--name` | str | 由 URL/路径推出 | 改用这个名称安装。 |
| `--no-deps` | flag | （无） | 不安装包声明的 Python 依赖。 |

`<source>` 可以是：

- 市场里的名字：`@name`、`@name@version` 或 `@source/name`。
- git 地址，后面可以接 `@version` 指定 tag、分支或提交（克隆到 `~/.kohakuterrarium/packages/<name>`）。
- 文件夹（复制进去；加 `-e` 则链接）。
- zip 文件，给路径或网址都行。

扩展包没装上，或装上了但缺它需要的某个 Python 库时，退出码为 1。

### `kt uninstall`

移除已安装的扩展包。你在里面改过的文件保留在 `~/.kohakuterrarium/package-changes/` 下。用 `-e` 安装的扩展包只会移除链接，文件夹会保留，命令也会告诉你它在哪里。不给名称时列出已安装的扩展包，并告诉你怎么卸载 KohakuTerrarium 本身：[`kt self-uninstall`](#kt-self-uninstall)。

```
kt uninstall [<name>]
```

### `kt update`

从 git 或市场更新一个扩展包，加 `--all` 更新全部。链接和复制进来的扩展包会跳过，只补装它们缺的 Python 库。你在扩展包里做的改动[会保留下来或另存](../guides/packages.md#你改过的文件)。

```
kt update [target] [--all]
```

| 选项 | 类型 | 说明 |
|---|---|---|
| `--all` | flag | 更新所有来自 git 的扩展包。 |

### `kt edit`

用 `$EDITOR` 打开生物或生态瓶的配置（没有就依次用 `$VISUAL`、`nano`；Windows 上用记事本）。

```
kt edit <target>
```

`target` 是扩展包引用（`@pkg/creatures/name`），`@` 可以省略。

### `kt marketplace`

浏览扩展包，并管理 `kt install @<name>` 查找扩展包用的来源。见[扩展包](../guides/packages.md)。

```
kt marketplace {list | add | remove | reset | refresh | search | info}
```

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list` | 已配置的来源。 |
| `add` | `add <url> [--alias NAME]` | `url` 是指向某个 `registry.yaml` 的 https URL。`--alias` 给来源起个短名。 |
| `remove` | `remove <url or alias>` | |
| `reset` | `reset` | 恢复内置的来源列表。 |
| `refresh` | `refresh` | 清掉缓存，重新拉取所有来源。 |
| `search` | `search [query] [--tag T] [--author A] [--json]` | `query` 匹配名称和描述。 |
| `info` | `info <spec>` | `@name`、`@name@version` 或 `@source/name`。 |

---

## 配置：`kt config`

每个命令都接受 `--home-dir PATH`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt config show`

打印命令行用到的所有配置文件路径。

### `kt config path`

打印其中一个的路径：`home`、`llm_profiles`、`api_keys`、`mcp_servers`、`ui_prefs`。

```
kt config path [name]
```

### `kt config edit`

用 `kt edit` 的那个编辑器打开配置文件。不给名称时打开 `llm_profiles`。

```
kt config edit [name]
```

### `kt config provider`（别名：`kt config backend`）

管理 LLM 供应商（后端）。

#### `kt config provider list`

列出每个供应商的名称、后端类型、供应商身份、原生工具和 Base URL。

#### `kt config provider models`

`kt config provider models <provider>` 拉取当前的模型目录，打印推理用的 ID。列表由这台电脑上的程序生成时（例如 Claude Code），程序的版本会接着写到 stderr。加 `--save <model-id>`，会按返回的上限创建一个本地预设（preset）。该供应商下已经有这个模型的预设时，命令直接打印它的名称。支持目录的供应商，也会出现在设置里的模型浏览器中。

#### `kt config provider add`

交互式命令。依次询问后端类型、Base URL、`api_key_env`、供应商身份（`provider_name`），再用勾选列表让你选要开放哪些供应商原生工具。可选类型有 `openai`、`anthropic`、`codex`、`grok-subscription`，以及已安装的扩展包带来的类型。

```
kt config provider add [name]
```

`kt config provider add` 和 `kt config provider edit` 走的是同一套交互流程，区别只是 `edit` 必须给出名称，并预先填好现有的值。

#### `kt config provider edit`

字段和 `add` 一样，预先填好当前条目的值。

```
kt config provider edit <name>
```

#### `kt config provider outage`

```
kt config provider outage [name] [on | off | default] [--tries N] [--first-wait SECONDS]
```

供应商的[服务没有响应时](configuration.md#服务没有响应时)，生物怎么办。不给名称时列出你能用的供应商，只给名称时显示那一个。`--tries 0` 表示一直重试，`default` 恢复默认值。设为 `on` 后，`kt run --task` 和管道输入也会等待；它们只在供应商或生物有这项设置时才等。改动从下一次故障起生效，对正在运行的生物也一样。

#### `kt config provider delete`

```
kt config provider delete <name> [--presets | --no-presets]
```

`--presets` 连这个供应商的预设一起删掉，`--no-presets` 保留它们。两个都不给时，在终端里会列出预设名称并问你，在脚本里则保留。保留下来的预设，等重新添加同名供应商后就又能用了。命令会告诉你现在哪些设置（比如默认模型、某个 Gems）没有可用的模型了。

### `kt config llm`（别名：`kt config model`、`kt config preset`）

管理模型：你自己添加的、改过的，以及 KT 自带的。

#### `kt config llm list`

每个模型一行：`provider/name`、供应商对它的叫法、它支持的变体（写在 `@` 后面），以及哪个是默认。列出你自己的预设，以及所有已有密钥或已登录的供应商的内置预设。

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--all` | flag | （无） | 把内置预设全部列出。`✓` 表示可以用，`·` 表示它的供应商还没有密钥。 |

#### `kt config llm show`

打印完整的预设：名称、供应商、后端类型、模型、`max_context` / `max_output`、Base URL、`api_key_env`、temperature、推理强度、服务层级（service tier）、当前选中的变体（如果有）、预设声明的各组变体及选择器写法示例（例如 `anthropic/claude-opus-5.6@reasoning=xhigh`），以及 `extra_body`。

```
kt config llm show <name>
```

#### `kt config llm add`

交互式命令。会问你要不要把新预设设为默认（默认为否）。

```
kt config llm add [name]
```

#### `kt config llm edit`

```
kt config llm edit <name>
```

#### `kt config llm delete`

```
kt config llm delete <name>
```

#### `kt config llm default`

不带参数时打印当前的默认模型；带 `name` 时把它设为默认。

```
kt config llm default [name]
```

### `kt config key`

管理保存的 API 密钥。

#### `kt config key list`

列：provider、api_key_env、来源（`stored`/`env`/`missing`）、打码后的值，以及密钥是否在休息、额度用完或不被接受。有[多个密钥](../guides/models-and-keys.md#一家供应商用多个密钥)的供应商，每个密钥一行，写出名称，按使用顺序排列。

#### `kt config key set`

把 API 密钥存到 `~/.kohakuterrarium/api_keys.yaml`。不给 `value` 时提示你输入（输入内容打码）。这台电脑上运行着的 KT 从下一轮起就用上。`<provider>` 也可以是 `session-key:…` 这样的名字：聊天里会有一行给出它，用来补上[某个对话缺的密钥](../guides/sessions.md#记录里的密钥和密码)。

```
kt config key set <provider> [value] [--name NAME]
```

不写 `--name` 时是第一个密钥，会替换原来那个。写了 `--name`，就更换那个名称的密钥；没有这个名称时，加在其他密钥后面。

靠登录使用的供应商（例如 `codex`、`grok-subscription`）不收密钥：命令会说明怎么登录，什么都不保存，以 `1` 退出。

#### `kt config key delete`

清除保存的密钥（供应商条目本身不动）。

```
kt config key delete <provider> [--name NAME]
```

有多个密钥时，用 `--name` 指定删哪个；不写的话，`kt` 只列出名称，什么都不删。

#### `kt config key first`、`kt config key rotate`

`first` 让某个密钥排在最前面。`rotate off` 之后，第一个密钥被拒绝时 KT 不会改用别的；默认是 `on`。

```
kt config key first <provider> <name>
kt config key rotate <provider> {on | off}
```

### `kt config login`

`kt login` 的别名，`--device-auth` 也支持。见[登录](#登录)。

### `kt config mcp`

管理全局 MCP 服务器目录（`~/.kohakuterrarium/mcp_servers.yaml`）。

- `list`：显示文件路径和服务器清单。
- `add [name] [command | URL | JSON]`：把服务器 README 里给的内容直接传进来，例如 `kt config mcp add npx -y @playwright/mcp@latest`（[能识别哪些写法](../guides/mcp.md#粘贴-readme-给的内容)）。不带这部分时，`kt` 请你粘贴。直接按 Enter 则逐项询问：transport（`stdio`、`streamable_http` 或 `sse`；`http` 作为 `sse` 的旧名称也接受）、command、args（JSON）、env（JSON）、URL、headers（JSON）、连接超时。不认识的 transport 会被拒绝，并列出可选值。
- `test <name>`：启动一次服务器，列出它的工具，或者说明它为什么用不了。
- `edit <name>`：交互式编辑。
- `delete <name>`：删除条目。

### `kt config spawn`

查看或设置由生物创建出来的生物，其下最多能同时活着多少只帮手，对整个 KT 生效（[帮手数量上限](configuration.md#帮手数量上限)）。运行中的 KT 从下一次创建帮手起按新值执行。

```
kt config spawn {show | set first <number|unlimited|default> | set ratio <0-1|default>}
```

### `kt config attention`

查看或设置生物什么时候读频道里的消息，对整个 KT 生效（[频道消息什么时候读](configuration.md#频道消息什么时候读)）。运行中的 KT 从下一条消息起按新值执行。

```
kt config attention {show | set <field> <value|default>}
```

`<field>` 是 `mode`（`addressed`、`everyone`、`named`）、`quiet_seconds`、`messages`、`pause_seconds` 或 `active_turns`。

### `kt config node`

查看或选择服务器的生物在哪个进程里运行（[节点进程](configuration.md#节点进程-nodejson)）。服务器启动时读取这项设置。`idle_minutes 0` 表示这个进程永远不结束。

```
kt config node {show | set process <same|separate|default> | set idle_minutes <minutes|default>}
```

### `kt config compaction`

查看或设置长对话由谁来做摘要，以及闲置的对话超过多少 Token 时，赶在供应商缓存过期前先做摘要（[压缩](../guides/sessions.md#压缩)）。`on` 表示 100,000 Token。

```
kt config compaction {show | set model <provider/name|default> | set when_idle <tokens|on|off>}
```

### `kt config pictures`

显示或设置所有生物[画图用的模型](../guides/models-and-keys.md#画图用的模型)，以及最近的图片每次一起发几张。`list` 列出你能用的模型（`✓`）、你自己添加的，和选中的那个（`*`）；`--all` 列出全部。`add` 把列表里没有的模型添加到你的某个供应商下面。

```
kt config pictures list [--all]
kt config pictures {show | set model <provider/model|default> | set last_pictures <0-16|default>}
kt config pictures add <provider> <model> [--format openai|gemini|codex]
kt config pictures delete <provider> <model>
```

### `kt config voice`

显示或选择在网页和应用的输入框[语音输入时](../guides/voice.md)由哪个模型转成文字，以及你常说的名字。`list` 列出你能用的模型（`✓`）、你自己添加的，和选中的那个（`*`）；`--all` 列出全部。`words` 添加自定义词汇，加上 `--remove` 则删除。`download` 下载这台电脑用的模型，按 `Ctrl+C` 中断，下次接着下载。

```
kt config voice list [--all]
kt config voice {show | set <provider/model|default>}
kt config voice add <provider> <model>
kt config voice words [--remove] [<word> …]
kt config voice {download | delete} <name>
```

### `kt config downloads`

KT 从哪里下载文件（[下载不动时](../guides/downloads.md)）。`show` 也会列出当前网络从别处下载的东西。

```
kt config downloads {show | set kind <automatic|official|china|default> | set own <https://START/=https://MIRROR/ ...|default>}
```

### `kt config logs`

查看或设置 KT 几天后删除自己的日志文件（[日志文件](configuration.md#日志文件-logsjson)）；`0` 表示全部保留。

```
kt config logs {show | set keep_days <days|default>}
```

### `kt config moved`

告诉 KT 某个搬走的文件夹现在在哪里，这样那些还写着旧位置的对话记录、项目、保存的记忆、链接安装的扩展包和 MCP 服务器都能找到它（[备份与搬家](../guides/back-up-and-move.md)）。旧位置可以是另一种系统上的路径。不带参数时列出告诉过它的记录；把旧位置写两遍，则忘掉这一条。运行中的 KT 立即生效。

```
kt config moved [<old folder> <new folder>]
```

### `kt config drive`

通过 Studio 的设置接口管理 [Drive 运行时设置](configuration.md#drive-设置-drive-settingsyaml)（`~/.kohakuterrarium/drive-settings.yaml`）。保存和应用是两回事：单独的命令行里没有运行中的引擎，所以 `apply` 只报告设置是否有效，不会热切换。

```
kt config drive {show | registrations | set <field> <value> | apply}
```

- `show`：运行时是否启用、调优参数，以及每个注册项是否启用。
- `registrations`：列出已安装的 Drive 注册项，以及各自的启用和加载状态。
- `set <field> <value>`：设置一个运行时字段或开关某个注册项，然后保存（带 CAS 检查）。字段有两种写法：运行时字段（`enabled true`、`max_active_per_creature 8`、`retry.max_attempts 3`），或 `registration:<name> on|off`（例如 `registration:generic on`）。名称不存在时报错，并列出存在的名称。
- `apply`：检查保存的设置能否解析，报告 `restart_required` / `rejected`（运行中的服务器在重启时，或在设置里点 **应用** 后，读取有效的文件）。

---

<a id="auth"></a>

## 登录

### `kt login`

登录某个供应商。

```
kt login [<provider>] [--device-auth] [--home-dir PATH]
```

- 没设 `base_url` 的 `codex` 后端：在这台电脑的浏览器里用 ChatGPT 登录，完成后回调到 `127.0.0.1` 的 1455 或 1457 端口。通过 SSH、没有桌面环境，或两个端口都被占用时，打印一个网址和一个验证码，你可以在任何设备上输入；`--device-auth` 则直接走验证码方式。Token 存在 `~/.kohakuterrarium/codex-auth.json`。设了 `base_url`（自定义的 OpenAI Responses 端点）时，改为让你输入 API 密钥。
- `kt login grok-subscription` 显示登录指引，以 `1` 退出。用 `grok login` 登录，确认 `grok models` 显示 grok.com 后，运行 `kt setup --source grok-cli`，让 KT 使用这次登录。这个后端无法使用 cursor.com 的登录。如果 xAI 是在 OpenCode 里登录的，改为运行 `kt setup --source opencode`。
- 用 API 密钥的后端：提示你输入（打码），保存到 `~/.kohakuterrarium/api_keys.yaml`。
- 靠自己的扩展包来登录的供应商，命令会指出是哪个扩展包；KT 不保存它的密钥。
- 不给供应商时列出所有供应商名称，以 `2` 退出。
- `--home-dir`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

---

## 模型

### `kt model`

`kt config llm list`、`default` 和 `show` 的简写。

```
kt model list [--all]
kt model default <name>
kt model show <name>
```

---

## 用量和费用：`kt usage`

```bash
kt usage [days]
```

这台电脑上的对话最近几天（默认 7 天，含今天）用了多少 Token、花了多少钱：先给总数，再按日期、模型、用途、生物和对话分别列出。下面是 KT 已登录的各个订阅还剩多少。见[费用](../guides/cost.md)。

---

## 历史搜索：`kt history`

`kt search` 和 `kt embedding` 是 `kt history search` 和 `kt history index` 的简写。

### `kt history index`、`kt embedding`

为一份保存的对话记录建全文（FTS）索引和向量索引。`<session>` 可以是名称前缀、完整文件名或路径；除了 `.kohakutr`，旧的 `.kt` 扩展名也认。

```
kt embedding <session> [--provider ...] [--model ...] [--dimensions N]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--provider` | `auto\|model2vec\|sentence-transformer\|api` | `auto` | `auto` 即 `model2vec`，没装时用 `sentence-transformer`。 |
| `--model` | str | 取决于供应商 | 该供应商下的模型，`@tiny`、`@best`、`@multilingual-best` 这类别名也行。 |
| `--dimensions` | int | （无） | Matryoshka 截断（向量更短）。 |

### `kt history rebuild`、`kt memory rebuild`

为没在运行的对话重建搜索索引（放在旁边的 `.kt-search` 里），并压缩它的记录文件，去掉旧版本写进文件里的索引。旧格式的记录文件保持原样：对话转到旁边的新文件里继续，命令会说是哪个。旧名称 `kt memory rebuild` 仍然可用。

```bash
kt history rebuild <session> [--dry-run] [--vectors auto|drop|rebuild]
                          [--provider auto|model2vec|sentence-transformer|api]
                          [--model ...] [--dimensions N]
```

不给 `--vectors` 时按 `auto` 处理：在终端里会问你已有的向量怎么办，脚本里则必须写明 `drop` 或 `rebuild`。provider、model 和 dimensions 只用于重建向量；不给时沿用这个对话上次建索引时的值。如果开始写入之后维护失败，在重建成功或恢复备份之前，不要让这个对话上线运行。备份、兼容性和恢复办法见[历史搜索指南](../guides/history-search.md)。

### `kt history search`、`kt search`

搜索一个对话的历史。`<session>` 的写法和 `kt history index` 一样（旧的 `.kt` 也认）。搜索前先给新事件建索引，对话还在运行时也一样。

```
kt search <session> <query> [flags]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--mode` | `fts\|semantic\|hybrid\|auto` | `auto` | 搜索模式。auto 在有向量时用 hybrid，否则用 FTS。 |
| `--agent` | str | （无） | 只搜某个 Agent 的事件。 |
| `--type` | `user\|text\|tool_call\|tool_result\|trigger\|channel\|subagent` | （全部） | 只搜这类事件。可重复使用。 |
| `--tool` | str | （无） | 只搜这个工具或子代理的调用和结果。 |
| `-k` | int | `10` | 最多返回几条。 |

---

## Drive 记录：`kt drive`

`kt drive` 用非交互方式管理保存下来的对话里的 [Drive](../concepts/multi-agent/drive.md) 记录：它通过 Studio 继续这个对话（Studio 会解析出该节点的 Drive 设置），执行一个操作，打印固定格式的表格或 `--json`，然后关掉。

```
kt drive --session <id> [--json] {list | show | create | assign | transition | deliveries | replay}
```

- `--session <id>`（必填）：对话名称或名称前缀，或 `.kohakutr` 路径。
- `--json`：按服务的 DTO 结构输出，而不是表格。

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list [--status active,blocked] [--kind K] [--mine] [--graph ID]` | 脱敏后的行。 |
| `show` | `show <drive_id>` | 完整记录（用它读当前 revision）。 |
| `create` | `create --kind K --title T [--scope graph\|creature] [--creature ID] [--graph ID] [--priority N] [--spec-json JSON]` | 所有者是操作者的 Drive。`--scope creature` 必须带 `--creature`；对话里有多个团队时必须带 `--graph`。 |
| `assign` | `assign <drive_id> <creature> --revision N` | 指派给团队里的某个成员。 |
| `transition` | `transition <drive_id> <status> --revision N [--reason R]` | 暂停、继续、取消等；`active` 还能把已取消的重启。 |
| `deliveries` | `deliveries <drive_id>` | 投递历史。 |
| `replay` | `replay <delivery_id>` | 重放一条进了死信的投递。 |

改动类操作（`assign`、`transition`）必须带 `--revision N`；漏了会直接失败并让你重新读取，而不是悄悄覆盖。退出码的含义可供脚本判断（见[退出码](#退出码)）。提出或批准完成（`propose`/`approve`）、`unassign` 和转移所有者，要用 HTTP API 或交互式的 `/drives` 命令，这个顶层的自动化命令行不提供。

---

## Gems：`kt gems`

[Gems](../guides/gems.md) 是一只照看你整个 KT、会自己醒来的生物。Gems 住在 KT 服务器里：每条命令都发给运行中的服务器，没有的话就在后台启动一个。旧名 `kt gem` 仍然可用。

```
kt gems [--json] {list | new | show | open | wake | rest | diary | work | connect | chat | set | remove}
```

- `--json`：打印服务器返回的内容。`<name>` 填名称或 ID。

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list` | 所有 Gems 和各自下次醒来的时间。默认子命令。 |
| `new` | `new [name] [--for TEXT] [--folder PATH] [--model M] [--creature C] [--rhythm day\|patrol\|steady] [--remember]` | 创建一只新的 Gems，它马上醒来。不给名称时用一种宝石的名字。它能看到整个 KT；`--folder` 指定要它特别留意的文件夹，可以给多次。`--remember`：让它记得以前的事；KT 会为它安装 kt-biome，有新的事才会另外用 token。 |
| `show` | `show <name>` | 它的状态和全部设置。 |
| `open` | `open <name>` | 在终端界面里和它对话。 |
| `wake` | `wake <name>` | 现在就叫醒它，休息中也一样。 |
| `rest` | `rest <name> [--end]` | 休息到第二天早上；`--end` 结束休息。 |
| `diary` | `diary <name> [-n N]` | 它做过什么，最新的在前（默认 10 条）。 |
| `work` | `work <name> [words ...] [--wake WHEN]` | 它还没做完的清单；带上文字就新增一条。 |
| `connect` | `connect <name> [--app APP]` | 一步步接上 Discord 这类聊天应用的机器人。在终端里会问你用哪个应用；`--app` 直接指定。见[指南](../guides/gems.md#在-discord-里)。 |
| `chat` | `chat <name> [--place NAME [--kind mine\|group] [--everybody on\|off] [--collect SECONDS] [--typing on\|off] [--hear NAME] [--ignore NAME] [--forget]] [--check] [--disconnect BOT]` | 它接在哪些地方、在那里听谁说话；带上选项就是修改。 |
| `set` | `set <name> <key=value ...>` | 修改设置，见[指南](../guides/gems.md#设置)。 |
| `remove` | `remove <name>` | 删除它，连同清单和日记。它的对话保留。 |

---

## 网页和桌面界面

### `kt web`

运行网页服务器（阻塞运行，单进程）。如果你在终端里运行、这台电脑上已经有你的 KT 在跑，不带 `--host`、`--port`、`--dev` 的 `kt web` 只告诉你它在哪里、打开它的页面，然后退出。

```
kt web [flags]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 监听地址。 |
| `--port` | int | `8001` | 监听端口。被占用时自动递增。指定了端口，就会在已运行的 KT 旁边再启动一个。 |
| `--dev` | flag | （无） | 不带构建好的页面启动（需另外运行 `vite dev`）。 |
| `--log-level` | 同 `kt run` | `INFO`，写入日志文件 | 指定后，日志也显示在终端。 |

### `kt app`

在桌面窗口里打开 KT（需要 pywebview：`pip install "kohakuterrarium[desktop]"`）。

```
kt app [--port 8001] [--log-level ...]
kt app --quit
```

- 里面住着 Gems 时，关掉窗口后 KT 继续运行；下次 `kt app` 会给它开一个窗口。见[指南](../guides/desktop-app.md#kt-app-与-gems)。
- `--quit`：结束没有窗口、仍在运行的 KT。有窗口开着时它什么都不改，以 1 退出；请在窗口里退出。

### `kt serve`

以守护进程方式管理网页服务器。进程状态存在 `~/.kohakuterrarium/run/web.{pid,json,log}`。

#### `kt serve start`

启动一个脱离终端的服务器进程。单独运行 `kt serve` 等于用默认值做同一件事；选项要写在 `start` 后面。

```
kt serve start [flags]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 监听地址。 |
| `--port` | int | `8001` | 监听端口。 |
| `--dev` | flag | （无） | 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |
| `-f`、`--foreground` | flag | （无） | 在当前终端里运行，不脱离。`status` 和 `stop` 同样能找到它。 |
| `--no-resume` | flag | （无） | 不恢复服务器上次停止时正在运行的对话。 |
| `--mode` | `standalone\|lab-host` | `standalone` | `lab-host` 还接受其他机器上的 worker 连入；见[多台机器](#多台机器)。 |
| `--lab-bind` | host:port | `127.0.0.1:8100` | `lab-host`：worker 连接的地址。 |
| `--lab-token` | str | 自动生成并存在 `<config dir>/host-token` | `lab-host`：worker 必须出示的共享 Token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 配置文件夹；会设置 `KT_CONFIG_DIR`。 |

磁盘满了服务器也能启动，让你读里面已有的东西。如果连它自己的记录都写不下，命令会说明这一点，并给出结束它的命令，因为 `status` 和 `stop` 找不到它。

#### `kt serve stop`

服务器保存对话后退出；有生物正在干活时，命令会列出它们的名字。超过 `--timeout` 秒后，不管服务器在做什么都强制结束。

```
kt serve stop [--timeout 30] [--home-dir PATH]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--timeout` | float | `30` | 留给它正常收尾的秒数。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve restart`

先 `stop`，再用运行中服务器启动时的选项 `start`。接受 `stop` 的 `--timeout` 和 `start` 的所有选项；这次给的选项会替换原来的。`--no-resume` 只对这一次重启有效。

装了另一个版本的 KT 之后，后台服务器的网页上也有一个按钮做同样的事：页面顶部的横条会提示。

KT 2.x 的服务器也用它切换到现在安装的版本。2.x 只记录了地址、端口、`--dev` 和日志级别，所以 `--mode`、`--lab-bind`、`--lab-token` 要再给一次。

```
kt serve restart [--timeout 30] [flags of start]
```

#### `kt serve status`

打印服务器是否在运行，以及它的地址、进程 ID、版本、git commit 和日志。如果服务器是没打招呼就结束的，会说明这一点，并以 1 退出。

```
kt serve status [--home-dir PATH]
```

- `--home-dir`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

#### `kt serve at-login`

每次这个用户登录时启动服务器，不开窗口。默认关闭。

```
kt serve at-login [on | off | status] [flags of start]
```

接受 `start` 的选项，`--dev`、`--foreground` 和 `--lab-token` 除外。`on` 会记住这些选项，以及说明 KT 文件在哪里、谁能访问它的 `KT_*` 变量。什么词都不给时告诉你当前状态。它只为当前用户生效，不需要管理员权限：Windows 上是一个启动应用（列表里叫 **KohakuTerrarium**），macOS 上是 launch agent，Linux 上是用户级 systemd unit。服务器崩溃后会重启；用 `kt serve stop` 停掉后，则到下次登录前都保持停止。

#### `kt serve logs`

查看 `~/.kohakuterrarium/run/web.log`。

```
kt serve logs [--follow] [--lines 80] [--home-dir PATH]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--follow` | flag | （无） | 持续输出新日志。 |
| `--lines` | int | `80` | 开始时打印多少行。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve tunnel`

在手机上使用运行中的服务器；见[在外面使用](../guides/use-from-outside.md)。不带动作时，它开一个对外地址、打印二维码，并问你是否允许设备接入。

```
kt serve tunnel [--way <way>] [--machines] [--home-dir PATH] [status | close | remove <id> | forget <way> | page [<address>] | allow-public [<address>] | refuse-public [<address>]]
```

| 参数 | 说明 |
|---|---|
| `status` | 地址、已配对的设备和页面，以及最近一次拒绝了什么。 |
| `close [--way <way>]` | 关掉所有地址，或只关指定的那一个。在家庭网络里配对的设备留在列表里；只能用临时地址的设备会一起移除；也能用其他地址的设备会留着，直到你移除它。 |
| `remove <id>` | 移除一台已配对的设备或电脑，并断开它。 |
| `forget <way>` | 忘掉 `cloudflare-fixed` 或 `ngrok` 的设置和它的设备。已经在对方公司账号里创建的东西仍留在那里。 |
| `page [<address>]` | 打印一个验证码，让另一个 KT 的页面能使用这个 KT，并问你是否同意。带上那个页面的地址时，还会给出一个链接，打开即带好验证码。只用于没有设登录的 KT。 |
| `allow-public [<address>]`、`refuse-public [<address>]` | 让经过隧道或用公网域名过来的请求访问没有设登录的 KT，因为你自己的隧道或反向代理会检查谁能进来；`refuse-public` 撤销这一项。桌面版要加上你的反向代理的网址：`allow-public my-pc.tail1234.ts.net`；`refuse-public` 不写网址就全部收回。 |
| `--way` | 设备怎样连到这台电脑。`home`：家庭网络。`cloudflare-quick`：经 Cloudflare 的互联网临时地址（实验功能）；没有 `cloudflared` 时会下载。`cloudflare-fixed`：你自己在 Cloudflare 上的域名下的名称。`ngrok`：你 ngrok 账号的地址。后两种第一次使用时会问你设置。 |
| `--machines` | 打开或关掉给别的网络的电脑用的入口（让生物在那些电脑上运行），而不是给设备用的：打印一台电脑要用的 `kt join` 命令，并问你是否允许。 |
| `--home-dir` | 服务器的配置文件夹，用于它启动时带了 `--home-dir` 的情况。 |

---

## 多台机器

见[使用多台机器](../guides/laboratory.md)。

### `kt host`

在前台运行主机：即 `kt serve start --mode lab-host --foreground`，worker 用的端口其他机器连得上。网页只有这台电脑能打开，要用 `--host` 才会开放。

```
kt host [flags]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 网页开在哪个地址；`0.0.0.0` 让其他电脑也能连。 |
| `--port` | int | `8001` | HTTP 端口。 |
| `--lab-bind` | host:port | `0.0.0.0:8100` | worker 连接的地址。 |
| `--lab-token` | str | `KT_HOST_TOKEN`、`<config dir>/host-token` | worker 必须出示的共享 Token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 这台主机的配置文件夹。 |
| `--dev` | flag | （无） | 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |

### `kt lab-client`（别名：`kt client`）

把这台机器作为 worker 连到一台主机，在前台运行。

```
kt lab-client --host <ws-url> --token <token> [flags]
```

| 选项 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `--host` | URL | （无） | host 的 `--lab-bind` 地址，例如 `ws://192.168.1.10:8100`。 |
| `--token` | str | （无） | host 的 `--lab-token`。 |
| `--name` | str | 这台电脑的名称 | 这个 worker 的名称，在主机上不能重复。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 这个 worker 的配置文件夹：密钥、OAuth Token、模型配置、对话记录。 |
| `--session-dir` | path | `<home-dir>/sessions` | 记录文件放哪里。 |
| `--heartbeat-interval` | 秒 | `5.0` | 心跳间隔，要大于 0。 |
| `--log-level` | 同 `kt run` | | |

主机地址、Token 和名称也可以从 `KT_HOST_URL`、`KT_HOST_TOKEN`、`KT_CLIENT_NAME` 读取，或写在配置文件夹的 `client.yaml` 里：见[不靠命令行参数给服务器做设置](#不靠命令行参数给服务器做设置)。

### `kt join`

让这台电脑为别的网络里的 KT 工作。地址和配对码由那个 KT 显示：设置 → **机器**，或 `kt serve tunnel --machines`。

```
kt join <address> <code> [--name NAME] [--at-login]
kt join <new address>
kt join [--leave]
```

有配对码时，它会显示一个数字，等那边允许，之后和 `kt client` 一样在这个终端里工作。只给地址时，把同一个 KT 的新地址告诉 worker，没有在运行就启动它，不需要重新配对。什么都不给时，列出这台电脑为哪些 KT 工作、连接的状态，以及从什么时候起连不上。

| 参数 | 说明 |
|---|---|
| `<address>` | 照另一个 KT 显示的填，例如 `brave-river.trycloudflare.com`。 |
| `<code>` | 只能用一次，5 分钟内有效。在终端里没有给时会询问。 |
| `--name` | 这台电脑在那个 KT 上的名称，默认是电脑的名称。搭配 `--leave` 或新的地址时，指定是哪一个 worker。 |
| `--at-login` | 在后台运行，每次登录这台电脑时自己连回来。之后也可以用 `kt service install --client --name NAME` 设置。 |
| `--leave` | 不再为那个 KT 工作。那边也会解除配对；没能通知到时，会提示你到那边移除这台电脑。存放对话的文件夹会留着。 |
| `--home-dir` | worker 的配置文件夹，默认是 `~/.kohakuterrarium`；第二个 worker 用 `~/.kohakuterrarium-workers` 下面的文件夹。 |

不带 `--host`、`--token` 直接运行 `kt lab-client`，就能把配对过的 worker 再启动起来，容器和服务里也一样。

### `kt machine`

把[用 SSH 连得上的服务器](../guides/laboratory.md#添加一台用-ssh-连得上的服务器)变成这个 KT 的机器。它会请正在运行、用同一个配置文件夹的 KT 处理；命令结束后，连接由那个 KT 维持。

```
kt machine
kt machine add <user@server> [--folder FOLDER]
kt machine again <name>
kt machine remove <name> [--keep] [--anyway]
```

不带动作时，列出服务器和各自的状态。`add` 会显示每一步，直到服务器添加完成或遇到问题；按 Ctrl+C 就交给 KT 继续。服务器要密码时，在终端里它也会把密钥放过去。

| 参数 | 说明 |
|---|---|
| `<user@server>` | 你平时给 `ssh` 的内容，也可以是 SSH 配置里的名称。 |
| `--folder` | KT 在那里用的文件夹，代替 `~/.local/share`，例如更大的磁盘。 |
| `again` | 排除问题后，立刻再连一次。 |
| `remove` | 结束那里的工作，并删除 KT 放在那里的东西。 |
| `--keep` | 把 KT 和对话留在服务器上。 |
| `--anyway` | 就算那里最后写的内容没有传过来，也删除那里的 KT。 |
| `--home-dir` | 正在运行的 KT 的配置文件夹，不是平常那个时才需要。 |

### `kt service`

`--client` 可以管理[登录时启动](../guides/laboratory.md#登录时自动启动-worker)的 worker。在 Linux 上加 `sudo`，可以安装和管理整台电脑的 systemd unit：见[用 systemd 部署](../guides/deployment-systemd.md)。

```
kt service {install | uninstall | status | edit} {--host | --client | --all} [flags]
```

`kt service join [--name NAME]` 让这台电脑上[被主机断开](../guides/laboratory.md#断开一台机器)的 worker 重新加入，不需要指定角色。

必须指定一种角色：`--host`（主机）、`--client`（worker）或 `--all`（两者放在一个服务里）。`--name` 用来选 `--client` 的哪个 worker：不给时是 `worker-1`；对登录时启动的 worker 执行 `status` 和 `edit` 时，不给则指全部。`install` 另外接受：

| 选项 | 默认 | 说明 |
|---|---|---|
| `--home-dir` | `/var/lib/kohakuterrarium…`；登录时启动的 worker：`~/.kohakuterrarium` | 配置文件夹。用于 `--client` 时，是各 worker 文件夹的上级目录。 |
| `--host-url` | （无） | `--client`：主机的 WebSocket URL。 |
| `--host-token` | `--host` 时自动生成 | 共享 Token。 |
| `--http-host`、`--http-port` | `127.0.0.1`、`8001` | `--host`、`--all`：网页开在哪个地址；`0.0.0.0` 让其他电脑也能连。 |
| `--lab-bind` | `0.0.0.0:8100` | `--host`、`--all`：worker 连接的地址。 |
| `--no-install` | （无） | 只把文件写到当前目录，不安装；Windows、macOS 上只告诉你会做什么。 |

---

## 管理

### `kt admin`

管理网页服务器的访问 Token、用户账号和邀请。见[登录与 Token](../guides/authentication.md)。

每个命令都接受 `--home-dir PATH`：服务器的文件夹，用于服务器启动时另外指定过的情况（`--home-dir` 或 `KT_CONFIG_DIR`）。

| 命令 | 说明 |
|---|---|
| `kt admin set-host-token` | 生成并保存一个主机 Token。 |
| `kt admin rotate-host-token` | 换一个新的；现有客户端会失去访问权。 |
| `kt admin show-host-token` | 打印它。 |
| `kt admin show-host-qr [--url URL]` | 让手机和这台主机配对的二维码。看得到屏幕的人都能连上。`--url` 是手机应该使用的地址（默认：这台机器的局域网地址，端口 `8001` 或 `KT_SERVE_PORT` 的值）。 |
| `kt admin set-admin-token` | 生成并保存一个管理员 Token。 |
| `kt admin users list` | |
| `kt admin users add <username> [--role user\|admin] [--limited] [--folder PATH]` | 默认角色是 `user`。账号是受信任的：什么功能都能用，实际上能读到主机上的一切。带 `--limited` 时，它只有自己的工作目录和每个 `--folder`，不能执行命令。`'<machine>: <path>'` 指某台已连接机器上的文件夹。 |
| `kt admin users grant <username>` / `kt admin users demote <username>` | 把用户升为管理员，或把管理员降为用户。 |
| `kt admin users trust <username>` | 让这个账号什么功能都能用。 |
| `kt admin users limit <username> [--folder PATH]` | 把它限制在自己的工作目录和每个 `--folder` 内，不能执行命令。它正在运行的生物会停掉。 |
| `kt admin users give <username> <session>` | 把这台电脑上[某个对话的副本](../guides/give-a-copy.md)给这个账号：填记录文件、名称或标题。 |
| `kt admin users reset-password <username>` | 让你输两遍新密码，并把该用户登出。对话保留。 |
| `kt admin users disable <username>` / `kt admin users enable <username>` | 停用同时会吊销该用户的登录。 |
| `kt admin users delete <username> [--yes]` | 一并删除该用户的登录状态和 API Token。`--yes` 跳过确认。 |
| `kt admin invitations list` | 还没用掉的邀请。 |
| `kt admin invitations create [--role user\|admin] [--limited] [--folder PATH] [--expires-in-hours N]` | 默认永不过期。`--limited` 和 `--folder` 的含义同 `users add`。 |
| `kt admin invitations revoke <id>` | |
| `kt admin migrate --from-shared-state --to-user <username> [--dry-run]` | 把共用的界面偏好、项目和对话转到某个用户名下。正开着的对话留在原处，此时退出码为 `1`。`--dry-run` 只打印会转移哪些东西。 |

### `kt self-update`

更新由启动器管理的安装（安装脚本或桌面应用装的）。pip 装的用 pip 更新。用[包管理器](../guides/package-managers.md)装的，它告诉你该运行哪条命令，并以 `2` 退出。见[应用更新](../guides/app-update.md)。

```
kt self-update [flags]
```

| 选项 | 说明 |
|---|---|
| `--check-only` | 打印最新版本。有更新时退出码为 `0`，已是最新为 `1`，查不到为 `2`。 |
| `--dry-run` | 打印会安装什么。 |
| `--rollback` | 回到之前安装的版本。 |
| `--channel` | `stable`、`beta` 或 `nightly`；会记住，供以后更新使用。 |
| `--feed-url` | 换一个发布源；会记住。 |
| `--pin` | 固定在这个版本；会记住。传空字符串取消固定。 |

### `kt self-uninstall`

从这台电脑上移除 KohakuTerrarium，不管它是怎么装的。它先列出哪些删掉、哪些留下，问你一次：后台服务器、服务器和 worker 的登录启动项、KT 创建的命令和它们在 PATH 里的条目、一行安装命令装的运行环境，以及 KT 下载过的东西。由 pip、uv、pipx、[包管理器](../guides/package-managers.md)或桌面应用装上的程序会留着，最后一行给出删除它的命令。

```
kt self-uninstall [--purge] [-y|--yes]
```

- `--purge`：连对话记录、设置、密钥和扩展包（整个 `~/.kohakuterrarium`）、生物的桌面，以及 KT 存在系统钥匙串里的内容一起删掉。生物用的项目副本里有别处没有的工作成果时，那份副本会保留。
- `-y`、`--yes`：不询问。

什么都没删时退出码为 `1`。[哪些删掉、哪些留下](../guides/terminal-commands.md#卸载-kt以后再回来)。

---

## 扩展

### `kt extension list`

列出已安装的扩展包贡献的所有工具、插件、LLM 预设和 Drive 注册项。可编辑安装的会标出来。

### `kt extension info`

显示扩展包的元数据，以及它的生物、生态瓶、工具、插件、LLM 预设和 Drive 注册项。

```
kt extension info <name>
```

### `kt extension new`

生成一个马上能用的小扩展包，供你改成自己的：一个工具、一个带设置项的插件、一只两样都用的生物，再加一个测试。它就是[第一个扩展包](../tutorials/first-package.md)里的那个扩展包。命令还会告诉你接下来两步：怎么安装，怎么和扩展包里的生物对话。

```
kt extension new <name> [--ui] [--dir .]
```

- `--ui`：改为生成一个扩展网页界面的扩展包：一个设置区块和一个侧边面板（[UI 扩展](../guides/ui-extensions.md)）。
- `--dir`：在哪个文件夹里创建（默认当前文件夹）。

---

## MCP

### `kt mcp list`

列出一只生物启动时有哪些 MCP 服务器，每个都显示 transport、command、URL、args，以及环境变量和请求头的名称。

```
kt mcp list --agent <path>
```

MCP 服务器也可以放在全局目录 `~/.kohakuterrarium/mcp_servers.yaml` 里，用 [`kt config mcp`](#kt-config-mcp) 管理。全局目录里的服务器每只生物都能用到；生物自己有同名条目时，以自己的为准。`kt mcp list` 两种都列出来，也列出当前文件夹所属[项目](../guides/mcp.md#服务器给谁用)的，写明各从哪来，也写明哪些对这只生物已关闭。

### `kt mcp logout`

忘掉某个 MCP 服务器的 OAuth 登录。

```
kt mcp logout <name> [--agent <path>]
```

带 `--agent` 时，在那个 Agent 的配置里查找服务器，而不是全局目录。

### `kt mcp-serve`

把 KT 的工具作为需要认证的 MCP 服务器提供给其他程序。见 [MCP 服务器](../guides/mcp-server.md)。

| 命令 | 说明 |
|---|---|
| `kt mcp-serve setup [flags]` | 问答式配置；或加 `--non-interactive`，用下面的选项配置。 |
| `kt mcp-serve start [--temporary] [--wait SECONDS]` | 把当前文件夹注册为工作区，按保存的配置启动；没有配置或带 `--temporary` 时，用 Cloudflare 的临时地址，没有 `cloudflared` 时会先下载。`--wait`：最多等公网地址响应多少秒（1 到 120）。不给时，固定地址检查几次失败就不再等，最长 30 秒；临时地址等 120 秒。地址没有响应时退出码为 1，即使服务器已经在这台电脑上运行。 |
| `kt mcp-serve restart [--wait SECONDS]` | 应用改过的设置。临时地址会换一个新的。 |
| `kt mcp-serve stop` | |
| `kt mcp-serve status` | |
| `kt mcp-serve url [--configured]` | 连接 URL。`--configured`：下次启动会用的那个。`openai` 模式下，给出要在 ChatGPT 里选择的隧道。 |
| `kt mcp-serve rotate` | 换新密钥；端点必须已经停止。 |
| `kt mcp-serve workspace add <name> <path>` | 注册一个文件夹。 |
| `kt mcp-serve workspace list` | |
| `kt mcp-serve workspace remove <name> [--force]` | |
| `kt mcp-serve migrate --workspace <path> --name <name> [--legacy-state-dir <path>]` | 导入旧版本的端点。 |

这些命令都接受 `--home-dir <path>`（换一个配置文件夹）；除 `url` 外都接受 `--json`。

`setup` 的选项：

| 选项 | 说明 |
|---|---|
| `--non-interactive` | 什么都不问；没给的值沿用已保存的。 |
| `--mode` | `cloudflare-quick`（临时地址，用来试一试）、`ngrok`、`cloudflare-fixed` 或 `cloudflare`（你自己的域名）、`openai`（OpenAI 自己的隧道，给 ChatGPT 用）或 `external`（HTTPS 入口由你自己运行）。 |
| `--origin` | 公网 HTTPS 地址，不带路径。`cloudflare-quick` 和 `openai` 模式不用填。 |
| `--port` | 本地端口。 |
| `--ngrok-bin`、`--ngrok-config`、`--clear-ngrok-config` | ngrok 程序和配置文件。 |
| `--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials` | Cloudflare 隧道。 |
| `--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file` | OpenAI 隧道：它的程序、隧道 ID，以及一个只放密钥的文件。 |
| `--probe-proxy`、`--clear-probe-proxy` | 检查公网地址时走的本地 HTTP 网络代理。 |
| `--config`、`--clear-config` | YAML 文件，写明要提供哪些工具和委派目标。 |

---

## 文件路径

| 路径 | 用途 |
|---|---|
| `~/.kohakuterrarium/` | KT 的主目录。 |
| `~/.kohakuterrarium/llm_profiles.yaml` | LLM 预设和供应商。 |
| `~/.kohakuterrarium/api_keys.yaml` | 保存的 API 密钥。 |
| `~/.kohakuterrarium/mcp_servers.yaml` | 全局 MCP 服务器目录。 |
| `~/.kohakuterrarium/ui_prefs.json` | 界面偏好。 |
| `~/.kohakuterrarium/ui_prefs_devices.json` | 每台设备自己的样子：主题、大小、布局、各栏的宽度。 |
| `~/.kohakuterrarium/codex-auth.json` | Codex 的 OAuth Token。 |
| `~/.kohakuterrarium/sessions/*.kohakutr` | 保存的记录文件（旧的 `*.kt` 也认）。 |
| `~/.kohakuterrarium/packages/` | 已安装的扩展包（复制的副本或 `.link` 指针）。 |
| `~/.kohakuterrarium/run/web.{pid,json,log}` | 网页守护进程的状态。 |
| `~/.kohakuterrarium/logs/` | 日志文件，每个进程一个；[`logs.json`](configuration.md#日志文件-logsjson) 决定保留多久。 |
| `~/.kohakuterrarium/config.toml`、`auth.db` | 服务器的 Token 和账号；见[登录与 Token](../guides/authentication.md)。 |
| `~/.kohakuterrarium/host-token` | worker 向主机出示的 Token。 |
| `~/.kohakuterrarium/host.yaml`、`client.yaml` | [不靠命令行参数给服务器做设置](#不靠命令行参数给服务器做设置)。 |
| `~/.kohakuterrarium/drive-settings.yaml`、`spawn.json`、`node.json` | [Drive](configuration.md#drive-设置-drive-settingsyaml)、[帮手数量上限](configuration.md#帮手数量上限)、[节点进程](configuration.md#节点进程-nodejson)。 |
| `~/.kohakuterrarium/ktui.json` | ktui 的布局、主题和语言。 |
| `~/.kohakuterrarium/projects.json` | 项目。 |
| `~/.kohakuterrarium/marketplace-sources.json` | `kt marketplace` 的来源。 |

## 环境变量

| 变量 | 用途 |
|---|---|
| `EDITOR`、`VISUAL` | `kt edit` / `kt config edit` 用的编辑器。 |
| `VIRTUAL_ENV` | `kt --version --verbose` 会显示它。 |
| `<PROVIDER>_API_KEY` | 各供应商 `api_key_env` 指向的变量。 |
| `KT_LOOP_STALL_MS` | 服务器进程：事件循环超过这么多毫秒没有响应，就记下它停在哪里。默认 `500`，最小 `20`；`0` 关闭。见[服务器停止响应时](../guides/serving.md#服务器停止响应时)。 |
| `KT_LOOP_STALL_LOG_SECONDS` | 服务器进程：两条这类日志之间的最短间隔。默认 `10`。 |
| `KT_LOOP_END_SECONDS` | 服务器进程、`kt run`、`kt resume`：扩展包里的代码连续运行这么久都没有 `await`，就终止它；正在等结果的调用，时限是十倍。默认 `60`；`0` 表示从不终止。 |
| `KT_SECRET_STORE` | API 密钥存在哪里：`file` 或 `keychain`。优先于设置里的开关，此时开关会锁住。 |
| `KT_NODE_PROCESS` | 服务器进程：`separate` 让生物在单独的进程里运行，`same` 则在服务器进程里。优先于 `node.json`；见[节点进程](configuration.md#节点进程-nodejson)。 |
| `KT_<SHELL>_PATH` | 指定某个 shell 的可执行文件（例如 `KT_BASH_PATH`）；优先于 `KT_SHELL_PATH`。 |
| `KT_SHELL_PATH` | 通用的 shell 可执行文件设置，`bash` 工具在没有按 shell 单独指定时用它。 |
| `KT_CONFIG_DIR` | 设置、密钥、对话记录、扩展包和网页守护进程状态文件放在哪里（默认 `~/.kohakuterrarium`）。 |
| `KT_SESSION_DIR` | 命令行、Studio 和网页 API 使用的记录文件夹（默认 `<KT_CONFIG_DIR>/sessions`）。生成的产物跟着记录文件，放在旁边的 `*.artifacts/` 目录里。 |
| `KT_SERVER_URL` | 没给 `--url` 时，`kt ui` 和 `kt attach` 找的 KT 服务器。 |
| `KT_HOST_TOKEN` | 服务器要求时，`kt ui`、`kt attach`、`kt link`、`kt gems` 发给它的主机 Token；对主机和它的 worker 来说，是共享 Token。 |
| `KT_LOG_STDERR` | 设为 `1`，任何 KT 程序的日志都同时写到 stderr。 |
| `KT_KTUI_RENDERER` | ktui 的布局：`inline`、`hybrid` 或 `fullscreen`。命令行选项优先于它，它优先于记住的布局。 |
| `KT_SESSION_SUMMARY_SOURCE` | 对话的一行摘要从哪里来：`llm`、`compaction`、`heuristic` 或 `off`。优先于设置里的选择。 |
| `KT_VOICE_BACKEND` | `cpu`：[在这台电脑上转写语音的模型](../guides/voice.md#模型)不使用显卡。 |
| `KT_SANDBOX_ALLOW_UNLOCK` | `1` 允许放宽已锁定的 [sandbox](builtin-plugins.md)。 |
| `KT_CREATURES_DIRS`、`KT_TERRARIUMS_DIRS` | 服务器进程：另外到哪些文件夹里找生物和配方，用逗号分隔。 |
| `KT_MARKETPLACE_SOURCES`、`KT_MARKETPLACE_CACHE_TTL` | 市场的来源（逗号分隔），以及来源的列表缓存多少秒（默认 `3600`）。见[扩展包](../guides/packages.md)。 |
| `KT_DOWNLOAD_SOURCES` | `automatic`、`official` 或 `china`，以及 `https://START/=https://MIRROR/`，用空格隔开。设置后以它为准。见[下载不动时](../guides/downloads.md)。 |
| `KT_AUTH_*` | Token 和账号：见[登录与 Token](../guides/authentication.md)。 |
| `KT_UI_DEV` | 开发 [UI 扩展](../guides/ui-extensions.md)。 |
| `KT_SWITCH_INTERVAL_MS` | 服务器进程（`kt web`、`kt serve`、`kt app`、lab worker）：一个忙碌的 Python 线程占着解释器多久后让给别人。默认 `0.1`；`python` 表示沿用 Python 自己的 5 ms。值越大，读取长对话期间其他请求越慢。 |
| `KT_GC_THRESHOLDS` | 服务器进程：垃圾回收阈值，格式 `gen0,gen1,gen2`。默认 `50000,20,10`；`python` 表示沿用 Python 自己的值。一次完整回收会暂停所有线程，每百万个对象约 0.1 秒。值越大回收越少，相互循环引用的对象在内存里留得越久。 |
| `KT_STARTUP_TRACE`、`KT_STARTUP_ORIGIN_NS` | 把启动过程中的关键时间点写进文件；见[测量启动时间](../dev/testing.md#测量启动时间)。 |

<a id="不用旗标的服务器设置"></a>

### 不靠命令行参数给服务器做设置

`kt serve start`、`kt lab-client` 和容器里的 `kt-aio` 也从环境变量和 YAML 文件读设置。命令行选项优先于变量，变量优先于文件。文件有下面几个，后面的覆盖前面的：`/etc/kohakuterrarium/<role>.yaml`、配置文件夹里的 `<role>.yaml`、`KT_CONFIG_FILE` 指定的文件。`<role>` 对 `kt serve start` 是 `host`，对 `kt lab-client` 是 `client`，对 `kt-aio` 是 `all`。

| 变量 | 键 | 对应设置 |
|---|---|---|
| `KT_HTTP_HOST`、`KT_HTTP_PORT` | `http.host`、`http.port` | `host`、`all`：`--host` 和 `--port`。 |
| `KT_LAB_BIND` | `lab.bind` | `host`、`all`：`--lab-bind`。 |
| `KT_HOST_TOKEN`、`KT_LAB_TOKEN` | `lab.token` | `host`、`all`：`--lab-token`。前者优先于后者。 |
| `KT_AUTO_RESUME` | `auto_resume` | `host`：`false` 等于 `--no-resume`。 |
| `KT_HOST_URL`、`KT_HOST_TOKEN` | `host_url`、`host_token` | `client`：`--host` 和 `--token`。 |
| `KT_CLIENT_NAME` | `client_name` | `client`：`--name`；`all`：其中那个 worker 的名称。 |
| `KT_SESSION_DIR` | `session_dir` | `client`：`--session-dir`。 |
| `KT_HEARTBEAT_INTERVAL` | `heartbeat_interval` | `client`：`--heartbeat-interval`。不是大于 0 的数字就当作没设置，并写进日志。 |
| `KT_ENDS_WITHOUT_HOST_HOURS` | `ends_without_host_hours` | `client`：[用 SSH 连接的](../guides/laboratory.md#添加一台用-ssh-连得上的服务器) worker 没有工作时，多少小时等不到主机就结束；没设置时是 24。 |
| `KT_LOG_LEVEL` | `log_level` | `client`：`--log-level`。 |
| `KT_CONFIG_DIR` | `home_dir` | `--home-dir`。 |

`kt host` 给 worker 用的地址是自己的，所以不会从这里读取 `KT_LAB_BIND`。

<a id="exit-code"></a>

## 退出码

- `0`：成功。
- `1`：一般错误。
- `2`：参数错误或缺参数。
- 跑任务（`--task`）和管道输入还会用到 `124`、`130`、`143`、`129`；见 [`kt run`](#kt-run)。
- `kt edit` / `kt config edit` 返回编辑器的退出码。
- `kt drive` 用一套扩展的退出码，方便脚本分支判断：`0` 正常，`1` 错误，`2` 用法错误，`3` 冲突（revision 已变化，重新读取），`4` 找不到，`5` 没有权限。出错的原因写到 stderr。

## 会停下来问你的命令

下面这些命令可能进入交互式提问：

- 刚装好时的 `kt`、`kt setup`、`kt login`。
- `kt resume`：不带参数时、匹配到多个对话时，或对话的文件夹或图片找不到时。
- `kt config` 下 `provider`、`llm`、`mcp` 的所有 `... add`、`... edit`、`... delete`（`mcp delete` 什么都不问）、`kt config key delete`，以及不带值的 `kt config key set`。
- 对话里已有向量时的 `kt history rebuild`。
- `kt gems connect`、`kt serve tunnel`、`kt mcp-serve setup`、`kt mcp-serve start`。
- `kt admin users add`、`reset-password`、`delete`；`kt service uninstall`；`kt self-uninstall`。

## 扩展包引用语法

`@<pkg-name>/<path-inside-pkg>` 解析为 `~/.kohakuterrarium/packages/<pkg-name>/<path-inside-pkg>`，或顺着 `<pkg-name>.link` 走。`kt run`、`kt ui`、`kt info`、`kt edit`、`kt doctor` 和 `--add` 都接受这种写法。

## 斜杠命令

在 `kt run --mode tui`、`kt run --mode cli` 和 `kt ui` 里，输入栏支持斜杠命令：`/help` 列出全部，`/exit` 离开。见[内置功能参考里的用户命令](builtins.md#用户命令)。

## 延伸阅读

- 概念：[适用范围](../concepts/boundaries.md)、[对话记录持久化](../concepts/impl-notes/session-persistence.md)。
- 指南：[快速开始](../guides/getting-started.md)、[对话与继续](../guides/sessions.md)、[生态瓶](../guides/terrariums.md)。
- 参考：[配置文件参考](configuration.md)、[内置功能](builtins.md)、[HTTP API](http.md)。

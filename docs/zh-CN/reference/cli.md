---
title: CLI
summary: 每一个 kt 子指令与旗标：run、resume、attach、套件、模型、搜索、Drive 记录、web server、多台机器、管理、extension 与 MCP。
tags:
  - reference
  - cli
---

# CLI 参考

所有 `kt` 指令、子指令、旗标。CLI 是框架给操作者的接口：启动生物、启动生态瓶、管理套件、配置 LLM、提供 web UI、搜索已存储的会话。

生物、生态瓶、特权节点的心智模型请参见 [边界概念](../concepts/boundaries.md)。任务导向的路径请参见 [快速开始指南](../guides/getting-started.md) 和 [生物指南](../guides/creatures.md)。

## 入口

- `kt`：安装后的 console script。
- `python -m kohakuterrarium`：同上。
- 不加子指令时，`kt` 打开终端界面（`kt ui`）；新安装会先连接模型。没有终端时（脚本、管道）打印帮助。`kt app` 打开桌面窗口；双击图标打开打包版也一样。

## 全局旗标

| 旗标 | 用途 |
|---|---|
| `--version` | 印出版本、安装来源、套件路径、Python 版本、executable、git commit（在 checkout 里也有 branch）。 |
| `--verbose` | 配 `--version` 使用；加印完整的 commit、系统、处理器、当前文件夹、`$VIRTUAL_ENV`。 |

---

## 核心指令

### `kt run`

跑一只生物，或一份生态瓶 recipe。

```
kt run <agent_path> [flags]
```

Positional：

- `agent_path`：生物目录 (要有 `config.yaml`)、生态瓶 recipe (含 `terrarium.yaml` 的目录，或文件本身)，或套件参照，例如 `@kt-biome/creatures/swe`。

旗标：

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--log-level` | `DEBUG\|INFO\|WARNING\|ERROR` | `INFO` | Root logger 等级。 |
| `--log-stderr` | `auto\|on\|off` | `auto` | 把日志也显示在终端（stderr）；日志一定会写进 `~/.kohakuterrarium/logs/` 里的文件。`auto` = 给了 `--log-level`，而且 `--mode` 不是 `cli`、`tui`、`ktui` 时显示；没给 `--log-level` 就只显示错误，而运行任务、输入文字或用管道传入文字时连错误的日志也不显示，因为运行本身会打印错误。`on` = 永远显示；`off` = 永不。需要在 stderr 看到完整日志的服务，用 `--log-stderr on` 启动。 |
| `--session` | path | 自动 | 要写入的会话文件；相对路径从当前文件夹算起。不给路径时，在会话文件夹里建一个新文件。 |
| `--no-session` | flag | （无） | 完全不做持久化。 |
| `--llm` | str | （无） | 覆盖 LLM profile，recipe 的每只生物都适用 (例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`)。可以带 variation 选择器，见 [配置参考](configuration.md#variation-selector)。 |
| `--mode` | `cli\|plain\|tui\|ktui\|none` | 配置的 I/O | `cli`：在滚动区里的 rich CLI。`tui`：全屏 TUI，recipe 的每只生物与每条频道各有一个标签页。`ktui`：`kt ui` 的前端。`plain`：输入一行行的文字、输出纯文本，不管配置写什么输入与输出；recipe 则由 root（或第一只生物）对话。不给这个旗标或给 `none` 时不挂任何界面，由生物自己配置的输入与输出驱动，bot 与监听器需要这样。recipe 里的生物同样使用自己配置的输入，读终端的输入除外。不给旗标、在终端里、且没有任何成员带触发器、启动提示或这样的输入时，由 root（或第一只生物）接收输入的文字，除非它自己的 `input` 不是终端类；要看整个团队就给模式。`none` 从不读终端。在终端里，`/exit` 或输入结束会结束运行；没有终端时见下文。 |
| `--add` | 路径或套件参照 | （无） | 在同一个图里多加一只生物；和用户加入的其他生物一样是特权。可重复。 |
| `--channel` | str | （无） | 创建共享频道，图里每只生物都监听也都能发送。可重复。 |
| `--task` | str | （无） | 让一只生物处理这段输入，工作完成后退出。见下文。 |
| `--task-file` | path | （无） | 同 `--task`，从文件读取输入（`-` = stdin）。UTF-8，否则按系统的编码。 |
| `--task-foreground` | flag | （无） | 配合 `--task`：所有工具和子代理调用都在前台执行，不向模型提供后台执行。等同于在生物配置里写 `background_jobs: false`。 |
| `--task-timeout` | 秒 | （无） | 超过这个时间就放弃任务，后台作业及其后续回合也计入。没有人能回答的问题也计入时间。 |
| `--task-background-wait` | 秒 | 见下文 | 只剩后台作业在运行的时间超过这个值就放弃。`0` 表示第一个回合结束后就退出，`inf` 表示不论多久都等每一个作业。 |

行为：

- `@package/...` 会解析到 `~/.kohakuterrarium/packages/<pkg>/...`，遇到 `.link` 指标会跟 (给 editable 安装用)。
- 除非有 `--no-session`，会在 `~/.kohakuterrarium/sessions/` 自动建一个 `.kohakutr` 会话。
- 离开时会打印恢复这个会话的命令，有标题就用标题。什么都没发生的会话不会保留，也就没有提示。
- 在 Rich CLI 模式下，Ctrl+C 会中断当前 turn；空闲时按两次 Ctrl+C（或 Ctrl+D / `/exit`）会干净退出。

没有终端时（脚本、定时任务、管道）：

```bash
printf 'What changed?\nWrite it down.\n' | kt run @kt-biome/creatures/general > answers.txt
```

- 原本由人输入文字的地方，改读标准输入的每一行：一行是一个回合，空白行略过，`/` 命令照样可用。
- 读完之后，进行中的回合与后台任务会做完（和 `--task` 一样，只等请求的服务器除外），然后退出：`0`，或在有回合
  失败、输入无法读取时为 `1`。`/exit` 会在它前面的回合之后立刻退出。
- 还会被触发器唤醒的生物，或另有自己输入来源的团队，会继续运行到你停止为止；
  除非那些行里有 `/exit`。
- 模型的服务没有响应时，回合会失败，除非设置要它[等待](configuration.md#服务没有响应时)。
- 答案写到 stdout；错误与会话提示写到 stderr。`ask` 的问题会得到“没有人在”
  的回复；`permgate` 的问题会等待，stderr 会写出是哪一个。

执行一个任务后退出（`--task` / `--task-file`）：

```bash
kt run @kt-biome/creatures/swe --llm anthropic/claude-sonnet-5.6 \
  --no-session --task-file task.md > result.md
```

- 生物把输入当作一个回合执行（包含工具和子代理）。仍在运行的后台作业会让
  进程继续等待：作业的结果会开启新的回合，没有这类作业后进程才退出。只剩后台
  作业在运行时，stderr 会列出它们的名字，之后每小时再列一次。
- 生物启动的服务器（例如开发服务器）不会让进程一直等：其他作业都结束后，它连续一分钟
  只在端口上等候、没有人连上、什么都没输出，stderr 就会写出它的名字，运行以 `0` 结束，服务器也一起结束。
  加上 `--task-background-wait inf` 就连它也等，直到你停下它。其他不会自己结束的命令
  （例如监视文件的）一律会等。
- stdout 只输出最后一段有内容的回复。错误和会话提示输出到 stderr。生物配置的输入和
  默认输出不会挂载。
- 退出码：`0` 运行完成；`1` 运行失败（或生物无法启动，包括模型没有凭证）；
  `124` `--task-timeout` 或 `--task-background-wait` 超时；`130` 被中断；
  `2` 参数不可用。
- 模型的服务没有响应时，以 `1` 退出。要改成[等待](configuration.md#服务没有响应时)，运行
  `kt config provider outage NAME on`，或在生物配置的 `controller:` 下写 `outage: true`。
- 只运行单只生物：不能与 recipe 或 `--mode cli|tui|ktui` 一起使用。
- 超过时限时，或以 `--task-background-wait 0` 结束运行时，仍在运行的后台作业会
  随进程一起停止。

### `kt resume`

恢复之前的会话。类型 (agent 或生态瓶) 从会话档自动检测。

```
kt resume [session] [flags]
```

Positional：

- `session`：标题（没有标题的，就是列表上显示的那句）、文件名、其中一部分，或完整路径。不给就进互动式选单 (显示最近 10 个)。

旗标：

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--pwd` | path | 会话记录的 cwd | 覆盖工作目录。记录的文件夹不见时，在终端里会询问另一个；没有终端时要给这个旗标。 |
| `--last` | flag | （无） | 直接 resume 最近一个，不弹选单。 |
| `--log-level` | 同 `kt run` | | |
| `--log-stderr` | 同 `kt run` | `auto` | `on` 把日志也显示在终端。 |
| `--mode` | `cli\|plain\|tui\|ktui` | `ktui` | `ktui` 开 `kt ui` 的前端，`cli` 与 `plain` 开 rich CLI，`tui` 开全屏 TUI。没有终端时，`plain` 或不给旗标会读标准输入的每一行，和 `kt run` 一样。 |
| `--here` | flag |（无）| 工作节点上的会话改在这台电脑上继续。不加时会在那个工作节点上继续。 |
| `--missing-images` | `ignore\|warn\|error` | 询问 | 已存对话里的图片不见时怎么处理。 |
| `--llm` | str | | 覆盖这次 resume 的 LLM profile。支持 variation 选择器简写。 |

行为：

- `.kohakutr` 与旧的 `.kt` 扩展名都接受、会自动去掉。
- 有好几个符合时（例如两个同名的），会全部列出来让你选。
- 工作节点上的会话也在列表里，并写出它的机器（`在 bay 上`）。它由这台电脑上运行中的 KT（`kt serve`
  或应用）在那个工作节点上恢复，并像 `kt attach` 一样显示在 ktui 里：离开 ktui 后它会继续运行。
  `cli` 与 `plain` 以行内布局开 ktui，`tui` 开全屏；不读标准输入。`--pwd` 是工作节点上的文件夹。
  工作节点离线或没有运行 KT 时，会用一句话说明，exit code 为 1。

### `kt list`

列已安装的套件与本地代理。

```
kt list [--path agents]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--path` | str | `agents` | 除了已安装套件之外，另外扫的本地目录。主要在当 cwd 是有自己 `agents/` 目录的专案时有用；已安装的套件无论 `--path` 为何都会出现。 |

### `kt info`

印出生物 config 的名称、描述、模型、工具、子代理、插件、文件。

```
kt info <agent_path>
```

---

### `kt ui`、`kt cli`、`kt tui`

在终端前端 ktui 里与 Agent 协作。与 `kt-ui`、`kt-cli`、`kt-tui` 指令相同：`kt ui` 用上次记住的布局开启，`kt cli` 为行内或混合，`kt tui` 为全屏。见[终端指令](../guides/terminal-commands.md)。

```
kt ui [creature or recipe] [flags]
kt ui resume [session] [flags]
kt ui attach [session] [flags]
```

不给生物时会开启启动器。

| 旗标 | 适用 | 说明 |
|---|---|---|
| `--llm`、`--log-level`、`--log-stderr` | 启动、`resume` | 同 `kt run`。 |
| `--session`、`--no-session`、`--add`、`--channel` | 启动 | 同 `kt run`。 |
| `--daemon` | 启动 | 在这台电脑后台的 KT server 里运行会话。`/exit` 只会离开，会话继续；用 `kt ui attach` 回来。必须给生物或 recipe，不接受 `--add` 与 `--channel`，并忽略 `--session`、`--no-session` 与 `--url`。为此启动的 server 在没有人使用两分钟后会自己停止。 |
| `--url` | 启动、`attach` | 启动器也会列出它的会话、或 `attach` 要连接的 KT server。默认是 `KT_SERVER_URL`，没有则是这台电脑上的 server。 |
| `--pwd`、`--last`、`--here`、`--missing-images` | `resume` | 同 `kt resume`。 |
| `--creature` | `attach` | 先聚焦的生物（没有指定时：root，否则特权生物，否则第一只）。 |
| `--inline`、`--hybrid`、`--fullscreen` | 全部 | 这次运行的布局。 |

### `kt attach`

在 ktui 里打开 KT server（`kt serve`、`kt web`、应用）中运行的会话。离开时只会断开，会话继续。`session` 是它的标题或代号。

```
kt attach [session] [--url URL] [--creature NAME] [--mode inline|hybrid|fullscreen]
kt attach --forget [--url URL]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--url` | str | `KT_SERVER_URL`，没有则是这台机器上的 server | 要连接的 KT server。 |
| `--creature` | str |（无）| 先聚焦的生物（没有指定时：root，否则特权生物，否则第一只）。 |
| `--mode` | `inline\|hybrid\|fullscreen` | 上次记住的 | 这次运行的布局。 |
| `--forget` | 旗标 | 关 | 忘记为 `--url` 的 server 记住的登录；没给时，忘记唯一记住的那个。 |

server 会问来的是谁时，直接在终端里回答：先是 host token，再来是账号与密码。登录会按 server 的地址和 API 密钥一起记在这台电脑上，直到你忘记它，或 server 不再接受；设置 `KT_HOST_TOKEN` 就不会问 token。连接中断时会怎样，见[别处的服务器](../guides/terminal-commands.md#别处的服务器)。

### `kt setup`

连接模型。在终端里会提问；加上 `--source` 就不提问，适合脚本。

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

- `--source`：`key`、`env`、`server`、`codex`、`openrouter`，其他程序的登录（`codex-cli`、`grok-cli`、`opencode`），或自己登录的程序（`claude-code`、`agy`）。写出某个登录，就是允许 KT 读取它（`codex-cli` 还允许把更新后的登录写回 CLI 的文件）；写出某个程序，就会安装它的扩展包。
- `--provider`：key 属于哪一家公司。
- `--key-env NAME`：存放 key 的环境变量。`key` 会把它复制进 KT；`env` 每次读取变量，不复制。
- `--url`：模型服务器的地址，或清单里没有的供应商的地址；它的 key 从 `--key-env` 取得。
- `--api`：`--url` 后面是哪一种 API：`openai`（chat completions）、`responses` 或
  `anthropic`。不写时从地址判断，大多数是 `openai`。
- `--model`：要用的模型。服务器有好几个模型时必填。
- `--start`：`ready` 用 kt-biome 的生物开始，`own` 创建一只你自己的简单生物。
- `--approvals`：`ask` 或 `free`，生物改东西之前是否先询问；见[改东西前先询问](../guides/asking-before-changes.md)。
- `--tutorial`：在练习文件夹（配置文件夹里的 `practice`）上五堂短课：生物、改东西前的询问、频道、后台工作，以及关掉再回来的会话。没有模型时是演示，回答事先写好，工具、文件和询问都是真的。
- `--check`：只说明是否已连接模型。已连接时退出码为 `0`。
- `--if-needed`：KT 已经设置过或用过时，什么都不做。
- `--json`：以 JSON 打印结果。
- `--forget NAME`：不再使用另一个程序的登录。
- `--home-dir`: 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。
- `--lang`：`en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。默认为系统语言。

保存之前，KT 会发一个简短的请求给模型；没有得到回答，就什么都不改。退出码：`0` 已连接，`1` 失败或离开，`2` 缺少信息。

### `kt doctor`

检查环境：配置目录、已安装套件、KT 自己的库、终端指令、桌面窗口支持、默认模型。全部通过时退出码才是 `0`。检查之后会列出现在开放的内容，和 **设置 → 检查** 是同一份清单：读取这台电脑上正在运行的服务器；没有服务器时，只看这台电脑本身。这份清单不影响退出码。

KT 的库如果缺少、版本不合或少了文件，会列出是哪一个，以及修复这份安装的那一个命令。`PATH` 上有不止一个 KT 时，会全部列出并附上各自的移除命令；`kt --version` 也会列出。

```
kt doctor [target] [--llm NAME] [--ping] [--home-dir PATH]
```

- `target`：要以严格检查构建的生物目录、配方或套件参照。看起来像写错的未知字段、没有意义的子代理字段，KT 没有的内置子代理，以及配方写了但团队里没有的频道或生物，以 `!` 列出，不算失败。
- `--llm`：改检查这个模型，而不是默认模型。
- `--ping`：另外进行一次真实（会计费）的模型调用。
- `--home-dir`: 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt validate`

分享之前检查包、生物或配方，不需要模型。

```
kt validate [target]
```

- `target`：包（默认是当前文件夹）、生物或配方的文件夹，或 `@包`、`@包/creatures/名称` 这样的引用。不必先安装。

每个错误一行：`文件:行号: 哪里不对`。写着“提醒：”的不是错误。没有错误时退出码是 `0`，否则是 `1`。包的代码会被导入。`kt doctor 包` 除了检查这台电脑，也做同样的检查。见[检查包](../guides/packages.md#检查包)。

### `kt open`

在桌面 app 打开目录或 `.kohakutr` 会话文件。这台机器上必须启动过该 app 一次。

```
kt open <path>...
```

### `kt link`

邀请在 KT 外面运行的 Agent（Claude Code、Codex 等）进入运行中服务器的一个会话，或管理整个 KT。见[共生者](../guides/symbionts.md)。

```
kt link invite [--privileged] [--at URL] [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link list [--session NAME | --kt] [--url URL] [--home-dir PATH]
kt link remove NAME [--session NAME | --kt] [--url URL] [--home-dir PATH]
```

- `invite`：打印要交给 Agent 的那一行。代码只能用一次，10 分钟内有效。
- `list`：邀请了谁、在哪个会话或管理整个 KT，以及最后一次看到的时间。
- `remove`：请 Agent 离开；它的密钥随即失效。
- `--privileged`：Agent 可以改动整张图，和你自己加入的生物相同。
- `--at`：Agent 在另一台机器时，它连到这个服务器的地址。
- `--session`：会话的 id 或名称；开着好几个时，`invite` 需要它。
- `--kt`：不是一个会话，而是整个 KT：Agent 和 Gems 一样管理它。
- `--url`：要询问的 KT 服务器；默认是这台机器上 `kt serve` 启动的那个。
- `--home-dir`: 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

Agent 自己用的是 `kt-link`（`kt link` 后面接 `join`、`who`、`send`、`ask`、`wait`、`read` 等是同一个程序）；
`kt-link --help` 列出它的命令。

### `kt shims`

为没有放上 PATH 的安装，把 `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 放到 PATH。

```
kt shims {install | status | uninstall}
```

- `install`：在 PATH 上的目录创建这些指令。
- `status`：它们在哪里、该目录是否在 PATH 上。
- `uninstall`：移除它建立的指令。

在 Windows 上用 pip 安装时，它不建立任何东西，而是告诉你改用 `pipx install kohakuterrarium`。

---

## 套件

### `kt install`

从市场、git 网址、文件夹或 zip 文件安装包，连同它需要的其他包。

```
kt install <source> [-e|--editable] [--name <name>] [--no-deps]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `-e`、`--editable` | flag | （无） | 写一个 `<name>.link` 指向来源，而不是复制内容。 |
| `--name` | str | 从 URL/路径推得 | 覆盖安装的套件名称。 |
| `--no-deps` | flag | （无） | 不安装套件声明的 Python 依赖。 |

`<source>` 可以是：

- Marketplace 名称：`@name`、`@name@version` 或 `@source/name`。
- Git 网址，后面可以加 `@版本` 指定 tag、分支或 commit（克隆到 `~/.kohakuterrarium/packages/<name>`）。
- 文件夹（复制进去；加 `-e` 则是链接）。
- Zip 文件的路径或网址。

包没装成，或装好了但缺了需要的 Python 库时，以代码 1 结束。

### `kt uninstall`

移除已安装的包。你在里面改过的文件会留在 `~/.kohakuterrarium/package-changes/` 下面。不写名称时，会列出已安装的包，并说明怎么卸载 KohakuTerrarium 本身：[`kt self-uninstall`](#kt-self-uninstall)。

```
kt uninstall [<name>]
```

### `kt update`

更新一个从 git 或市场安装的包，或用 `--all` 更新全部。链接和复制进来的会跳过，但会补上缺少的 Python 库。你自己的修改[会保留](../guides/packages.md#你改过的文件)。

```
kt update [target] [--all]
```

| 旗标 | 型别 | 说明 |
|---|---|---|
| `--all` | flag | 更新每一个 git 来源的套件。 |

### `kt edit`

用 `$EDITOR` (没有则 `$VISUAL`、最后 `nano`，Windows 上是记事本) 打开生物或生态瓶 config。

```
kt edit <target>
```

`target` 是套件参照 (`@pkg/creatures/name`)；`@` 可以省略。

### `kt marketplace`

浏览套件，并管理 `kt install @<name>` 查找的来源。见[套件](../guides/packages.md)。

```
kt marketplace {list | add | remove | reset | refresh | search | info}
```

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list` | 已配置的来源。 |
| `add` | `add <url> [--alias NAME]` | `url` 是指向 `registry.yaml` 的 https URL。`--alias` 为来源取短名。 |
| `remove` | `remove <url or alias>` | |
| `reset` | `reset` | 还原内置的来源清单。 |
| `refresh` | `refresh` | 清掉缓存并重新拉取所有来源。 |
| `search` | `search [query] [--tag T] [--author A] [--json]` | `query` 比对名称与描述。 |
| `info` | `info <spec>` | `@name`、`@name@version` 或 `@source/name`。 |

---

## 配置：`kt config`

每个命令都接受 `--home-dir PATH`：服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

### `kt config show`

印出 CLI 用到的每个 config 档路径。

### `kt config path`

印出某个 config 的路径，对象可以是：`home`、`llm_profiles`、`api_keys`、`mcp_servers`、`ui_prefs`。

```
kt config path [name]
```

### `kt config edit`

用 `kt edit` 的编辑器打开 config 档。不给名字默认打开 `llm_profiles`。

```
kt config edit [name]
```

### `kt config provider` (别名：`kt config backend`)

管理 LLM provider (backend)。

#### `kt config provider list`

显示每个 provider 的名称、backend 类型、provider identity、native tools 与 Base URL。

#### `kt config provider models`

`kt config provider models <provider>` 会拉取当前的目录并打印推理用的 ID。加上 `--save <model-id>` 会用返回的上限创建本地 preset；该 provider 下已有同一模型的 preset 时，会打印它的名称。支持目录的 provider 也会出现在设置页的模型浏览器。

#### `kt config provider add`

互动式。会问 backend type、base URL、`api_key_env`、provider identity，以及要暴露的 provider-native tools。prompt 会提供 `openai`、`anthropic`、`codex`、`grok-subscription`，以及已安装套件带来的类型。

```
kt config provider add [name]
```

`kt config provider add` 和 `kt config provider edit` 共用同一条互动式路径；唯一差别是 `edit` 需要给 positional 名称，并预填现有值。

#### `kt config provider edit`

字段同 `add`，预填现有值。

```
kt config provider edit <name>
```

#### `kt config provider outage`

```
kt config provider outage [name] [on | off | default] [--tries N] [--first-wait SECONDS]
```

供应商的[服务没有响应时](configuration.md#服务没有响应时)，生物怎么做。不给名称时列出你能用的供应商，只给名称时显示那一个。`--tries 0` 表示没有上限，`default` 回到默认值。`on` 也让 `kt run --task` 与管道输入等待；它们只在供应商或生物有设置时才等。修改从下一次出问题时开始生效，运行中的生物也一样。

#### `kt config provider delete`

```
kt config provider delete <name> [--presets | --no-presets]
```

`--presets` 会一起删除该 provider 的 preset，`--no-presets` 会保留它们。两者都没给时，在终端里会列出名称并询问，在脚本里则保留。保留的 preset 在重新添加同名 provider 后就能继续使用。命令会说明哪些设置（例如默认模型或某个 Gems）现在没有可用的模型。

### `kt config llm` (别名：`kt config model`、`kt config preset`)

管理 LLM preset。

#### `kt config llm list`

每个模型一行：`provider/name`、供应商自己的名称、可用的变体（在 `@` 后面），以及哪一个是默认。列出你自己的 preset，加上已有密钥或已登录的供应商的内置 preset。

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--all` | flag | （无） | 列出所有内置 preset。`✓` 表示可以使用，`·` 表示它的供应商还没有密钥。 |

#### `kt config llm show`

印出完整 preset：名称、provider、backend type、model、`max_context` / `max_output`、base URL、`api_key_env`、temperature、reasoning_effort、service_tier、目前的 variation selection (若有)、preset 宣告的 variation group 及其选择器范例 (例如 `anthropic/claude-opus-5.6@reasoning=xhigh`)、以及 `extra_body`。

```
kt config llm show <name>
```

#### `kt config llm add`

互动式。会询问是否把新 preset 设成默认 (默认 No)。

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

不给引数时印出目前默认。给 `name` 就设成默认。

```
kt config llm default [name]
```

### `kt config key`

管理存起来的 API key。

#### `kt config key list`

字段：provider、api_key_env、来源 (`stored`/`env`/`missing`)、遮罩过的值。

#### `kt config key set`

把 API key 存到 `~/.kohakuterrarium/api_keys.yaml`。没给 `value` 时会遮罩提示输入。这台电脑上运行中的 KT 会在下一回合采用。

```
kt config key set <provider> [value]
```

#### `kt config key delete`

清除存起来的 key (provider 的条目本身保留)。

```
kt config key delete <provider>
```

### `kt config login`

`kt login` 的别名，包括 `--device-auth`。见 [Auth](#auth)。

### `kt config mcp`

管理全局 MCP server 目录 (`~/.kohakuterrarium/mcp_servers.yaml`)。

- `list`：显示文件路径与 server 清单。
- `add [name]`：互动式。会问 transport（`stdio`、`streamable_http` 或 `sse`；`http` 作为 `sse` 的旧名称仍被接受）、command、args JSON、env JSON、URL、headers JSON、connect timeout。未知的 transport 会被拒绝并列出可选值。
- `edit <name>`：互动式编辑。
- `delete <name>`：移除条目。

### `kt config spawn`

显示或设置整个 KT 的[生成上限](configuration.md#生成上限)：由其他生物生成的
生物，下面可以活着多少生物。运行中的 KT 从下一次生成起就按新的值。

```
kt config spawn {show | set first <数字|unlimited|default> | set ratio <0-1|default>}
```

### `kt config node`

显示或选择服务器的生物在哪里运行（[节点进程](configuration.md#节点进程-nodejson)）。
服务器在启动时读取。`idle_minutes 0` 表示进程永不结束。

```
kt config node {show | set process <same|separate|default> | set idle_minutes <分钟|default>}
```

### `kt config logs`

显示或设置 KT 几天后删除自己的[日志文件](configuration.md#日志文件-logsjson)；`0` 表示全部保留。

```
kt config logs {show | set keep_days <天数|default>}
```

### `kt config moved`

告诉 KT 一个搬走的文件夹现在在哪里，让提到旧位置的会话、项目、保存的记忆、链接的包和 MCP 服务器都找得到它（[备份与搬家](../guides/back-up-and-move.md)）。旧位置可以是另一种系统的路径。不带参数会列出告诉过的；两次都写旧位置就会忘记它。运行中的 KT 会立刻跟上。

```
kt config moved [<旧文件夹> <新文件夹>]
```

### `kt config drive`

经 Studio 设置门面管理 [Drive 运行时设置](configuration.md#drive-设置-drive-settingsyaml)
（`~/.kohakuterrarium/drive-settings.yaml`）。保存与应用是分离的——纯
CLI 没有运行中的引擎，所以 `apply` 报告有效性，而不是一次活替换。

```
kt config drive {show | registrations | set <field> <value> | apply}
```

- `show`：运行时 enabled 状态 + tuning + 每个注册项的 enabled 状态。
- `registrations`：列出已安装的 Drive 注册项及其 enabled / 加载状态。
- `set <field> <value>`：设一个运行时字段或切换一个注册项，然后保存
  （CAS 检查）。字段形式：运行时字段（`enabled true`、
  `max_active_per_creature 8`、`retry.max_attempts 3`）或
  `registration:<name> on|off`（例如 `registration:generic on`）。不存在的名称会报错，
  并列出可用的名称。
- `apply`：校验已保存设置能否解析；报告
  `restart_required` / `rejected`（运行中的服务器在重启时，或在设置页按**应用**后，才拾取有效文件）。

---

## Auth

### `kt login`

对某个 provider 做验证。

```
kt login [<provider>] [--device-auth] [--home-dir PATH]
```

- 没有 `base_url` 的 `codex` backend：在这台电脑的浏览器中用 ChatGPT 登录，完成后回到 `127.0.0.1` 的 1455 或 1457 端口。通过 SSH、没有桌面，或两个端口都被占用时，会打印一个网址和一个代码，可在任何设备上输入；`--device-auth` 直接使用代码。Token 存在 `~/.kohakuterrarium/codex-auth.json`。设置了 `base_url`（自定义的 OpenAI Responses 端点）时改为询问 API key。
- API-key backend：遮罩提示输入，存到 `~/.kohakuterrarium/api_keys.yaml`。
- 通过自己套件登录的 provider：会说出是哪个套件；KT 不保存它的 key。
- 不给 provider 时列出它们的名称，并以 `2` 退出。
- `--home-dir`: 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

---

## Model

### `kt model`

`kt config llm list`、`default`、`show` 的简短写法。

```
kt model list [--all]
kt model default <name>
kt model show <name>
```

---

## 历史搜索：`kt history`

`kt search` 与 `kt embedding` 是 `kt history search` 与 `kt history index` 的简写。

### `kt history index`、`kt embedding`

为已存的会话建 FTS 与向量索引。`<session>` 接受名字前缀、完整档名或路径；旧的 `.kt` 扩展名除了 `.kohakutr` 外也会辨识。

```
kt embedding <session> [--provider ...] [--model ...] [--dimensions N]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--provider` | `auto\|model2vec\|sentence-transformer\|api` | `auto` | `auto` 是 `model2vec`，没有它时用 `sentence-transformer`。 |
| `--model` | str | 视 provider 而定 | 该 provider 对应的 model，含别名如 `@tiny`、`@best`、`@multilingual-best`。 |
| `--dimensions` | int | （无） | Matryoshka 截断 (较短的向量)。 |

### `kt history rebuild`、`kt memory rebuild`

离线重建整个 Session 的搜索索引，并压缩文件。旧名 `kt memory rebuild` 仍可使用。

```bash
kt history rebuild <session> [--dry-run] [--vectors auto|drop|rebuild]
                          [--provider auto|model2vec|sentence-transformer|api]
                          [--model ...] [--dimensions N]
```

`--vectors` 默认是 `auto`：已有向量时，在终端里会询问怎么处理，脚本则必须指定 `drop` 或 `rebuild`。
Provider、model 与 dimensions 用于向量重建；不给时沿用这个会话上次索引所用的。若更新开始后维护失败，保持 Session 停止，直至重建成功或
恢复备份。备份、兼容性和恢复说明见[历史搜索指南](../guides/history-search.md)。

### `kt history search`、`kt search`

搜索会话的历史。`<session>` 接受与 `kt embedding` 相同的形式 (旧的 `.kt` 也辨识)。会先索引新事件，会话运行中也一样。

```
kt search <session> <query> [flags]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--mode` | `fts\|semantic\|hybrid\|auto` | `auto` | 搜索模式。Auto 在 Embedding 可用时使用 hybrid，否则使用 FTS。 |
| `--agent` | str | （无） | 只看某只代理的事件。 |
| `--type` | `user\|text\|tool_call\|tool_result\|trigger\|channel\|subagent` | （全部） | 只看这种类型的事件。可重复。 |
| `--tool` | str | （无） | 只看这个工具或子代理的调用与结果。 |
| `-k` | int | `10` | 最多返回几笔。 |

---

## Drive 记录：`kt drive`

`kt drive` 非互动式地管理一个已保存 session 里的
[Drive](../concepts/multi-agent/drive.md) 记录——它经 Studio resume 该
session（Studio 解析该节点的 Drive 设置）、跑一个操作、打印稳定表格或
`--json`，然后关停。

```
kt drive --session <id> [--json] {list | show | create | assign | transition | deliveries | replay}
```

- `--session <id>`（必填）：session 名称/前缀或 `.kohakutr` 路径。
- `--json`：输出 service DTO 形状而非表格。

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list [--status active,blocked] [--kind K] [--mine] [--graph ID]` | 遮蔽后的行。 |
| `show` | `show <drive_id>` | 完整记录（用它读当前 revision）。 |
| `create` | `create --kind K --title T [--scope graph\|creature] [--creature ID] [--graph ID] [--priority N] [--spec-json JSON]` | operator 拥有的 Drive。`--scope creature` 需要 `--creature`；session 有多个图时需要 `--graph`。 |
| `assign` | `assign <drive_id> <creature> --revision N` | 指派给一个图成员。 |
| `transition` | `transition <drive_id> <status> --revision N [--reason R]` | pause/resume/cancel/…；`active` 也会重新开始一个已取消的。 |
| `deliveries` | `deliveries <drive_id>` | 投递历史。 |
| `replay` | `replay <delivery_id>` | 重放一个死信投递。 |

变更（`assign`、`transition`）需要 `--revision N`；省略它会带着重新拉取
的指示失败，而不是悄悄覆盖。exit code 对脚本有意义（见
[Exit code](#exit-code)）。终态 `propose`/`approve`、`unassign` 与所有权
转移通过 HTTP API 和互动式 `/drives` 命令暴露，而不是这个顶层自动化 CLI。

---

## Gems：`kt gems`

[Gems](../guides/gems.md) 是照看你整个 KT、会自己醒来的生物。Gems 住在 KT server
里：每个命令都向运行中的 server 发出，没有就在后台启动一个。旧名 `kt gem` 仍可使用。

```
kt gems [--json] {list | new | show | open | wake | rest | diary | work | connect | chat | set | remove}
```

- `--json`：打印 server 的回答。`<name>` 是名称或 id。

| 子命令 | 形式 | 说明 |
|---|---|---|
| `list` | `list` | 所有 Gems 与各自下次醒来的时间。默认子命令。 |
| `new` | `new [name] [--for TEXT] [--folder PATH] [--model M] [--creature C] [--rhythm day\|patrol\|steady]` | 设置一个新的，它立刻醒来。不给名称时，用一种宝石的名字。它看得到整个 KT；`--folder` 是请它特别留意的文件夹，可以给多次。 |
| `show` | `show <name>` | 状态与所有设置。 |
| `open` | `open <name>` | 在终端 UI 里和它说话。 |
| `wake` | `wake <name>` | 立刻叫醒，休息中也一样。 |
| `rest` | `rest <name> [--end]` | 休息到第二天早上；`--end` 结束休息。 |
| `diary` | `diary <name> [-n N]` | 它做了什么，最新的在前（默认 10 条）。 |
| `work` | `work <name> [words ...] [--wake WHEN]` | 未完成的清单；带文字则新增一项。 |
| `connect` | `connect <name> [--app APP]` | 一步一步连接聊天应用（例如 Discord）的机器人；在终端里会问是哪一个；`--app` 直接指定。见[指南](../guides/gems.md#在-discord-里)。 |
| `chat` | `chat <name> [--place NAME [--kind mine\|group] [--everybody on\|off] [--collect SECONDS] [--typing on\|off] [--hear NAME] [--ignore NAME] [--forget]] [--check] [--disconnect BOT]` | 连到了哪里、谁会被听到；加上参数就是修改。 |
| `set` | `set <name> <key=value ...>` | 修改设置，见[指南](../guides/gems.md#设置)。 |
| `remove` | `remove <name>` | 连同清单与日记一起移除。它的会话留着。 |

---

## Web 与桌面 UI

### `kt web`

跑 web server (阻塞、单一程序)。

```
kt web [flags]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 绑定 host。 |
| `--port` | int | `8001` | 绑定 port。被占用会自动递增。 |
| `--dev` | flag | （无） | 不需要先 build 前端（另外执行 `vite dev`）。 |
| `--log-level` | 同 `kt run` | | |

### `kt app`

在桌面窗口里打开 KT（需要 pywebview：`pip install "kohakuterrarium[desktop]"`）。

```
kt app [--port 8001] [--log-level ...]
kt app --quit
```

- 里面住着 Gems 时，关闭窗口后 KT 会继续运行；下一次 `kt app` 会打开它的窗口。见[指南](../guides/desktop-app.md#kt-app-与-gems)。
- `--quit`：结束没有窗口的 KT。窗口还开着时不做任何事，并以 1 结束；请在窗口里退出。

### `kt serve`

Web server 的 daemon 管理。程序状态存在 `~/.kohakuterrarium/run/web.{pid,json,log}`。

#### `kt serve start`

以 detached 方式启动 server 程序。单独执行 `kt serve` 等于用默认值做同一件事；旗标要写在 `start` 后面。

```
kt serve start [flags]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `127.0.0.1` | 绑定 host。 |
| `--port` | int | `8001` | 绑定 port。 |
| `--dev` | flag | （无） | 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |
| `-f`、`--foreground` | flag | （无） | 在这个终端里运行，不 detach。`status` 与 `stop` 也找得到它。 |
| `--no-resume` | flag | （无） | 不恢复 server 上次停止时正在运行的会话。 |
| `--mode` | `standalone\|lab-host` | `standalone` | `lab-host` 另外接受其他机器上的 worker；见[多台机器](#多台机器)。 |
| `--lab-bind` | host:port | `127.0.0.1:8100` | `lab-host`：worker 连接的地址。 |
| `--lab-token` | str | 自动生成并保存在 `<config dir>/host-token` | `lab-host`：worker 必须出示的共享 token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 配置目录；会设置 `KT_CONFIG_DIR`。 |

#### `kt serve stop`

服务器保存会话后结束；有生物在工作时，命令会写出它们的名字。超过 `--timeout` 秒，服务器不管在做什么都会被结束。

```
kt serve stop [--timeout 30] [--home-dir PATH]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--timeout` | float | `30` | 有序结束可以用的秒数。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve restart`

先 `stop`，再用运行中的 server 启动时的旗标 `start`。接受 `stop` 的 `--timeout` 与 `start` 的所有旗标；这次给的旗标会取代之前的。`--no-resume` 只对这次重新启动有效。

KT 2.x 的 server 也这样换到已安装的版本。2.x 只记录了地址、端口、`--dev` 和日志级别：`--mode`、`--lab-bind`、`--lab-token` 要再给一次。

```
kt serve restart [--timeout 30] [flags of start]
```

#### `kt serve status`

打印服务器是否在运行，以及地址、进程编号、版本、git commit 和日志文件。上一个服务器没有收尾就结束时会说明，并以 1 结束。

```
kt serve status [--home-dir PATH]
```

- `--home-dir`: 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

#### `kt serve at-login`

在这位用户登录时启动服务器，不开窗口。默认关闭。

```
kt serve at-login [on | off | status] [start 的旗标]
```

旗标和 `start` 相同，但没有 `--dev`、`--foreground` 与 `--lab-token`。`on` 会记住它们，以及说明 KT 的文件在哪里、谁能连进来的 `KT_*` 变量。不加字时说明目前的状态。
它只属于这位用户，不需要管理员权限：在 Windows 是名为 **KohakuTerrarium** 的启动应用，在 macOS 是 launch agent，
在 Linux 是用户的 systemd unit。崩溃后服务器会再次启动；`kt serve stop` 之后则停到下次登录。

#### `kt serve logs`

读 `~/.kohakuterrarium/run/web.log`。

```
kt serve logs [--follow] [--lines 80] [--home-dir PATH]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--follow` | flag | （无） | Tail log。 |
| `--lines` | int | `80` | 一开始印的行数。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。 |

#### `kt serve tunnel`

用手机使用运行中的服务器，见[在外面使用](../guides/use-from-outside.md)。不加动作时会打开网址、打印二维码，并询问是否允许设备。

```
kt serve tunnel [--way <way>] [--home-dir PATH] [status | close | remove <id> | forget <way> | page [<address>] | allow-public | refuse-public]
```

| 参数 | 说明 |
|---|---|
| `status` | 网址、已配对的设备与网页，以及上次拒绝了什么。 |
| `close` | 关闭网址。在家庭网络配对的设备会留在列表中，临时网址的设备会移除。 |
| `remove <id>` | 移除已配对的设备并断开它的连接。 |
| `forget <way>` | 忘记 `cloudflare-fixed` 或 `ngrok` 的设置与它的设备。已经创建的东西会留在你在该公司的账号里。 |
| `page [<address>]` | 打印代码，让另一个 KT 的网页使用这个 KT，并询问是否允许。加上那个网页的网址时，还会打印已填好代码的链接。只用于没有登录的 KT。 |
| `allow-public`、`refuse-public` | KT 没有登录时放行来自互联网的请求，因为你自己的隧道或代理会检查谁能进来；以及改回拒绝。 |
| `--way` | 设备如何连到这台电脑。`home`：家庭网络。`cloudflare-quick`：通过 Cloudflare 的临时网址（实验功能），电脑上没有 `cloudflared` 时会下载它。`cloudflare-fixed`：Cloudflare 上你自己域名的名称。`ngrok`：你的 ngrok 账号的网址。后两种第一次使用时会询问设置。 |
| `--home-dir` | 服务器以 `--home-dir` 启动时，它的配置文件夹。 |

---

## 多台机器

见 [Laboratory](../guides/laboratory.md)。

### `kt host`

在前台运行 lab host：等于 `kt serve start --mode lab-host --foreground`，默认值让其他机器连得到。

```
kt host [flags]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--host` | str | `0.0.0.0` | HTTP 绑定 host。 |
| `--port` | int | `8001` | HTTP port。 |
| `--lab-bind` | host:port | `0.0.0.0:8100` | worker 连接的地址。 |
| `--lab-token` | str | `KT_HOST_TOKEN`, `<config dir>/host-token` | worker 必须出示的共享 token。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 这个 host 的配置目录。 |
| `--dev` | flag |（无）| 同 `kt web`。 |
| `--log-level` | 同 `kt run` | | |

### `kt lab-client` (别名：`kt client`)

把这台机器以 worker 身份连到 lab host，在前台运行。

```
kt lab-client --host <ws-url> --token <token> [flags]
```

| 旗标 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `--host` | URL |（无）| host 的 `--lab-bind` 地址，例如 `ws://192.168.1.10:8100`。 |
| `--token` | str |（无）| host 的 `--lab-token`。 |
| `--name` | str | 这台电脑的名称 | 这个 worker 的名称，在 host 上必须唯一。 |
| `--home-dir` | path | `~/.kohakuterrarium` | 这个 worker 的配置目录：密钥、OAuth token、profile、会话。 |
| `--session-dir` | path | `<home-dir>/sessions` | 会话文件的位置。 |
| `--heartbeat-interval` | 秒 | `5.0` | 心跳间隔。 |
| `--log-level` | 同 `kt run` | | |

host、token 与名称也能来自 `KT_HOST_URL`、`KT_HOST_TOKEN`、`KT_CLIENT_NAME`，或配置目录里的 `client.yaml`：见[不用旗标的服务器设置](#不用旗标的服务器设置)。

### `kt service`

`--client` 管理[登录时启动](../guides/laboratory.md#登录时启动工作节点)的 worker。在 Linux 上加 `sudo` 时，安装与管理整台电脑的 systemd unit，见 [systemd 部署](../guides/deployment-systemd.md)。

```
kt service {install | uninstall | status | edit} {--host | --client | --all} [flags]
```

必须指定一种角色：`--host`（lab host）、`--client`（worker）或 `--all`（两者在同一个服务）。`--name` 指定 `--client` 的 worker：不给时是 `worker-1`；对登录时启动的 worker，`status` 与 `edit` 则是全部。`install` 另外接受：

| 旗标 | 默认 | 说明 |
|---|---|---|
| `--home-dir` | `/var/lib/kohakuterrarium…`；登录时启动的 worker：`~/.kohakuterrarium` | 配置目录。对 `--client`：各 worker 目录的上层目录。 |
| `--host-url` |（无）| `--client`：lab host 的 WebSocket URL。 |
| `--host-token` | `--host` 会自动生成 | 共享 token。 |
| `--http-host`、`--http-port` | `0.0.0.0`、`8001` | `--host`：HTTP 地址。 |
| `--lab-bind` | `0.0.0.0:8100` | `--host`、`--all`：worker 连接的地址。 |
| `--no-install` |（无）| 把文件写到当前目录，而不安装；Windows、macOS：只说会做什么。 |

---

## 管理

### `kt admin`

Web server 的访问 token、用户账号与邀请。见[认证](../guides/authentication.md)。

每个命令都接受 `--home-dir PATH`：服务器的文件夹，如果它启动时另外指定了（`--home-dir` 或 `KT_CONFIG_DIR`）。

| 指令 | 说明 |
|---|---|
| `kt admin set-host-token` | 生成并保存 host token。 |
| `kt admin rotate-host-token` | 换掉它；既有客户端会失去访问权。 |
| `kt admin show-host-token` | 打印它。 |
| `kt admin show-host-qr [--url URL]` | 让手机与这个 host 配对的 QR code。看到屏幕的人都能连进来。`--url` 是手机要用的地址（默认：这台机器的 LAN 地址，端口 `8001` 或 `KT_SERVE_PORT` 的值）。 |
| `kt admin set-admin-token` | 生成并保存 admin token。 |
| `kt admin users list` | |
| `kt admin users add <username> [--role user\|admin] [--limited] [--folder PATH]` | 默认角色：`user`。账户默认受信任：什么都能用，实际上能读取主机上的所有内容。加上 `--limited` 时只有自己的工作文件夹和每个 `--folder`，不能运行命令。`'<机器>: <路径>'` 表示已连接机器上的文件夹。 |
| `kt admin users grant <username>` / `kt admin users demote <username>` | 把用户升为管理员，或把管理员降为用户。 |
| `kt admin users trust <username>` | 这个账户什么都能用。 |
| `kt admin users limit <username> [--folder PATH]` | 限制为自己的工作文件夹和每个 `--folder`，不能运行命令。正在运行的生物会停止。 |
| `kt admin users reset-password <username>` | 询问两次新密码，并让该用户登出。会话都保留。 |
| `kt admin users disable <username>` / `kt admin users enable <username>` | 停用时也会吊销该用户的登录。 |
| `kt admin users delete <username> [--yes]` | 一并删除该用户的登录会话与 API token。`--yes` 跳过确认。 |
| `kt admin invitations list` | 未使用的邀请。 |
| `kt admin invitations create [--role user\|admin] [--limited] [--folder PATH] [--expires-in-hours N]` | 默认不会过期。`--limited` 和 `--folder` 与 `users add` 相同。 |
| `kt admin invitations revoke <id>` | |
| `kt admin migrate --from-shared-state --to-user <username> [--dry-run]` | 把共用的 UI 偏好、项目与会话移给某个用户。开着的会话留在原处，退出码为 `1`。`--dry-run` 只打印会移动什么。 |

### `kt self-update`

更新由 launcher 管理的安装（安装脚本或桌面 app）。用 pip 安装的请用 pip 更新。用[包管理器](../guides/package-managers.md)安装的，它会列出该运行的命令，并以 2 退出。见 [App update](../guides/app-update.md)。

```
kt self-update [flags]
```

| 旗标 | 说明 |
|---|---|
| `--check-only` | 打印最新版本。有更新时退出码为 `0`，已是最新为 `1`，查不到为 `2`。 |
| `--dry-run` | 打印会安装什么。 |
| `--rollback` | 回到先前安装的版本。 |
| `--channel` | `stable`、`beta` 或 `nightly`；会记住供之后更新使用。 |
| `--feed-url` | 使用另一个发布源；会记住。 |
| `--pin` | 停在这个版本；会记住。空字符串则清除。 |

### `kt self-uninstall`

从这台电脑卸载 KohakuTerrarium，不管它是怎么安装的。它会列出要删除和要留下的东西并问一次：后台服务器、服务器与 worker 的登录启动项、KT 做的命令与它们在 PATH 中的条目、一行安装的运行环境，以及 KT 下载的东西。由 pip、uv、pipx、[包管理器](../guides/package-managers.md)或桌面应用安装的程序会留下，最后一行会给出删除它的命令。

```
kt self-uninstall [--purge] [-y|--yes]
```

- `--purge`：连同会话、设置、密钥与套件（整个 `~/.kohakuterrarium`）、生物的桌面，以及 KT 存在系统密钥链里的内容一起删除。
- `-y`、`--yes`：不询问。

什么都没有删除时，退出码是 `1`。[哪些删除、哪些留下](../guides/terminal-commands.md#卸载-kt以后再回来)。

---

## Extension

### `kt extension list`

列已安装套件提供的所有工具、插件、LLM preset、Drive registration。Editable 安装会标注。

### `kt extension info`

显示套件 metadata，加上它的生物、生态瓶、工具、插件、LLM preset、Drive registration。

```
kt extension info <name>
```

### `kt extension new`

创建一个马上能用的小包，让你改成自己的：一个工具、一个有设置的插件、一只两者都用的生物，和一个测试。内容就是[第一个包](../tutorials/first-package.md)里的那一个。命令也会说接下来的两步：怎么安装，怎么和它的生物说话。

```
kt extension new <name> [--ui] [--dir .]
```

- `--ui`：改为创建网页界面用的包：一个设置区段和一个侧边面板（[UI 扩展](../guides/ui-extensions.md)）。
- `--dir`：要创建在哪个目录（默认为当前目录）。

---

## MCP

### `kt mcp list`

列某只代理 `config.yaml` 的 `mcp_servers:` 区段里宣告的 MCP server。每个都列出 transport、command、URL、args，以及环境变量与 header 的名称。

```
kt mcp list --agent <path>
```

MCP server 也可以放在 `~/.kohakuterrarium/mcp_servers.yaml` 的全局目录里，由 [`kt config mcp`](#kt-config-mcp) 管理。每只生物也都会得到那些 server；自己的条目同名时以自己的为准。`kt mcp list` 只显示它自己的。

### `kt mcp logout`

清除某个 MCP server 的 OAuth 登录。

```
kt mcp logout <name> [--agent <path>]
```

`--agent` 会在该 Agent 的配置里查找 server，而不是全局目录。

### `kt mcp-serve`

把 KT 的工具以需认证的 MCP server 提供给其他程序。见 [MCP server](../guides/mcp-server.md)。

| 指令 | 说明 |
|---|---|
| `kt mcp-serve setup [flags]` | 问答式配置，或用 `--non-interactive` 搭配下列旗标。 |
| `kt mcp-serve start [--temporary] [--wait SECONDS]` | 把当前目录注册为工作区，并以已保存的配置启动；没有配置或加上 `--temporary` 时，使用 Cloudflare 的临时网址。电脑上没有 `cloudflared` 时会下载它。`--wait`：等待公开地址响应的秒数（1 到 120）。不加时，固定地址几次检查失败后就不再等待，最多 30 秒；临时地址为 120 秒。地址没有响应时退出码为 1，即使服务已在本机运行。 |
| `kt mcp-serve restart [--wait SECONDS]` | 应用变更后的配置。临时网址会换成新的。 |
| `kt mcp-serve stop` | |
| `kt mcp-serve status` | |
| `kt mcp-serve url [--configured]` | 连接 URL。`--configured`：下次启动会使用的 URL。`openai` 模式下显示要在 ChatGPT 中选择的隧道。 |
| `kt mcp-serve rotate` | 换新密钥；端点必须已停止。 |
| `kt mcp-serve workspace add <name> <path>` | 注册目录。 |
| `kt mcp-serve workspace list` | |
| `kt mcp-serve workspace remove <name> [--force]` | |
| `kt mcp-serve migrate --workspace <path> --name <name> [--legacy-state-dir <path>]` | 导入旧版的端点。 |

全部都接受 `--home-dir <path>`（另一个配置目录）；除了 `url` 之外也都接受 `--json`。

`setup` 的旗标：

| 旗标 | 说明 |
|---|---|
| `--non-interactive` | 不询问；没给的值沿用已保存的配置。 |
| `--mode` | `cloudflare-quick`（临时网址，适合先试试）、`ngrok`、`cloudflare-fixed` 或 `cloudflare`（你自己的域名）、`openai`（OpenAI 自己的隧道，供 ChatGPT 使用）或 `external`（HTTPS 入口由你自己维护）。 |
| `--origin` | 公开的 HTTPS 地址，不含路径。`cloudflare-quick` 与 `openai` 模式不使用。 |
| `--port` | 本地 port。 |
| `--ngrok-bin`、`--ngrok-config`、`--clear-ngrok-config` | ngrok 程序与配置文件。 |
| `--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials` | Cloudflare tunnel。 |
| `--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file` | OpenAI 的隧道：它的程序、ID，以及只放密钥的文件。 |
| `--probe-proxy`、`--clear-probe-proxy` | 检查公开地址时使用的本地 HTTP proxy。 |
| `--config`、`--clear-config` | 列出要提供的工具与委派目标的 YAML 文件。 |

---

## 文件路径

| 路径 | 用途 |
|---|---|
| `~/.kohakuterrarium/` | Home。 |
| `~/.kohakuterrarium/llm_profiles.yaml` | LLM preset 与 provider。 |
| `~/.kohakuterrarium/api_keys.yaml` | 存储的 API key。 |
| `~/.kohakuterrarium/mcp_servers.yaml` | 全局 MCP server 目录。 |
| `~/.kohakuterrarium/ui_prefs.json` | UI 偏好配置。 |
| `~/.kohakuterrarium/codex-auth.json` | Codex OAuth token。 |
| `~/.kohakuterrarium/sessions/*.kohakutr` | 存起来的会话 (旧的 `*.kt` 也接受)。 |
| `~/.kohakuterrarium/packages/` | 已安装套件 (复制或 `.link` 指标)。 |
| `~/.kohakuterrarium/run/web.{pid,json,log}` | Web daemon 状态。 |
| `~/.kohakuterrarium/logs/` | 日志文件，每个进程一个；[`logs.json`](configuration.md#日志文件-logsjson) 决定保留多久。 |
| `~/.kohakuterrarium/config.toml`、`auth.db` | 服务器的 token 与账号；见[验证](../guides/authentication.md)。 |
| `~/.kohakuterrarium/host-token` | worker 向 lab host 出示的 token。 |
| `~/.kohakuterrarium/host.yaml`、`client.yaml` | [不用旗标的服务器设置](#不用旗标的服务器设置)。 |
| `~/.kohakuterrarium/drive-settings.yaml`、`spawn.json`、`node.json` | [Drive](configuration.md#drive-设置-drive-settingsyaml)、[生成上限](configuration.md#生成上限)、[节点进程](configuration.md#节点进程-nodejson)。 |
| `~/.kohakuterrarium/ktui.json` | ktui 的版面、主题与语言。 |
| `~/.kohakuterrarium/projects.json` | 项目。 |
| `~/.kohakuterrarium/marketplace-sources.json` | `kt marketplace` 的来源。 |

## 环境变数

| 变数 | 用途 |
|---|---|
| `EDITOR`、`VISUAL` | `kt edit` / `kt config edit` 用的编辑器。 |
| `VIRTUAL_ENV` | `kt --version --verbose` 会印出。 |
| `<PROVIDER>_API_KEY` | 每个 provider 的 `api_key_env` 指到的变数。 |
| `KT_LOOP_STALL_MS` | 服务器进程：事件循环超过这么多毫秒没有响应时，记录它停在哪里。默认 `500`，最小 `20`；设为 `0` 则关闭。见[服务部署](../guides/serving.md#服务器停止响应时)。 |
| `KT_LOOP_STALL_LOG_SECONDS` | 服务器进程：两条此类日志之间的最短间隔（秒）。默认 `10`。 |
| `KT_SECRET_STORE` | API 密钥存放的位置：`file` 或 `keychain`。优先于设置里的开关，此时开关会锁定。 |
| `KT_NODE_PROCESS` | 服务器进程：`separate` 让生物在自己的进程里运行，`same` 则在服务器里。优先于 `node.json`；见[节点进程](configuration.md#节点进程-nodejson)。 |
| `KT_<SHELL>_PATH` | 覆盖指定 shell 的 executable（例如 `KT_BASH_PATH`）；优先于 `KT_SHELL_PATH`。 |
| `KT_SHELL_PATH` | 在没有指定 shell 专用覆盖时，覆盖 `bash` 工具使用的 shell executable。 |
| `KT_CONFIG_DIR` | 设置、密钥、会话、包与 web daemon 状态文件所在的目录（默认 `~/.kohakuterrarium`）。 |
| `KT_SESSION_DIR` | 覆盖 CLI、Studio 和 web API 的会话目录（默认 `<KT_CONFIG_DIR>/sessions`）。生成产物跟随会话写入同级的 `*.artifacts/` 目录。 |
| `KT_SERVER_URL` | 没给 `--url` 时，`kt ui` 与 `kt attach` 使用的 KT server。 |
| `KT_HOST_TOKEN` | `kt ui`、`kt attach`、`kt link` 与 `kt gems` 向要求 host token 的 server 发送的 token；对 lab host 与它的 worker 则是共享 token。 |
| `KT_LOG_STDERR` | `1` 让任何 KT 程序也把日志写到 stderr。 |
| `KT_KTUI_RENDERER` | ktui 的版面：`inline`、`hybrid` 或 `fullscreen`。旗标优先于它，它优先于上次记住的版面。 |
| `KT_SESSION_SUMMARY_SOURCE` | 会话的一行摘要从哪里来：`llm`、`compaction`、`heuristic` 或 `off`。优先于设置里的选择。 |
| `KT_SANDBOX_ALLOW_UNLOCK` | `1` 允许放宽已锁定的 [sandbox](builtin-plugins.md)。 |
| `KT_CREATURES_DIRS`、`KT_TERRARIUMS_DIRS` | 服务器进程：另外寻找生物与 recipe 的文件夹，以逗号分隔。 |
| `KT_MARKETPLACE_SOURCES`、`KT_MARKETPLACE_CACHE_TTL` | marketplace 的来源（以逗号分隔），以及列表保留几秒（默认 `3600`）。见[包](../guides/packages.md)。 |
| `KT_AUTH_*` | Token 与账号：见[验证](../guides/authentication.md)。 |
| `KT_UI_DEV` | 开发 [UI 扩展](../guides/ui-extensions.md)时使用。 |
| `KT_SWITCH_INTERVAL_MS` | 服务器进程（`kt web`、`kt serve`、`kt app`、lab worker）：忙碌的 Python 线程占用解释器多久后让给其他线程。默认 `0.1`；设为 `python` 则保留 Python 自带的 5 ms。数值越大，读取长会话期间其他请求越慢。 |
| `KT_GC_THRESHOLDS` | 服务器进程：垃圾回收阈值，格式为 `gen0,gen1,gen2`。默认 `50000,20,10`；设为 `python` 则保留 Python 自带的值。一次完整回收会暂停所有线程，每百万个对象约 0.1 秒。数值越大回收越少，互相引用成环的对象也会在内存中停留更久。 |
| `KT_STARTUP_TRACE`、`KT_STARTUP_ORIGIN_NS` | 把启动过程的各个时间点写进文件；见[测量启动时间](../dev/testing.md#测量启动时间)。 |

### 不用旗标的服务器设置

`kt serve start`、`kt lab-client` 与容器用的 `kt-aio` 也从环境变量与 YAML 文件读取设置。旗标优先于变量，变量优先于文件。
文件依次是（后面的优先于前面的）：`/etc/kohakuterrarium/<role>.yaml`、配置目录里的 `<role>.yaml`，以及 `KT_CONFIG_FILE` 指定的文件。
`<role>` 对 `kt serve start` 是 `host`，对 `kt lab-client` 是 `client`，对 `kt-aio` 是 `all`。

| 变量 | 键 | 设置 |
|---|---|---|
| `KT_HTTP_HOST`、`KT_HTTP_PORT` | `http.host`、`http.port` | `host`、`all`：`--host` 与 `--port`。 |
| `KT_LAB_BIND` | `lab.bind` | `host`、`all`：`--lab-bind`。 |
| `KT_HOST_TOKEN`、`KT_LAB_TOKEN` | `lab.token` | `host`、`all`：`--lab-token`。前者优先于后者。 |
| `KT_AUTO_RESUME` | `auto_resume` | `host`：`false` 等于 `--no-resume`。 |
| `KT_HOST_URL`、`KT_HOST_TOKEN` | `host_url`、`host_token` | `client`：`--host` 与 `--token`。 |
| `KT_CLIENT_NAME` | `client_name` | `client`：`--name`；`all`：里面那个 worker 的名称。 |
| `KT_SESSION_DIR` | `session_dir` | `client`：`--session-dir`。 |
| `KT_HEARTBEAT_INTERVAL` | `heartbeat_interval` | `client`：`--heartbeat-interval`。 |
| `KT_LOG_LEVEL` | `log_level` | `client`：`--log-level`。 |
| `KT_CONFIG_DIR` | `home_dir` | `--home-dir`。 |

`kt host` 有自己的地址，让其他机器连得到，所以只从这里读取端口、token 与配置目录。

## Exit code

- `0`：成功。
- `1`：一般错误。
- `2`：参数错误或缺少参数。
- `kt run --task` 另有 `124` 与 `130`；见 [`kt run`](#kt-run)。
- 编辑器的 exit code：用于 `kt edit` / `kt config edit`。
- `kt drive` 用一套扩展码好让脚本分支：`0` ok、`1` 错误、`2` 用法、
  `3` 冲突（revision 变了——重新拉取）、`4` 未找到、`5` 权限拒绝。

## 互动式 prompt

这些指令可能会进入互动式 prompt：

- 新安装后的 `kt`、`kt setup`、`kt login`。
- `kt resume` 没给参数、有好几个符合，或会话的文件夹或图片不见时。
- `kt config` 下面 `provider`、`llm`、`mcp` 的所有 `... add`、`... edit`、`... delete`（`mcp delete` 不询问）、`kt config key delete`，以及没给值的 `kt config key set`。
- `kt history rebuild`，当会话已有向量时。
- `kt gems connect`、`kt serve tunnel`、`kt mcp-serve setup`、`kt mcp-serve start`。
- `kt admin users add`、`reset-password`、`delete`；`kt service uninstall`；`kt self-uninstall`。

## 套件参照语法

`@<pkg-name>/<path-inside-pkg>` 会解析到 `~/.kohakuterrarium/packages/<pkg-name>/<path-inside-pkg>`，或跟 `<pkg-name>.link` 走。`kt run`、`kt ui`、`kt info`、`kt edit`、`kt doctor` 与 `--add` 都接受。

## Slash 指令

在 `kt run --mode tui`、`kt run --mode cli` 与 `kt ui` 里，输入列接受 slash 指令：`/help` 列出全部，`/exit` 离开。见 [builtins.md#user-commands](builtins.md#用户命令)。

## 延伸阅读

- 概念：[边界概念](../concepts/boundaries.md)、[会话持久化概念](../concepts/impl-notes/session-persistence.md)。
- 指南：[快速开始指南](../guides/getting-started.md)、[会话指南](../guides/sessions.md)、[生态瓶指南](../guides/terrariums.md)。
- 参考：[配置参考](configuration.md)、[内置模块参考](builtins.md)、[HTTP API 参考](http.md)。

---
title: MCP
summary: 连接 Model Context Protocol 服务器（stdio / SSE / streamable HTTP），让你的生物用上它们的工具。
tags:
  - guides
  - mcp
  - integration
---

# MCP

反过来，想把 KT 自己的工具和本地委派开放给外部客户端，看 [MCP 服务器指南](mcp-server.md)。

这一页讲怎么把 MCP（Model Context Protocol）服务器接到生物上。

MCP 是一个客户端—服务器协议，通过 stdio 或 HTTP 提供工具（以及其他原语）。KohakuTerrarium 是客户端：你在配置里登记一个服务器，框架负责启动子进程或建立 HTTP 连接，之后生物就能通过几个元工具调用这个服务器的工具。

概念入门：[工具](../concepts/modules/tool.md)。MCP 工具就是“普通的工具”，只是动态接进来的。

## 在哪里设置

| 要做什么 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 给所有生物添加服务器 | 设置 → **MCP 服务器** | `ctrl+k` → **MCP 服务器** | `kt config mcp add` |
| 看它能不能用 | 设置 → **MCP 服务器** → **测试** | `ctrl+k` → **MCP 服务器** → 那个服务器 → **测试** | `kt config mcp test <name>` |
| 修改或移除 | 设置 → **MCP 服务器** → 那个服务器 | `ctrl+k` → **MCP 服务器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 看一只生物有哪些服务器、连上了没有 | 对话的“设置” → **工具与插件** → **MCP 服务器** | **设置** → **它的 MCP 服务器** | `kt mcp list --agent <path>` |
| 让正在运行的一只生物不用某个服务器 | 同一个列表里的开关 | 同一个列表，按空格键 | 在聊天里输入 `/module disable mcp/<name>` |
| 给一只正在运行的生物、整个对话或整个项目加服务器 | 同一个列表 → **添加 MCP 服务器** → **给谁用？** | 同一个列表 → **+ 添加 MCP 服务器** | |
| 看或改一个项目的服务器 | 侧边栏的项目 → **⋯** → **MCP 服务器** | | |
| 给一只生物长期加上或去掉一个服务器 | **Studio** → 这只生物 → **它由什么组成** → **工具**旁的 **+** → **接 MCP**；要去掉，就点那个服务器，关掉**使用它** | | 它配置里的 `mcp_servers:` |

正在运行的生物会跟着你的设置变：从它的下一条消息起，新增和修改的服务器就能用了，移除的也没了。生物自己配置里的服务器，在打开它的对话时才读取。

## 服务器给谁用

在对话的“设置”里，每只生物都有自己的服务器列表，写明每个服务器从哪来，也都有开关。在手机上，这个列表在对话的**工具与插件**里。**添加 MCP 服务器**：粘贴的内容和在“设置”里一样，再选给谁用：

| 给谁用 | 谁会有 |
|---|---|
| 只给它，在这个对话里 | 只有这只生物，直到你移除这个服务器，或对话彻底结束 |
| 这个对话里的每一只 | 现在在这个对话里的，以及之后加入或在这里启动的 |
| 这个项目的每个对话 | 在项目文件夹或它下面的文件夹里工作的每个对话，之后新开的也有 |
| 每一只生物 | 和**设置** → **MCP 服务器**一样 |

- **名称相同时**，依次看：只给这只生物的、这个对话的、项目的、它配置文件里的、所有生物都有的，用先找到的那个。其中一处把它关掉，也按这个顺序算。
- **要改“给谁用”**，点名称旁的灰字。写在配置文件里的，点了会跳到 Studio。
- **开关**只管这一只。关掉后 KT 会断开连接，它就不能再用那个服务器的工具，它的子代理也不能。生物正在忙的话，从下一条消息开始生效。

开关，以及给一只生物、给整个对话的服务器，都随对话保存：KT 重启后、开出的分支里、这只生物重新启动后都还在。一个对话并入另一个时，两边的服务器大家都能用。名称相同但内容不同的，整个对话用接收方原有的那个；并进来的生物继续用自己原来的。服务器配置里的密钥和你其他的密钥放在一起，不写进对话的记录文件，所以把文件给别人时不会连密钥一起给出去。

项目的列表里也有所有生物都有的服务器，那里的开关管整个项目。列表存在 KT 配置文件夹的 `projects.json` 里，不会放进项目的文件夹。一个对话[属于哪个项目](sessions.md#项目)，判断方式和侧边栏一样；移到另一个项目后，从下一条消息开始改用那个项目的。别的机器上的项目，列表存在那台机器，服务器也在那台启动。把项目从侧边栏的列表移除，它的 MCP 服务器也会一起移除；存在别的机器上的不会。

写在配置文件里就是 `enabled: false`。只写名称和 `enabled` 的那一条，指的是“设置”里或它所基于的配置里同名的服务器：

```yaml
mcp_servers:
  - {name: filesystem, enabled: false}   # 这只生物不用它
```

在 `mcp_servers.yaml` 里写 `enabled: false`，所有生物都不用；某只生物的配置里写 `enabled: true`，就只有它用。

## 粘贴 README 给的内容

几乎每个服务器的 README 都有一段让你粘贴到别的程序里的内容。原样粘到设置、ktui、`kt config mcp add`，或[较早的命令行界面](cli-multi-creature.md)里 `/settings` 的 MCP 标签页就行。KT 能读懂：

- 给 Claude、Cursor、Windsurf、VS Code 或 Zed 用的 JSON，只贴其中一部分、带注释都可以，还有 Codex 的 TOML
- 一条命令，比如 `npx -y @playwright/mcp@latest`，或者 `claude mcp add ...` 之类
- 只有一个地址，比如 `https://mcp.deepwiki.com/mcp`

README 留给你自己填的内容（比如 `<your key>`、`/path/to/files`），保存服务器之前 KT 会问你。然后 KT 启动它一次，告诉你它有多少个工具；启动不了的话，告诉你原因，以及它最后输出了什么。

在命令行里，同样的内容直接接在命令后面，前面可以加一个名字：

```bash
kt config mcp add files npx -y @modelcontextprotocol/server-filesystem /home/me/projects
kt config mcp add https://mcp.deepwiki.com/mcp
```

<a id="宣告服务器的两个位置"></a>

## 写在哪里

<a id="每个-agent-各自宣告"></a>

### 只给一只生物

写在它的 `config.yaml` 里：

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    connect_timeout: 20
    headers:
      Authorization: "Bearer ${DOCS_API_KEY}"
```

`uvx` 是 [uv](https://docs.astral.sh/uv/) 的一部分，第一次启动服务器时由它下载。

`headers` 用于 `sse` 和 `streamable_http` 两种传输方式；`env` 和 `cwd` 用于 `stdio`。`mcp_servers:` 也可以像其他程序那样，写成以名字为键的映射：

```yaml
mcp_servers:
  playwright: {command: npx, args: ["@playwright/mcp@latest"]}
```

只有这只生物会连这些服务器。写 `enabled: false` 可以不用其中某一个，[“设置”里的服务器](#服务器给谁用)也能这样关掉。

<a id="全局宣告"></a>

### 给所有生物

写在 `~/.kohakuterrarium/mcp_servers.yaml`：

```yaml
- name: git
  transport: stdio
  command: uvx
  args: ["mcp-server-git"]

- name: filesystem
  transport: stdio
  command: npx
  args: ["-y", "@modelcontextprotocol/server-filesystem", "/home/me/projects"]
```

也可以用命令交互式管理：

```bash
kt config mcp list
kt config mcp add              # paste what the README gives; Enter alone asks for each field
kt config mcp test git         # start it once and list its tools
kt config mcp edit git
kt config mcp delete git
```

全局服务器对每只生物都生效。生物自己配置里有同名服务器时，用自己的那个。在已连接的另一台机器上的生物，用的是那台机器的全局服务器：在设置 → **MCP 服务器**顶部选那台机器。对话的记录文件里不存全局服务器，自然也不存它们的密钥。

### 什么时候连接

生物一边启动，一边同时连接它所有的服务器：打开对话、或重启后回来时，都不用等它们连完。第一条消息会等到它们应答，最多 20 秒，或者等到还没连上的服务器的 `connect_timeout`；按**停止**就不等了。耗时更长的服务器，KT 会告诉模型它还在连接，一有应答，它的工具就加进来。用 `npx` 或 `uvx` 时，第一次启动要先下载服务器，可能要几分钟。

### 服务器在哪个文件夹工作

程序类服务器在生物的工作目录里启动，或者在它的 `cwd` 里。有些服务器会向客户端要目录，比如没指定目录就启动的文件系统服务器；KT 给它工作目录，工作目录变了也会再给。`args` 里写了目录的服务器，就只用那个目录。

程序能拿到 KT 的环境变量（比如网络代理），但拿不到 KT 自己的变量，也拿不到看起来像密钥的变量。它需要什么，写在 `env` 里：`GITHUB_TOKEN: ${GITHUB_TOKEN}`。

### 开着沙箱时

生物开了[沙箱](../reference/builtin-plugins.md#sandbox)时，沙箱规则对服务器同样生效：程序能不能启动；在 macOS 和 Linux 上，它能往哪里写；远程服务器则检查它的地址和每一次重定向。服务器自己读什么、连哪里，任何规则都管不着。

### 从环境变量取得密钥

条目的 `command`、`args`、`env`、`cwd`、`url`、`headers` 里可以用 `${VAR}` 和 `${VAR:default}`，Token 就不用写进文件：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次把条目变成连接时，才用 KT 进程的环境变量展开这些标记：生物启动时、`mcp_connect` 指向一个已登记的服务器时，以及点设置 → **MCP 服务器** → **测试**时。文件和 `GET /api/settings/mcp` 的返回里保留的是原始的 `${VAR}` 文本，从不出现实际的值。变量没设置又没有默认值时，这个服务器不会启动，报错 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`，而不是把字面的 `${SANDBOX_TOKEN}` 发出去；生物照样启动，只是少了这个服务器。`${VAR:}` 表示“没设置就留空”。模型自己写的内联 `mcp_connect` 定义原样使用，不展开。

<a id="传输方式"></a>

## 连接方式

- **stdio**：启动一个子进程（`command` + `args` + `env`）。适合本地服务器，延迟低，每只 Agent 有自己独立的进程。
- **streamable_http**：向 `url`（通常以 `/mcp` 结尾）建立新式的 streamable HTTP 连接。现在的远程服务器用的就是它，包括 FastMCP 的 `streamable_http_app()`。
- **sse**：向 `url`（通常以 `/sse` 结尾）建立旧式的 SSE 连接。`http` 是这种传输方式的旧名，仍然可用。

本地 MCP 服务器（git、filesystem）选 stdio，远程服务器选 `streamable_http`，服务器只提供旧式 SSE 时才选 `sse`。服务器拒绝两种 HTTP 方式中的一种时，KT 会试另一种，所以这两个选错了也照样连得上。

所有编辑器给的都是这三个选项：网页（设置 → **MCP 服务器**，添加表单和编辑对话框里都是“stdio（子进程）”“Streamable HTTP（推荐用于远程）”“SSE（旧版）”）、`kt config mcp add`，以及 rich CLI 和 ktui 的设置界面。已有的 `http` 条目显示为 SSE。HTTP API 接受 `stdio`、`streamable_http`、`sse` 和 `http`，其他值一律返回 `422`。

### 需要登录的服务器

有些远程服务器要在浏览器里登录，而不是用 Token。只填地址，选 `streamable_http`，不写 `Authorization` 头：服务器要求登录时，KT 会在运行 KT 的那台电脑上，用浏览器打开它的登录页。KT 把登录信息存在系统的钥匙串里，所以用 `pip` 安装时需要 `kohakuterrarium[keychain]`。`kt mcp logout <name>` 清掉它。

<a id="mcp-工具如何进到-llm"></a>

## 生物怎么使用这些工具

服务器连上之后，KohakuTerrarium 通过**元工具**（meta-tools）把它的工具交给生物：

- `mcp_list`：看已连接的服务器和工具、搜索工具，或查看某个工具的参数和服务器说明。
- `mcp_call`：按名字带参数调用某个 MCP 工具。
- `mcp_list_resources` / `mcp_read_resource`：查找和读取服务器的资源。
- `mcp_connect` / `mcp_disconnect`：运行中管理连接。

只要生物有 MCP 服务器（来自自己的配置或全局配置），就会自动得到 `mcp_list` 和 `mcp_call`；一旦某个已连接的服务器有资源，再加上两个资源工具。没有服务器的生物，这些一个都没有。要让生物自己管理连接，就在 `tools:` 里列出 `mcp_connect` 和 `mcp_disconnect`。

其他几个元工具也可以照样列在 `tools:` 里，比如为了设置 `doc_mode`。想去掉某一个，写进 `disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

默认情况下（`mcp_tool_listing: compact`），系统提示词里有一节长度有上限的“Available MCP Tools”：每个已连接服务器的名字、它说明的第一行、工具数量、约 400 个字符内放得下的工具名，以及一小段怎么发现工具的说明。描述和参数不进提示词，模型需要时自己查：

- `mcp_list()` 返回已连接服务器的有限概览。
- `mcp_list(server="git")` 列出这个服务器各工具的摘要。
- `mcp_list(query="query sql")` 在所有已连接服务器（带 `server=` 就只在一个里）的服务器名、工具名和完整描述里搜索。每个词都匹配的工具排在前面；一个也没有时，给出匹配词数最多的。`offset`（默认 0）/ `limit`（默认 50，最大 200）翻页，结果带总数和下一页提示。
- `mcp_list(server="git", tool="git_log")` 显示这个工具的参数和服务器说明。

运行中用 `mcp_connect` / `mcp_disconnect` 改变连接时，提示词里这一节跟着刷新。在生物上设 `mcp_tool_listing: full`，会把每个服务器、工具和参数都列进提示词；它和 `tool_doc_mode` 无关。

模型调用 `mcp_call`，带上 `server`、`tool`、`args`。用 bracket 格式写出来是这样：

```
[/mcp_call]
@@server=git
@@tool=git_status
@@args={"repo_path": "."}
[mcp_call/]
```

想用 `xml` 或 `native`，改 [`tool_format`](creatures.md) 就行。语义不变：`mcp_call` 仍然接收 `server`、`tool`、`args`，native 的函数 schema 现在直接体现这些字段。

不用把 MCP 工具一个个接进来；元工具的做法让控制器的工具列表一直很短。

结果里的图片会给模型看，也显示在聊天里。声音和其他文件会保存下来，并告诉模型存在哪里。超过 96 KB 的文本，给模型的部分会被截断，全文另外保存，让它接着读。服务器说它的工具变了，KT 会重新向它要。

在生物[改东西前先询问](asking-before-changes.md)的地方，服务器用 `readOnlyHint` 标记的工具不询问就运行。这一点 KT 相信服务器的说法；想每次都问你，就把 `mcp_call` 写进 `permgate` 的 `gated_tools`。

## 读取资源

有些服务器把可读的状态和文档做成 MCP **资源**，而不是工具，比如编辑器里当前选中的对象。生物用两个工具读它们：

- `mcp_list_resources(server="unity")` 列出资源 URI 和描述，和 `mcp_list` 一样用 `offset` / `limit` 翻页。标了 `(template)` 的条目，URI 里有 `{placeholders}`，读之前要先填上。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 以文本或图片返回内容；其他内容保存成文件。

两者每次调用都向服务器请求，和 `mcp_call` 用同一条连接，所以用工具选定某个编辑器实例后，之后的读取也作用在它上面。服务器不提供资源时，它们返回错误，但它的工具照常可用。

<a id="列出已连线服务器"></a>

## 看一只生物有哪些服务器

查某个 Agent：

```bash
kt mcp list --agent path/to/creature
```

打印名称、传输方式、命令、URL、参数和环境变量名。

<a id="程序化使用"></a>

## 在 Python 里使用

<!-- kt-docs: not run: loads an MCP server from the network -->
```python
from kohakuterrarium.mcp import MCPClientManager, MCPServerConfig

manager = MCPClientManager()
await manager.connect(MCPServerConfig(
    name="git",
    transport="stdio",
    command="uvx",
    args=["mcp-server-git"],
))

tools = manager.get_server_tools("git")
result = await manager.call_tool("git", "git_status", {"repo_path": "."})
await manager.disconnect("git")
```

Agent 运行时底层用的就是它。

`call_tool` 返回文本；结果里有图片时，返回由文本和图片部分组成的列表（`kohakuterrarium.llm.message`）；其他二进制数据会保存下来，文本里写明位置。服务器把结果标为错误时，抛 `kohakuterrarium.errors.MCPToolError`，带服务器给的文字。`call_tool_result` 参数相同，返回原始的 `mcp.types.CallToolResult`（结构化内容、图片、`isError` 标志），给想自己渲染的调用方用。服务器没连接，或者列表里没有这个工具时，两者都抛 `ValueError`。`list_resources(server)` 返回字典列表（`uri`、`name`、`description`、`mime_type`、`template`），`read_resource(server, uri)` 返回值和 `call_tool` 一样；服务器没连接或不提供资源时，两者抛 `ValueError`。`connect` 之后，`MCPServerInfo.instructions` 里是服务器在 `initialize` 结果中给的说明（没给就是空字符串），`list_servers()` 用 `instructions` 字段报告它。在生物里，“Available MCP Tools”提示词章节会把每个服务器的说明放在它的 `### Server: <name>` 标题下（上限 4000 字符，超出有截断标记）；没给说明的服务器不加任何内容。

## 常见问题

有服务器连不上时，生物照样启动，聊天里有一行写明哪个服务器、什么原因、怎么解决。

连接失败会抛出一个有类型的错误（`kohakuterrarium.errors.MCPConnectionError`、`MCPTimeoutError` 或 `MCPCommandNotFoundError`，都继承自 `MCPError`），消息里写明服务器名、URL（不含查询串和凭据）和原因。**测试**按钮、`mcp_connect` 和 Agent 日志显示的是同一段文字。HTTP 错误状态码或连接被拒绝时立即结束，不会等到 `connect_timeout`。请求头的值从不出现在消息和日志里。

| 消息 | 怎么办 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` 头缺失或不对。如果用了 `${VAR}`，确认 KT 进程里设置了这个变量。需要登录的服务器见[上面](#需要登录的服务器)。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 端点路径不对。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 服务器应答时出错了，看它的日志。 |
| `cannot connect to <url>: <reason>` | 那个主机和端口上没有东西在监听，或者 DNS 解析失败。 |
| `TLS handshake with <url> failed: <reason>` | 证书或 TLS 有问题。 |
| `timed out after Ns; last HTTP response was ...` | 服务器有应答，但 MCP 握手一直没完成。 |
| `command not found: <command>` | stdio 服务器的 `command` 不在 `PATH` 里。 |
| `the server process exited before the handshake finished` | stdio 服务器一启动就崩了。它最后输出的内容列在下面。 |
| `timed out after Ns ...; it wrote so far: ...` | 程序还没应答。第一次启动可能还在下载：再测一次，或者把 `connect_timeout` 设长一些。 |

- **服务器连不上（stdio）。** 运行 `kt config mcp list` 看解析出来的命令。先在终端里试一下（`uvx mcp-server-git`），看服务器能不能打印出握手信息。
- **找不到工具。** 报找不到之前，KT 会重新读一次列表，并给出名字相近的工具。`mcp_list(query=...)` 可以搜索。
- **环境变量没有替换。** MCP 配置支持 `${VAR}` 和 `${VAR:default}`，和生物配置一样。变量要设在运行 KT 的进程环境里（用网页时是 `kt serve` / `kt app` 进程），只设在你的终端里不够。
- **服务器中途崩溃。** 正在进行的那次调用会失败，不会重试；下一次调用会重新启动服务器。原因查服务器自己的日志。

## 延伸阅读

- [配置文件](configuration.md)：`mcp_servers:` 字段。
- [命令行参考](../reference/cli.md)：`kt config mcp`、`kt mcp list`。
- [概念：工具](../concepts/modules/tool.md)：为什么 MCP 工具不做特殊处理。

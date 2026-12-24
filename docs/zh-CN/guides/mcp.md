---
title: MCP
summary: 连接 Model Context Protocol 服务器（stdio / SSE / streamable HTTP），并把它们的工具暴露给你的生物。
tags:
 - guides
 - mcp
 - integration
---

# MCP

若要向外部客户端提供 KT 自身的工具和本地任务委派，请参阅 [MCP 服务器指南](mcp-server.md)。

给想把 MCP（Model Context Protocol）服务器接到生物上的读者。

MCP 是一种 client-server 协定，可通过 stdio 或 HTTP 暴露工具（以及其他原语）。KohakuTerrarium 是 client：你在设置里注册服务器后，框架会启动子程序或开启 HTTP 连线，接著把该服务器的工具，通过一组精简的 meta-tool 暴露给 agent 调用。

概念先读：[tool 概念](../concepts/modules/tool.md)。MCP 工具本质上「就只是工具」，只是以动态方式暴露。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 为每只生物加入服务器 | 设置 → **MCP 服务器** | `ctrl+k` → **MCP 服务器** | `kt config mcp add` |
| 看它能不能用 | 设置 → **MCP 服务器** → **测试** | `ctrl+k` → **MCP 服务器** → 该服务器 → **测试** | `kt config mcp test <name>` |
| 修改或移除 | 设置 → **MCP 服务器** → 该服务器 | `ctrl+k` → **MCP 服务器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 只给一只生物 | **Studio** → 该生物 | | 生物设置的 `mcp_servers:` |
| 看一只生物有哪些服务器 | | | `kt mcp list --agent <path>` |

正在运行的生物会跟上设置里的服务器：从下一条消息起，新增和修改过的可以用，移除的不再有。
写在生物自己配置里的，则在它的会话打开时读取。

## 粘贴 README 给的内容

几乎每个服务器的 README 都有一段给其他程序粘贴的内容。照原样粘贴到设置、ktui、`kt config mcp add`，
或 `kt-cli` 里 `/settings` 的 MCP 标签页即可。KT 看得懂：

- 给 Claude、Cursor、Windsurf、VS Code 或 Zed 的 JSON，只有一部分或带注释也可以，以及 Codex 的 TOML
- 一行命令，例如 `npx -y @playwright/mcp@latest`，或 `claude mcp add ...` 这类命令
- 只有一个地址，例如 `https://mcp.deepwiki.com/mcp`

README 留给你填的地方，例如 `<your key>` 或 `/path/to/files`，会在保存前问你。接着 KT 把它启动一次，
显示它有几个工具，或它为什么启动不了、最后写了什么。

在命令行里，把同样的内容接在命令后面；前面可以加一个名称：

```bash
kt config mcp add files npx -y @modelcontextprotocol/server-filesystem /home/me/projects
kt config mcp add https://mcp.deepwiki.com/mcp
```

## 宣告服务器的两个位置

### 每个 agent 各自宣告

在 `config.yaml` 里：

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    connect_timeout: 20
    headers:
      Authorization: "Bearer ${DOCS_API_KEY}"
```

`headers` 用于 `sse` 和 `streamable_http` 传输；`env` 和 `cwd` 用于 `stdio`。
`mcp_servers:` 也可以写成以名称为键的映射，和其他程序一样：

```yaml
mcp_servers:
  playwright: {command: npx, args: ["@playwright/mcp@latest"]}
```

只有这只生物会连上这些服务器。

### 全局宣告

在 `~/.kohakuterrarium/mcp_servers.yaml`：

```yaml
- name: sqlite
  transport: stdio
  command: mcp-server-sqlite
  args: ["/var/db/my.db"]

- name: filesystem
  transport: stdio
  command: npx
  args: ["-y", "@modelcontextprotocol/server-filesystem", "/home/me/projects"]
```

可用交互式指令管理：

```bash
kt config mcp list
kt config mcp add              # 粘贴 README 给的内容；直接按 Enter 则逐项询问
kt config mcp test sqlite      # 启动一次并列出它的工具
kt config mcp edit sqlite
kt config mcp delete sqlite
```

每只生物都会得到全局服务器。生物自己的配置里有同名服务器时，以它自己的为准。
在另一台已连接电脑上的生物用的是那台电脑的全局服务器：在设置 → **MCP 服务器**上方选那台电脑。
会话的文件不存全局服务器，所以也没有它们的密钥。

### 什么时候连接

生物会同时连接它所有的服务器，与启动并行：打开会话，或重新启动后恢复会话，都不必等它们。
第一条消息会等到它们都有回应，最多 20 秒，或等到还没连上的服务器的 `connect_timeout`；按**停止**即可不再等。
更慢的服务器会以“仍在连接”告诉模型，一有回应，它的工具就会加入。用 `npx` 或 `uvx` 时，第一次启动会先下载服务器，可能要几分钟。

### 服务器在哪个文件夹工作

程序在生物的工作文件夹里启动，或在它的 `cwd`。会向客户端询问文件夹的服务器，例如没有指定文件夹就启动的文件系统服务器，
也会得到这个工作文件夹，换了文件夹之后也一样。`args` 里已经有文件夹的，就只用那个。
程序会得到 KT 的环境变量，例如代理设置，但不含 KT 自己的变量，也不含看起来像密钥的；它需要的请写在 `env`：`GITHUB_TOKEN: ${GITHUB_TOKEN}`。

### 从环境变量取得密钥

条目的 `command`、`args`、`env`、`cwd`、`url` 和 `headers` 可以使用 `${VAR}` 与
`${VAR:default}`，这样令牌不必写在文件里：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次把条目变成连线时（生物启动、`mcp_connect` 指定已注册的服务器、设置 → **MCP 服务器** →
**测试**），都会用 KT 进程的环境变量展开这些标记。文件和 `GET /api/settings/mcp`
的响应保留原始的 `${VAR}` 文字，不会包含变量的值。没有设置且没有默认值的变量会让该服务器停下，
并给出 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`，
而不是把字面的 `${SANDBOX_TOKEN}` 发出去；生物仍然会在没有该服务器的情况下启动。
`${VAR:}` 表示“未设置时为空”。模型在 `mcp_connect` 里写的内联定义按原样使用，不会展开。

## 传输方式

- **stdio**：启动一个子程序（`command` + `args` + `env`）。最适合本地服务器，延迟低，每个 agent 都有独立的程序生命周期。
- **streamable_http**：对 `url`（通常以 `/mcp` 结尾）开一个现代 streamable HTTP 连线。当前的远程服务器都使用这种方式，包括 FastMCP 的 `streamable_http_app()`。
- **sse**：对 `url`（通常以 `/sse` 结尾）开一个传统 SSE 连线。`http` 是这个 transport 的旧名称，仍然可用。

所有编辑器提供同样的三个选项：网页界面（设置 → **MCP 服务器**，添加与编辑都是：
“stdio（子进程）”“Streamable HTTP（推荐用于远程）”“SSE（旧版）”）、`kt config mcp add`，
以及 rich CLI 和 ktui 的设置界面。已有的 `http` 条目会显示为 SSE。HTTP API 接受 `stdio`、
`streamable_http`、`sse` 和 `http`，其他值返回 `422`。

本地 MCP 服务器（sqlite、filesystem、git）通常选 stdio；大多数现代托管服务器优先选 `streamable_http`；只有服务器只提供旧式 SSE 端点时再选 `sse`。
服务器拒绝两种 HTTP 方式中的一种时，KT 会改试另一种，所以选错也连得上。

### 需要登录的服务器

有些远程服务器要求在浏览器登录，而不是用令牌。只要填网址，选 `streamable_http`，不写 `Authorization` header：服务器要求登录时，
KT 会在运行 KT 的那台电脑上，用浏览器打开它的登录页。登录信息存在系统的钥匙串，所以用 `pip` 安装时需要 `kohakuterrarium[keychain]`。
`kt mcp logout <name>` 会清除它。

## MCP 工具如何进到 LLM

当服务器连上后，KohakuTerrarium 会通过 **meta-tool** 暴露它的工具：

- `mcp_list`：发现已连线服务器与工具、搜索工具、查看单个工具的参数与 server instructions。
- `mcp_call`：指定工具名称与参数，调用某个 MCP 工具。
- `mcp_list_resources` / `mcp_read_resource`：查找并读取服务器的资源。
- `mcp_connect` / `mcp_disconnect`：执行时管理连线。

只要生物有 MCP 服务器（来自自己的配置或全局宣告），就会自动得到 `mcp_list` 和
`mcp_call`；已连线的服务器有资源时，也会得到两个资源工具。没有服务器的生物一个都不会有。
需要自己管理连线的生物，请在 `tools:` 中列出 `mcp_connect` 与 `mcp_disconnect`。

其他几个仍可列在 `tools:` 中，例如用来设定 `doc_mode`。不想要其中某一个，就写进
`disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

默认（`mcp_tool_listing: compact`）会在 system prompt 中放入有界的「Available MCP Tools」区段：每台已连线服务器的名称、instructions 的第一行、工具数量与约 400 个字符以内的工具名称，以及简短的发现指引。工具的描述与参数不会塞进 prompt，模型按需用 `mcp_list` 探索：

- `mcp_list()` 返回有界的已连线服务器概览。
- `mcp_list(server="sqlite")` 列出该服务器的工具摘要。
- `mcp_list(query="query sql")` 按服务器名称、工具名称与完整描述跨服务器（或用 `server=` 限定单台）搜索。含有所有词的工具排在前面；一个都没有时，给出含有最多词的工具。`offset`（默认 0）/ `limit`（默认 50，上限 200）分页，并返回总数与下一页提示。
- `mcp_list(server="sqlite", tool="query")` 查看目标工具的参数与服务器 instructions。

执行时的 `mcp_connect` / `mcp_disconnect` 会同步刷新这个 prompt 区段。把生物的 `mcp_tool_listing` 设为 `full` 会在 prompt 里列出每台 server、工具与参数，它与 `tool_doc_mode` 相互独立。

接著用 `server`、`tool`、`args` 调用 `mcp_call`。在 bracket 格式下会长这样：

```
[/mcp_call]
@@server=sqlite
@@tool=query
@@args={"sql": "SELECT 1"}
[mcp_call/]
```

如果你比较喜欢 `xml` 或 `native`，可以通过 [生物指南](creatures.md) 切换。整体语意不变：`mcp_call` 仍然使用 `server`、`tool`、`args`，而 native function schema 现在也会直接暴露这些字段。

你不需要逐一把每个 MCP 工具接进设置；meta-tool 方式的好处，就是 controller 的工具清单可以保持精简。

结果里的图片会给模型看，也显示在聊天里。声音和其他文件会存起来，并告诉模型放在哪里。超过 64 KB 的文字只给模型前面的部分，
全文会存起来让它继续读。服务器说它的工具变了，KT 就重新读取。

## 读取资源

有些服务器把可读的状态和文档做成 MCP **资源**，而不是工具，例如编辑器当前选中的对象。
生物用两个工具读取它们：

- `mcp_list_resources(server="unity")` 列出资源的 URI 与描述，和 `mcp_list` 一样用
  `offset` / `limit` 分页。标有 `(template)` 的条目，URI 里带有 `{占位符}`，读取前要先填好。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 返回文字或图片，
  其他内容会存成文件。

两者每次调用都会向服务器查询，并与 `mcp_call` 共用同一个会话，所以先用工具选定编辑器实例，
之后的读取也会对应到它。服务器没有提供资源时会返回错误，它的工具仍可正常使用。

## 列出已连线服务器

针对特定 agent：

```bash
kt mcp list --agent path/to/creature
```

会打印名称、传输方式、命令、URL、参数、环境变量键名。

## 程序化使用

```python
from kohakuterrarium.mcp import MCPClientManager, MCPServerConfig

manager = MCPClientManager()
await manager.connect(MCPServerConfig(
    name="sqlite",
    transport="stdio",
    command="mcp-server-sqlite",
    args=["/tmp/db.sqlite"],
))

tools = manager.get_server_tools("sqlite")
result = await manager.call_tool("sqlite", "query", {"sql": "SELECT 1"})
await manager.disconnect("sqlite")
```

Agent 执行时底层就是用这套机制。

`call_tool` 返回文字；结果有图片时，返回文字与图片的列表（`kohakuterrarium.llm.message`）。其他二进制数据会存成文件，
文字里写明位置。服务器把结果标为错误时，会抛出 `kohakuterrarium.errors.MCPToolError`，内容是服务器的文字。
`call_tool_result` 接受相同参数，返回原始的 `mcp.types.CallToolResult`
（结构化内容、图片、`isError` 标记），给需要自行呈现结果的调用方使用。
服务器未连线或没有列出该工具时，两者都会抛出 `ValueError`。`list_resources(server)`
返回字典列表（`uri`、`name`、`description`、`mime_type`、`template`），
`read_resource(server, uri)` 返回的与 `call_tool` 相同；服务器未连线或没有提供资源时抛出 `ValueError`。
`connect` 之后，
`MCPServerInfo.instructions` 保存服务器在 `initialize` 结果中送出的说明
（没有送出时为空字符串）。`list_servers()` 以 `instructions` 字段返回它。在生物中，
“Available MCP Tools” 提示词段落会在每个 `### Server: <name>` 标题下显示该服务器的说明
（上限 4000 个字符，超出部分以截断标记表示）；没有送出说明的服务器不增加任何内容。

## 疑难排解

连不上某个服务器时，生物还是会启动；聊天里有一行说明是哪个服务器、为什么，以及怎么处理。

连线失败时会抛出一个带类型的错误（`kohakuterrarium.errors.MCPConnectionError`、
`MCPTimeoutError` 或 `MCPCommandNotFoundError`，都属于 `MCPError`），消息里写明服务器名称、
URL（不含查询字符串和凭据）以及原因。**测试**按钮、`mcp_connect`
和 agent 日志显示的是同一段文字。收到 HTTP 错误状态码或连线被拒时会立即结束，不会等到
`connect_timeout`。header 的值不会出现在消息或日志里。

| 消息 | 处理方式 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` header 缺失或错误。如果用了 `${VAR}`，确认 KT 进程里设置了该变量。服务器要求登录时，见[上面](#需要登录的服务器)。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 端点路径错误。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 服务器处理请求时出错。 |
| `cannot connect to <url>: <reason>` | 该主机和端口没有服务在监听，或 DNS 解析失败。 |
| `TLS handshake with <url> failed: <reason>` | 证书或 TLS 问题。 |
| `timed out after Ns; last HTTP response was ...` | 服务器有响应，但没有完成 MCP 握手。 |
| `command not found: <command>` | stdio 服务器的 `command` 不在 `PATH` 里。 |
| `the server process exited before the handshake finished` | stdio 服务器启动时崩溃。它最后写的内容就在下面。 |
| `timed out after Ns ...; it wrote so far: ...` | 程序还没有响应。第一次启动时可能还在下载：再测试一次，或给它更长的 `connect_timeout`。 |

- **服务器连不上（stdio）**。 先用 `kt config mcp list` 看解析后的命令。再把它直接拿去 shell 试跑（例如 `mcp-server-sqlite /path/to/db`），确认服务器有正常打印 handshake。
- **找不到工具**。这样说之前，KT 会再读一次清单，并列出名称相近的工具。`mcp_list(query=...)` 可以搜索。
- **环境变量没有替换**。 MCP 设置支持 `${VAR}` 与 `${VAR:default}`，和生物设置一样。变量必须设置在运行 KT 的进程环境里（网页界面对应 `kt serve` / `kt app` 进程），而不只是你的 shell。
- **服务器在会话中途崩溃**。 运行中的那次调用会失败，不会重复执行；下一次调用会重新启动服务器。也请查看服务器自己的日志。

## 延伸阅读

- [配置指南](configuration.md)：`mcp_servers:` 字段。
- [参考 / CLI](../reference/cli.md)：`kt config mcp`、`kt mcp list`。
- [概念 / tool](../concepts/modules/tool.md)：为什么 MCP 工具不被特别对待。

---
title: MCP
summary: 把 MCP 服务器（stdio、SSE、streamable HTTP）接到你的生物，让它们使用服务器的工具。
tags:
 - guides
 - mcp
 - integration
---

# MCP

想反过来让别的程序使用 KT 的工具，或把工作交给 KT，请看 [KT 作为 MCP 服务器](mcp-server.md)。

这一页说明怎么把 MCP（Model Context Protocol）服务器接到生物上。

MCP 是一种让程序提供工具给 AI 使用的通用协定。你把服务器写进设置，KT 就会启动它或连过去，生物再用几个固定的工具找到并使用它提供的东西。

先了解[工具](../concepts/modules/tool.md)会更好懂：MCP 的工具也是工具，只是来自 KT 之外。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 为每只生物加入服务器 | 设置 → **MCP 服务器** | `ctrl+k` → **MCP 服务器** | `kt config mcp add` |
| 修改或移除 | 设置 → **MCP 服务器** → 该服务器 | `ctrl+k` → **MCP 服务器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 把 Claude Code 或 Codex 的拿来用 | 设置 → **MCP 服务器** → **拿来用** | `ctrl+k` → **MCP 服务器** | `kt config mcp found [name]` |
| 只给一只生物 | **Studio** → 该生物 | | 生物设置的 `mcp_servers:` |
| 看一只生物有哪些服务器 | | | `kt mcp list --agent <path>` |

生物在启动时连接。改了设置之后，正在运行的生物还是用原来的服务器，要结束并重新打开它的会话才会换。

<a id="宣告服务器的两个位置"></a>

## 写在哪里

<a id="每个-agent-各自宣告"></a>

### 只给一只生物

写在它的 `config.yaml` 里：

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

`headers` 用于 `sse` 和 `streamable_http`；`env` 用于 `stdio`。

只有这只生物会连上这些服务器。

<a id="全局宣告"></a>

### 给所有生物

写在 `~/.kohakuterrarium/mcp_servers.yaml`：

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

也可以用命令来改：

```bash
kt config mcp list
kt config mcp add              # 会一项一项问：transport（stdio、streamable_http、sse）、command、args、env、url、headers
kt config mcp edit sqlite
kt config mcp delete sqlite
```

每只生物都会得到这些服务器。生物自己的设置里有同名的服务器时，用它自己的。

项目写了 `folder`，就只为在那个文件夹或它下面工作的生物启动。`cwd` 是 `stdio` 服务器启动时所在的文件夹，没写就是 `folder`。从项目[拿来用](coming-from-claude-code-or-codex.md)的服务器都有 `folder`。

### 什么时候连接

生物一边启动，一边同时连接它所有的服务器，所以打开会话不用等它们。第一条消息会等到所有服务器都有回应，最多 20 秒，或等到 `connect_timeout`；按**停止**就不再等。更慢的服务器，KT 会告诉模型“仍在连接”，连上之后它的工具就会加入。

`command`、`args`、`env`、`url` 和 `headers` 可以写 `${VAR}` 或 `${VAR:default}`，令牌就不用写在文件里：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次连接时才换成环境变量的值：生物启动、用 `mcp_connect` 连到写好的服务器，或在设置 → **MCP 服务器**按**测试连接**。用的是 KT 自己的环境变量。文件和 `GET /api/settings/mcp` 里一直是 `${VAR}`，不会出现真正的值。变量没有设置、也没有默认值时，不会连接，并告诉你 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`；生物还是会启动，只是少了那个服务器。`${VAR:}` 表示没有设置时留空。模型自己在 `mcp_connect` 里写的内容不会代换。

<a id="传输方式"></a>

## 连接方式

- **stdio**：在这台电脑上启动一个程序（`command`、`args`、`env`）。适合本机的服务器，速度快，每只生物各有一个。
- **streamable_http**：连到一个 `url`（通常以 `/mcp` 结尾）。现在的远程服务器都用这种，包括 FastMCP 的 `streamable_http_app()`。
- **sse**：较旧的方式，连到一个 `url`（通常以 `/sse` 结尾）。设置里写 `http` 也是指这一种。

网页（设置 → **MCP 服务器**）、`kt config mcp add`、命令行界面和 ktui 都有这三种可以选。以前写成 `http` 的会显示为 SSE。HTTP API 接受 `stdio`、`streamable_http`、`sse` 和 `http`，其他的返回 `422`。

在这台电脑上运行的（sqlite、filesystem、git）选 stdio；远程的先试 `streamable_http`；服务器只有旧的 SSE 地址时才选 `sse`。

### 需要登录的服务器

有些远程服务器要你在浏览器登录，不用令牌。这时只填网址，选 `streamable_http`，不写 `Authorization`。服务器要求登录时，KT 会在运行它的那台电脑上打开登录页。登录信息存在系统的钥匙圈，用 `pip` 安装时需要 `kohakuterrarium[keychain]`。要清除，用 `kt mcp logout <name>`。

<a id="mcp-工具如何进到-llm"></a>

## 生物怎么使用这些工具

MCP 的工具不会一个一个加进生物的工具列表。生物用这几个固定的工具：

- `mcp_list`：看有哪些服务器和工具、搜索、查一个工具的参数。
- `mcp_call`：调用一个 MCP 工具。
- `mcp_list_resources`、`mcp_read_resource`：找资源和读资源。
- `mcp_connect`、`mcp_disconnect`：在运行中连接和中断。

只要生物有 MCP 服务器，就会自动得到 `mcp_list` 和 `mcp_call`；服务器有资源时，再加上两个资源工具。没有服务器的生物不会有这些。要让生物自己管理连接，在 `tools:` 里加上 `mcp_connect` 和 `mcp_disconnect`。

其他几个也可以写在 `tools:` 里，例如要设置 `doc_mode` 时。不想要哪一个，就写进 `disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

系统提示词里只写服务器的名称、它自我介绍的第一行，和怎么找工具（`mcp_tool_listing: compact`，默认）。模型需要时再用 `mcp_list` 查：

- `mcp_list()`：有哪些服务器。
- `mcp_list(server="sqlite")`：这个服务器有哪些工具。
- `mcp_list(query="query sql")`：在所有服务器里搜索工具的名称和说明，加上 `server=` 就只找一个。每个词都要出现，不分大小写，名称完全相同的排前面。用 `offset`（默认 0）和 `limit`（默认 10，最多 50）翻页。
- `mcp_list(server="sqlite", tool="query")`：这个工具的参数，和服务器的说明。

在运行中连接或中断后，提示词也会跟着更新。想把每个工具和参数都写进提示词，把生物的 `mcp_tool_listing` 设为 `full`。它和 `tool_doc_mode` 无关。

然后用 `server`、`tool`、`args` 调用 `mcp_call`。在 bracket 格式里是这样：

```
[/mcp_call]
@@server=sqlite
@@tool=query
@@args={"sql": "SELECT 1"}
[mcp_call/]
```

[`tool_format`](creatures.md) 设为 `xml` 或 `native` 时写法不同，参数一样。

这样不管接了多少服务器，生物的工具列表都一样短。

## 读取资源

有些服务器把可以读的状态和文档做成**资源**，而不是工具，例如编辑器里目前选取的对象。生物用两个工具读取：

- `mcp_list_resources(server="unity")` 列出资源的 URI 和说明，和 `mcp_list` 一样翻页。标着 `(template)` 的，URI 里有 `{…}` 要先填好才能读。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 读出文字内容。不是文字的只显示类型和大小。

它们和 `mcp_call` 用同一条连接，所以先用工具选好编辑器，之后读到的就是那一个的内容。服务器没有资源时会返回错误，工具还是能用。

<a id="列出已连线服务器"></a>

## 看一只生物有哪些服务器

针对特定 Agent：

```bash
kt mcp list --agent path/to/creature
```

会列出名称、连接方式、命令、URL、参数和环境变量的名称。

<a id="程序化使用"></a>

## 在 Python 里使用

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

生物用的也是这个类。

`call_tool` 返回文字：各段用换行接起来，不是文字的写成 `[binary data: N bytes]`，服务器说出错时前面加上 `[MCP Error] `。要自己处理图片或结构化的内容，用 `call_tool_result`，它返回原来的 `mcp.types.CallToolResult`。没有连接，或服务器没有那个工具时，两者都会抛出 `ValueError`。`list_resources(server)` 返回字典的列表（`uri`、`name`、`description`、`mime_type`、`template`），`read_resource(server, uri)` 返回文字。连接之后，服务器的自我介绍在 `MCPServerInfo.instructions`，`list_servers()` 里也有；没有时是空字符串。

## 疑难排解

连不上某个服务器时，生物还是会启动；聊天里有一行说明是哪个服务器、为什么，以及怎么处理。

用 Python 时，连接失败会抛出 `kohakuterrarium.errors` 里的 `MCPConnectionError`、`MCPTimeoutError` 或 `MCPCommandNotFoundError`（都属于 `MCPError`），消息写明服务器名称、URL（不含查询字符串和凭据）和原因。**测试连接**、`mcp_connect` 和日志里是同样的文字。服务器回了错误或拒绝连接时马上结束，不会等到 `connect_timeout`。`headers` 的值不会出现在消息或日志里。

| 消息 | 处理方式 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` 没有写或不对。用了 `${VAR}` 时，确认运行 KT 的环境里有这个变量。服务器要求登录时，见[上面](#需要登录的服务器)。 |
| `HTTP 400 Bad Request from <url>; the server may speak streamable HTTP: try the streamable_http transport` | 设置写的是 `sse` 或 `http`，但服务器只支持 streamable HTTP。改成 `streamable_http`。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 网址的路径不对。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 服务器自己出错了，看它的日志。 |
| `cannot connect to <url>: <reason>` | 那个地址和端口没有东西在运行，或找不到那个网域。 |
| `TLS handshake with <url> failed: <reason>` | 凭据或 TLS 有问题。 |
| `timed out after Ns; last HTTP response was ...` | 服务器有回应，但没有完成 MCP 的连接进程。 |
| `command not found: <command>` | 找不到 `command` 写的程序。确认它装好了，而且在 `PATH` 里。 |
| `the server process exited before the handshake finished` | 服务器一启动就结束了。在终端里运行同一行命令，看它说什么。 |

- **连不上（stdio）。** 用 `kt config mcp list` 看命令，再直接在终端运行一次（例如 `mcp-server-sqlite /path/to/db`），看它能不能启动。
- **连不上（http、sse）。** 确认网址是 SSE 的地址，例如 `/sse`，不是 `/ws`。
- **连不上（streamable_http）。** 确认网址是 streamable HTTP 的地址，不是旧的 SSE 地址。
- **找不到工具。** 工具列表是连接时读的。服务器后来才加的工具，要重新连接才看得到（`mcp_disconnect`，再 `mcp_connect`）。
- **环境变量没有换成值。** 变量要设置在运行 KT 的环境里（用网页时是 `kt serve` 或 `kt app`），只设在你的终端里没有用。
- **服务器中途崩溃。** 正在运行的那次调用会失败，不会自动重做；下一次调用会重新启动服务器。原因看服务器自己的日志。

## 延伸阅读

- [配置文件](configuration.md)：`mcp_servers:`。
- [命令行参考](../reference/cli.md)：`kt config mcp`、`kt mcp list`。
- [概念：工具](../concepts/modules/tool.md)：MCP 工具和其他工具有什么关系。

---
title: MCP
summary: 連接 Model Context Protocol 伺服器（stdio / SSE / streamable HTTP），並把它們的工具暴露給你的生物。
tags:
  - guides
  - mcp
  - integration
---

# MCP

若要向外部用戶端提供 KT 自身的工具與本機任務委派，請參閱 [MCP 伺服器指南](mcp-server.md)。

給想把 MCP（Model Context Protocol）伺服器接到生物上的讀者。

MCP 是一種 client-server 協定，可透過 stdio 或 HTTP 暴露工具（以及其他原語）。KohakuTerrarium 是 client：你在設定裡註冊伺服器後，框架會啟動子程序或開啟 HTTP 連線，接著把該伺服器的工具，透過一組精簡的 meta-tool 暴露給 agent 呼叫。

概念先讀：[tool](../concepts/modules/tool.md)，MCP 工具本質上「就只是工具」，只是以動態方式暴露。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 為每隻生物加入伺服器 | 設定 → **MCP 伺服器** | `ctrl+k` → **MCP 伺服器** | `kt config mcp add` |
| 修改或移除 | 設定 → **MCP 伺服器** → 該伺服器 | `ctrl+k` → **MCP 伺服器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 只給一隻生物 | **Studio** → 該生物 | | 生物設定的 `mcp_servers:` |
| 看一隻生物有哪些伺服器 | | | `kt mcp list --agent <path>` |

生物在啟動時連線到它的伺服器：正在執行的生物保持啟動時的伺服器，直到它的工作階段結束並重新開啟。

## 宣告伺服器的兩個位置

### 每個 agent 各自宣告

在 `config.yaml` 裡：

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

`headers` 用於 `sse` 和 `streamable_http` 傳輸；`env` 用於 `stdio`。

只有這隻生物會連上這些伺服器。

### 全域宣告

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

可用互動式指令管理：

```bash
kt config mcp list
kt config mcp add              # 互動式：transport（stdio、streamable_http、sse）、command、args、env、url、headers
kt config mcp edit sqlite
kt config mcp delete sqlite
```

每隻生物都會得到全域伺服器。生物自己的設定裡有同名伺服器時，以它自己的為準。

### 什麼時候連線

生物會同時連接它所有的伺服器，與啟動並行：開啟工作階段，或重新啟動後恢復工作階段，都不必等它們。
第一則訊息會等到它們都有回應，最多 20 秒，或等到還沒連上的伺服器的 `connect_timeout`；按**停止**即可不再等。
更慢的伺服器會以「仍在連線」告訴模型，一有回應，它的工具就會加入。

註冊表條目的 `command`、`args`、`env`、`url` 和 `headers` 可以使用 `${VAR}` 與
`${VAR:default}`，這樣權杖不必寫在檔案裡：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次把條目變成連線時（生物啟動、`mcp_connect` 指定已註冊的伺服器、設定 → **MCP 伺服器** →
**測試連線**），都會用 KT 程序的環境變數展開這些標記。檔案和 `GET /api/settings/mcp`
的回應保留原始的 `${VAR}` 文字，不會包含變數的值。沒有設定且沒有預設值的變數會讓該伺服器停下，
並給出 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`，
而不是把字面的 `${SANDBOX_TOKEN}` 送出去；生物仍然會在沒有該伺服器的情況下啟動。
`${VAR:}` 表示「未設定時為空」。模型在 `mcp_connect` 裡寫的內嵌定義按原樣使用，不會展開。

## 傳輸方式

- **stdio**：啟動一個子程序（`command` + `args` + `env`）。最適合本機伺服器，延遲低，每個 agent 都有獨立的程序生命週期。
- **streamable_http**：對 `url`（通常以 `/mcp` 結尾）開一個現代 streamable HTTP 連線。目前的遠端伺服器都使用這種方式，包括 FastMCP 的 `streamable_http_app()`。
- **sse**：對 `url`（通常以 `/sse` 結尾）開一個傳統 SSE 連線。`http` 是這個 transport 的舊名稱，仍然可用。

所有編輯器提供同樣的三個選項：網頁介面（設定 → **MCP 伺服器**，新增與編輯都是：
「stdio（子程序）」「Streamable HTTP（建議用於遠端）」「SSE（舊版）」）、`kt config mcp add`，
以及 rich CLI 和 ktui 的設定畫面。既有的 `http` 條目會顯示為 SSE。HTTP API 接受 `stdio`、
`streamable_http`、`sse` 和 `http`，其他值回傳 `422`。

本機 MCP 伺服器（sqlite、filesystem、git）通常選 stdio；大多數現代託管伺服器優先選 `streamable_http`；只有伺服器只提供舊式 SSE 端點時再選 `sse`。

### 需要登入的伺服器

有些遠端伺服器要求在瀏覽器登入，而不是用權杖。只要填網址，選 `streamable_http`，不寫 `Authorization` header：伺服器要求登入時，
KT 會在執行 KT 的那台電腦上，用瀏覽器打開它的登入頁。登入資訊存在系統的鑰匙圈，所以用 `pip` 安裝時需要 `kohakuterrarium[keychain]`。
`kt mcp logout <name>` 會清除它。

## MCP 工具如何進到 LLM

當伺服器連上後，KohakuTerrarium 會透過 **meta-tool** 暴露它的工具：

- `mcp_list`：探索已連線伺服器與工具、搜尋工具、檢視單一工具的參數與 server instructions。
- `mcp_call`：指定工具名稱與參數，呼叫某個 MCP 工具。
- `mcp_list_resources` / `mcp_read_resource`：尋找並讀取伺服器的資源。
- `mcp_connect` / `mcp_disconnect`：執行時管理連線。

只要生物有 MCP 伺服器（來自自己的設定或全域宣告），就會自動得到 `mcp_list` 和
`mcp_call`；已連線的伺服器有資源時，也會得到兩個資源工具。沒有伺服器的生物一個都不會有。
需要自己管理連線的生物，請在 `tools:` 中列出 `mcp_connect` 與 `mcp_disconnect`。

其他幾個仍可列在 `tools:` 中，例如用來設定 `doc_mode`。不想要其中某一個，就寫進
`disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

預設（`mcp_tool_listing: compact`）會在 system prompt 放入有界的「Available MCP Tools」區段：每台已連線伺服器的名稱、instructions 的第一個非空行摘要，以及簡短的探索指引。工具清單與參數細節不會塞進 prompt，模型按需用 `mcp_list` 探索：

- `mcp_list()` 回傳有界的已連線伺服器概覽。
- `mcp_list(server="sqlite")` 列出該伺服器的工具摘要。
- `mcp_list(query="query sql")` 依伺服器名稱、工具名稱與完整描述跨伺服器（或用 `server=` 限定單台）搜尋。詞條做 Unicode casefold，所有詞都需匹配，工具名稱精確匹配優先；`offset`（預設 0）/ `limit`（預設 10，上限 50）分頁，並回傳總數與下一頁提示。
- `mcp_list(server="sqlite", tool="query")` 檢視目標工具的參數與伺服器 instructions。

執行時的 `mcp_connect` / `mcp_disconnect` 會同步重新整理這個 prompt 區段。把生物的 `mcp_tool_listing` 設為 `full` 會在 prompt 裡列出每台 server、工具與參數，它與 `tool_doc_mode` 相互獨立。

接著用 `server`、`tool`、`args` 呼叫 `mcp_call`。在 bracket 格式下會長這樣：

```
[/mcp_call]
@@server=sqlite
@@tool=query
@@args={"sql": "SELECT 1"}
[mcp_call/]
```

如果你比較喜歡 `xml` 或 `native`，可以透過 [`tool_format`](creatures.md) 切換。整體語意不變：`mcp_call` 仍然使用 `server`、`tool`、`args`，而 native function schema 現在也會直接暴露這些欄位。

你不需要逐一把每個 MCP 工具接進設定；meta-tool 方式的好處，就是 controller 的工具清單可以保持精簡。

## 讀取資源

有些伺服器把可讀的狀態和文件做成 MCP **資源**，而不是工具，例如編輯器目前選取的物件。
生物用兩個工具讀取它們：

- `mcp_list_resources(server="unity")` 列出資源的 URI 與描述，和 `mcp_list` 一樣用
  `offset` / `limit` 分頁。標有 `(template)` 的條目，URI 裡帶有 `{預留位置}`，讀取前要先填好。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 以文字回傳內容。
  二進位內容只顯示類型與大小。

兩者每次呼叫都會向伺服器查詢，並與 `mcp_call` 共用同一個工作階段，所以先用工具選定編輯器實例，
之後的讀取也會對應到它。伺服器沒有提供資源時會回傳錯誤，它的工具仍可正常使用。

## 列出已連線伺服器

針對特定 agent：

```bash
kt mcp list --agent path/to/creature
```

會印出名稱、傳輸方式、命令、URL、參數、環境變數鍵名。

## 程式化使用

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

Agent 執行時底層就是用這套機制。

`call_tool` 以文字回傳結果：文字部分以換行串接，二進位部分顯示為
`[binary data: N bytes]`，伺服器把結果標為錯誤時會加上 `[MCP Error] ` 前綴。
`call_tool_result` 接受相同參數，回傳原始的 `mcp.types.CallToolResult`
（結構化內容、圖片、`isError` 旗標），給需要自行呈現結果的呼叫端使用。
伺服器未連線或沒有列出該工具時，兩者都會拋出 `ValueError`。`list_resources(server)`
回傳字典清單（`uri`、`name`、`description`、`mime_type`、`template`），
`read_resource(server, uri)` 回傳文字；伺服器未連線或沒有提供資源時拋出 `ValueError`。
`connect` 之後，
`MCPServerInfo.instructions` 保存伺服器在 `initialize` 結果中送出的說明
（沒有送出時為空字串）。`list_servers()` 以 `instructions` 欄位回傳它。在生物中，
「Available MCP Tools」提示詞段落會在每個 `### Server: <name>` 標題下顯示該伺服器的說明
（上限 4000 個字元，超出部分以截斷標記表示）；沒有送出說明的伺服器不增加任何內容。

## 疑難排解

連不上某個伺服器時，生物還是會啟動；聊天裡有一行說明是哪個伺服器、為什麼，以及怎麼處理。

連線失敗時會拋出一個帶型別的錯誤（`kohakuterrarium.errors.MCPConnectionError`、
`MCPTimeoutError` 或 `MCPCommandNotFoundError`，都屬於 `MCPError`），訊息裡寫明伺服器名稱、
URL（不含查詢字串和憑證）以及原因。**測試連線**按鈕、`mcp_connect`
和 agent 日誌顯示的是同一段文字。收到 HTTP 錯誤狀態碼或連線被拒時會立即結束，不會等到
`connect_timeout`。header 的值不會出現在訊息或日誌裡。

| 訊息 | 處理方式 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` header 缺少或錯誤。如果用了 `${VAR}`，確認 KT 程序裡設定了該變數。伺服器要求登入時，見[上面](#需要登入的伺服器)。 |
| `HTTP 400 Bad Request from <url>; the server may speak streamable HTTP: try the streamable_http transport` | 條目用的是 `sse` / `http`，但伺服器只支援 streamable HTTP。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 端點路徑錯誤。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 伺服器處理請求時出錯。 |
| `cannot connect to <url>: <reason>` | 該主機與連接埠沒有服務在監聽，或 DNS 解析失敗。 |
| `TLS handshake with <url> failed: <reason>` | 憑證或 TLS 問題。 |
| `timed out after Ns; last HTTP response was ...` | 伺服器有回應，但沒有完成 MCP 握手。 |
| `command not found: <command>` | stdio 伺服器的 `command` 不在 `PATH` 裡。 |
| `the server process exited before the handshake finished` | stdio 伺服器啟動時崩潰。在 shell 裡執行它的命令查看錯誤。 |

- **伺服器連不上（stdio）。** 先用 `kt config mcp list` 看解析後的命令。再把它直接拿去 shell 試跑（例如 `mcp-server-sqlite /path/to/db`），確認伺服器有正常印出 handshake。
- **伺服器連不上（http / sse）。** 確認 URL 支援 SSE。有些伺服器同時提供 `/sse` 與 `/ws`；KohakuTerrarium 的 `http` / `sse` transport 需要 SSE 端點。
- **伺服器連不上（streamable_http）。** 確認 URL 指向伺服器的 streamable HTTP 端點（例如 FastMCP 的 `streamable_http_app()` 路由），而不是舊式 SSE 路徑。
- **找不到工具。** Meta-tool 清單是在連線當下計算的。如果伺服器在執行中熱新增了工具，請重新連線（`mcp_disconnect` + `mcp_connect`）。
- **環境變數沒有替換。** MCP 設定支援 `${VAR}` 與 `${VAR:default}`，和生物設定一樣。變數必須設定在執行 KT 的程序環境裡（網頁介面對應 `kt serve` / `kt app` 程序），而不只是你的 shell。
- **伺服器在工作階段中途崩潰。** 執行中的那次呼叫會失敗，不會重複執行；下一次呼叫會重新啟動伺服器。也請查看伺服器自己的日誌。

## 延伸閱讀

- [設定檔](configuration.md)：`mcp_servers:` 欄位。
- [參考 / CLI](../reference/cli.md)：`kt config mcp`、`kt mcp list`。
- [概念 / tool](../concepts/modules/tool.md)：為什麼 MCP 工具不被特別對待。

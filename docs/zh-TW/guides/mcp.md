---
title: MCP
summary: 把 MCP 伺服器（stdio、SSE、streamable HTTP）接到你的生物，讓它們使用伺服器的工具。
tags:
  - guides
  - mcp
  - integration
---

# MCP

想反過來讓別的程式使用 KT 的工具，或把工作交給 KT，請看 [KT 作為 MCP 伺服器](mcp-server.md)。

這一頁說明怎麼把 MCP（Model Context Protocol）伺服器接到生物上。

MCP 是一種讓程式提供工具給 AI 使用的通用協定。你把伺服器寫進設定，KT 就會啟動它或連過去，生物再用幾個固定的工具找到並使用它提供的東西。

先了解[工具](../concepts/modules/tool.md)會更好懂：MCP 的工具也是工具，只是來自 KT 之外。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 為每隻生物加入伺服器 | 設定 → **MCP 伺服器** | `ctrl+k` → **MCP 伺服器** | `kt config mcp add` |
| 看它能不能用 | 設定 → **MCP 伺服器** → **測試** | `ctrl+k` → **MCP 伺服器** → 該伺服器 → **測試** | `kt config mcp test <name>` |
| 修改或移除 | 設定 → **MCP 伺服器** → 該伺服器 | `ctrl+k` → **MCP 伺服器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 只給一隻生物 | **Studio** → 該生物 → **它由什麼組成** → **工具**的 **+** → **接 MCP** | | 生物設定的 `mcp_servers:` |
| 看一隻生物有哪些伺服器 | | | `kt mcp list --agent <path>` |

改了設定之後，正在執行的生物從下一則訊息開始跟上：新加的和改過的可以用，移除的就沒有了。寫在生物自己設定裡的，要重新打開它的對話才會換。

## 貼上 README 給的內容

幾乎每個伺服器的 README 都有一段給其他程式貼上的內容。照原樣貼到設定、ktui、`kt config mcp add`，或[較早的終端機介面](cli-multi-creature.md)裡 `/settings` 的 MCP 分頁就好。KT 看得懂：

- 給 Claude、Cursor、Windsurf、VS Code 或 Zed 的 JSON，只有一部分或帶註解也可以，以及 Codex 的 TOML
- 一行指令，例如 `npx -y @playwright/mcp@latest`，或 `claude mcp add ...` 這類指令
- 只有一個網址，例如 `https://mcp.deepwiki.com/mcp`

README 留給你填的地方，例如 `<your key>` 或 `/path/to/files`，存檔前會問你。接著 KT 把伺服器啟動一次，告訴你它有幾個工具；啟動不了時，告訴你為什麼，以及它最後寫了什麼。

用命令列時，把同樣的內容接在指令後面，前面可以加一個名稱：

```bash
kt config mcp add files npx -y @modelcontextprotocol/server-filesystem /home/me/projects
kt config mcp add https://mcp.deepwiki.com/mcp
```

<a id="宣告伺服器的兩個位置"></a>

## 寫在哪裡

<a id="每個-agent-各自宣告"></a>

### 只給一隻生物

寫在它的 `config.yaml` 裡：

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

`uvx` 是 [uv](https://docs.astral.sh/uv/) 的一部分，第一次啟動時會下載這個伺服器。

`headers` 用於 `sse` 和 `streamable_http`；`env` 和 `cwd` 用於 `stdio`。`mcp_servers:` 也可以像其他程式那樣，用名稱當鍵來寫：

```yaml
mcp_servers:
  playwright: {command: npx, args: ["@playwright/mcp@latest"]}
```

只有這隻生物會連上這些伺服器。

<a id="全域宣告"></a>

### 給所有生物

寫在 `~/.kohakuterrarium/mcp_servers.yaml`：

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

也可以用指令來改：

```bash
kt config mcp list
kt config mcp add              # 貼上 README 給的內容；直接按 Enter 則逐項詢問
kt config mcp test git         # 啟動一次並列出它的工具
kt config mcp edit git
kt config mcp delete git
```

每隻生物都會得到這些伺服器。生物自己的設定裡有同名的伺服器時，用它自己的。

在另一台已連線的電腦上執行的生物，用的是那台電腦的伺服器：在設定 → **MCP 伺服器**上方選那台電腦。對話的檔案裡不存這些伺服器，也就沒有它們的金鑰。

### 什麼時候連線

生物一邊啟動，一邊同時連接它所有的伺服器，所以打開對話不用等它們。第一則訊息會等到所有伺服器都有回應，最多 20 秒，或等到 `connect_timeout`；按**停止**就不再等。更慢的伺服器，KT 會告訴模型「仍在連線」，連上之後它的工具就會加入。用 `npx` 或 `uvx` 時，第一次啟動會先下載伺服器，可能要幾分鐘。

### 伺服器在哪個資料夾工作

伺服器在生物的工作資料夾裡啟動，或在它的 `cwd`。有些伺服器會問可以用哪個資料夾，例如沒有寫資料夾的檔案系統伺服器；KT 會告訴它同一個工作資料夾，換了資料夾之後也會。`args` 裡已經寫了資料夾時，就只用那個。

伺服器拿得到 KT 的環境變數，例如代理設定，但拿不到 KT 自己的變數，也拿不到看起來像金鑰的。它需要的金鑰請寫在 `env`：`GITHUB_TOKEN: ${GITHUB_TOKEN}`。

### 開著 sandbox 時

生物的 [sandbox](../reference/builtin-plugins.md#sandbox) 開著時，它的規則也管伺服器：程式能不能啟動，在 macOS 與 Linux 上還有它能寫到哪裡；遠端伺服器則是它的網址與每次重新導向。伺服器自己讀了什麼、連到哪裡，沒有規則管得到。

### 從環境變數取得金鑰

`command`、`args`、`env`、`cwd`、`url` 和 `headers` 可以寫 `${VAR}` 或 `${VAR:default}`，token 就不用寫在檔案裡：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次連線時才換成環境變數的值：生物啟動、用 `mcp_connect` 連到寫好的伺服器，或在設定 → **MCP 伺服器**按**測試**。用的是 KT 自己的環境變數。檔案和 `GET /api/settings/mcp` 裡一直是 `${VAR}`，不會出現真正的值。變數沒有設定、也沒有預設值時，不會連線，並告訴你 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`；生物還是會啟動，只是少了那個伺服器。`${VAR:}` 表示沒有設定時留空。模型自己在 `mcp_connect` 裡寫的內容不會代換。

<a id="傳輸方式"></a>

## 連線方式

- **stdio**：在這台電腦上啟動一個程式（`command`、`args`、`env`）。適合本機的伺服器，速度快，每隻生物各有一個。
- **streamable_http**：連到一個 `url`（通常以 `/mcp` 結尾）。現在的遠端伺服器都用這種，包括 FastMCP 的 `streamable_http_app()`。
- **sse**：較舊的方式，連到一個 `url`（通常以 `/sse` 結尾）。設定裡寫 `http` 也是指這一種。

網頁（設定 → **MCP 伺服器**）、`kt config mcp add`、命令列介面和 ktui 都有這三種可以選。以前寫成 `http` 的會顯示為 SSE。HTTP API 接受 `stdio`、`streamable_http`、`sse` 和 `http`，其他的回傳 `422`。

在這台電腦上執行的（git、filesystem）選 stdio；遠端的先試 `streamable_http`；伺服器只有舊的 SSE 位址時才選 `sse`。

選錯也沒關係：伺服器不接受其中一種 HTTP 方式時，KT 會改試另一種。

### 需要登入的伺服器

有些遠端伺服器要你在瀏覽器登入，不用 token。這時只填網址，選 `streamable_http`，不寫 `Authorization`。伺服器要求登入時，KT 會在執行它的那台電腦上打開登入頁。登入資訊存在系統的鑰匙圈，用 `pip` 安裝時需要 `kohakuterrarium[keychain]`。要清除，用 `kt mcp logout <name>`。

<a id="mcp-工具如何進到-llm"></a>

## 生物怎麼使用這些工具

MCP 的工具不會一個一個加進生物的工具清單。生物用這幾個固定的工具：

- `mcp_list`：看有哪些伺服器和工具、搜尋、查一個工具的參數。
- `mcp_call`：呼叫一個 MCP 工具。
- `mcp_list_resources`、`mcp_read_resource`：找資源和讀資源。
- `mcp_connect`、`mcp_disconnect`：在執行中連線和中斷。

只要生物有 MCP 伺服器，就會自動得到 `mcp_list` 和 `mcp_call`；伺服器有資源時，再加上兩個資源工具。沒有伺服器的生物不會有這些。要讓生物自己管理連線，在 `tools:` 裡加上 `mcp_connect` 和 `mcp_disconnect`。

其他幾個也可以寫在 `tools:` 裡，例如要設定 `doc_mode` 時。不想要哪一個，就寫進 `disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

系統提示詞裡只寫伺服器的名稱、它自我介紹的第一行、有幾個工具和部分工具的名稱（約 400 個字以內），以及怎麼找工具（`mcp_tool_listing: compact`，預設）。模型需要時再用 `mcp_list` 查：

- `mcp_list()`：有哪些伺服器。
- `mcp_list(server="git")`：這個伺服器有哪些工具。
- `mcp_list(query="query sql")`：在所有伺服器裡搜尋工具的名稱和說明，加上 `server=` 就只找一個。不分大小寫。每個詞都有的排前面；一個都沒有時，列出符合最多詞的。用 `offset`（預設 0）和 `limit`（預設 50，最多 200）翻頁。
- `mcp_list(server="git", tool="git_log")`：這個工具的參數，和伺服器的說明。

在執行中連線或中斷後，提示詞也會跟著更新。想把每個工具和參數都寫進提示詞，把生物的 `mcp_tool_listing` 設為 `full`。它和 `tool_doc_mode` 無關。

然後用 `server`、`tool`、`args` 呼叫 `mcp_call`。在 bracket 格式裡是這樣：

```
[/mcp_call]
@@server=git
@@tool=git_status
@@args={"repo_path": "."}
[mcp_call/]
```

[`tool_format`](creatures.md) 設為 `xml` 或 `native` 時寫法不同，參數一樣。

這樣不管接了多少伺服器，生物的工具清單都一樣短。

結果裡的圖片會給模型看，也顯示在聊天裡。聲音和其他檔案會存起來，並告訴模型放在哪裡。超過 96 KB 的文字只給模型前面的部分，
全文會存起來讓它繼續讀。伺服器說它的工具變了，KT 就重新讀取。

在生物[變更前先詢問](asking-before-changes.md)的地方，伺服器標了 `readOnlyHint` 的工具不會詢問就執行。KT 在這裡相信伺服器；想每次都被問，就在 `permgate` 的 `gated_tools` 裡寫上 `mcp_call`。

## 讀取資源

有些伺服器把可以讀的狀態和文件做成**資源**，而不是工具，例如編輯器裡目前選取的物件。生物用兩個工具讀取：

- `mcp_list_resources(server="unity")` 列出資源的 URI 和說明，和 `mcp_list` 一樣翻頁。標著 `(template)` 的，URI 裡有 `{…}` 要先填好才能讀。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 讀出文字或圖片，其他內容會存成檔案。

它們和 `mcp_call` 用同一條連線，所以先用工具選好編輯器，之後讀到的就是那一個的內容。伺服器沒有資源時會回傳錯誤，工具還是能用。

<a id="列出已連線伺服器"></a>

## 看一隻生物有哪些伺服器

針對特定 agent：

```bash
kt mcp list --agent path/to/creature
```

會列出名稱、連線方式、指令、URL、參數和環境變數的名稱。

<a id="程式化使用"></a>

## 在 Python 裡使用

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

生物用的也是這個類別。

`call_tool` 回傳文字，各段用換行接起來；結果裡有圖片時，回傳文字和圖片的清單（`kohakuterrarium.llm.message`）。其他不是文字的內容會存成檔案，文字裡寫明在哪裡。伺服器說出錯時，丟出 `kohakuterrarium.errors.MCPToolError`，內容是伺服器說的話。要自己處理原來的結果，用 `call_tool_result`，它回傳 `mcp.types.CallToolResult`。沒有連線，或伺服器沒有那個工具時，兩者都會丟出 `ValueError`。`list_resources(server)` 回傳字典的清單（`uri`、`name`、`description`、`mime_type`、`template`），`read_resource(server, uri)` 回傳的和 `call_tool` 一樣。連線之後，伺服器的自我介紹在 `MCPServerInfo.instructions`，`list_servers()` 裡也有；沒有時是空字串。

## 疑難排解

連不上某個伺服器時，生物還是會啟動；聊天裡有一行說明是哪個伺服器、為什麼，以及怎麼處理。

用 Python 時，連線失敗會丟出 `kohakuterrarium.errors` 裡的 `MCPConnectionError`、`MCPTimeoutError` 或 `MCPCommandNotFoundError`（都屬於 `MCPError`），訊息寫明伺服器名稱、URL（不含查詢字串和憑證）和原因。**測試**、`mcp_connect` 和 log 裡是同樣的文字。伺服器回了錯誤或拒絕連線時馬上結束，不會等到 `connect_timeout`。`headers` 的值不會出現在訊息或 log 裡。

| 訊息 | 處理方式 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` 沒有寫或不對。用了 `${VAR}` 時，確認執行 KT 的環境裡有這個變數。伺服器要求登入時，見[上面](#需要登入的伺服器)。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 網址的路徑不對。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 伺服器自己出錯了，看它的 log。 |
| `cannot connect to <url>: <reason>` | 那個位址和連接埠沒有東西在執行，或找不到那個網域。 |
| `TLS handshake with <url> failed: <reason>` | 憑證或 TLS 有問題。 |
| `timed out after Ns; last HTTP response was ...` | 伺服器有回應，但沒有完成 MCP 的連線程序。 |
| `command not found: <command>` | 找不到 `command` 寫的程式。確認它裝好了，而且在 `PATH` 裡。 |
| `the server process exited before the handshake finished` | 伺服器一啟動就結束了。它最後寫的話就在下面。 |
| `timed out after Ns ...; it wrote so far: ...` | 程式還沒有回應。第一次啟動時可能還在下載：再測試一次，或把 `connect_timeout` 設長一點。 |

- **連不上（stdio）。** 用 `kt config mcp list` 看指令，再直接在終端機執行一次（例如 `uvx mcp-server-git`），看它能不能啟動。
- **找不到工具。** 說找不到之前，KT 會再讀一次工具清單，並列出名稱相近的工具。也可以用 `mcp_list(query=...)` 搜尋。
- **環境變數沒有換成值。** 變數要設定在執行 KT 的環境裡（用網頁時是 `kt serve` 或 `kt app`），只設在你的終端機裡沒有用。
- **伺服器中途當掉。** 正在執行的那次呼叫會失敗，不會自動重做；下一次呼叫會重新啟動伺服器。原因看伺服器自己的 log。

## 延伸閱讀

- [設定檔](configuration.md)：`mcp_servers:`。
- [命令列參考](../reference/cli.md)：`kt config mcp`、`kt mcp list`。
- [概念：工具](../concepts/modules/tool.md)：MCP 工具和其他工具有什麼關係。

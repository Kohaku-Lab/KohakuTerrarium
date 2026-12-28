---
title: MCP
summary: "讓生物用任何 MCP 伺服器的工具：貼上它 README 寫的內容，決定給誰用，測一下。"
tags:
  - guides
  - mcp
  - integration
---

# MCP

MCP 伺服器給 agent 更多工具：瀏覽器、issue tracker、資料庫、遊戲引擎。伺服器的 README 給 Claude、Cursor、Codex 或其他程式的那段內容，貼進 KT，按**測試**，你的生物就能用它的工具。一個伺服器可以給每隻生物、一個專案、一段對話，或對話裡的某一隻用。

伺服器是這台電腦上的程式時，KT 會幫你啟動；有網址的就連過去，伺服器要求時用瀏覽器登入。反過來，把 KT 自己的工具交給 ChatGPT 或別的 agent 用，是 KT 的 [MCP 伺服器](mcp-server.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 給每隻生物加伺服器 | 設定 → **MCP 伺服器** | `ctrl+k` → **MCP 伺服器** | `kt config mcp add` |
| 看能不能用 | 設定 → **MCP 伺服器** → **測試** | `ctrl+k` → **MCP 伺服器** → 那個伺服器 → **測試** | `kt config mcp test <name>` |
| 改或移除 | 設定 → **MCP 伺服器** → 那個伺服器 | `ctrl+k` → **MCP 伺服器** | `kt config mcp edit <name>`、`kt config mcp delete <name>` |
| 看某隻生物有哪些伺服器、連上了沒 | 對話的「設定」→ **工具與外掛** → **MCP 伺服器** | **設定** → **它的 MCP 伺服器** | `kt mcp list --agent <path>` |
| 執行中的某隻生物不用某個伺服器 | 同一份清單的開關 | 同一份清單，按空白鍵 | 在聊天裡輸入 `/module disable mcp/<name>` |
| 給執行中的某隻生物、整段對話或整個專案 | 同一份清單 → **加一個 MCP 伺服器** → **給誰用？** | 同一份清單 → **+ 新增 MCP 伺服器** | |
| 看或改一個專案的伺服器 | 側邊欄的專案 → **⋯** → **MCP 伺服器** | | |
| 某隻生物以後都用，或都不用 | **Studio** → 該生物 → **它由什麼組成** → **工具**的 **+** → **接 MCP**；不用的話，點那個伺服器 → **使用它** | | 生物設定的 `mcp_servers:` |

改設定後，執行中的生物從下一則訊息開始跟上：新增和改過的能用，移除的就沒了。寫在生物自己設定裡的，要重新打開它的對話才會換。

## 伺服器給誰用

在對話的「設定」裡，每隻生物都有自己的伺服器清單，寫明每個伺服器從哪來，也都有開關。手機上，這份清單在對話的**工具與外掛**裡。**加一個 MCP 伺服器**：貼上的內容和在「設定」裡一樣，再選給誰用：

| 給誰用 | 誰會有 |
|---|---|
| 只有它，在這段對話 | 只有這隻生物，直到你移除 |
| 這段對話的每一隻 | 現在在這段對話裡的，還有之後加入的 |
| 這個專案的每段對話 | 在專案資料夾或它底下的資料夾工作的每段對話，之後新開的也有 |
| 每一隻生物 | 和**設定** → **MCP 伺服器**一樣 |

- **名稱相同時**，依序看：只給這隻生物的、這段對話的、專案的、它設定檔裡的、所有生物都有的，用先找到的那個。在某一層把它關掉，也照這個順序決定。
- **要改給誰用**，點名稱旁的灰字。寫在設定檔裡的，點了會到 Studio。
- **開關**只管這一隻。關掉後 KT 會中斷和那個伺服器的連線，它就不能再用那個伺服器的工具，它的 sub-agent 也不能。生物正在忙的話，從下一則訊息開始。

開關，還有給一隻生物、給整段對話的伺服器，都跟著對話存：重新啟動、開分支、重開生物之後都還在。一段對話併入另一段時，兩邊的伺服器大家都能用。名稱相同但內容不同的，整段對話用原本那段的；併進來的生物，照舊用自己原來的。伺服器用到的金鑰和你其他的金鑰放在一起，不寫進紀錄檔，所以把檔案給別人時不會連金鑰一起給出去。

專案的清單裡也會列出所有生物都有的伺服器，那裡的開關管整個專案。清單存在 KT 設定資料夾的 `projects.json`，不會放進專案的資料夾。一段對話[屬於哪個專案](sessions.md#專案)，判斷方式和側邊欄一樣；移到另一個專案後，從下一則訊息開始改用那個專案的。別台電腦上的專案，清單存在那台電腦，伺服器也在那台啟動。把專案從側邊欄的清單移除，它的 MCP 伺服器也會一起移除；存在別台電腦的不會。

寫在設定檔裡就是 `enabled: false`。只寫名稱和 `enabled` 的那一條，指的是「設定」裡或它所根據的設定檔裡同名的伺服器：

```yaml
mcp_servers:
  - {name: filesystem, enabled: false}   # 這隻生物不用它
```

在 `mcp_servers.yaml` 寫 `enabled: false`，所有生物都不用；某隻生物的設定檔寫 `enabled: true`，就只有它用。

## 貼上 README 給的內容

幾乎每個伺服器的 README 都有一段給別的程式貼上的內容。照原樣貼到設定、ktui、`kt config mcp add`，或[較早的終端機介面](cli-multi-creature.md)的 `/settings` MCP 分頁就好。KT 看得懂：

- 給 Claude、Cursor、Windsurf、VS Code 或 Zed 的 JSON（只有一部分或帶註解也行），以及 Codex 的 TOML
- 一行指令，例如 `npx -y @playwright/mcp@latest`，或 `claude mcp add ...` 這種
- 只有一個網址，例如 `https://mcp.deepwiki.com/mcp`

README 留給你填的地方（例如 `<your key>` 或 `/path/to/files`）存檔前會問你。接著 KT 把伺服器啟動一次，告訴你有幾個工具；啟動不了就告訴你原因和它最後寫了什麼。

用命令列時把同樣的內容接在指令後面，前面可以加名稱：

```bash
kt config mcp add files npx -y @modelcontextprotocol/server-filesystem /home/me/projects
kt config mcp add https://mcp.deepwiki.com/mcp
```

<a id="宣告伺服器的兩個位置"></a>

## 寫在哪裡

<a id="每個-agent-各自宣告"></a>

### 只給一隻生物

寫在它的 `config.yaml`：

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

`uvx` 是 [uv](https://docs.astral.sh/uv/) 的一部分，第一次啟動時下載這個伺服器。

`headers` 給 `sse` 和 `streamable_http` 用；`env`、`cwd` 給 `stdio` 用。`mcp_servers:` 也能像其他程式那樣用名稱當鍵：

```yaml
mcp_servers:
  playwright: {command: npx, args: ["@playwright/mcp@latest"]}
```

只有這隻生物連這些伺服器。`enabled: false` 可以關掉一個，[「設定」裡的](#伺服器給誰用)也行。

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

也能用指令改：

```bash
kt config mcp list
kt config mcp add              # 貼上 README 給的內容；直接按 Enter 則逐項詢問
kt config mcp test git         # 啟動一次並列出它的工具
kt config mcp edit git
kt config mcp delete git
```

每隻生物都拿到這些伺服器。生物自己設定裡有同名的就用自己的。

在另一台已連線電腦上跑的生物，用那台的伺服器：在「設定」→ **MCP 伺服器**上面選那台電腦。紀錄檔裡不存這些伺服器，也就沒有它們的金鑰。

### 什麼時候連線

生物邊啟動邊同時連所有伺服器，所以打開對話不用等。第一則訊息等到所有伺服器都有回應，最多 20 秒或到 `connect_timeout`；按**停止**就不等了。更慢的伺服器，KT 告訴模型「仍在連線」，連上後工具加進去。用 `npx` 或 `uvx` 時第一次啟動要先下載，可能幾分鐘。

### 伺服器在哪個資料夾工作

伺服器在生物的工作資料夾裡啟動，或在它的 `cwd`。有些伺服器會問可以用哪個資料夾，例如沒有寫資料夾的檔案系統伺服器；KT 會告訴它同一個工作資料夾，換了資料夾之後也會。`args` 裡已經寫了資料夾時，就只用那個。

伺服器拿得到 KT 的環境變數（例如 proxy 設定），但拿不到 KT 自己的變數，也拿不到看起來像金鑰的。它要的金鑰寫在 `env`：`GITHUB_TOKEN: ${GITHUB_TOKEN}`。

### 開著 sandbox 時

生物的 [sandbox](../reference/builtin-plugins.md#sandbox) 開著時規則也管伺服器：程式能不能啟動，macOS 和 Linux 上還有能寫到哪；遠端伺服器是它的網址和每次重新導向。伺服器自己讀什麼、連哪裡，沒有規則管得到。

### 從環境變數拿金鑰

`command`、`args`、`env`、`cwd`、`url`、`headers` 可以寫 `${VAR}` 或 `${VAR:default}`，token 就不用寫在檔案裡：

```yaml
- name: sandbox
  transport: streamable_http
  url: http://127.0.0.1:8765/mcp
  headers:
    Authorization: "Bearer ${SANDBOX_TOKEN}"
```

每次連線才換成環境變數的值：生物啟動、用 `mcp_connect` 連寫好的伺服器，或在「設定」→ **MCP 伺服器**按**測試**。用的是 KT 自己的環境變數。檔案和 `GET /api/settings/mcp` 裡一直是 `${VAR}`，不會出現真的值。變數沒設也沒預設時不連線，並告訴你 `environment variable SANDBOX_TOKEN is not set (used in headers of server sandbox)`；生物照常啟動，只是少了那個伺服器。`${VAR:}` 是沒設就留空。模型自己在 `mcp_connect` 裡寫的內容不代換。

<a id="傳輸方式"></a>

## 連線方式

- **stdio**：在這台電腦啟動一個程式（`command`、`args`、`env`）。適合本機伺服器，快，每隻生物一個。
- **streamable_http**：連一個 `url`（通常 `/mcp` 結尾）。現在的遠端伺服器都用這種，含 FastMCP 的 `streamable_http_app()`。
- **sse**：比較舊的方式，連一個 `url`（通常 `/sse` 結尾）。設定寫 `http` 也是指這種。

網頁（「設定」→ **MCP 伺服器**）、`kt config mcp add`、命令列介面和 ktui 三種都能選。以前寫 `http` 的顯示成 SSE。HTTP API 收 `stdio`、`streamable_http`、`sse`、`http`，其他回 `422`。

在本機跑的（git、filesystem）選 stdio；遠端的先試 `streamable_http`；只有舊 SSE 位址時才選 `sse`。

選錯也沒關係：伺服器不收其中一種 HTTP 方式時，KT 改試另一種。

### 要登入的伺服器

有些遠端伺服器要你在瀏覽器登入，不用 token。這時只填網址、選 `streamable_http`、不寫 `Authorization`。伺服器要求登入時 KT 在跑它的那台電腦打開登入頁。登入資訊存在系統鑰匙圈，`pip` 安裝要 `kohakuterrarium[keychain]`。清除用 `kt mcp logout <name>`。

<a id="mcp-工具如何進到-llm"></a>

## 生物怎麼用這些工具

MCP 的工具不會一個個加進生物的工具清單。生物用幾個固定工具：

- `mcp_list`：看有哪些伺服器和工具、搜尋、查一個工具的參數。
- `mcp_call`：呼叫一個 MCP 工具。
- `mcp_list_resources`、`mcp_read_resource`：找資源和讀資源。
- `mcp_connect`、`mcp_disconnect`：在執行中連線和中斷。

生物有 MCP 伺服器就自動拿到 `mcp_list` 和 `mcp_call`；伺服器有資源時再加兩個資源工具。沒伺服器的生物沒有這些。要讓生物自己管連線，在 `tools:` 加 `mcp_connect` 和 `mcp_disconnect`。

其他幾個也能寫在 `tools:`，例如要設 `doc_mode`。不想要哪個就寫進 `disable_provider_tools`：

```yaml
disable_provider_tools: [mcp_read_resource]
```

系統提示詞只寫伺服器名稱、自我介紹第一行、有幾個工具和部分工具名稱（約 400 字內），以及怎麼找工具（`mcp_tool_listing: compact`，預設）。模型需要時再用 `mcp_list` 查：

- `mcp_list()`：有哪些伺服器。
- `mcp_list(server="git")`：這個伺服器有哪些工具。
- `mcp_list(query="query sql")`：在所有伺服器搜伺服器名稱、工具名稱和完整說明，加 `server=` 只找一個。不分大小寫。每個詞都中的排前面；都沒中時列出中最多詞的。用 `offset`（預設 0）和 `limit`（預設 50，最多 200）翻頁。
- `mcp_list(server="git", tool="git_log")`：這個工具的參數，和伺服器的說明。

執行中連線或中斷後提示詞也跟著更新。想把每個工具和參數都寫進提示詞，把生物的 `mcp_tool_listing` 設 `full`。它跟 `tool_doc_mode` 無關。

接著用 `server`、`tool`、`args` 呼叫 `mcp_call`。bracket 格式是這樣：

```
[/mcp_call]
@@server=git
@@tool=git_status
@@args={"repo_path": "."}
[mcp_call/]
```

[`tool_format`](creatures.md) 設為 `xml` 或 `native` 時寫法不同，參數一樣。

所以不管接多少伺服器，生物的工具清單都一樣短。

結果裡的圖片給模型看，也顯示在聊天。聲音和其他檔案存起來，告訴模型放哪。超過 96 KB 的文字只給前面部分，全文存起來讓它繼續讀。伺服器說工具變了，KT 就重讀。

生物[改東西前先問你](asking-before-changes.md)時，伺服器標了 `readOnlyHint` 的工具不問就執行。KT 在這裡信任伺服器；想每次都被問，在 `permgate` 的 `gated_tools` 寫 `mcp_call`。

## 讀取資源

有些伺服器把可讀的狀態和文件做成**資源**而不是工具，例如編輯器目前選取的物件。生物用兩個工具讀：

- `mcp_list_resources(server="unity")` 列出資源的 URI 和說明，和 `mcp_list` 一樣翻頁。標 `(template)` 的 URI 有 `{…}` 要先填好。
- `mcp_read_resource(server="unity", uri="mcpforunity://editor/selection")` 讀文字或圖片，其他存成檔案。

它們和 `mcp_call` 用同一條連線，所以先用工具選好編輯器，之後讀到的就是那一個。伺服器沒有資源時回錯誤，工具還能用。

<a id="列出已連線伺服器"></a>

## 看一隻生物有哪些伺服器

針對某個 agent：

```bash
kt mcp list --agent path/to/creature
```

會列出名稱、連線方式、指令、URL、參數和環境變數名稱。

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

`call_tool` 回文字，各段用換行接起來；結果有圖片時回文字和圖片的清單（`kohakuterrarium.llm.message`）。其他非文字內容存成檔案，文字裡寫在哪。伺服器說出錯時丟 `kohakuterrarium.errors.MCPToolError`，內容是伺服器的話。要自己處理原始結果用 `call_tool_result`，回 `mcp.types.CallToolResult`。沒連線或伺服器沒有那個工具時兩個都丟 `ValueError`。`list_resources(server)` 回字典清單（`uri`、`name`、`description`、`mime_type`、`template`），`read_resource(server, uri)` 回的和 `call_tool` 一樣。連線後伺服器的自我介紹在 `MCPServerInfo.instructions`，`list_servers()` 也有；沒有就是空字串。沒連線或伺服器沒有資源時，`list_resources` 和 `read_resource` 也丟 `ValueError`。在生物裡，提示詞的「Available MCP Tools」段落會把每個伺服器的自我介紹放在 `### Server: <name>` 標題下（最多 4000 字，超過會截掉並標明）；沒送自我介紹的伺服器就不多寫什麼。

## 疑難排解

某個伺服器連不上時生物照常啟動；聊天有一行寫哪個伺服器、為什麼、怎麼處理。

用 Python 時連線失敗丟 `kohakuterrarium.errors` 的 `MCPConnectionError`、`MCPTimeoutError` 或 `MCPCommandNotFoundError`（都屬於 `MCPError`），訊息寫伺服器名稱、URL（不含查詢字串和憑證）和原因。**測試**、`mcp_connect` 和 log 是同樣的文字。伺服器回錯誤或拒絕連線時馬上結束，不等 `connect_timeout`。`headers` 的值不會出現在訊息或 log。

| 訊息 | 怎麼辦 |
| --- | --- |
| `HTTP 401 Unauthorized from <url>; check the headers/token`（或 403） | `Authorization` 沒寫或不對。用了 `${VAR}` 時確認跑 KT 的環境有這個變數。伺服器要登入時看[上面](#要登入的伺服器)。 |
| `HTTP 404 Not Found from <url>; check the URL path (for example /mcp)` | 網址路徑不對。FastMCP 的 streamable HTTP 在 `/mcp`，SSE 在 `/sse`。 |
| `HTTP 5xx ...; server error: check the MCP server's logs` | 伺服器自己出錯，看它的 log。 |
| `cannot connect to <url>: <reason>` | 那個位址和埠沒東西在跑，或找不到網域。 |
| `TLS handshake with <url> failed: <reason>` | 憑證或 TLS 有問題。 |
| `timed out after Ns; last HTTP response was ...` | 伺服器有回應，但一直沒完成 MCP 的握手（handshake）。 |
| `command not found: <command>` | 找不到 `command` 寫的程式。確認裝好而且在 `PATH`。 |
| `the server process exited before the handshake finished` | 伺服器一啟動就結束。它最後寫的話就在下面。 |
| `timed out after Ns ...; it wrote so far: ...` | 程式還沒回應。第一次啟動可能還在下載：再測一次，或把 `connect_timeout` 設長。 |

- **連不上（stdio）。** 用 `kt config mcp list` 看指令，直接在終端機跑一次（例如 `uvx mcp-server-git`）看能不能啟動。
- **找不到工具。** 說找不到前 KT 會再讀一次工具清單，列出名稱相近的。也能用 `mcp_list(query=...)` 搜。
- **環境變數沒換成值。** 變數要設在跑 KT 的環境（網頁是 `kt serve` 或 `kt app`），只設在你的終端機沒用。
- **伺服器中途當掉。** 正在跑的那次呼叫失敗，不自動重做；下次呼叫重新啟動伺服器。原因看伺服器自己的 log。

## 延伸閱讀

- [設定檔](configuration.md)：`mcp_servers:`。
- [命令列參考](../reference/cli.md)：`kt config mcp`、`kt mcp list` 的完整用法。
- [概念：工具](../concepts/modules/tool.md)：工具對生物來說是什麼。

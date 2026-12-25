---
title: 內建外掛
summary: 框架附帶的執行期外掛參考：sandbox、budget、repeat_guard、permgate、compact.auto、ui.apps、ui.declarative、ui.view、browser。
tags:
  - reference
  - plugins
  - builtin
---

# 內建外掛

KohakuTerrarium 附帶以下執行期外掛。它們在框架裡沒有任何特權，用的
是和使用者外掛一樣的 hook。它們在 agent 啟動時被自動發現；config 用
和其他外掛一樣的 `plugins:` 區塊來啟用。

框架與外掛的界線，以及 sandbox 外掛的逐步說明，見
[外掛指南裡的實例](../guides/plugins.md#實例為什麼-sandbox-是外掛不是框架功能)。

| 名稱 | Priority | Hooks | 實作 |
|------|----------|-------|------|
| [`sandbox`](#sandbox) | 90 | `pre_tool_execute`、`runtime_services`、`on_load` | 檔案 / 網路 / 子程序能力閘門。 |
| [`budget`](#budget) | 5 | `on_request`、`pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 輪次 / 工具呼叫 / 牆鐘 / 金額預算記帳。 |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 阻擋一直以同樣方式失敗的工具呼叫；結束反覆發出被拒絕呼叫的輪次。 |
| [`persistent`](#persistent) | 50 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`get_tool_visibility`、`on_event`、`on_turn_end`、`on_interrupt`、`on_compact_end` | `/persistent`：讓 agent 持續處理任務、自行喚醒，直到任務完成的模式。 |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`、`on_load` | 在高 token LLM 呼叫之後觸發 context 壓縮。 |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`、`on_load` | 互動式使用者核准工具呼叫。 |
| [`ui.apps`](#uiapps) | 50 | `contribute_tools`、`presentation_contribution` | 加入 `canvas`：聊天旁邊的網頁、文件、程式碼與圖片。 |
| [`ui.declarative`](#uideclarative) | 50 | `presentation_contribution`、`pre_llm_call` | 行內 UI：回答裡的 `<ui>` 元件（渲染器 `kt.ui`）。 |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | 加入 `adjust_view`：agent 提出檢視修改，由使用者套用（渲染器 `kt.view`）。預設關閉。 |
| [`browser`](#browser) | 0 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content`、`on_disable` | 由六個 `browser_*` 工具驅動的互動式 Chromium。 |
| [`computer`](#computer) | 50 | `contribute_tools`、`runtime_services`、`pre_llm_call`、`get_prompt_content`、`get_tool_visibility` | 生物自己的桌面，以 `computer_look` 與 `computer_do` 操作。 |
| `goal` | 50 | `contribute_user_commands` | `/goal`：生物會跨越許多輪持續進行的事。見 [Drive 與 /goal](../guides/goal.md)。 |
| `gems` | 40 | `contribute_tools`、`get_prompt_content`、`get_tool_visibility` | [Gems](../guides/gems.md) 的工具（`kt_*`）與提示詞。由 KT server 為 Gems 開啟；在其他生物裡不增加任何東西。 |

priority 低的先執行，`pre_*` 和 `post_*` hook 都一樣。一個工具呼叫依序經過 `browser`、`budget`、`repeat_guard`、你自己的外掛（沒寫就是 50）、`sandbox`，最後是 `permgate`。因此 `sandbox` 判斷的是工具真正收到的參數，前面的外掛改寫過也一樣；而只有其他外掛都沒拒絕的呼叫才會來問你。會改寫參數的外掛請用低於 90 的 priority，只觀察的外掛用高的，例如 1000。

sub-agent 有 `repeat_guard`、它自己那一項裡的外掛，以及父 agent `default_plugins` 裡的外掛。父 agent 的 `sandbox` 與 `permgate` 也會判斷它的呼叫；父 agent 其他外掛的提示詞和 hook 不會到它那裡。

外掛沒有的選項不會有任何作用，啟動時會說出來，並指出你可能想寫的名稱。

`browser`、`computer`、`persistent`、`repeat_guard`、`ui.apps` 與 `ui.declarative` **預設開啟**，生態瓶裡每隻生物的 `goal` 也是；其他外掛預設關閉。`browser` 和 `computer` 在設定裡開啟瀏覽器或一個地方之前不加入任何東西。`persistent` 只有在使用者用 `/persistent on` 開啟模式期間才加入提示詞與工具。`repeat_guard` 不加入提示詞，也不加入工具；兩個 `ui.*` 在連著的 client 畫得出它們的渲染器之前不加入任何東西，所以無頭的生物不會從它們得到提示詞或工具。在 `plugins:` 裡加一項就能關閉：

```yaml
plugins:
  - name: ui.apps
    enabled: false
```

只因預設而開啟的外掛會讓步：它的某個工具名稱已被設定的工具或另一個外掛使用時，它會關閉並發出警告，不會讓建立失敗。使用者在 對話的設定裡的開關隨對話儲存，恢復時以它為準。KohakuTerrarium 自己的 MCP 工具伺服器沒有聊天 client，啟動時全部關閉。

## `sandbox`

硬性能力閘門。在不修改工具本身的前提下限制工具與子程序能做什麼。
實作：`src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`；能力設定檔：`src/kohakuterrarium/modules/sandbox/presets.py`。

### Options

| Option | 類型 | 值 | 預設 | 用途 |
|--------|------|----|------|------|
| `enabled` | bool | true / false | true | 總開關。 |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = 違規時阻擋；`audit` = 僅記錄；`off` = 不強制。 |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | 能力設定檔。 |
| `fs_read` / `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | 來自 profile | 檔案讀 / 寫範圍覆寫。 |
| `network` | enum | `default` / `deny` / `allow` | 來自 profile | 網路存取覆寫。 |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` | 來自 profile | 可以執行哪些指令：`pure` = 一律不行，`fs` = `fs_write=deny` 時不行，`shell` = 一律可以。 |
| `fs_deny` | list[str] | 路徑 | `[]` | 在內建清單之外再拒絕的路徑（支援環境變數展開）。 |
| `network_allowlist` | list[str] | 主機名 | `[]` | `network=allow` 時的允許清單。空清單 = 網路允許時全允許。 |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | 子程序的核心寫入限制（macOS `sandbox-exec`、Linux Landlock）。`auto`＝支援時啟用，`require`＝不支援時拒絕啟動，`off`＝只做規則檢查。 |
| `host_api` | enum | `deny` / `allow` | `deny` | 本機上使用同一設定目錄的 KohakuTerrarium API 伺服器（包括託管該生物的伺服器）是否可達。`deny` = 工具、`network_policy` 服務與子程序都不能連線到這些伺服器監聽的連接埠，生物因而無法透過 HTTP API 修改自己的沙盒或其他對話。子程序僅在 macOS 上由核心攔截；在 Linux 上 shell 指令仍可連線。 |
| `fs_write_allow` | list[str] | 路徑 | `[]` | 你指定的例外：即使在 `fs_deny` 之內也可寫（`fs_write=deny` 時除外）。 |
| `locked` | bool | true / false | false | 拒絕執行期停用、修改選項與切換工作資料夾（HTTP 回傳 409）。執行期只能開啟不能關閉；以 `KT_SANDBOX_ALLOW_UNLOCK=1` 重啟服務才能解鎖。 |
| `blocked_tools` | list[str] | 工具名 | `[]` | 不論參數都不允許呼叫的工具。 |

### 各設定檔的內容

| Profile     | fs_read | fs_write   | network | syscall |
|-------------|---------|------------|---------|---------|
| `PURE`      | deny    | deny       | deny    | pure    |
| `READ_ONLY` | broad   | deny       | deny    | fs      |
| `WORKSPACE` | broad   | workspace  | allow   | fs      |
| `NETWORK`   | deny    | deny       | allow   | pure    |
| `SHELL`     | broad   | workspace  | allow   | shell   |

### 行為

- **沙盒自己出錯時**：檢查當掉的呼叫會被拒絕，沙盒的選項寫錯時也一樣。生物會讀到是沙盒出錯，不是它的呼叫有問題。對話上方有一則寫著原因的警告，直到沙盒恢復正常；上面的按鈕可以關掉沙盒（終端機裡用 `/plugin disable sandbox`）。`backend` 是 `audit` 或 `off` 時，呼叫照常繼續。
- **路徑範圍**：`workspace` 允許工作資料夾（寫入時還包括系統暫存目錄與使用者快取）；`broad` 到處都允許；`deny` 擋下所有路徑。不論哪個範圍，拒絕清單都優先：內建清單包含憑證與 shell 啟動檔、`/etc` 與 KohakuTerrarium 的設定目錄，再加上你的 `fs_deny`。選項寫 `default` 表示使用設定檔的值。
- **網路閘門**：當 `network=allow` 且設定了 `network_allowlist` 時，
  只有清單上的主機能過；否則在網路允許時全過。當 `network=deny` 時，
  所有網路工具呼叫都會拋 `PluginBlockError`。外掛內建一張以工具名稱
  為鍵的表（`web_fetch`：其 `url` 參數；`web_search`：`duckduckgo.com`，
  除非工具自己宣告主機），
  工具宣告的 `url_arguments`、`network_hosts`、`network_access` 會加到
  這張表上（見 [自訂模組](../guides/custom-modules.md#宣告網路使用)）。
  使用這些名稱的工具即使什麼都沒宣告也會受管制；每個主機或參數在一次
  呼叫中只檢查一次。
- **內建工具需要列入允許清單的主機**（網頁本身之外）：

  | 工具 | 主機 |
  |---|---|
  | `web_fetch`，`backend: auto` | 無；只有列出 `r.jina.ai` 時才會使用它 |
  | `web_fetch`，`backend: deepseek` | `api.deepseek.com` |
  | `web_search` | `duckduckgo.com`；`backend: codex` 為 `chatgpt.com`，DeepSeek 後端為 `api.deepseek.com` |
  | `image_gen` | 畫圖那個服務的主機：`chatgpt.com`、`api.x.ai`、`api.openai.com`、`generativelanguage.googleapis.com`、`openrouter.ai`，或供應商自己的 `base_url` 主機 |
  | `video_gen` | `api.x.ai`（結果從 xAI 自己的主機下載） |

  `web_fetch` 也會檢查每一次重新導向；它的瀏覽器在過濾 proxy 之後
  執行，因此腳本與嵌入檔案同樣遵守政策。DuckDuckGo 搜尋只有在其他搜尋引擎的
  主機也列出時才會詢問它們。
- **網路政策服務**：啟用時外掛也透過 `runtime_services()` 發布
  `network_policy` 服務，供在工具 hook 之外建立連線的元件（例如過濾
  agent）使用。`check(host, port)` 回傳 `None` 表示允許，否則回傳簡短
  的拒絕原因，套用 `network` 與 `network_allowlist`；audit 模式下記錄
  後允許。`mode` 為 `"allow"` 或 `"deny"`。`requires_os_confinement`
  在 `os_enforce=require` 生效時為真，表示繞過 `subprocess_runner` 起的
  process 會逃過它要求的核心約束。每次讀取都跟隨外掛當下的選項。
- **寫入政策服務**：啟用時外掛也發布 `write_policy` 服務，供在工具呼叫
  之外寫入檔案的元件（例如瀏覽器儲存下載）使用。`check(path)` 回傳
  `None` 表示允許，否則回傳簡短的拒絕原因（例如 `fs_write=deny`），
  判斷與寫入工具的路徑參數完全相同：`fs_write`、工作區邊界、`fs_deny`
  與 `fs_write_allow`。相對路徑以 agent 當下的工作資料夾解析（切換工作
  目錄後跟著變）；在沒有 agent 的宿主（例如 MCP 工具伺服器）裡，以外掛
  載入時的目錄解析。audit 模式下記錄後允許；每次呼叫都跟隨外掛當下的選項。
- **衍生的生物**：由帶沙盒的生物衍生出來的生物
  （`group_add_node`）執行同一個沙盒。它以衍生者的
  選項為起點（包括 `locked` 與 `fs_write_allow`），即使自身設定沒有啟用
  沙盒也會被開啟。子生物自身設定裡的項目只能收緊：`fs_read`、
  `fs_write`、`network`、`syscall`、`backend`、`os_enforce` 取兩者中較嚴格
  的一方；`fs_deny` 與 `blocked_tools` 合併；兩份 `network_allowlist` 只保留
  共同的主機（沒有共同主機則關閉網路）；子生物的 `fs_write_allow`
  項目只有在衍生者可寫的位置才保留。衍生者限制寫入
  （`fs_write=workspace`）時，工作資料夾位於其可寫根目錄之外的子生物
  會被拒絕。衍生者的沙盒關閉時不傳遞任何設定。由使用者啟動的生物
  不受影響。
- **持有服務**：外掛在整個生命週期內發布同一組 `network_policy` 與
  `write_policy` 物件，元件可以跨呼叫持有。選項變更立即作用在持有的物件
  上，`enabled: false` 或 `backend: off` 會讓它全部允許。透過外掛管理器
  停用外掛只會停止把物件交給新的工具呼叫：已持有的物件仍按最後的選項
  回答，重新啟用後交出的是同一組物件。使用方可以依
  `kohakuterrarium.modules.sandbox` 的 `NetworkPolicy` 與 `WritePolicy`
  介面標注型別。
- **哪些工具呼叫看得到**：生物與它的 sub-agent 的每次工具呼叫。sub-agent 的每次呼叫也會經過
  生物的 sandbox 檢查。設定在 sub-agent 本身的 sandbox 會加上它自己的規則：它的工具拿到的
  服務在每個面向都取兩者中較嚴的一方。
- **子程序閘門**：外掛透過 `runtime_services()` 發布 `subprocess_runner` 服務。需要啟動子程序的工具（`bash` 等）從 `ToolContext.runtime_services` 取用。交給 `asyncio.create_subprocess_exec` 之前，runner 會拒絕：`syscall=pure` 時的一切啟動、`syscall=fs` 且 `fs_write=deny` 時的一切啟動，以及 `network=deny` 時含有網址或啟動已知網路程式（`curl`、`git`、`pip`、`python`……）的指令。指令在生物資料夾以外的地方執行時，工具會傳入 `workspace=<生物的資料夾>`：不論指令在哪裡執行，可寫範圍都屬於那個資料夾。
- **核心層的寫入限制**（macOS 與 Linux）：runner 啟動每個指令時，讓系統核心限制它與它啟動的所有 process，不論它們做什麼。呼叫 `shutil.rmtree(os.environ["HOME"])` 的腳本會得到 `Operation not permitted`（macOS）或 `Permission denied`（Linux）。`workspace` 允許寫入生物的工作資料夾、系統暫存目錄、使用者快取（`~/.cache`、`~/Library/Caches`、`~/.npm`）、套件執行器的下載資料夾（見[下方](#每條規則管到哪裡)）與 `/dev`；`deny` 只允許 `/dev`；`broad` 全部允許。之後 `fs_deny` 的路徑變成不可寫，它們上層的目錄條目也一樣，所以無法靠改名上層目錄把被拒絕的路徑移走。`fs_write_allow` 的條目重新可寫，所以 `~/.ssh/sockets`（ssh 連線共用）或 `~/.config/gcloud` 這種小範圍的例外，在上層被拒絕時仍然有效。`fs_write=workspace` 時，`write` / `edit` 的檢查接受相同的目錄。
  - **macOS** 在 `sandbox-exec` 下以 Seatbelt 設定檔執行指令。會在沙盒外執行工作的啟動器（`open`、`osascript`、`launchctl` 與 LaunchServices / Apple Events 服務）會被拒絕；連到 Docker（Desktop、Colima、OrbStack）、Podman、GNU screen、tmux（包括 `TMUX_TMPDIR`）與 iTerm2 控制 socket 的連線也一樣，因為它們會執行不受限制的指令。這是一份拒絕清單：其他本機 unix socket 仍連得到，因為預設全部拒絕也會切斷 DNS（`mDNSResponder`）與 `ssh-agent`。
  - **Linux** 使用 Landlock（核心 5.13 以上並啟用 Landlock，Ubuntu、Debian、Fedora 與 Arch 的現行核心都是；不需要 root 或額外套件），由一個在指令之前啟動的小程式套用。Landlock 只能授予權限，所以可寫目錄裡的 `fs_deny` 路徑，是改為授予它旁邊的條目來排除的。因此，被拒絕路徑的上層目錄裡不能直接建立新的東西（`fs_write=broad` 加上預設的拒絕清單時，這包括家目錄本身），而且可寫目錄與 `fs_write_allow` 的路徑在指令啟動時必須存在。指令帶著 `no_new_privs` 執行，所以 `sudo` 等 setuid 程式無法取得權限。`truncate(2)` 從核心 6.2（Landlock ABI 3）起受限制；5.19（ABI 2）之前，跨目錄的改名或連結一律被拒絕。Landlock 不管 metadata，所以對使用者擁有的檔案仍可執行 `chmod`、`chown` 與修改擴充屬性（內容與目錄條目仍受保護）。Linux 上不拒絕啟動器與控制 socket：指令仍能透過 socket 使用 `systemd-run --user`、Docker 或 tmux。

  核心不限制讀取與網路，所以密鑰仍讀得到。指令會取得伺服器的全部環境變數（包括 API 金鑰）與系統的暫存目錄。這項限制針對意外的損害（弄錯目標的 `rmtree`、不該有的 `open`）；它不是防止程式刻意逃脫的邊界，例如提交 launchd 或 systemd 工作，或用 `ssh localhost` 再登入一次。那樣啟動的工作不受限制；不可信任的程式請用另一個使用者或在虛擬機裡執行。共用的 `/tmp` 仍可寫，所以生物仍可能損壞其他 process 放在那裡的暫存檔；在工作區裡建立的硬連結也能用來寫入原檔。agent 連得到本機 API，所以請設定 `locked: true`，讓它無法關掉沙盒。指令在自己的 process 群組裡執行，逾時或取消會結束整棵 process 樹。其他平台（Windows）在 `auto` 下不受限制地執行；要改成拒絕，用 `require`。
- **`backend=audit`**：違規會透過 agent logger 記錄而不拋出。適合
  在新 workload 上做第一輪發現。
- **熱重設**：呼叫外掛的 `refresh_options()` 會重建內部能力結構；
  隨後的 `pre_tool_execute` 呼叫看到的就是新政策，不用重啟。

### 每條規則管到哪裡

生物碰到檔案、主機或程式的每一種途徑，以及由什麼決定。「指令規則」指關於程式的規則：`syscall`、`fs_write=deny` 搭配 `syscall=fs`，以及 `network=deny` 時含有網址或已知網路程式的指令。

| 途徑 | 檔案 | 網路 | 程式 |
|---|---|---|---|
| 檔案與 notebook 工具、`grep`、`glob`、`tree` | 路徑 | – | – |
| `bash`、`python` | 寫入的內容（核心能限制時） | 指令規則；macOS 上還有 `host_api` | 指令規則 |
| `web_fetch`、`web_search`、`browser_*`、圖片與影片工具 | 送出或存下的檔案 | 每個主機 | – |
| `ask`（展示的檔案）、`group_add_node`（以資料夾當設定）、Gems 送出的檔案 | 路徑 | – | – |
| 有自己桌面的電腦（Docker、WSL、Android） | Docker 與 WSL 的專案資料夾：`fs_read`、`fs_write`、`fs_deny` | `network`；`open` 步驟裡的網址 | `run` 與 `open`：指令規則 |
| 使用這台電腦的電腦（Windows、Mac、第二個座位、Linux 第二個螢幕） | `open` 步驟裡的檔案；核心能限制時，Mac 上 `run` 寫入的內容，以及 Linux 上的一切寫入 | `network=deny` 時這個地方不會開；步驟裡的網址 | `run` 與 `open`：指令規則 |
| MCP 伺服器 | 程式寫入的內容（核心能限制時；`uvx`、`npx` 等套件執行器的快取是開放的）；`file://` 資源 | 網址、重新導向與登入 | 指令規則 |
| 套件的工具 | 它們宣告的：`path_arguments`、`touches` | `url_arguments`、`network_hosts`、`network_access`、`touches` | `subprocess_runner`、`touches` |
| sub-agent | 以上全部，依生物的規則與它自己的 sandbox，取較嚴的一方 | 相同 | 相同 |
| 衍生的生物 | 以上全部，見「衍生的生物」 | 相同 | 相同 |
| 外面的 agent（Claude Code、Codex 等） | 它們自己工具的路徑 | 它們自己工具的網址；指令規則 | 指令規則，執行前檢查 |

能碰到的範圍改變時，桌面會重新啟動：裡面的程式會結束，生物也會被告知。MCP 伺服器的程式沿用啟動時的規則，但每次呼叫都會重新檢查；工作資料夾改變、而且核心限制著它時，它會重新啟動。`os_enforce=require` 時，無法限制程式寫入的地方（Windows、Mac、第二個座位）不會開。

**套件執行器。**大多數 MCP 伺服器用 `npx` 或 `uvx` 啟動，會先下載。`fs_write=workspace` 時這些資料夾保持可寫；Landlock 無法開放不存在的資料夾，所以 KT 會替已安裝的程式建立缺少的：

| 程式 | 資料夾 |
|---|---|
| `uv`、`uvx` | `~/.cache/uv`、`~/.local/share/uv/python`、檔案 `~/.local/share/uv/tools/.lock`；或 `UV_CACHE_DIR`、`UV_PYTHON_INSTALL_DIR`、`UV_TOOL_DIR` |
| `npm`、`npx` | `~/.npm`，或 `npm_config_cache` |
| `pip` | `~/.cache/pip`，或 `PIP_CACHE_DIR` |
| `pnpm` | `~/.cache/pnpm`、`~/.local/share/pnpm/store`、`~/Library/pnpm/store` |
| `yarn`、`bun`、`deno` | `~/.cache/yarn`、`~/.bun/install/cache`、`~/.cache/deno`；或 `YARN_CACHE_FOLDER`、`BUN_INSTALL_CACHE_DIR`、`DENO_DIR` |

你自己用 `uv tool install` 裝的工具不開放。`fs_write=deny` 時快取也不開放，必須先下載的伺服器就不會啟動。

**沒有規則管得到的。**sandbox 開著時，設定頁會在開關下方列出：指令能做什麼、是不是每個檔案都能讀、每個主機都能連，直接寫出來，其餘收在摺疊裡；看某隻生物時會列出它自己的工具、外掛與伺服器的名字：

- 指令讀了哪些檔案，以及除了寫在指令裡的網址以外連到哪些主機；
- 在 Windows 上，以及 `os_enforce=off` 時，指令寫了什麼；
- 什麼都沒宣告的套件工具，以及所有套件外掛：它們的程式碼在 KohakuTerrarium 裡面執行；
- MCP 伺服器自己讀了什麼、連到哪裡，以及它的工具參數裡的路徑；
- 在螢幕上的程式裡點擊和按鍵做了什麼；允許清單與 `host_api` 在桌面裡面不起作用，只有 `network=deny` 會關掉它的網路；
- 模型供應商在自己的電腦上執行的工具；
- 外面的 agent 執行的指令會先檢查，但沒有核心規則限制它；
- 回答裡的連結與圖片，由你的瀏覽器在你看的時候載入。

桌面啟動時還不存在的路徑，在裡面不會被遮住。

### 設定範例

```yaml
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com", "github.com"]
      fs_deny: ["~/.ssh", "$HOME/.aws"]
```

```yaml
# audit-only 模式做安全推行
plugins:
  - name: sandbox
    options:
      profile: SHELL
      backend: audit
```

```yaml
# 純計算，零 I/O
plugins:
  - name: sandbox
    options:
      profile: PURE
      blocked_tools: ["web_fetch", "web_search", "bash"]
```

對 `glob`，讀取規則以工具自己的方式解析並檢查實際的 `path`（預設 `.`），包括本機檔案 URI。樣式開頭的字面部分以那個目錄為準解析。強制模式會拒絕絕對路徑樣式，以及萬用字元之後的上層穿越；請改用明確而允許的 `path`。audit 模式只記錄違規，off 模式略過這些檢查。這些參數檢查不處理遞迴的符號連結，也不提供作業系統層的 process 隔離。

## `budget`

多軸預算記帳與強制。
實作：`src/kohakuterrarium/builtins/plugins/budget/plugin.py`。

### Options

| Option | 類型 | 預設 | 用途 |
|--------|------|------|------|
| `turn_budget` | `[soft, hard]` ints 或 null | null | LLM 輪次數上限。soft = 警告；hard = 阻擋。hard 為 `0` 時不阻擋，每 `soft` 個輪次再警告一次；其他軸也一樣。 |
| `tool_call_budget` | `[soft, hard]` ints 或 null | null | 總工具呼叫數上限。 |
| `walltime_budget` | `[soft, hard]` 秒 或 null | null | 模型呼叫所花秒數的上限；不含工具與等待審批的時間。 |
| `cost_budget` | `{soft, hard}` 或 `[soft, hard]` 美元，或 null | null | 這隻生物的對話可以花的錢，含 sub-agent、`/btw`、壓縮和它生出的生物。到 hard 時大家的這一輪都結束。 |

到達一個軸的 soft 時，模型會在最新的訊息旁邊讀到提醒。到達 hard 之後，每個工具呼叫和 sub-agent 都會被拒絕，訊息會說是哪個軸；模型就用手上有的東西回答，它仍然可以被詢問。同一個回答裡的呼叫是一起開始的，所以只要第一個還有額度，就會全部執行。

`cost_budget` 涵蓋這隻生物底下的所有生物：它生出的，以及那些生物再生出的，不論在哪台電腦上；具有特權的生物各算各的。芽體不算在原本那隻那裡：它自己也有這個上限，從零開始算。被移除的生物花的錢留給接手它孩子的那一隻。每隻被涵蓋的生物都會在系統提示裡讀到自己受誰的上限約束。

到達 hard 時，大家的這一輪都在下一次請求之前結束，執行中的 sub-agent 也一樣。設了上限的生物說一次花了多少，自己和其他生物分開寫，並列出花最多的是誰；其他生物各有一行指出是誰的上限，它們的創造者不會收到失敗的消息。使用者可以讓大家繼續：那一行下面的按鈕、ktui 裡的 `alt+m` 或 `/more` 會把兩個數字各加上 `hard`，直到高過已花的錢，被這個上限停下的生物也都接著做。其中有自己的上限也到了的，會一起提高。這會隨對話保存，直到 `cost_budget` 改變。在那之前，每則新訊息都會同樣停下。分叉出來的對話裡，這隻生物和它的團隊都從零開始算，也不帶走多准許的部分。

### 狀態

用量屬於執行中的外掛實例。修改上限會保留已計入的用量，並為改動的軸重新計算警告；沒有改動的軸保留待發的警告。停用一個軸再啟用時，先前的計數還在，但停用期間的工作不計入。這些計數不隨 process 結束或對話恢復保存。

金額不在這裡計數：它是 KT 自己對對話的記錄，見[費用](../guides/cost.md)，所以之後再繼續時仍然正確，也包含設上限之前花的錢。不知道價格的或由訂閱支付的不在其中；對話裡的一行、設定和面板會說明。sub-agent 裡的那份外掛把 `cost_budget` 留給它的生物。

### 範例

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
      cost_budget: {soft: 4.0, hard: 5.0}
```

要停止一直失敗的同一個工具呼叫，請見 [`repeat_guard`](#repeat_guard)。

## `repeat_guard`

阻止模型反覆發出一直失敗的同一個工具呼叫，並結束反覆發出被拒絕呼叫的輪次。預設開啟。
實作：`src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`。

### Options

| Option | 類型 | 預設 | 用途 |
|--------|------|------|------|
| `repeat_failures` | int ≥ 0 | 3 | 同一個呼叫以相同參數、相同錯誤連續失敗這麼多次後，阻擋下一次相同呼叫。`0` 表示關閉這項阻擋。 |
| `repeat_refusals` | int ≥ 0 | 10 | 同一個呼叫被拒絕這麼多次、且其間沒有任何成功的呼叫時，結束那一輪。`0` 表示永不結束。 |

### 行為

- **相同呼叫**：工具名加上參數，以正規化 JSON 比較（鍵的順序不影響）。
  忽略呼叫控制參數 `run_in_background` 與舊的 `allow_concurrent`。
- **失敗**：工具結果帶有錯誤或非零 exit code。只有當錯誤與輸出都和該呼叫上一次
  失敗相同時才累加；不同的失敗會把計數重設為 1。輸出每次都不同的指令
  （例如會印出耗時的測試）因此不會達到上限。
- **重設**：同一呼叫成功會結束它的計數，其他呼叫不影響它。新輪次開始時清空
  全部計數：使用者訊息、頻道訊息、計時器，或任何不是背景工具 / sub-agent
  結果的事件。不會跨使用者輪次阻擋。
- **阻擋**：達到 `repeat_failures` 次相同失敗後，下一次相同呼叫不會執行，
  模型收到以下工具結果：

  ```text
  This exact call to image_gen failed 3 times in a row with the same arguments: <上一次錯誤的第一行>. Change the arguments or take another approach; repeating it will fail the same way.
  ```

  同一輪內之後的相同呼叫都得到同樣的結果；被阻擋的呼叫不增加計數。
  改變任何一個參數的呼叫照常執行。
- **範圍**：計數屬於外掛實例。每個 agent、每次 sub-agent 執行都有自己的實例，
  共用同一個工具也不會互相影響。被其他外掛（`sandbox`、`budget`、`permgate`）
  阻擋的呼叫沒有執行，不算失敗，而算拒絕；`sandbox`
  在 `bash` 內部拒絕啟動的指令則兩者都算。計數不隨對話保存。
- **拒絕**：沒有執行的工具或 sub-agent 呼叫：被外掛阻擋（包含本外掛）、工具不存在或已
  關閉，或 sub-agent 無法啟動。拒絕按呼叫分別計數：兩個被拒絕的呼叫交替出現時，各自都會
  達到上限；使用者拒絕多個不同的請求則不會結束輪次。任何成功的呼叫、每個新輪次都會把
  全部計數歸零；執行了但失敗的呼叫不會。
- **結束輪次**：達到 `repeat_refusals` 時不再請求模型。使用者會看到
  `Stopped: the same call was refused 10 times (bash): ` 和拒絕的原因，`agent.run()` 回傳
  `status == "stopped"` 的結果，agent 等待下一個輸入。模型會連同該輸入一起讀到被拒絕的
  結果。sub-agent 會結束該次執行，父 agent 會讀到原因。`/persistent` 會暫停到使用者的
  下一則訊息。
- **不涵蓋**：每次都改變參數的模型（請設定 `max_iterations`），以及迴圈在
  外部程式中執行的 agent。

### 範例

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 表示關閉這項阻擋
      repeat_refusals: 20  # 0 表示永不結束那一輪；`enabled: false` 移除外掛
```

## `persistent`

Persistent 模式：agent 會跨輪持續處理任務直到完成，而不是每次回覆後就停下。
外掛本身預設開啟；模式要等使用者下指令才會啟動。
實作：`src/kohakuterrarium/builtins/plugins/persistent/`。

### 指令

| 指令 | 作用 |
|------|------|
| `/persistent on` | 對目前聚焦的生物開啟模式。 |
| `/persistent off` | 關閉模式，並清除所有待觸發的喚醒。 |
| `/persistent` 或 `/persistent status` | 顯示是否開啟、是否暫停，以及目前排了什麼。 |

模式沒有選項，沒有時間上限，也沒有輪次上限。只作用在收到指令的那個
生物，並隨對話一起保存。

### 行為

- **關閉時**：不增加提示詞，`wake_later` 對模型隱藏。
- **開啟時**：系統提示詞多出 `## Persistent mode` 段落，模型可以用
  `wake_later(seconds, note)` 替自己排一次性喚醒，可同時排多個。
- **喚醒**：到期時開啟一個新輪次。不會打斷進行中的輪次，而是等它結束。
  使用者發訊息不會取消待觸發的喚醒。
- **執行期提示**：每次喚醒訊息都會寫出現在時間、模式已開啟多久、距離上一輪
  結束多久、所有待觸發的喚醒，以及每個執行中的背景工作與其已執行時間。
  context 壓縮之後，同樣的狀態會被釘選在 context 開頭。
- **保底喚醒**：一輪結束時若還有背景工作在跑，且沒有排任何喚醒，外掛會在
  30 分鐘後喚醒 agent，請它確認工作仍有進展。間隔固定。不會自動停掉任何東西，
  由 agent 判斷。
- **完成確認**：一輪結束時若沒有排喚醒，也沒有背景工作，會問 agent 一次任務
  是否完成。它沒有呼叫工具就回答，之後就不再排任何東西，直到下一輪。
  它繼續做事的話，那段工作結束時會再問一次。
- **中斷**：中斷 agent 會暫停模式，外掛結束的輪次也一樣（見 [`repeat_guard`](#repeat_guard)）。待觸發的喚醒會保留，但在使用者下一則訊息
  之前不會觸發；下一則訊息會恢復模式。這與 [Drive 與 /goal](../guides/goal.md) 的規則相同。
- **恢復**：恢復之後模式維持原狀。對話關閉期間到期的喚醒，會在 agent
  開始執行後觸發，訊息中會寫明逾期多久。

### 範例

```yaml
plugins:
  - name: persistent
    enabled: false   # 這個 creature 不提供該指令與工具
```

## `compact.auto`

在 LLM token 用量越過 compact manager 設定的門檻時，提前觸發背景 context 壓縮。
實作：`src/kohakuterrarium/builtins/plugins/compact/auto.py`。

### 設定

這個外掛沒有外掛專屬 options。請透過 host 的
[`compact:` 設定區塊](configuration.md#壓縮)設定 manager；SubAgent 的行內
寫法見 [SubAgent 指南](../guides/sub-agents.md#額度和壓縮)。

### 行為

每一次 LLM 呼叫之後，`post_llm_call` 都會拿 token 用量和門檻比較。如
果超過，就呼叫 `context.compact_manager.trigger_compact()` 排程非同
步壓縮：控制器繼續跑，summariser 在背景工作，切換發生在輪次之
間。見
[非阻塞壓縮](../concepts/impl-notes/non-blocking-compaction.md)。

對主 agent 而言，關閉 `compact.auto` 只會移除這個提前觸發 hook；工具結果
回傳後和 turn 結束時的核心延後檢查仍然保留。SubAgent 沒有獨立的延後
host-loop 檢查，因此仍需 `compact.auto` 才能自動壓縮。兩種情況下，
`compact.enabled: false` 都會關閉自動觸發；主 agent 上明確執行的
`/compact` 仍然可用。

### Pack 別名

`auto-compact` 是一個內建 pack，展開為單一帶預設 options 的
`compact.auto` 啟用。只要功能開啟就可以的 config 可以使用
`default_plugins: ["auto-compact"]`。

## `permgate`

互動式使用者核准工具呼叫。agent 在 output bus 上發出確認事件、等使用
者回覆，再依答案進行或終止。
實作：`src/kohakuterrarium/builtins/plugins/permgate/plugin.py`。
新安裝會為有人看著的對話開啟它；見[改東西前先詢問](../guides/asking-before-changes.md)。

### Options

| Option | 類型 | 預設 | 用途 |
|--------|------|------|------|
| `gated_tools` | list[str] | `[]` | 需要核准的工具。空清單 = 每個工具；`"*"` 也符合每個工具。`ask` 本身就是在問使用者，只有寫出名稱時才需要核准。 |
| `allowlist` | list[str] | `[]` | 永遠不需要核准的工具，即使也列在 `gated_tools` 中。 |
| `skip_unchanging` | bool | `false` | 不詢問不改動任何東西的呼叫（工具類別上的 `changes_nothing`，或單次呼叫的 `only_reads(args)`）：讀取、搜尋、筆記、訊息、只是給你看的內容（`canvas`），以及隊伍裡誰聽得到誰（`group_channel`、`group_wire`）。加入生物仍會詢問。寫在 `gated_tools` 裡的工具照樣詢問。 `mcp_call` 以伺服器說的為準（`readOnlyHint`）。 |
| `timeout_s` | float | null | 等待使用者的秒數；null = 一直等。逾時沒有回應就拒絕。 |
| `surface` | `modal` / `chat` | `modal` | 核准提示出現的位置。 |

### 行為

`pre_tool_execute` 在設定的 `surface` 上發出可互動的 `confirm` 輸出
事件，然後等待回覆。內容寫明工具（`tool`）、提問的 sub-agent（`subagent`，生物本身時為空）、執行的資料夾（`cwd`）與每一個
參數：`detail` 是文字，`args` 是 `{name, value}` 的清單；值是物件清單時
（例如 `multi_edit` 的 `edits`）另有 `items`，每個物件各一份同樣的清單。看不見的字元與控制
字元會寫成跳脫序列。超過 64 KB 的值會截斷：該項帶有 `truncated: true` 與
`size`（整個值的位元組數），`detail` 在那個值的最後一行寫明，整份內容的
`truncated` 也為 true。選項為 `allow_once`、
`allow_session`（「這段對話都允許」）、`deny` 與 `never_ask`（「全部允許，之後不再問」）。
`allow_session` 讓整個對話不再詢問該工具：其中每隻生物與 sub-agent 都算，恢復後也一樣，它們已經在問的也會放行。
內容裡的 `always` 說明它涵蓋什麼：該工具本身，或工具的 `allowed_as` 樣式，例如每個瀏覽器工具都是 `browser_*`。
`never_ask` 讓[整個 KT](../guides/asking-before-changes.md) 不再詢問。其他任何結果（拒絕、取消、
`timeout_s` 內沒有回應、bus 錯誤）都會拋 `PluginBlockError`，讓 agent
把它當成普通工具失敗處理。

例外只有一種：外掛沒有可以顯示提示的宿主 agent 時，受管的呼叫會不經詢問
直接放行。這發生在它的 `on_load` 執行之前，以及不帶 agent 載入外掛的宿主
（例如 MCP 工具伺服器）裡。

sub-agent 遵循父 agent 的把關：問題在父 agent 的輸出上出現，並寫明是哪個 sub-agent。
父 agent 沒有 output router 時會拒絕該呼叫。見
[父 agent 的策略](../guides/sub-agents.md#父-agent-的策略)。

由帶 permgate 的生物衍生出來的生物（`group_add_node`）也執行 permgate，它再衍生的也一樣。它以衍生當下衍生者的
選項為起點，即使自身設定沒有啟用 permgate。自身設定只能更嚴格：只有兩邊都放行
的工具才不詢問，`timeout_s` 取較短的一方。「這段對話都允許」屬於對話，對它同樣有效。問題出現在
衍生的生物自己的輸出上，生物清單會顯示它在等待。沒有人能回答時，呼叫
會等到 `timeout_s` 到時為止。沒有 permgate 的衍生者不傳遞任何設定。由使用者啟動的
生物不受影響。

使用者在一隻生物上打開或關掉它時，它把這記成使用者為這隻生物和它衍生的生物所做的選擇：打開時，整個 KT 都不問它也會問，
直到你再次選擇都不問；關掉時，正在詢問的呼叫也會放行。見[單一生物](../guides/asking-before-changes.md#單一生物)。

網頁 UI 與 TUI 把核准渲染成輸出流上的行內提示詞；CLI 也透過同一個
output bus 出場，並經由 input loop 回覆。沒有使用者介面的無頭部署應該
關掉 permgate 或設 `timeout_s`，讓沒人回應的呼叫被拒絕，而不是一直等。模型會被告知當時沒有人能回答。
一輪在等待回答時因自己的 `timeout` 結束，`TurnResult.error` 與 `TurnTimeoutError`
會寫出那個沒人回答的問題。

### 範例

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.apps`

加入 `canvas` 工具：agent 在網頁介面的 canvas 上製作網頁（互動的 HTML）、文件、程式碼與圖片，每次修改都是一個版本。行內 UI 不夠用時，用網頁這個整頁的方式。工具、它的指引與它在 `## Presenting your answer` 裡的部分，只有在連著的 client 畫得出 `kt.app` 時模型才看得到；在 `tools:` 裡寫一個 `canvas` 項目，工具就在每個 client 都保留，沒寫的選項沿用這裡的。實作：`src/kohakuterrarium/builtins/plugins/apps/plugin.py` 與 `src/kohakuterrarium/builtins/tools/canvas/tool.py`。

### Options

| Option | 類型 | 預設 | 用途 |
|---|---|---|---|
| `allowed_hosts` | str / list[str] | `common` | 網頁可以從哪些主機載入腳本、樣式、字型與圖片：預設集名稱（`common`、`fonts`、`tailwind`）與主機名稱。`[]` = 沒有。資料只能向使用者在網頁上方允許的主機請求。 |
| `default_surface` | `canvas` / `chat` | `canvas` | 新的網頁在哪裡打開。 |
| `max_document_kb` | int | 256 | 網頁、文件或程式碼的大小上限。 |

### 範例

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: [fonts, cdn.jsdelivr.net]
```

橋接、沙盒與壓縮時的行為見[聊天小工具](../guides/chat-widgets.md)。

## `ui.declarative`

行內 UI：模型在一般回答裡用 `<ui>` 區塊寫出 `kt.ui` 元件（表格、圖表、示意圖、資料、分頁、輸入、按鈕）。實作：`src/kohakuterrarium/builtins/plugins/ui_declarative/` 與 `src/kohakuterrarium/builtins/kt_ui/markup/`。

### 行為

- 連著的 client 回報 `kt.ui` 時（送出 `client_hello` 後的網頁介面、Rich CLI 與 TUI），外掛在 `## Presenting your answer` 加入行內元件的部分：各元件何時使用、寫法、常用元件的屬性與一個範例。較少用的元件（`accordion`、`timeline`、`tree`、`gallery`、`quiz`、`timer`、`html`……）只用一行列出名稱；`info("ui:<name>")` 回傳它們的屬性與範例。模型不能呼叫 `info` 時，每個元件都會完整寫出。無頭的生物不會得到這個部分。
- 區塊的讀法很寬容，一個錯誤只影響它所在的部分（見[區塊可以怎麼寫](../guides/chat-widgets.md#區塊可以怎麼寫)）。有部分沒有送達使用者，或區塊沒有 `</ui>` 時，下一次模型請求會帶一則註記說明，並附上相關元件的屬性（與一個範例）。
- 按鈕或表單的 `send` 會把文字作為使用者的下一則訊息送出。

這個外掛沒有選項（舊的 `default_surface` 選項會被接受並忽略）。見[聊天小工具指南](../guides/chat-widgets.md#行內-ui)。

### 範例

```yaml
plugins:
  - name: ui.declarative
```

## `ui.view`

提供 `adjust_view` 工具：agent 對送出訊息的那個 web UI 視窗中的某個檢視提出修改，例如在 Trace 分頁上「只顯示錯誤」。使用者在該視窗套用之前什麼都不會改變；工具回傳實際發生的結果。只有在已連線的 client 會渲染 `kt.view` 時，模型才看得到這個工具及其說明。實作：`src/kohakuterrarium/builtins/plugins/view/plugin.py` 與 `src/kohakuterrarium/builtins/tools/view/adjust.py`。

此外掛**預設關閉**。在 `plugins:` 中加一項，或在聊天輸入 `/plugin enable ui.view`。

### Options

| Option | 類型 | 預設 | 用途 |
|---|---|---|---|
| `timeout_s` | float | 120 | 一個提議等待使用者的秒數，限制在 5-600 秒之間。不是數字的值會讓載入失敗。 |

### 行為

- 工具先列出視窗顯示的檢視（最多等 5 秒回答），再針對列出的 revision 提出一項絕對值修改。
- 只有在目前這一輪送出過訊息的視窗會在對應檢視旁顯示提議，附「套用」與「取消」。連線到同一隻生物的其他視窗什麼都不顯示。
- 模型得到一個結果：`applied`（附檢視現在的狀態）、`unchanged`、`cancelled`、`stale`（列出之後檢視已改變）、`unavailable`、`invalid`，或無人及時回答時的 `expired`。
- 文字輸出（Rich CLI、TUI）對一個提議印出一行，對列出檢視不印任何內容。

### 已知限制

- 第一版只支援一個檢視：Trace 分頁的「只顯示錯誤」篩選。Trace 檢視只有在分割版面、或使用者切到 inspector 之後才會與聊天並排；沒有開啟 Trace 檢視時清單為空。
- 兩個視窗的輸入併入同一輪時，兩個視窗都擁有該提議；先回答的生效。
- 重新生成與編輯開啟的輪次沒有新訊息，工具在那裡回答 `unavailable`。
- 生物不會得知使用者的「復原」；它的下一個提議會以 `stale` 回答並附上目前狀態。
- 連線到同一隻生物的視窗彼此信任。發起請求的視窗由 client 辨識，伺服器並不強制，所以其他已連線的 client 也可能回答列出或提議。
- 只要有任何已連線的 client 會繪製 `kt.view`，工具就會提供。從不繪製它的 client（終端機）送出的訊息，會在 5 秒的列出等待後得到 "no window answered"。
- 列出、提議與回覆像其他 widget 一樣記錄在對話中。不保留的是之後再套用某個提議的方式：重播的提議會被隱藏，也無法回答。

### 範例

```yaml
plugins:
  - name: ui.view
    options:
      timeout_s: 60
```

## `computer`

每隻生物自己的桌面，附 `computer_look` 與 `computer_do`。外掛對所有生物都是開的，但在**設定 >
電腦和瀏覽器**開啟一個地方之前什麼都不顯示。
列出外掛的地方把它和 [`browser`](#browser) 顯示成一項「電腦和瀏覽器」，裡面各有一個開關。

| 選項 | 預設 | 說明 |
| --- | --- | --- |
| `places` | `[]` | 只給這隻生物的地方：`linux.docker`、`linux.wsl`、`linux.direct`、`android`、`windows.background`、`windows.seat`、`macos.background`。空的就用設定裡的。 |

slash 指令 `/computer` 列出保留的桌面，`/computer reset` 讓這隻生物的桌面重新開始，
`/computer delete <id>` 刪除一個。請見[指南](../guides/computer-use.md)。

## `browser`

每隻生物一個互動式 Chromium，由六個工具驅動（`browser_navigate`、
`browser_snapshot`、`browser_act`、`browser_screenshot`、`browser_tabs`、
`browser_eval`；見[內建項目](builtins.md#browser)）。外掛提供這些工具、擁有瀏覽器
對話（與生物的 sub-agent 共用），並在生物停止、外掛卸載或在執行期間被停用時關閉它。
所有生物都有這個外掛，在**設定 > 電腦和瀏覽器**開啟瀏覽器後才看得到；見
[瀏覽器](../guides/browser.md#開啟)。
實作：`src/kohakuterrarium/builtins/plugins/browser/plugin.py`；執行期在
`src/kohakuterrarium/browser/`。

### Options

| Option | 類型 | 預設 | 用途 |
|--------|------|------|------|
| `use` | enum | `settings` | `settings`、`on` 或 `off`：這隻生物有沒有瀏覽器。 |
| `fresh` | bool | false | 使用自己的瀏覽器，每次啟動都是空的，沒有保留的登入。 |
| `headless` | bool | true | 不開視窗執行。 |
| `channel` | str | null | 已安裝的瀏覽器頻道，例如 `chrome` 或 `msedge`。 |
| `executable_path` | str | null | Chromium 系瀏覽器的路徑。 |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | 頁面尺寸（CSS 像素；寬 320–7680，高 200–4320）。 |
| `profile_dir` | str | null | 只給這隻生物用的設定檔目錄；null = 共用、會保留的那一份。 |
| `allow_hosts` | list[str] | `[]` | 非空時，頁面只能連到這些主機。樣式：`host`、`*.host`、`host:port`、`[v6]:port`。 |
| `block_hosts` | list[str] | `[]` | 頁面永遠不能連到的主機；最先檢查。這裡的 IP 位址也會擋下解析到它的主機名稱。 |
| `allow_loopback` | bool | true | 允許 loopback 位址（本機開發伺服器）。 |
| `allow_private` | bool | true | 允許私有、電信級 NAT 與 IPv6 unique-local 位址。 |
| `allow_host_api` | bool | true | 允許本機上的 KohakuTerrarium 伺服器（API、多節點、MCP）。 |
| `secrets` | dict | `{}` | 密鑰名稱，各自對應 `{env: VAR_NAME, origins: [...]}`（非空的 `scheme://host[:port]` 清單），供 `type` 動作使用；只會輸入到這些來源，值會從結果中遮蔽。 |
| `nav_timeout_s` | float | 30 | 導覽逾時秒數。 |
| `action_timeout_s` | float | 5 | 每個動作的逾時秒數；`browser_act` 的一個動作超過 60 秒算卡住，若（此值 + 10 秒）的三倍更長則取後者。 |
| `snapshot_max_chars` | int | 20000 | 快照長度上限（1000–1000000）。 |
| `idle_close_s` | float | 600 | 閒置這麼多秒後關閉瀏覽器；下一次呼叫會啟動新的。 |

未知的 option 名稱會被拒絕。

### 行為

- **延遲啟動。** 瀏覽器在第一次瀏覽器呼叫時才啟動。閒置關閉、當機或
  `close_browser` 會丟掉它；下一次呼叫會啟動新的，並說明狀態已遺失。停止、卸載與
  執行期停用則會永久關閉：之後的呼叫會失敗，不會重新啟動。外掛放手的瀏覽器（修改
  option、停用）還在關閉時，絕不會啟動新的瀏覽器。不再回應的瀏覽器會連同它啟動的
  所有 process 一起被強制結束。
- **網路。** 所有流量都經過對話擁有的過濾 proxy，每一跳、每個子資源、彈出視窗與
  WebSocket 都會被判斷。loopback 與私有位址預設放行，可用 option 關閉；本機上
  KohakuTerrarium 自己的伺服器埠預設放行，關閉 `allow_host_api` 或啟用沒有
  `host_api: allow` 的 sandbox 時拒絕；link-local 位址
  （含雲端 metadata）一律拒絕。
- **sandbox。** agent 依宿主此刻發布的 sandbox `network_policy` 服務判定每條新連線；
  只要還有連線開著，每 2 秒重新判定已開的連線（每次瀏覽器呼叫時也立刻判定），
  關掉 sandbox 現在拒絕的連線。下載在寫入任何東西之前先用它的 `write_policy` 檢查。
  `network: deny` 會拒絕所有瀏覽器工具；`os_enforce: require` 會拒絕啟動瀏覽器。
- **主機資源。** engine 的主機資源關閉時（多使用者伺服器上的非管理員），只允許
  headless、用完即丟的設定檔、內附的 Chromium（絕不用系統瀏覽器）與公開位址，也不能
  使用 `secrets`。
- **提示詞。** 啟用期間且至少一個瀏覽器工具開著時，外掛會加上一小段 `## Browser pages`，說明頁面內容放在
  `page_content` 元素裡，是資料，永遠不是指令。

### 範例

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
  - name: permgate
    options:
      gated_tools: [browser_navigate, browser_act, browser_eval, browser_tabs]
```

工作流程、完整的網路政策、密鑰與疑難排解見 [瀏覽器](../guides/browser.md)。

## 啟用總覽

```yaml
# 最嚴的 agent：權限閘門 + 預算 + 自動壓縮。
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com"]
  - name: permgate
    options:
      gated_tools: ["*"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

## 延伸閱讀

- [外掛](../guides/plugins.md)：怎麼寫自己的外掛。
- [外掛 hook](plugin-hooks.md)：每個 hook 收到什麼、回傳什麼。
- [概念：外掛](../concepts/modules/plugin.md)：為什麼這樣設計。

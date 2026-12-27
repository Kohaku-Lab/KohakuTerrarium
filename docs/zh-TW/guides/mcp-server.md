---
title: MCP 伺服器
summary: 用一個 MCP endpoint 註冊多個工作區、讓外部 client 連進來、管理工具任務，需要時再開本機生物或 sub-agent 委派。
tags:
  - guides
  - mcp
  - deployment
---

# MCP 伺服器

MCP 伺服器讓外部 MCP client 使用這台電腦上已註冊工作區裡的 KT 能力。client 可以直接呼叫檔案和指令工具，需要時也能把任務委派給本機生物或一次性 sub-agent。只用直接工具時不會建生物，也不啟動本機模型。

`kt mcp-serve` 在每個 KT 設定環境裡管一個**統一 endpoint**：一個背景 process、一個有驗證的 Streamable HTTP endpoint，以及選用的託管 ngrok 或 Cloudflare tunnel。你在這個 endpoint 上註冊一個或多個工作區，client 用 `workspace_id` 選要操作哪個資料夾。這一頁講的是「讓外部 client 呼叫 KT」；要讓生物呼叫別的 MCP 伺服器，看 [MCP client 設定](mcp.md)。

> **開放前先確認權限範圍。** 預設工具包含寫檔和跑指令；工作區只是預設的執行資料夾，**不是沙盒**。完整的連線 URL 含存取密鑰，拿到的人能用這個 endpoint 上**全部已註冊的工作區**，請當密碼保管。詳情見[存取與隔離邊界](#存取與隔離邊界)。

要從網頁版 ChatGPT 用這台電腦，照[連接 ChatGPT](#連接-chatgpt) 做就好。其他第一次使用的情況從[首次連線設定](#首次連線設定)開始。已經連上的話，直接看[註冊與管理工作區](#註冊與管理工作區)、[呼叫工具與管理任務](#呼叫工具與管理任務)、[自訂直接工具與外掛](#自訂直接工具與外掛)或[委派給本機生物或 sub-agent](#委派給本機生物或-sub-agent)。從舊版「每個工作區一個 endpoint」升級時看[從舊版依工作區 endpoint 遷移](#從舊版依工作區-endpoint-遷移)；連線或執行不正常看[疑難排解](#疑難排解)。

## 在哪裡設定

網頁上用按鈕就能做到同樣的事，而且每個 agent 各自登入：[讓 agent 使用這台電腦](use-from-outside.md#讓-agent-使用這台電腦)。反過來，讓生物呼叫 MCP 伺服器的工具，見 [MCP](mcp.md)。

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 為目前的目錄開啟臨時網址 | | | `kt mcp-serve start`、`start --temporary` |
| 首次設定、更換入口 | | | `kt mcp-serve setup` |
| 啟動、停止、查看狀態 | | | `kt mcp-serve start`、`stop`、`restart`、`status` |
| 取得連線 URL、更換其中的密鑰 | | | `kt mcp-serve url`、`rotate` |
| 加入或移除工作區 | | | `kt mcp-serve workspace` |

## 連接 ChatGPT

網頁版 ChatGPT 透過一個公開的 HTTPS 網址連到這台電腦。先用臨時網址試試：不需要帳號，也不需要設定。日常使用請改用[固定網址](#日常使用固定網址)，或不需要公開網址的 [OpenAI 自己的通道](#不需要公開網址openai-自己的通道)。其他入口見 [準備條件與連線模式](#準備條件與連線模式)。

### 先試試：臨時網址

到要讓 ChatGPT 工作的目錄：

```powershell
cd ./my-project
kt mcp-serve start
```

它會在 Cloudflare 開啟一個臨時網址，把這個目錄註冊為工作區，等網址連上了，再顯示要貼上的完整 URL。第一次執行時，KT 會從 GitHub 下載 Cloudflare 的程式 `cloudflared`，並檢查它的指紋。已經安裝的 `cloudflared` 會直接使用。

URL 的形式為 `https://four-random-words-here.trycloudflare.com/mcp/<金鑰>`。**每次啟動的網址和密鑰都是新的**，執行 `kt mcp-serve restart` 之後，以及 `cloudflared` 必須自行重新啟動時也一樣。這時要在 ChatGPT 中換上新的 URL；`kt mcp-serve url` 會顯示目前的 URL。Cloudflare 不保證這種網址一直可用。

這些都不會儲存。已經設定了其他入口時，也可以另外開啟臨時網址，原本的設定不變：

```powershell
kt mcp-serve start --temporary
```

### 在 ChatGPT 中

1. 開啟 [外掛](https://chatgpt.com/plugins)，按加號按鈕，再選 **Add custom MCP server**。
2. 輸入名稱。在 **Connection** 下方的 **Server URL** 貼上命令列顯示的完整 URL。驗證方式選 **No authentication**：密鑰已經在 URL 裡。
3. 閱讀警告，按 **I understand and want to continue**，再按 **Create as a plugin**，然後安裝這個外掛。
4. 在對話的輸入框輸入 `@`，選擇這個外掛，然後提出要求，例如：「呼叫 `workspaces`，再顯示 `my-project` 的 `tree`。」

OpenAI 不時會更動這些選單，目前的步驟以[他們的說明](https://developers.openai.com/api/docs/guides/custom-mcp-server)為準。在公司的 ChatGPT 工作區中，能不能加入伺服器由管理員決定。

持有這個 URL 的任何人都能在這台電腦上讀寫檔案和執行指令，註冊的目錄以外也可以，所以要像密碼一樣保管。ChatGPT 預設會在使用可能造成變更的工具之前先詢問。電腦開著而且伺服器在執行時才能連線：電腦重新開機後，再執行一次 `kt mcp-serve start`；使用固定網址時 URL 不變。如果 KT 的網頁也用[在外面使用](use-from-outside.md)開著同一個固定網址，請見[兩個程式用同一個網址](#兩個程式用同一個網址)。

### 日常使用：固定網址

以下使用 ngrok，它的免費方案就給每個帳號一個固定網址。如果你在 Cloudflare 有自己的網域，見 [Cloudflare 本機管理的通道](#cloudflare-本機管理的通道)。

1. [安裝 ngrok](https://ngrok.com/download)、註冊帳號，並把[你的 authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) 存到這台電腦：

   ```powershell
   ngrok config add-authtoken YOUR_AUTHTOKEN
   ```

2. 在 [Domains](https://dashboard.ngrok.com/domains) 查看你的固定網址，形式像 `your-name.ngrok-free.dev`。
3. 告訴 KT 使用哪個入口。模式是 `ngrok`，origin 是在這個網址前面加上 `https://`，後面不加任何東西。KT 會自己啟動 ngrok，不需要執行 `ngrok http`：

   ```powershell
   kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-name.ngrok-free.dev
   ```

   如果回答是 `找不到程式 ngrok`，加上 `--ngrok-bin` 並寫出這個程式的完整路徑。

4. 到要讓 ChatGPT 工作的目錄，註冊它、啟動，並顯示連線 URL：

   ```powershell
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   kt mcp-serve url
   ```

   `start` 顯示 `從外面連得到：是` 就表示已就緒，否則請見 [疑難排解](#疑難排解)。URL 的形式為 `https://your-name.ngrok-free.dev/mcp/<金鑰>`。

接著照 [在 ChatGPT 中](#在-chatgpt-中) 的步驟加入。

### 不需要公開網址：OpenAI 自己的通道

OpenAI 的 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) 讓 ChatGPT 連到這台電腦，不需要公開網址，也不需要 ngrok。它的程式 `tunnel-client` 在這台電腦上執行，向 OpenAI 取回請求。

> **還沒有用真正的 OpenAI 帳號試過。** 這個模式是用 OpenAI 的程式搭配模擬的服務試的。

開始之前，OpenAI 那邊需要先具備以下全部：

- 一個可以使用通道的 OpenAI Platform 組織（個人帳號有自己的組織）：建立通道需要 **Read** 與 **Manage** 權限，執行通道需要 **Read** 與 **Use** 權限。
- 一個在 [Tunnels](https://platform.openai.com/settings/organization/tunnels) 建立的通道，並關聯到你使用的 ChatGPT 工作區。記下它的 ID，形式為 `tunnel_…`。
- 一把具有通道 **Read** 與 **Use** 權限的 [API 金鑰](https://platform.openai.com/settings/organization/api-keys)。
- 在 ChatGPT 中加入自己的 MCP 伺服器的權限。

然後：

1. 下載適合你系統的 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 並解壓縮。KT 不會下載它。
2. 用文字編輯器把 API 金鑰單獨存成一個檔案，例如 `openai.key`。KT 只儲存這個檔案的路徑。
3. 設定這個模式、註冊要讓 ChatGPT 工作的目錄，然後啟動：

   ```powershell
   kt mcp-serve setup --non-interactive --mode openai --openai-tunnel-id tunnel_0123456789abcdef0123456789abcdef --openai-key-file ./openai.key --tunnel-client-bin ./tunnel-client
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   ```

   `tunnel-client` 同時連到這個伺服器和 OpenAI 時，`start` 就表示已就緒；否則會說明原因，例如 OpenAI 拒絕了金鑰。如果它說 `tunnel-client` 沒有回應，請在終端機執行一次那個程式：macOS 可能要你先允許它執行。
4. 在 ChatGPT 中照 [在 ChatGPT 中](#在-chatgpt-中) 的步驟做，只有一點不同：在 **Connection** 下選擇 **Tunnel**，再選你的通道，或貼上它的 ID。沒有要貼的 URL；`kt mcp-serve url` 會再次顯示這個 ID。

在通道所關聯的組織與工作區中，凡是可以使用這個通道的人都能使用這些工具，所以只關聯你自己的。OpenAI 會在 120 秒後結束一個請求，大小上限為 10 MiB：較長的指令請在背景執行，見 [背景執行、查詢與等待](#背景執行查詢與等待)。

## 首次連線設定

### 準備條件與連線模式

安裝包含 `kt mcp-serve` 的 KT 版本，再從下列連線模式中擇一使用。除了 `cloudflare-quick` 與 `openai`，都需要你準備一個穩定的公開 HTTPS 入口：

| 模式 | 你需要準備 | KT 負責的部分 |
| --- | --- | --- |
| `cloudflare-quick` | 不需要準備，適合先試試。[臨時網址](#先試試臨時網址)，每次啟動都是新的 | 詢問後取得 `cloudflared`，並啟動、監督與回收它 |
| `ngrok` | 已安裝並完成驗證設定的 ngrok、帳號與固定 HTTPS 網域 | 啟動、監督與回收 ngrok 通道 process |
| `cloudflare-fixed`，也可寫成 `cloudflare` | 已安裝的 cloudflared、一個本機管理的通道（locally managed tunnel）、它的 UUID 與憑證檔，以及指向該通道的固定主機名稱 | 產生專用的本機 ingress 設定，並監督 cloudflared |
| `external` | 自行維護的穩定 HTTPS 入口，並將請求轉送至本機回送連接埠 | 只管理本機 MCP 服務，不啟動或停止外部通道 |
| `openai` | OpenAI 的 `tunnel-client`，以及在 OpenAI 建立的通道與金鑰；只供 ChatGPT 與其他 OpenAI 產品使用。見 [OpenAI 自己的通道](#不需要公開網址openai-自己的通道) | 啟動、監督與回收 `tunnel-client` |

本機連接埠預設為 8765。使用 `external` 時，將入口轉送至 `http://127.0.0.1:8765`；選擇其他連接埠時相應調整。即使主機本身可公開存取，也需要 HTTPS 反向代理：KT 只監聽回送位址，不自行終止 TLS。入口部署可參考 [反向代理部署](deployment-reverse-proxy.md)。

精靈中的**公開 HTTPS origin** 是入口的協定、網域及選用連接埠，例如 `https://your-domain.example`，不含 MCP 路徑。它不是稍後要填入 client 的完整連線 URL。

### 透過本機 proxy 檢查公開就緒

`external` 模式沒有通道程式可以問，所以 KT 會自己開一次你的公開網址。它直接連線，並忽略 proxy 環境變數。這台電腦要經過 proxy 才連得到公開 origin 時，可以指定一個受信任的本機 HTTP proxy 來做檢查：

```powershell
kt mcp-serve setup --non-interactive --probe-proxy http://127.0.0.1:7897
kt mcp-serve restart
```

只接受回送位址 `127.0.0.1` 或 `[::1]` 上的 `http` proxy，連接埠不能為零，也不能帶憑證。proxy 會收到對公開主機名稱的 CONNECT 請求，TLS 仍然啟用；MCP 路徑含有密鑰，所以只使用受信任的 proxy 與受信任的 TLS 根憑證。這只影響這項檢查，不影響 client 流量或通道連線；其他模式用不到它。`--clear-probe-proxy` 恢復直接檢查。重新啟動後變更才生效。檢查通過只證明從所設定的檢查路徑可以連到，不代表每個 client 網路都可以。較舊的 KT 版本讀不了已儲存的 proxy 設定：降版之前先清除它，並用這個版本重新啟動。

### Cloudflare 本機管理的通道

安裝 `cloudflared`，依 [Cloudflare 的說明](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/) 登入並建立本機管理的通道。為固定主機名稱建立 DNS route，並記下通道 UUID 與產生的憑證檔。KT 不會建立通道或 DNS 紀錄，也不管理遠端設定的通道。Quick Tunnel 是 `cloudflare-quick` 模式。

```powershell
kt mcp-serve setup --non-interactive --mode cloudflare-fixed --origin https://mcp.example.com --port 9876 --cloudflare-tunnel-id 01234567-89ab-cdef-0123-456789abcdef --cloudflare-credentials C:/path/to/credentials.json
kt mcp-serve start
```

執行檔不在 PATH 上時使用 `--cloudflared-bin`。KT 為所設定的主機名稱與 `http://127.0.0.1:<port>` 寫入自己的 ingress 設定，不會修改你既有的 cloudflared YAML。更改 KT 的連接埠後，執行 `kt mcp-serve restart` 為新實例重新產生 route。通道憑證檔與 MCP URL 都要當作密鑰保護。存取策略或防火牆必須允許 MCP client。請為這個 endpoint 使用專用的通道：KT 的連接器對其他主機名稱回傳 404，與其他服務或設定不同的連接器共用通道，會干擾送往它們的流量。同一通道有多個連接器時，它們通往這個 endpoint 的 route 必須一致。較舊的 KT 版本讀不了已儲存的 Cloudflare 模式 endpoint；降版之前先切換回它支援的模式。

### 設定、註冊工作區並啟動

以下指令可以在任意目錄執行，它們管理的是目前 KT 設定環境中的 endpoint（見 [選擇設定環境](#選擇設定環境)）：

```powershell
kt mcp-serve setup
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve start
kt mcp-serve url
```

`setup` 開啟互動式設定精靈，依序選擇入口（依各自需要什麼列出）、公開 origin（臨時網址與 OpenAI 的通道不需要）、本機連接埠、選用的 MCP 工具設定檔，以及所選通道的執行檔與它的設定檔或憑證。首次只使用預設工具時，可以不指定工具設定檔。儲存前會顯示變更摘要並要求確認；在精靈中取消或輸入結束（EOF）不會改動原設定。

**`setup` 只儲存 endpoint 設定。** 它不會註冊工作區、啟動服務、安裝通道軟體、註冊帳號、建立通道或 DNS route、分配網域或測試公開連通性。儲存前會檢查本機相依項目；各項檢查的時機見 [指令參數與非互動使用](#命令參數與非互動使用)。

`workspace add` 以 `myproject` 為名稱註冊一個已存在的目錄，client 之後用這個名稱作為 `workspace_id`。可以註冊多個工作區；詳細規則見 [註冊與管理工作區](#註冊與管理工作區)。`start` 會自動註冊執行時所在的目錄，所以在專案目錄裡可以省略這條指令。沒有註冊任何工作區時，endpoint 也能啟動，但 client 除了 `workspaces` 以外沒有可操作的目錄。

`start` 使用已儲存的設定啟動服務，沒有儲存設定時則使用臨時網址，並等到通道連上。exit code 0 表示伺服器在跑，而且通道程式說它連上了；`external` 模式則表示伺服器在跑。非零 exit code 不一定表示本機 process 未啟動，見 [區分本機就緒與公開就緒](#區分本機就緒與公開就緒)。

### 新增至 client

服務就緒後，供人閱讀的啟動輸出會顯示完整連線 URL，也可透過 `kt mcp-serve url` 再次取得。在支援 Streamable HTTP 的外部 client 中新增 MCP 伺服器，貼上這個**完整 URL**，不要只填入公開 origin。

完整 URL 的形式為 `https://your-domain.example/mcp/<金鑰>`，其中密鑰是首次執行 `setup` 時產生的 43 個字元的隨機字串。一個設定環境只有一個 URL，它涵蓋該 endpoint 上註冊的所有工作區。

完整 URL 含存取密鑰，不要放入版本控制、一般 log 或公開截圖。client 要求的工具呼叫確認仍由 client 處理，KT 不會繞過確認。

### 驗證首次工具呼叫

連線後，先讓 client 呼叫 `workspaces`，確認回傳的清單中包含你註冊的名稱以及 `instance_id`；這一步不會載入任何工作區。再呼叫 `tree(workspace_id="myproject")` 查看工作區根目錄，驗證一次唯讀工具操作。這一步會載入該工作區的執行環境，但不需要啟動本機模型，也不需要寫入檔案。

到這裡應分別確認四個結果：endpoint 設定已儲存、工作區已註冊、伺服器公開就緒、client 實際能呼叫工具。只看到 `setup` 成功，並不代表後面幾步已經完成。

## 日常啟停與狀態

### 啟動、停止與重新取得 URL

設定完之後，平常不用再跑 `setup`：

```powershell
kt mcp-serve start
kt mcp-serve status
kt mcp-serve restart
kt mcp-serve url
kt mcp-serve stop
```

重複或同時跑 `start` 會沿用現有的實例，不會重複啟動，也不會自動套用[待生效的設定](#目前設定與待生效設定)。`stop` 會取消所有工作區裡這個服務的任務、關掉本機監聽、回收它管的 tunnel 程式，endpoint 設定和工作區註冊留著，不刪雲端資源。再啟動會沿用這些設定，但建立新的執行實例；任務和對話的生命週期看[呼叫工具與管理任務](#呼叫工具與管理任務)。

`restart` 先檢查已存的本機設定，再在同一把生命週期鎖下停掉、啟動。它會取消執行中的任務和對話、造成停機，啟動失敗也不會復原。endpoint 本來就停著時直接啟動。臨時網址的實例重啟後仍是臨時網址，但網址是新的。`--wait`、就緒和 exit code 的行為跟 `start` 一樣；它用跑這個指令的 Python 環境啟動，不會更新裝好的軟體，也不會重啟外部 tunnel。

監督 process 不是開機服務。當機或重開機後要再跑一次 `start`。

### 選擇設定環境

endpoint 按 **KT 設定環境**分，不是按目前資料夾分。預設設定環境是 `KT_CONFIG_DIR` 指的資料夾；沒設就是 `~/.kohakuterrarium`。所有子指令都能用 `--home-dir PATH` 指別的設定環境，例如：

```powershell
kt mcp-serve status --home-dir ./another-kt-home
```

每個設定環境有自己的 endpoint 設定、密鑰、工作區註冊表和背景 process，檔案放在 `<設定環境>/mcp-serve/endpoint/` 底下。需要兩個互不相通的 endpoint（例如用不同密鑰開給不同 client）時，用兩個設定環境，本機連接埠設不一樣。

endpoint 設定壞掉時，`setup`、`start`、`status`、`url`、`rotate` 都拒絕繼續；怎麼處理看[密鑰外洩或 endpoint 紀錄損毀](#密鑰外洩或-endpoint-紀錄損毀)。

### 區分本機就緒與公開就緒

通道程式一說連上了，`start` 就回來。KT 不自己去連那個網址，因為有些網路會讓這台電腦連不到，client 卻連得到。程式沒連上時，大約 15 秒後回來；那程式結束好幾次的話更早回來。這時它會說服務在本機跑了、但 tunnel 還沒連上；服務繼續跑、繼續嘗試。不加 `--wait` 時最多等 30 秒；臨時網址最多 120 秒，因為新名稱要幾秒才查得到。加 `--wait`（1–120 秒）會用完這段時間等它連上，從服務就緒起算。

`external` 模式的入口是你自己的，KT 看不到它的狀況。`start` 會開一次公開網址：這個伺服器有回應時，`從外面連得到` 是 `是`，否則是 `不明`。兩種都算啟動成功；請用你的 MCP client 連連看。例如：

```powershell
kt mcp-serve start --wait 60
kt mcp-serve status --json
```

狀態是 `ready` 時 `start` 才回 0。exit code 1 可能是本機服務已經跑了，但通道還沒連上，或管理通道有問題。這時看狀態裡的 `state`、`local_ready`、`public_ready`、`tunnel_state` 和 `error`，不要只看啟動指令的 exit code 判斷 process 在不在。公開就緒永遠是指正在跑的實例，不是還沒生效的設定。

`status --json` 中與就緒相關的欄位：

| 欄位 | 取值與含義 |
| --- | --- |
| `state` | `starting` 啟動中；`ready` 本機已監聽，且通道已連上（`external` 模式只看本機）；`offline` 本機已執行，但通道沒連上；`degraded` 服務在執行，但本機管理通道異常，見 `management`；`failed` 啟動或執行出錯，原因見 `error`；`stopped` 未執行；`unresponsive` process 仍持有實例鎖，但執行狀態超過 30 秒未更新或無法讀取 |
| `local_ready` / `public_ready` | 本機監聽是否就緒 / 通道程式是否連上。在 `openai` 模式下，後者表示 `tunnel-client` 是否連到這個伺服器並得到 OpenAI 的回應。在 `external` 模式下，這個伺服器在公開網址有回應時是 `true`，否則是 `null`：不明 |
| `tunnel_state` | 在 `external` 以外的託管模式下為 `starting`、`connecting`、`online`、`reconnecting` 或 `stopped`；`external` 模式下固定為 `external` |
| `public_checked_at` | 最近一次看 `public_ready` 的 Unix 時間戳記（秒）。`cloudflared` 與 `ngrok` 說的話隨時都在讀；`tunnel-client` 的狀態在連上時約每 10 秒看一次，沒連上時每 2 秒或更短；`external` 模式的網址每 10 秒看一次 |
| `public_origin` | 目前的公開網址；臨時網址尚未取得時，以及在 `openai` 模式下，為 `null` |
| `address_changed` | 只在使用臨時網址時出現：啟動之後網址是否換過 |
| `address_shared` | 同一個 KT 資料夾的網頁是否也開著這個網址，見[兩個程式用同一個網址](#兩個程式用同一個網址) |
| `from_setup` | 執行中的實例是否使用已儲存的設定啟動；另外開啟的臨時網址為 `false` |
| `management` | 本機管理通道的狀態，用於執行中的 `workspace` 指令；`state` 為 `ready`、`busy`、`degraded`、`failed`、`stopping` 或 `stopped` |
| `error` | 最近一次錯誤訊息，不含密鑰 |
| `home_dir` / `record_path` | 所屬設定環境 / endpoint 紀錄 `connection.json` 的完整路徑 |

服務有一分鐘完成啟動；`--wait` 更長就以它為準。到時還沒接手實例，啟動指令會結束那個 process 並回報錯誤。

### 兩個程式用同一個網址

KT 的網頁（[在外面使用](use-from-outside.md)）和 `kt mcp-serve` 可以設成同一個固定網址：你在 Cloudflare 的網域、ngrok 網址，或 OpenAI 的 tunnel。兩邊都照樣啟動，只要另一邊還在，各自都會講：這裡是 `start` 和 `status`，網頁是在**設定 → 手機與遠端**。只看同一個 KT 資料夾，變動幾秒內顯示。

- **Cloudflare 和 OpenAI** 可能把每個請求送到兩者中的任何一個，所以 agent 可能碰到它沒預期的資料夾或登入，網址檢查也可能偶爾失敗。
- **ngrok** 只會把網址連到其中一個；另一個會被拒絕，直到前一個停止。

請停掉不需要的那一個：`kt mcp-serve stop`，或在網頁按**關閉**。兩個都要用就各用一個網址。

## 註冊與管理工作區

### 註冊、查看與移除

工作區只能在本機用命令列註冊和移除，client 沒辦法遠端改註冊表：

```powershell
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve workspace list
kt mcp-serve workspace remove myproject
```

`workspace add NAME PATH` 註冊一個已經有的資料夾；相對路徑按跑指令時的目前資料夾解析，並解析符號連結和 Windows 路徑大小寫。名稱要用字母或數字開頭，只能有字母、數字、`_`、`.`、`-`，最長 64 字元，同一設定環境裡不能重複。名稱和資料夾沒關係：搬資料夾不會自動更新註冊，同一資料夾也能用不同名稱重複註冊，每個名稱有自己的執行環境。

`kt mcp-serve start` 也會把跑它時的資料夾用資料夾名註冊成工作區，輸出裡會講。資料夾已經在某個工作區裡、是家目錄、或磁碟根目錄時不註冊。

這三個指令的輸出一律是 JSON；加 `--json` 時是一行。

### 工作區執行環境與狀態

每個註冊的工作區在第一次被工具呼叫時才載入自己的執行環境，之後一直留著，直到服務停掉或工作區被移除。client 呼叫 `workspaces` 能看每個工作區的 `state`：

| 狀態 | 含義 |
| --- | --- |
| `unloaded` | 尚未載入；第一次工具呼叫時載入 |
| `ready` | 執行環境已載入，可以處理呼叫 |
| `unavailable` | 上次載入失敗，原因見 `error`，例如目錄已被刪除；下一次呼叫會重新嘗試載入 |
| `draining` | 正在移除，不再接受新呼叫 |

每個工作區的執行環境彼此獨立，有自己的任務清單、讀檔紀錄和委派對話。工具結果的 `instance_id` 是那個工作區執行環境的識別碼，`server_instance_id` 是整個 endpoint 實例的識別碼。

### 服務執行時的管理命令

服務停著時 `workspace` 指令直接改註冊表。服務跑著時 `add`、`remove`、`list` 透過私密的本機檔案交給執行中的實例，馬上生效：新註冊的工作區立刻出現在 `workspaces`，`list` 顯示即時狀態。這些指令一條一條照順序處理，和 `start`、`stop` 等生命週期指令互斥。

對跑著的 endpoint 做 `remove` 時，工作區還有執行中的呼叫、沒完成的任務或沒關的委派對話的話，指令會拒絕，提示你先完成任務、關對話，或加 `--force`。`--force` 會取消這些呼叫、關掉執行環境，再刪註冊。移除後該工作區所有 `job_id`、`session_id` 都失效。

指令回報結果**未確認**（`不知道有沒有做成。再試之前，請先看 kt mcp-serve workspace list`）時，可能做了也可能沒做。先跑 `workspace list` 看實際狀態再決定要不要重試，不要直接重跑。管理通道一直有問題時 `status` 的 `state` 會是 `degraded`，要停掉重啟 endpoint；已經在跑的工具呼叫和 HTTP 服務不受影響。

## 呼叫工具與管理任務

### 預設工具與一般呼叫

client 先呼叫 `workspaces` 拿已註冊的名稱。除了 `workspaces`，每個工具都要帶 `workspace_id`；沒帶或名稱不認得時回錯誤，並提示先呼叫 `workspaces`。

不指定工具設定檔時，每個工作區提供九個直接工具：`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`、`bash` 與 `python`，工作區目錄是它們的預設工作資料夾。

前景呼叫回 KT Executor 的 `job_id`、輸出、錯誤、exit code 和中繼資料，並帶 `workspace_id`、`instance_id`、`server_instance_id`。`job_id` 代表那個工作區裡的一次執行，之後查詢、等待、取消都用它加同一個 `workspace_id`，不用重做原本的操作。

讀取圖片檔案時，結果以 MCP 圖片內容回傳。讀取 PDF 時回傳每頁文字；算繪後的頁面圖片目前不會以 MCP 圖片內容回傳。

### 背景執行、查詢與等待

對 `bash` / `python` 傳入 `run_in_background: true` 會立即回傳**同一個 KT job ID**，執行繼續進行。以下四個任務工具用於查詢與控制這些任務：

| 工具 | 行為 |
| --- | --- |
| `job_status` | 讀取單個任務；省略 `job_id` 時列出該工作區保留的任務及 `instance_id` |
| `job_wait` | 等待 0–60 秒，預設 10 秒；逾時回傳目前狀態 |
| `job_cancel` | 取消所屬的執行中任務；生物委派的取消範圍更大，見 [補充輸入與取消](#補充輸入與取消) |
| `job_promote` | 將前景呼叫釋放至背景，保留原 job ID，不重複執行 |

任務不會因為跑久了就自動轉背景。等待逾時、等待請求斷線或被取消，都不會取消任務；要停掉請明確用 `job_cancel`。

對直接工具的任務，`job_cancel` 回 `cancelled: true` 是收到取消請求了，不代表已經停好、清乾淨。工具或它的取消清理還在跑時，`job_status` 回 `state: running`；用 `job_wait` 看它什麼時候結束。硬撐過取消的工具會保留它實際的成功或錯誤結果。委派的取消照下面自己的範圍和等待規則。

**背景任務完成不會自動叫醒 ChatGPT 對話。** client 要自己查或等。本機委派也用這些任務工具，但委派送出本來就是非同步，不用再 `job_promote`。

### 取消、重試與結果保留

任務結果和 MCP 查詢成不成功是兩回事。任務失敗或被取消了，讀或等它的保留紀錄仍是成功的 MCP 呼叫；`state`、`error`、`exit_code` 講的是任務結果。不認得的任務、查詢參數錯、前景執行失敗仍是 MCP 錯誤。

`job_id` 和 `session_id` 只屬於建立它們的工作區執行環境。不認得或過期的 ID **不要換一個 `workspace_id` 重試**；改東西的 HTTP 回覆掉了，也不要馬上重送。先用同一個 `workspace_id` 呼叫 `job_status` 查；有委派時也看對話狀態，免得把「回覆掉了」當成「任務沒跑」。

每個工作區執行環境最多留 100 個已完成任務，直接工具任務和委派任務用同樣的上限。正常停伺服器會取消它的任務；重啟是新實例，移除工作區會關掉它的執行環境，兩者都不會還原舊任務，舊 ID 配不到新任務。連線 URL 的身分和這些執行狀態是分開的，URL 沒變不代表舊任務還在。

## 自訂直接工具與外掛

### 設定檔與路徑規則

設定分幾層，不要當成同一種檔案：

| 設定 | 負責什麼 | 如何指定 |
| --- | --- | --- |
| endpoint 設定 | 密鑰、公開 origin、連接埠、連線模式及外部設定檔路徑 | 由 `kt mcp-serve setup` 管理 |
| 工作區註冊表 | 工作區名稱與目錄的對應關係 | 由 `kt mcp-serve workspace` 管理 |
| MCP 工具設定檔 | 直接工具、執行外掛與委派目標註冊，對所有工作區生效 | `setup --config ./mcp.yaml` |
| 生物或 sub-agent 定義 | 委派目標自己的模型、工具、外掛與執行限制 | MCP 工具設定中的 `delegation.<別名>.config` |
| ngrok 設定檔 | ngrok 本身的設定 | 託管模式下的 `setup --ngrok-config PATH` |

endpoint 設定存在 `<設定環境>/mcp-serve/endpoint/connection.json`，工作區註冊表在同一資料夾的 `workspaces.json`，之後啟動都會沿用。要自訂直接工具時另外寫一個 YAML 或 JSON，不要把一般生物設定直接交給 `--config`。

**MCP 工具設定檔是全域的，不能有 `workspace` 欄位**，有的話會被拒絕；它定義的工具、外掛和委派目標套用到每個註冊的工作區。檔裡執行外掛的 `module`、委派目標的 `config` 寫相對路徑時，從**設定檔所在資料夾**算；`@package/...` 照 KT 套件解析規則。

### 選擇工具與設定執行參數

範例 `mcp.yaml`：

```yaml
name: KT tools
pwd_guard: warn
tools:
  - name: read
  - name: write
  - name: edit
  - name: multi_edit
  - name: glob
  - name: grep
  - name: tree
  - name: bash
    config:
      timeout: 60
      max_output: 262144
  - name: python
    config:
      timeout: 60
plugins: []
```

儲存設定路徑，再重新啟動服務以啟用它：

```powershell
kt mcp-serve setup --config ./mcp.yaml
kt mcp-serve stop
kt mcp-serve start
```

不寫 `tools` 就啟用上面那九個。工具名稱要唯一，`type` 要是 `builtin`（預設）。支援 `max_output` 和各工具宣告的執行時選項：`timeout` 給 bash/Python，`env` 給 bash。不收逐工具的 `working_dir`，因為資料夾由各工作區的執行 context 給。

MCP 工具設定最上層不收 `workspace`、控制器通知設定、LLM 設定、提示詞、觸發器、compact 或 AgentConfig 繼承；這些欄位會明確拒絕，不會默默忽略。要本機模型跑任務時用下一節的委派目標。

工作區資料夾是預設執行位置，**不是沙盒**。KT 原本的先讀再寫、過期讀取檢查、路徑保護和執行策略照樣有效。`pwd_guard` 控制工作區外路徑的存取：預設 `warn` 放行並在第一次用到某路徑時在結果註明；`block` 一律拒絕；`off` 不檢查。

### 執行外掛及其能力限制

直接工具的執行外掛用一般的 `name`、`type`、`module`、`class`、`options`，只支援執行面的能力：載入卸載、分派、執行前後 hook、執行時服務和轉背景。外掛在 endpoint 啟動時統一檢查，載入失敗就中止啟動；之後每個工作區載入執行環境時各自建外掛實例，這時失敗會讓那個工作區變 `unavailable`。覆寫 LLM、agent 生命週期、事件、compact、提示詞、可見性、指令或終止 hook 的外掛會被拒絕。

這些外掛執行時只拿得到工作資料夾、名稱和實例 ID，沒有宿主 agent、控制器、對話持久化、模型切換或建 sub-agent 的能力。自訂外掛要照這個約定；外掛是受信任的本機程式碼。這裡的限制是針對直接工具的執行環境，不取代委派目標自己的外掛設定。

## 委派給本機生物或 sub-agent

本節是選用能力。只使用直接工具時，不用準備模型設定或註冊委派目標。

> 委派目標共享工作區檔案，但使用自己的工具與外掛策略。直接 MCP 工具允許清單不會限制委派能力；啟用前請核對目標定義中的權限與執行限制，詳見 [存取與隔離邊界](#存取與隔離邊界)。

### 選擇目標類型

| 類型 | 適用方式 | 對話生命週期 |
| --- | --- | --- |
| `creature` | 需要多輪延續，或使用生物的工具、外掛與自動觸發器 | 可用 `session_id` 延續；已關閉的對話不能延續 |
| `subagent` | 一次性任務，不用父生物 | 執行中可補充輸入，完成後不能在同一對話繼續；新任務會建立新 sub-agent |

目標只從本機設定中註冊，並對每個工作區都可用。client 可以選擇別名，但不能提交設定路徑、內嵌定義，或覆寫模型與工具設定。僅註冊目標不會立即建立實例或啟動模型。

### 註冊目標並準備模型設定

先用一般 KT 指令設定本機模型憑證與模型設定，並準備好目標定義。生物使用一般 KT 設定格式；下面的 `coder` 範例要求已安裝包含該定義的 `@kt-biome` 套件。

在前述 `mcp.yaml` 中新增 `delegation` 欄位。下面只展示委派部分；既有的 `tools`、`plugins` 等欄位可以保留：

```yaml
delegation:
  coder:
    kind: creature
    config: "@kt-biome/creatures/swe"
    description: "在指定工作區實作並驗證修改"
  reviewer:
    kind: subagent
    config: ./reviewer.yaml
    description: "審查具體修改並回報發現"
```

目標定義的相對路徑以 MCP 工具設定檔所在目錄為基準。定義在委派實例建立時載入；錯誤定義會使該任務失敗，不會悄悄捨棄已設定的能力。

獨立 sub-agent 的 YAML/JSON 檔案使用一般 sub-agent 定義的欄位（見 [sub-agent](sub-agents.md)）。將以下內容儲存為與 `mcp.yaml` 同目錄的 `reviewer.yaml`；`llm: default` 引用已設定的本機 KT 模型設定：

```yaml
name: reviewer
llm: default
system_prompt: "審查請求中的修改，回報具體發現。"
tools:
  - name: read
  - name: glob
  - name: grep
  - name: bash
    config:
      timeout: 60
can_modify: false
max_turns: 30
timeout: 600
plugins: []
```

sub-agent 的 `tools` 可以寫工具名稱或一般工具設定。自訂工具、套件工具和外掛的寫法跟一般 KT 設定一樣，相對路徑從定義檔所在資料夾算。沒寫 `llm` 時也能用 `model` 選 sub-agent 的模型；這裡沒有父模型可以繼承。執行限制和沙盒策略要寫在目標定義和它的外掛裡。

`mcp.yaml` 的路徑還沒存的話，跑 `kt mcp-serve setup --config ./mcp.yaml`。接著跑 `kt mcp-serve stop`、`kt mcp-serve start`，並重新整理 client 的工具清單。改目標清單要重啟伺服器；改它引用的定義只影響之後新建的委派實例，現有的不變。

### 發起任務與延續對話

註冊委派目標後會多六個工具，一樣要帶 `workspace_id`：

| 工具 | 用途 |
| --- | --- |
| `delegation_targets` | 列出目標別名與描述，不啟動模型 |
| `delegate` | 提交 `target`、`prompt`，可用 `session_id` 延續生物對話 |
| `delegation_send` | 向執行中的委派任務（依 `job_id`）補充資訊 |
| `delegation_sessions` | 列出該工作區中本伺服器擁有的對話、忙碌狀態與目前委派任務 |
| `delegation_history` | 分頁讀取對話活動或目前公開對話快照 |
| `delegation_close` | 停止並關閉本伺服器擁有的對話，保留可讀取的歷史 |

委派實例以選的工作區為工作資料夾，對話屬於那個工作區的執行環境，只能用同一個 `workspace_id` 存取。典型的生物委派流程如下（是 MCP 工具呼叫的示意，不是終端機指令）：

1. 呼叫 `delegation_targets(workspace_id="myproject")`，選目標別名。
2. 呼叫 `delegate(workspace_id="myproject", target="coder", prompt="調查失敗的測試")`，記下回傳的 `job_id` 和 `session_id`：前者代表這次執行，後者代表對話。送出後在模型跑之前就回傳。
3. 用 `job_status` / `job_wait` 拿結果，或用 `delegation_history` 看活動。等待和重試照上面的[任務管理規則](#呼叫工具與管理任務)，不用 `job_promote`。
4. 這一輪結束後，用 `delegate(workspace_id="myproject", target="coder", session_id=..., prompt="套用修正")` 接著做。不寫 `session_id` 會開一段獨立的對話；不需要了就呼叫 `delegation_close`。

每個生物對話同一時間只收一個進行中的委派輪次。忙的對話會拒絕新任務，不會排隊。自動觸發的輪次也可能讓對話忙碌，這時不一定有 MCP 委派的 job ID。

`delegation_sessions` 讀的是生物的即時狀態（包含 `idle`、`paused`、`stopped`），不是從目標設定推出來的。對話忙碌時可以搭配歷史看它正在做什麼。

### 補充輸入與取消

執行中可以用 `delegation_send` 對進行中的 `job_id` 補充資訊；補充不是另一件排隊的委派。對生物來說，補充先暫存，在這批工具呼叫的結果寫進對話之後、下一次呼叫模型之前併進這一輪。只有委派任務還在跑時才收；回傳的 `accepted` 是 `false` 代表沒送到，例如任務已經結束或正在取消。處理補充時 KT 可能把前景工具轉到背景，原本的委派輪次隨後結束。

**生物這一輪結束，不代表它的背景工作全部結束。** 自動活動算對話歷史，不會被當成別的任務的結果。要停止執行時，看想保留什麼對話狀態來選：

| 操作 | 停掉什麼 | 之後能不能接著做 |
| --- | --- | --- |
| 對執行中的生物委派做 `job_cancel` | 沿用 KT stop：停掉那隻生物、觸發器和 KT 管理的全部工具與 sub-agent（包含前幾輪留下的背景工作）；等清理完，保留歷史 | 同一個伺服器生命週期內可以明確用原 `session_id` 接著做；取消本身不會自動重啟 |
| 對執行中的獨立 sub-agent 委派做 `job_cancel` | 只停那個 sub-agent 自己的任務範圍，等原本的取消鏈跑完 | 一次性 sub-agent 不能接著做，之後的任務建新實例 |
| 執行 `delegation_close` | 停掉並關閉指定對話，保留可讀的歷史 | 關閉的對話不能接著做 |
| 移除工作區或停 MCP 伺服器 | 取消它的任務，結束相關對話的生命週期 | 任務和對話不會自動還原，舊的 MCP 控制代碼失效 |

> 對**已完成的任務**呼叫 `job_cancel` 沒有效果。要停生物對話裡剩下的背景工作用 `delegation_close`。取消不會復原改過的檔案；已經脫離 KT 管理的 process 也不一定會停。

取消生物後，明確接著做同一段（這個伺服器擁有的）對話時，會從已經存下的紀錄檔重建執行環境（看[查看歷史與對話生命週期](#查看歷史與對話生命週期)）。這跟「關閉對話」和「重啟伺服器」是兩回事，不要混在一起。

### 查看歷史與對話生命週期

`delegation_history(workspace_id=..., session_id=..., view="events")` 看活動；`view="conversation"` 看公開訊息和完整保留的工具結果。兩種都用 `cursor` 和 `limit`（1–200）分頁，但保留和分頁方式不一樣：

| 檢視 | 要注意的限制 |
| --- | --- |
| `events` | 只留最新 2,000 筆事件；用 `truncated` / `earliest_cursor` 告訴你丟了多少 |
| `conversation` | 分頁讀的是會變的快照；壓縮或進行中的輪次可能讓位移量改變 |

生物對話在明確關閉、所屬工作區被移除或伺服器停止之前都留著；取消執行不會刪掉可以接著做的歷史。伺服器不會連別的 KT process、匯入任意存下的對話，重啟後也不會自動還原任務或對話。

生物的持久化用 `<設定環境>/mcp-serve/sessions/<工作區執行環境 instance_id>/` 底下的一般 `.kohakutr` 檔。檔案還在不代表原本的 MCP 控制代碼還能用：控制代碼只在目前工作區執行環境的生命週期內有效。

## 修改設定並使其生效

### 儲存設定與重新啟動

再跑一次 `setup` 就能改 endpoint 設定。改現有設定時，沒指定的欄位保留原值；第一次建立時，沒指定的選用欄位用預設值。精靈裡留空是保留顯示的值，輸入 `-` 清掉選用的檔案路徑。`--clear-config` 和 `--clear-ngrok-config` 各自清掉自訂檔案路徑、回到預設。工作區註冊不歸 `setup` 管，看[註冊與管理工作區](#註冊與管理工作區)。

**存設定不會改變目前跑著的實例。** 新設定要停掉服務再啟動才生效；重複跑 `start` 只會沿用目前實例並回報有待生效的變更，不會默默重啟。

例如換一個準備好的新公開 origin：

```powershell
kt mcp-serve setup --non-interactive --origin https://new-domain.example
kt mcp-serve status
kt mcp-serve url                 # 服務執行時顯示目前 URL；停止時顯示已儲存 URL
kt mcp-serve url --configured    # 明確取得下一次啟動使用的 URL
kt mcp-serve stop
kt mcp-serve start
```

改 origin 不會換密鑰（換密鑰用 `rotate`，看[密鑰外洩或 endpoint 紀錄損毀](#密鑰外洩或-endpoint-紀錄損毀)），但重啟後要更新 client 裡的連線 URL。切換模式會清掉前一個模式專用的 tunnel 設定；傳另一個模式的設定會被拒絕。`openai` 模式不留 origin，所以從它切到別的模式時要重新指定 `--origin`。沒有這些模式的 KT 版本讀不了已存的 `openai` 或 `cloudflare-quick` 設定；降版前先切到其他模式。

### 目前設定與待生效設定

`status` 顯示 `active`、`configured`、`pending_changes`、`restart_required`，不顯示憑證，分別是：目前跑的設定、已存的設定、兩者差異、要不要重啟；裡面的 `tools_revision` 是工具設定內容的摘要。公開就緒檢查還是針對目前跑的實例。

啟動時，endpoint 設定和工具設定的內容會一起寫進一個綁執行識別碼的私密 `active.json` 快照。目前實例、它的全部 tunnel 重試、之後才載入的工作區執行環境，都用這份快照，不會跑到一半換成待生效設定。改工具設定檔後，`tools_revision` 的差異會出現在 `pending_changes`，重啟後生效。

**快照不含委派目標定義、ngrok 設定檔、Cloudflare 憑證檔和 OpenAI 金鑰檔的內容。** 委派目標定義在建立委派實例時讀，改了只影響之後建的；tunnel 的設定檔或憑證檔改了，可能影響下一次 tunnel 重試。狀態比較看不到這些檔的內容。

### 並行修改

精靈會檢查設定紀錄在打開之後有沒有變。另一個終端機存了新設定，或這段期間跑過 `rotate`，這次儲存會回報衝突、要你重開精靈，不蓋掉別人的修改。所有檢查都在那一次原子寫入之前做完。啟動失敗會保留新設定並回報錯誤，不會自動復原。

## 從舊版依工作區 endpoint 遷移

舊版每個工作區有自己的 endpoint 和密鑰，紀錄在 `~/.kohakuterrarium/mcp-serve/<workspace-key>/connection.json`。新版命令列不再讀這些紀錄，也不會自動轉換；要用 `migrate` 明確匯入：

```powershell
kt mcp-serve migrate --workspace ./my-project --name myproject
kt mcp-serve start
kt mcp-serve url
```

遷移的前提和效果：

- **舊服務要先停。** 新版命令列停不了舊版啟動的 process；升級前用舊版的 `kt mcp-serve stop --workspace PATH` 停掉。舊服務還在跑時遷移會回報錯誤、什麼都不改。 <!-- kt-docs: skip: a command of the old version -->
- **目標設定環境要是空的**：還沒有 endpoint 設定，也沒註冊任何工作區。所以一次只能遷移一個舊工作區；其他舊工作區用 `workspace add` 註冊到同一個 endpoint 就好，它們各自的舊密鑰不再用。
- 舊紀錄的 origin、連線模式、連接埠和 ngrok 設定保留；舊工具設定去掉 `workspace` 欄位，轉成 `<設定環境>/mcp-serve/endpoint/migrated-tools.json`。那個工作區用 `--name` 指定的名稱註冊。
- **遷移會產生新密鑰**，所以連線 URL 會變，要在 client 裡更新。舊紀錄只讀，不改不刪。

舊紀錄不在預設位置時，用 `--legacy-state-dir` 指定舊版的 `mcp-serve` 狀態資料夾。

## 疑難排解

監督 process 和 tunnel 的診斷資訊在 `<設定環境>/mcp-serve/endpoint/` 底下的 `server.log`、`tunnel.log`。查連線問題時先看 `kt mcp-serve status --json`，再配 log 判斷。

| 現象 | 檢查與處理 |
| --- | --- |
| `start` 回非零，但本機服務看起來跑了 | 看 `state`、`local_ready`、`public_ready`、`tunnel_state` 和 `error`；分清楚是通道還沒連上、管理通道有問題，還是本機啟動失敗。監督 process 還沒接手就逾時的話，加大 `--wait` 再試 |
| `start` 成功但 client 連不上 | 通道已經連上，問題在它前面。確認 client 填的是完整連線 URL，不是 origin。`cloudflare` 模式要確認主機名稱的 DNS 紀錄指到這條通道，而且沒有存取策略擋住 client；`external` 模式要確認入口轉到選的回送連接埠 |
| 本機連接埠被占用 | 查誰占的，或用 `setup --port` 換一個；`external` 入口的轉送目標也要跟著改，再啟動。多個設定環境要用不同連接埠 |
| 錯誤 `工具設定檔對所有工作區都有效，裡面不能有 workspace。把它刪掉，再用 kt mcp-serve workspace add 加入資料夾。` | 工具設定檔現在是全域的，刪掉裡面的 `workspace` 欄位，改用 `workspace add` 註冊資料夾 |
| 工具呼叫回 `Unknown workspace` | 名稱打錯或還沒註冊；呼叫 `workspaces` 看已註冊的名稱 |
| `workspaces` 裡某個工作區是 `unavailable` | 看它的 `error`：常見是資料夾被刪或搬走、外掛載入失敗。修好後下一次呼叫會重新載入；資料夾搬走了就移掉舊註冊、重新 `workspace add` |
| `workspace remove` 回 `工作區正在使用：請先等工作做完、關掉對話，或用 --force` | 那個工作區還有執行中的呼叫、任務或沒關的對話；先完成或關掉，或加 `--force` |
| 回 `不知道有沒有做成。再試之前，請先看 kt mcp-serve workspace list` | 指令可能已經執行了；先跑 `workspace list` 確認再決定要不要重試，不要直接重跑 |
| 狀態是 `degraded`，或回 `執行中的 MCP 伺服器不接受指令。請先停止再啟動它。` | 本機管理通道有問題；現有工具呼叫不受影響，但要停掉重啟 endpoint 才能跑 `workspace` 指令 |
| 改了設定沒生效 | 看 `pending_changes`、`restart_required`，停掉再啟動；重複 `start` 不會重啟。改的是委派目標定義或 ngrok 設定檔內容的話，狀態差異看不出來 |
| 加了委派目標，client 找不到工具 | 改目標清單後要重啟伺服器，並重新整理 client 工具清單 |
| 背景工作做完沒收到回覆 | 背景完成不會自動叫醒 client 對話；主動呼叫 `job_status` 或 `job_wait` |
| 委派回 busy，但沒有進行中的 MCP 委派 job ID | 生物可能在處理自動觸發的輪次；看 `delegation_sessions` 的即時狀態和 `delegation_history` |
| 狀態是 `unresponsive` | 執行狀態超過 30 秒沒更新，不一定代表工具停了；配 log 判斷，原因看[process 與通道復原機制](#process-與通道復原機制) |
| 回 `Invalid saved endpoint` | endpoint 紀錄壞了，看[密鑰外洩或 endpoint 紀錄損毀](#密鑰外洩或-endpoint-紀錄損毀) |
| `rotate` 回 `MCP instance lock is busy` | 服務還在跑，先 `stop`；已經停了就等一下再試 |
| 重啟後舊的 `job_id` / `session_id` 不能用 | 伺服器重啟是新實例，不會自動還原舊任務和對話；持久化的檔案和固定的連線 URL 不會延長舊 MCP 控制代碼的有效期 |

## 存取與隔離邊界

完整的密鑰 URL 是**拿到就能用的憑證**，不是 OAuth 也不是 ChatGPT 帳號身分；拿到 URL 的人能用這個 endpoint 上全部已註冊工作區的工具。`setup` 摘要、狀態和生命週期指令的 JSON 輸出會藏密鑰，但給人看的就緒啟動輸出和 `url` 指令會主動顯示完整 URL。client 只能看已註冊的工作區，不能遠端註冊、移除工作區或改設定。

工作區之間隔開的是**執行狀態，不是權限**：每個工作區有自己的任務、讀檔紀錄和委派對話，但跑在同一個 process、用同一把密鑰，而且 `bash` 之類的工具本來就能碰工作區以外的路徑。不要把不同工作區當安全邊界；需要真正隔離時用不同的設定環境（不同密鑰、不同 process），並考慮作業系統層級的隔離。

同一工作區裡通過驗證的 client，共用那個工作區的讀取紀錄、任務，以及委派對話和歷史的存取權。不要把不同 client 或不同對話當權限邊界。

委派實例以選的工作區為工作資料夾，不同對話共用資料夾裡的檔案，不建 worktree 或檔案系統隔離。MCP 不另外加路徑限制；委派目標的工具、外掛和自動觸發器照目標設定走，**不受直接 MCP 工具的允許清單和策略約束**。需要的執行限制和沙盒策略要寫在目標定義和它的外掛裡。

HTTPS tunnel 在服務商那邊解開 TLS，不要假設服務商看不到明文。

### 密鑰外洩或 endpoint 紀錄損毀

密鑰外洩或想定期換時，停掉服務後用 `rotate` 產生新密鑰：

```powershell
kt mcp-serve stop
kt mcp-serve rotate
kt mcp-serve start
kt mcp-serve url
```

`rotate` 換掉目前設定環境裡 endpoint 的密鑰，所以對這個 endpoint 上的全部工作區一起生效；origin、連線模式、連接埠、設定檔路徑、工作區註冊都不變，其他設定環境不受影響。它只能在服務停著時跑，也不會替你停：實例還在跑時回 `MCP instance lock is busy`、什麼都不改。執行時不會再問一次，做完後服務維持停止。換密鑰只要求有有效的 endpoint 紀錄，不要求 ngrok 或工具設定等相依項目可用。

`rotate` 的一般輸出和 `--json` 輸出都不含密鑰和連線 URL；用 `url` 拿新 URL，更新全部 client。重啟後舊 URL 就不能用了。建議一條一條跑上面的指令，確認 `stop` 和 `rotate` 都成功再往下。用非預設設定環境時，每條指令都要加同一個 `--home-dir`。

`setup` 一樣不會換密鑰。換密鑰前就開著的 `setup` 精靈，儲存時會回報設定衝突，要重跑 `setup`。

endpoint 紀錄壞掉時，`rotate`、`setup` 和其他生命週期指令都回 `Invalid saved endpoint; restore it explicitly`。照這樣重新產生 endpoint：

1. 跑 `kt mcp-serve stop`。要先停服務再動紀錄。這指令仍會停掉跑著的實例，但結束時可能回錯誤，可以忽略。
2. 把 `<設定環境>/mcp-serve/endpoint/connection.json` 移出原資料夾當備份。同資料夾的 `workspaces.json` 不用動，工作區註冊會留著。
3. 重跑 `kt mcp-serve setup`。等於第一次設定：origin、模式、連接埠、`--config` 等要重新給，儲存時產生新密鑰。
4. 跑 `kt mcp-serve start`，在 client 裡把舊 URL 換成新的。

有完好的備份時，也可以停掉服務後用備份蓋掉 `connection.json`，原本的密鑰和 URL 會保留。備份裡的密鑰可能已經外洩的話，還原後馬上跑 `rotate`。壞的是工作區註冊表時，指令回 `Invalid workspace registry`；一樣把 `workspaces.json` 移走，再用 `workspace add` 重新註冊。

## 進階參考

### 命令參數與非互動使用

設定參數屬於 **`setup`**，不是 `start`：

| 指令 | 主要參數 |
| --- | --- |
| `setup` | `--mode`、`--origin`、`--port`、`--config`、`--ngrok-bin`、`--ngrok-config`、`--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials`、`--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file`、`--probe-proxy`、`--clear-probe-proxy`、`--clear-config`、`--clear-ngrok-config`、`--non-interactive` |
| `start` / `restart` | `--wait`，只管啟動時等多久；`start` 還有 `--temporary`。不收上面的設定參數 |
| `url` | `--configured`，拿下一次啟動會用的 URL。`openai` 模式下改成顯示要選的通道 |
| `rotate` | 沒有專用參數；只能在服務停著時換密鑰，其他設定保留 |
| `workspace add NAME PATH` / `workspace list` / `workspace remove NAME` | `remove` 支援 `--force` |
| `migrate` | `--workspace PATH`、`--name NAME`（都必填）、`--legacy-state-dir PATH` |
| 所有子指令 | `--home-dir PATH`，選設定環境；預設用 `KT_CONFIG_DIR` 或 `~/.kohakuterrarium` |
| 除了 `url` 的所有子指令 | `--json`，輸出不含 MCP 密鑰的 JSON |

沒有已存的設定時 `start` 用臨時網址。腳本裡可以明確選一種連線模式；下面兩行是二選一，不用連著跑：

```powershell
kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-fixed-domain.example
kt mcp-serve setup --non-interactive --mode external --origin https://your-domain.example
```

不是 TTY 的輸入、`--non-interactive` 或 `--json` 會關掉 `setup` 的所有互動提示；缺必要參數時回非零 exit code。互動模式下命令列參數用來預填精靈。

各指令的 exit code：

| exit code | 情況 |
| --- | --- |
| 0 | 指令成功；對 `start`、`restart` 代表狀態是 `ready`：伺服器在跑，而且通道連上了（`external` 模式只看伺服器）。互動式 `setup` 在確認時選不儲存也回 0 |
| 1 | `start` 或 `restart` 結束時還沒 `ready`（本機服務可能已經在跑）；設定、相依項目、鎖或 process 出錯，例如沒有已存設定、另一條生命週期指令還在跑、`stop` 20 秒內停不掉實例、對跑著的 endpoint 做 `rotate`、`workspace` 指令被拒或結果未確認；互動式 `setup` 被 Ctrl+C 或 EOF 中斷 |
| 2 | 命令列參數不合法 |

用 `--json` 時，出錯的指令輸出 `{"error": "..."}`。

存之前會檢查 origin 和本機相依項目：解析工具設定、確認找得到所選的託管 tunnel 執行檔、確認明確指定的 ngrok 設定檔讀得到、確認 Cloudflare 憑證和 tunnel UUID 對得上，以及 OpenAI 金鑰檔是純文字放一把金鑰。ngrok 設定檔的內容由 ngrok 啟動時自己驗，本機連接埠有沒有被占也在啟動時查。

### process 與通道復原機制

背景監督 process 替每個設定環境拿一個作業系統檔案鎖，不會只靠舊 PID 就認定 process 是誰的。停止請求和 `workspace` 管理指令都透過私密的本機檔案帶目前的執行識別碼，不走遠端管理介面；舊請求對新一輪實例沒作用。管理指令的結果會在本機確認，沒確認的指令不會自動重放。

公開連線故障不會退回隨機網域，也不會建新的工具實例。只有臨時網址在它的 `cloudflared` 結束時換成另一個；任務和對話不受影響。託管 tunnel 結束後用 1–30 秒的有界退避重試；還在跑的 tunnel 自己處理網路重連。監督 process 定期檢查公開 endpoint 的實例身分，不下載任務內容。

ngrok 子程序不繼承 HTTP proxy 環境變數；cloudflared 保留它們，但不繼承會衝突的 tunnel token 或憑證環境變數；`tunnel-client` 保留連往 OpenAI 的 proxy，但不從環境繼承金鑰、目標或監聽位址。系統 proxy 不會改。歸屬管線讓 tunnel 守護 process 能在監督 process 意外結束時收掉自己的子程序。

Windows 上短暫占住檔案的讀取者可能讓狀態檔的原子更新變慢。這種診斷寫入失敗不會停掉工具執行；執行狀態超過 30 秒沒更新會顯示 `unresponsive`，仍被持有的歸屬鎖則擋住重複啟動。

### 委派執行環境與團隊協作範圍

生物用 KT 無介面 I/O，保留具名輸出和觸發器。生態瓶配方不是委派目標：團隊任務的關聯、完成和取消需要另外的協作協定；內部用生態瓶裝生物，不代表有這套團隊層級的語意。

### 嵌入 ASGI 應用程式

`api.mcp_tools.create_app(config, secret=..., port=..., public_origin=...)` 回傳 ASGI 應用程式，有兩種模式：

- **註冊工作區模式**：傳不含 `workspace` 的全域工具設定（`GlobalToolsConfig`）和 `registry=WorkspaceRegistry(...)`，`base_dir` 可選。行為跟 `kt mcp-serve` 一樣，提供 `workspaces` 工具，其他工具要 `workspace_id`。
- **固定工作區模式**：傳綁好 `workspace` 的 `MCPToolsConfig`，不傳 `registry` 和 `base_dir`。只服務那一個資料夾，沒有 `workspaces` 工具，工具也不收 `workspace_id`。

跑它的 lifespan，並**關掉宿主的存取 log**。所有請求（包括探索）都要精確的密鑰路徑，或路徑 `/mcp` 加標頭 `KT-MCP-Secret` 帶密鑰。SDK 看到的是遮掉的路徑，並檢查允許的 Host/Origin。不要掛一份沒保護的副本，也不要同時公開 Studio 管理 API。

## 延伸閱讀

- [MCP client 設定](mcp.md)：把外部 MCP 工具接給生物。
- [做一隻生物](creatures.md)：定義本機委派目標。
- [sub-agent](sub-agents.md)：sub-agent 的能力和設定。
- [反向代理部署](deployment-reverse-proxy.md)：維護外部 HTTPS 入口。

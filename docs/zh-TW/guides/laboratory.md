---
title: 使用多台電腦
summary: 讓一個 KT 用好幾台電腦：怎麼讓別台電腦加入、在上面跑生物、每台電腦各自的登入、跨電腦的生態瓶，以及電腦離線時會怎樣。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台電腦

Laboratory 讓一台**主機**管理在其他電腦（**worker**）上跑的生物。這一頁講怎麼用；想知道為什麼這樣設計，看[概念：Laboratory](../concepts/laboratory.md)。

如果你只是想在另一台電腦的瀏覽器裡打開這個 KT，而生物仍然在這裡跑，看[在外面使用](use-from-outside.md)。

> 只要指令和檔案在別的地方，那邊什麼都不想安裝？請看[在伺服器或容器裡工作](work-elsewhere.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 讓別台電腦加入 | 設定 → **電腦** → **讓別台電腦加入** | `/machines` | 在第一台電腦上 `kt serve start --mode lab-host` |
| 加入一台電腦 | 設定 → **電腦** → **複製指令** | `/machines` → **加一台電腦**，會給你要在那邊跑的一行指令 | 在第二台電腦上 `kt lab-client` |
| 在那台電腦上啟動生物 | **新對話** → **執行位置** | | |
| 把那台電腦上的生物加進對話 | **新增到對話** → **生物** | 關係圖頁 → `a` | |
| 給它自己的金鑰 | 設定 → **供應商** → **管哪台電腦：** | | 在那台電腦上用它的 `KT_CONFIG_DIR` 跑 `kt login` |
| [中斷連線](#中斷一台電腦的連線) | 設定 → **電腦** → 那一台的選單 | `/machines` → **變更連線** | 在那台電腦上按 Ctrl+C |
| 重新連線 | 設定 → **電腦** → 那一列 → **重新連線** | `/machines` → **變更連線** | 在 worker 的終端機按 Enter，或在那裡執行 `kt service join` |
| 封鎖 | 設定 → **電腦** → 那一台的選單 | | |
| 讓被封鎖的電腦重新加入 | 設定 → **電腦** → 那一列 → **解除封鎖** | | |

**執行位置**和**管哪台電腦**：要有別台電腦連著時才會出現。

## 什麼時候用

下面這些情況，就讓別台電腦加入：

- 想讓生物在另一台電腦上跑，例如有 GPU 的電腦、沙盒虛擬機或雲端主機。
- 想讓某台電腦用**它自己的**登入，例如另一份 Codex 或 ChatGPT 訂閱。沒有自己登入的 worker 會向[主機借登入](#每個-worker-的-provider-憑證)。
- 想讓生物在另一台電腦上讀寫檔案、跑指令、啟動 MCP 伺服器，而不是在放網頁的這一台。

其他情況（一個人、一台電腦）用 `kt serve` 或 `kt app` 就好，簡單很多。

> **用兩台真的電腦試過：** 一台 Windows 當主機、接一台 MacBook，兩台在家裡同一個網路上，走 SSH 連線，模型的回答是事先寫好的。還沒試過的是：筆電闔上再打開、換到別的 Wi-Fi、Windows 防火牆的詢問、用真的 Linux 電腦當另一台、用真的模型，以及長時間連續執行。

## 在頁面上讓電腦加入

設定 → **電腦** → **讓別台電腦加入**會打開一個位址，其他電腦從那裡加入這個 KT。這個功能預設是關的；打開後立刻生效，不用重新啟動，也不影響正在進行的對話。

| 選擇 | KT 在哪裡等別台電腦連進來 |
|---|---|
| **在我家的網路裡**（建議） | 這台電腦在區域網路裡的位址，KT 會自己找。這種連線[沒有加密](#電腦之間的加密)。 |
| **只有這台電腦** | `127.0.0.1`：給同一台電腦上的另一個 KT，或你自己的 proxy 和 tunnel 使用。 |

**更多**裡面可以改連接埠（8100）、指定自己的位址、換通行碼。自己的位址可以填：

- 這台電腦的 IP（它有好幾個 IP 時）：KT 就在那個 IP 上等；
- 這台電腦的名稱：KT 等待的位置不變，只是指令裡會寫名稱；
- 你的反向代理或 tunnel 的 `ws://`、`wss://` 位址：只會寫在指令裡。

按**加一台電腦** → **複製指令**，會得到一行指令，貼到另一台電腦的終端機執行；位址和通行碼都已經包在裡面。那台電腦要先裝好 KT，安裝指令在**名稱與啟動…** 裡。加入後預設用那台電腦的名稱；在同一個視窗裡可以另外取名字、換帳號，或改成產生一行會[登入時啟動](#登入時啟動-worker)的指令。

- **把功能關掉時**，已連線的電腦會斷線，上面的生物在那邊繼續做事，頁面會先告訴你有幾隻。那些電腦會顯示為離線，你再打開功能時它們會自己回來。
- **KT 重新啟動後**，原本開著的話會再打開。
- **這台電腦的位址變了的時候**，KT 會改在新位址上等，頁面也會顯示新位址。用舊位址加入的電腦要重新貼一次指令，頁面會在它旁邊提醒，那台電腦的終端機也會。如果把自己的位址填成這台電腦的名稱，或在路由器上給它固定位址，就不會遇到這件事。
- **打不開時**（連接埠被別的程式占住，或沒有網路），頁面會用一句話說明原因，KT 自己會再試。
- **另一台電腦一直連不上？** 可能是這台電腦的防火牆擋住了連接埠。Windows 第一次會跳出詢問，請允許私人網路。
- **同一台電腦上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以指向這個位址的指令在裡面行不通。Docker Desktop 可以維持**只有這台電腦**，把 `host.docker.internal` 填成自己的位址；WSL 請選**在我家的網路裡**，並讓 Windows 防火牆放行。只有當 WSL 用 `mirrored` 網路模式時，`127.0.0.1` 才是指 Windows。
- **同一台電腦上的第二個 KT**：如果選的是**在我家的網路裡**，要用頁面上顯示的位址加入，不能用 `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到時，會告訴你正確的位址。

開了帳號功能時，只有管理員看得到、也只有管理員能改這個開關。設定 → **安全檢查**會列出目前在網路上開著的位址，旁邊有關掉它的按鈕。

用 `--mode lab-host` 啟動的 KT，會照啟動選項一直開著，要拿掉這個選項重新啟動才會關；這種情況下頁面上沒有開關。

## 從命令列啟動主機

```bash
# 留在前景（還在設定時建議）
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# 背景執行，關掉終端機也繼續
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

選項：

- `--mode lab-host`：除了平常的網頁之外，也讓 worker 連進來。生物照常在主機上跑，除非你替它指定 worker。
- `--lab-bind host:port`：worker 要連的位址（WebSocket），必須是 worker 連得到的位址。放到網際網路上時，請在前面加 nginx 或 Cloudflare 處理 TLS。預設是 `127.0.0.1:8100`，只有本機連得到。
- `--lab-token`：共用的 token。worker 連進來時要出示它，不對就拒絕。沒有指定時，主機會自己產生一個，存在 `<KT_CONFIG_DIR>/host-token`，並顯示 worker 加入用的指令。開了帳號功能時，每個帳號有自己的 worker，見[帳號的 worker](authentication.md#第-4-層使用者帳號)。
- `--home-dir`：改用另一個 `KT_CONFIG_DIR`。金鑰、登入、模型設定、MCP 伺服器和對話都放在裡面。不寫就是 `~/.kohakuterrarium`。

網頁仍然在 `--host:--port`（預設 `127.0.0.1:8001`），和單機時一樣；`--lab-bind` 是*另外*給 worker 連的位址。

`kt host` 是簡寫，給一開始就要讓 worker 連進來的伺服器用：它留在前景，worker 的連接埠是 `0.0.0.0:8100`。網頁開在 `127.0.0.1:8001`，只有這台電腦打得開；加上 `--host 0.0.0.0` 才會開放。`kt serve start` 的各個選項，以及 `kt host` 的位址、連接埠、token、設定資料夾，也可以寫在環境變數或 `host.yaml` 裡，見[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

## 連接一個 worker

在另一台電腦上（或同一台電腦的另一個 shell）執行：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

選項：

- `--host`：直接連主機時寫 `ws://<主機>:<lab 埠>`，這個連接埠本身沒有加密。前面有負責處理 TLS 的 Cloudflare 或 nginx 時，寫對外的 `wss://` 位址；只要反向代理支援 WebSocket 就能用。
- `--token`：要和主機的 `--lab-token` 一樣。
- `--name`：主機用這個名稱認這台 worker，連線中的 worker 不能重名。不寫就用電腦名稱。
- `--home-dir`：這台 worker **自己的**設定資料夾。每台要用不同的資料夾，金鑰（`api_keys.yaml`）、Codex 登入和對話才不會混在一起。要在 worker 上用 Codex 一定要這樣做。
- `--session-dir`：把紀錄檔放到別處；預設是 `<home-dir>/sessions`。
- `--heartbeat-interval`：每隔幾秒告訴主機自己還在，預設 5 秒。
- `--log-level`：log 的詳細程度，預設 `INFO`。

裝了 KT App 的手機從 App 的設定裡加入，見 [Android App](use-from-outside.md#android-app)。

`kt client` 是同一個指令。位址、token、名稱和其他設定也可以來自環境變數或 `client.yaml`，見[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

worker 連上之後，會出現在設定 → **電腦**和每一個**執行位置**清單裡。

第一次連線就被拒絕的 worker 會顯示原因並停下來。曾經連上過的 worker，每次斷線後都會一直重試（間隔最長十秒），被主機拒絕時也一樣：如果是 token 改了，它會記下拒絕的原因，等自己的 token 重新被接受時馬上加入。要換 token 的話，請重新啟動它。

主機和 worker 可以跑不同版本的 KohakuTerrarium。它們只比對 laboratory 版本（一個獨立的編號）：worker 的版本可以和主機相同或更低。如果 worker 比較高，主機會拒絕它，並顯示 "the host is older than this machine: update KohakuTerrarium on the host"。所以更新時請先更新主機。因為這個原因加不進來的電腦，會列在主機的設定 → **電腦**裡。`GET /api/lab/status` 會給出主機和每個已連線 worker 的 `lab_version`、`kt_version`。

各台電腦的時鐘可以不一樣。主機會量每個 worker 的時鐘差多少；對話清單，以及下次詢問沒回應的模型服務的時間，都以主機時間為準。差了一分鐘以上時，設定 → **電腦**會在旁邊註明，`GET /api/lab/status` 的 `clock_ahead` 給出差幾秒。對話裡的紀錄保留寫下它那台電腦的時間。

還在跑 KohakuTerrarium 2 的 worker 連得上，對話也讀得到，但要等那台電腦更新之後，上面的生物才會回應。

## 登入時啟動 worker

在 Windows、macOS 和 Linux 上，可以讓 worker 在你每次登入電腦時自己連回來。這個功能沒打開之前是關的。有三種打開方式：

- 設定 → **電腦**：每台連線中的電腦都有一個開關。
- 設定 → **電腦** → **加一台電腦** → **名稱與啟動…**：勾選**每次登入那台電腦時，自己連回來**，複製出來的指令就會這樣做。
- 在 worker 那台電腦上執行：

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` 會馬上在背景啟動 worker。`uninstall` 會結束它，但保留它的資料夾。設定裡的開關只改變下次登入時的行為，正在跑的 worker 繼續跑。

- 這需要你登入：電腦重新開機後，在你登入之前 worker 不會上線；你登出時它也會結束。不需要系統管理員權限。
- Linux 上也可以不登入就跑：執行 `sudo loginctl enable-linger <使用者>`，它就會在你登出（包括結束 ssh）後繼續跑，並隨電腦啟動。`install` 會把這行指令印出來。
- 位址、token 和名稱存在 worker 資料夾的 `client.yaml` 裡。系統的啟動項目和執行中的指令列都不含 token。在 macOS 和 Linux 上只有你讀得到這個檔案；Windows 上的權限和它所在的資料夾相同。
- 資料夾是 `~/.kohakuterrarium`；同一台電腦上的另一個 worker 用 `~/.kohakuterrarium-workers/<名稱>`。加了 `--home-dir` 時，是在那個資料夾底下以 worker 名稱命名的子資料夾。
- 輸出寫到資料夾裡的 `at-login/worker.log`。worker 失敗或被拒絕時，5 秒後重新啟動，之後每次等待時間加倍，最長 10 分鐘。
- 更新 KohakuTerrarium 之後，啟動的就是新版。如果當初安裝時用的 Python 不見了，`status` 和設定頁會告訴你，重新安裝一次就可以。
- 更換配對 token 時，正在連線、又設定了登入時啟動的 worker 會拿到新的 token。其他的請用新 token 再 `install` 一次。你自己指定給主機的 token，要主機重新啟動後才再生效，更換出來的 token 不會傳給這些 worker。

在 Windows 上，啟動項目存在你的使用者的 `Run` 機碼裡，也可以在「啟動應用程式」清單裡關掉，名稱是 **KohakuTerrarium worker**（如果是用 pip 直接裝進 Python、沒有用虛擬環境，名稱會是 **pythonw**）。macOS 存在 `~/Library/LaunchAgents`；在 macOS 的「登入項目」裡關掉也有效，只是 `status` 和設定頁仍會顯示為開啟。Linux 上是一個使用者層級的 systemd unit，放在 `~/.config/systemd/user`，用 `systemctl --user disable` 關掉。這些操作需要你本人登入（在螢幕前或透過 ssh，不能用 `su`）；container 裡沒有這個功能。

在 Linux 上，同一個指令加上 `sudo`，安裝的是[整台電腦的 unit](deployment-systemd.md)。它隨電腦啟動，在 `/var/lib` 底下有自己的資料夾。

## 中斷一台電腦的連線

**中斷連線**之後，那台電腦會一直離線，直到有人讓它重新連線。不管哪一邊重新啟動都一樣。

- **在那台電腦上**，生物會繼續做手上的事。worker 的終端機會顯示連線被哪一台主機中斷了。
- **在這裡**，那台電腦顯示為已中斷連線，上面的生物顯示為離線。你傳給它們的訊息會先留著，它們問你的問題也一樣。
- **要讓它重新連線**，在這裡按**重新連線**：worker 每隔幾秒會問一次能不能連回來。也可以在那台電腦上重新加入：在 worker 的終端機按 Enter；worker 在背景執行時，用 `kt service join`。手機的話，把**讓這支手機替電腦工作**關掉再打開。通行碼不變。
- 離線電腦的選單裡有**從清單移除**：它會從清單消失，下次連線時再出現，對話都會留著。已中斷連線的電腦移除後，只能在那台電腦上重新連線。
- **封鎖**比較嚴格：解除封鎖之前，那台電腦不管怎麼做都加不進來。
- 還在跑 KohakuTerrarium 2 的 worker 看不懂這個指示，過一會兒就會自己連回來。選單裡會說明。

## 電腦之間的加密

主機的連接埠本身沒有加密。兩台電腦用 `ws://` 連線時，中間網路上的人讀得到傳輸的內容：token、對話，以及主機借出去的模型登入。這種連線照樣可以用；主機和 worker 會在 log 裡寫一行警告，設定頁會把這台電腦列在開放項目裡，`GET /api/lab/status` 裡它那一列是 `private: false`。

同一台電腦上、VPN 裡，或透過 SSH 通道連線時，不受影響。其他情況請照[反向代理部署](deployment-reverse-proxy.md)在主機前面加上 TLS，worker 用 `wss://` 連線。對 KohakuTerrarium 來說，VPN 和其他網路看起來沒有差別，所以警告仍然會出現。

## 每個 worker 的 provider 憑證

設定 → **供應商**有一個**管哪台電腦**：選單，用來挑你現在要編輯哪一台電腦的憑證。

- **這台電腦**：金鑰和 Codex 登入存在主機（lab-host 的 `KT_CONFIG_DIR`）。
- **某一台 worker**：金鑰和 Codex 登入會送到那台電腦，存在它自己的 `--home-dir`。登入 [Codex](#在-worker-上用-codex) 時，頁面會顯示 worker 給的網址和代碼。

找憑證時先找自己的，再找主機的。例如 `worker-gpu-1` 上的生物需要 OpenAI 金鑰時，依序查看：

1. `worker-gpu-1` 自己的 `<--home-dir>/api_keys.yaml`
2. worker 上的 `OPENAI_API_KEY` 環境變數
3. 主機存的金鑰；前兩個地方都沒有時才向主機要。

主機只在需要的時候借出登入：在那台電腦上啟動生物、套用配方、恢復對話或換模型時，而且只借那些模型用得到的登入（包含 sub-agent 和壓縮模型）。如果生物的設定檔在 worker 上、主機讀不到，就借 worker 要求的那些，最多八個。預設模型和壓縮模型是所有生物共用的，所以啟動過生物的 worker 都能借到它們的登入，之後才選的模型也一樣。沒有指定模型的生物用 worker 的預設模型，worker 沒設預設時用主機的。

借出去的登入，worker 之後隨時可以再拿，所以用自己模型的 sub-agent 過了幾小時也能啟動。你在主機上刪掉或改掉的金鑰，在借出 30 秒之後，worker 下次用到時就會換成新的狀態。

Codex 登入只借短期的 token；過期後 worker 再向主機要。worker 重新啟動後，要再啟動一次生物或選一次模型，才會重新借到。不想依賴主機的話，就在 worker 上自己登入 Codex。

worker 向主機只能要跑生物所需要的東西，對其他 worker 只能收發頻道訊息。worker 上的生物可以請主機在另一台 worker 上開出新生物，但不能在主機本身上開。

## 在 worker 上開生物

### 從頁面

在**新對話**裡，**執行位置**列出主機和目前連線中的 worker，預設是主機。如果選好的 worker 離線了，請重新選一次。選好 worker、生物和工作資料夾後按**啟動**。**瀏覽…** 顯示的是那台電腦上的資料夾（從家目錄開始）。可以選的生物也是從那台電腦重新讀取的：它安裝的套件，以及它本地設定的位置（那台電腦的 `KT_CREATURES_DIRS`、`./creatures`、`./agents`）。這個 KT 有、那台電腦沒有的生物會接在清單後面，並註明啟動時會帶什麼過去：這個 KT 的套件會以這裡的版本安裝過去，資料夾形式的生物會傳過去。換一台 worker 會清掉先前的選擇。如果清單讀不出來，視窗會說明原因，不顯示任何選項。

`GET /api/configs/creatures?on_node=<worker>` 給出同一份清單；不帶 `on_node` 則是主機的清單。在 worker 的清單裡，`from_here` 標記來自這個 KT 的項目，`installs` 是啟動時會安裝的套件。頁面送出的請求是：

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

不帶 `on_node`，或寫 `_host`，就在主機上跑。

`config_path` 也可以是套件參照，例如 `@kt-biome/creatures/general`。被選中的 worker 用它自己裝的套件來解析，主機不需要有同樣的套件或目錄。只有這個 KT 才有的套件會先裝到 worker 上（團隊也一樣），前提是你的帳號有安裝套件的權限；`POST /api/registry/bring` 帶上 `name` 和 `on_node`，只做安裝這件事。資源庫裡的電腦清單決定現在顯示、安裝、更新、移除的是哪一台的套件。在 worker 本機上用 `kt install @kt-biome`；如果它用了自訂的資料夾，`KT_CONFIG_DIR` 要和 worker 的 `--home-dir` 一致。其他的檔案路徑必須是 worker 上的絕對路徑。生物的模型需要那台電腦沒有的套件時，聊天裡會說是哪一個，並有按鈕可以把它裝過去。

在進行中的對話裡按**新增生物**，也有**執行位置**。另一台電腦上的生物會在你選的資料夾啟動，並透過頻道加入：用現有的頻道，或新的 `team` 頻道。

其他電腦上的對話，在網頁、手機和 ktui 裡的用法跟本機的一樣：改名、釘選、搜尋、匯出、搬到那台電腦上的另一個專案、從中間開新對話繼續（新的那段也在那台電腦上）。跨好幾台電腦的團隊在每台電腦上名稱相同；它列在本機那一部分所屬的專案底下；其他部分所在的專案會註明這個團隊也在那裡工作，按一下就能打開。團隊不能搬到別的專案，也不能從中間繼續。

### 從 HTTP API

建立對話的 endpoint 都接受 `on_node`，用來決定在哪一台電腦上跑。之後對某隻生物做的事，KT 會自己送到它所在的電腦。

```bash
# 在 worker-gpu-1 上跑一份配方
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程式方式

在 Python 裡有兩種做法，看你要做什麼：

<a id="a-你身處執行中的-kt-serve-start---mode-lab-host-內部"></a>

#### A) 你的程式**就在** `kt serve start --mode lab-host` 裡跑

例如你自己寫的 HTTP route、外掛，或同一個 process 裡的背景工作。用 FastAPI 的相依注入取得目前的 service：

```python
from fastapi import Depends, APIRouter

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

@router.post("/my/spawn")
async def my_spawn(service: TerrariumService = Depends(get_service)):
    info = await service.add_creature(
        "/home/user/creatures/researcher",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    return {"creature_id": info.creature_id}
```

注入的 `service` 是發出請求那個帳號的 `MultiNodeTerrariumService`；沒有帳號功能的伺服器只有一個。各種模式下都是同一個 class，沒有 worker 連線時 `connected_nodes()` 是空的。**不能在模組載入時呼叫 `get_service()`**：要有請求才知道是誰在問。

<a id="b-你正在把-lab-host-嵌入自己的-python-程式"></a>

#### B) 你要把 lab-host **放進**自己的 Python 程式

你在寫常駐程式或 Python 進入點，想直接管理好幾台電腦，不經過 FastAPI。做法和伺服器一樣：自己建立主機節點和讓 worker 連進來的位址：

<!-- kt-docs: not run: needs a connected worker -->
```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. 這台電腦的節點：它的引擎、你的 app 用的 service、worker
    #    向它要的內容，以及 worker 工作紀錄副本。
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. worker 連線的位址。這個函式由 token 給出它所屬的主機；
    #    有帳號的伺服器每個帳號一個節點。
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. 等待至少一個 worker 連上來。
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. 在 worker 上啟動一隻生物。不寫 ``on_node`` 時在這裡執行。
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. 和它對話。
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

如果生物資料夾在主機上，worker 看不到它。有兩個辦法：

1. **共用資料夾**：主機和 worker 掛載同一個網路磁碟，什麼都不用傳。
2. **`studio.deploy`**：透過 Lab 把生物資料夾傳過去。主機讀遍本機的資料夾、替每個檔案算雜湊，把內容傳到 worker 的 `config://recipe/` 範圍，回傳 worker 上的絕對路徑：

<!-- kt-docs: not run: needs a connected worker -->
```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # 來自步驟 1 的節點
    "worker-gpu-1",
    Path("/home/user/creatures/researcher"),
)
info = await service.add_creature(target_path, on_node="worker-gpu-1")
```

生物依賴的東西會一起過去：`base_config` 指到的資料夾，以及設定檔提到的檔案，不管在這台電腦的哪裡。已安裝的套件（`@package/...`）不會傳，worker 要自己裝。超過 512 KB 的檔案傳不過去，錯誤訊息會說是哪一個。

改了生物之後要再傳一次：傳過去的檔案放在獨立的資料夾，執行中的生物仍用自己那一份。請一律使用回傳的路徑。

如果 `AgentConfig` 是在程式裡直接建的、磁碟上沒有對應的資料夾，把物件直接傳過去就好：

<!-- kt-docs: not run: needs a connected worker -->
```python
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig

cfg = AgentConfig(
    name="ephemeral",
    system_prompt="You are a tiny SWE agent.",
    input=InputConfig(type="cli"),
    output=OutputConfig(type="stdout"),
    llm_profile="openai/gpt-6-luna",
)
info = await service.add_creature(cfg, on_node="worker-gpu-1")
```

## 多節點生態瓶

一個*生態瓶*可以有分散在幾台 worker 上的生物，用頻道連起來。配方檔（目前）不能寫每一隻要放在哪台電腦；頁面上的**執行位置**（或 `apply_recipe(..., on_node="worker-1")`）是把整份配方放在同一台，紀錄也存在那裡。配方裡的生物和它提到的檔案會一起傳過去，放在配方資料夾旁邊的也會（例如 `base_config: ../moss`）；超過 512 KB 的檔案傳不過去，錯誤訊息會說是哪一個。同一份配方可以在幾台電腦上跑：一個生物 id 同一時間只能用在一台上，第二個團隊會拿到帶編號的 id（`coder_2`）。要讓同一個生態瓶跨好幾台電腦，請在程式裡一隻一隻建立：

<!-- kt-docs: not run: needs a connected worker -->
```python
# worker-1 上一隻 alpha，worker-2 上一隻 bravo
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# 跨電腦連接：兩邊都會有這個頻道，一邊送、一邊收，
# 主機也會記下它們連在一起。
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之後，`alpha` 和 `bravo` 就組成一個**叢集**。在清單、歷史、關係圖和聊天裡，它看起來就像一段有兩隻生物的對話；實際上每台電腦各有自己的引擎和紀錄檔。

## 恢復

只有一隻生物時（在同一台電腦恢復，或換一台）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

跨好幾台電腦的團隊：把每個成員寫出來，每台電腦只接回自己那一份，主機再把它們接起來：

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

省略 `members` 時，KT 從存下的對話裡讀出成員。團隊在跑的時候，主機會把團隊組成記在每個成員的檔案裡，所以斷電也不會漏掉任何一個。`on_node` 也省略時，每個成員在自己原本的電腦上恢復。

某個成員的電腦離線時，不會拖住其他成員：其他成員照樣一起恢復，回應用 `absent` 列出缺少的生物，那台電腦回來後它們會自動加入。你已經刪掉對話的成員會略過。把對話帶到另一台電腦上恢復時，不會把原本的團隊一起帶過去。

已經在跑的對話（不管在主機或 worker 上）不會再恢復一次：回應的是正在跑的那一段，帶有 `"already_running": true`，`on_node` 是它所在的電腦，不管請求裡指定的是哪台電腦或哪個資料夾。團隊裡還在跑的成員保持原樣，其他成員加入它們。

> 你自己指定的電腦必須是連線中的。如果它離線，會收到 `404 not a connected lab node`；等它重新連上再試，或改指定另一台。

恢復的過程是這樣（完整說明見[概念](../concepts/laboratory.md)）：主機先把手上那份紀錄副本寫完整，傳給要恢復的 worker；worker 用它把生物建回來。之後照常把紀錄送回主機的副本。

## 檔案和圖片

頁面一律只向主機要檔案；主機再透過 worker 建立的連線，向實際有檔案的電腦拿。worker 不需要開任何連接埠。

- 團隊在好幾個資料夾裡工作時（在同一台或不同台電腦），「工作區」分頁會在檔案上方註明現在看的是哪一個，按一下就能換。生物動過的檔案，會在那隻生物所在的電腦上打開。
- 對話自己保存的圖片和其他檔案（`<session>.artifacts/`）會隨著紀錄複製到主機，所以 worker 離線時也看得到。還沒複製到的會顯示那台電腦離線中，那台電腦回來後自動出現。
- 訊息裡用路徑指定的圖片，是在那段對話所在的電腦上讀取，絕不會讀主機的磁碟。那台電腦離線時會直接告訴你。
- 對話換到另一台電腦繼續時，圖片會在生物啟動前傳過去。超過 8 MB 的部分在啟動之後接著傳。
- 頻道訊息裡的圖片會跟著傳給另一台電腦上的生物，超過 2 MB 會縮小。
- 其他檔案留在原本的地方，你打開或下載時才傳。下載沒有大小限制，影片可以跳著看；只要檔案沒變，中斷的下載可以接著下載。
- 檔案分成小塊傳送，線路慢的時候同時在傳的量會變少，聊天文字不會卡住。連線中斷時傳送以錯誤結束；沒傳完的上傳不會留下檔案。
- 使用帳號功能時，每個帳號的資料夾限制在每一台電腦上都有效。

## 對每台電腦都有效的設定

生物改東西前要不要先問（包括**全部允許，之後不再問**），以及最多能開多少幫手，是整個 KT 的設定。它們存在主機上，有變更時每個 worker 會在一兩秒內跟上；離線的 worker 沿用最後一次聽到的值。worker 那台電腦自己的同名設定，只對單獨在那裡跑的 KohakuTerrarium 有效。在 worker 上的生物的詢問裡選**全部允許**，對所有電腦都有效；你[為單一生物選的](asking-before-changes.md#單一生物)只對那一隻有效，不管它在哪台電腦。如果主機或 worker 的 KohakuTerrarium 版本比較舊，worker 就用自己電腦上的設定。

## worker 離線時

離線的 worker 會繼續跑它上面的生物，並自己重新加入。在它回來之前，主機記得它正在跑什麼：

- 它的生物、id 和對話仍然屬於它。別的 worker 如果回報同樣的名稱，會被忽略，新生物會拿到別的 id。
- 跨到那台電腦的團隊，在它回來後立刻又是一個團隊。如果它的 process 或主機重新啟動過，主機會在那台電腦上把執行中團隊缺少的成員恢復起來。
- 離線期間記下的內容，回來後會補送到主機的鏡像。
- `group_status` 仍然列出它的生物：顯示最後已知的狀態，並附上離線時間。其他群組工具不會做需要那台電腦的變更，並說明原因；下一點是例外。
- 你或另一隻生物可以移除那台電腦上的生物和頻道、停掉它的生物；另一隻生物也可以暫停或強制停止它們。這些對團隊立即生效；實際動作要等 worker 回來才做，主機重新啟動過也一樣。如果是另一隻生物要求的，而你在這期間把那隻設成特權生物，就不會動它；之後重新恢復過的生物也不會再被停掉。還在等那台電腦的停止，可以用啟動來取消；暫停可以用繼續來取消。除此之外，啟動和繼續都需要那台電腦在線上。
- 你也可以停止或結束整段對話。在其他電腦上的部分立即停止，在離線那台上的部分等它回來才停（主機重新啟動過也一樣）。在那之前，這段對話會標示**回來後就會停止**或**回來後就會結束**；按**繼續執行**、啟動其中一隻生物，或在另一台電腦上恢復它，都能取消。
- 團隊其他部分繼續工作時，離線的生物仍以灰色留在團隊和關係圖裡，標示從什麼時候離線，以及回來後會做什麼。停止、啟動、移除的操作和其他生物一樣。關係圖上不顯示它們的輸出接到哪裡。
- 即使離線的是團隊第一部分所在的那台電腦，團隊的 id、名稱和在清單裡的位置也不變。聊天、頻道和關係圖顯示其餘部分，照常可以改名、停止。`GET /api/lab/status` 的 `going_on` 列出這些團隊的 id。期間改的名稱、筆記和你標記為「決定」的訊息，在那台電腦回來後都會送到。
- 團隊的頻道照常可用，即使團隊最初是在離線那台電腦上建立的：其他生物繼續讀寫，你也能新增、修改、刪除頻道。
- 你拆開的生物，在電腦或主機回來後仍然是拆開的。
- 在瀏覽器和 ktui 裡打開這類生物的對話，會顯示主機鏡像裡已經有的內容，並標示截至什麼時間。鏡像裡沒有的部分，等那台電腦回來後顯示。
- 它的[珍珠](canvas.md)和這段對話的記憶筆記，也可以從鏡像讀取，重新整理頁面之後也一樣。你修改的文字先留在瀏覽器裡，那台電腦回來後才存。筆記要等它回來才能改；Drive、外掛，以及留給之後對話的筆記只存在 worker 上。
- sub-agent 的對話也能從鏡像讀。它在 sub-agent 結束後傳一次，而且排在最後，線路慢時可能要等一下；沒來得及傳到的，等那台電腦回來後顯示。舊版的 worker 不會傳。
- 要送給它上面生物的頻道訊息、`group_send` 和接線輸出，會在送出方的電腦上等，等它回來後按順序送出，各送一次。等待沒有時間限制，訊息存在磁碟上，送出方重新啟動也不會遺失；重新啟動之後，直接訊息和接線輸出會在送出方的對話恢復後繼續送。重新啟動後馬上在頻道裡說的話，其他還沒重新開始收聽的電腦也會等。如果接收方被移除或不再收聽，會告訴送出方。`group_status` 讓生物看到有幾則訊息在等、是要給誰的。
- 存下的對話清單裡，把在那台電腦上跑的標為 `電腦離線`。它回來後恢復執行（即使期間它的 process 重新啟動過）。每一段恢復完成之前，頁面會寫正在恢復，`GET /api/lab/status` 的 `returning` 也會列出它。因此而中斷一輪的生物，保留已經回答的內容，等你按**繼續**。如果主機也重新啟動過，這種生物會和主機上的生物一樣自己接著做；但 worker 當掉或停電的情況，仍然要你按**繼續**。你之前停掉的生物仍然是停的。`kt serve start --no-resume` 會把這兩種自動恢復都關掉。
- 沒能恢復的對話會說明原因，在首頁和歷史裡看得到；團隊裡的生物還會在關係圖和它的聊天裡顯示（`沒能恢復`）。可能自己會過去的問題（連線中斷、檔案被占住），會在 5 秒、15 秒、1 分、3 分、10 分鐘後各再試一次，頁面上寫下次嘗試的時間。資料夾不見、檔案損壞，或每次都失敗的，等你處理。按 `重試` 立刻恢復，中斷的那一輪照上面的規則接著做或等你按**繼續**；按 `略過` 保持原樣，之後仍然可以從歷史恢復。這段期間傳給這隻生物的訊息會等它。

worker 也可能卡住了，或網路沒有斷但它沒有回應。大約一個半心跳（7.5 秒）沒有任何動靜之後，正在讀它上面生物的操作會以 "machine 'worker-1' does not answer" 結束。worker 傳來的任何內容都算有動靜，所以慢速線路上的大量回應會繼續等。

只是回得慢的 worker 不會拖住其他電腦。清單、關係圖、頻道和團隊聊天會馬上打開，先顯示它上次回報的內容；回答到了，新內容就跟著出現。20 秒沒有回應時，名字旁邊會寫 `上次得知的狀態`。只有非要那台電腦不可的操作才會等它。

你傳給卡住或離線的 worker 上生物或頻道的訊息不會遺失。畫面上會提示訊息正在等；worker 恢復回應或重新加入後，訊息按順序送出、各送一次，即使你已經關掉頁面也一樣。worker 離線時，聊天頁把它的生物標示為 `離線`，你的訊息顯示在輸入框上方，可以收回。在發現它離線之前回答過的問題同樣會等，而且會比之後寫的訊息先生效。還沒回答的問題可以馬上回答，在瀏覽器和終端機裡都一樣：主機保存你的回答，問題上寫明回答正在等，在 worker 回來之前可以收回。這類問題也留在**等你決定**和各處的通知數字裡，並註明是離線的電腦。如果對話改在另一台電腦上繼續，訊息會送到那裡。訊息會一直在主機上等，主機重新啟動也不會遺失，聊天頁會顯示從什麼時候開始等。訊息以你送出時帳號的權限送出；刪除對話時，等待中的訊息也一起刪掉。如果 worker 的版本比較舊，它卡住時沒送到的訊息會遺失。

你不必一直等它：把它的對話在另一台已連線的 worker 上恢復就可以了。從那時起，這段對話就屬於那一台（或主機）。原本的 worker 回來後會停下自己的那一份，並寫進自己的 log。它在離線期間自己做的事，會成為同一段對話裡的一個分支；即使它的 process 中途結束過，或這段對話那時已經停了，也是一樣：

- 如果 worker 是在回答到一半時離線的，你的問題下面會有一行字（`bay 正在回答這則訊息時離線了。`），直到有了答案或你又講了別的為止。不想等的話，在瀏覽器按**在這裡重新回答**，在終端機打 `/regen`。
- 如果對話已經在別處繼續，畫面仍顯示別處的版本。分開的地方有一行字說明發生了什麼（`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`），可以切到另一條分支再切回來：瀏覽器按**顯示**和**返回**，終端機用那一行寫的 `/branch`。
- 在主機的終端機裡，`kt resume` 也會列出 worker 上的對話和所在電腦，並在那台上恢復。worker 離線時它會告訴你。`kt resume 名稱 --here` 改在主機上繼續，並用一行字註明原本在哪一台。
- 如果之後沒有人講過話，對話直接接著 worker 做的內容繼續，前面同樣有一行字說明。
- 每次離線各有自己的一行字和分支，每隻生物分開記。只跑團隊一部分的 worker，只帶回它自己那幾隻生物的對話。
- 圖片和珍珠會一起帶回來，sub-agent 的對話稍後跟上。生物改過的檔案留在 worker 的資料夾裡，分支結尾有一則說明告訴生物這件事。它的 Drive 和記憶在這期間的變化留在 worker 的檔案裡。

如果對話在離線期間和別的對話合併過或拆開過，就沒有地方可以加這條分支。那些內容會另外存成一段以 worker 命名的對話（`會議記錄 (worker-1)`）；舊版的 worker 也是這樣處理。你刪掉的對話不會留下任何內容。

主機重新啟動後看到的情形幾乎一樣。主機在紀錄資料夾裡記著哪一段對話在哪台電腦上跑，以及每台電腦最後在線的時間，所以那時離線的 worker 照原樣顯示：生物仍在原本的團隊裡，標著同一個離線時間。如果主機是突然中斷的，這個時間最多可能早五分鐘。worker 重新連上時，主機會問它正在跑哪些對話、和別台共用哪些頻道。主機自己的對話恢復後會重新加入團隊。存下的對話仍然註明屬於哪一台電腦，所以如果兩份同時在跑，另一份會停下來，它自己做的事同樣變成分支。

## 常見做法

### 把生物移出筆電

```bash
# 你寫程式的電腦照常用編輯器、終端機和網頁。
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# 遠端那台比較強的電腦跑生物。
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# 在頁面上：新對話、執行位置、gpu-box。
```

### 在 worker 上用 Codex

要讓 worker 有自己的 Codex 登入，請在 worker 上登入：

1. 設定 → **供應商** → 把**管哪台電腦**：設成你的 worker。
2. 按 **Codex** 旁邊的**登入**。畫面會顯示 worker 給的網址和代碼；在任何裝置上輸入代碼都可以。
3. 登入資訊存在 `<worker --home-dir>/codex-auth.json`。
4. 在那台電腦上啟動用 Codex 模型的生物，它就用那台電腦自己的登入。

### 兩台筆電、共享對話

兩台筆電都打開第三台電腦（跑著 `kt serve start --mode lab-host`）的網頁，看到同樣的對話和生物，也都能聊天。紀錄檔存在跑生物的 worker 上，主機有一份副本。

### 分散式除錯

每台 worker 有自己的檔案和終端機。`worker-test` 上的生物跑 `pytest`，不會動到你寫程式的電腦；想看那邊的終端機，在主機的網頁上打開就好。

## 驗證連線

```bash
# 在主機上
curl http://localhost:8001/api/lab/status          # 連線中的 worker，以及離線的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每隻生物和它在哪台電腦
```

worker 連上了卻看不到生物時，看 worker 那邊終端機的輸出。啟動錯誤大多以 WARNING 寫在 worker 那邊，主機的 log 裡沒有。

## 疑難排解

| 症狀 | 可能原因 |
|---------|--------------|
| 生物跑在主機上，而不是 worker 上 | 請求沒有帶 `on_node`。請指定那台電腦；整份配方會在選定的電腦上跑，不會自動拆開。 |
| worker 一連上就斷線 | token 不對。主機的 log 裡有 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 紀錄檔沒有記下是哪一隻生物。請重新啟動那一隻。 |
| `The host has no valid Codex login to lend to this machine` | worker 沒有自己的 Codex 登入，主機的又沒有或過期了。在主機上登入（`kt login codex`）後再選一次模型；或[在 worker 上登入](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登入失效了。請再[在 worker 上登入](#在-worker-上用-codex)一次。 |
| `worker 'X' is not a connected lab node`（恢復時） | worker 離線了。用 `kt lab-client …` 連回來再試。 |
| 在遠端開生物時，`add_creature("./creature/")` 這種路徑寫法失敗 | worker 看不到這個路徑。請用共享檔案系統，或先呼叫 `studio.deploy.deploy_creature_to_node(...)`。 |

## 參考

- 命令列：見 [`kt serve start`](../reference/cli.md) 和 `kt lab-client --help`。
- HTTP API：建立對話的 endpoint 接受 `on_node`（啟動生物時寫在請求內容裡，金鑰和登入的 route 用 `?node=`）。見 [HTTP API 參考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（管理多台）、`RemoteTerrariumService`（操作單一 worker）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（在自己的程式裡放一個 worker）。
- 概念：[多台電腦怎麼連在一起](../concepts/laboratory.md)，講電腦之間怎麼傳資料、對話怎麼同步、恢復代表什麼、登入怎麼借出。

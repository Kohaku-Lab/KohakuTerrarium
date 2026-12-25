---
title: 使用多台電腦
summary: 一個 KT 用好幾台電腦：讓別台電腦加入、在上面執行生物、每台電腦自己的登入、跨電腦的生態瓶，以及電腦離線時會怎樣。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台電腦

Laboratory 讓一台**主機**管理在其他電腦（**worker**）上執行的生物。這一頁說明怎麼用；為什麼這樣設計，看[概念：Laboratory](../concepts/laboratory.md)。

只是要在另一台電腦的瀏覽器打開這個 KT、生物仍在這裡執行，請看[在外面使用](use-from-outside.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 讓其他電腦加入 | 設定 → **電腦** → **讓別台電腦加入** | `/machines` | 在第一台電腦上 `kt serve start --mode lab-host` |
| 加入一台電腦 | 設定 → **電腦** → **複製指令** | `/machines` → **加一台電腦** 會給出要在那裡執行的一行 | 在第二台電腦上 `kt lab-client` |
| 在那台電腦上啟動生物 | **新對話** → **執行位置** | | |
| 把那裡的生物加進對話 | **新增到對話** → **生物** | 關係圖頁面 → `a` | |
| 給它自己的金鑰 | 設定 → **供應商** → **管理位置** | | 在那台電腦上以它的 `KT_CONFIG_DIR` 執行 `kt login` |
| 中斷或封鎖 | 設定 → **電腦** → 那台電腦的選單 | | |
| 讓被封鎖的電腦重新加入 | 設定 → **電腦** → 那一列 → **解除封鎖** | | |

有別台電腦連著時，才會出現 **執行位置** 與 **管理位置**。

## 何時使用

在以下情況讓別台電腦加入：

- 你想讓生物在另一台電腦上執行，例如有 GPU 的電腦、沙盒虛擬機或雲端主機。
- 你想讓某台電腦用**自己的**登入，例如另一份 Codex 或 ChatGPT 訂閱。沒有自己登入的 worker 會借用[主機的登入](#每個-worker-的-provider-憑證)。
- 你想讓生物在另一台電腦上讀寫檔案、執行指令、啟動 MCP 伺服器，而不是在放網頁的這一台。

其他情況（一個人、一台電腦）用 `kt serve` 或 `kt app` 就好，簡單得多。

## 在頁面上讓電腦加入

設定 → **電腦** → **讓別台電腦加入** 會打開一個位址，其他電腦從那裡加入這個 KT。
預設是關的，打開後立刻生效，不用重新啟動，也不影響正在執行的對話。

| 選擇 | KT 在哪裡等待 |
|---|---|
| **在我家的網路裡**（建議） | 這台電腦在網路裡的位址，由 KT 自己找到。連線[沒有加密](#電腦之間的加密)。 |
| **只有這台電腦** | `127.0.0.1`：給這台電腦上的另一個 KT，或你自己的代理和通道用。 |

**更多** 裡有連接埠（8100）、自己的位址和換新的通行碼。自己的位址可以是：

- 這台電腦的 IP 位址（有好幾個時）：KT 在那裡等待；
- 這台電腦的名稱：KT 等待的位置不變，指令裡寫這個名稱；
- 你的反向代理或通道的 `ws://`、`wss://` 位址：只寫在指令裡。

**加一台電腦** → **複製指令** 給你一行指令，貼到另一台電腦的終端機；位址和通行碼已經在
裡面。那台電腦要先裝好 KT，安裝用的指令在 **名稱與啟動…** 裡。電腦會用那台電腦的名稱；同一個
視窗可以取別的名稱、換成另一個帳號，或做一行也會[在登入時啟動](#登入時啟動-worker)的指令。

- **關掉時** 電腦會斷線，上面的生物會在那邊繼續，頁面會先寫出有幾隻。電腦顯示為不在線，
  再打開之後會自己回來。
- **KT 重新啟動後** 如果原本是開的，就會再打開。
- **這台電腦的位址改變時** KT 會改開在新的位址，頁面也會顯示它。用舊位址加入的電腦要再貼
  一次指令，頁面會在它旁邊說明，那邊的終端機也會；把這台電腦的名稱填成自己的位址，或在 route 器設固定位址，就不必這樣。
- **打不開時**（別的程式正在用那個連接埠，或沒有網路），頁面會用一句話說明，KT 也會自己再試。
- **另一台電腦一直連不上？** 這台電腦的防火牆可能擋住了連接埠。Windows 第一次會詢問，請
  允許私人網路。
- **這台電腦上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以用這個位址的指令在那裡行不通。
  Docker Desktop 可以保持 **只有這台電腦**，並把 `host.docker.internal` 填成自己的位址；
  WSL 請選 **在我家的網路裡**，並讓 Windows 的防火牆放行那個連接埠；只有在 WSL 的
  `mirrored` 網路模式下，`127.0.0.1` 才是 Windows 的那一個。
- **這台電腦上的第二個 KT**：選了 **在我家的網路裡** 時，要用頁面上顯示的位址加入，不能用
  `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到時，會說出正確的位址。

啟用使用者帳號時，只有管理員看得到開關，也只有管理員能改。設定 → **安全檢查** 會列出在你網路上
開著的位址，旁邊就有關掉它的按鈕。

用 `--mode lab-host` 啟動的 KT 會照它的選項開著，直到不加這個選項重新啟動；這時頁面沒有開關。

## 從命令列啟動主機

```bash
# 留在前景（還在設定時建議這樣）
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# 在背景執行，關掉終端機也繼續
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

選項：

- `--mode lab-host`：除了平常的網頁，也接受 worker 連進來。生物照常在主機上執行，除非你為它選了一台 worker。
- `--lab-bind host:port`：worker 要連到的位址（WebSocket），必須是 worker 連得到的。放在網際網路上時，請在前面加上 nginx 或 Cloudflare 處理 TLS。預設是 `127.0.0.1:8100`，只有這台電腦連得到。
- `--lab-token`：共用的 token，worker 連進來時要出示，不對就會被拒絕。沒有指定時，主機會自己產生一個，存在 `<KT_CONFIG_DIR>/host-token`，並顯示 worker 加入要用的指令。啟用使用者帳號時，每個帳號有自己的 worker，見[帳號的 worker](authentication.md#第-4-層使用者帳號)。
- `--home-dir`：換一個 `KT_CONFIG_DIR`。金鑰、登入、模型設定、MCP 伺服器和對話都放在裡面。不寫就是 `~/.kohakuterrarium`。

網頁還是在 `--host:--port`（預設 `127.0.0.1:8001`），和只有一台電腦時一樣；`--lab-bind` 是*另外*給 worker 用的位址。

`kt host` 是簡短的寫法，給一開始就要讓其他電腦連到的伺服器用：它留在前景，網頁在 `0.0.0.0:8001`，worker 的埠在 `0.0.0.0:8100`。`kt serve start` 的選項，以及 `kt host` 的埠、token 和設定資料夾，也可以寫在環境變數或 `host.yaml` 裡，見 [不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

## 連接一個 worker

在另一台電腦上（或同一台的另一個 shell）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

選項：

- `--host`：直接連到主機時寫 `ws://<主機>:<lab 埠>`，這個埠本身沒有加密。前面有處理 TLS 的 Cloudflare 或 nginx 時，寫對外的 `wss://` 位址；只要那個反向代理支援 WebSocket 就能用。
- `--token`：和主機的 `--lab-token` 相同。
- `--name`：主機用這個名稱認得它，連線中的 worker 不能重複。不寫就用那台電腦的名稱。
- `--home-dir`：這台 worker **自己的**設定資料夾。每台都要不同，金鑰（`api_keys.yaml`）、Codex 登入和對話才不會混在一起。要在 worker 上用 Codex，一定要這樣做。
- `--session-dir`：對話放在別的地方；預設是 `<home-dir>/sessions`。
- `--heartbeat-interval`：每隔幾秒告訴主機自己還在，預設 5。
- `--log-level`：log 寫得多詳細，預設 `INFO`。

`kt client` 是同一個指令。位址、token、名稱和其他設定也可以來自環境變數或 `client.yaml`，見
[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

worker 連上後，會出現在設定 → **電腦**，以及每一個**執行位置**清單裡。

第一次連線就被拒絕的 worker 會帶著原因停止。連上過的 worker
在每次斷線後都會一直重試，間隔最多十秒，主機拒絕它時也一樣：token 改變後它
會記錄拒絕原因，等自己的 token 再次被接受就立刻重新加入。要換
token，請重新啟動它。

主機和 worker 可以執行不同版本的 KohakuTerrarium。只看 laboratory
版本，它是一個單獨的編號：worker 的可以和主機相同或更低。更高的會被
拒絕，並顯示 "the host is older than this machine: update
KohakuTerrarium on the host"。所以更新時先更新主機。因此不能加入的電腦，
會列在主機的設定 → **電腦**裡。`GET
/api/lab/status` 會給出主機和每個已連線 worker 的 `lab_version` 與
`kt_version`。

各台電腦的時鐘可以不同。主機會測量每個 worker 的時鐘與自己相差多少，對話清單和下次詢問未回應服務的時間，都以主機的時間為準。相差一分鐘以上時，
設定 → **電腦**會在那台電腦旁說明，`GET /api/lab/status` 的 `clock_ahead` 給出秒數。對話內部的記錄保留寫入它的那台電腦的時間。

還在執行 KohakuTerrarium 2 的 worker 可以連線，它的對話也能閱讀，
但要等那台電腦更新 KohakuTerrarium 之後，上面的生物才會回應。

## 登入時啟動 worker

在 Windows、macOS 和 Linux 上，worker 可以在你每次登入那台電腦時自己連回來。沒有打開
之前它是關著的。打開的方式有三種：

- 設定 → **電腦**：每台連線中的電腦有一個開關。
- 設定 → **電腦** → **加一台電腦** → **名稱與啟動…**：勾選**每次登入那台電腦時，自己連回來**，
  複製到的指令就會這樣做。
- 在 worker 的電腦上：

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` 會立刻在背景啟動 worker。`uninstall` 會結束它，並保留它的資料夾。設定
裡的開關只改變下次登入時的行為，執行中的 worker 會繼續。

- 需要登入：電腦重新開機後，在你登入之前 worker 不會在線；你登出時它也會結束。不
  需要系統管理員權限。
- 在 Linux 上也可以不必登入：`sudo loginctl enable-linger <使用者>` 會讓它在登出後
  （包括 ssh）繼續執行，並隨電腦啟動。`install` 會印出這個指令。
- 位址、token 和名稱存在 worker 資料夾的 `client.yaml`。系統的啟動項目和執行中
  worker 的指令列裡都沒有 token。在 macOS 和 Linux 上只有你能讀這個檔案；在 Windows 上它的存取權限和所在
  資料夾相同。
- 資料夾是 `~/.kohakuterrarium`；同一台電腦的另一個 worker 用
  `~/.kohakuterrarium-workers/<名稱>`。加上 `--home-dir` 時，是那個資料夾底下以
  worker 名稱命名的資料夾。
- 輸出寫到資料夾裡的 `at-login/worker.log`。失敗或被主機拒絕時，5 秒後重新啟動，
  之後每次等待加倍，最長 10 分鐘。
- 更新 KohakuTerrarium 之後會啟動新版本。當初安裝用的 Python 不見時，`status` 和
  設定頁會說出來；重新安裝一次即可。
- 輪換配對 token 時，連線中且會在登入時啟動的 worker 會拿到新的。其他的請用新
  token 再執行一次 `install`。你自己指定給主機的 token 在主機重新啟動後會再次
  生效，所以輪換出來的不會傳給它們。

Windows 把項目存在你使用者的 `Run` 機碼，也可以在「啟動應用程式」清單裡關掉它，
那裡的名稱是 **KohakuTerrarium worker**（用 pip 直接裝進 Python、沒有用虛擬環境時是 **pythonw**）；
macOS 存在 `~/Library/LaunchAgents`。在 macOS 的「登入項目」裡關掉也有效，但
`status` 和設定頁仍會顯示為開啟。Linux 把它存成你使用者的 systemd unit，放在
`~/.config/systemd/user`；`systemctl --user disable` 可以關掉它。這需要你自己登入
（在螢幕前或透過 ssh，不能用 `su`），container 裡沒有這個功能。

在 Linux 上，同一個指令加上 `sudo` 則會安裝[整台電腦的 unit](deployment-systemd.md)。
它隨電腦啟動，並在 `/var/lib` 底下有自己的資料夾。

## 電腦之間的加密

主機的埠本身沒有加密。兩台電腦之間用 `ws://` 時，中間網路上的其他人
可以讀到傳輸的內容：token、對話，以及主機借出的模型登入資訊。這樣的
連線照常可用；主機和 worker 會在 log 裡寫一條警告，設定頁會把這台電腦
列在開放的項目中，`GET /api/lab/status` 裡它的那一列是
`private: false`。

在同一台電腦上、在 VPN 裡或透過 SSH 通道時沒有影響。其他情況請依
[反向代理部署](deployment-reverse-proxy.md) 在主機前面加上 TLS，並讓
worker 使用 `wss://` 位址。對 KohakuTerrarium 來說 VPN 和其他網路沒有
區別，所以警告仍會出現。

## 每個 worker 的 provider 憑證

設定 → **供應商** 有一個**管理位置**選單，用來挑選
你正在編輯哪個節點的憑證儲存。

- **這台電腦**：金鑰和 Codex 登入存在主機上（lab-host 的 `KT_CONFIG_DIR`）。
- **某一台 worker**：金鑰和 Codex 登入會送到那台 worker，存在它自己的 `--home-dir`。登入 [Codex](#在-worker-上用-codex) 時，頁面會顯示 worker 的網址和代碼。

先找自己的，再找主機的：`worker-gpu-1` 上的生物需要 OpenAI 金鑰時，依序看

1. `worker-gpu-1` 自己的 `<--home-dir>/api_keys.yaml`
2. worker 上的 `OPENAI_API_KEY` 環境變數
3. 主機存下的金鑰，前兩個地方都沒有時才會去問。

主機只在需要時借出登入：在那台 worker 上啟動生物、套用配方、恢復對話或更換模型的時候，而且只借那些模型用得到的，包括 sub-agent 和壓縮所用的模型。如果生物的設定檔放在 worker 上，主機讀不到，就借出 worker 所要的，最多八個。預設模型和壓縮用的模型為所有生物服務：啟動過生物的 worker 都能借到它們的登入，之後才選的模型也一樣。沒有指定模型的生物使用 worker 的預設模型，worker 沒有設定時用主機的。

借出的登入 worker 隨時可以再拿一次，所以用自己模型的 sub-agent 過了幾小時也能啟動。你在主機上刪除或更改的金鑰，在借出 30 秒之後，worker 下一次用到時就會換掉。

Codex 登入只借出短期的 token；過期後 worker 會再向主機要新的。worker 重新啟動後，要再啟動一次生物或選一次模型，才會重新借到。不想讓 worker 依賴主機，就在 worker 上登入 Codex。

worker 只能向主機要求執行生物所需的內容，對其他 worker 只能收發頻道
訊息。worker 上的生物可以請主機在另一個 worker 上啟動孩子，但不能在主機本身啟動。

## 在 worker 上生成生物

### 從頁面

在**新對話**裡，**執行位置**列出主機和連線中的 worker，預設選主機。選中的 worker 斷線時，
請再選一次才能啟動。挑選 worker、選擇生物和工作資料夾，按下**啟動**。**瀏覽…** 顯示那個 worker 上的資料夾，從它的家目錄開始。可選的生物會從那個 worker 重新載入：
它安裝的套件，以及它的本地設定位置（那個 worker 上的 `KT_CREATURES_DIRS`、`./creatures` 與
`./agents`）。這個 KT 有而那個 worker 沒有的接在後面，並說明啟動時會帶過去什麼：這個 KT 的套件會以這裡的
版本安裝到那裡，資料夾裡的生物會傳過去。換 worker 會清除先前的選擇。載入失敗時，視窗會說明原因，不顯示選項。

`GET /api/configs/creatures?on_node=<worker>` 給出同一份清單；不帶 `on_node` 是主機的清單。
在 worker 的清單裡，`from_here` 標示來自這個 KT 的項目，`installs` 是啟動時會安裝的套件。
頁面會送：

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

不帶 `on_node` 或寫 `_host` 時，生物在主機上執行。

`config_path` 也可以是套件參照，例如 `@kt-biome/creatures/general`。選中的 worker 用它自己安裝的
套件解析；主機不需要有同樣的套件或目錄。只有這個 KT 才有的套件會先裝到 worker，團隊也一樣，前提是帳號可以安裝套件；
`POST /api/registry/bring` 帶 `name` 和 `on_node` 只做這件事。資源庫裡的電腦清單
決定顯示、安裝、更新和移除哪台電腦的套件。在 worker 本機上則用 `kt install @kt-biome`；
有自訂 home 時，`KT_CONFIG_DIR` 要和 worker 的 `--home-dir` 相同。
其他檔案路徑必須是 worker 上的絕對路徑。生物的模型需要那台電腦沒有的套件時，聊天會說出是哪個套件，並有按鈕把它裝過去。

執行中的對話裡，**新增生物** 也有**執行位置**。在另一台電腦上的生物會在你選的資料夾裡啟動，再透過
一個頻道加入：對話已有的頻道，或新的 `team`。

其他電腦上的對話，在網頁、手機和 ktui 裡用起來和這台電腦上的一樣：可以改名、釘選、搜尋、匯出，移到那台電腦的
另一個專案，或從中間在新對話繼續，新的也在那台電腦上。跨好幾台電腦的團隊，在每台電腦上都是同一個名字；
它列在這台電腦那一部分的專案底下；其他部分所在的專案會說這個團隊也在那裡工作，按一下就能打開。團隊不能移到別的專案，也不能從中間繼續。

### 從 HTTP API

建立對話的 endpoint 都接受 `on_node`，決定在哪一台執行。之後對某一隻生物做的事，KT 會自己送到它所在的電腦。

```bash
# 在 worker-gpu-1 上執行一份配方
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程式化

從 Python 使用有兩種做法，看你要做的是什麼：

<a id="a-你身處執行中的-kt-serve-start---mode-lab-host-內部"></a>

#### A) 你的程式碼**就在** `kt serve start --mode lab-host` 裡面執行

例如自己的 HTTP route、外掛，或同一個程序裡的背景工作。用 FastAPI 的相依注入取得正在使用的 service：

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

被注入的 `service` 是發出請求的帳號的 `MultiNodeTerrariumService`；沒有帳號的伺服器只有一個。每種模式下都是同一個 class，沒有 worker 連線時 `connected_nodes()` 是空的。**你不能在 module load 時就呼叫 `get_service()`**：它要有一個請求才知道是誰在問。

<a id="b-你正在把-lab-host-嵌入自己的-python-程式"></a>

#### B) 你要把 lab-host **放進**自己的 Python 程式

你寫的是一個常駐程式或 Python 進入點，想直接管理好幾台電腦，不經過 FastAPI。那就像伺服器一樣，自己建起主機的節點和 worker 要連的位址：

<!-- kt-docs: not run: needs a connected worker -->
```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. 這台電腦的節點：它的引擎、你的 app 使用的 service、worker
    #    向它請求的內容，以及 worker 工作階段的副本。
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

生物的資料夾在主機上，worker 看不到。有兩個辦法：

1. **共用資料夾**：主機和 worker 掛上同一個網路磁碟，什麼都不用送。
2. **`studio.deploy`**：把生物的資料夾送過去：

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

改動後再送一次即可：檔案會放進獨立的資料夾，執行中的生物仍用自己的那份。
請一律使用回傳的路徑。

`AgentConfig` 是在程式裡直接建立、磁碟上沒有資料夾時，把物件傳過去就好：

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

一個*生態瓶*可以有分散在好幾台 worker 上的生物，用頻道連在一起。配方檔案裡（目前）不能寫每隻生物在哪一台；頁面的**執行位置**（或 `apply_recipe(..., on_node="worker-1")`）會把整份配方放到一台 worker 上，對話也存在那裡。它的生物和寫到的檔案會一起過去，放在配方資料夾旁邊的也會（`base_config: ../moss`）；超過 512 KB 的檔案送不過去，錯誤會說是哪一個。同一份配方可以在好幾台 worker 上執行：一個生物 id 同一時間只在一台上使用，第二個團隊會得到帶編號的 id（`coder_2`）。要讓一個生態瓶跨越好幾台，請在程式裡一隻一隻建立：

<!-- kt-docs: not run: needs a connected worker -->
```python
# worker-1 上一隻 alpha，worker-2 上一隻 bravo
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# 跨機器連接：兩邊都會有這個頻道，一邊送、一邊收，
# 主機也會記下它們連在一起。
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之後，`alpha` 與 `bravo` 就是一個**叢集**。清單、歷史、關係圖和聊天裡，它都像一個有兩隻生物的對話；實際上每台 worker 還是各有自己的引擎和紀錄檔。

## Resume

只有一隻生物時（在同一台 worker 上恢復，或換到另一台）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

跨越好幾台 worker 的團隊：把每個成員都寫出來，每台 worker 才會接回自己的那一部分，主機再把它們連起來：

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

省略 `members` 時，KT 會從存下的對話讀出成員。團隊執行期間，主機把團隊記在每個成員的檔案裡，所以斷電也不會遺失任何一個。`on_node` 也省略時，每個成員在自己的電腦上恢復。

電腦沒有連線的成員不會拖住其他成員：其他成員一起恢復，回應用 `absent` 列出缺少的生物，
等它們的電腦回來後會自動加入。對話已被你刪除的成員會略過。把對話帶到
另一台電腦上恢復時，它不帶原來的團隊。

已經在執行的對話，不論在主機還是 worker 上，都不會再恢復一次：回應就是
正在執行的那段對話，帶有 `"already_running": true`，`on_node` 是它所在的電腦，
不論請求指定了哪台電腦或哪個資料夾。團隊中仍在執行的成員保持原樣，其他成員會加入
它們。

> 你自己指定的電腦必須已連線。如果它不在線，你會拿到 `404 not a connected lab node`；
> 重新連線後再試，或指定另一台。

過程是這樣（完整說明見[概念](../concepts/laboratory.md)）：主機把手上那份對話的副本寫完整，傳給要恢復的 worker；worker 用它把生物建回來。之後發生的事照常送回主機的副本。

## 檔案與圖片

頁面只向主機請求；主機透過 worker 建立的連線，從存有檔案的電腦取來。worker 不需要開放
任何連接埠。

- 團隊在好幾個資料夾裡工作時（同一台或不同電腦），「工作區」分頁會在檔案上方寫出目前看的是
  哪一個，按下去就能換到其他的。生物動過的檔案會在那隻生物的電腦上開啟。
- 對話自己保存的圖片和其他檔案（`<session>.artifacts/`）會隨對話的紀錄一起
  複製到主機，worker 離線時仍然看得到。還沒來得及複製的會說明其電腦未連線，
  電腦回來後自動顯示。
- 訊息中以路徑指定的圖片，在該對話所在的電腦上讀取，絕不讀取主機的磁碟。那台電腦離線時
  會直接說明。
- 對話換到另一台電腦繼續時，圖片會在生物啟動之前送達。超過 8 MB 的檔案在啟動後
  接著送。
- 頻道訊息中的圖片會一起送到其他電腦上的生物，超過 2 MB 時會縮小。
- 其他檔案留在原處，直到你開啟或下載。下載沒有大小限制，影片可以跳轉；只要檔案沒有改變，
  中斷的下載可以接著下。
- 檔案分成小塊傳送，線路慢時同時在途的更少，聊天文字因此不會停下。連線中斷時，傳送以錯誤
  結束；沒有傳完的上傳不會留下檔案。
- 使用帳號時，帳號的資料夾限制在每台電腦上都有效。

## 對每台電腦都有效的設定

生物改動之前要不要詢問（包括**全部允許，之後不再問**），以及可以生成多少生物，是整個 KT 的設定。它們在主機上，
有變化時每個 worker 一兩秒內會跟上；離線時沿用最後聽到的。worker 那台電腦自己的同名設定，只對單獨在那裡執行的
KohakuTerrarium 有效。在 worker 上的生物的問題裡選**全部允許**，對所有電腦有效；
你[為一隻生物選的](asking-before-changes.md#單一生物)只對那一隻有效，不論它在哪台電腦上執行。主機或 worker 的 KohakuTerrarium 較舊時，worker 使用自己電腦上的設定。

## worker 離線時

斷線的 worker 會繼續執行它的生物，並自己重新加入。在那之前，主機
記得它在執行什麼：

- 它的生物、生物的 id 和對話仍然屬於它。其他 worker 報出同樣的
  名字會被忽略，新的生物會拿到別的 id。
- 橫跨到它的團隊，在它回來後立刻又是一個團隊。如果它的程序重新啟動過，
  或者主機也重新啟動過，主機會在那裡恢復執行中的團隊所缺少的成員。
- 期間記錄的內容會補送到主機的鏡像。
- `group_status` 仍然列出它的生物：依最後已知的狀態，並附上它離線的時間。其他群組工具
  不會做需要它的變更，並會說明原因；下一點除外。
- 你或其他生物可以移除它的生物和頻道，也可以停止它的生物；其他生物還可以暫停或強制停止
  它們。對團隊來說立即生效；worker 回來後才真正執行，主機重新啟動過也一樣。如果是其他
  生物要求的，而你在這期間把那隻生物設為特權，就不會動它；對話在這之後重新恢復過的
  生物也不會被停止。還在等那台電腦的停止，可以用啟動取消；暫停則用繼續取消。除此之外，
  啟動和繼續都需要那台電腦在線。
- 也可以停止或結束它的整個對話。對話在其他電腦上的部分立即停止，在這台電腦上的
  部分等它回來後才停止，主機重新啟動過也一樣。在那之前，對話會標出「回來後就會停止」
  或「回來後就會結束」；按「繼續執行」、啟動其中一隻生物，或在另一台電腦上恢復它，都可以取消。
- 團隊的其他部分繼續執行時，它的生物仍會以灰色留在團隊和關係圖裡，標出從何時起不在線，
  以及它回來後會做什麼。停止、啟動和移除都和其他生物一樣。關係圖不會顯示它們的輸出接到哪裡。
- 這個團隊的 id、名稱和在清單裡的位置都不變，即使離線的正是它第一個部分所在的電腦。聊天、
  頻道和關係圖顯示其餘的部分，也可以照常改名和停止。`GET /api/lab/status` 的 `going_on`
  列出這些團隊的 id。期間改的名稱、筆記，以及你在頻道裡標為決定的訊息，等電腦回來後都會送到。
- 團隊的頻道照常使用，就算團隊是在離線的那台電腦上開始的也一樣：其他生物繼續在裡面讀寫，你也可以
  新增、修改和移除頻道。
- 你分開的生物，在它們的電腦或主機回來之後仍然是分開的。
- 在瀏覽器和 ktui 裡，這種生物的對話顯示主機鏡像裡已有的內容，並標出內容截至什麼時間。
  鏡像裡沒有的，等 worker 回來後就會顯示。
- 它的[珍珠](canvas.md)和這段對話的記憶筆記也能從鏡像讀取，重新載入頁面後也一樣。你修改的文字會留在瀏覽器裡，等 worker 回來後儲存。筆記要等它回來才能修改；Drive、外掛，以及留給之後對話的筆記，都只在 worker 上。
- sub-agent 的對話也能從鏡像讀取。sub-agent 結束後，它的對話會傳送一次，排在其他所有內容之後，所以線路慢時
  可能要等一會兒；還沒送到的，等 worker 回來後就會顯示。KohakuTerrarium 版本較舊的 worker 不會傳送。
- 傳給它的生物的頻道訊息、`group_send` 訊息和接線輸出會在傳送方的電腦上等待，
  等它回來後依序送達，每則只送一次。等待沒有時間限制，
  訊息儲存在磁碟上，傳送方的電腦重新啟動也不會遺失；重新啟動之後，直接訊息和接線輸出
  在傳送方的對話恢復後繼續送出。生物在重新啟動後立刻在頻道裡說的話，如果其他電腦
  還沒重新開始監聽，也會同樣等待。如果接收方已被移除或不再監聽，會告訴傳送方。
  `group_status` 會讓生物看到它有幾則訊息在等待、傳給誰。
- 存下的對話列表把在那裡執行的標為 `機器不在線`。worker 回來後會
  恢復為執行中，它的程序在這期間重新啟動過也一樣。每個對話執行之前，頁面會寫正在恢復，
  `GET /api/lab/status` 的 `returning` 也會列出它。輪次因此被中斷的生物會留著已回答的內容，
  等你按**繼續**。
  如果主機也重新啟動過，這樣的生物會和主機上的一樣自己接著做；但 worker 是當掉或停電的話，
  仍然要等你按**繼續**。
  你先前停止的生物仍是停止的。`kt serve start --no-resume` 會同時關閉這兩者。
- 沒能恢復的對話會說明原因：在首頁和歷史中，團隊裡的生物還會顯示在圖和它的聊天裡
  （`沒能恢復`）。如果是可能會過去的問題，例如連線中斷或檔案仍被占用，會在 5 秒、15 秒、
  1 分鐘、3 分鐘和 10 分鐘後各再試一次，頁面會寫出下次的時間。資料夾不見了、檔案損壞，
  或每次都失敗的，則等你處理。`重試` 會立刻恢復，被中斷的輪次照上面說的接著做或等你按**繼續**；`略過` 則保持原樣，
  之後仍可以從歷史恢復。這段時間寫給這隻生物的訊息會等著它。

worker 也可能卡住，或者網路沒有斷開卻沒有任何回應。大約一個半心跳
（7.5 秒）沒有動靜之後，讀取它的生物會以 "machine 'worker-1' does not
answer" 結束。worker 傳來的任何內容都算動靜，所以慢速線路上的大量回應會
繼續等待。

只是回答得慢的 worker 不會耽誤其他人。清單、關係圖、頻道和團隊的聊天馬上打開，顯示它上次說的內容；
它的回答到了，新的內容就跟著出現。20 秒沒有回答時，它的名字旁會寫著 `上次得知的狀態`。只有
非那台 worker 不可的操作才會等它。

你傳給卡住或離線的 worker 上的生物或頻道的訊息不會遺失。會有一則提示說明訊息
正在等待；等 worker 恢復回應或重新加入後，訊息會依序送達，而且只送一次，就算你
已經關掉頁面也一樣。worker 離線時，聊天頁面把它的生物標為 `不在線`，你的訊息顯示
在輸入框上方，可以取回。在發現 worker 離線之前對問題給的回答也同樣等待，並且先於你之後寫的訊息生效。還沒回答的問題可以馬上回答，瀏覽器和終端機裡都一樣：主機會保存回答，問題上會寫著回答正在等待，worker 回來之前都可以取回。這樣的問題也留在**等你決定**以及各處的數字和通知裡，並寫著離線的電腦。如果對話改在另一個 worker 上繼續，訊息會送到那裡。訊息會在主機上一直等待，主機重新啟動也不會遺失，聊天頁面會顯示從何時開始等待。訊息送出時使用你的帳號當時擁有的權限；刪除對話時，等待中的訊息也會一併刪除。
如果 worker 的 KohakuTerrarium 版本較舊，卡住時還沒送達的內容會遺失。

你不必等它：把它的對話在另一個已連線的 worker 上恢復即可。
從那時起，這段對話就屬於那個 worker（或主機）。原來的 worker 回來後會停下自己的那一份，
並寫進自己的 log。它獨自做的事會成為同一個對話裡的一個分支；即使它的程序中途結束過，或者
這段對話那時已經停止，也是一樣：

- 如果 worker 正在回答時離線了，你的問題下面會有一行說明（`bay 正在回答這則訊息時離線了。`），
  直到有了答案或又說了別的話為止。不想等它，可以用瀏覽器裡的**在這裡重新回答**，或終端機裡的 `/regen`。
- 如果對話已經在別處繼續，顯示的仍然是那一邊。兩邊分開的地方會有一行說明發生了什麼
  （`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`），並可以切換到另一個分支再回來：
  瀏覽器裡是**顯示**和**返回**，終端機裡是那一行寫出的 `/branch` 指令。
- 在 host 的終端機裡，`kt resume` 也會列出 worker 上的對話和它的電腦，並在那個 worker 上恢復。 worker 離線時會說明。`kt resume 名稱 --here` 則改在主機上繼續，並有一行說明它原本在哪個 worker 上執行。
- 如果之後沒有人說過話，對話就直接接著 worker 做的內容繼續，前面有同樣的一行。
- 每次離線都有自己的一行和分支，每隻生物也各有自己的。只執行團隊一部分的 worker，只帶回它
  自己那些生物的對話。
- 圖片和珍珠會一起帶回來，sub-agent 的對話稍後也會跟上。生物改過的檔案留在那個 worker 的資料夾裡，分支結尾有一條說明告訴生物這件事。它的 Drive 和記憶在這期間的變化留在那個 worker 的檔案裡。

如果對話在這期間與別的合併或分開了，就沒有一個可以加上分支的對話。這時它會成為一個以 worker
命名的已儲存對話（`會議記錄 (worker-1)`）；KohakuTerrarium 版本較舊的 worker 也是如此。
已經刪除的對話不會留下任何內容。

主機重新啟動後，看到的幾乎一樣。主機在自己的對話資料夾裡記著哪些對話在哪台電腦上
執行，以及每台電腦最後在線的時間，所以那時不在線的 worker 會照原樣顯示：它的生物仍在原來的
團隊裡，標出同一個離線時間。如果主機是突然中斷的，這個時間最多會早五分鐘。worker 重新連線時，
主機會向它詢問正在執行的對話，以及它們和其他電腦共用的頻道。主機自己的對話在恢復之後會重新加入團隊。存下的對話仍然寫著它屬於哪個
worker，所以有兩份同時在執行時，另一份會停下，它獨自做的事同樣會成為一個分支。

## 常見工作流

### 把生物移出你的筆電

```bash
# 你寫程式的電腦照常用編輯器、終端機和網頁介面。
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# 遠端那台比較強的機器負責執行生物。
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# 在頁面上：新工作階段、執行於、gpu-box。
```

### 在 worker 上用 Codex

要讓 worker 擁有自己的 Codex 登入，請在 worker 上登入：

1. 設定 → **供應商** → 把**管理位置**設為你的 worker。
2. 按 **Codex** 旁邊的**登入**。會顯示 worker 的網址和代碼；在任何裝置上
   輸入代碼即可。
3. 登入資訊會落在
   `<worker --home-dir>/codex-auth.json`。
4. 在那台 worker 上啟動用 Codex 模型的生物，它就會用那台電腦自己的登入。

### 兩台筆電、共享 session

兩台筆電都打開第三台電腦的網頁（那台執行 `kt serve start --mode lab-host`），看到的是同樣的對話、同樣的生物，都能和它們聊天。紀錄檔存在執行生物的那台 worker，主機有一份副本。

### 分散式除錯

每台 worker 有自己的檔案和終端機。`worker-test` 上的生物跑 `pytest`，不會動到你寫程式的電腦；要看那邊的終端機，在主機的網頁上打開就好。

## 驗證連線

```bash
# 在主機上
curl http://localhost:8001/api/lab/status          # 連線中的 worker，以及離線的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每隻生物和它的機器
```

worker 連上了，卻看不到它的生物：看 worker 那邊的終端機輸出。啟動時的錯誤多半以 WARNING 寫在 worker 那邊，主機的 log 裡沒有。

## 疑難排解

| 症狀 | 可能原因 |
|---------|--------------|
| 生物執行在主機而不是 worker 上 | 請求沒有帶 `on_node`。請選擇該 worker；配方會整份在所選的電腦上執行，不會自動拆分到多台電腦。 |
| Worker 連上後立刻斷線 | token 不對。主機的 log 裡有一行 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 存下的檔案沒有記錄是哪一隻生物。請重新啟動那隻生物。 |
| `The host has no valid Codex login to lend to this machine` | worker 沒有自己的 Codex 登入，主機的又不存在或已過期。在主機上登入（`kt login codex`），再選一次模型；或者[在 worker 上登入](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登入已經失效。請再[在 worker 上登入](#在-worker-上用-codex)一次。 |
| `worker 'X' is not a connected lab node`（恢復時） | worker 斷線了。用 `kt lab-client …` 連回來再試。 |
| 遠端衍生時 `add_creature("./creature/")` 路徑形式失敗 | worker 看不到這個路徑。請共享檔案系統，或先呼叫 `studio.deploy.deploy_creature_to_node(...)`。 |

## 參考

- CLI：見 [`kt serve start`](../reference/cli.md) 與
  `kt lab-client --help`。
- HTTP API：建立對話的 endpoint 接受 `on_node`（啟動生物時寫在請求內容裡，金鑰和登入的 route 用 `?node=`）。見 [HTTP API 參考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（管理好幾台電腦）、`RemoteTerrariumService`（操作單一一台 worker）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（在自己的程式裡放一個 worker）。
- 概念：[多台電腦怎麼連在一起](../concepts/laboratory.md)，說明電腦之間怎麼傳送、對話怎麼同步、恢復代表什麼，以及登入怎麼借出。

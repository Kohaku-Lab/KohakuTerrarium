---
title: 使用多台電腦
summary: 一個 KT 用好幾台電腦：讓別台電腦加入、在上面跑生物、每台電腦各自的登入、跨電腦的生態瓶，以及電腦離線時會怎樣。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台電腦

Laboratory 讓一台**主機**管理在其他電腦（**worker**）上跑的生物。這一頁講怎麼用；為什麼這樣設計看[概念：Laboratory](../concepts/laboratory.md)。

只是要在另一台電腦的瀏覽器打開這個 KT、生物仍在這裡跑，看[在外面使用](use-from-outside.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 讓別台電腦加入 | 設定 → **電腦** → **讓別台電腦加入** | `/machines` | 在第一台電腦上 `kt serve start --mode lab-host` |
| 加入一台電腦 | 設定 → **電腦** → **複製指令** | `/machines` → **加一台電腦** 給要在那邊跑的一行 | 在第二台電腦上 `kt lab-client` |
| 在那台電腦啟動生物 | **新對話** → **執行位置** | | |
| 把那裡的生物加進對話 | **新增到對話** → **生物** | 關係圖頁 → `a` | |
| 給它自己的金鑰 | 設定 → **供應商** → **管哪台電腦：** | | 在那台電腦用它的 `KT_CONFIG_DIR` 跑 `kt login` |
| 中斷或封鎖 | 設定 → **電腦** → 那台的選單 | | |
| 讓被封鎖的重新加入 | 設定 → **電腦** → 那一列 → **解除封鎖** | | |

有別台電腦連著時才出現**執行位置**和**管哪台電腦：**。

## 什麼時候用

這些情況讓別台電腦加入：

- 想讓生物在另一台電腦跑，例如有 GPU 的電腦、沙盒虛擬機或雲端主機。
- 想讓某台電腦用**自己的**登入，例如另一份 Codex 或 ChatGPT 訂閱。沒有自己登入的 worker 借[主機的登入](#每個-worker-的-provider-憑證)。
- 想讓生物在另一台電腦讀寫檔案、跑指令、啟動 MCP 伺服器，而不是在放網頁的這台。

其他情況（一個人、一台電腦）用 `kt serve` 或 `kt app` 就好，簡單很多。

## 在頁面上讓電腦加入

設定 → **電腦** → **讓別台電腦加入**會打開一個位址，其他電腦從那裡加入這個 KT。預設是關的，打開立刻生效，不用重啟、不影響執行中的對話。

| 選擇 | KT 在哪裡等 |
|---|---|
| **在我家的網路裡**（建議） | 這台電腦在網路裡的位址，KT 自己找。連線[沒加密](#電腦之間的加密)。 |
| **只有這台電腦** | `127.0.0.1`：給這台電腦上的另一個 KT，或你自己的代理和通道用。 |

**更多**裡有連接埠（8100）、自己的位址和換通行碼。自己的位址可以是：

- 這台電腦的 IP（有好幾個時）：KT 在那裡等；
- 這台電腦的名稱：KT 等待位置不變、指令裡寫名稱；
- 你的反向代理或 tunnel 的 `ws://`、`wss://` 位址：只寫在指令裡。

**加一台電腦** → **複製指令**給你一行指令貼到另一台終端機；位址和通行碼已經在裡面。那台要先裝好 KT，安裝指令在**名稱與啟動…**裡。電腦用那台的名稱；同一視窗能取別名、換帳號，或做一行也會[登入時啟動](#登入時啟動-worker)的指令。

- **關掉時**電腦斷線，上面生物在那邊繼續，頁面先寫有幾隻。電腦顯示離線，再打開自己回來。
- **KT 重啟後**原本開著就再打開。
- **這台電腦位址變時** KT 改開新位址、頁面顯示。用舊位址加入的要再貼一次指令，頁面旁邊會說、那邊終端機也會；把這台電腦名稱填成自己位址，或在 route 器設固定位址就不用。
- **打不開時**（別的程式占埠或沒網路）頁面一句話說明，KT 自己再試。
- **另一台一直連不上？** 這台的防火牆可能擋了埠。Windows 第一次會問，請允許私人網路。
- **這台上的 WSL 和 Docker** 有自己的 `127.0.0.1`，用這個位址的指令在那行不通。Docker Desktop 可保持**只有這台電腦**、把 `host.docker.internal` 填成自己位址；WSL 選**在我家的網路裡**並讓 Windows 防火牆放行；只有 WSL 的 `mirrored` 網路模式下 `127.0.0.1` 才是 Windows 那個。
- **這台上的第二個 KT**：選了**在我家的網路裡**時要用頁面顯示的位址加入，不能用 `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到時會講正確位址。

開了帳號功能時只有管理員看得到和能改這個開關。設定 → **安全檢查**列出在網路上開著的位址，旁邊有關掉按鈕。

用 `--mode lab-host` 啟動的 KT 照選項一直開著，直到不加這選項重啟；這時頁面沒開關。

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

- `--mode lab-host`：除平常網頁外也收 worker 連進來。生物照常在主機跑，除非你替它選 worker。
- `--lab-bind host:port`：worker 要連的位址（WebSocket），要是 worker 連得到的。放網際網路時前面加 nginx 或 Cloudflare 處理 TLS。預設 `127.0.0.1:8100`，只有本機連得到。
- `--lab-token`：共用 token，worker 連入要出示、不對拒絕。沒指定時主機自己產生、存在 `<KT_CONFIG_DIR>/host-token` 並顯示 worker 加入指令。開帳號功能時每個帳號有自己的 worker，見[帳號的 worker](authentication.md#第-4-層使用者帳號)。
- `--home-dir`：換一個 `KT_CONFIG_DIR`。金鑰、登入、模型設定、MCP 伺服器和對話都在裡面。不寫就是 `~/.kohakuterrarium`。

網頁仍在 `--host:--port`（預設 `127.0.0.1:8001`），跟單機一樣；`--lab-bind` 是*另外*給 worker 的位址。

`kt host` 是簡寫，給一開始就要讓別台連到的伺服器：留在前景，網頁在 `0.0.0.0:8001`、worker 埠 `0.0.0.0:8100`。`kt serve start` 的選項，以及 `kt host` 的埠、token、設定資料夾，也能寫在環境變數或 `host.yaml`，見[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

## 連接一個 worker

在另一台電腦（或同台另一個 shell）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

選項：

- `--host`：直接連主機寫 `ws://<主機>:<lab 埠>`，這埠本身沒加密。前面有處理 TLS 的 Cloudflare 或 nginx 時寫對外 `wss://` 位址；反向代理支援 WebSocket 就能用。
- `--token`：和主機 `--lab-token` 一樣。
- `--name`：主機用這名稱認它，連線中的 worker 不能重複。不寫用電腦名稱。
- `--home-dir`：這台 worker **自己的**設定資料夾。每台要不同，金鑰（`api_keys.yaml`）、Codex 登入和對話才不混。要在 worker 用 Codex 一定要這樣。
- `--session-dir`：紀錄放別處；預設 `<home-dir>/sessions`。
- `--heartbeat-interval`：每幾秒告訴主機自己還在，預設 5。
- `--log-level`：log 詳細度，預設 `INFO`。

`kt client` 是同一個指令。位址、token、名稱和其他設定也能來自環境變數或 `client.yaml`，見[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

worker 連上後出現在設定 → **電腦**和每個**執行位置**清單。

第一次連就被拒絕的 worker 帶原因停止。連上過的 worker 每次斷線後一直重試（間隔最多十秒），主機拒絕時也一樣：token 改了它記拒絕原因，等自己的 token 再被接受就馬上重新加入。換 token 請重啟它。

主機和 worker 可以跑不同版本的 KohakuTerrarium。只看 laboratory 版本（一個獨立編號）：worker 的可和主機相同或更低。更高的拒絕並顯示 "the host is older than this machine: update KohakuTerrarium on the host"。所以更新先更新主機。因此加不進來的電腦列在主機的設定 → **電腦**。`GET /api/lab/status` 給主機和每個已連 worker 的 `lab_version`、`kt_version`。

各台時鐘可以不同。主機量每個 worker 時鐘差多少，對話清單和下次詢問沒回應服務的時間以主機時間為準。差一分鐘以上時設定 → **電腦**在旁邊說，`GET /api/lab/status` 的 `clock_ahead` 給秒數。對話內記錄保留寫它那台的時間。

還在跑 KohakuTerrarium 2 的 worker 能連、對話能讀，但要那台更新後上面生物才回應。

## 登入時啟動 worker

Windows、macOS、Linux 上 worker 能在你每次登入時自己連回來。沒打開前是關的。打開方式三種：

- 設定 → **電腦**：每台連線中的電腦有開關。
- 設定 → **電腦** → **加一台電腦** → **名稱與啟動…**：勾**每次登入那台電腦時，自己連回來**，複製的指令就這樣做。
- 在 worker 那台：

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` 立刻在背景啟動 worker。`uninstall` 結束它、保留資料夾。設定裡的開關只改下次登入行為，執行中的繼續。

- 要登入：電腦重開後你登入前 worker 不在線；登出時結束。不需系統管理員權限。
- Linux 上也能不登入：`sudo loginctl enable-linger <使用者>` 讓它登出後（含 ssh）繼續、隨電腦啟動。`install` 會印這指令。
- 位址、token、名稱存在 worker 資料夾的 `client.yaml`。系統啟動項和執行中指令列都沒有 token。macOS、Linux 只有你能讀；Windows 權限同所在資料夾。
- 資料夾是 `~/.kohakuterrarium`；同台另一個 worker 用 `~/.kohakuterrarium-workers/<名稱>`。加 `--home-dir` 時是那底下以 worker 名命名的資料夾。
- 輸出寫到資料夾的 `at-login/worker.log`。失敗或被拒時 5 秒後重啟，之後每次等待加倍、最長 10 分鐘。
- 更新 KohakuTerrarium 後啟動新版。當初安裝用的 Python 不見時 `status` 和設定頁會說；重裝一次就可以。
- 輪換配對 token 時，連線中且登入啟動的 worker 拿到新的。其他請用新 token 再 `install`。你自己指定給主機的 token 在主機重啟後再生效，輪換出來的不傳給它們。

Windows 把項目存在你使用者的 `Run` 機碼，也能在「啟動應用程式」清單關掉，名稱 **KohakuTerrarium worker**（用 pip 直接裝進 Python、沒虛擬環境時是 **pythonw**）；macOS 存 `~/Library/LaunchAgents`。macOS「登入項目」關掉也有效，但 `status` 和設定頁仍顯示開。Linux 存成使用者 systemd unit 放 `~/.config/systemd/user`；`systemctl --user disable` 關掉。需要你自己登入（螢幕前或 ssh，不能 `su`），container 裡沒這功能。

Linux 上同指令加 `sudo` 裝[整台電腦的 unit](deployment-systemd.md)。它隨電腦啟動、在 `/var/lib` 下有自己資料夾。

在 Linux 上，同一個指令加上 `sudo` 則會安裝[整台電腦的 unit](deployment-systemd.md)。
它隨電腦啟動，並在 `/var/lib` 底下有自己的資料夾。

## 電腦之間的加密

主機的埠本身沒加密。兩台用 `ws://` 時中間網路的人讀得到傳輸內容：token、對話、主機借出的模型登入。這種連線照常能用；主機和 worker 在 log 寫警告，設定頁把這台列在開放項目，`GET /api/lab/status` 它那列是 `private: false`。

同一台電腦、VPN 裡或 SSH 通道沒影響。其他情況照[反向代理部署](deployment-reverse-proxy.md)在主機前加 TLS，worker 用 `wss://`。對 KohakuTerrarium 來說 VPN 和其他網路沒分別，所以警告仍出現。

## 每個 worker 的 provider 憑證

設定 → **供應商**有一個**管哪台電腦：**選單，挑你在編哪一台的憑證。

- **這台電腦**：金鑰和 Codex 登入存主機（lab-host 的 `KT_CONFIG_DIR`）。
- **某台 worker**：金鑰和 Codex 登入送到那台、存它自己 `--home-dir`。登入 [Codex](#在-worker-上用-codex) 時頁面顯示 worker 的網址和代碼。

先找自己的再找主機的：`worker-gpu-1` 上生物要 OpenAI 金鑰時依序看

1. `worker-gpu-1` 自己的 `<--home-dir>/api_keys.yaml`
2. worker 上的 `OPENAI_API_KEY` 環境變數
3. 主機存的金鑰，前兩處都沒有才問。

主機只在需要時借出登入：在那台啟動生物、套配方、恢復對話或換模型時，而且只借那些模型用得到的（含 sub-agent 和壓縮模型）。生物設定檔在 worker、主機讀不到時借 worker 要的，最多八個。預設模型和壓縮模型服務所有生物：啟動過生物的 worker 都能借到它們的登入，之後才選的模型也是。沒指定模型的生物用 worker 預設模型，worker 沒設用主機的。

借出的登入 worker 隨時能再拿，所以用自己模型的 sub-agent 幾小時後也能啟動。你在主機刪或改的金鑰，借出 30 秒後 worker 下次用到就換掉。

Codex 登入只借短期 token；過期後 worker 再向主機要。worker 重啟後要再啟動一次生物或選一次模型才重新借到。不想依賴主機就在 worker 登入 Codex。

worker 只能向主機要跑生物所需的內容，對其他 worker 只能收發頻道訊息。worker 上生物能請主機在另一台 worker 開孩子，但不能在主機本身開。

## 在 worker 上開生物

### 從頁面

在**新對話**裡**執行位置**列主機和連線中的 worker，預設主機。選的 worker 斷線時再選一次。挑 worker、生物和工作資料夾按**啟動**。**瀏覽…** 顯示那台上的資料夾（從家目錄起）。可選生物從那台重新載入：它裝的套件和本地設定位置（那台的 `KT_CREATURES_DIRS`、`./creatures`、`./agents`）。這個 KT 有而那台沒有的接在後面並說啟動時帶過去什麼：這 KT 的套件用這裡版本裝過去，資料夾生物傳過去。換 worker 清掉先前選擇。載入失敗時視窗說原因、不顯示選項。

`GET /api/configs/creatures?on_node=<worker>` 給同一份清單；不帶 `on_node` 是主機的。worker 清單裡 `from_here` 標來自這 KT 的項目，`installs` 是啟動時會裝的套件。頁面會送：

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

不帶 `on_node` 或寫 `_host` 就在主機跑。

`config_path` 也能是套件參照如 `@kt-biome/creatures/general`。選的 worker 用自己裝的套件解析；主機不用有同樣套件或目錄。只有這 KT 有的套件先裝到 worker（團隊也是），前提帳號能裝套件；`POST /api/registry/bring` 帶 `name`、`on_node` 只做這件事。資源庫的電腦清單決定顯示、安裝、更新、移除哪台套件。worker 本機用 `kt install @kt-biome`；有自訂 home 時 `KT_CONFIG_DIR` 要同 worker 的 `--home-dir`。其他檔案路徑要是 worker 上的絕對路徑。生物模型需要那台沒有的套件時聊天會說哪個並有按鈕裝過去。

執行中對話裡**新增生物**也有**執行位置**。另一台的生物在你選的資料夾啟動、透過頻道加入：既有頻道或新的 `team`。

其他電腦的對話在網頁、手機、ktui 跟本機一樣用：改名、釘選、搜尋、匯出、搬到那台另一專案、從中間開新對話繼續（新的也在那台）。跨好幾台的團隊在每台同名；它列在本機那部分的專案下；其他部分所在專案說這團隊也在那裡工作、按一下打開。團隊不能搬專案、也不能從中間繼續。

### 從 HTTP API

建對話的 endpoint 都收 `on_node` 決定在哪台跑。之後對某隻做的事 KT 自己送到它所在電腦。

```bash
# 在 worker-gpu-1 上跑一份配方
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程式方式

Python 裡兩種做法，看你要什麼：

<a id="a-你身處執行中的-kt-serve-start---mode-lab-host-內部"></a>

#### A) 你的程式**就在** `kt serve start --mode lab-host` 裡跑

例如自己的 HTTP route、外掛，或同 process 的背景工作。用 FastAPI 相依注入拿目前的 service：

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

注入的 `service` 是發請求帳號的 `MultiNodeTerrariumService`；沒帳號的伺服器只有一個。各模式下同一個 class，沒 worker 連時 `connected_nodes()` 是空的。**不能在 module load 時呼叫 `get_service()`**：要有請求才知道誰在問。

<a id="b-你正在把-lab-host-嵌入自己的-python-程式"></a>

#### B) 你要把 lab-host **放進**自己的 Python 程式

寫常駐程式或 Python 進入點、直接管好幾台、不經 FastAPI。像伺服器一樣自己建主機節點和 worker 連的位址：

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

生物資料夾在主機、worker 看不到。兩個辦法：

1. **共用資料夾**：主機和 worker 掛同一網路磁碟，什麼都不用送。
2. **`studio.deploy`**：把生物資料夾送過去：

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

改了再送一次：檔案放獨立資料夾，執行中的生物仍用自己那份。請一律用回傳路徑。

`AgentConfig` 在程式裡直接建、磁碟沒資料夾時，把物件傳過去就好：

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

一個*生態瓶*能有分散在幾台 worker 的生物、用頻道接起。配方檔（目前）不能寫每隻在哪台；頁面**執行位置**（或 `apply_recipe(..., on_node="worker-1")`）把整份配方放一台，紀錄也存那裡。它的生物和寫到的檔案一起過去，放配方資料夾旁的也是（`base_config: ../moss`）；超過 512 KB 的檔案送不過去，錯誤說哪個。同一配方能在幾台上跑：一個生物 id 同時只在一台用，第二個團隊拿帶號 id（`coder_2`）。要讓一個生態瓶跨多台，請在程式裡一隻隻建：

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

`connect` 後 `alpha`、`bravo` 就是一個**叢集**。清單、歷史、關係圖、聊天裡都像一個有兩隻的對話；實際每台各有引擎和紀錄檔。

## 恢復

只有一隻時（同台恢復或換台）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

跨幾台的團隊：寫出每個成員，每台才接回自己那份，主機再接起來：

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

省略 `members` 時 KT 從存下的對話讀成員。團隊跑著時主機把團隊記在每個成員的檔案，斷電不丟任何一個。`on_node` 也省略時每個成員在自己電腦恢復。

電腦沒連的成員不拖其他：其他一起恢復，回應用 `absent` 列缺的生物，電腦回來自動加入。你刪掉對話的成員略過。把對話帶到另一台恢復時不帶原團隊。

已經在跑的對話（主機或 worker）不會再恢復一次：回應是正在跑的那段，帶 `"already_running": true`，`on_node` 是它所在電腦，不管請求指定哪台或哪個資料夾。團隊中仍在跑的成員保持、其他加入它們。

> 你自己指定的電腦要已連線。離線會拿到 `404 not a connected lab node`；重新連上再試或指定另一台。

過程（完整看[概念](../concepts/laboratory.md)）：主機把手上那段紀錄副本寫完整、傳給恢復的 worker；worker 用它建回生物。之後照常送回主機副本。

## 檔案和圖片

頁面只向主機要；主機透過 worker 建的連線從有檔案的電腦拿。worker 不用開任何埠。

- 團隊在幾個資料夾工作（同台或不同台）時「工作區」分頁在檔案上方寫現在看哪個、按一下換。生物動過的檔案在那隻的電腦開。
- 對話自己存的圖和其他檔案（`<session>.artifacts/`）隨紀錄複製到主機，worker 離線也看得到。還沒複製到的說電腦沒連、回來自動顯示。
- 訊息裡用路徑指的圖在該對話所在電腦讀，絕不讀主機磁碟。那台離線時直接說。
- 對話換到另一台繼續時圖在生物啟動前送到。超過 8 MB 的啟動後接著送。
- 頻道訊息的圖一起送到別台生物，超過 2 MB 縮小。
- 其他檔案留原處直到你開或下載。下載沒大小限制、影片可跳轉；檔案沒變的話中斷的下載能接著下。
- 檔案分小塊傳，線路慢時在途少，聊天文字不停。連線中斷傳送以錯誤結束；沒傳完的上傳不留檔案。
- 用帳號時帳號的資料夾限制每台都有效。

## 對每台電腦都有效的設定

生物改東西前要不要問（含**全部允許，之後不再問**）、能開多少幫手，是整個 KT 的設定。它們在主機，有變化每個 worker 一兩秒內跟上；離線時沿用最後聽到的。worker 那台自己的同名設定只對單獨在那跑的 KohakuTerrarium 有效。在 worker 上生物的問題選**全部允許**對所有電腦有效；你[為一隻生物選的](asking-before-changes.md#單一生物)只對那隻有效、不管在哪台。主機或 worker 的 KohakuTerrarium 舊時 worker 用自己電腦的設定。

## worker 離線時

斷線的 worker 繼續跑它的生物、自己重新加入。在那之前主機記得它在跑什麼：

- 它的生物、id、對話仍屬於它。別的 worker 報同名會忽略，新生物拿別的 id。
- 跨到它的團隊回來後立刻又是一隊。它的 process 或主機重啟過的話，主機在那恢復執行中團隊缺的成員。
- 期間記的內容補送主機鏡像。
- `group_status` 仍列它的生物：按最後已知狀態附離線時間。其他群組工具不做需要它的變更並說原因；下一點除外。
- 你或別隻能移除它的生物和頻道、停它的生物；別隻也能暫停或強制停。對團隊立即生效；worker 回來才真做，主機重啟過也一樣。別隻要求、而你期間設那隻為特權就不動它；之後重新恢復過的生物也不停。等那台的停止可用啟動取消、暫停用繼續取消。除此外啟動和繼續都要那台在線。
- 也能停或結束整段對話。別台那部分立即停，這台的等回來才停（主機重啟過也是）。之前對話標「回來後就會停止」或「回來後就會結束」；按「繼續執行」、啟動其中一隻、或在另一台恢復都能取消。
- 團隊其他部分繼續時它的生物仍灰色留在團隊和關係圖、標何時起離線和回來後做什麼。停、啟、移除同其他生物。關係圖不顯示它們輸出接哪。
- 團隊的 id、名稱、清單位置不變，就算離線的是它第一部分那台。聊天、頻道、關係圖顯示其餘部分、照常改名停止。`GET /api/lab/status` 的 `going_on` 列這些團隊 id。期間改的名稱、筆記和你標決定的訊息回來後都送到。
- 團隊頻道照常用，就算團隊在離線那台開始：其他生物繼續讀寫，你能加改刪頻道。
- 你拆開的生物在電腦或主機回來後仍拆開。
- 瀏覽器和 ktui 裡這種生物的對話顯示主機鏡像已有內容、標截至時間。鏡像沒有的回來後顯示。
- 它的[珍珠](canvas.md)和這段對話的記憶筆記也能從鏡像讀、重新整理後也是。你改的文字留瀏覽器、回來後存。筆記要回來才能改；Drive、外掛、留給之後對話的筆記只在 worker。
- sub-agent 對話也能從鏡像讀。結束後傳一次、排在最後，線路慢時可能等一下；沒送到的回來後顯示。舊版 worker 不傳。
- 傳給它生物的頻道訊息、`group_send`、接線輸出在傳送方電腦等、回來後按序送、各一次。沒時間限制、存在磁碟、傳送方重啟不丟；重啟後直接訊息和接線輸出在傳送方對話恢復後繼續。重啟後立刻在頻道講的話，別台沒重新聽的也等。接收方被移除或不聽了告訴傳送方。`group_status` 讓生物看幾則在等、給誰。
- 存下的對話清單把在那跑的標 `電腦離線`。回來後恢復執行中（process 期間重啟過也是）。每段恢復前頁面寫正在恢復，`GET /api/lab/status` 的 `returning` 也列。因此中斷輪次的生物留著已答內容、等你按**繼續**。主機也重啟過的話，這種生物和主機上的一樣自己接著；但 worker 當掉或停電的仍要你按**繼續**。你之前停的生物仍停。`kt serve start --no-resume` 兩個都關。
- 沒能恢復的對話會說原因：首頁和歷史裡，團隊中的生物還顯示在圖和它聊天裡（`沒能恢復`）。可能過得去的問題（連線中斷、檔案被占）在 5 秒、15 秒、1 分、3 分、10 分後各再試，頁面寫下次時間。資料夾沒了、檔案壞、或每次都失敗的等你處理。`重試` 立刻恢復，中斷輪次照上面接著或等**繼續**；`略過` 保持原樣、之後仍能從歷史恢復。期間寫給這隻的訊息等它。

worker 也可能卡住，或網路沒斷但沒回應。大約一個半心跳（7.5 秒）沒動靜後，讀它生物的以 "machine 'worker-1' does not answer" 結束。worker 傳的任何內容算動靜，所以慢線路大量回應繼續等。

只是回得慢的 worker 不耽誤別人。清單、關係圖、頻道、團隊聊天馬上打開顯示它上次講的；回答到了新內容跟著出現。20 秒沒回時名字旁寫 `上次得知的狀態`。只有非那台不可的操作等它。

你傳給卡住或離線 worker 上生物或頻道的訊息不會丟。有提示說訊息在等；worker 恢復回應或重新加入後按序送、各一次，就算你關頁面也是。worker 離線時聊天頁把它生物標 `不在線`，你的訊息顯示在輸入框上方、能取回。發現離線前回答的問題同樣等、且先於之後寫的訊息生效。還沒回的問題能立刻回，瀏覽器和終端機一樣：主機保存回答，問題寫回答在等、worker 回來前能取回。這種問題也留在**等你決定**和各處數字通知、寫離線電腦。對話改在別台繼續時訊息送那裡。訊息在主機一直等、主機重啟不丟，聊天頁顯示何時起等。訊息送出用你帳號當時權限；刪對話時等待訊息一併刪。如果 worker 版本舊，卡住時沒送到的會丟。

你不必等它：把它的對話在另一台已連 worker 上恢復。從那時起這段對話屬那台（或主機）。原 worker 回來停自己那份、寫進 log。它獨自做的事變同一對話的分支；就算 process 中途結束過、或對話那時已停也是：
你不必等它：把它的對話在另一個已連線的 worker 上恢復就可以。
從那時起，這段對話就屬於那個 worker（或主機）。原來的 worker 回來後會停下自己的那一份，
並寫進自己的 log。它獨自做的事會成為同一個對話裡的一個分支；即使它的 process 中途結束過，或者
這段對話那時已經停止，也是一樣：

- worker 回答到一半離線的話，你問題下面有一行（`bay 正在回答這則訊息時離線了。`），直到有答案或又講了別的。不想等可以瀏覽器按**在這裡重新回答**、終端機 `/regen`。
- 對話已在別處繼續的話仍顯示那邊。分開處有一行說發生什麼（`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`）、能切另一分支再回來：瀏覽器**顯示**和**返回**，終端機是那行寫的 `/branch`。
- host 終端機裡 `kt resume` 也列 worker 上的對話和電腦、在那台恢復。 worker 離線會說。`kt resume 名稱 --here` 改在主機繼續、有一行說原本在哪台。
- 之後沒人講話的話對話直接接 worker 做的繼續，前面有同樣一行。
- 每次離線有自己一行和分支，每隻生物各有。只跑團隊一部分的 worker 只帶回它自己生物的對話。
- 圖片和珍珠一起帶回，sub-agent 對話稍後跟上。生物改過的檔案留 worker 資料夾，分支結尾一條說明告訴生物。它的 Drive 和記憶期間變化留 worker 檔案裡。

對話期間和別的併或拆過時，沒有可加分支的對話。它變成以 worker 命名的存下對話（`會議記錄 (worker-1)`）；舊版 worker 也如此。刪掉的對話不留任何內容。

主機重啟後看到幾乎一樣。主機在紀錄資料夾記哪段在哪台跑、每台最後在線時間，所以那時離線的 worker 照原樣顯示：生物仍在原團隊、標同一離線時間。主機突然中斷的話這時間最多早五分鐘。worker 重連時主機問它正在跑的對話和跟別台共用的頻道。主機自己的對話恢復後重新加入團隊。存下的對話仍寫屬哪台，所以兩份同時跑時另一份停、獨自做的也變分支。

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

要讓 worker 有自己的 Codex 登入，在 worker 上登入：

1. 設定 → **供應商** → **管哪台電腦：**設成你的 worker。
2. 按 **Codex** 旁的**登入**。顯示 worker 的網址和代碼；任何裝置輸入代碼就可以。
3. 登入資訊落在 `<worker --home-dir>/codex-auth.json`。
4. 在那台啟動用 Codex 模型的生物，它用那台自己的登入。

### 兩台筆電、共享對話

兩台筆電都開第三台（跑 `kt serve start --mode lab-host`）的網頁，看到一樣的對話和生物、都能聊。紀錄檔存在跑生物的 worker，主機有副本。

### 分散式除錯

每台 worker 有自己的檔案和終端機。`worker-test` 上生物跑 `pytest` 不動你寫程式的電腦；要看那邊終端機在主機網頁打開就好。

## 驗證連線

```bash
# 在主機上
curl http://localhost:8001/api/lab/status          # 連線中的 worker，以及離線的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每隻生物和它在哪台電腦
```

worker 連上卻看不到生物：看 worker 那邊終端機輸出。啟動錯誤多以 WARNING 寫在 worker 那邊、主機 log 沒有。

## 疑難排解

| 症狀 | 可能原因 |
|---------|--------------|
| 生物跑在主機不是 worker | 請求沒帶 `on_node`。選那台；配方整份在所選電腦跑、不自動拆。 |
| worker 連上立刻斷 | token 不對。主機 log 有 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 存檔沒記是哪隻。重啟那隻。 |
| `The host has no valid Codex login to lend to this machine` | worker 沒自己的 Codex 登入、主機的又沒有或過期。主機登入（`kt login codex`）再選一次模型；或[在 worker 上登入](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登入失效。再[在 worker 上登入](#在-worker-上用-codex)一次。 |
| `worker 'X' is not a connected lab node`（恢復時） | worker 斷線。用 `kt lab-client …` 連回再試。 |
| 遠端開生物時 `add_creature("./creature/")` 路徑寫法失敗 | worker 看不到這路徑。共享檔案系統，或先呼叫 `studio.deploy.deploy_creature_to_node(...)`。 |

## 參考

- 命令列：見 [`kt serve start`](../reference/cli.md) 和 `kt lab-client --help`。
- HTTP API：建對話 endpoint 收 `on_node`（啟動生物寫請求內容，金鑰和登入 route 用 `?node=`）。見 [HTTP API 參考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（管多台）、`RemoteTerrariumService`（操作單一 worker）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（在自己程式放一個 worker）。
- 概念：[多台電腦怎麼連在一起](../concepts/laboratory.md)，講電腦間怎麼傳、對話怎麼同步、恢復代表什麼、登入怎麼借出。

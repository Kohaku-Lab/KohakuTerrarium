---
title: Laboratory（多節點）
summary: 跨兩台以上機器執行 KohakuTerrarium：`kt host` + `kt lab-client`、每個 worker 的憑證、程式化使用、多節點生態瓶、與 resume。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# Laboratory（多節點）

Laboratory 層讓一個**主機**行程協調執行在遠端 **worker** 機器
上的生物。本指南是實用 how-to。設計理由請見
[概念 → Laboratory](../concepts/laboratory.md)。

只是要在另一台電腦的瀏覽器打開這個 KT、生物仍在這裡執行，請看[在外面使用](use-from-outside.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 讓其他機器加入 | 設定 → **機器** → **讓別台機器加入** | | 在第一台機器上 `kt serve start --mode lab-host` |
| 加入一台機器 | 設定 → **機器** → **複製指令** | | 在第二台機器上 `kt lab-client` |
| 在那台機器上啟動生物 | **新工作階段** → **執行位置** | | |
| 給它自己的金鑰 | 設定 → **供應商** → **管理位置** | | 在那台機器上以它的 `KT_CONFIG_DIR` 執行 `kt login` |
| 中斷或封鎖 | 設定 → **機器** → 那台機器的選單 | | |
| 讓被封鎖的機器重新加入 | 設定 → **機器** → 那一列 → **解除封鎖** | | |

可以讓別台機器加入時，或加入過的機器不在線時，才會出現 **執行位置** 與 **管理位置**。

## 何時使用

在以下情況讓別台機器加入：

- 你想讓生物在和 UI 不同的機器上執行（GPU 機器、sandbox VM、
  雲端節點）。
- 你想讓某台機器用**自己的**登入（例如另一份 Codex 或 ChatGPT
  訂閱）。沒有自己登入的 worker 會借用
  [主機的登入](#每個-worker-的-provider-憑證)。
- 你想讓生物的檔案系統動作（workspace 檔案、subprocess shell、
  MCP 伺服器）落在和 dashboard 不同的主機上。

其他情境（單使用者、單機）請繼續用 `kt serve` / `kt web` /
`kt app`，它們比較簡單。

## 在頁面上讓機器加入

設定 → **機器** → **讓別台機器加入** 會打開一個位址，其他電腦從那裡加入這個 KT。
預設是關的，打開後立刻生效，不用重新啟動，也不影響正在執行的工作階段。

| 選擇 | KT 在哪裡等待 |
|---|---|
| **在我家的網路裡**（建議） | 這台電腦在網路裡的位址，由 KT 自己找到。連線[沒有加密](#機器之間的加密)。 |
| **只有這台電腦** | `127.0.0.1`：給這台電腦上的另一個 KT，或你自己的代理和通道用。 |

**更多** 裡有連接埠（8100）、自己的位址和換新的通行碼。自己的位址可以是：

- 這台電腦的 IP 位址（有好幾個時）：KT 在那裡等待；
- 這台電腦的名稱：KT 等待的位置不變，指令裡寫這個名稱；
- 你的代理或通道的 `ws://`、`wss://` 位址：只寫在指令裡。

**加一台機器** → **複製指令** 給你一行指令，貼到另一台電腦的終端機；位址和通行碼已經在
裡面。那台電腦要先裝好 KT，安裝用的指令在 **名稱與啟動…** 裡。機器會用那台電腦的名稱；同一個
視窗可以取別的名稱、換成另一個帳戶，或做一行也會[在登入時啟動](#登入時啟動-worker)的指令。

- **關掉時** 機器會斷線，上面的生物會在那邊繼續，頁面會先寫出有幾隻。機器顯示為不在線，
  再打開之後會自己回來。
- **KT 重新啟動後** 如果原本是開的，就會再打開。
- **這台電腦的位址改變時** KT 會改開在新的位址，頁面也會顯示它。用舊位址加入的機器要再貼
  一次指令；把這台電腦的名稱填成自己的位址，或在路由器設固定位址，就不必這樣。
- **打不開時**（別的程式正在用那個連接埠，或沒有網路），頁面會用一句話說明，KT 也會自己再試。
- **另一台電腦一直連不上？** 這台電腦的防火牆可能擋住了連接埠。Windows 第一次會詢問，請
  允許私人網路。
- **這台電腦上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以用這個位址的指令在那裡行不通。
  Docker Desktop 可以保持 **只有這台電腦**，並把 `host.docker.internal` 填成自己的位址；
  WSL 請選 **在我家的網路裡**，並讓 Windows 的防火牆放行那個連接埠；只有在 WSL 的
  `mirrored` 網路模式下，`127.0.0.1` 才是 Windows 的那一個。
- **這台電腦上的第二個 KT**：選了 **在我家的網路裡** 時，要用頁面上顯示的位址加入，不能用
  `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到時，會說出正確的位址。

啟用使用者帳戶時，只有管理員看得到開關，也只有管理員能改。設定 → **檢查** 會列出在你網路上
開著的位址，旁邊就有關掉它的按鈕。

用 `--mode lab-host` 啟動的 KT 會照它的旗標開著，直到不加這個旗標重新啟動；這時頁面沒有開關。

## 從命令列啟動主機

```bash
# 前景（設定時建議用）
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# Daemon（生產，從 terminal 退出）
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

旗標：

- `--mode lab-host`：在正常 web stack 之外接受 worker 連線。
  生物照常在主機上執行，除非你為它選擇一個 worker。
- `--lab-bind host:port`：worker 連線到的 WebSocket 端點。
  使用 worker 可達的 bind 位址；生產環境請放在 nginx /
  Cloudflare 後面做 TLS 終結。預設是 `127.0.0.1:8100`，只有這台
  電腦連得到。
- `--lab-token`：shared secret。每個 worker 在 Hello
  handshake 中出示這個；token 不符會被拒絕。未指定時主機會自己產生
  一個，存在 `<KT_CONFIG_DIR>/host-token`，並顯示 worker 加入所用的
  指令。啟用使用者帳戶時，每個帳戶有自己的 worker，見
  [帳戶的 worker](authentication.md#第-4-層使用者帳戶)。
- `--home-dir`：重新指定 `KT_CONFIG_DIR`。API key、OAuth
  token、LLM profile、MCP 伺服器、session 都住在這底下。省略
  時預設 `~/.kohakuterrarium`。

網頁 UI 仍然在 `--host:--port`（預設 `127.0.0.1:8001`）服務，
與單機模式完全一樣；`--lab-bind` 是給 worker 連線的*第二個*
listener。

`kt host` 是簡短的寫法，給一開始就要讓其他機器連到的伺服器用：它留在前景，網頁在
`0.0.0.0:8001`，worker 的埠在 `0.0.0.0:8100`。`kt serve start` 的旗標，以及
`kt host` 的埠、token 和設定資料夾，也可以寫在環境變數或 `host.yaml` 裡，見
[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

## 連接一個 worker

在另一台機器上（或同一台的另一個 shell）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

旗標：

- `--host`：直接連主機時用 `ws://<主機>:<lab 埠>`；該埠本身
  沒有 TLS。如果前面有加上 TLS 的 Cloudflare 或 nginx 代理，
  就填公開的 `wss://` 端點；Lab 協定可以不變樣地穿越懂
  WebSocket 的代理。
- `--token`：必須與主機的 `--lab-token` 相符。
- `--name`：主機認識這個 worker 用的 node id。在連線的
  workers 中必須唯一。不給時用那台電腦的名稱。
- `--home-dir`：**每個 worker 各自的** 設定 home。給每個
  worker 自己的目錄，這樣它們的 `api_keys.yaml`、Codex OAuth
  token 與 session 檔案才不會撞在一起。從 worker 使用 Codex
  時，這是唯一合理的做法。
- `--session-dir`：選用 override；預設 `<home-dir>/sessions`。
- `--heartbeat-interval`：兩次心跳之間的秒數，預設 5。
- `--log-level`：worker 寫進記錄的等級，預設 `INFO`。

`kt client` 是同一個指令。位址、token、名稱和其他設定也可以來自環境變數或 `client.yaml`，見
[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

worker 連上後，會出現在設定 → **機器**，以及每一個**執行位置**清單裡。

第一次連線就被拒絕的 worker 會帶著原因停止。連上過的 worker
在每次斷線後都會一直重試，間隔最多十秒，主機拒絕它時也一樣：token 改變後它
會記錄拒絕原因，等自己的 token 再次被接受就立刻重新加入。要換
token，請重新啟動它。

主機和 worker 可以執行不同版本的 KohakuTerrarium。只看 laboratory
版本，它是一個單獨的編號：worker 的可以和主機相同或更低。更高的會被
拒絕，並顯示 "the host is older than this machine: update
KohakuTerrarium on the host"。所以更新時先更新主機。因此不能加入的機器，
會列在主機的設定 → **機器**裡。`GET
/api/lab/status` 會給出主機和每個已連線 worker 的 `lab_version` 與
`kt_version`。

還在執行 KohakuTerrarium 2 的 worker 可以連線，它的工作階段也能閱讀，
但要等那台機器更新 KohakuTerrarium 之後，上面的 creature 才會回應。

## 登入時啟動 worker

在 Windows、macOS 和 Linux 上，worker 可以在你每次登入那台電腦時自己連回來。沒有打開
之前它是關著的。打開的方式有三種：

- 設定 → **機器**：每台連線中的機器有一個開關。
- 設定 → **機器** → **加一台機器** → **名稱與啟動…**：勾選**每次登入那台電腦時，自己連回來**，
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
（在螢幕前或透過 ssh，不能用 `su`），容器裡沒有這個功能。

在 Linux 上，同一個指令加上 `sudo` 則會安裝[整台電腦的 unit](deployment-systemd.md)。
它隨電腦啟動，並在 `/var/lib` 底下有自己的資料夾。

## 機器之間的加密

主機的埠本身沒有加密。兩台電腦之間用 `ws://` 時，中間網路上的其他人
可以讀到傳輸的內容：token、對話，以及主機借出的模型登入資訊。這樣的
連線照常可用；主機和 worker 會在日誌裡寫一條警告，設定頁會把這台機器
列在開放的項目中，`GET /api/lab/status` 裡它的那一列是
`private: false`。

在同一台電腦上、在 VPN 裡或透過 SSH 通道時沒有影響。其他情況請依
[反向代理部署](deployment-reverse-proxy.md) 在主機前面加上 TLS，並讓
worker 使用 `wss://` 位址。對 KohakuTerrarium 來說 VPN 和其他網路沒有
區別，所以警告仍會出現。

## 每個 worker 的 provider 憑證

設定 → **供應商** 有一個**管理位置**選單，用來挑選
你正在編輯哪個節點的憑證儲存。

- **Host**：key + Codex token 落在主機（lab-host 行程的
  `--home-dir`）。
- **某個 worker 的名字**：key + Codex 登入透過 Lab APP 路由
  到該 worker；worker 寫到自己的 `--home-dir`。登入
  [Codex](#在-worker-上用-codex) 時，頁面會顯示 worker 的網址和代碼。

Local-first 的查找代表 `worker-gpu-1` 上的生物會這樣找它的
OpenAI key：

1. `worker-gpu-1` 自己的 `<--home-dir>/api_keys.yaml`
2. worker 上的 `OPENAI_API_KEY` 環境變數
3. 主機的 identity 儲存（透過 Lab APP `studio.identity`
   namespace），只有在 (1) 和 (2) 都 miss 的情況下。

主機在為該 worker 啟動生物、套用 recipe、resume session 或切換模型期間借出登入資訊：
其中指定的模型所用的那些，包括子代理和壓縮所用的模型。如果生物的設定放在 worker 上，
主機讀不到，便借出 worker 所要的登入資訊，最多八個。預設模型和壓縮用的模型為所有生物服務：
啟動過生物的 worker 都能借到它們的登入資訊，之後才選的模型也一樣。沒有指定模型的生物使用 worker 的
預設模型，worker 沒有設定時則用主機的。

已經借出的登入資訊，worker 隨時可以再次取得，因此使用自己模型的子代理幾小時後也能啟動。
你在主機上刪除或更改的 key，在借出 30 秒以後，會在 worker 下一次使用後被替換。

Codex 登入以 access token 的形式借出，不含 refresh token；過期後
worker 會向主機要新的。worker 重新啟動後，需要再次啟動生物或選擇模型
才會重新借出。若要讓 worker 不依賴主機，請在 worker 上登入 Codex。

worker 只能向主機要求執行生物所需的內容，對其他 worker 只能收發頻道
訊息。worker 上的生物可以請主機在另一個 worker 上啟動孩子，但不能在主機本身啟動。

## 在 worker 上生成生物

### 從頁面

在**新工作階段**裡，**執行位置**列出主機和連線中的 worker，預設選主機。選中的 worker 斷線時，
請再選一次才能啟動。挑選 worker、選擇生物、按下**啟動**。**瀏覽…** 顯示那個 worker 上的資料夾，從它的家目錄開始。可選的生物會從那個 worker 重新載入：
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
`POST /api/registry/bring` 帶 `name` 和 `on_node` 只做這件事。資源庫裡的機器清單
決定顯示、安裝、更新和移除哪台機器的套件。在 worker 本機上則用 `kt install @kt-biome`；
有自訂 home 時，`KT_CONFIG_DIR` 要和 worker 的 `--home-dir` 相同。
其他檔案路徑必須是 worker 上的絕對路徑。生物的模型需要那台機器沒有的套件時，聊天會說出是哪個套件，並有按鈕把它裝過去。

執行中的 session 裡，**新增生物** 也有**執行位置**。在另一台機器上的生物會在你選的資料夾裡啟動，再透過
一個頻道加入：session 已有的頻道，或新的 `team`。

### 從 HTTP API

每個 session / 拓樸端點都接受 `on_node` 作為新 spawn 的目標，
spawn 之後對單一生物的操作依 home 註冊表路由。

```bash
# 在 worker-gpu-1 上生成 recipe 定義的生物
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程式化

程式化使用面有兩個不同的入口；依你要建造的東西挑一個：

#### A) 你**身處**執行中的 `kt serve start --mode lab-host` 內部

例如：自訂的 HTTP route、外掛、或從同一個行程衍生出的背景
任務。使用 FastAPI 的相依性注入來取得 active service：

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

被注入的 `service` 是發出請求的帳戶的 `MultiNodeTerrariumService`；
沒有帳戶的伺服器只有一個。每種模式下都是同一個 class，沒有 worker 連線時
`connected_nodes()` 是空的。**你不能在 module load 時就呼叫
`get_service()`**：它是一個相依性 provider，需要一個請求。

#### B) 你正在**把 lab-host 嵌入**自己的 Python 程式

如果你寫的是一個 daemon / Python 進入點，想直接驅動一個多節
點叢集（不走 FastAPI），就像伺服器所做的那樣，自己建起主機的節點和
worker 連線的位址：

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
    #    有帳戶的伺服器每個帳戶一個節點。
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. 等待至少一個 worker 連上來。
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. 在 worker 上 spawn。不帶 ``on_node`` 時生物在這裡執行。
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. 透過 Protocol 驅動 chat。
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

兩種讓路徑在 worker 上可解析的方法：

1. **共享檔案系統**：主機與 worker 掛載同一個網路 share；
   不需要 deploy。
2. **`studio.deploy`**：透過 Lab 推送生物資料夾：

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

對於 inline `AgentConfig`（任何地方都沒有資料夾在磁碟上），
直接傳 config 物件，它會以打包過的 dict 形式跨越線路：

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

一個*生態瓶*（多生物圖）可以透過跨節點頻道橫跨多個 worker。
Recipe 檔案（目前）不包含每隻生物的節點指定。Studio 的
**Run on** 選擇器（或 `apply_recipe(..., on_node="worker-1")`）
會把整份 recipe 部署到一個已連線的 worker，並由該 worker 持有
session 持久化。同一份 recipe 可以在多個 worker 上執行：一個生物 id
同一時間只在一個 worker 上使用，第二個團隊會得到帶編號的 id（`coder_2`）。
若要讓一個生態瓶橫跨多個 worker，請用
命令式方式建構拓樸：

```python
# 在 worker-1 生 alpha、worker-2 生 bravo
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# 跨節點 connect：自動在兩側建頻道、接好 send + listen、
# 透過 broadcast adapter 交叉訂閱、記錄 cluster 連結。
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之後，`alpha` 與 `bravo` 形成一個**叢集**。從每個讀取
API（列舉、history viewer、執行期圖快照、chat WS）看起來，叢集
看起來像一個有兩隻生物的邏輯 session，即使每個 worker 仍然
持有自己的引擎圖 + session 檔案。

## Resume

單一 worker 上的單生物（在同一 worker 上 resume 同一個 session，
或搬到不同的 worker）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

Cluster（橫跨多 worker 的圖）：傳入完整的 member 清單，這樣
每個 worker 才會重新 adopt 自己的那一塊，然後主機重新發出
`service.connect` 把 `_cluster_links` 填回：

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

省略 `members` 時，route 會從已儲存的 session 讀取成員。團隊執行期間，主機把團隊記在每個
成員的檔案裡，所以斷電也不會遺失任何一個。`on_node` 也省略時，每個成員在自己的機器上恢復。

機器沒有連線的成員不會拖住其他成員：其他成員一起恢復，回應用 `absent` 列出缺少的生物，
等它們的機器回來後會自動加入。session 已被你刪除的成員會略過。把 session 帶到
另一台機器上恢復時，它不帶原來的團隊。

已經在執行的 session，不論在主機還是 worker 上，都不會再 resume 一次：回應就是
正在執行的那個 session，帶有 `"already_running": true`，`on_node` 是它所在的機器，
不論請求指定了哪台機器或哪個資料夾。團隊中仍在執行的成員保持原樣，其他成員會加入
它們。

> 你自己指定的機器必須已連線。如果它不在線，你會拿到 `404 not a connected lab node`；
> 重新連線後再試，或指定另一台。

線路上實際發生什麼（完整機制見[概念文件](../concepts/laboratory.md)）：
主機打開每個 member 的鏡像檔案、checkpoint 記憶體裡的寫入、
把 bytes 串流到目標 worker 的 `config://resume/` scope、然後
呼叫 worker 的 `terrarium.session.resume` adapter；worker 重建
引擎圖並重新附上 session store。後續事件像平常一樣流回主機
鏡像。

## 檔案與圖片

頁面只向主機請求；主機透過 worker 建立的連線，從存有檔案的機器取來。worker 不需要開放
任何連接埠。

- session 自己保存的圖片和其他檔案（`<session>.artifacts/`）會隨 session 的紀錄一起
  複製到主機，worker 離線時仍然看得到。還沒來得及複製的會說明其機器未連線，
  機器回來後自動顯示。
- 訊息中以路徑指定的圖片，在該對話所在的機器上讀取，絕不讀取主機的磁碟。那台機器離線時
  會直接說明。
- session 換到另一台機器繼續時，圖片會在生物啟動之前送達。超過 8 MB 的檔案在啟動後
  接著送。
- 頻道訊息中的圖片會一起送到其他機器上的生物，超過 2 MB 時會縮小。
- 其他檔案留在原處，直到你開啟或下載。下載沒有大小限制，影片可以跳轉；只要檔案沒有改變，
  中斷的下載可以接著下。
- 檔案分成小塊傳送，線路慢時同時在途的更少，聊天文字因此不會停下。連線中斷時，傳送以錯誤
  結束；沒有傳完的上傳不會留下檔案。
- 使用帳號時，帳號的資料夾限制在每台機器上都有效。

## worker 離線時

斷線的 worker 會繼續執行它的生物，並自己重新加入。在那之前，主機
記得它在執行什麼：

- 它的生物、生物的 id 和 session 仍然屬於它。其他 worker 報出同樣的
  名字會被忽略，新的生物會拿到別的 id。
- 橫跨到它的團隊，在它回來後立刻又是一個團隊。如果它的程序重新啟動過，
  或者主機也重新啟動過，主機會在那裡恢復執行中的團隊所缺少的成員。
- 期間記錄的內容會補送到主機的鏡像。
- `group_status` 仍然列出它的生物：依最後已知的狀態，並附上它離線的時間。其他群組工具
  不會做需要它的變更，並會說明原因；下一點除外。
- 你或其他生物可以移除它的生物和頻道，也可以停止它的生物；其他生物還可以暫停或強制停止
  它們。對團隊來說立即生效；worker 回來後才真正執行，主機重新啟動過也一樣。如果是其他
  生物要求的，而你在這期間把那隻生物設為特權，就不會動它；工作階段在這之後重新恢復過的
  生物也不會被停止。還在等那台機器的停止，可以用啟動取消；暫停則用繼續取消。除此之外，
  啟動和繼續都需要那台機器在線。
- 也可以停止或結束它的整個工作階段。工作階段在其他機器上的部分立即停止，在這台機器上的
  部分等它回來後才停止，主機重新啟動過也一樣。在那之前，工作階段會標出「回來後就會停止」
  或「回來後就會結束」；按「繼續執行」、啟動其中一隻生物，或在另一台機器上恢復它，都可以取消。
- 團隊的其他部分繼續執行時，它的生物仍會以灰色留在團隊和關係圖裡，標出從何時起不在線，
  以及它回來後會做什麼。停止、啟動和移除都和其他生物一樣。關係圖不會顯示它們的輸出接到哪裡。
- 在瀏覽器和 ktui 裡，這種生物的對話顯示主機鏡像裡已有的內容，並標出內容截至什麼時間。
  鏡像裡沒有的，等 worker 回來後就會顯示。
- 它的[珍珠](canvas.md)和這個工作階段的記憶筆記也能從鏡像讀取，重新載入頁面後也一樣。你修改的文字會留在
  瀏覽器裡，等 worker 回來後儲存。筆記要等它回來才能修改；drive、外掛，以及留給之後
  工作階段的筆記，都只在 worker 上。
- 子代理的對話也能從鏡像讀取。子代理結束後，它的對話會傳送一次，排在其他所有內容之後，所以線路慢時
  可能要等一會兒；還沒送到的，等 worker 回來後就會顯示。KohakuTerrarium 版本較舊的 worker 不會傳送。
- 傳給它的生物的頻道訊息、`group_send` 訊息和接線輸出會在傳送方的機器上等待，
  等它回來後依序送達，每則只送一次。等待沒有時間限制，
  訊息儲存在磁碟上，傳送方的機器重新啟動也不會遺失；重新啟動之後，直接訊息和接線輸出
  在傳送方的 session 恢復後繼續送出。生物在重新啟動後立刻在頻道裡說的話，如果其他機器
  還沒重新開始監聽，也會同樣等待。如果接收方已被移除或不再監聽，會告訴傳送方。
  `group_status` 會讓生物看到它有幾則訊息在等待、傳給誰。
- 已儲存的 session 列表把在那裡執行的標為 `機器不在線`。worker 回來後會
  恢復為執行中，它的程序在這期間重新啟動過也一樣。每個 session 執行之前，頁面會寫正在恢復，
  `GET /api/lab/status` 的 `returning` 也會列出它。回合因此被中斷的生物會留著已回答的內容，
  等你按**繼續**。
  如果主機當時也停了（例如停電），這樣的生物會和主機上的一樣自己接著做。
  你先前停止的生物仍是停止的。`kt serve start --no-resume` 會同時關閉這兩者。
- 沒能恢復的 session 會說明原因：在首頁和歷史中，團隊裡的生物還會顯示在圖和它的聊天裡
  （`沒能恢復`）。如果是可能會過去的問題，例如連線中斷或檔案仍被占用，會在 5 秒、15 秒、
  1 分鐘、3 分鐘和 10 分鐘後各再試一次，頁面會寫出下次的時間。資料夾不見了、檔案損壞，
  或每次都失敗的，則等你處理。`重試` 會立刻恢復，被中斷的回合也會接著做；`略過` 則保持原樣，
  之後仍可以從歷史恢復。這段時間寫給這個生物的訊息會等著它。

worker 也可能卡住，或者網路沒有斷開卻沒有任何回應。大約一個半心跳
（7.5 秒）沒有動靜之後，讀取它的生物會以 "machine 'worker-1' does not
answer" 結束。worker 傳來的任何內容都算動靜，所以慢速線路上的大量回應會
繼續等待。

你傳給卡住或離線的 worker 上的生物或頻道的訊息不會遺失。會有一則提示說明訊息
正在等待；等 worker 恢復回應或重新加入後，訊息會依序送達，而且只送一次，就算你
已經關掉頁面也一樣。worker 離線時，聊天頁面把它的生物標為 `不在線`，你的訊息顯示
在輸入框上方，可以取回。如果 session 改在另一個 worker 上繼續，訊息會送到那裡。訊息會在主機上一直等待，主機重新啟動也不會遺失，聊天頁面會顯示從何時開始等待。訊息送出時使用你的帳號當時擁有的權限；刪除 session 時，等待中的訊息也會一併刪除。
如果 worker 的 KohakuTerrarium 版本較舊，卡住時還沒送達的內容會遺失。

你不必等它：把它的 session 在另一個已連線的 worker 上 resume 即可。
從那時起，這個 session 就屬於那個 worker（或主機）。原來的 worker 回來後會停下自己的那一份，
並寫進自己的記錄檔。它獨自做的事會成為同一個對話裡的一個分支；即使它的行程中途結束過，或者
這個 session 那時已經停止，也是一樣：

- 如果 worker 正在回答時離線了，你的問題下面會有一行說明（`bay 正在回答這則訊息時離線了。`），
  直到有了答案或又說了別的話為止。不想等它，可以用瀏覽器裡的**在這裡重新回答**，或終端機裡的 `/regen`。
- 如果對話已經在別處繼續，顯示的仍然是那一邊。兩邊分開的地方會有一行說明發生了什麼
  （`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`），並可以切換到另一個分支再回來：
  瀏覽器裡是**顯示**和**返回**，終端機裡是那一行寫出的 `/branch` 指令。
- 在 host 的終端機裡，`kt resume` 也會列出 worker 上的工作階段和它的機器，並在那個 worker 上恢復。
  worker 離線時會說明。`kt resume 名稱 --here` 則改在 host 上繼續，並有一行說明它原本在哪個
  worker 上執行。
- 如果之後沒有人說過話，對話就直接接著 worker 做的內容繼續，前面有同樣的一行。
- 每次離線都有自己的一行和分支，每個生物也各有自己的。只執行團隊一部分的 worker，只帶回它
  自己那些生物的對話。
- 圖片和珍珠會一起帶回來，子代理的對話稍後也會跟上。生物改過的檔案留在那個 worker 的資料夾裡，分支結尾有一條說明告訴生物
  這件事。它的 drive 和記憶在這期間的變化留在那個 worker 的檔案裡。

如果 session 在這期間與別的合併或分開了，就沒有一個可以加上分支的對話。這時它會成為一個以 worker
命名的已儲存 session（`會議記錄 (worker-1)`）；KohakuTerrarium 版本較舊的 worker 也是如此。
已經刪除的 session 不會留下任何內容。

主機重新啟動後，看到的幾乎一樣。主機在自己的 session 資料夾裡記著哪些 session 在哪台機器上
執行，以及每台機器最後在線的時間，所以那時不在線的 worker 會照原樣顯示：它的生物仍在原來的
團隊裡，標出同一個離線時間。如果主機是突然中斷的，這個時間最多會早五分鐘。worker 重新連線時，
主機會向它詢問正在執行的 session，以及它們和其他機器共用的頻道。主機自己的 session 在 resume 之後會重新加入團隊。儲存的 session 仍然寫著它屬於哪個
worker，所以有兩份同時在執行時，另一份會停下，它獨自做的事同樣會成為一個分支。

## 常見工作流

### 把生物移出你的筆電

```bash
# 你的開發機保有 dashboard、程式碼編輯器、terminal。
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# 比較大的遠端機器執行真正的 agent。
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
4. 在該 worker 上 spawn 任何使用 Codex-backed model 的生物；
   它透過 local-first IdentityCache 取得本地 token。

### 兩台筆電、共享 session

兩台筆電都連到第三台跑 `kt serve start --mode lab-host` 的機器。
任一台筆電的 dashboard 都看到同樣的 session 清單、同樣的生物，
並透過主機對 worker session 檔案的鏡像跟它們聊天。（session
檔案住在承載生物的那個 worker；鏡像在主機。）

### 分散式除錯

每個 worker 各有自己的檔案系統、terminal
與 process group。`worker-test` 上的生物可以跑 `pytest` 而不
碰到開發機。主機的 PTY 面板會透明地代理 stdin/stdout/stderr。

## 驗證連線

```bash
# 在主機上
curl http://localhost:8001/api/lab/status          # 連線中的 worker，以及離線的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每隻生物和它的機器
```

如果一個 worker 已連線但看不到它的生物：
看看 worker 的 stderr：大部分啟動時的 adapter 錯誤是在
worker 側以 WARNING 等級記錄，不會出現在主機的 log 裡。

## 疑難排解

| 症狀 | 可能原因 |
|---------|--------------|
| 生物執行在主機而不是 worker 上 | 請求沒有帶 `on_node`。請選擇該 worker；recipe 會完整執行在所選的機器上，不會自動拆分到多台機器。 |
| Worker 連上後立刻斷線 | Token 不符。Hello/Welcome handshake 會以 INFO 等級記錄拒絕。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 存下的檔案沒有記錄是哪一隻生物。請重新啟動那隻生物。 |
| `The host has no valid Codex login to lend to this machine` | worker 沒有自己的 Codex 登入，主機的又不存在或已過期。在主機上登入（`kt login codex`），再選一次模型；或者[在 worker 上登入](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登入已經失效。請再[在 worker 上登入](#在-worker-上用-codex)一次。 |
| `worker 'X' is not a connected lab node`（resume 時） | Worker 斷線了。用 `kt lab-client …` 重連後重試。 |
| 遠端 spawn 時 `add_creature("./creature/")` 路徑形式失敗 | worker 看不到這個路徑。請共享檔案系統，或先呼叫 `studio.deploy.deploy_creature_to_node(...)`。 |

## 參考

- CLI：見 [`kt serve start`](../reference/cli.md) 與
  `kt lab-client --help`。
- HTTP API：每個現有的 `/api/sessions/...` 端點都接受
  `on_node`（spawn 用 POST body 欄位，identity 路由用
  `?node=` query）。見 [HTTP API 參考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`
  （lab-host 模式）、`RemoteTerrariumService`（單 worker handle）、
  `kohakuterrarium.laboratory._internal.client.ClientConnector`（worker 的 client
  物件，驅動你自己嵌入的 worker）。
- 概念：[Laboratory](../concepts/laboratory.md)，涵蓋線路格式、
  session 同步、resume 語意、identity 模型。

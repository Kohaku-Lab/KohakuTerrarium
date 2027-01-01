---
title: 使用多台電腦
summary: 一個團隊跨好幾台電腦。一行指令讓別台電腦加入這個 KT，決定每隻生物在哪台上跑，以及電腦離線時會怎樣。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台電腦

讓你的其他電腦加入這個 KT，每隻生物就能在它的工作所在的地方跑：有顯示卡的那台、放檔案的筆電、伺服器、手機。它們仍然是同一段對話裡的同一個團隊：頻道、回答、團隊工具和 Drive 都能跨電腦傳，你在一個頁面上看得到、也管得到全部。

加入的電腦有自己的一套 KT。如果你要的比較少，另外有兩頁：

- [在伺服器或容器裡工作](work-elsewhere.md)：那邊只放指令和檔案，什麼都不用裝，生物留在這裡。
- [在外面使用](use-from-outside.md)：在另一台裝置上打開這個 KT 的網頁。

在寫給管理者的文字裡，別人加入的那台電腦叫**主機**（host），加進來的叫 **worker**，全部合起來叫 **laboratory**。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| [用 SSH 加入伺服器](#加入一台用-ssh-連得到的伺服器) | 設定 → **電腦** → **用 SSH 連得到的伺服器** → **加入** | `/machines` → **加一台電腦** → **用 SSH 加入伺服器** | `kt machine add 使用者@伺服器` |
| 讓別台電腦加入 | 設定 → **電腦** → **讓別台電腦加入** | `/machines` | 在第一台電腦上 `kt serve start --mode lab-host` |
| 加入一台電腦 | 設定 → **電腦** → **複製指令** | `/machines` → **加一台電腦** → **從這個網路加一台**，會給你要在那邊跑的一行指令 | 在第二台電腦上 `kt lab-client` |
| [讓別的網路的電腦加入](#讓別的網路的電腦加入) | 設定 → **電腦** → **從別的網路** → **開啟** | `/machines` → **加一台電腦** → **從別的網路加一台** | `kt serve tunnel --machines` |
| 從別的網路加入 | 在那台電腦上：設定 → **電腦** → **加入別的 KohakuTerrarium** | | 在那裡 `kt join <address> <code>` |
| 永久移除這種電腦 | 設定 → **電腦** → 那一列的**移除** | `/machines` → **變更連線** | `kt serve tunnel remove <id>` |
| 在那台電腦上啟動生物 | **新對話** → **執行位置** | | |
| 把那台電腦上的生物加進對話 | **新增到對話** → **生物** | 關係圖頁 → `a` | |
| 給它自己的金鑰 | 設定 → **供應商** → **管哪台電腦：** | | 在那台電腦上用它的 `KT_CONFIG_DIR` 跑 `kt login` |
| [中斷連線](#中斷一台電腦的連線) | 設定 → **電腦** → 那一台的選單 | `/machines` → **變更連線** | 在那台電腦上按 Ctrl+C |
| 重新連線 | 設定 → **電腦** → 那一列 → **重新連線** | `/machines` → **變更連線** | 在 worker 的終端機按 Enter，或在那裡執行 `kt service join` |
| 封鎖 | 設定 → **電腦** → 那一台的選單 | | |
| 讓被封鎖的電腦重新加入 | 設定 → **電腦** → 那一列 → **解除封鎖** | | |

**執行位置**和**管哪台電腦**要有別台電腦連著時才會出現。

## 什麼時候用

- 生物需要另一台電腦才有的東西：顯示卡、大記憶體、檔案、某個程式、某個網路。
- 它做的事不能碰到你正在用的電腦：放到虛擬機、舊筆電或伺服器上。
- 你自己的電腦關機時工作還要繼續：讓伺服器當主機，或讓生物在伺服器上跑。
- 某台電腦有自己的登入，例如另一份 ChatGPT 訂閱。沒有登入的電腦會[借用主機的登入](#每個-worker-的-provider-憑證)。

只有一台電腦的話，這些都用不到。

## 哪種電腦用哪個方法

- **用 `ssh 使用者@伺服器` 連得到的伺服器**：[用這組 SSH 登入就能加入](#加入一台用-ssh-連得到的伺服器)。不管伺服器在哪裡，那邊什麼都不用做。
- **自己網路裡的電腦**：在那台電腦上執行一行指令[加入](#在頁面上讓電腦加入)。
- **外面的電腦，沒有 SSH**：[透過 tunnel 配對](#讓別的網路的電腦加入)，這裡執行 `kt serve tunnel --machines`，那裡執行 `kt join <address> <code>`。

## 加入一台用 SSH 連得到的伺服器

設定 → **電腦** → **用 SSH 連得到的伺服器**：輸入你平常給 `ssh` 的內容，例如 `dev@vps.example` 或 SSH 設定裡的名稱，按**加入**。在終端機裡（KT 要正在執行）：

```bash
kt machine add dev@vps.example
```

一兩分鐘後，這台伺服器就是這個 KT 的電腦，**新對話** → **執行位置**裡會列出它。其餘都由 KT 自己完成：

1. 用你自己的 `ssh` 登入，所以你的金鑰、agent、SSH 設定和跳板機都有效。這台電腦第一次連到的伺服器會顯示一次指紋：核對後按**確認是這台**。KT 不問密碼，也不會存密碼；伺服器要密碼時，[執行一行指令](#會問密碼的伺服器)就好。
2. 看看那裡有沒有 KT。你原本裝的 KT 能用就直接用；沒有的話，KT 會裝在自己的資料夾（大約占 700 MB），用自己的 Python，不動那裡其他的 Python，也不需要管理員權限。伺服器沒有網際網路時，函式庫由這台電腦傳過去。
3. 在那裡啟動 KT，並從 SSH 連線裡面接上。兩邊都不用開連接埠，伺服器上的其他使用者無法加入，也偷看不到內容。

**連線斷掉時**（筆電睡眠、換網路、這裡的 KT 重新啟動），KT 會自己接回去，那裡的生物[這段時間照常工作](#電腦離線時)。只要還有生物在回答、指令還在跑、終端機還開著，或有 Drive 或計時器在進行，那裡的 KT 就會一直留著，不管連線斷了多久。沒有任何工作，而且 24 小時都沒有等到這個 KT（伺服器睡眠的時間不算），它才會結束，等這個 KT 回來時再啟動。要改時數，在它資料夾的 `client.yaml` 設 `ends_without_host_hours`。

**KT 放在那裡的東西**全在 `~/.local/share/kohakuterrarium`，頁面上會顯示資料夾和大小。家目錄空間小的話，在**更多**指定別的資料夾，或用 `kt machine add dev@vps.example --folder /scratch/dev`。安裝時需要 1 GB 的空間。

**移除**時會問那裡的 KT 要不要一起刪：**移除，連同那裡的 KT**會結束工作並刪除那個資料夾；**只在這裡移除**會結束工作，檔案留著。在終端機裡是 `kt machine remove NAME`，加上 `--keep` 就是後者。刪除那裡的 KT 之前，它會先把這裡還沒有的內容傳過來，你中斷過連線的伺服器也一樣。傳不過來時，KT 會告訴你，而且不會刪除那裡的任何東西，除非你同意失去那些內容（`--anyway`）。

- **遇到問題時**，那一列會說明原因和該怎麼做，例如沒有合用的金鑰、空間不夠、沒有適合那種處理器的版本。按**再試一次**會立刻重試；會自己好的問題，KT 會自己再試。
- **同一個名稱後面有好幾台登入節點**，而且共用家目錄時：KT 記得 worker 在哪一台上跑，會連到那一台，不會另外再啟動一個。那一台關機時，大約兩分鐘後會在另一台上繼續。
- **兩邊的 KT 版本**可以不同。那裡的 KT 會在下次啟動時更新。
- **有使用者帳號時**，只有管理員能加入伺服器，因為用的是執行 KT 的那台電腦的 SSH 登入。在**更多**可以選這台電腦屬於誰。
- 伺服器需要是 Linux 或 macOS（x86-64 或 ARM）。Windows 和 Alpine Linux 請用其他方法。
- 這些連線由一個 KT 負責。用同一個設定資料夾的第二個 KT（包括在共用這個資料夾的另一台電腦上）會告訴你這件事，等第一個結束後接手。

### 會問密碼的伺服器

KT 要自己登入，所以需要 SSH 金鑰。伺服器目前只收密碼時，那一列會顯示一行指令，請在執行 KT 的那台電腦的終端機執行：

```bash
kt machine add dev@vps.example
```

它會先說明要做什麼：用你現有的一把沒有密碼短語的金鑰，沒有的話就建立一把新的（`~/.ssh/id_ed25519`），再把公鑰加到伺服器的 `~/.ssh/authorized_keys`。`ssh` 會問一次密碼，KT 看不到。你原有的金鑰都不會被換掉。之後 KT 會自己繼續，網頁上也會跟著更新。在 Windows 上做法一樣。

**每次登入都要密碼或兩步驟驗證的伺服器**，就算有金鑰也沒辦法這樣一直連著，除非你自己有一個登入一直開著（SSH 設定的 `ControlMaster` 和 `ControlPersist`，Windows 沒有）。請在伺服器上安裝 KT，[用 `kt join` 加入](#讓別的網路的電腦加入)。

只想在伺服器上執行指令和使用檔案、不想在那裡放 KT 的話，見[在伺服器或容器裡工作](work-elsewhere.md)。

## 在頁面上讓電腦加入

設定 → **電腦** → **讓別台電腦加入**會打開一個位址，其他電腦從那裡加入這個 KT。打開之前是關著的；打開後立刻生效，不用重新啟動，也不影響正在進行的對話。

| 選擇 | KT 在哪裡等別台電腦連進來 |
|---|---|
| **在我家的網路裡**（建議） | 這台電腦在區域網路裡的位址，KT 會自己找。這種連線[沒有加密](#電腦之間的加密)。 |
| **只有這台電腦** | `127.0.0.1`：給同一台電腦上的另一個 KT，或你自己的 proxy 和 tunnel 使用。 |

**更多**裡面可以改連接埠（8100）、指定自己的位址、換通行碼。自己的位址可以填：

- 這台電腦的 IP（它有好幾個 IP 時）：KT 就在那個 IP 上等；
- 這台電腦的名稱：KT 等待的位置不變，只是指令裡會寫名稱；
- 你的 proxy 或 tunnel 的 `ws://`、`wss://` 位址：只會寫在指令裡。

按**加一台電腦** → **複製指令**，會得到一行指令，貼到另一台電腦的終端機執行；位址和通行碼都已經包在裡面。那台電腦要先裝好 KT，安裝指令在**名稱與啟動…** 裡。加入後預設用那台電腦的名稱；在同一個視窗裡可以另外取名字、換帳號，或改成產生一行會[登入時啟動](#登入時啟動-worker)的指令。

- **把功能關掉時**，已連線的電腦會斷線，上面的生物在那邊繼續做事，頁面會先告訴你有幾隻。那些電腦會顯示為離線，你再打開功能時它們會自己回來。
- **KT 重新啟動後**，原本開著的話會再打開。
- **這台電腦的位址變了的時候**，KT 會改在新位址上等，頁面也會顯示新位址。用舊位址加入的電腦要重新貼一次指令，頁面會在它旁邊提醒，那台電腦的終端機也會。如果把自己的位址填成這台電腦的名稱，或在路由器上給它固定位址，就不會遇到這件事。
- **打不開時**（連接埠被別的程式占住，或沒有網路），頁面會用一句話說明原因，KT 自己會再試。
- **另一台電腦一直沒反應？** 可能是這台電腦的防火牆擋住了連接埠。Windows 第一次會跳出詢問，請允許私人網路。
- **同一台電腦上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以指向這個位址的指令在裡面行不通。Docker Desktop 可以維持**只有這台電腦**，把 `host.docker.internal` 填成自己的位址；WSL 請選**在我家的網路裡**，並讓 Windows 防火牆放行。只有當 WSL 用 `mirrored` 網路模式時，`127.0.0.1` 才是指 Windows。
- **同一台電腦上的第二個 KT**：如果選的是**在我家的網路裡**，要用頁面上顯示的位址加入，不能用 `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到時，會告訴你正確的位址。

開了帳號功能時，只有管理員看得到、也只有管理員能改這個開關。設定 → **安全檢查**會列出目前在網路上開著的位址，旁邊有關掉它的按鈕。

用 `--mode lab-host` 啟動的 KT，會照啟動選項一直開著，要拿掉這個選項重新啟動才會關；這種情況下頁面上沒有開關。

## 讓別的網路的電腦加入

辦公室的筆電、資料中心的伺服器、朋友的電腦，都能透過 KT 開的 tunnel 加入。配對方式跟手機一樣：一組只能用一次的配對碼、一個要比對的數字、按一下。

**在這台電腦上**

1. 設定 → **電腦** → **從別的網路**，在某種方式旁邊按**開啟**。可用的方式[和手機一樣](use-from-outside.md#連線方式)，設定步驟也相同：Cloudflare 臨時網址（實驗性）、你自己在 Cloudflare 上的網域，或 ngrok。
2. **加一台電腦**會顯示一行指令，裡面有位址和配對碼。配對碼 5 分鐘內有效，只能給一台電腦用。

**在另一台電腦上**（要先裝好 KT）

3. 執行 `kt join <address> <code>`，或在那台電腦的設定 → **電腦** → **加入別的 KohakuTerrarium** 填上這兩項。它會顯示一個數字。
4. 這邊會問你同一個數字。按**數字相同，允許**。這個數字讓你知道發出要求的是你的電腦，不是另一台拿到配對碼的電腦。看得到連線的 tunnel 公司如果在配對那一刻改了什麼，靠這個數字看不出來。

之後它就替這個 KT 工作。和 `kt client` 一樣，它在執行指令的那個終端機裡跑，之後打 `kt client` 就能再啟動。勾了**每次登入那台電腦時，自己連回來**的話，指令後面會多 `--at-login`：那台電腦在背景工作，並[每次登入時啟動](#登入時啟動-worker)。用另一台電腦的網頁加入時，它直接在背景工作，那一列有開關，可以讓它登入時啟動。

**加入之後能做什麼。** 這個 KT 的生物在另一台電腦上跑，用那裡的檔案和程式，使用這個 KT 的人也能在那裡開終端機。這台電腦會把那些生物的對話和[它們需要的模型登入](#每個-worker-的-provider-憑證)傳過去。

**那個位址能做什麼。** 只有你配對過的電腦進得來，而且只能替這個 KT 工作。從那裡打不開 KT 的網頁和 API，家用網路的通行碼在那裡也不收。為手機開的位址，要你在這裡也開啟之後，電腦才加得進來；兩邊用同一種方式時，共用同一個位址。可以同時開好幾種方式，也能單獨關掉其中一種；電腦會一直用加入時的那個位址。傳的內容經過 Cloudflare 或 ngrok，它們看得到。

**位址換了的時候。** 位址沒變的話，電腦留著自己的金鑰，斷線或重新啟動後會自己回來。用自己的網域或 ngrok 不用做任何事，KT 啟動時也會自己重新開啟。臨時網址每次開啟都是新的，KT 重新啟動後要有人去開啟它。這時電腦需要新的位址，不必重新配對：在那台電腦執行 `kt join <new address>`，或在它的設定 → **電腦** 那一列按**改位址…**。那一頁的那一列和 `kt join` 會寫出從什麼時候起連不上這個 KT，以及新位址在哪裡看。這裡的**你的電腦**會在還在找舊位址的電腦下面列出指令。另一台電腦會先確認回應的是同一個 KT，只把金鑰亮給它。這段時間它的生物照常做事。

**移掉一台。** 在**你的電腦**那一列按**移除**（例如筆電弄丟了），連線立刻中斷，那台電腦不管當時開著或關著，都回不來了。其他電腦不受影響。它上面的生物的對話還留在它的硬碟上，還在跑的 worker 記憶體裡也還有借給它的登入：電腦弄丟的話，供應商的金鑰也要換掉。如果它也曾用目前有效的通行碼加入過，在你家網路裡還能靠它進來：KT 會在移除時告訴你，並給一顆換新通行碼的按鈕。

**退出。** 在另一台電腦上：在它的網頁按**退出**，或 `kt join --leave`。兩邊都會解除配對。存放對話的資料夾會留著，裡面有一把金鑰，之後用新的配對碼重新加入時，靠它拿回原本的名稱。如果當時連不到這個 KT，那台電腦會提醒你：請在這邊也按**移除**，不然拿到那個資料夾的人還能用那把金鑰進來。

- 一台電腦可以替好幾個 KT 工作：一個一個加入。每個在那台電腦上有自己的資料夾。
- 開了帳號功能時，由管理員配對電腦。電腦屬於按允許的那個帳號，或在**誰的電腦**選的帳號，帳號移除時它也一起移除。
- 配對的電腦只有一個名稱，在這裡決定。這個 KT 的任何電腦用過的名稱不會再給別台，因為那台電腦的對話屬於它：新的那台會變成 `laptop-2`。同一台電腦重新配對時，名稱照舊。
- 用通行碼加入的電腦維持原樣。在自己的網路裡不需要配對。
- [中斷連線](#中斷一台電腦的連線)和**封鎖**跟其他電腦一樣。
- 兩台電腦的 KohakuTerrarium 都要有這個功能；主機版本太舊時會拒絕連線。
- 開著這個方式時，設定 → **安全檢查**會列出來。

## 在 worker 上開生物

**在頁面上。** **新對話** → **執行位置**列出這台電腦和連著的電腦。選一台，再選生物和它的工作資料夾；**瀏覽…** 看到的是那台電腦上的資料夾。可以選的生物包括那邊裝好的，和這個 KT 有的：那邊缺的，啟動時會帶過去，套件用這裡的版本，資料夾形式的生物照原樣傳。在進行中的對話裡按**新增生物**，也有**執行位置**；新的生物透過對話的某個頻道加入，或開一個叫 `team` 的新頻道。

**在 ktui 裡。** 在關係圖頁按 `a`，會問新生物要跑在哪台，再問要哪一隻、用那台上的哪個資料夾。

**由生物來開。** `group_add_node` 可以指定 `machine`，生物就能把幫手開在合適的地方。跑在 worker 上的生物，幫手開在 worker 上，絕不開在主機上。

**在那台電腦上**裝套件的方式和別處一樣：`kt install @kt-biome`；worker 有用 `--home-dir` 的話，`KT_CONFIG_DIR` 要和它一致。資源庫裡的電腦清單可以直接從這裡替那台安裝。生物的模型需要那台電腦沒有的套件時，聊天裡會說是哪一個，並有按鈕可以裝。

其他電腦上的對話，在網頁、手機和 ktui 裡的用法跟本機的一樣：改名、釘選、搜尋、匯出、搬到那台電腦上的另一個專案、從中間開新對話繼續（新的那段也在那台電腦上）。跨好幾台電腦的團隊在每台電腦上名稱相同，列在本機那一部分所屬的專案底下。這種團隊不能搬到別的專案，也不能從中間繼續。

從這種團隊移除的生物，紀錄留在團隊的對話裡，和只用一台電腦時一樣：清單和搜尋裡都只有這一段對話，它做過的事可以在已離開的生物那裡讀到。刪除這段對話，它在每台電腦上的紀錄也一起刪，按**復原**會一起回來。恢復團隊時不會再啟動它。每隻這樣的生物在它那台電腦上有自己的一個檔案，主機上有一份副本；短任務大約各 60 KB，對話留著多久就留多久。

## 每個 worker 的 provider 憑證

設定 → **供應商**有一個**管哪台電腦**：選單，用來挑你現在要編輯哪一台電腦的憑證。

- **這台電腦**：金鑰和 Codex 登入存在主機（lab-host 的 `--home-dir`）。
- **某一台 worker**：金鑰和 Codex 登入會送到那台電腦，存在它自己的 `--home-dir`。登入 [Codex](#在-worker-上用-codex) 時，頁面會顯示 worker 給的網址和代碼。

找憑證時先找自己的，再找主機的。例如 `worker-gpu-1` 上的生物需要 OpenAI 金鑰時，依序查看：

1. `worker-gpu-1` 自己的 `<--home-dir>/api_keys.yaml`
2. worker 上的 `OPENAI_API_KEY` 環境變數
3. 主機存的金鑰（透過 Lab APP 的 `studio.identity`）；前兩個地方都沒有時才向主機要。主機有[好幾把金鑰](models-and-keys.md#一家供應商用好幾把金鑰)時會連同順序全部給它，哪些在休息或用完了，兩台電腦都知道。

主機只在需要的時候借出登入：在那台電腦上啟動生物、套用配方、恢復對話或換模型時，而且只借那些模型用得到的登入（包含 sub-agent 和壓縮模型）。如果生物的設定檔在 worker 上、主機讀不到，就借 worker 要求的那些，最多八個。預設模型和壓縮模型是所有生物共用的，所以啟動過生物的 worker 都能借到它們的登入，之後才選的模型也一樣。沒有指定模型的生物用 worker 的預設模型，worker 沒設預設時用主機的。

借出去的登入，worker 之後隨時可以再拿，所以用自己模型的 sub-agent 過了幾小時也能啟動。你在主機上刪掉或改掉的金鑰，在借出 30 秒之後，worker 下次用到時就會換成新的狀態。

Codex 登入只借短期的 token；過期後 worker 再向主機要。worker 重新啟動後，要再啟動一次生物或選一次模型，才會重新借到。不想依賴主機的話，就在 worker 上自己登入 Codex。

worker 向主機只能要跑生物所需要的東西，對其他 worker 只能收發頻道訊息。worker 上的生物可以請主機在另一台 worker 上開出新生物，但不能在主機本身上開。

## 對每台電腦都有效的設定

生物改東西前要不要先問（包括**所有對話都不再問**），以及最多能開多少幫手，是整個 KT 的設定。它們存在主機上，有變更時每個 worker 會在一兩秒內跟上；離線的 worker 沿用最後一次聽到的值。worker 那台電腦自己的同名設定，只對單獨在那裡跑的 KohakuTerrarium 有效。在 worker 上的生物的詢問裡選**所有對話都不再問**，對所有電腦都有效；你[為單一生物選的](asking-before-changes.md#單一生物)只對那一隻有效，不管它在哪台電腦。如果主機或 worker 的 KohakuTerrarium 版本比較舊，worker 就用自己電腦上的設定。

## 電腦離線時

斷線的電腦上，生物照樣工作，電腦也會自己連回來。在那之前：

| | 離線期間 |
|---|---|
| 它的生物 | 灰色留在清單和關係圖上，標著從什麼時候起離線。團隊其他成員和頻道照常運作。 |
| 它們的對話、珍珠和筆記 | 讀得到畫面上標的那個時間為止。你改的珍珠先留在瀏覽器裡，之後才存；筆記要等電腦回來才能改。 |
| 你或其他生物傳給它們的話 | 在磁碟上等著，回來後按順序送達一次。送到之前，你自己的那幾則可以收回。 |
| 它們問你的問題 | 可以馬上回答，回答同樣先等著。 |
| 停止、暫停、移除、結束 | 對團隊立刻算數，電腦回來時在那邊執行。按**繼續執行**可以收回。 |

卡住的電腦大約 7.5 秒沒有任何動靜後，也照這樣處理。只是回得慢的電腦不會拖住別人：清單先顯示它上次回報的內容，20 秒沒回應，名字旁邊寫**上次得知的狀態**。

**不等它，換一台接著做。** 把對話在另一台連著的電腦上恢復：在頁面上操作，或在主機上打 `kt resume NAME --here`。從那時起，這段對話屬於那一台。原本那台回來後會停下它那一份，它自己做過的事成為同一段對話的一個分支。兩邊分開的地方有一行字說明（`bay 離線時自己繼續了對話（14:02 – 14:40）：6 則訊息。`），附**顯示**和**返回**，終端機用 `/branch`。它改過的檔案留在那台電腦的資料夾裡，圖片和珍珠會一起帶過來。如果這段對話在離線期間和別的對話合併過或拆開過，那些內容改存成一段以那台電腦命名的對話。

**電腦回來時**，上面的對話接著跑，那台電腦或主機重新啟動過也一樣。在那裡被打斷的一輪等你按**繼續**。沒能接回來的對話會在首頁、歷史和它的聊天裡寫原因，附**重試**；`kt serve start --no-resume` 會關掉自動接回。

電腦之間實際怎麼運作，見[概念：電腦離線時](../concepts/laboratory.md#電腦離線時)。

## 中斷一台電腦的連線

**中斷連線**之後，那台電腦會一直離線，直到有人讓它重新連線。不管哪一邊重新啟動都一樣。

- **在那台電腦上**，生物會繼續做手上的事。worker 的終端機會顯示連線被哪一台主機中斷了。
- **在這裡**，那台電腦顯示為已中斷連線，上面的生物顯示為離線。你傳給它們的訊息會先留著，它們問你的問題也一樣。
- **要讓它重新連線**，在這裡按**重新連線**：worker 每隔幾秒會問一次能不能連回來。也可以在那台電腦上重新加入：在 worker 的終端機按 Enter；worker 在背景執行時，用 `kt service join`。手機的話，把**讓這支手機替電腦工作**關掉再打開。通行碼不變。
- 離線電腦的選單裡有**從清單移除**：它會從清單消失，下次連線時再出現，對話都會留著。已中斷連線的電腦移除後，只能在那台電腦上重新連線。
- **封鎖**比較嚴格：解除封鎖之前，那台電腦不管怎麼做都加不進來。
- 還在跑 KohakuTerrarium 2 的 worker 看不懂這個指示，過一會兒就會自己連回來。選單裡會說明。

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
- Linux 上也可以不登入就跑：執行 `sudo loginctl enable-linger <user>`，它就會在你登出（包括結束 ssh）後繼續跑，並隨電腦啟動。`install` 會把這行指令印出來。
- 位址、token 和名稱存在 worker 資料夾的 `client.yaml` 裡。系統的啟動項目和執行中的指令列都不含 token。在 macOS 和 Linux 上只有你讀得到這個檔案；Windows 上的權限和它所在的資料夾相同。
- 資料夾是 `~/.kohakuterrarium`；同一台電腦上的另一個 worker 用 `~/.kohakuterrarium-workers/<name>`。加了 `--home-dir` 時，是在那個資料夾底下以 worker 名稱命名的子資料夾。
- 輸出寫到資料夾裡的 `at-login/worker.log`。worker 失敗或被主機拒絕時，5 秒後重新啟動，之後每次等待時間加倍，最長 10 分鐘。
- 更新 KohakuTerrarium 之後，啟動的就是新版。如果當初安裝時用的 Python 不見了，`status` 和設定頁會告訴你，重新安裝一次就可以。
- 更換配對 token 時，正在連線、又設定了登入時啟動的 worker 會拿到新的 token。其他的請用新 token 再 `install` 一次。你自己指定給主機的 token，主機重新啟動後又會生效，所以更換出來的 token 不會傳下去。

在 Windows 上，啟動項目存在你的使用者的 `Run` 機碼裡，也可以在「啟動應用程式」清單裡關掉，名稱是 **KohakuTerrarium worker**（如果是用 pip 直接裝進 Python、沒有用虛擬環境，名稱會是 **pythonw**）。macOS 存在 `~/Library/LaunchAgents`；在 macOS 的「登入項目」裡關掉也有效，只是 `status` 和設定頁仍會顯示為開啟。Linux 上是一個使用者層級的 systemd unit，放在 `~/.config/systemd/user`，用 `systemctl --user disable` 關掉。這些操作需要你本人登入（在螢幕前或透過 ssh，不能用 `su`）；container 裡沒有這個功能。

在 Linux 上，同一個指令加上 `sudo`，安裝的是[整台電腦的 unit](deployment-systemd.md)。它隨電腦啟動，在 `/var/lib` 底下有自己的資料夾。

## 檔案和圖片

頁面一律只向主機要檔案；主機再透過 worker 建立的連線，向實際有檔案的電腦拿。worker 不需要開任何連接埠。

- 團隊在好幾個資料夾裡工作時（在同一台或不同台電腦），「工作區」分頁會在檔案上方註明現在看的是哪一個，按一下就能換。生物動過的檔案，會在那隻生物所在的電腦上打開。
- 對話自己保存的圖片和其他檔案（`<session>.artifacts/`）會隨著紀錄複製到主機，所以 worker 離線時也看得到。還沒複製到的會顯示那台電腦沒有連著，電腦回來後就出現。
- 訊息裡用路徑指定的圖片，是在那段對話所在的電腦上讀取，絕不會讀主機的磁碟。那台電腦離線時會直接告訴你。
- 對話換到另一台電腦繼續時，圖片會在生物啟動前傳過去。超過 8 MB 的部分在啟動之後接著傳。
- 頻道訊息裡的圖片會跟著傳給另一台電腦上的生物，超過 2 MB 會縮小。
- 其他檔案留在原本的地方，你打開或下載時才傳。下載沒有大小限制，影片可以跳著看；只要檔案沒變，中斷的下載可以接著下載。
- 檔案分成小塊傳送，線路慢的時候同時在傳的量會變少，聊天文字不會卡住。連線中斷時傳送以錯誤結束；沒傳完的上傳不會留下檔案。
- 使用帳號功能時，每個帳號的資料夾限制在每一台電腦上都有效。

## 電腦之間的加密

主機的連接埠本身沒有加密。兩台電腦用 `ws://` 連線時，中間網路上的人讀得到傳輸的內容：token、對話，以及主機借出去的模型登入。這種連線照樣可以用；主機和 worker 會在 log 裡寫一行警告，設定頁會把這台電腦列在開放項目裡，`GET /api/lab/status` 裡它那一列是 `private: false`。[Cloudflare 和 ngrok](#讓別的網路的電腦加入) 的位址，到那家公司為止是加密的。

同一台電腦上、VPN 裡，或透過 SSH 通道連線時，不受影響。其他情況請照[反向代理部署](deployment-reverse-proxy.md)在主機前面加上 TLS，worker 用 `wss://` 連線。對 KohakuTerrarium 來說，VPN 和其他網路看起來沒有差別，所以警告仍然會出現。

## 版本和時鐘

主機和 worker 可以跑不同版本的 KohakuTerrarium。它們只比對 laboratory 版本（一個獨立的編號）：worker 的版本可以和主機相同或更低。如果 worker 比較高，主機會拒絕它，並顯示 "the host is older than this machine: update KohakuTerrarium on the host"。所以更新時請先更新主機。因為這個原因加不進來的電腦，會列在主機的設定 → **電腦**裡。`GET /api/lab/status` 會給出主機和每個已連線 worker 的 `lab_version`、`kt_version`。

各台電腦的時鐘可以不一樣。主機會量每個 worker 的時鐘差多少；對話清單，以及下次詢問沒回應的模型服務的時間，都以主機時間為準。差了一分鐘以上時，設定 → **電腦**會在旁邊註明，`GET /api/lab/status` 的 `clock_ahead` 給出差幾秒。對話裡的紀錄保留寫下它那台電腦的時間。

還在跑 KohakuTerrarium 2 的 worker 連得上，對話也讀得到，但要等那台電腦更新之後，上面的生物才會回應。

## 從命令列啟動主機

```bash
# Foreground (recommended while you're setting up)
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# Daemon (production, exits the terminal)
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

裝了 KT App 的手機從 App 的設定裡加入，見 [Android App](use-from-outside.md#android-app)。

選項：

- `--host`：直接連主機時寫 `ws://<host>:<lab port>`，這個連接埠本身沒有加密。前面有負責處理 TLS 的 Cloudflare 或 nginx 時，寫對外的 `wss://` 位址；只要 proxy 支援 WebSocket 就能用。
- `--token`：要和主機的 `--lab-token` 一樣。
- `--name`：主機用這個名稱認這台 worker，連線中的 worker 不能重名。不寫就用電腦名稱。
- `--home-dir`：這台 worker **自己的**設定資料夾。每台要用不同的資料夾，金鑰（`api_keys.yaml`）、Codex 登入和對話才不會混在一起。要在 worker 上用 Codex 一定要這樣做。
- `--session-dir`：把紀錄檔放到別處；預設是 `<home-dir>/sessions`。
- `--heartbeat-interval`：每隔幾秒告訴主機自己還在，預設 5 秒。
- `--log-level`：log 的詳細程度，預設 `INFO`。

`kt client` 是同一個指令。位址、token、名稱和其他設定也可以來自環境變數或 `client.yaml`，見[不用旗標的伺服器設定](../reference/cli.md#不用旗標的伺服器設定)。

worker 連上之後，會出現在設定 → **電腦**和每一個**執行位置**清單裡。

第一次連線就被拒絕的 worker 會顯示原因並停下來。曾經連上過的 worker，每次斷線後都會一直重試（間隔最長十秒），被主機拒絕時也一樣：如果是 token 改了，它會記下拒絕的原因，等自己的 token 重新被接受時馬上加入。要換 token 的話，請重新啟動它。

## 常見做法

### 把生物移出筆電

```bash
# Your dev box keeps the dashboard, code editor, terminal.
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# A bigger remote box runs the actual agent.
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# In the page: New session, Run on, gpu-box.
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

每台 worker 有自己的檔案、終端機和 process group。`worker-test` 上的生物跑 `pytest`，不會動到你寫程式的電腦；想看那邊的終端機，在主機的網頁上打開就好。

## 從 HTTP API

建立對話和改拓樸的 endpoint 都接受 `on_node`，用來決定新生物在哪一台電腦上跑；開好之後，對某隻生物做的事 KT 會自己送到它所在的電腦。

```bash
# Spawn a recipe-defined creature on worker-gpu-1
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

不帶 `on_node`，或寫 `_host`，就在主機上跑。`config_path` 是 worker 上的絕對路徑，或像 `@kt-biome/creatures/general` 這樣的套件參照，由 worker 用它自己裝的套件來解析；只有這個 KT 才有的套件會先裝到 worker 上，前提是你的帳號有安裝套件的權限。`POST /api/registry/bring` 帶上 `name` 和 `on_node`，只做安裝這件事。`GET /api/configs/creatures?on_node=<worker>` 是某一台電腦的清單：`from_here` 標記來自這個 KT 的項目，`installs` 是啟動時會安裝的套件。

## 程式方式

在 Python 裡有兩種做法，看你要做什麼：

<a id="a-你身處執行中的-kt-serve-start---mode-lab-host-內部"></a>

### A) 你的程式**就在** `kt serve start --mode lab-host` 裡跑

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

注入的 `service` 是發出請求那個帳號的 `MultiNodeTerrariumService`；沒有帳號功能的伺服器只有一個。各種模式下都是同一個 class，沒有 worker 連線時 `connected_nodes()` 是空的。**不能在模組載入時呼叫 `get_service()`**：它是相依提供者，要有請求才能用。

<a id="b-你正在把-lab-host-嵌入自己的-python-程式"></a>

### B) 你要把 lab-host **嵌進**自己的 Python 程式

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
    # 1. The node of this computer: its engine, the service your app uses,
    #    what its workers ask it for, and the copies of their sessions.
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. Where workers connect. Of a token the function gives the host it
    #    belongs to; a server with accounts has one node for each.
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. Wait for at least one worker to connect.
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. Spawn on a worker. Without ``on_node`` the creature runs here.
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. Drive chat over the Protocol.
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

要讓 worker 找得到生物的路徑，有兩個辦法：

1. **共用資料夾**：主機和 worker 掛載同一個網路磁碟，什麼都不用傳。
2. **`studio.deploy`**：透過 Lab 把生物資料夾傳過去。主機讀遍本機的資料夾、替每個檔案算雜湊，把內容傳到 worker 的 `config://recipe/` 範圍，回傳 worker 上的絕對路徑：

<!-- kt-docs: not run: needs a connected worker -->
```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # the node from step 1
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

一個*生態瓶*（多隻生物的關係圖）可以透過跨電腦的頻道，分散在好幾台 worker 上。配方整份跑在你選的那一台：頁面上的**執行位置**（或 `apply_recipe(..., on_node="worker-1")`）把整份配方放到一台連著的 worker，紀錄也存在那裡。配方裡的生物和它提到的檔案會一起傳過去，放在配方資料夾旁邊的也會（例如 `base_config: ../moss`）。同一份配方可以在幾台電腦上跑：一個生物 id 同一時間只能用在一台上，第二個團隊會拿到帶編號的 id（`coder_2`）。要讓同一個生態瓶跨好幾台電腦，請在程式裡一隻一隻建立：

<!-- kt-docs: not run: needs a connected worker -->
```python
# Spawn alpha on worker-1, bravo on worker-2
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# Connect across nodes: auto-creates the channel on both sides,
# wires send + listen, cross-subscribes via the broadcast adapter,
# records the cluster link.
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

跨好幾台電腦的團隊（叢集）：把每個成員寫出來，每台電腦只接回自己那一份，主機再重新發出 `service.connect`，把 `_cluster_links` 補回來：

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

恢復的過程是這樣（完整說明見[概念](../concepts/laboratory.md)）：主機打開每個成員的鏡像檔案、把還在記憶體裡的寫入存好，傳到要恢復那台 worker 的 `config://resume/` 範圍，再呼叫它的 `terrarium.session.resume`；worker 重建引擎裡的圖、接回紀錄。之後的事件照常流回主機的鏡像。

## 驗證連線

```bash
# On the host
curl http://localhost:8001/api/lab/status          # the workers that are connected, and those away
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # each creature and its machine
```

worker 連上了卻看不到生物時，看 worker 那邊終端機的輸出。啟動錯誤大多以 WARNING 寫在 worker 那邊，主機的 log 裡沒有。

## 疑難排解

| 症狀 | 可能原因 |
|---------|--------------|
| 生物跑在主機上，而不是 worker 上 | 請求沒有帶 `on_node`。請在**執行位置**選那台電腦；整份配方會在選定的電腦上跑，不會自動拆開。 |
| worker 一連上就斷線 | token 不對。主機的 log 裡有 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 紀錄檔沒有記下是哪一隻生物。請重新啟動那一隻。 |
| `The host has no valid Codex login to lend to this machine` | worker 沒有自己的 Codex 登入，主機的又沒有或過期了。在主機上登入（`kt login codex`）後再選一次模型；或[在 worker 上登入](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登入失效了。請再[在 worker 上登入](#在-worker-上用-codex)一次。 |
| `kt join` 說這個位址沒有回應 | 臨時網址重新開啟過，位址就換了。主機的網頁上有現在的位址。 |
| `kt join` 說那裡回應的是另一個 KohakuTerrarium | 這個位址屬於別的 KT。到配對過這台電腦的主機重新複製。 |
| `worker 'X' is not a connected lab node`（恢復時） | worker 離線了。用 `kt lab-client …` 連回來再試。 |
| 在遠端開生物時，`add_creature("./creature/")` 這種路徑寫法失敗 | worker 看不到這個路徑。請用共享檔案系統，或先呼叫 `studio.deploy.deploy_creature_to_node(...)`。 |

## 參考

- 命令列：見 [`kt serve start`](../reference/cli.md) 和 `kt lab-client --help`。
- HTTP API：現有的每個 `/api/sessions/...` endpoint 都接受 `on_node`（啟動生物時寫在請求內容裡，金鑰和登入的 route 用 `?node=`）。見 [HTTP API 參考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（這台電腦和它的 worker）、`RemoteTerrariumService`（操作單一 worker）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（worker 的 client 物件，可以自己嵌一個 worker）。
- 概念：[多台電腦怎麼連在一起](../concepts/laboratory.md)，講傳輸格式、對話同步、恢復代表什麼、登入的模型。

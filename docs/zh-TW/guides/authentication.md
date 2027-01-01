---
title: 登入與 token
summary: 給別人連得到的 KT 加登入：大家共用一個 token，或各自有帳號，對話、設定和權限分開。
tags:
  - guides
  - deployment
  - authentication
---

# 登入與 token

在自己的電腦上用 KT 不需要登入。一旦別人連得到，就給它一個：讓能用的人共用一個 token，或開帳號，每個人有自己的對話、設定、資料夾和權限。

| 你想要 | 設定什麼 |
|---|---|
| KT 在你自己的電腦上，從手機或筆電連 | 這裡什麼都不用設：[配對裝置](use-from-outside.md) |
| 只有你一個人用的伺服器，放在區網或 proxy 後面 | **主機 token** |
| 好幾個人共用的伺服器 | **帳號**：「設定」→ **帳號** → **這個 KT 有好幾個人用**（[詳情](#在網頁啟用帳號功能)） |
| 有些人只能聊天，不能改金鑰、模型和套件 | 帳號，或在主機 token 之外再設**管理員 token** |

預設全部關著，每一項可以單獨打開，寫在設定檔的 ``[auth]``。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列、檔案 |
|---|---|---|
| 設定或更換主機 token | **管理** → **安全** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 設定或更換管理員 token | **管理** → **安全** | `kt admin set-admin-token` |
| 啟用或停用帳號功能 | **設定** → **帳號** | `config.toml` 的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 新增帳號、選它能做什麼 | **管理** → **帳號** | `kt admin users add`、`trust`、`limit` |
| 替忘記密碼的人設新密碼 | **管理** → **帳號** → **新密碼** | `kt admin users reset-password` |
| 讓別人自己建帳號 | **管理** → **邀請** | `kt admin invitations create` |
| 讓應用程式連到另一台伺服器 | 側邊欄的伺服器名稱 → **新增伺服器** | |

開了帳號功能時只有管理員看得到**管理**。ktui 不能設這些。

`config.toml` 寫壞了，誰能進來也不會變：「設定 → 安全檢查」會指出要改哪一行。

<a id="四個層級"></a>

## 四層

| 層 | 它在問什麼 | 什麼時候需要 |
|---|---|---|
| **L1** 選伺服器 | 應用程式要連哪個 KT | 一直都有，在應用程式裡選 |
| **L2** 主機 token | 你能連到這個 KT 嗎？ | 別的裝置連得到時 |
| **L3** 管理員 token | 你能改它的設定嗎？ | 想讓家人用但不能改設定 |
| **L4** 使用者帳號 | 你是誰？對話是誰的？ | 好幾個人一起用 |

可以同時用好幾層。好幾人用、又不想被亂改的家用伺服器開 L2、L3、L4；只有自己從別的裝置連開 L2 就夠；只在這台電腦用什麼都不用開。

<a id="架構不變量"></a>

## 登入管到哪裡

登入只在 API 這層（``api/auth/``）檢查，引擎和紀錄檔不知道什麼是使用者。有帳號時每個帳號有自己的引擎、worker 和對話資料夾，請求送到那個人的引擎。帳號的引擎有生物或 worker 時不停；同時超過十個才停最久沒用、裡面什麼都沒有的。

所以命令列的 ``kt run``、``kt list``、``kt resume`` 或 ktui 從來不用登入。

## 設定

都寫在 ``<config_dir>/config.toml`` 的 ``[auth]``：

```toml
[auth]
host_token = ""                   # 空的 = 不使用
admin_token = ""                  # 空的 = 不使用
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 這台電腦不用主機 token
session_expire_hours = 2160       # 90 天沒使用才需要重新登入
session_idle_minutes = 0          # 0 = 不使用這項限制
bcrypt_rounds = 12                # 密碼雜湊的強度
contact = ""                      # 可以問誰，會顯示在登入頁
refuse_public_without_login = true  # 見「來自網際網路的請求」
```

也能用環境變數，優先於設定檔：

| 環境變數 | 作用 |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | 主機 token |
| ``KT_AUTH_HOST_TOKEN_FILE`` | 從檔案讀取主機 token（Docker、systemd 的 secrets） |
| ``KT_AUTH_ADMIN_TOKEN`` | 管理員 token |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | 從檔案讀取管理員 token |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 登入能閒置幾小時 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 幾分鐘沒用就結束登入；``0`` = 不會 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密碼雜湊強度 |
| ``KT_AUTH_DB`` | 帳號資料庫路徑，取代 ``<config_dir>/auth.db`` |

用 ``*_FILE`` 時可以透過 Docker 的 ``secrets:`` 或 systemd 的 ``LoadCredential=`` 給 token，它就不會出現在 ``/proc/<pid>/environ``。

## 來自網際網路的請求

沒設登入時，連得到 KT 的人都能用。只要這台電腦上有通道程式，網際網路上的人就都連得到。別人連得到的 KT，要靠登入來保護。沒設登入時 KT 多擋一層：看起來是從 tunnel 或公開 proxy 來的請求（例如用公開網域名稱），KT 拒絕（403），除非設了下面任一項：

- 主機 token
- 使用者帳號，且 ``multi_user = "required"``

家中網路、VPN 位址，以及 ``my-pc``、``my-pc.local`` 這類名稱不受影響。桌面版更嚴：沒設登入時，它只回應自己的視窗，以及你一個一個放行的網址；其他名稱都拒絕，Tailscale 的名稱也算。agent 用的 [`kt-link`](symbionts.md) 在哪裡都不會被拒絕，因為它帶著代碼或金鑰。要用手機連 KT，請用[在外面使用](use-from-outside.md)，不要自己架 tunnel。

如果有別的機制檢查訪客（例如 Cloudflare Access、反向代理的登入或 IP 允許清單），請在電腦上的「設定」→ **手機與遠端**按**我已自行保護**，或跑 `kt serve tunnel allow-public`。兩個都會寫這項設定：

```toml
[auth]
refuse_public_without_login = false
```

放行後，瀏覽器裡開著的網站只要知道這個網址，也進得來。桌面版不看這項設定：在桌面版按**我已自行保護**，只放行剛才被拒絕的那一個網址，按旁邊的**移除**就收回。用指令的話也要寫上網址：`kt serve tunnel allow-public my-pc.tail1234.ts.net`。放行的網址存在 `app_names`：

```toml
[auth]
app_names = ["my-pc.tail1234.ts.net"]
```

你的 proxy 要保留 `Host`，或用 `X-Forwarded-Host` 帶上原本的名稱，而且它監聽的連接埠要和桌面版的不同。

### 其他網站的網頁

你的瀏覽器連得到 KT，所以你打開的任何網站也連得到。因此同樣情況下，KT 拒絕公開網站的網頁送來的請求和 WebSocket（403，``page_not_allowed``），除非那網頁就是從請求連的位址打開的。沒有網址的網頁（``Origin: null``）也一樣。程式送的（沒有 ``Origin``），以及從 ``localhost``、家中或 VPN 位址、``my-pc.local`` 這類名稱打開的網頁都能用。

要讓另一個 KT 的網頁能用，給它一個代碼，見[其他 KohakuTerrarium 的網頁](use-from-outside.md#其他-kohakuterrarium-的網頁)。之後它用 ``X-KT-Page-Key`` 送自己的金鑰，只對那個網站有效，KT 只存雜湊值。

反向代理改掉 ``Host`` 的話，KT 自己的網頁看起來像別的網站。請讓 proxy 保留 ``Host``；proxy 自己檢查訪客時也可以按**我已自行保護**。

<a id="通道後面的主機權杖"></a>

### 用 tunnel 時一定要主機 token

從網際網路來的請求不算「這台電腦」，就算通道程式在同一台上也一樣，所以 ``loopback_bypass`` 對它們沒有作用。

<a id="發現主機啟用了什麼"></a>

## 查開了哪幾層

```
GET /api/auth/capabilities                   （不需要登入）
```

網頁打開時先問這個，才知道要請你輸入什麼。回答只有開了什麼，沒有任何 token：

```json
{
  "schema": 1,
  "auth": {
    "host_token":  { "enabled": true,  "loopback_bypass": true },
    "admin_token": { "enabled": true },
    "multi_user":  { "enabled": true,  "mode": "required",
                      "registration": "invite_only" }
  }
}
```

## 第 2 層：主機 token

所有 ``/api/*`` 和 ``/ws/*`` 請求都要帶這個 token。

```bash
# 產生並存下新的主機 token。
kt admin set-host-token
# 換一個新的（和上面一樣）：
kt admin rotate-host-token
```

它寫在 ``<config_dir>/config.toml``。程式這樣送：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（建議，不會留在 proxy 的 log），**或**網址後面加 ``?token=<token>``（用 curl 比較方便）。

**網頁在另一個位址時的 WebSocket。** 瀏覽器開 WebSocket 不能帶 token，也不會把 cookie 送到別的位址。所以網頁先用一般請求 ``POST /api/auth/socket-ticket``（內容 ``{"path": "/ws/..."}``）拿一張票，再用 ``?kt_ticket=<ticket>`` 開 WebSocket。一張票只能用一次、只能用在那個路徑、30 秒內有效，權限跟拿票的人一樣。伺服器 log 看不到它。

**在瀏覽器輸入 token。** 需要時網頁直接問你，確認正確後存在瀏覽器。之後要改，打開側邊欄底部的「伺服器」（手機在設定裡），這台和其他伺服器的 token 都在那。

``GET /api/auth/host`` 回伺服器名稱和版本、現在登入的是誰、送來的管理員 token 對不對。它也設一個 cookie 讓網頁能載圖片和下載檔案。這個 cookie 只能讀（``GET``、``HEAD``），網頁裡的程式看不到，換 token 就失效。

**這台電腦不用 token。** 預設下 ``127.0.0.1`` 和 ``::1`` 來的請求不用主機 token（``loopback_bypass = true``），所以桌面應用程式打開就能用。這也包括這台電腦瀏覽器打開的每個頁面，別的網站也算；「設定 → 安全檢查」會列出這點。想讓本機也要 token，在 ``<config_dir>/config.toml`` 把 ``loopback_bypass`` 設 ``false``（或 ``KT_AUTH_LOOPBACK_BYPASS=0``）。放在反向代理後面時一定要這樣設：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 預檢。** ``OPTIONS`` 請求不用 token，因為瀏覽器先送它才送真正請求。

## 第 3 層：管理員 token

第二個 token **只**管會改設定的請求：加模型金鑰、MCP 伺服器、裝套件、改模型。看和聊天都不用。

```bash
kt admin set-admin-token
```

程式用 ``X-Admin-Token: <token>`` 送。缺它時回 401 和 ``X-Auth-Required: admin``，網頁就知道要請你輸入管理員 token，而不是請你登入。

適合**家用伺服器**：有主機 token 的人能聊天、看設定，只有有管理員 token 的人能改模型和裝套件。有帳號（第 4 層）時管理員帳號不用這個 token。

## 第 4 層：使用者帳號

每個人用自己的帳號登入，各有自己的對話、介面設定和 API token。

```toml
[auth]
multi_user = "required"           # 都要登入才能用
registration = "invite_only"
```

設 ``required`` 時所有 ``/api/*`` 和 ``/ws/*`` 都要登入，否則回 401 和 ``X-Auth-Required: user``。例外是 ``/api/auth/capabilities``、``login``、``logout``、``register`` 和套件的頁面檔案。帶管理員 token 時大部分整個伺服器的請求不用登入，但對話仍要。worker 用自己的 token 加入、不用帳號。設 ``optional`` 時不登入也能用。

**影響所有人的事只有管理員能做。** 有帳號時（``required`` 或 ``optional``）其他人不能：

- 改模型和金鑰、MCP 伺服器、套件；
- 中斷或封鎖 worker、部署東西過去、換它的 token、更新 KT、開關 skill。

新帳號從哪來：

| 設定 | 能自己註冊嗎 | 怎麼拿到帳號 |
|---|---|---|
| ``open`` | 能 | 任何人都能註冊（``POST /api/auth/register``） |
| ``invite_only`` | 要邀請 | 管理員在管理頁建一次性連結，或 ``kt admin invitations create`` |
| ``admin_only`` | 不能 | 管理員跑 ``kt admin users add <username>`` |

大家共用的設定（金鑰、模型、套件、MCP 伺服器、更新）只有能改的人看得到。

**怎麼登入：**

- **瀏覽器**：``POST /api/auth/login`` 設 cookie（``HttpOnly``、``SameSite=Lax``），之後瀏覽器自己帶。
- **應用程式、命令列、別位址的網頁**：用 ``POST /api/auth/tokens`` 建長期 API token，只顯示這一次，之後用 ``Authorization: Bearer <token>`` 送。

**密碼打錯時。** 連錯五次都不用等。之後每錯一次多等 5 秒、最多一分鐘，頁面倒數。帳號不鎖：等完打對就能登入、次數重算。還在等時再試收 429 和 ``Retry-After``。已登入的人不受影響；次數只記在記憶體。

**檔案放在哪裡：**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # 共用，由管理員管理
├── llm_profiles.yaml      # 共用，由管理員管理
├── mcp_servers.yaml       # 共用，由管理員管理
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── ui_prefs_devices.json
        ├── projects.json
        ├── gems/
        ├── work/          # 這個人自己的資料夾
        ├── project/       # 這個人自己的 Studio 專案
        ├── given.json     # 其他人送給這個人的副本
        └── sessions/
            └── <session-name>.kohakutr
```

金鑰、模型和 MCP 伺服器是**共用的**，管理員設一次就好。其他人看得到有哪些 MCP 伺服器，看不到參數、環境變數和標頭。對話和介面設定是**各人自己的**。

**工作資料夾。** 每個帳號有自己的 ``users/<user_id>/work``，第一次用到時建。新對話沒選別的資料夾就在這工作，選資料夾時它排最前。對話的檔案清單能新增、上傳、下載、改名、刪檔。沒帳號時從伺服器的工作資料夾開始。

**Studio 專案。** 每個帳號有自己的 ``users/<user_id>/project``，別的帳號看不到。第一個管理員用伺服器的本機專案。其他人在 Studio 選**伺服器的專案**也能打開，裡面的生物大家能用，信任帳號還能改。套件的生物和模組大家共用，編輯頁寫明並有按鈕複製：**做一份我自己的**複製到自己專案。第一個管理員的按鈕是**做一份來修改**，因為複製出來大家都看得到。

**看得到誰的對話。** 每人看自己的，新的存在自己資料夾。管理員也看得到共用資料夾裡的，同名時先用自己的。接受 worker 的主機上，每人看得到自己啟動、存在共用資料夾的，看不到別人的。沒記是誰啟動的舊對話，寫完整名稱能打開。併過的對話，啟動過其中一部分的人都看得到。

**把副本送給別人。** 在**歷史**裡對話的選單，或珍珠上按**把副本送給…**，可以送給同一伺服器的人。副本從此是對方的，在對方資料夾工作，兩人之間不留任何通道。每個有帳號的人在這看得到其他人名稱。哪些過去、哪些留下：[把副本送給別人](give-a-copy.md)。API 是 ``POST /api/sessions/<name>/give``，內容 ``{"to": "name"}``；回應的 ``left``、``pictures``、``away`` 說缺什麼。

**每個帳號的 worker。** 接受 worker 的主機上（設定 → **電腦**，或 ``kt serve start --mode lab-host``），每個 worker 屬於一個帳號，只有那人看得到它和上面的生物、對話。屬於誰看它用哪個 token 加入：主 token（``--lab-token``）屬於最早的管理員。替別人加電腦時管理員在設定 → **電腦**的**名稱與啟動…** 複製那人的指令，或用 ``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 建 token，存在 ``users/<user_id>/worker-token``。建新 token 不會讓連著的 worker 斷線。``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也能加 ``?account=<user_id>``，管理員能看、中斷、封鎖每個人的 worker。

**不能碰的資料夾。** 有帳號時管理員以外的人不能讀寫 ``<config_dir>``、對話資料夾和帳號資料庫，也不能在裡面啟動生物（403 ``host_path_refused``）。可用的是自己的 ``users/<user_id>/``、本機專案、預設工作資料夾，也能讀裝好的套件。電腦其他地方信任帳號都能用。

**信任帳號和受限帳號。** 管理員建帳號或邀請時決定，之後在帳號清單改：

| | 信任（預設） | 受限 |
|---|---|---|
| 資料夾 | 全部 | 自己的工作資料夾和 Studio 專案，加你指定的 |
| 跑指令、終端機、自己寫的程式 | 可以 | 不行 |
| 自己生物的 log、環境變數 | 可以 | 不行 |
| 伺服器 log（有每個人做了什麼） | 只有管理員 | 不行 |
| [電腦操作](computer-use.md#帳號)、[共用瀏覽器](browser.md#多使用者主機)和其中的登入 | 只有管理員 | 不行 |

信任帳號其實讀得到這台電腦上的全部，因為它的生物用伺服器的系統帳號執行指令。舊版本留下的和自己註冊的都是信任帳號。所有信任帳號共用同一份[可以工作的伺服器和容器](work-elsewhere.md)清單，也共用那個系統帳號的 SSH 登入。**管理 → 安全**列出誰碰得到什麼。

資料夾一行一個，或用 ``--folder``。``laptop: /home/me/code`` 是連著的電腦 ``laptop`` 上的資料夾。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限帳號的生物不能用：

- ``bash`` 和 ``python``、要在這台電腦啟動程式的 MCP 伺服器、本身是程式的模型；
- 生物自己資料夾裡的工具、外掛、觸發器、指令；
- 套件裡的這些東西，除非類別寫 ``runs_code = False``；
- 設定裡自寫的環境變數、``api_key_env``、``base_url``。它們只用伺服器設好的模型。

其他照常，檔案工具只能用開放的資料夾。用到沒開放的回 403 ``folder_not_open``，用到終端機、log、環境變數回 403 ``limited_account``。

改資料夾立刻生效。改成受限時執行中的生物停下、對話還在；改成信任時所有資料夾馬上可用，指令要在之後打開的對話才能用。網頁改的那人開著的連線和終端機中斷、頁面用新權限重連；``kt admin`` 改的幾秒內生效。

停用帳號後那人不能登入、生物不跑，東西都在。重新啟用後原本執行的對話回來。

## 在網頁啟用帳號功能

**設定** → **帳號** → **這個 KT 有好幾個人用**會問名稱和密碼建第一個管理員。之後每個人都要登入（`multi_user = "required"`）。執行中的東西停一下再繼續、連著的電腦重新加入，不用重啟。接著管理員到**管理** → **帳號**建其他帳號或邀請人，選每人能做什麼。別人電腦要加入時在設定 → **電腦**複製帶那個帳號 token 的指令。

同處的**停用帳號**取消登入：之後打開 KT 的人都看得到、改得了全部。啟用前的東西回原處；帳號建的對話仍在 `users/<user_id>/sessions`，再啟用時出現。

以前有過帳號的話，這裡現在的東西歸最早的管理員。請用那位管理員的名稱密碼登入，或取新名稱再加一位管理員。

只有能改伺服器設定的人看得到這裡：沒帳號也沒管理員 token 時是每個人，否則是管理員和有管理員 token 的人。啟動時設了 `KT_AUTH_MULTI_USER` 由它決定，網頁只說明。網頁改立刻生效；改 `config.toml` 或 `KT_AUTH_*` 要重啟伺服器。

<a id="引導配方"></a>

## 用命令列架家用伺服器

從頭開始：

```bash
# 1. 產生 token。
kt admin set-host-token
kt admin set-admin-token

# 2. 編輯 <config_dir>/config.toml，設定 multi_user 和 registration：
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. 建第一個管理員（會問密碼；網頁上也行）。
kt admin users add operator --role admin

# 4. 替家人建邀請。
kt admin invitations create --role user --expires-in-hours 168

# 5. 啟動伺服器。
kt serve start --host 0.0.0.0
```

把連結 ``<KT 的位址>/#invite=<token>`` 傳給每個人，打開就能取名、設密碼。管理頁建的邀請直接就是這種連結。

坐在那台電腦前的人，或有主機 token、管理員 token 的人，能在網頁建第一個管理員。前面有 proxy 又沒加 `X-Forwarded-For` 之類標頭時，每個人看起來都像坐在那台前：請先建第一個管理員，或設主機 token 加 `loopback_bypass = false` 再開放。

`kt admin` 也能列出、停用、刪除帳號、指定管理員、收回邀請，看 [`kt admin`](../reference/cli.md#kt-admin)。它用 `~/.kohakuterrarium`。伺服器啟動時指定了別的資料夾（`--home-dir` 或 `KT_CONFIG_DIR`）的話這裡也要指同一個：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

伺服器還沒有管理員時，會在終端機印出完整指令。

<a id="把現有單一使用者主機遷移到多使用者"></a>

## 有人忘記密碼或不再用

管理員在**管理** → **帳號**按**新密碼**替那人設一個。對方瀏覽器要重新登入，生物照跑，API token 還能用。之後自己在**設定** → **帳號**改。

自己在那裡改密碼時，其他瀏覽器登入立刻結束。同頁的**你在哪些地方登入**列出每個瀏覽器、手機、程式和上次使用時間，能一個個結束。API token 和程式換密碼後仍能進；KT 會說還有幾個，也在那裡結束。

**管理** → **安全** → **可以問誰**能寫一行自己的話，例如名字和電話。它出現在登入頁和 KT 說要找管理員的地方，打得開頁面的人都看得到。設定檔裡是 ``contact``。

登出時，這個瀏覽器裡打了沒送的內容、沒存的檔案和珍珠修改都清掉，下一個用的人看不到。同一 KT 的其他分頁重新載入顯示登入畫面。登入過期不清任何東西。

磁碟滿時大家仍能登入。這種登入留在記憶體到 KT 停，有空間就存；**設定** → **安全檢查**告訴管理員有幾個。

停用的帳號馬上停、生物和 Gems 一起停，重啟用後全回來。刪掉的帳號回不來，但對話和檔案仍在 ``users/<user_id>/``，除了管理員誰也打不開。管理員在**設定** → **檔案**看得到每人占多少磁碟，已刪帳號留下的資料夾也在；沒人需要時自己刪。

## 原本一人用、現在要好幾人用

開帳號功能後原本的東西歸第一個管理員：對話、Gems、共生者、電腦、專案、釘選和封存的對話、網頁設定，以及 Studio 裡的生物和跟它們的對話。紀錄檔不移動；之後關掉帳號功能大家又都能用，內容是管理員留下的樣子。

要把對話、專案、網頁設定和 Studio 對話交給另一個帳號，搬過去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # 只說會搬什麼
kt admin migrate --from-shared-state --to-user NAME
```

請先停 KT：開著的對話不搬，指令會說是哪些。原本在跑的對話、Gems、共生者在 KT 再啟動時從新地方繼續。

<a id="加密原語"></a>

## 用了哪些加密方式

| 用途 | 方式 |
|---|---|
| 密碼 | bcrypt（強度可設，預設 12） |
| API token | 只存 SHA3-512 雜湊 |
| 登入 ID | ``secrets.token_urlsafe(32)``（256 位元） |
| 比對 token | ``secrets.compare_digest``（耗時固定，猜不出） |

API token 和邀請是隨機產生、資料庫只有雜湊，就算外流也不能拿來登入。

<a id="威脅模型"></a>

## 擋得住什麼、擋不住什麼

**設定 → 安全檢查**列出這個 KT 現在哪裡是開的，例如別人不登入就連得到、任何人都能註冊，每項有按鈕處理。`kt doctor` 印同一份清單；伺服器需要登入時只印關於本機的。

| 發生什麼 | 哪一層擋 |
|---|---|
| 同網路的人找到埠直接打 API | L2 |
| 室友用共用伺服器改了你的模型設定 | L3 或 L4 |
| 兩人的對話混在一起 | L4 |
| 網址裡的 token 留在 proxy log | 用子協定送 WebSocket token |

**擋不住**：

- 能在那台電腦讀 ``<config_dir>/`` 的人。看得到 ``auth.db``（密碼的 bcrypt 雜湊）和每個人的紀錄檔。登入管 API，不管作業系統。
- 信任帳號：它的生物有指令或檔案工具而沒開 sandbox 時，或有人打開生物的終端機時，都是用伺服器的系統帳號在跑，所以讀得到一樣的檔案，含別人的資料夾。
- 量時間或看流量猜的攻擊。

## TLS

KT 自己**不**處理 HTTPS，請在前面放反向代理（Caddy、nginx、Traefik），見[反向代理與 TLS](deployment-reverse-proxy.md)。

<a id="參見"></a>

## 延伸閱讀

- [用 Docker 部署](deployment-docker.md)：用 ``secrets:`` 給 token。
- [用 systemd 部署](deployment-systemd.md)：用 ``LoadCredential=`` 給 token。
- [反向代理與 TLS](deployment-reverse-proxy.md)：HTTPS，以及頁面放別處時的 CORS。

---
title: 登入與 token
summary: 誰能用這個 KT、誰能改它的設定：主機 token、管理員 token、使用者帳號，以及來自網際網路的請求。預設都沒有打開。
tags:
  - guides
  - deployment
  - authentication
---

# 登入與 token

KT 預設不需要登入，只有這台電腦能用。要讓家裡的其他人、別的裝置或網際網路上的人使用時，可以加上登入。這裡有四層，都可以單獨打開，寫在設定檔的 ``[auth]`` 裡；一層都不打開，就和原來一樣。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列、檔案 |
|---|---|---|
| 設定或更換主機 token | **管理** → **安全** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 設定或更換管理員 token | **管理** → **安全** | `kt admin set-admin-token` |
| 啟用或停用帳號 | **設定** → **帳號** | `config.toml` 的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 新增帳號、選擇它能做什麼 | **管理** → **帳號** | `kt admin users add`、`trust`、`limit` |
| 替忘記密碼的人設新密碼 | **管理** → **帳號** → **新密碼** | `kt admin users reset-password` |
| 讓別人自己建立帳號 | **管理** → **邀請** | `kt admin invitations create` |
| 讓應用程式連到另一台伺服器 | 側邊欄的伺服器名稱 → **新增伺服器** | |

啟用帳號時，管理員才看得到 **管理**。ktui 不能設定這些。

<a id="四個層級"></a>

## 四層

| 層 | 它在問什麼 | 什麼時候需要 |
|---|---|---|
| **L1** 選擇伺服器 | 應用程式要連到哪一個 KT | 一直都有，在應用程式裡選 |
| **L2** 主機 token | 你可以連到這個 KT 嗎？ | 別的裝置連得到它時 |
| **L3** 管理員 token | 你可以改它的設定嗎？ | 想讓家人使用，但不能改設定 |
| **L4** 使用者帳號 | 你是誰？對話是誰的？ | 好幾個人一起用 |

可以同時用好幾層。好幾個人用、又不想被亂改的家用伺服器，打開 L2、L3、L4；只有自己從別的裝置連，打開 L2 就夠；只在這台電腦上用，什麼都不用開。

<a id="架構不變量"></a>

## 登入只管 HTTP API

登入只在 API 這一層（``api/auth/``）檢查，引擎和紀錄檔不知道什麼是使用者。有帳號時，每個帳號各有自己的引擎、worker 和對話資料夾，請求會送到那個人的引擎。帳號的引擎有生物或 worker 時不會停；同時超過十個時，才會停掉最久沒用、裡面什麼都沒有的。

所以在命令列用 ``kt run``、``kt list``、``kt resume`` 或 ktui，從來不需要登入。

## 設定

都寫在 ``<config_dir>/config.toml`` 的 ``[auth]`` 裡：

```toml
[auth]
host_token = ""                   # 空的 = 不使用
admin_token = ""                  # 空的 = 不使用
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 這台電腦不用主機權杖
session_expire_hours = 2160       # 90 天沒使用才需要重新登入
session_idle_minutes = 0          # 0 = 不使用這項限制
bcrypt_rounds = 12                # 密碼雜湊的強度
contact = ""                      # 可以問誰，會顯示在登入頁
refuse_public_without_login = true  # 見「來自網際網路的請求」
```

也可以用環境變數，它們優先於設定檔：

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
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 登入可以閒置幾小時 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 幾分鐘沒有使用就結束登入；``0`` = 不會 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密碼雜湊的強度 |
| ``KT_AUTH_DB`` | 帳號資料庫的路徑，取代 ``<config_dir>/auth.db`` |

用 ``*_FILE`` 時，可以透過 Docker 的 ``secrets:`` 或 systemd 的 ``LoadCredential=`` 提供 token，它就不會出現在 ``/proc/<pid>/environ`` 裡。

## 來自網際網路的請求

沒有設定登入時，連得到 KT 的人都能用它。只要這台電腦上有一個通道程式，網際網路上的所有人就都連得到。所以看起來是從通道或公開的代理來的請求（例如用公開的網域名稱），KT 會拒絕（403），除非設定了以下其中一項：

- 主機 token
- 使用者帳號，且 ``multi_user = "required"``

家中網路、VPN 位址，以及 ``my-pc``、``my-pc.local`` 這類名稱不受影響。要用手機連到 KT，
請使用[在外面使用](use-from-outside.md)，不要自己架設通道。

如果有其他機制檢查訪客，例如 Cloudflare Access、反向代理上的登入或 IP 允許清單，請在
電腦上的 **設定 → 手機與遠端** 按 **我已自行保護**，或執行 `kt serve tunnel allow-public`。
兩者都會寫入這項設定：

```toml
[auth]
refuse_public_without_login = false
```

### 其他網站的網頁

你的瀏覽器連得到 KT，所以你打開的任何網站也連得到。因此在同樣的情況下，KT 會拒絕從公開網站的網頁送來的請求和 WebSocket（403，``page_not_allowed``），除非那個網頁就是從請求所連的位址打開的。沒有網址的網頁（``Origin: null``）也一樣。程式送來的（沒有 ``Origin``），以及從 ``localhost``、家中或 VPN 的位址、``my-pc.local`` 這類名稱打開的網頁，都可以用。

要讓另一個 KT 的網頁可以用，給它一個代碼，見[其他 KohakuTerrarium 的網頁](use-from-outside.md#其他-kohakuterrarium-的網頁)。之後它會用 ``X-KT-Page-Key`` 送出自己的金鑰，這把金鑰只對那個網站有效，KT 只存它的雜湊值。

反向代理如果改掉了 ``Host``，KT 自己的網頁看起來就像別的網站。請讓代理保留 ``Host``；代理自己會檢查訪客時，也可以按 **我已自行保護**。

<a id="通道後面的主機權杖"></a>

### 用通道時，一定要主機 token

從網際網路來的請求不算「這台電腦」，就算通道程式在同一台電腦上也一樣，所以 ``loopback_bypass`` 對它們沒有作用。

<a id="發現主機啟用了什麼"></a>

## 查詢打開了哪幾層

```
GET /api/auth/capabilities                   （不需要登入）
```

網頁打開時先問這個，才知道要請你輸入什麼。回答裡只有打開了什麼，沒有任何 token：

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

所有的 ``/api/*`` 和 ``/ws/*`` 請求都要帶著這個 token。

```bash
# 產生並存下新的主機權杖。
kt admin set-host-token
# 換一個新的（和上面一樣）：
kt admin rotate-host-token
```

它寫在 ``<config_dir>/config.toml``。程式這樣送出：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（建議，不會留在代理的 log 裡），**或**網址後面加 ``?token=<token>``（用 curl 時比較方便）。

**網頁在另一個位址時的 WebSocket。** 瀏覽器打開 WebSocket 時不能帶 token，也不會送 cookie 到別的位址。所以網頁先用一般的請求 ``POST /api/auth/socket-ticket``（內容是 ``{"path": "/ws/..."}``）拿一張票，再用 ``?kt_ticket=<ticket>`` 打開 WebSocket。一張票只能用一次，只能用在那個路徑，30 秒內有效，權限和拿票的人一樣。伺服器的 log 裡看不到它。

**在瀏覽器裡輸入 token。** 需要時網頁會直接問你，確認正確後存在瀏覽器裡。之後要改，打開側邊欄底部的「伺服器」（手機上在設定裡），這台和其他伺服器的 token 都在那裡。

``GET /api/auth/host`` 會回答：伺服器的名稱和版本、現在登入的是誰、送來的管理員 token 對不對。它也會設定一個 cookie，讓網頁能載入圖片和下載檔案。這個 cookie 只能讀取（``GET`` 和 ``HEAD``），網頁裡的程式碼看不到它，換了 token 就失效。

**這台電腦不用 token。** 預設情況下，來自 ``127.0.0.1`` 和 ``::1`` 的請求不需要主機 token（``loopback_bypass = true``），所以桌面應用程式打開就能用。這也包括這台電腦的瀏覽器裡打開的每個頁面，別的網站也算；「設定 → 安全檢查」會列出這一點。想讓這台電腦也要 token，在 ``<config_dir>/config.toml`` 把 ``loopback_bypass`` 設為 ``false``（或設定 ``KT_AUTH_LOOPBACK_BYPASS=0``）。放在反向代理後面時一定要這樣設：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 的預先檢查。** ``OPTIONS`` 請求不需要 token，因為瀏覽器會先送它，才送真正的請求。

## 第 3 層：管理員 token

第二個 token，**只**管會改設定的請求：加入模型的金鑰、MCP 伺服器、安裝套件、修改模型。看和聊天都不需要它。

```bash
kt admin set-admin-token
```

程式用 ``X-Admin-Token: <token>`` 送出。缺少它時回傳 401 和 ``X-Auth-Required: admin``，網頁就知道該請你輸入管理員 token，而不是請你登入。

適合**家用伺服器**：有主機 token 的人可以聊天、看設定，只有持有管理員 token 的人可以改模型和安裝套件。有帳號（第 4 層）時，管理員的帳號不需要這個 token。

## 第 4 層：使用者帳戶

每個人用自己的帳號登入，各有自己的對話、介面設定和 API token。

```toml
[auth]
multi_user = "required"           # 都要登入才能用
registration = "invite_only"
```

設為 ``required`` 時，所有的 ``/api/*`` 和 ``/ws/*`` 都要登入，否則回傳 401 和 ``X-Auth-Required: user``。例外是 ``/api/auth/capabilities``、``login``、``logout``、``register``，以及套件的頁面檔案。帶著管理員 token 時，大多數關於整個伺服器的請求不用登入，但對話仍然要。worker 用自己的 token 加入，不用帳號。設為 ``optional`` 時，不登入也能用。

**影響所有人的事，只有管理員能做。** 有帳號時（``required`` 或 ``optional``），其他人不能：

- 改模型和金鑰、MCP 伺服器、套件；
- 中斷或封鎖 worker、把東西部署過去、換掉它的 token，更新 KT，打開或關掉 skill。

新的帳號從哪裡來：

| 設定 | 可以自己註冊嗎 | 怎麼得到帳號 |
|---|---|---|
| ``open`` | 可以 | 任何人都能註冊（``POST /api/auth/register``） |
| ``invite_only`` | 要有邀請 | 管理員在管理頁建立只能用一次的連結，或用 ``kt admin invitations create`` |
| ``admin_only`` | 不行 | 管理員執行 ``kt admin users add <username>`` |

大家共用的設定（金鑰、模型、套件、MCP 伺服器、更新），只有能改的人看得到。

**怎麼登入：**

- **瀏覽器**：``POST /api/auth/login`` 設定一個 cookie（``HttpOnly``、``SameSite=Lax``），之後瀏覽器會自己帶上。
- **應用程式、命令列、其他位址的網頁**：用 ``POST /api/auth/tokens`` 建立一個長期的 API token，只顯示這一次，之後用 ``Authorization: Bearer <token>`` 送出。

**密碼不正確時。** 連續錯五次都不用等。之後每錯一次，要等的時間多 5 秒，最多一分鐘，頁面會倒數。帳號不會鎖住：等完輸入正確的密碼就能登入，次數也重新算。還在等的時候再試會收到 429 和 ``Retry-After``。已經登入的人不受影響；次數只記在記憶體裡。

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
        ├── projects.json
        ├── gems/
        ├── work/          # 這個人自己的資料夾
        ├── project/       # 這個人自己的 Studio 專案
        ├── given.json     # 其他人送給這個人的副本
        └── sessions/
            └── <session-name>.kohakutr
```

金鑰、模型和 MCP 伺服器是**共用的**，管理員設定一次就好。其他人看得到有哪些 MCP 伺服器，看不到它們的參數、環境變數和標頭。對話和介面設定則是**每個人各自的**。

**工作資料夾。** 每個帳號有自己的資料夾 ``users/<user_id>/work``，第一次用到時建立。新對話沒有選別的資料夾時，就在這裡工作，選資料夾時它也排在最前面。在對話的檔案清單裡可以新增、上傳、下載、重新命名和刪除檔案。沒有帳號時，從伺服器的工作資料夾開始。

**Studio 專案。** 每個帳號有自己的 Studio 專案 ``users/<user_id>/project``，別的帳號看不到裡面的東西。第一個管理員用的則是伺服器的本機專案。其他人在 Studio 選**伺服器的專案**也能打開它，裡面的生物大家都能用，信任帳號還能修改。套件裡的生物和模組是大家共用的，編輯頁會寫明，也有按鈕可以複製：**做一份我自己的**會複製到自己的專案裡。第一個管理員的按鈕是**做一份來修改**，因為複製出來的大家都看得到。

**看得到誰的對話。** 每個人看到的是自己的，新的也存在自己的資料夾裡。管理員還看得到共用資料夾裡的，名稱相同時先用自己的。在接受 worker 的主機上，每個人看得到自己啟動、存在共用資料夾裡的，看不到別人的。沒有記下是誰啟動的舊對話，寫出完整名稱就能打開。合併過的對話，每個啟動過其中一部分的人都看得到。

**把副本送給別人。** 在**歷史**裡對話的選單，或在珍珠上按**把副本送給…**，就能送給同一個伺服器上的人。副本從此是對方的，在對方自己的資料夾裡工作，兩個人之間不會留下任何通道。每個有帳號的人在這裡都看得到其他人的名稱。哪些會過去、哪些留下：[把副本送給別人](give-a-copy.md)。API 是 ``POST /api/sessions/<name>/give``，內容為 ``{"to": "name"}``；回應裡的 ``left``、``pictures`` 和 ``away`` 說明缺了什麼。

**每個帳號的 worker。** 在接受 worker 的主機上（設定 → **電腦**，或 ``kt serve start --mode lab-host``），每個 worker 屬於一個帳號，只有那個人看得到它和上面的生物、對話。屬於誰，看它用哪個 token 加入：主 token（``--lab-token``）屬於最早的管理員。要替別人加入電腦，管理員在設定 → **電腦** 的 **名稱與啟動…** 複製那個人的指令，或用 ``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 建立 token，它存在 ``users/<user_id>/worker-token``。建立新的 token 不會讓連著的 worker 斷線。``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也可以加上 ``?account=<user_id>``，管理員能看、中斷和封鎖每個人的 worker。

**不能碰的資料夾。** 有帳號時，管理員以外的人不能讀寫 ``<config_dir>``、對話資料夾和帳號資料庫，也不能在裡面啟動生物（403 ``host_path_refused``）。可以用的是自己的 ``users/<user_id>/``、本機專案、預設的工作資料夾，也可以讀已安裝的套件。電腦上的其他地方，信任帳號都能用。

**信任帳號和受限帳號。** 管理員建立帳號或邀請時決定，之後可以在帳號清單裡改：

| | 信任（預設） | 受限 |
|---|---|---|
| 資料夾 | 全部 | 自己的工作資料夾和 Studio 專案，以及你指定的資料夾 |
| 執行指令、終端機、自己寫的程式碼 | 可以 | 不可以 |
| 自己的生物的 log、環境變數 | 可以 | 不可以 |
| 伺服器的 log，裡面有每個人做了什麼 | 只有管理員 | 不可以 |
| [電腦操作](computer-use.md#帳戶)、[共用的瀏覽器](browser.md#多使用者主機)和其中的登入 | 只有管理員 | 不可以 |

信任帳號其實讀得到這台電腦上的所有東西，因為它的生物是用伺服器的系統帳號執行指令。舊版本留下的帳號，和自己註冊的帳號，都是信任帳號。**管理 → 安全** 會列出誰碰得到什麼。

資料夾一行寫一個，或用 ``--folder``。``laptop: /home/me/code`` 是指連著的電腦 ``laptop`` 上的資料夾。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限帳號的生物不能使用：

- ``bash`` 和 ``python``、要在這台電腦上啟動程式的 MCP 伺服器，以及本身是一個程式的模型；
- 生物自己資料夾裡的工具、外掛、觸發器和指令；
- 套件裡的這些東西，除非類別寫了 ``runs_code = False``；
- 設定裡自己寫的環境變數、``api_key_env`` 和 ``base_url``。它們只用伺服器上設定好的模型。

其他的都照常，檔案工具只能用在開放的資料夾。用到沒有開放的資料夾時回傳 403 ``folder_not_open``，用到終端機、log 和環境變數時回傳 403 ``limited_account``。

改了資料夾馬上生效。改成受限時，正在執行的生物會停下，對話都還在；改成信任時，所有資料夾馬上可以用，指令則要在之後打開的對話裡才能用。在網頁上改的，那個人打開的連線和終端機會中斷，頁面會用新的權限重新連上；用 ``kt admin`` 改的，幾秒內生效。

停用帳號之後，那個人不能登入，生物也不會執行，但東西都還在。重新啟用後，原本在執行的對話會回來。

## 在網頁上啟用帳戶

**設定** → **帳號** → **這個 KT 有好幾個人用** 會問你名稱和密碼，建立第一個管理員。之後每個人都要登入（`multi_user = "required"`）。正在執行的東西會停一下再繼續，連著的電腦會重新加入，不用重新啟動。接著管理員在 **管理** → **帳號** 建立其他帳號或邀請別人，並選擇每個人可以做什麼。別人的電腦要加入時，在設定 → **電腦** 複製有那個帳號 token 的指令。

同一個地方的 **停用帳號** 會取消登入：之後打開 KT 的人都看得到、也改得了所有東西。啟用帳號之前的東西會回到原處；用帳號建立的對話還存在 `users/<user_id>/sessions`，再次啟用帳號時就會出現。

如果以前有過帳號，現在這裡的東西會歸最早的管理員。請用那位管理員的名稱和密碼登入，或取一個新名稱，再加一位管理員。

只有能改伺服器設定的人看得到這裡：沒有帳號也沒有管理員 token 時是每個人，否則是管理員和有管理員 token 的人。啟動時設定了 `KT_AUTH_MULTI_USER` 的話，由它決定，網頁只會說明。在網頁上改的馬上生效；改 `config.toml` 或 `KT_AUTH_*` 要重新啟動伺服器。

<a id="引導配方"></a>

## 用命令列架一個家用伺服器

從頭開始：

```bash
# 1. 產生權杖。
kt admin set-host-token
kt admin set-admin-token

# 2. 編輯 <config_dir>/config.toml，設定 multi_user 和 registration：
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. 建立第一個管理員（會問密碼；在網頁上也可以做）。
kt admin users add operator --role admin

# 4. 為家人建立邀請。
kt admin invitations create --role user --expires-in-hours 168

# 5. 啟動伺服器。
kt serve start --host 0.0.0.0
```

把連結 ``<KT 的位址>/#invite=<權杖>`` 傳給每個人，打開後就能取名字、設密碼。在管理頁建立的邀請，直接就是這樣的連結。

坐在那台電腦前的人，或有主機 token 或管理員 token 的人，可以在網頁上建立第一個管理員。如果前面有一個代理，而它沒有加上 `X-Forwarded-For` 之類的標頭，每個人看起來都像坐在那台電腦前：請先建立第一個管理員，或設定主機 token 並加上 `loopback_bypass = false`，再開放給別人。

`kt admin` 也能列出、停用和刪除帳號、指定管理員、收回邀請，見 [`kt admin`](../reference/cli.md#kt-admin)。它用的是 `~/.kohakuterrarium`。伺服器啟動時指定了別的資料夾（`--home-dir` 或 `KT_CONFIG_DIR`）的話，這裡也要指定同一個：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

伺服器還沒有管理員時，會在終端機印出完整的指令。

<a id="把現有單一使用者主機遷移到多使用者"></a>

## 有人忘記密碼，或者不再使用

管理員在**管理** → **帳號**按**新密碼**，替那個人設一個。對方的瀏覽器要重新登入，生物照常執行，API token 也還能用。之後可以自己在**設定** → **帳號**更改。

自己在那裡更改密碼時，其他所有瀏覽器的登入會馬上結束。同一頁的**你在哪些地方登入**列出每個瀏覽器、手機和程式，以及上次使用的時間，可以一個一個結束。API token 和程式換了密碼也還能進來；KT 會說還有幾個，也在那裡結束。

**管理** → **安全** → **可以問誰**可以寫一行自己的話，例如名字和電話。它會出現在登入頁，以及 KT 說需要管理員的地方，打得開頁面的人都看得到。設定檔裡是 ``contact``。

登出時，在這個瀏覽器裡打了但沒有送出的內容，以及還沒儲存的檔案和珍珠的修改，都會移除，下一個用這個瀏覽器的人不會看到。同一個 KT 的其他分頁會重新載入，顯示登入畫面。登入過期則不會移除任何東西。

磁碟滿的時候，大家仍然可以登入。這樣的登入會留在記憶體裡直到 KT 停止，一有空間就會存下來；**設定** → **安全檢查**會告訴管理員有幾個。

停用的帳號馬上停下，生物和 Gems 也一起停，重新啟用後全部回來。刪除的帳號回不來，但對話和檔案還在 ``users/<user_id>/``，除了管理員誰也打不開。管理員在**設定** → **檔案**看得到每個人占了多少磁碟空間，已刪除帳號留下的資料夾也在裡面；沒有人需要時，可以自己把那個資料夾刪掉。

## 原本一個人用，現在要好幾個人用

啟用帳號後，原本的東西歸第一個管理員：對話、Gems、共生者、電腦、專案、釘選和隱藏的對話、網頁的設定，還有 Studio 裡的生物和跟它們的對話。對話的檔案不會移動；再把帳號關掉時，大家又都能用，內容是管理員留下的樣子。

要把對話、專案、網頁的設定和 Studio 裡的對話交給另一個帳號，就搬過去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # 只說會搬什麼
kt admin migrate --from-shared-state --to-user NAME
```

請先停止 KT：打開著的對話不會搬走，指令會說是哪些。原本在執行的對話、Gems 和共生者，會在 KT 再次啟動時從新的地方繼續。

<a id="加密原語"></a>

## 用了哪些加密方式

| 用途 | 方式 |
|---|---|
| 密碼 | bcrypt（強度可以設定，預設 12） |
| API token | 只存 SHA3-512 雜湊值 |
| 登入的 ID | ``secrets.token_urlsafe(32)``（256 位元） |
| 比較 token | ``secrets.compare_digest``（花的時間都一樣，猜不出來） |

API token 和邀請是隨機產生的，資料庫裡只有雜湊值，就算資料庫外流也不能拿來登入。

<a id="威脅模型"></a>

## 擋得住什麼，擋不住什麼

**設定 → 安全檢查** 會列出這個 KT 現在有哪些地方是開放的，例如別人不用登入就連得到、任何人都能註冊，每一項都有一個按鈕可以處理。`kt doctor` 會印出同一份清單；伺服器需要登入時，只印出關於這台電腦本身的。

| 發生什麼 | 哪一層擋住 |
|---|---|
| 同一個網路裡的人找到連接埠，直接呼叫 API | L2 |
| 室友用共用的伺服器時改了你的模型設定 | L3 或 L4 |
| 兩個人的對話混在一起 | L4 |
| 網址裡的 token 留在代理的 log 裡 | 用子協定送出 WebSocket 的 token |

**擋不住**：

- 能在那台電腦上讀 ``<config_dir>/`` 的人。他們看得到 ``auth.db``（裡面是密碼的 bcrypt 雜湊值）和每個人的紀錄檔。登入管的是 API，不是作業系統。
- 信任帳號：它的生物能執行指令，也能打開終端機，用的是伺服器的系統帳號，所以讀得到同樣的檔案，包括別人的資料夾。
- 靠量時間或觀察流量來猜的攻擊。

## TLS

KT 自己**不**處理 HTTPS，請在前面放一個反向代理（Caddy、nginx、Traefik），見[反向代理與 TLS](deployment-reverse-proxy.md)。

<a id="參見"></a>

## 延伸閱讀

- [用 Docker 部署](deployment-docker.md)：用 ``secrets:`` 提供 token。
- [用 systemd 部署](deployment-systemd.md)：用 ``LoadCredential=`` 提供 token。
- [反向代理與 TLS](deployment-reverse-proxy.md)：HTTPS，以及頁面放在別處時的 CORS 設定。

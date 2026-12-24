---
title: 身份驗證
summary: 四個可選的身份驗證層（主機權杖、管理員密碼、使用者帳戶）在 API 伺服器邊界堆疊。依部署形態設定；預設全部關閉。
tags:
  - guides
  - deployment
  - authentication
---

# 身份驗證

KohakuTerrarium 預設以無身份驗證模式執行，適合桌面應用程式在
loopback 上執行，作業系統使用者即為信任邊界。其他情境（區網主機、
家庭伺服器、網際網路暴露的部署）有四個可選的身份驗證層在 API
伺服器上堆疊。每一層都透過 ``[auth]`` 設定區段選擇性啟用；預設值
保留單一使用者開放主機行為。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列、檔案 |
|---|---|---|
| 設定或更換主機權杖 | **管理** → **安全性** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 設定或更換管理員權杖 | **管理** → **安全性** | `kt admin set-admin-token` |
| 啟用或停用帳戶 | **設定** → **帳戶** | `config.toml` 的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 新增帳號、選擇它能做什麼 | **管理** → **使用者** | `kt admin users add`、`trust`、`limit` |
| 替忘記密碼的人設新密碼 | | `kt admin users reset-password` |
| 讓別人自己建立帳號 | **管理** → **邀請** | `kt admin invitations create` |
| 讓應用程式連到另一台伺服器 | 側邊欄的伺服器名稱 → **新增伺服器** | |

啟用帳號時，管理員才看得到 **管理**。ktui 不能設定這些。

## 四個層級

| 層級 | 關卡 | 使用情境 |
|---|---|---|
| **L1** 主機選擇 | 僅前端：應用程式連接哪個後端 | 總是啟用（打包應用程式內建） |
| **L2** 主機權杖 | "用戶端是否被允許連接此主機？" | 區網 / 網際網路暴露的主機 |
| **L3** 管理員權杖 | "呼叫者是否被允許修改主機設定？" | 你希望家人使用主機但不給設定權限 |
| **L4** 使用者帳戶 | "請求作用於哪個使用者的工作階段 / UI 偏好？" | 多使用者共用主機 |

各層可以組合。鎖定設定的多使用者家庭伺服器同時啟用 L2 + L3 + L4；
單一使用者區網主機只啟用 L2；預設桌面什麼都不啟用。

## 架構不變量

身份驗證完全位於 API 伺服器邊界（``api/auth/``）。引擎、Studio、
terrarium runtime 和 session store 對使用者、權杖、主機**毫不知情**。
當 L4 啟用時，每個已認證請求會路由到其帳戶的節點：一個 ``Terrarium`` 引擎、
它的 worker 和它的工作階段資料夾。引擎本身保持單租戶。節點不會因為閒置而停止，仍有
生物或 worker 的節點也絕不會停止：超過十個節點時，只會停止最久未使用且兩者都
沒有的節點，否則保留所有節點。

這意味著 CLI（``kt run``、``kt list``、``kt resume``）和內嵌 TUI
在所有身份驗證模式下保持不變；只有 FastAPI 伺服器進行多路復用。

## 設定

所有設定都在 ``<config_dir>/config.toml`` 的 ``[auth]`` 區段下：

```toml
[auth]
host_token = ""                   # 空字串 = 關閉
admin_token = ""                  # 空字串 = 關閉
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 127.0.0.1 跳過 L2
session_expire_hours = 2160       # 登入 90 天沒使用才失效
session_idle_minutes = 0          # 0 = 不按閒置過期
bcrypt_rounds = 12                # 密碼雜湊成本因子
refuse_public_without_login = true  # 見「來自網際網路的請求」
```

環境變數覆寫（最高優先級）：

| 環境變數 | 含義 |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | L2 權杖（內嵌） |
| ``KT_AUTH_HOST_TOKEN_FILE`` | 從檔案讀取 L2 權杖（Docker / systemd secrets） |
| ``KT_AUTH_ADMIN_TOKEN`` | L3 權杖（內嵌） |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | 從檔案讀取 L3 權杖 |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 登入可以閒置幾小時 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 幾分鐘沒有使用就結束登入；``0`` = 不會 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密碼雜湊的成本係數 |
| ``KT_AUTH_DB`` | 帳戶資料庫的路徑，取代 ``<config_dir>/auth.db`` |

``*_FILE`` 變體的存在是為了讓密鑰透過 Docker ``secrets:`` 掛載或
systemd ``LoadCredential=`` 指令傳遞，它們永遠不會出現在
``/proc/<pid>/environ`` 中。

## 來自網際網路的請求

沒有設定登入時，KT 會回應所有連得到它的人。同一台機器上的通道程式會讓網際網路上的
所有人都連得到。因此，帶有通道或公開代理特徵（例如公開的主機名稱）的請求會被 KT 拒絕
（403），除非設定了以下其中一項：

- 主機權杖
- 使用者帳戶，且 ``multi_user = "required"``

家中網路、VPN 位址，以及 ``my-pc``、``my-pc.local`` 這類名稱不受影響。要用手機連到 KT，
請使用[在外面使用](use-from-outside.md)，不要自己架設通道。

如果有其他機制檢查訪客，例如 Cloudflare Access、反向代理上的登入或 IP 允許清單，請在
電腦上的 **設定 → 手機與遠端** 按 **我自己有擋**，或執行 `kt serve tunnel allow-public`。
兩者都會寫入這項設定：

```toml
[auth]
refuse_public_without_login = false
```

### 其他網站的網頁

你電腦上的瀏覽器不管顯示哪個網站，也都連得到 KT。因此在同樣的條件下，如果網頁的網址
（``Origin`` 標頭）是公開的名稱或位址，而且不是請求所連的位址，KT 也會拒絕它的請求和
WebSocket（403，``page_not_allowed``）；沒有網址的網頁（``Origin: null``）也一樣。沒有
``Origin`` 的請求（程式），以及 ``localhost``、家中或 VPN 位址、``my-pc.local`` 這類名稱的
網頁，都會得到回應。

另一個 KT 的網頁用代碼放行，見
[其他 KohakuTerrarium 的網頁](use-from-outside.md#其他-kohakuterrarium-的網頁)。之後它會在
``X-KT-Page-Key`` 標頭中送出自己的金鑰；KT 只儲存金鑰的雜湊值。這把金鑰只對那個網站有效。

如果反向代理轉送請求時改掉了瀏覽器中的 ``Host``，KT 自己的網頁看起來就像別的網站。請讓代理
保留 ``Host``；如果代理會檢查訪客，也可以按 **我自己有擋**。

### 通道後面的主機權杖

``loopback_bypass`` 也不適用於來自網際網路的請求：經由同一台機器上的通道時，一律需要主機
權杖。

## 發現主機啟用了什麼

```
GET /api/auth/capabilities                   （無需認證）
```

前端在任何其他 API 呼叫之前先存取這個端點，以了解需要提示什麼。
回應不包含任何密鑰，只有啟用旗標 + 模式中繼資料：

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

## 第 2 層：主機權杖

一個共用密鑰控制每一個 ``/api/*`` 和 ``/ws/*`` 請求。

```bash
# 產生 + 儲存新的 host_token。
kt admin set-host-token
# 輪換已有的權杖（效果相同；別名）：
kt admin rotate-host-token
```

權杖寫入 ``<config_dir>/config.toml``。用戶端透過以下方式提供：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（首選，
  不會洩漏到代理日誌中）**或** ``?token=<token>`` 查詢字串
  （便於 curl 使用的回退方案）。

**網頁在另一個位址時的 WebSocket。** 瀏覽器開 WebSocket 時不能帶登入標頭，cookie
也不會送到另一個位址。所以網頁先用一般的、已登入的請求
``POST /api/auth/socket-ticket``（內容是 ``{"path": "/ws/..."}``）拿一張票，再用
``?kt_ticket=<ticket>`` 開啟 WebSocket。一張票只能用一次、只能用在那個路徑、30 秒內
有效，權限和拿票的請求相同：host token、使用者帳號和 admin token。伺服器的日誌裡
看不到它。

**在瀏覽器裡輸入權杖。** 伺服器需要權杖時，網頁會立刻詢問，驗證之後存在瀏覽器裡。
這台伺服器和其他伺服器的權杖都在「伺服器」裡更改：從側邊欄底部開啟，手機上則從設定開啟。

``GET /api/auth/host`` 會告訴帶著 host token 的請求：伺服器的名稱和版本、誰已登入、
送來的 admin token 是否正確。它還會設定一個 cookie，供網頁裡的圖片和下載使用，因為
瀏覽器載入它們時不帶標頭。這個 cookie 由權杖推導而來，指令碼讀不到，只能讀取
（``GET`` 和 ``HEAD``），不能更改任何東西，權杖更換後就失效。

**Loopback 旁路。** 預設情況下，來自 ``127.0.0.1`` / ``::1`` 的請求
跳過 L2（``loopback_bypass = true``）。這讓桌面應用程式使用順暢：
你的應用程式不需要知道權杖就能與自己捆綁的主機通訊。「這台電腦
從不詢問」也包括在它的瀏覽器裡開著的每個頁面，其他網站的頁面也算；
「設定 → 安全檢查」會列出這一點。開關是 ``<config_dir>/config.toml`` 裡的
``loopback_bypass``（或 ``KT_AUTH_LOOPBACK_BYPASS=0``）。想讓這台電腦也要
權杖，就設為 ``false``；在反向代理後的生產部署中一定要這樣設：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 預檢。** ``OPTIONS`` 請求無條件通過 L2，使跨來源瀏覽器能夠在
傳送實際（已認證）請求之前完成預檢。

## 第 3 層：管理員權杖

第二個共用密鑰**僅**控制設定修改路由：新增 LLM 密鑰、註冊 MCP
伺服器、安裝套件、編輯模型 / 設定檔。讀取存取和對話使用不被控制。

```bash
kt admin set-admin-token
```

用戶端在相關路由上透過 ``X-Admin-Token: <token>`` 提供。來自 L3
的 401 回應攜帶 ``X-Auth-Required: admin``，前端據此區分"需要管理員
密碼"和"需要登入"。

這就是**家庭伺服器**模式：擁有主機權杖的人可以對話 / 讀取設定；
只有持有管理員權杖的營運者可以修改 LLM 設定檔或安裝套件。啟用使用者帳戶（第 4 層）後，
admin 角色的帳戶不需要管理員權杖。

## 第 4 層：使用者帳戶

帶隔離工作階段、UI 偏好和 API 權杖的按使用者帳戶。

```toml
[auth]
multi_user = "required"           # 每個 /api/* 都需要登入
registration = "invite_only"
```

使用 ``required`` 時，無論伺服器以哪種模式執行，每個 ``/api/*`` 請求和每個
``/ws/*`` 連線都需要登入。未登入時回傳 401 和 ``X-Auth-Required: user``。例外是
``/api/auth/capabilities``、``login``、``logout``、``register``，以及套件帶簽章的
UI 檔案。帶管理員權杖的請求存取大多數主機層級路由時不需要登入，但列出、對話或控制工作階段仍需登入。worker 用 lab 權杖加入，
不使用帳戶。使用 ``optional`` 時，匿名呼叫者也可以使用主機。

**影響整個主機的變更只限營運者。** 啟用帳戶時（``required`` 或 ``optional``），沒有
admin 角色的使用者會被拒絕：

- 受管理員權杖保護的設定（LLM 密鑰和設定檔、MCP 伺服器、套件）：需要 admin 角色
  或管理員權杖。
- 中斷、封鎖 worker 或向其部署，輪換配對權杖，變更或執行應用程式更新，以及啟用或停用
  skill：需要 admin 角色或管理員權杖。

三種註冊模式：

| 模式 | 自助註冊 | 新使用者來自 |
|---|---|---|
| ``open`` | 是 | ``POST /api/auth/register``（任何人） |
| ``invite_only`` | 是，需權杖 | 管理員在管理頁面建立一次性連結，或用 ``kt admin invitations create`` 產生權杖 |
| ``admin_only`` | 否 | 管理員執行 ``kt admin users add <username>`` |

所有使用者共用的設定（金鑰、模型、套件、MCP 伺服器、更新）只顯示給有權修改的人。

**身份驗證形態：**

- **Web（同源）**：``POST /api/auth/login`` 設定 ``HttpOnly`` +
  ``SameSite=Lax`` Cookie。瀏覽器在每個後續請求中傳送它。
- **打包應用程式 / CLI / 跨源 Web**：``POST /api/auth/tokens`` 產生
  長期 API 權杖（建立時僅顯示一次）。用戶端透過
  ``Authorization: Bearer <token>`` 提供。

**密碼不正確時。** 同一個使用者名稱連續五次密碼不正確都不用等。之後每再試一次，
要等的時間比上一次多 5 秒，最多一分鐘，頁面會倒數秒數。帳戶不會被鎖定：等完之後，
正確的密碼馬上可以登入，次數重新計算。等待期間的嘗試會收到 429 和 ``Retry-After``。
KT 只在記憶體裡記錄次數。已經登入的人不受影響。

**按使用者資料佈局：**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # 共用，管理員維護
├── llm_profiles.yaml      # 共用，管理員維護
├── mcp_servers.yaml       # 共用，管理員維護
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── projects.json
        ├── gems/
        ├── work/          # 使用者自己的資料夾
        └── sessions/
            └── <session-name>.kohakutr
```

LLM 密鑰、設定檔和 MCP 伺服器是**共用的**（管理員只需要管理一次）。其他帳戶能看到有哪些
MCP 伺服器，看不到它們的參數、環境變數和標頭。
工作階段和 UI 偏好是**按使用者**的。

**工作資料夾。** 每個帳戶都有自己的資料夾 ``users/<user_id>/work``，首次使用時建立。
在這台伺服器上新增工作階段時，如果沒有選擇其他資料夾，就從這裡開始；它也排在資料夾選擇器的
第一位。在工作階段的檔案清單中可以新增、上傳、下載、重新命名和刪除檔案。沒有啟用帳戶時，
新工作階段從伺服器的工作目錄開始。

**Studio 專案。** 每個帳戶在 Studio 中有自己開啟的專案，開啟專案不會改變別人看到的內容。
已安裝的套件裡的生物和模組是大家共用的：編輯頁會寫明這一點，也有按鈕可以複製它。受限帳戶按**做一份我自己的**，它就會複製到這個帳戶自己的專案裡。
其他帳戶共用伺服器的本機專案，所以他們看到的按鈕是**做一份來修改**，複製出來的大家都看得到。
兩個帳戶可以開啟同一個資料夾，也包括伺服器的本機專案。

**工作階段名稱。** 請求中的工作階段名稱指使用者自己的工作階段。營運者還可以依名稱開啟共用
工作階段資料夾中的工作階段，自己的優先。已儲存工作階段的清單會向營運者顯示所有這些工作階段。
lab 主機的使用者能看到並開啟自己啟動的共用工作階段，不能開啟其他帳戶啟動的工作階段。沒有
記錄帳戶的舊工作階段可以用完整名稱開啟。合併後的工作階段屬於啟動過其中任一部分的每位
使用者。在任何模式下，使用者的新工作階段都存放在自己的資料夾中。

**帳戶的 worker。** 在接受 worker 的主機上（設定 → **機器**，或 ``kt serve start --mode lab-host``），
每個 worker 屬於一個帳戶，只有該帳戶能看到它、它的生物和它的工作階段。由 worker 出示的
權杖決定：主權杖（``--lab-token``）屬於第一個啟用的管理員。管理員在設定 → **機器** 的
**名稱與啟動…** 裡為其他帳戶複製指令，或用
``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 為其他帳戶建立權杖，它存放在
``users/<user_id>/worker-token``。新權杖不會中斷已連線的 worker。
``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也接受 ``?account=<user_id>``，管理員可以檢視、
中斷和封鎖每個帳戶的 worker。

**請求中的路徑。** 啟用帳戶時，沒有 admin 角色或管理員權杖的使用者不能指定
``<config_dir>``、工作階段資料夾或帳戶資料庫中的路徑：在其中讀取、寫入、列出、監看、移動
或啟動生物都會被拒絕（403 ``host_path_refused``）。允許的是使用者自己的
``users/<user_id>/``、本機專案、預設工作資料夾，以及讀取已安裝的套件。主機檔案系統的
其餘部分對受信任的帳戶開放。

**信任帳戶和受限帳戶。** 帳戶可以做什麼由管理員在建立帳戶時或在邀請中決定，之後可以在
帳戶清單中變更：

| | 信任（預設） | 受限 |
|---|---|---|
| 資料夾 | 全部 | 自己的工作資料夾、自己的 Studio 專案，以及你指定的資料夾 |
| 指令、終端機、自己的程式碼 | 可以 | 不可以 |
| 伺服器日誌、環境變數 | 可以 | 不可以 |
| [電腦操作](computer-use.md#帳戶)、[共用的瀏覽器](browser.md#多使用者主機)和其中的登入 | 只有管理員 | 不可以 |

信任帳戶實際上能讀取主機上的所有內容，因為它的生物以伺服器的系統帳戶執行指令。
在有這個選項之前就存在的帳戶都是信任帳戶，透過開放註冊建立的帳戶也是。管理員什麼都能做。
**管理 → 安全性** 列出誰碰得到什麼。

資料夾每行一個，或用 ``--folder`` 指定。``laptop: /home/me/code`` 表示已連線機器
``laptop`` 上的資料夾。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限帳戶的生物沒有：

- ``bash`` 和 ``python`` 工具、以程式形式啟動的 MCP 伺服器，以及本身作為程式執行的模型；
- 來自生物自己資料夾的工具、外掛、觸發器和指令；
- 已安裝套件中的同類部分，除非其類別宣告 ``runs_code = False``；
- 自己資料夾中的設定裡的環境變數、``api_key_env`` 和 ``base_url``。它們使用伺服器上
  設定好的模型。

生物的其他部分照常運作，檔案工具只在開放的資料夾中使用。其他對未開放資料夾的請求回傳
403 ``folder_not_open``；終端機、日誌和環境變數回傳 403 ``limited_account``。

變更資料夾立即生效。帳戶變為受限時，正在執行的生物會停止，工作階段仍會保留。變為信任時，
所有資料夾立即開放，指令在此之後開啟的工作階段中可以使用。在帳戶清單中做的變更還會結束該帳戶
已開啟的連線，包括終端機；頁面會以新的權限重新連線。
用 ``kt admin`` 做的修改，執行中的伺服器幾秒內就會生效。

帳戶停用期間無法登入，它的生物也不會執行。儲存的內容都會保留；重新啟用後，原本在執行的工作階段會恢復。

## 在網頁上啟用帳戶

**設定** → **帳戶** → **這個 KT 有好幾個人用** 會詢問名稱和密碼，並建立第一個管理員。之後打開 KT 的
每個人都要登入（`multi_user = "required"`）。正在執行的東西會停一下，然後自己繼續；已連線的機器會重新加入；
不用重新啟動。接著由管理員在 **管理** → **使用者** 建立其他帳戶，或邀請別人，並在那裡選擇每個帳戶可以做什麼。
要加入另一個帳戶的機器，管理員可以在設定 → **機器** 取得帶有那個帳戶通行碼的指令。

同一處的 **停用帳號** 會取消登入：打開 KT 的人都能看到和更改所有東西。使用帳戶之前的東西會回到原處。
用帳戶建立的工作階段繼續保存在 `users/<user_id>/sessions`，再次啟用帳戶時就會出現。

如果以前有過帳戶，現在這裡的東西會歸最早的管理員。請用管理員的名稱和密碼登入，或取一個新名稱，再增加一位管理員。

可以更改伺服器的人才看得到這裡：沒有帳戶也沒有管理員權杖時是每個人，否則是管理員和持有管理員權杖的人。
如果 KT 啟動時設定了 `KT_AUTH_MULTI_USER`，就由它決定，網頁只會說明這一點。網頁上的更改立即生效；
`config.toml` 或 `KT_AUTH_*` 環境變數的更改在伺服器下次啟動時生效。

## 引導配方

用命令列新搭建家庭伺服器：

```bash
# 1. 產生身份驗證密鑰。
kt admin set-host-token
kt admin set-admin-token

# 2. 編輯 <config_dir>/config.toml 設定 multi_user + registration：
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. 建立第一個管理員（會詢問密碼；網頁上也可以做）。
kt admin users add operator --role admin

# 4. 為家庭成員產生邀請。
kt admin invitations create --role user --expires-in-hours 168

# 5. 啟動伺服器。
kt serve start --host 0.0.0.0
```

把連結 ``<KT 的位址>/#invite=<權杖>`` 傳給每位家庭成員，打開後就能取名字、設密碼。
在管理頁面建立的邀請會直接顯示成這條連結。

坐在伺服器那台電腦前的人，或持有主機權杖或管理員權杖的人，可以在網頁上建立第一個管理員。
如果你自己的代理沒有表明自己是代理（沒有 `X-Forwarded-For` 之類的標頭），每個訪客看起來都像坐在
那台電腦前：請在把代理開放給別人之前先建立第一個管理員，或設定主機權杖並加上
`loopback_bypass = false`。

`kt admin` 也能列出、停用和刪除帳戶，指定管理員，撤銷邀請，見 [`kt admin`](../reference/cli.md#kt-admin)。
它使用 `~/.kohakuterrarium`。如果伺服器啟動時另外指定了資料夾（`--home-dir` 或 `KT_CONFIG_DIR`），
請指定同一個資料夾：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

還沒有管理員的伺服器會在它的終端機顯示完整的指令。

## 把現有單一使用者主機遷移到多使用者

要求帳號時，第一個管理員擁有原本就在的東西：工作階段、Gems、Symbiont 與機器。檔案留在原處；再把帳號關掉時，所有人又都能使用它們。

要把工作階段、專案和網頁的偏好設定交給另一個帳號，就搬過去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # 只說會搬什麼
kt admin migrate --from-shared-state --to-user NAME
```

請先停止 KT：開著的工作階段不會被搬走，指令會說是哪些。原本在執行的工作階段、Gems 與 Symbiont，
會在 KT 再次啟動時於新位置恢復。

## 加密原語

| 用途 | 原語 |
|---|---|
| 密碼雜湊 | bcrypt（成本因子可設定；預設 12） |
| API 權杖雜湊 | SHA3-512（單向、快速查詢） |
| 工作階段 ID 產生 | ``secrets.token_urlsafe(32)``（256 位元） |
| 權杖 / 管理員比較 | ``secrets.compare_digest``（常數時間） |

API 權杖和邀請由 CSPRNG 產生並以雜湊形式儲存，DB 洩漏無法被重放。

## 威脅模型

**設定 → 安全檢查** 列出主機現在開放的事，例如別人不用登入就連得到的伺服器、開放的註冊，每一項都有一個按鈕。`kt doctor` 會印出同一份清單；伺服器要求帳號時，只印出這台機器本身開放的事。

| 威脅 | 防禦層 |
|---|---|
| 區網鄰居掃描連接埠並呼叫 API | L2 |
| 室友使用共用主機改你的 LLM 設定檔 | L3 或 L4 |
| 兩位家庭成員的對話歷史互相污染 | L4 |
| URL 中的權杖透過 referer / 代理日誌洩漏 | WS 子協定認證 |

身份驗證**不**防禦：

- 擁有 ``<config_dir>/`` shell 存取權限的使用者：他們能讀取
  ``auth.db``（bcrypt 雜湊；離線破解是標準成本）以及每位使用者的
  工作階段檔案。身份驗證是 API 邊界，不是作業系統邊界。
- 其生物擁有未沙箱化的 shell 或檔案工具的受信任使用者，或開啟生物終端機的使用者：
  它們以伺服器的系統帳戶執行，能讀取同樣的檔案，包括其他使用者的資料夾。
- 旁路通道攻擊（時序、流量分析）不在範圍內。

## TLS

框架**不**自己終止 TLS。營運者在前面放置反向代理
（Caddy / nginx / Traefik）來處理 HTTPS。請參閱
[反向代理部署](deployment-reverse-proxy.md)。

## 參見

- [Docker 部署](deployment-docker.md)：透過 ``secrets:`` 掛載
  傳遞 ``[auth]`` 設定
- [systemd 部署](deployment-systemd.md)：透過 ``LoadCredential=``
  指令傳遞 ``[auth]`` 設定
- [反向代理部署](deployment-reverse-proxy.md)：TLS 終止 +
  CORS 白名單用於託管的靜態前端

---
title: 應用程式更新
summary: 桌面應用程式和一行安裝怎麼更新 KohakuTerrarium：做好的發佈版、並排的版本、退回前一版、頻道和 mirror。
tags:
  - guides
  - update
  - desktop
---

# 應用程式更新

桌面應用程式和[一行安裝](terminal-commands.md)裝的 KT（用 winget 裝的也一樣）會自己更新 KohakuTerrarium：啟動器下載適合你系統的現成發佈版，檢查後放在目前版本旁邊，下次啟動時切過去。用 `pip`、`pipx` 或 `git` 裝的用那個工具更新；用 apt、dnf 或 Homebrew 裝的 `kt`，以及用 apt 或 dnf 裝的桌面應用程式，由[那個套件管理工具](package-managers.md)更新。winget 上的要等微軟審核通過才有。

更新時不會在你的電腦上跑 `pip`、`venv` 或 `git`。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列 |
|---|---|---|
| 看版本、檢查、更新 | 設定 → **版本與更新** → **檢查更新**、**更新到 …** | `kt self-update --check-only`、`kt self-update` |
| 退回前一版 | 設定 → **版本與更新** → **回復到 …** | `kt self-update --rollback` |
| 選啟動時怎麼做 | 設定 → **版本與更新** → **自動更新** | |
| 選頻道 | 設定 → **版本與更新** → **要哪種版本** | `kt self-update --channel <name>` |
| 停在某個版本、用 mirror | 設定 → **版本與更新** → **進階** | `--pin <version>`、`--feed-url <url>` |
| 更新視窗本身 | 設定 → **桌面應用程式** → [應用程式更新](desktop-app.md#更新) | |

## 怎麼運作

啟動器是一個只用 Python 標準函式庫的小程式。它知道目前用哪一版，負責下載、解壓發佈版，並啟動目前的版本：

```
~/.kohakuterrarium/
├── app-settings.json
└── runtime/
    ├── active                      ← 目前用哪一版
    ├── versions/
    │   ├── 3.0.0/                  ← 一份解壓好的發佈版
    │   │   ├── site-packages/
    │   │   ├── scripts/kt
    │   │   └── manifest.json
    │   └── 3.0.1/
    ├── terminal/                   ← 終端機裡的 `kt` 用：Python 和啟動器，
    │   └── 1f937e488cbe/              每個版本各放一個資料夾
    ├── package/                    ← 用 Homebrew 裝的 `kt`：每個版本各帶自己的 Python
    └── manifest-cache/             ← 各頻道最近一次的清單
```

每一版有自己的資料夾。切換版本就是改寫那個小小的 `active` 檔。執行中的 process 不受影響，新版本下次啟動才生效。

## 第一次啟動

桌面應用程式自帶一份發佈版。第一次啟動把它解壓到 `versions/` 設為目前版本，不需要網路。用較新的應用程式蓋掉舊的安裝時，自帶的發佈版比用中的新，也會改用它。

沒自帶發佈版時（例如一行安裝），第一次啟動下載那個頻道最新的發佈版。沒網路就停下，說第一次啟動需要網路。

### 新版 Python

每一版是照某個版本的 Python 做的，這個 Python 由桌面應用程式或一行安裝帶來。KohakuTerrarium 只跑適合自己那版 Python 的版本。最新版需要更新的 Python 時，更新會告訴你：直接在原本的安裝上重新裝 KohakuTerrarium。對話、設定和套件都留著，套件需要的函式庫下次啟動時重裝。這段期間開著的 `kt` 或伺服器，會繼續用它啟動時的那個 Python。用系統套件管理工具（apt、dnf、brew）裝的話，Python 隨更新一起來。

## 更新

| 從哪裡 | 怎麼用 |
|---|---|
| **設定 → 版本與更新** | **檢查更新**，再按**更新到 …** |
| `kt self-update` | 馬上更新 |
| `kt self-update --check-only` | 解析並印出最新版；有更新回傳 0，已是最新回傳 1 |
| `kt self-update --dry-run` | 解析並印出要裝什麼 |
| `kt self-update --rollback` | 指標退回上一個裝過的版本 |

更新不會改正在跑的 process。更新成功後，離開再重新啟動應用程式，下次啟動才讀新指標。

## 發佈頻道

| 頻道 | 內容 | 什麼時候選 |
|---|---|---|
| `stable` | 測過的發佈 | 預設、建議 |
| `beta` | 候選版（例如 `3.1.0rc1`），以及每個正式版 | 幫忙試用下一個版本 |
| `nightly` | 每天自動建置 | 追最新 / 貢獻者 |

到「設定」→ **版本與更新** → **要哪種版本**選，或 `kt self-update --channel <name>`；選擇會記住。

### 試用候選版

候選版是正式發布前先給大家試用的版本。在設定裡選 `beta`，或直接裝在現有的版本上：

```bash
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh -s -- --channel beta
```

```powershell
$env:KT_CHANNEL = "beta"; irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

裝了候選版的人（用桌面程式的安裝檔裝的也一樣），會收到下一個候選版，再來是正式版；換到正式版之後，就只收到正式版。
想要連以後的候選版也收到，就在設定裡選 `beta`。`kt self-update --rollback` 可以退回前一個版本。

## 固定版本

停在某個版本，忽略頻道更新直到取消。適合：

- 新版本弄壞你依賴的行為，你要時間回報、等修好。
- 有人管理的部署要讓多台電腦用同一個已知版本。

`kt self-update --pin 3.0.0` 設定；`--pin=` 清除。「設定」→ **版本與更新** → **進階** → **固定版本** 列出那個頻道有哪些版本。

## 自訂 feed（mirror / 離線伺服器）

公司、內網使用者可以把發佈 tarball 放在自己的 HTTPS 伺服器。啟動器需要：

- `<channel>.json` 清單放在 `<your-base-url>/<channel>.json`。
- 清單裡的 tarball URL 指到你放檔案的地方（你的 mirror、內網、物件儲存…）。

到「設定」→ **版本與更新** → **進階** → **發佈來源**選**自訂鏡像**貼上 base URL，或執行：

```
kt self-update --feed-url https://internal.mirror/kt --channel stable
```

啟動器照原樣抓 `<base>/<channel>.json`，再下載並驗證 `(platform, py_abi)` 相符的檔案。自訂 feed 的頻道和固定版本行為跟預設的 GitHub Releases feed 完全一樣。

### 頻道清單結構

```json
{
  "schema": 1,
  "channel": "stable",
  "generated_at": "2027-01-19T00:00:00Z",
  "releases": [
    {
      "version": "3.0.1",
      "build_id": "20270119-153000-abc1234",
      "release_notes_url": "https://your.mirror/notes/3.0.1.md",
      "artifacts": [
        {
          "platform": "linux-x64",
          "py_abi": "cp313",
          "url": "https://your.mirror/dl/kohakuterrarium-3.0.1-linux-x64-py3.13.tar.zst",
          "sha256": "9f86d0...",
          "size_bytes": 178234567
        }
      ]
    }
  ]
}
```

平台標籤：`linux-x64`、`linux-arm64`、`macos-x64`、`macos-arm64`、`win-x64`。ABI 標籤：`cp311`、`cp312`、`cp313`、`cp314`、`cp315`。

## 更新模式

| 模式 | 啟動時做什麼 |
|---|---|
| `manual` | 不檢查；你自己在網頁上更新 |
| `notify-on-launch` | 一天最多檢查一次；有新版就跳橫幅 |
| `auto-on-launch` | 一天最多檢查一次，有新版就在 KohakuTerrarium 啟動前裝好 |

在「設定」→ **版本與更新** → **自動更新**裡設定。`manual` 在那裡叫**不自動檢查**；選了它，每天一次的[套件新版檢查](packages.md#有新版的時候)也會停。

「一天」有多長，由[設定檔](#設定檔)裡的 `update.check-cache-hours` 決定。網頁、ktui 和應用程式啟動時共用同一份結果，過期前不會再查。按**檢查更新**、執行 `kt self-update`、打開**版本與更新**會馬上查；選了 `manual` 時，打開那一頁不會查。

桌面版的視窗是[另外一部分](desktop-app.md#更新)，也照這個選擇更新。

## 回復舊版

舊版本並排留在磁碟上。回復就是把指標改回最近用過的另一版，不用重新下載。在 KT 重新啟動之前，版本那張卡片會寫著接下來是哪一版，旁邊有重新啟動的按鈕，也可以按一下留在現在這一版。

退回的版本會一直留著。按**更新**或跑 `kt self-update`，會裝回你離開的那一版；更新的版本照常會來。固定版本時，桌面版不會裝別的版本。

如果桌面版本身還是 3.0.0 以前的，而且**自動更新**選的是**啟動時自動安裝**，重新啟動之前先改成**啟動時提醒我**（版本那張卡片上就有按鈕），舊版就會留著；維持**啟動時自動安裝**的話，那個桌面版下次啟動會再裝回 3.0。

隨 KT 附上的 `kt-biome` 也會一起退回：舊版 KT 讀不懂現在這份時，KT 會換回先前的那一份；沒有先前的就先拿掉，等你回到新版再放回來。你改過的不會動。見[套件](packages.md#官方套件kt-biome)。

從 3.x 退回 2.x 時，KT 照 2.x 當時留下的樣子打開對話：3.0 用較新的格式替每段對話另存一份。3.x 裡講過和做過的，回到 3.x 就又出現；在 2.x 裡對舊對話新增的內容，到時變成獨立的對話。在 3.x 開的對話 2.x 列得出來但打不開；檔案不會被改。設定、金鑰和帳號都保留。2.x 不認得「只能用某些資料夾」的帳號，那些帳號在 2.x 能用所有資料夾並執行指令。有這種帳號時，頁面和 `kt self-update --rollback` 會說有幾個。

```
kt self-update --rollback
```

或到「設定」→ **版本與更新**按**回復到 …**。更新後的版本成功啟動一次之後，KT 保留目前版本，以及最近啟動過的 `update.keep-versions` 個其他版本（預設 1），更舊的刪掉；不管更新是隨應用程式來、從頁面下載，還是 `kt self-update`。執行中的、固定的、還有程式在用的版本不刪。同一處的**保留幾個舊版本**可以改這個數字；「設定」→ **檔案** → **KT 的舊版本**顯示它們占多少空間，也可以刪。

## 設定檔

`~/.kohakuterrarium/app-settings.json`：

```json
{
  "feed": {
    "kind": "github_releases",
    "repo": "Kohaku-Lab/KohakuTerrarium",
    "url": null
  },
  "channel": "stable",
  "pinned_version": null,
  "update": {
    "mode": "notify-on-launch",
    "check-cache-hours": 24,
    "keep-versions": 1
  },
  "runtime": {
    "active-version": "3.0.1",
    "active-build-id": "20270119-153000-abc1234",
    "last-check-at": "2027-01-19T12:34:56Z",
    "last-check-error": null
  }
}
```

手動改沒問題；不合法的欄位退回預設值並印一行警告，不會卡住啟動器。

桌面應用程式的「設定」→ **桌面應用程式** → **修復執行環境**會清空 `runtime/versions/` 並重裝。

## 啟動器**不**依賴的東西

- `pip`：沒打包、也不呼叫
- `venv` / `ensurepip`：不使用
- `git`：不呼叫
- PyPI：只查詢設定的 feed（github_releases 或 custom）
- 任何第三方 HTTP client：只用 `urllib`

可選的第三方相依套件是 `zstandard`（`.tar.zst` 用），以及系統憑證和 SOCKS proxy 用的 `truststore`、`PySocks`（見[公司與學校網路](company-networks.md)）。`.tar.gz` 是備援；你的 mirror 提供 `.tar.gz` 的話，沒有 `zstandard` 一樣能用。

## 給開發者

從 git 工作樹跑框架（在自己的 Python 裡 `pip install -e .`）的話，啟動器跟你無關。`kt self-update` 發現你不是啟動器安裝，什麼都不改，只列出怎麼更新：`pip`、`pipx`，或在工作樹 `git pull`。

## 出錯時怎麼復原

| 出了什麼事 | 結果 |
|---|---|
| 下載的檔案 sha256 對不上 | 刪掉檔案，目前版本不動 |
| 新版本冒煙測試沒過 | 刪掉新版本，目前版本不動 |
| 磁碟滿了或資料夾不能寫 | 刪掉解壓到一半的東西；已安裝版本照常啟動 |
| 指標檔讀不出來 | 重新解壓隨附的發佈版，沒隨附就下載最新版 |
| 目前版本的資料夾不見 | 啟動這裡能跑的最高版本；沒有就裝隨附的或最新的 |
| 抓不到清單 | 用上次抓到的；沒有的話更新以錯誤結束 |

什麼都啟動不了時，啟動器用你系統的語言（英、中、日、韓、德）一句話說明原因：沒有能跑的版本、下載不了、磁碟滿了、資料夾不能寫，或另一個啟動正在進行。這句話出現在終端機或桌面應用程式的載入畫面；兩個都沒有時跳訊息視窗。技術細節在 `logs/launcher.log`。

## 延伸閱讀

- [設定參考](../reference/configuration.md)：所有設定欄位
- [命令列參考](../reference/cli.md)：全部 `kt self-update` 選項

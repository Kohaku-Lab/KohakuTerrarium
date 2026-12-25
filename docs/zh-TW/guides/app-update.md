---
title: 應用更新
summary: 桌面應用程式與一行安裝怎麼更新 KohakuTerrarium：做好的發布版、並列的版本、回到前一版、通道與鏡像。
tags:
  - guides
  - update
  - desktop
---

# 應用更新

桌面應用程式與[一行安裝](terminal-commands.md)會自己更新 KohakuTerrarium：啟動器下載適合你系統的現成發布版，檢查後放在現有版本旁邊，下次啟動時切換過去。用 `pip`、`pipx` 或 `git` 安裝的，請用該工具更新；用 apt、dnf、winget 或 Homebrew 安裝的 `kt`，以及用 apt 或 dnf 安裝的桌面應用程式，由[該套件管理工具](package-managers.md)更新。

更新時不會在你的電腦上執行 `pip`、`venv` 或 `git`。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | 命令列 |
|---|---|---|
| 看版本、檢查、更新 | 設定 → **版本與更新** → **檢查更新**、**更新到 …** | `kt self-update --check-only`、`kt self-update` |
| 回到前一個版本 | 設定 → **版本與更新** → **回復到 …** | `kt self-update --rollback` |
| 選擇啟動時怎麼做 | 設定 → **版本與更新** → **自動更新** | |
| 選擇通道 | 設定 → **版本與更新** → **要哪種版本** | `kt self-update --channel <name>` |
| 停在某個版本、使用鏡像 | 設定 → **版本與更新** → **進階** | `--pin <version>`、`--feed-url <url>` |
| 更新視窗本身 | 設定 → **桌面應用程式** → [應用程式更新](desktop-app.md#更新) | |

## 運作方式

啟動器是一個只用 Python 標準函式庫的小程式。它知道目前用哪個版本，負責下載與解壓發布版，並啟動目前的版本：

```
~/.kohakuterrarium/
├── app-settings.json
└── runtime/
    ├── active                      ← 目前用哪個版本
    ├── versions/
    │   ├── 3.0.0/                  ← 一份解壓好的發布版
    │   │   ├── site-packages/
    │   │   ├── scripts/kt
    │   │   └── manifest.json
    │   └── 3.0.1/
    └── manifest-cache/             ← 各通道最近一次的清單
```

每個版本都有自己的目錄。切換版本就是一次改寫小小的 `active` 檔案。執行中的程序不受影響，新版本在下次啟動時生效。

## 首次啟動

桌面應用程式自帶一份發布版。第一次啟動時會把它解壓到 `versions/` 並設為目前版本，不需要網路。用較新的應用程式蓋過舊的安裝時，如果自帶的發布版比使用中的新，也會改用它。

沒有自帶發布版時（例如一行安裝），第一次啟動會下載該通道最新的發布版。沒有網路時會停下，並說明首次啟動需要網路。

### 新版 Python

每個版本是為某一版 Python 建置的，這個 Python 由桌面應用程式或一行安裝帶來。KohakuTerrarium
只執行適合自己那版 Python 的版本。最新版本需要更新的 Python 時，更新會告訴你：直接在原來的安裝上
重新安裝 KohakuTerrarium。工作階段、設定和套件都會保留，套件需要的函式庫會在下次啟動時重新安裝。用系統
套件管理器（apt、dnf、brew、winget）安裝時，Python 隨更新一起到來。

## 更新

| 入口 | 怎麼用 |
|---|---|
| **設定 → 版本與更新** | **檢查更新**，再按 **更新到 …** |
| `kt self-update` | 立刻更新 |
| `kt self-update --check-only` | 解析並印出最新版；有更新回傳 0，已是最新回傳 1 |
| `kt self-update --dry-run` | 解析並印出將要安裝的內容 |
| `kt self-update --rollback` | 指針回退到上一個已安裝版本 |

更新不會修改目前執行的程序。更新成功後，離開並重新啟動應用程式，新指針
會在下次啟動時讀取。

## 發布通道

| 通道 | 內容 | 何時選 |
|---|---|---|
| `stable` | 經過測試的發布 | 預設、推薦 |
| `beta` | 預發布候選 | 幫我們驗證下個大版本 |
| `nightly` | 每日自動建置 | 追前緣 / 貢獻者 |

在 **設定 → 版本與更新 → 要哪種版本** 選擇，或用 `kt self-update --channel <name>`；選擇會保留。

## 版本固定

固定到某個版本，忽略通道更新直到取消固定。適用於：

- 新版本破壞了你依賴的行為，你想留時間回報 + 等修復。
- 受管部署在多節點上統一一個已知版本。

`kt self-update --pin 3.0.0` 設定；`--pin ""` 清除。**設定 → 版本與更新 → 進階 → 固定版本** 列出該通道的版本。

## 自訂 feed（鏡像 / 離線伺服器）

公司 / 內網使用者可以把發布 tarball 託管到自己的 HTTPS 伺服器。
啟動器需要：

- `<channel>.json` 清單放在 `<your-base-url>/<channel>.json`。
- 清單裡的 tarball URL 指向你放工件的位置（你的鏡像、內網、物件儲存…）。

在 **設定 → 版本與更新 → 進階 → 發佈來源** 選 **自訂鏡像** 並貼上 base URL，或執行：

```
kt self-update --feed-url https://internal.mirror/kt --channel stable
```

啟動器會原樣抓取 `<base>/<channel>.json`，再下載並驗證
`(platform, py_abi)` 相符的工件。自訂 feed 支援與預設 GitHub Releases
feed 完全相同的通道 + 固定語意。

### 通道清單結構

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

平台標籤：`linux-x64`、`linux-arm64`、`macos-x64`、`macos-arm64`、
`win-x64`。ABI 標籤：`cp311`、`cp312`、`cp313`、`cp314`。

## 更新模式

| 模式 | 啟動時行為 |
|---|---|
| `manual` | 不檢查；你從 UI 顯式更新 |
| `notify-on-launch` | 每天檢查；有新版本就跳橫幅 |
| `auto-on-launch` | 在 KohakuTerrarium 啟動前先檢查並安裝 |

在 **設定 → 版本與更新 → 自動更新** 設定。

## 回滾

並列安裝在磁碟上保留舊版本。回滾就是把指針改寫回最近的非活動版本。
不需要重新下載。

退回之後不會又變回來。應用程式不會自己再裝回你離開的那個版本，不論是用隨附的版本，還是用 `auto-on-launch`；更新的版本照常會來，而你按 **更新** 或執行 `kt self-update` 時，也會裝回那個版本。固定了版本時，應用程式不會裝別的版本。

從 3.x 退回 2.x 時，KT 會照 2.x 當時留下的樣子打開對話：3.0 用較新的格式為每個對話另存一份。在 3.x 裡說過和做過的，回到 3.x 就會再出現；在 2.x 裡給舊對話加上的內容，到時會成為單獨的對話。在 3.x 裡開始的對話，2.x 會列出來，但打不開；檔案不會被改動。設定、金鑰和帳號都會保留。2.x 不認識「只能使用某些資料夾」的帳號，這些帳號在 2.x 裡可以使用所有資料夾並執行指令。有這樣的帳號時，頁面和 `kt self-update --rollback` 會說有幾個。

```
kt self-update --rollback
```

或在 **設定 → 版本與更新** 按 **回復到 …**。更新後的版本成功啟動一次之後，KT 會保留目前的版本，以及最近啟動過的 `update.keep-versions` 個其他版本（預設 1），更舊的會刪除；不論更新是隨應用程式而來、從頁面下載，還是用 `kt self-update`。正在執行的、固定的，以及還有程式在使用的版本不會刪除。同一處的 **保留幾個舊版本** 可以改這個數字；**設定 → 檔案 → KT 的舊版本** 會顯示它們佔用的空間，並可以刪除。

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

手動編輯沒問題；無效欄位會退回預設值並印一行警告，而不會卡住啟動器。

桌面應用程式的 **設定 → 桌面應用程式 → 修復執行環境** 會清空 `runtime/versions/` 並重新安裝。

## 啟動器**不**依賴的

- `pip`：沒打包、也不呼叫
- `venv` / `ensurepip`：不使用
- `git`：不呼叫
- PyPI：只查詢設定的 feed（github_releases 或 custom）
- 任何第三方 HTTP 客戶端：只用 `urllib`

可選的第三方依賴是 `zstandard`（用於 `.tar.zst`），以及用於系統憑證與 SOCKS 代理的 `truststore`、`PySocks`（見[公司與學校網路](company-networks.md)）。`.tar.gz` 是
fallback 路徑；如果你的鏡像供應 `.tar.gz` 工件，沒有 `zstandard` 一切
照常運作。

## 開發者提示

如果你從 git 工作樹執行框架（在你自己的 Python 裡 `pip install -e .`），
啟動器與你無關。`kt self-update` 會發現你不在啟動器安裝裡，什麼都不改，
只列出更新的方法：`pip`、`pipx`，或在工作樹裡 `git pull`。

## 失敗復原

| 失敗 | 表現 |
|---|---|
| 下載的檔案與 sha256 不相符 | 刪掉該檔案，活動版本不動 |
| 新版本冒煙測試失敗 | 刪掉新版本，活動版本不動 |
| 磁碟已滿，或資料夾無法寫入 | 刪掉解壓到一半的內容；已安裝的版本照常啟動 |
| 指針檔無法讀取 | 重新解壓附帶的發布，沒有附帶時下載最新版 |
| 活動版本的資料夾不見了 | 啟動這裡能執行的最高版本；沒有時安裝附帶的或最新的發布 |
| 無法取得清單 | 用上次取得的清單；沒有時更新以錯誤結束 |

什麼都無法啟動時，啟動器會用你系統的語言（英文、中文、日文、韓文、德文）以一句話說明原因：
沒有能執行的版本、無法下載、磁碟已滿、資料夾無法寫入，或另一個啟動正在進行。這句話會出現在
終端機或桌面應用程式的載入頁；兩者都沒有時會跳出訊息視窗。技術細節在 `logs/launcher.log`。

## 參見

- [設定參考](../reference/configuration.md)：所有設定欄位
- [命令列參考](../reference/cli.md)：全部 `kt self-update` 選項

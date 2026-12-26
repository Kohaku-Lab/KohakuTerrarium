---
title: 公司與學校網路
summary: 在 proxy 後面、網路有自己的憑證、沒有直接的網際網路，或家目錄在網路共用資料夾上時怎麼用 KT。
tags:
  - guides
  - install
  - network
---

# 公司與學校網路

KT 用系統的 proxy 和憑證，大部分這類網路不用任何設定。這一頁講其他情況。

`kt doctor` 會告訴你 KT 找到什麼：「通往網際網路」那一行寫用哪個 proxy，檢查結果下面列出連不到網際網路上哪些地方、為什麼。

## proxy

KT 照這個順序找 proxy：

1. 環境變數 `HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY`。`NO_PROXY` 寫不走 proxy 的對象，逗號分隔：主機、網域（含它底下全部），或 `10.0.0.0/8` 這種網段。
2. 系統設定：Windows（含公司的設定指令碼）、macOS，或用 GNOME 設定的 Linux 桌面。

KT 下載和詢問的一切都走這條路，它啟動的 `git`、`pip`、`uv`、MCP 伺服器和外部 agent 也是。連自己這台電腦永遠不走 proxy。

`socks5://` 位址也行，這時由 proxy 解析主機名稱。

**要帳號密碼的 proxy**：寫在網址裡，特殊字元用 `%` 編碼（`@` 是 `%40`）：

```sh
export HTTPS_PROXY=http://name:password@proxy.example:3128
```

```powershell
$env:HTTPS_PROXY = "http://name:password@proxy.example:3128"
```

這樣設的變數只在這個終端機有效。要讓新開的終端機也有，把那行寫進 shell 啟動時讀的檔案（`~/.profile`、`~/.zshrc`），Windows 則寫進帳號的環境變數。一行安裝會告訴你哪些還沒存起來。

一行安裝也用同一個變數。在 Windows 上，它還會用你的 Windows 帳號登入系統設定的 proxy。

**要 Windows 帳號的 proxy**（NTLM、Kerberos）：在電腦上跑一個替你登入的小程式，例如 Px 或 Cntlm，再把 `HTTPS_PROXY` 指向它。

## 憑證

有些網路會打開加密連線，再用自己的憑證重新加密。KT 除了公開憑證，也接受系統接受的憑證，所以 IT 給的憑證檔要放進系統憑證庫：

| 系統 | 做法 |
|---|---|
| Windows | 打開檔案，選「安裝憑證」，放進「受信任的根憑證授權單位」。只為自己的帳號安裝不需要管理員 |
| macOS | 加進「鑰匙圈存取」，並設為「永遠信任」 |
| Debian、Ubuntu | 把 `.crt` 複製到 `/usr/local/share/ca-certificates/`，再執行 `sudo update-ca-certificates` |
| Fedora | 複製到 `/etc/pki/ca-trust/source/anchors/`，再執行 `sudo update-ca-trust` |

沒權限這樣做時，`SSL_CERT_FILE` 可以指一個檔案，裡面放要接受的所有憑證。KT 只接受這些，它啟動的程式也一樣。檔案要是 PEM 格式（`-----BEGIN CERTIFICATE-----` 開頭的文字）。所以除非網路打開每一條連線，檔案裡也要放公開憑證。

## 網路擋掉的位址

很多網路把不允許的網站改成顯示自己的頁面。KT 這時會說「這個網路不讓 KT 連到 …」。管網路的人可以放行這些位址：

| 位址 | 誰需要 |
|---|---|
| `github.com`、`*.githubusercontent.com` | 安裝、更新、套件庫，以及套件本身 |
| `pypi.org`、`files.pythonhosted.org` | KT 套件所需要的 Python 套件 |
| 供應商的位址，例如 `api.openai.com` | 模型 |
| `auth.openai.com`、`chatgpt.com` | 用 ChatGPT 登入，以及它的模型 |

## mirror，以及沒有直接網際網路

只能連內部位址時，KT 可以全部從那裡拿：

| 內容 | 設定 |
|---|---|
| 一行安裝 | `KT_INSTALL_BASE`：放發佈檔案的資料夾網址 |
| 更新 | 安裝時的 `KT_FEED_URL`，或「設定 > 版本與更新」裡的自訂位址，見[應用程式更新](app-update.md) |
| Python 套件，也包括[瀏覽器](browser.md)用的 | `PIP_INDEX_URL` 或 pip 設定裡的 `index-url`；使用 uv 時是 `UV_DEFAULT_INDEX` |
| KT 的套件 | `KT_MARKETPLACE_SOURCES`，見[套件](packages.md)；git 的 `insteadOf` 把 GitHub 的位址轉到你們自己的伺服器 |
| 瀏覽器用的 Chromium | `PLAYWRIGHT_DOWNLOAD_HOST` |
| [貼圖](stickers.md) | `KT_STICKERS_URL` |
| [在這台電腦上聽寫](voice.md)的模型 | 模型用 `HF_ENDPOINT`；執行模型的程式跟 Python 套件從同一個地方下載 |
| 用 npm 安裝的程式 | npm 自己的 `registry` 設定 |
| 內部網路裡的模型 | 有自己網址的供應商，見[模型與金鑰](models-and-keys.md)。有設 proxy 時，`NO_PROXY` 要寫它的主機 |

`kt doctor` 問的是你設的 mirror，不是被它取代的位址。

git 的 `insteadOf` 例如：

```sh
git config --global url."https://git.example/mirror/".insteadOf https://github.com/
```

## 家目錄在網路共用資料夾上

KT 的資料夾可以放在 NFS 或 SMB 共用資料夾上。在那裡它寫資料庫時不用 WAL（預寫 log），對話的索引和搜尋資料放在本機，因為可以重新產生。

Linux 上的 SMB 共用資料夾要用 `nobrl` 選項掛載。沒加的話共用資料夾鎖不住檔案，KT 的資料庫不能用，錯誤訊息會說。沒法改掛載方式時，把資料夾放在本機：

```sh
export KT_CONFIG_DIR=/var/tmp/$USER/kohakuterrarium
```

同一段對話一次只在一台電腦上使用。

## 沒有管理員權限

一行安裝、虛擬環境裡的 `pip`，以及[桌面應用程式](desktop-app.md)的 `.exe`，都只裝進你自己的資料夾。

## 不走 proxy 的部分

- 自動偵測 proxy（WPAD），以及 macOS、Linux 上的設定指令碼：請在那裡設 `HTTPS_PROXY`。
- `ssh` 的 git 位址：請用 `https` 位址。
- [從外面使用](use-from-outside.md)的 Cloudflare tunnel 需要直接連到 7844 連接埠。
- [歷史搜尋](history-search.md)從 Hugging Face 抓模型只認環境變數，或 Windows、macOS 設定裡直接寫出來的 proxy。

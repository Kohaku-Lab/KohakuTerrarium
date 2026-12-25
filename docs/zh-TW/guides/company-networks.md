---
title: 公司與學校網路
summary: 在代理伺服器後面、網路有自己的憑證、沒有直接的網際網路，或家目錄在網路共用資料夾上時使用 KT。
tags:
  - guides
  - install
  - network
---

# 公司與學校網路

KT 會使用系統的代理與憑證，多數這類網路不需要任何設定。這一頁給其餘的情況。

`kt doctor` 會說明 KT 找到了什麼：「通往網際網路」那一行寫出使用中的代理，檢查結果下面列出網際網路上哪些地方連不到，以及原因。

## 代理

KT 依這個順序尋找代理：

1. 環境變數 `HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY`。`NO_PROXY` 寫出不經過代理的對象，用逗號分隔：主機、網域（包括它底下的全部），或 `10.0.0.0/8` 這樣的網段。
2. 系統的設定：Windows（也包括公司的設定指令碼）、macOS，或使用 GNOME 設定的 Linux 桌面。

KT 下載和詢問的一切都走這條路，它啟動的 `git`、`pip`、`uv`、MCP 伺服器與外面的 agent 也一樣。連到這台電腦自己時從不經過代理。

`socks5://` 位址也可以用，這時由代理查詢主機名稱。

**需要名稱和密碼的代理**：寫進位址裡，特殊字元用 `%` 編碼（`@` 是 `%40`）：

```sh
export HTTPS_PROXY=http://name:password@proxy.example:3128
```

```powershell
$env:HTTPS_PROXY = "http://name:password@proxy.example:3128"
```

這樣設定的變數只在這個終端機裡有效。要讓新的終端機也有，把這一行寫進 shell 啟動時讀的檔案（`~/.profile`、`~/.zshrc`），在 Windows 上則寫進你帳號的環境變數。一行安裝會說出哪些還沒有保存。

一行安裝也用同一個變數。在 Windows 上，它還會用你的 Windows 帳號登入系統設定的代理。

**需要 Windows 帳號的代理**（NTLM、Kerberos）：在電腦上執行一個替你登入的小程式，例如 Px 或 Cntlm，再把 `HTTPS_PROXY` 指向它。

## 憑證

有些網路會打開加密連線，再用自己的憑證重新加密。除了公開的憑證，KT 也接受系統所接受的憑證，所以 IT 部門給的憑證檔應該放進系統的憑證庫：

| 系統 | 做法 |
|---|---|
| Windows | 打開檔案，選「安裝憑證」，放進「受信任的根憑證授權單位」。只為自己的帳號安裝不需要管理員 |
| macOS | 加進「鑰匙圈存取」，並設為「永遠信任」 |
| Debian、Ubuntu | 把 `.crt` 複製到 `/usr/local/share/ca-certificates/`，再執行 `sudo update-ca-certificates` |
| Fedora | 複製到 `/etc/pki/ca-trust/source/anchors/`，再執行 `sudo update-ca-trust` |

沒有權限這樣做時，`SSL_CERT_FILE` 可以指定一個檔案，裡面是所有要接受的憑證。KT 就只接受這些，並讓它啟動的程式也這樣做。這個檔案必須是 PEM 格式：以 `-----BEGIN CERTIFICATE-----` 開頭的文字。所以除非網路會打開每一個連線，否則這個檔案也要包含公開的憑證。

## 網路擋下的位址

許多網路對不允許的網站會改為顯示自己的頁面。KT 這時會說「這個網路不讓 KT 連到 …」。管理網路的人可以放行這些位址：

| 位址 | 誰需要它 |
|---|---|
| `github.com`、`*.githubusercontent.com` | 安裝、更新、套件庫，以及套件本身 |
| `pypi.org`、`files.pythonhosted.org` | KT 套件所需要的 Python 套件 |
| 供應商的位址，例如 `api.openai.com` | 模型 |
| `auth.openai.com`、`chatgpt.com` | 用 ChatGPT 登入，以及它的模型 |

## 鏡像，以及沒有直接的網際網路

只能連到內部位址時，KT 可以全部從那裡取得：

| 內容 | 設定 |
|---|---|
| 一行安裝 | `KT_INSTALL_BASE`：放著發布檔案的資料夾位址 |
| 更新 | 安裝時的 `KT_FEED_URL`，或「設定 > 版本與更新」裡的自訂位址，見[應用程式更新](app-update.md) |
| Python 套件，也包括[瀏覽器](browser.md)用的 | `PIP_INDEX_URL` 或 pip 設定裡的 `index-url`；使用 uv 時是 `UV_DEFAULT_INDEX` |
| KT 的套件 | `KT_MARKETPLACE_SOURCES`，見[套件](packages.md)；git 的 `insteadOf` 把 GitHub 的位址轉到你們自己的伺服器 |
| 瀏覽器用的 Chromium | `PLAYWRIGHT_DOWNLOAD_HOST` |
| [貼圖](stickers.md) | `KT_STICKERS_URL` |
| 用 npm 安裝的程式 | npm 自己的 `registry` 設定 |
| 內部網路裡的模型 | 有自己位址的供應商，見[模型與金鑰](models-and-keys.md)。設了代理時，`NO_PROXY` 要寫上它的主機 |

`kt doctor` 詢問的是你設定的鏡像，而不是它們所代替的位址。

git 的 `insteadOf` 例如：

```sh
git config --global url."https://git.example/mirror/".insteadOf https://github.com/
```

## 家目錄在網路共用資料夾上

KT 的資料夾可以放在 NFS 或 SMB 共用資料夾上。在那裡它寫資料庫時不用預寫日誌（WAL），工作階段的索引與搜尋資料則放在這台電腦上，因為它們可以重新產生。

Linux 上的 SMB 共用資料夾必須用 `nobrl` 選項掛載。沒有它，共用資料夾就無法鎖定檔案，KT 的資料庫不能用，錯誤訊息會說明這一點。不能改掛載方式時，把資料夾放在這台電腦上：

```sh
export KT_CONFIG_DIR=/var/tmp/$USER/kohakuterrarium
```

同一個工作階段一次只在一台電腦上使用。

## 沒有管理員權限

一行安裝、虛擬環境裡的 `pip`，以及[桌面應用程式](desktop-app.md)的 `.exe`，都只裝進你自己的資料夾。

## 不經過代理的部分

- 自動偵測代理（WPAD），以及 macOS 與 Linux 上的設定指令碼：請在那裡設定 `HTTPS_PROXY`。
- `ssh` 的 git 位址：請用 `https` 的位址。
- [從外面使用](use-from-outside.md)的 Cloudflare 通道，它需要直接連到 7844 連接埠。
- [歷史搜尋](history-search.md)從 Hugging Face 取得的模型只認環境變數，或 Windows、macOS 設定裡直接寫出的代理。

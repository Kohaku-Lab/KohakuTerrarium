---
title: 下載不動時
summary: GitHub、PyPI 或其他來源連不上或很慢（例如在中國大陸）時 KT 會怎麼做，以及怎麼自己選下載來源。
tags:
  - guides
  - install
  - network
---

# 下載不動時

有些地方連不上 GitHub、PyPI 或 Google 的伺服器，或者每秒只有幾 KB。這時 KT 會自己換一個地方下載。如果這些來源在你的網路上都很快，一切照舊，也不會另外連到別處。

有代理可用的話，KT 會照系統的設定走代理，不必改這一頁的任何東西，見[公司與學校網路](company-networks.md)。

`kt doctor` 會測量各個來源，告訴你哪些慢：

```sh
kt doctor
```

## KT 自己會做的事

1. 先問官方來源。
2. 六秒內沒有回應，或每秒不到 100 KB 時，KT 會測量它知道的其他來源。有明顯比較快的就換過去，從中斷的地方接著下載。
3. 它會記住這個網路適合哪個來源，一天內都從那裡開始。換到別的網路，又會從官方來源開始。

| 下載什麼 | 其他來源 |
|---|---|
| Python 函式庫，包括瀏覽器、圖片、聲音和語音用的 | 華為雲、阿里雲、騰訊雲、清華大學（TUNA）的 PyPI 鏡像站 |
| [瀏覽器](browser.md)用的 Chromium、給其他電腦用的 Python | npmmirror |
| 新版本清單、套件市集和裡面的套件、安裝程式、貼圖、模型價格 | KT 自己的網站 `terrarium.kohaku-lab.org` |
| 語音模型 Whisper large v3 turbo | ModelScope（魔搭） |

**選 `automatic` 時，鏡像站沒辦法偷改檔案。** KT 會拿官方或自己網站上的 SHA-256，核對鏡像站送來的檔案。對不上的就丟掉，改從別的地方下載。清單本身沒有可以核對的雜湊值，所以只從 GitHub 或 KT 自己的網站取得；比較舊的清單也不會讓版本倒退。`pip` 自己查找函式庫時，KT 的網站會轉給它 PyPI 的清單和 checksum，檔案則從鏡像站下載。鏡像站自己的清單，只有你選了 `china` 才會用。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 選檔案從哪裡下載 | 設定 → **版本與更新** → **下載來源** | `ctrl+k` → **下載來源** | `kt config downloads set kind <automatic\|official\|china>` |
| 自己指定網址 | 同一張卡片 → **自己指定的網址** | | `kt config downloads set own <https://START/=https://MIRROR/>` |
| 看每個來源有多快 | | | `kt doctor` |

## 自己選來源

| 選項 | 作用 |
|---|---|
| `automatic` | 就是上面說的方式 |
| `official` | 只用官方來源，再慢也不換 |
| `china` | 先用中國大陸的鏡像站，最後才用官方來源 |

只想在這個終端機生效時：

```sh
export KT_DOWNLOAD_SOURCES=china
```

有設環境變數時，以它為準。

### 自己指定的網址

想用 KT 不知道的鏡像站，就寫明它取代哪個網址。開頭相同的下載都會先從它那裡抓，`git` 也一樣：

```sh
kt config downloads set own https://github.com/=https://mirror.example/github/
```

可以一次寫好幾個，用空白隔開；在網頁上則是一行一個。你指定的鏡像站也會提供清單，所以請只填信得過的。

你替 `pip` 或 `uv` 設過索引的話，不管 KT 選了哪個來源，所有函式庫都從那裡下載，不會再問別的地方。完全不能連外的網路要設哪些東西，見[公司與學校網路](company-networks.md)。

## 連不上 GitHub 時怎麼安裝

一行指令安裝會自己找到能用的來源：Python 來自 npmmirror，KT 和它的函式庫來自 PyPI 的鏡像站，清單和 checksum 則來自 KT 自己的網站。設定 `KT_DOWNLOAD_SOURCES=china` 就不必先等 GitHub：

```sh
export KT_DOWNLOAD_SOURCES=china
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
$env:KT_DOWNLOAD_SOURCES = "china"
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

有 Python 3.10 以上的話，也可以用 `pip` 安裝：

```sh
pip install -i https://terrarium.kohaku-lab.org/get/pypi/huawei/ kohakuterrarium
```

這樣 KT 本身來自它自己的網站，新版本一發布就有；函式庫則來自華為雲的鏡像站。兩者都會核對 PyPI 的 checksum。想用別的鏡像站，把 `huawei` 換成 `aliyun`、`tencent` 或 `tuna`。它們收到新函式庫的時間比較晚，有時差好幾個小時，這時 `pip` 會對其中一個回報 `404`。

KT 本身就附了幾隻生物，所以裝好之後不必再下載什麼就能啟動 `kt`。

## 沒有其他來源的東西

- **語音模型 Qwen3-ASR 和 Breeze** 只放在 Hugging Face。`HF_ENDPOINT` 可以指定鏡像站，但目前知道的幾個都會把大檔案轉回 Hugging Face。請改用 Whisper large v3 turbo，或交給[雲端服務聽寫](voice.md)，這台電腦上就不需要模型。
- **桌面應用程式，以及 apt、dnf、winget、Homebrew 的套件**都放在 GitHub。
- **Docker 映像檔**放在 GitHub 的 `ghcr.io`。
- **其他公司的程式**，例如 Claude Code，KT 不會代為下載，請照它們自己的說明安裝。
- **直接用 Git 網址安裝、市集裡沒有的套件**，只能從那個網址下載。
- **模型本身。** 請用你那裡連得到的供應商，見[模型與金鑰](models-and-keys.md)。

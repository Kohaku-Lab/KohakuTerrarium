<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>一個生態瓶，養一整隊生物</b></p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-zh.svg">
  <img src="images/readme/story-wide-light-zh.svg" width="100%" alt="三隻生物分工。其中一隻再生出一隻來測試，去問另一隊，最後回報。">
</picture>

<p align="center">
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/v/kohakuterrarium?color=5a4fcf&amp;labelColor=4a4038" alt="PyPI 上的最新版本"></a>
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/pyversions/kohakuterrarium?color=0f52ba&amp;labelColor=4a4038" alt="支援的 Python 版本"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-KohakuTerrarium%201.0-4c9989?labelColor=4a4038" alt="授權條款"></a>
</p>

<p align="center">
  <a href="https://terrarium.kohaku-lab.org/zh-TW">網站</a> ·
  <a href="https://terrarium.kohaku-lab.org/zh-TW/docs">文件</a> ·
  <a href="https://discord.gg/xWYrkyvJ2s">Discord</a> ·
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

KohakuTerrarium（KT）養一隊一隊的 AI agent，也是你蓋自己東西的地基。怎麼想、怎麼用工具、怎麼跟彼此說話、停下來怎麼接著做，底下都有了；你只寫跟別人不一樣的地方。

要認識的只有三樣：[生物](#生物creature)是一個 agent，[生態瓶](#生態瓶terrarium)是一隊生物，[laboratory](#laboratory) 是它們住的那幾台電腦。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh.svg">
  <img src="images/readme/layers-wide-light-zh.svg" width="100%" alt="laboratory 裡有生態瓶，生態瓶裡有生物，生物的內部是提示詞、模型、工具、外掛、記憶、觸發器、子代理和輸入輸出">
</picture>

## 安裝

```bash
# macOS 與 Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows，在 PowerShell 裡
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

裝好會帶你接上模型，打開第一個 session。

不想碰終端機？[桌面程式](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)有自己的視窗：`.exe` 或 `.msi`、`.dmg`、`.AppImage`、`.deb`、`.rpm`。

想放進你自己的 Python，3.12 以上，裝在虛擬環境裡：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
kt setup                  # 接上模型
kt install @kt-biome      # 下面用到的生物
```

## 生物（creature）

一隻生物就是一個完整的 agent：有會想的模型，也有自己做事需要的一切。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh.webp">
  <img src="images/readme/body-wide-light-zh.webp" width="100%" alt="一隻生物，身上標著控制器、輸入、輸出、觸發器、記憶、子代理、工具、提示詞和外掛">
</picture>

每個部分都是幾行字。改一個部分，就是一隻新的生物，其餘照抄上一代。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/kin-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/kin-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/kin-wide-dark-zh.webp">
  <img src="images/readme/kin-wide-light-zh.webp" width="100%" alt="general 是基底，swe 有自己的提示詞，my-swe 多一個工具">
</picture>

這一隻帶著你給的工具。一個 Python 函式就夠了，函式的說明會告訴模型它能做什麼：

```python
import asyncio
import kohakuterrarium as kt

STOCK = {"蕨類": 3, "苔蘚": 12}

@kt.tool
def check_stock(item: str) -> str:
    """某種植物還有幾盆。"""
    return f"{item}：{STOCK.get(item, 0)}"

async def main():
    clerk = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock], io="headless")
    await clerk.start()
    result = await clerk.run("蕨類能賣五盆嗎？")
    print(result.text)
    await clerk.stop()

asyncio.run(main())
```

## 生態瓶（terrarium）

生態瓶是生物住的那張 graph：裡面有誰，誰用頻道和連線接著誰。它自己沒有模型，想事情的是裡面的生物。

這張 graph 會邊跑邊變。需要幫手，生物就自己再生一隻，做完再讓它走：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh.webp">
  <img src="images/readme/spawn-wide-light-zh.webp" width="100%" alt="寫手說它需要一隻會寫德文的，旁邊就多了一隻新的生物">
</picture>

兩隊之間拉一條頻道，就接成一隊，兩邊的紀錄都在。剪斷之後各走各的：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh.webp">
  <img src="images/readme/join-wide-light-zh.webp" width="100%" alt="店員的生態瓶和園丁的生態瓶，正要用 #care 這條頻道接起來">
</picture>

這些在 Python 裡也做得到。跟上面那段一樣，放進 `main()` 裡：

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium() as engine:
    writer = await engine.add_creature("@kt-biome/creatures/general", name="writer", io="headless")
    editor = await engine.add_creature("@kt-biome/creatures/general", name="editor", io="headless")
    await engine.connect(writer, editor, channel="drafts")

    async with editor.attach() as events:
        await writer.run("幫蕨類寫一張標籤，送到 #drafts。")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

## Laboratory

Laboratory 是生物住的那幾台電腦，合起來像一台。其中一台當主機，其他的連過來，一隊生物可以分住在每一台。

每隻生物用的是它那台電腦的檔案和指令，頻道自己會跨過去。[怎麼接第二台](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/laboratory)

## 在 Python 裡把它們組起來

步驟要由你決定的時候，寫成一條式子就好。生物和你自己的函式可以混著接：

```python
from kohakuterrarium.compose import factory

general = factory("@kt-biome/creatures/general", io="headless")

def choose(labels):
    return "只回答比較好的那張標籤：\n\n" + "\n\n".join(labels)

def fits(label):
    if len(label) > 30:
        raise ValueError("盆子貼不下")
    return label

label = ((general & general) >> choose >> general >> fits) * 3 | (lambda task: "蕨類")
print(await label("幫蕨類寫一張盆栽標籤，最多 30 個字。"))
```

兩隻同時寫（`&`），第三隻挑一張（`>>`）。盆子貼不下就重來，最多三次（`*`）；還是不行，寫個名字就好（`|`）。[更多組法](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/composition)

## 裡面已經有什麼

| 部分 | 有什麼 |
|---|---|
| **工具** | 檔案、shell、Python、notebook、網路搜尋、圖片和影片；[瀏覽器](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/browser)，還有[它自己的 Linux 桌面或 Android 手機](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/computer-use) |
| **子代理** | [派出去探路、挑錯、整理重點](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sub-agents)，過程不佔它的對話 |
| **外掛** | [改東西前先問](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/asking-before-changes)、[限制花費](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/cost)、沙盒、發現鬼打牆就停、[做到目標達成為止](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/goal) |
| **記憶** | [長對話濃縮](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/modules/history-and-compaction)之後筆記一字不改，還能[搜尋整段歷史](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/history-search) |
| **Session** | [一個 session 一個檔案](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sessions)：重開機接著做、開分支、搜尋 |
| **模型** | [一百多個預設](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/models-and-keys)：OpenAI、Anthropic、Gemini、OpenRouter 等等用金鑰，ChatGPT 或 Grok 用訂閱，也能接你自己的伺服器 |
| **畫布** | 生物做的[網頁、文件、程式碼和圖片](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/canvas)，每一版都留著 |
| **聊天室** | [每條頻道都是一間](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/terrariums)：旁聽、插話、引用 |
| **Gems** | [會自己醒來的生物](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/gems)，幫你照顧整個 KT |
| **共生者** | [Claude Code、Codex 或別的 agent](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/symbionts)，進到 session 裡當其中一員 |
| **擴充** | 技能、[MCP 伺服器](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp)，還有市集或任何 git 位址上的[套件](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/packages) |

## 在哪裡用

| 哪裡 | 什麼時候 | 怎麼開始 |
|---|---|---|
| 終端機 | 本來就整天待在裡面 | `kt-ui` [按鍵和頁面](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/ktui) |
| 瀏覽器 | 想把 session、檔案和 graph 擺在一起看 | `kt serve start` 會印出網址 |
| 桌面程式 | 想要一個視窗，什麼都不用先開 | [下載](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) |
| 手機 | 人在外面，家裡那隊有事要問 | [掃 QR code](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside) |
| VS Code | 想在程式碼旁邊問 | [擴充功能](extensions/vscode/README.md) |
| Python | 它是你程式的一部分 | [放進你的程式](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/programmatic-usage) |
| HTTP 和 WebSocket | 你的程式是用別的語言寫的 | [所有呼叫](https://terrarium.kohaku-lab.org/zh-TW/docs/reference/http) |

## 部署

- **放在伺服器上：**[Docker 映像檔](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-docker)，或 [systemd 服務](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-systemd)
- **給好幾個人用：**[登入和帳號](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/authentication)，每個人有自己的 session 和資料夾
- **掛在你的網域下：**[放在 nginx 或 Cloudflare tunnel 後面](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-reverse-proxy)
- **跑在家裡，從外面連：**[走家裡的網路、Cloudflare 或 ngrok](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside)，每一台裝置都由你點頭
- **分在好幾台電腦上：**[laboratory](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/laboratory)

## 在上面蓋東西

| 你想要 | 你要寫 | 從這裡開始 |
|---|---|---|
| 另一種生物 | 一個資料夾，放一段提示詞 | [養第一隻生物](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-creature) |
| 它多會做一件事 | 一個 Python 函式 | [第一個工具](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-custom-tool) |
| 每一步都照的規矩：先問過你、限制花費、擋下來 | 一個外掛 | [第一個外掛](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-plugin) |
| 分工固定的團隊 | 一個資料夾，寫上有哪些生物 | [養第一個團隊](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-terrarium) |
| 別人寫好的工具 | 一個 MCP 伺服器的位址 | [MCP](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp) |
| 網站後面有一隻生物 | FastAPI 裡的幾行 | [放進你的服務](https://terrarium.kohaku-lab.org/zh-TW/build#job-service) |
| 分享你做的東西 | 一個套件 | [套件](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/packages) |

## 再往下走

- [入門](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/getting-started)，或[現成的隊伍](https://terrarium.kohaku-lab.org/zh-TW/examples)
- [裡面怎麼運作](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts)，和[附程式的範例](examples/)
- [一起做](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 聊聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 為基礎：衍生作品的名稱要保留「Kohaku」或「Terrarium」，並在看得見的地方註明來源。[Kohaku Lab](https://kohaku-lab.org) 出品。

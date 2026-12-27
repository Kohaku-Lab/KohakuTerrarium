<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>一個生態瓶，養一整隊生物</b></p>

<p align="center">3.0 還在開發中（WIP），這裡介紹的是 3.0。現在裝到的是 2.2.7：<a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/v2.2.7/README.zh.md">它的 README</a>。</p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-zh.svg">
  <img src="images/readme/story-wide-light-zh.svg" width="100%" alt="三隻生物分工。其中一隻開出一隻來測試，去問另一隊，最後回報。">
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

1.0 做得出來，2.0 跑得起來，3.0 養得起來。

KohakuTerrarium（KT）是給 AI agent 團隊用的框架。怎麼想、怎麼用工具、怎麼跟彼此說話、停下來之後怎麼接著做，都已經做好了；你只要寫跟別人不一樣的地方。

KT 的底層是 [Karyo](https://github.com/Kohaku-Lab/Karyo) 這個核心。想從零打造自己的 agent？直接用 Karyo。

## 安裝

```bash
# macOS 與 Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows，在 PowerShell 裡
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

裝好會帶你接上模型，開始第一段對話。不想用終端機？[桌面程式](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)有自己的視窗。

想裝進自己的 Python 環境，需要 3.12 到 3.14：

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # 接上模型
kt install @kt-biome      # 下面用到的生物
```

## 用什麼來蓋

一個 agent 叫一隻**生物**，一隊生物住在一個**生態瓶**裡，它們住的那幾台電腦合起來叫 **laboratory**：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh.svg">
  <img src="images/readme/layers-wide-light-zh.svg" width="100%" alt="laboratory 裡有生態瓶，生態瓶裡有生物，生物的內部是提示詞、模型、工具、外掛、記憶、觸發器、sub-agent、輸入和輸出">
</picture>

最底下是 [Karyo](https://github.com/Kohaku-Lab/Karyo)：一個把 agent 迴圈做成函式庫的核心，支援 Python、TypeScript、Rust 和 C。做複雜的 agent 或團隊，難的地方 KT 都幫你決定好了；改用 Karyo，就是每件事都自己決定。

## 從一隻生物開始

一隻生物就是一個完整的 agent：有會想事情的模型，也有它自己做事需要的一切。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh.webp">
  <img src="images/readme/body-wide-light-zh.webp" width="100%" alt="一隻生物，身上標著控制器、輸入、輸出、觸發器、記憶、sub-agent、工具、提示詞和外掛">
</picture>

假設你開了一間植物店。店員需要知道一件模型不可能知道的事：現在還有什麼貨。寫一個 Python 函式就夠了，函式的說明文字會告訴模型它是做什麼的：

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

## 接著，它有了幫手

生態瓶是生物住的那張圖（graph）：裡面有誰，哪些頻道把它們接起來。這張圖會邊跑邊變。需要幫手的生物就自己開一隻，做完再讓它走。在兩個團隊之間接一條頻道，就併成一隊，兩邊的紀錄都在；剪斷之後各走各的。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh.webp">
  <img src="images/readme/join-wide-light-zh.webp" width="100%" alt="店員的生態瓶和園丁的生態瓶，正要用 #care 這條頻道接起來">
</picture>

這些在 Python 裡也做得到，放進 `main()` 裡：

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

## 你不在，它們照樣做

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/night-tall-dark-zh.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/night-tall-light-zh.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/night-wide-dark-zh.webp">
  <img src="images/readme/night-wide-light-zh.webp" width="100%" alt="一個晚上。18:00：你交代店員幫每盆植物做標籤，然後關掉網頁。23:40：60 盆做好了 41 盆。03:00：KT 重新啟動。09:00：Gems 說 60 盆都好了，問你要不要補常春藤。">
</picture>

生物住在 KT 裡，不是住在視窗裡。用 `kt serve start` 啟動之後，店員的一個晚上是這樣過的：

- **18:00**。你打 `/goal 幫每盆植物做標籤`，關掉網頁就走了。店員一輪接一輪做下去，[直到它認為達成了](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/goal)。
- **23:40**。60 盆已經做好 41 盆。對話太長，KT [壓縮了一次](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts/modules/history-and-compaction)，店員記下的筆記原封不動。
- **03:00**。KT 重新啟動了。每段[對話都存成一個檔案](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sessions)，所以店員從第 42 張標籤接著做。
- **09:00**。[Gems](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/gems) 醒了。它是幫你顧整個 KT 的生物，一天至少自己醒一次。它看到 60 盆都做好了、常春藤賣完了，就問你：「要補常春藤嗎？」

你喝著咖啡回一句「好」。計時器、排程，或頻道裡有人傳訊息，也都能叫醒生物。

## 工作在哪裡，它就到哪裡

- **在你的其他電腦上**。[laboratory](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/laboratory) 是把好幾台電腦合起來用。一個團隊可以分散在上面，每隻生物用的是它所在那台電腦的檔案和指令。
- **在它自己的螢幕上**。[瀏覽器](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/browser)、[Linux 桌面、背景裡的 Windows 程式、Android 手機](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/computer-use)：你即時看得到，你的滑鼠還是你的。
- **你在哪裡都行**。它問的問題可以[在手機上回答](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside)，也可以[在 Discord、Telegram 或 QQ](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/gems#在-discord-裡) 跟 Gems 聊。

## 或者，步驟由你決定

那就把步驟寫成一條式子。生物和你自己的函式可以混著接：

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

兩隻同時寫（`&`），第三隻挑一張（`>>`）。盆子貼不下就重來，最多三次（`*`）；還是不行，只寫植物名就好（`|`）。[更多組法](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/composition)

## 從哪裡用

| 從哪裡 | 怎麼用 |
|---|---|
| **瀏覽器** | `kt serve start` 會印出網址：聊天、檔案和即時的關係圖並排看 |
| **自己的視窗** | [桌面程式](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)，支援 Windows、macOS 和 Linux |
| **終端機** | `kt` 打開 [ktui](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/ktui) |
| **腳本** | `kt run @kt-biome/creatures/general --task "…"` [印出答案就結束](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/scripts) |
| **手機** | [掃 QR code](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/use-from-outside)，再到電腦上同意這支手機 |
| **VS Code** | [擴充功能](extensions/vscode/README.md) |
| **你自己的程式** | [Python](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/programmatic-usage)，或任何語言都能用的 [HTTP 和 WebSocket](https://terrarium.kohaku-lab.org/zh-TW/docs/reference/http) |
| **MCP** | 生物能用[任何 MCP server 的工具](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp)；反過來，[ChatGPT 等也能用 KT 的工具](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/mcp-server) |
| **Claude Code, Codex, agy** | [`kt link`](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/connect-agents)：Claude Code 和 agy 可以當團隊裡的生物，三個都能從自己的視窗進來當共生者，也可以請其中一個替你管理整個 KT |

## 內建了什麼

工具有檔案、shell、notebook、網路、圖片和影片。[Sub-agent](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/sub-agents) 替它探路、挑毛病。外掛能讓它[改東西前先問你](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/asking-before-changes)、[限制花費](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/cost)，或把生物關在沙盒裡。做出來的東西放在[畫布](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/canvas)上。[一百多個模型](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/models-and-keys)：用金鑰、用 ChatGPT 或 Grok 訂閱，或接你自己的伺服器。還有[套件](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/packages)可以裝更多。

## 你要寫什麼

| 你想要 | 你要寫 | 從這裡開始 |
|---|---|---|
| 另一種生物 | 一個資料夾，裡面放提示詞 | [養第一隻生物](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-creature) |
| 它多會做一件事 | 一個 Python 函式 | [第一個工具](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-custom-tool) |
| 它做每件事都要守的規矩 | 一個外掛 | [第一個外掛](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-plugin) |
| 分工固定的團隊 | 一個資料夾，寫上有哪些生物 | [養第一個團隊](https://terrarium.kohaku-lab.org/zh-TW/docs/tutorials/first-terrarium) |
| 網站後面有一隻生物 | FastAPI app 裡的幾行 | [放進你的服務](https://karyo.kohaku-lab.org/zh-TW/terrarium#serve) |

## 給不只一個人用

用 [Docker](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-docker) 或 [systemd 服務](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-systemd)把 KT 放到伺服器上，要的話掛在[你自己的網域](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/deployment-reverse-proxy)下。打開[帳號](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/authentication)功能之後，每個人有自己的對話和資料夾。

## 接下來

- [入門](https://terrarium.kohaku-lab.org/zh-TW/docs/guides/getting-started)，或[試試現成的團隊](https://terrarium.kohaku-lab.org/zh-TW/examples)
- [裡面怎麼運作](https://terrarium.kohaku-lab.org/zh-TW/docs/concepts)，和[附程式的範例](examples/)
- [一起做](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 聊聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 為基礎：衍生作品的名稱要保留「Kohaku」或「Terrarium」，並在看得見的地方註明來源。[Kohaku Lab](https://kohaku-lab.org) 出品。

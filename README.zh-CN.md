<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>一个生态瓶，养一整队生物</b></p>

<p align="center">3.0 还在开发中（WIP），这一页介绍的是 3.0。现在装到的是 2.2.7：<a href="https://github.com/Kohaku-Lab/KohakuTerrarium/blob/v2.2.7/README.zh-CN.md">它的 README</a>。</p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-zh-CN.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-zh-CN.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-zh-CN.svg">
  <img src="images/readme/story-wide-light-zh-CN.svg" width="100%" alt="三只生物分担一个任务。其中一只创建了一个测试员，又去问另一队，最后回来汇报。">
</picture>

<p align="center">
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/v/kohakuterrarium?color=5a4fcf&amp;labelColor=4a4038" alt="PyPI 上的最新版本"></a>
  <a href="https://pypi.org/project/kohakuterrarium/"><img src="https://img.shields.io/pypi/pyversions/kohakuterrarium?color=0f52ba&amp;labelColor=4a4038" alt="支持的 Python 版本"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-KohakuTerrarium%201.0-4c9989?labelColor=4a4038" alt="许可证"></a>
</p>

<p align="center">
  <a href="https://terrarium.kohaku-lab.org/zh-CN">网站</a> ·
  <a href="https://terrarium.kohaku-lab.org/zh-CN/docs">文档</a> ·
  <a href="https://discord.gg/xWYrkyvJ2s">Discord</a> ·
  <a href="README.md">English</a> ·
  <a href="README.zh.md">繁體中文</a>
</p>

1.0 做得出来，2.0 跑得起来，3.0 养得起来。

KohakuTerrarium（KT）是一个做 AI Agent 团队的框架。怎么思考、怎么用工具、怎么互相说话、停下来之后怎么接着做，底下都有了；你只要写让你的团队与众不同的部分。

KT 以 [Karyo](https://github.com/Kohaku-Lab/Karyo) 为内核。想从零做一个自己的 Agent？直接用 Karyo。

## 安装

```bash
# macOS 和 Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows，在 PowerShell 里
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

装好会带你连接模型，再打开第一个对话。不想用终端？[桌面应用](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)有自己的窗口。

装进你自己的 Python 环境（3.12 到 3.14）：

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # 连接模型
kt install @kt-biome      # 下面用到的生物
```

## 由什么搭成

一只**生物**（creature）是一个 Agent，一个**生态瓶**（terrarium）是一队生物，**实验室**（laboratory）是它们住的那几台电脑：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh-CN.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh-CN.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh-CN.svg">
  <img src="images/readme/layers-wide-light-zh-CN.svg" width="100%" alt="实验室里有生态瓶，生态瓶里有生物，生物内部是提示词、模型、工具、插件、记忆、触发器、子代理、输入和输出">
</picture>

最底层是 [Karyo](https://github.com/Kohaku-Lab/Karyo)：把 Agent 循环做成一个库，支持 Python、TypeScript、Rust 和 C。做复杂的 Agent 或团队，难的部分 KT 已经替你定好了；直接用 Karyo，每件事都由你决定。

## 从一只生物开始

一只生物就是一个完整的 Agent：一个会思考的模型，加上它自己做事需要的一切。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh-CN.webp">
  <img src="images/readme/body-wide-light-zh-CN.webp" width="100%" alt="一只生物，各部位标着名称：控制器、输入、输出、触发器、记忆、子代理、工具、提示词和插件">
</picture>

假设你开了一家植物店。你的店员需要知道一件哪个模型都不知道的事：店里还有什么货。一个 Python 函数就够了，函数的说明会告诉模型它是干什么用的：

```python
import asyncio
import kohakuterrarium as kt

STOCK = {"蕨类": 3, "苔藓": 12}

@kt.tool
def check_stock(item: str) -> str:
    """某种植物还有几盆。"""
    return f"{item}：{STOCK.get(item, 0)}"

async def main():
    clerk = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock], io="headless")
    await clerk.start()
    result = await clerk.run("蕨类能卖五盆吗？")
    print(result.text)
    await clerk.stop()

asyncio.run(main())
```

## 然后，它有了帮手

生态瓶是生物生活的那张关系图：里面有谁，哪些频道把它们连在一起。它会边跑边变。需要帮手，生物就自己创建一只，活干完再让它走。两队之间拉一条频道，就合成一队，两边的记录都在。剪断它，两边各走各的。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh-CN.webp">
  <img src="images/readme/join-wide-light-zh-CN.webp" width="100%" alt="店员的生态瓶和园丁的生态瓶，通过 #care 频道向彼此伸手">
</picture>

这些在 Python 里也做得到，放进 `main()`：

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium() as engine:
    writer = await engine.add_creature("@kt-biome/creatures/general", name="writer", io="headless")
    editor = await engine.add_creature("@kt-biome/creatures/general", name="editor", io="headless")
    await engine.connect(writer, editor, channel="drafts")

    async with editor.attach() as events:
        await writer.run("帮蕨类写一张标签，发到 #drafts。")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

## 你不在，它们照样做

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/night-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/night-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/night-wide-dark-zh-CN.webp">
  <img src="images/readme/night-wide-light-zh-CN.webp" width="100%" alt="一个晚上。18:00：你让店员给每盆植物做标签，然后关掉网页。23:40：60 盆做好了 41 盆。03:00：KT 重新启动。09:00：Gems 说 60 盆都好了，问你要不要补常春藤。">
</picture>

生物住在 KT 里，不住在窗口里。用 `kt serve start` 启动后，店员的一个晚上是这样过的：

- **18:00**：你输入 `/goal 给每盆植物做标签`，然后关掉网页。店员一轮接一轮做下去，[直到它认为目标达成了](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/goal)。
- **23:40**：60 盆做好了 41 盆。对话太长了，[压缩了一次](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/modules/history-and-compaction)；店员记的笔记一个字都没变。
- **03:00**：KT 重新启动了。每个[对话都是一个文件](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sessions)，店员从第 42 张标签接着做。
- **09:00**：[Gems](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/gems) 醒了。它是照看你整个 KT 的生物，每天至少自己醒一次。看到 60 盆都做好了、常春藤卖光了，它问你：“要补常春藤吗？”

你喝着咖啡回一句“好”。除了 Gems，定时器、定时任务、频道里的一条消息也能唤醒生物。

## 活在哪里，它就在哪里干

- **在别的电脑上**：[实验室](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/laboratory)是几台电脑合起来当一台用。一个团队分散在各台上，每只生物用它所在那台电脑的文件和命令。
- **在它自己的屏幕上**：[浏览器](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/browser)、[Linux 桌面、后台的 Windows 程序、Android 手机](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/computer-use)，画面实时可见，你自己的鼠标还归你。
- **在你身边**：[在手机上](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside)回答它的问题，也能[在 Discord、Telegram 或 QQ 里](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/gems#在-discord-里)和 Gems 说话。

## 或者，步骤由你来定

那就写成一个表达式。生物和你自己的函数可以随意混着用：

```python
from kohakuterrarium.compose import factory

general = factory("@kt-biome/creatures/general", io="headless")

def choose(labels):
    return "只回答比较好的那张标签：\n\n" + "\n\n".join(labels)

def fits(label):
    if len(label) > 30:
        raise ValueError("盆子贴不下")
    return label

label = ((general & general) >> choose >> general >> fits) * 3 | (lambda task: "蕨类")
print(await label("帮蕨类写一张盆栽标签，最多 30 个字。"))
```

两只同时写（`&`），第三只挑一张（`>>`）。盆子贴不下？重来，最多三次（`*`）；还是不行，写个名字就好（`|`）。[更多组合写法](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/composition)

## 几个入口

| 从哪里 | 怎么用 |
|---|---|
| **浏览器** | `kt serve start` 会打印网址：聊天、文件和会动的关系图并排摆着 |
| **独立窗口** | Windows、macOS、Linux 的[桌面应用](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) |
| **终端** | `kt` 打开 [ktui](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/ktui) |
| **脚本** | `kt run @kt-biome/creatures/general --task "…"` [打印回答就退出](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/scripts) |
| **手机** | [扫二维码](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside)，再在电脑上点允许 |
| **VS Code** | [扩展](extensions/vscode/README.md) |
| **你自己的程序** | [Python](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/programmatic-usage)，或任何语言通过 [HTTP 和 WebSocket](https://terrarium.kohaku-lab.org/zh-CN/docs/reference/http) |
| **MCP** | 生物能用[任何 MCP 服务器的工具](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp)；反过来，[ChatGPT 等也能用 KT 的工具](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp-server) |
| **Claude Code, Codex, agy** | [`kt link`](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/connect-agents)：Claude Code 和 agy 可以当团队里的生物，三者都能从自己的窗口来做客（共生者），也可以请其中一个管理整个 KT |

## 内置了什么

文件、shell、notebook、网页、图片和视频的工具。会去探路、挑毛病的[子代理](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sub-agents)。能[改东西前先问](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/asking-before-changes)、[限制花费](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/cost)或把生物关进沙箱的插件。放生物作品的[画布](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/canvas)。[一百多个模型](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/models-and-keys)：用密钥、用 ChatGPT 或 Grok 订阅，或者接你自己的服务器。还有装着更多东西的[包](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/packages)。

## 你要写什么

| 你想要 | 你要写 | 从这里开始 |
|---|---|---|
| 另一种生物 | 一个放着提示词的文件夹 | [养第一只生物](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-creature) |
| 让它多会一件事 | 一个 Python 函数 | [第一个工具](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-custom-tool) |
| 它做任何事都要守的规矩 | 一个插件 | [第一个插件](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-plugin) |
| 分工固定的团队 | 一个写明有哪些生物的文件夹 | [养第一个团队](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-terrarium) |
| 网站背后有一只生物 | FastAPI 应用里的几行代码 | [放进你的服务](https://karyo.kohaku-lab.org/zh-CN/terrarium#serve) |

## 给不止一个人用

用 [Docker](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-docker) 或 [systemd 服务](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-systemd)把 KT 放到服务器上，愿意的话挂在[你自己的域名](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-reverse-proxy)下。开启[账号](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/authentication)后，每个人有自己的对话和文件夹。

## 接下来

- [快速开始](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/getting-started)，或[现成可试的团队](https://terrarium.kohaku-lab.org/zh-CN/examples)
- [内部是怎么运作的](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts)，还有[带代码的示例](examples/)
- [参与贡献](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 找我们聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 为基础：基于它做的作品，名称里要保留“Kohaku”或“Terrarium”，并在看得见的地方注明来源。[Kohaku Lab](https://kohaku-lab.org) 出品。

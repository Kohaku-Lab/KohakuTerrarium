<h1 align="center"><img src="images/readme/logo.webp" width="40" alt=""> KohakuTerrarium</h1>

<p align="center"><b>一个生态瓶，养一整队生物</b></p>

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh-CN.webp">
  <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="images/readme/spawn-wide-light-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/story-tall-dark-zh-CN.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/story-tall-light-zh-CN.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/story-wide-dark-zh-CN.svg">
  <img src="images/readme/story-wide-light-zh-CN.svg" width="100%" alt="三只生物分工。其中一只再生出一只来测试，去问另一队，最后汇报。">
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

KohakuTerrarium（KT）养一队一队的 AI agent，也是你盖自己东西的地基。怎么想、怎么用工具、怎么跟彼此说话、停下来怎么接着做，底下都有了；你只写跟别人不一样的地方。

要认识的只有三样：[生物](#生物creature)是一个 agent，[生态瓶](#生态瓶terrarium)是一队生物，[laboratory](#laboratory) 是它们住的那几台电脑。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh-CN.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh-CN.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh-CN.svg">
  <img src="images/readme/layers-wide-light-zh-CN.svg" width="100%" alt="laboratory 里有生态瓶，生态瓶里有生物，生物的内部是提示词、模型、工具、插件、记忆、触发器、子代理和输入输出">
</picture>

## 安装

```bash
# macOS 与 Linux
curl -fsSL https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.sh | sh
```

```powershell
# Windows，在 PowerShell 里
irm https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/install.ps1 | iex
```

装好会带你接上模型，打开第一个 session。

不想碰终端？[桌面应用](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)有自己的窗口：`.exe` 或 `.msi`、`.dmg`、`.AppImage`、`.deb`、`.rpm`。

想放进你自己的 Python，3.12 以上，装在虚拟环境里：

```bash
python3 -m venv kt-venv && . kt-venv/bin/activate    # Windows: py -m venv kt-venv; kt-venv\Scripts\activate
pip install kohakuterrarium
kt setup                  # 接上模型
kt install @kt-biome      # 下面用到的生物
```

## 生物（creature）

一只生物就是一个完整的 agent：有会想的模型，也有自己做事需要的一切。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh-CN.webp">
  <img src="images/readme/body-wide-light-zh-CN.webp" width="100%" alt="一只生物，身上标着控制器、输入、输出、触发器、记忆、子代理、工具、提示词和插件">
</picture>

每个部分都是几行字。改一个部分，就是一只新的生物，其余照抄上一代。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/kin-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/kin-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/kin-wide-dark-zh-CN.webp">
  <img src="images/readme/kin-wide-light-zh-CN.webp" width="100%" alt="general 是基底，swe 有自己的提示词，my-swe 多一个工具">
</picture>

这一只带着你给的工具。一个 Python 函数就够了，函数的说明会告诉模型它能做什么：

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

## 生态瓶（terrarium）

生态瓶是生物住的那张 graph：里面有谁，谁用频道和连线接着谁。它自己没有模型，想事情的是里面的生物。

这张 graph 会边跑边变。需要帮手，生物就自己再生一只，做完再让它走：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/spawn-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/spawn-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/spawn-wide-dark-zh-CN.webp">
  <img src="images/readme/spawn-wide-light-zh-CN.webp" width="100%" alt="写手说它需要一只会写德文的，旁边就多了一只新的生物">
</picture>

两队之间拉一条频道，就接成一队，两边的记录都在。剪断之后各走各的：

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh-CN.webp">
  <img src="images/readme/join-wide-light-zh-CN.webp" width="100%" alt="店员的生态瓶和园丁的生态瓶，正要用 #care 这条频道接起来">
</picture>

这些在 Python 里也做得到。跟上面那段一样，放进 `main()` 里：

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

## Laboratory

Laboratory 是生物住的那几台电脑，合起来像一台。其中一台当主机，其他的连过来，一队生物可以分住在每一台。

每只生物用的是它那台电脑的文件和命令，频道自己会跨过去。[怎么接第二台](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/laboratory)

## 在 Python 里把它们组起来

步骤要由你决定的时候，写成一个表达式就好。生物和你自己的函数可以混着接：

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

两只同时写（`&`），第三只挑一张（`>>`）。盆子贴不下就重来，最多三次（`*`）；还是不行，写个名字就好（`|`）。[更多组法](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/composition)

## 里面已经有什么

| 部分 | 有什么 |
|---|---|
| **工具** | 文件、shell、Python、notebook、网络搜索、图片和视频；[浏览器](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/browser)，还有[它自己的 Linux 桌面或 Android 手机](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/computer-use) |
| **子代理** | [派出去探路、挑错、整理重点](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sub-agents)，过程不占它的对话 |
| **插件** | [改东西前先问](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/asking-before-changes)、[限制花费](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/cost)、沙盒、发现原地打转就停、[做到目标达成为止](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/goal) |
| **记忆** | [长对话浓缩](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/modules/history-and-compaction)之后笔记一字不改，还能[搜索整段历史](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/history-search) |
| **Session** | [一个 session 一个文件](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sessions)：重启之后接着做、开分支、搜索 |
| **模型** | [一百多个预设](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/models-and-keys)：OpenAI、Anthropic、Gemini、OpenRouter 等等用密钥，ChatGPT 或 Grok 用订阅，也能接你自己的服务器 |
| **画布** | 生物做的[网页、文档、代码和图片](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/canvas)，每一版都留着 |
| **聊天室** | [每条频道都是一间](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/terrariums)：旁听、插话、引用 |
| **Gems** | [会自己醒来的生物](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/gems)，帮你照顾整个 KT |
| **共生者** | [Claude Code、Codex 或别的 agent](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/symbionts)，进到 session 里当其中一员 |
| **扩展** | 技能、[MCP 服务器](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp)，还有市场或任何 git 地址上的[包](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/packages) |

## 在哪里用

| 哪里 | 什么时候 | 怎么开始 |
|---|---|---|
| 终端 | 本来就整天待在里面 | `kt-ui` [按键和页面](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/ktui) |
| 浏览器 | 想把 session、文件和 graph 摆在一起看 | `kt serve start` 会打印出网址 |
| 桌面应用 | 想要一个窗口，什么都不用先开 | [下载](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest) |
| 手机 | 人在外面，家里那队有事要问 | [扫二维码](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside) |
| VS Code | 想在代码旁边问 | [扩展](extensions/vscode/README.md) |
| Python | 它是你程序的一部分 | [放进你的程序](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/programmatic-usage) |
| HTTP 和 WebSocket | 你的程序是用别的语言写的 | [所有调用](https://terrarium.kohaku-lab.org/zh-CN/docs/reference/http) |

## 部署

- **放在服务器上：**[Docker 镜像](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-docker)，或 [systemd 服务](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-systemd)
- **给好几个人用：**[登录和账号](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/authentication)，每个人有自己的 session 和文件夹
- **挂在你的域名下：**[放在 nginx 或 Cloudflare tunnel 后面](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-reverse-proxy)
- **跑在家里，从外面连：**[走家里的网络、Cloudflare 或 ngrok](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside)，每一台设备都由你点头
- **分在好几台电脑上：**[laboratory](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/laboratory)

## 在上面盖东西

| 你想要 | 你要写 | 从这里开始 |
|---|---|---|
| 另一种生物 | 一个文件夹，放一段提示词 | [养第一只生物](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-creature) |
| 它多会做一件事 | 一个 Python 函数 | [第一个工具](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-custom-tool) |
| 每一步都照的规矩：先问过你、限制花费、拦下来 | 一个插件 | [第一个插件](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-plugin) |
| 分工固定的团队 | 一个文件夹，写上有哪些生物 | [养第一个团队](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-terrarium) |
| 别人写好的工具 | 一个 MCP 服务器的地址 | [MCP](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp) |
| 网站后面有一只生物 | FastAPI 里的几行 | [放进你的服务](https://terrarium.kohaku-lab.org/zh-CN/build#job-service) |
| 分享你做的东西 | 一个包 | [包](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/packages) |

## 再往下走

- [入门](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/getting-started)，或[现成的队伍](https://terrarium.kohaku-lab.org/zh-CN/examples)
- [里面怎么运作](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts)，和[附代码的示例](examples/)
- [一起做](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 聊聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 为基础：衍生作品的名称要保留“Kohaku”或“Terrarium”，并在看得见的地方注明来源。[Kohaku Lab](https://kohaku-lab.org) 出品。

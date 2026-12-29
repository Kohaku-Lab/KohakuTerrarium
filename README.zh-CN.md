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
  <img src="images/readme/story-wide-light-zh-CN.svg" width="100%" alt="几只生物分一个任务：人手不够就再生一只，还能和另一个对话合起来问个清楚，问完再分开。">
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

KohakuTerrarium（KT）让 AI Agent 在你的电脑、服务器或手机上干活，单干、组队都行。每个 Agent 都是一只**生物**：一个模型，配上自己的工具、记忆、子代理和触发器。生物之间共用频道、创建帮手，做到一半还能并进别的团队；你在浏览器、终端、VS Code 或应用里看着它们，随时插手。

KT 同时也是框架：生物的每个部件、每一轮的每一步都能替换——改配置文件、写 Python，或者直接说出你想要什么。

1.0 做得出来，2.0 跑得起来，3.0 养得起来：[3.0 有什么新东西](https://terrarium.kohaku-lab.org/zh-CN/whats-new/3.0)。

## 安装

```bash
# macOS 和 Linux
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
# Windows，在 PowerShell 里
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

安装脚本会带你接入一个模型（API 密钥、订阅，或本机运行的模型），并打开第一个对话。之后：

```bash
kt                # 在终端里用
kt serve start    # 在浏览器里用：会输出网址
```

想要自带独立窗口的应用？下载[桌面应用](https://github.com/Kohaku-Lab/KohakuTerrarium/releases/latest)，支持 Windows、macOS 和 Linux。此外还有 [Docker 镜像](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-docker)和 [Android 应用](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside#android-app)，也可通过 [apt、dnf 和 Homebrew](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/package-managers) 安装。

装进你自己的 Python 环境，需要 3.10 及以上版本（已在 3.12 至 3.14 上测试）：

```bash
pip install "kohakuterrarium[ktui]"
kt setup                  # 连接一个模型
kt install @kt-biome      # 现成的生物和团队，下文会用到
```

## 哪个界面都能随时插手

**工作区。** 选中几行按 `Ctrl+I`，直接提问或让它修改。点绿色行边，查看是谁改的、原本写着什么，只撤销这一处。SSH 服务器和容器里的文件也能直接在这里打开。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/workspace-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/workspace-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/workspace-wide-dark-zh-CN.webp">
  <img src="images/readme/page/workspace-wide-light-zh-CN.webp" width="100%" alt="一个对话的工作区：文件树，retry.py 里生物改过的行标成绿色，旁边是和生物的聊天">
</picture>
</p>

**关系图。** 从生物的圆点拉线是建频道，从菱形拉线是把它的回答交给下一只，当场生效。把频道线连到另一个对话，两边就合二为一。**检查器。** 时间线看哪次调用慢，**费用**页看哪几轮最贵，两个分支还能并排对比。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/graph-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/graph-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/graph-wide-dark-zh-CN.webp">
  <img src="images/readme/page/graph-wide-light-zh-CN.webp" width="410" alt="一支团队的关系图：五只生物、两个频道、一条交接线；两只在干活，一只在等用户">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/inspector-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/inspector-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/inspector-wide-dark-zh-CN.webp">
  <img src="images/readme/page/inspector-wide-light-zh-CN.webp" width="410" alt="检查器里的对话时间线，分输入、模型、工具、子代理几条泳道，每一轮标着 Token 和费用">
</picture>
</p>

**Studio。** 拿同一个问题考一只生物的新旧两代，留下答得更好的；以前每一版都还在。**频道。** 用 `@` 点名的马上读，其余成员稍后攒着一起读，一条消息不会把整队生物都叫醒。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/studio-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/studio-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/studio-wide-dark-zh-CN.webp">
  <img src="images/readme/page/studio-wide-light-zh-CN.webp" width="410" alt="Studio：一只生物的唤醒条件、性格设定与组件构成；旁边是刚改好一句话的饲育员">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/channel-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/channel-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/channel-wide-dark-zh-CN.webp">
  <img src="images/readme/page/channel-wide-light-zh-CN.webp" width="410" alt="聊天室样式的频道：用户、reviewer 和 lead 敲定一处改动，其中一条消息标着“决定”">
</picture>
</p>

**终端。** 生物在服务器或容器里干活，shell 就直接开在那边；你敲的命令它看不到。**ktui。** SSH 登录上去敲 `kt` 就能用，按 `F2` 打开正等你回答的事项。

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/terminal-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/terminal-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/terminal-wide-dark-zh-CN.webp">
  <img src="images/readme/page/terminal-wide-light-zh-CN.webp" width="410" alt="聊天旁边的终端，显示改动差异和两个通过的测试">
</picture>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/page/ktui-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/page/ktui-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/page/ktui-wide-dark-zh-CN.webp">
  <img src="images/readme/page/ktui-wide-light-zh-CN.webp" width="410" alt="同一支团队在 ktui（KT 的终端界面）里的样子">
</picture>
</p>

## 里面有什么

这里是简版，[完整清单看这里](https://terrarium.kohaku-lab.org/zh-CN/docs/whats-in-kt)。

### 网页

- **[工作区](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/workspace)**：文件树、Monaco（VS Code 的编辑器）、左右并排差异对比。选中几行按 `Ctrl+I`，就能提问、让它修改或解释。
- [**关系图**](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/graph)有四种视图：网络、流向、谁创建了谁，以及“谁听得到谁”的频道表。四种都是实时的，也都能直接编辑。
- [**终端**](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/terminal-in-the-page)直接开在生物的工作目录里，目录在服务器或容器上也一样。
- [**检查器**](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/inspector)查看运行中和已保存的对话：时间线、聊天记录、每轮费用、搜索、两段对话对比，支持导出为 Markdown、HTML 或 JSONL。
- **[调试](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/inspector#调试)**：每个事件的 JSON、实时日志，以及模型实际收到的系统提示词。
- **[画布](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/canvas)**：生物生成的网页、文档、代码、图片和视频，保留各个版本。点上面某一处，直接说要怎么改。
- **[等你决定](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/proposals)**：所有对话里的提问、审批和完工成果汇总在同一张清单里。点“是”之前，可以在某一行写批注，或剔除其中一部分。
- **[想看什么直接说](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/conversation#让生物打开给你看)**：“把关系图放到旁边”，生物就会在你的窗口里打开。

<details>
<summary><b>网页上还有</b>：回答内嵌图表、全局搜索、语音、标签页分屏</summary>

- [回答内嵌 46 种交互组件](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/chat-widgets)：可排序表格、九种图表、示意图、表单、测验、计时器、图库。你的选择会直接传回给生物。
- [聊天室式的频道](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/channel-rooms)：支持引用、`@名字`、搜索和决定清单。
- [两个聊天并排](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/conversation#两个聊天并排)，[标签页](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/interface#标签页)想分几栏就分几栏，每个对话也能单独开窗口。
- [`Ctrl+K`](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/interface#搜索和命令ctrlk) 按聊过的内容找对话，设置、命令和生物做过的所有东西也一起搜。
- `/btw` 顺便问一句：它清楚前面聊了什么，主对话不受打扰。
- [语音](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/voice)：任何输入框都能直接说话，可用本机模型（Qwen3-ASR、Breeze ASR 25、Whisper）或在线服务，回答也能朗读出来。
- Token 和[费用](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/cost)按单条回答、生物、对话、模型和日期分别统计。
- 19 款手绘生物形象、[贴纸](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/stickers)、深浅色主题、六种语言。

</details>

### 工具

- **文件**：`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`。`read` 连 PDF、图片、Jupyter notebook、声音和视频都能读。
- **命令**：`bash`、zsh、fish、PowerShell 和 Python，在本机跑，[也能走 SSH 上服务器或进容器跑](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/work-elsewhere)。跑得久的转到后台，结果自己回来。
- **网络**：搜索、把网页读成 Markdown，还有一个[记得住登录状态的浏览器](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/browser)。
- **[它自己的屏幕](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/computer-use)**：Linux 桌面、后台运行的 Windows 或 Mac 程序、Android 手机。你实时看着，想接手鼠标就接手。
- **图片与视频生成**：GPT Image、Nano Banana、Grok Imagine。
- **[`ask`](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/proposals)**：提问、选项、交成果都是一张卡片。你点“是”，执行的就是卡片上列出的那几条命令。
- **[MCP](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp)** 服务器，支持 stdio、HTTP、SSE，可分配给单只生物、单个项目或全局使用。
- [**技能**](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/creatures#提示词里放多少工具说明)写在 `SKILL.md` 里，`.claude/skills` 和 `.agents/skills` 里的现成技能也能直接识别。

[全部内置工具、子代理和命令](https://terrarium.kohaku-lab.org/zh-CN/docs/reference/builtins)

### 插件和子代理

- **[改东西前先问](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/asking-before-changes)**：仅允许一次、本对话允许，或以后不再询问；可按单只生物设置，也可全局生效。
- **[沙箱](https://terrarium.kohaku-lab.org/zh-CN/docs/reference/builtin-plugins)**：限定生物能访问哪些文件、主机和命令。在 macOS（Seatbelt）和 Linux（Landlock）上由内核层直接限制它运行的命令。
- **[上限](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/cost#在上限停下来)**：按美元、调用次数或秒数设限，这只生物连同它创建的全部帮手合并计算。
- **[子代理](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sub-agents)**：负责探路、挑刺、做总结，或带着整段对话分出去处理支线。项目可以用 Markdown 文件自带子代理。
- **[自定义插件](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/plugins)**：每次模型调用、工具调用和子代理运行都能改写、拦截或旁观；还能注入工具、命令和提示词。

### 模型

- **用订阅**：ChatGPT、Grok、Claude Code、Google Antigravity、Kimi Code、GLM Coding Plan、OpenCode Go。
- **用密钥**：OpenAI、Anthropic、Google Gemini、OpenRouter、DeepSeek、Qwen、Kimi、Z.ai、MiniMax、小米 MiMo、xAI、Mistral AI、Groq 等；凡是支持 OpenAI、Responses 或 Anthropic 格式的地址也行。
- **跑在本机**：Ollama、LM Studio、vLLM、llama.cpp、SGLang、MLX LM 等十种，正在运行的 KT 自己能发现。
- **[一家供应商多个密钥](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/models-and-keys#一家供应商用多个密钥)**：某个用完或被限流，KT 改用下一个。
- **内置配好了 62 个模型**，参数和上下文大小都填好了，其余从供应商的列表里选。聊到一半就能换模型。
- **模型服务没响应时**，生物自己等着重试。你看得到它在等，也能换个模型。

[模型与密钥](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/models-and-keys)

### 记忆和长对话

- **[笔记](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/modules/history-and-compaction#生物的记忆)**：对话压缩多少次，记下的内容都一字不差地带回来。可以只记在当前对话、给整个团队，或留给以后所有对话。
- [**压缩**](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/modules/history-and-compaction)在后台做，不耽误干活，你的原话和精确数值都保留。
- **[历史搜索](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/history-search)**：按关键词、按语义，或两者一起；你能搜，生物也能搜。
- [**对话**](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/sessions)一个就是一个文件：继续、开分支、从中间分叉、分享、拿到别的电脑上打开。

### 团队

- **[频道](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/terrariums)**：里面的都收得到。被点名的马上读，其他的晚点读，闲聊吵不醒人。
- **交接线**：把每轮完成的回答自动交给下一只生物。
- **创建帮手**：生物自己创建帮手、派活、完成后解散。团队最多能长到多大，由你决定。
- **[分化](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/become-two)**：带着已有的全部记忆分出一只分身，在独立的 Git 分支上干活，完成后把经验收回。
- **配方**：一个 YAML 文件定义一支团队，正在运行的团队也能直接导出为配方。

### 你不在也干活

- **[`/goal`](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/goal)**：一轮接一轮，直到目标达成。**`/persistent`**：没有终点的长期任务，下次几点唤醒由它自己设定。
- **[定时器与日程](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/creatures#触发器)**：`/triggers daily 09:00 on mon,thu check the backups`。
- **[Gems](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/gems)**：替你照看整个 KT 的生物，每天至少醒一次，通过 KT、Discord、Telegram 或 QQ 给你发消息。
- **[脚本和 CI](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/scripts)**：`kt run … --task "…" --json` 返回回答、退出码和费用。

### 其他 Agent

- **[Claude Code 和 Google Antigravity](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/connect-agents)** 可以直接当团队里的生物。
- **[Claude Code、Codex，或任何能跑 shell 的 Agent](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/symbionts)** 都能从自己的窗口作为共生者加入：粘贴一段文字，它就在频道里了。
- **[KT 当 MCP 服务器](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/mcp-server)**：ChatGPT、Claude 等可以在你指定的文件夹里干活。

### 做出来，分享出去

- **[Studio](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/raising-creatures)**：说出你的需求，边设计边试用，还能拿同一个问题对比新旧两代。
- **[扩展包](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/packages)**：生物、团队、工具、插件、技能、模型、聊天软件和页面都能打包，从市场、Git、文件夹或 zip 文件安装。
- **[kt-biome](https://github.com/Kohaku-Lab/kt-biome)**（官方扩展包）：内置软件工程师、研究员、通用助手、三支团队、长期记忆和聊天软件接入。

## 它是怎么搭起来的

一只**生物**（creature）是一个 Agent，一个**生态瓶**（terrarium）是一队生物，**实验室**（laboratory）是它们住的那几台电脑：

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/layers-tall-dark-zh-CN.svg">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/layers-tall-light-zh-CN.svg">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/layers-wide-dark-zh-CN.svg">
  <img src="images/readme/layers-wide-light-zh-CN.svg" width="100%" alt="实验室里有生态瓶，生态瓶里有生物，生物内部是提示词、模型、工具、插件、记忆、触发器、子代理、输入和输出">
</picture>
</p>

### 生物

有事就醒：你发了消息、定时器到点、频道或别的生物说话了。控制器问模型，跑它要的工具和子代理，输出送到你指定的地方；插件可以插在任何一环。在硬盘上，它就是一个文件夹，里面有配置和提示词；也可以基于另一只生物改，只写不同的部分。[生物是什么](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/foundations/what-is-an-agent)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/body-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/body-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/body-wide-dark-zh-CN.webp">
  <img src="images/readme/body-wide-light-zh-CN.webp" width="100%" alt="一只生物，各部位标着名称：控制器、输入、输出、触发器、记忆、子代理、工具、提示词和插件">
</picture>
</p>

### 生态瓶

生态瓶是一张关系图：里面有谁，用哪些频道和交接线连着。它边跑边变。两队之间拉一条频道就合成一队，两边的记录都在；剪断它，两边各带一份副本，各走各的。[关系图怎么变](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts/multi-agent/dynamic-graph)

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="images/readme/join-tall-dark-zh-CN.webp">
  <source media="(max-width: 600px) and (prefers-color-scheme: light)" srcset="images/readme/join-tall-light-zh-CN.webp">
  <source media="(prefers-color-scheme: dark)" srcset="images/readme/join-wide-dark-zh-CN.webp">
  <img src="images/readme/join-wide-light-zh-CN.webp" width="100%" alt="店员的生态瓶和园丁的生态瓶，通过 #care 频道向彼此伸手">
</picture>
</p>

### 实验室

在别的电脑上粘贴一行命令让它加入，一支团队就能铺到所有机器上：跑训练的生物住在带显卡的那台，写东西的住在你的笔记本上。各用各机器的文件和命令，在同一张关系图里看得到全部。哪台离线了，发给它的消息先等着。[实验室](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/laboratory)

### 内核 Karyo

每只生物底下跑的是 [Karyo](https://github.com/Kohaku-Lab/Karyo)：把 Agent 循环单独做成一个库，支持 Python、TypeScript、Rust 和 C。想要现成能养的 Agent 和团队，用 KT；想每一步都自己拿主意，用 Karyo。

## 用 Python 写

**一个工具加一只生物。** 函数就是工具，它的说明会告诉模型这东西是干什么的：

```python
import asyncio
import kohakuterrarium as kt

RUNNING = {"api": "1.8.2", "web": "3.1.0"}

@kt.tool
def running_version(service: str) -> str:
    """某个服务线上跑的是哪个版本。"""
    return RUNNING.get(service, "no such service")

async def main():
    agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[running_version], io="headless")
    await agent.start()
    result = await agent.run("Which entries of CHANGELOG.md are not in production yet?")
    print(result.text)
    await agent.stop()

asyncio.run(main())
```

**一支团队。** 两只生物、一个频道，第二只干的事以流的形式拿到：

```python
from kohakuterrarium import Activity, Terrarium, TextChunk

async with Terrarium(session_dir="sessions") as engine:
    coder = await engine.add_creature("@kt-biome/creatures/swe", name="coder", io="headless")
    reviewer = await engine.add_creature("@kt-biome/creatures/general", name="reviewer", io="headless")
    await engine.connect(coder, reviewer, channel="drafts")

    async with reviewer.attach() as events:
        await coder.run("Fix the date parser and describe the change. Send it to #drafts.")
        async for event in events:
            match event:
                case TextChunk(text):
                    print(text, end="")
                case Activity("processing_end"):
                    break
```

**一条流程。** 用[组合代数](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/composition)，步骤由你定。生物和你自己的函数用运算符串起来：

```python
from kohakuterrarium.compose import factory

swe = factory("@kt-biome/creatures/swe", io="headless")
general = factory("@kt-biome/creatures/general", io="headless")

files = swe.returns(list[str])
bugs = (lambda path: f"Look for bugs in {path}.") >> swe
gaps = (lambda path: f"What do the tests of {path} leave out?") >> swe

check = (bugs & gaps).within(300) * 2 | (lambda path: f"{path}: not checked")
report = files >> check.each(limit=4) >> (lambda found: ["Put the worst first:", *found]) >> general

trace = await report.trace("Which files below src/ read user input?")
print(trace.value, trace.tokens)
```

| 你写 | 效果 |
|---|---|
| `a >> b` | 先跑 `a`，结果交给 `b` |
| `a & b` | 两个同时跑 |
| `a \| b` | `a` 失败就换 `b` |
| `a * 2` | 最多试两次 |
| `.returns(list[str])` | 要指定类型的回答：普通类型或 pydantic 模型，不合格就接着问 |
| `.within(300)` | 最多五分钟 |
| `.each(limit=4)` | 列表里每一项都跑，一次四个 |
| `.until(done)` | 一直重复到 `done` 认可 |
| `.trace(x)` | 结果附带过程记录和每一步的 Token |

另外还有：[在 Python 里处理事件、对话和配方](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/programmatic-usage)、统一继承 `KTError` 的异常、[写测试用的](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/programmatic-usage#测试你的集成)脚本化模型和假时钟，以及 `kt validate`：检查整个扩展包，报出文件和行号。[带代码的示例](examples/)

## 想要什么，写什么

| 你想要 | 你要写 | 从这里开始 |
|---|---|---|
| 另一种生物 | 在 Studio 里说一句话，或一个放提示词的文件夹 | [养一只](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/raising-creatures)、[手写](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-creature) |
| 让它多会一件事 | 一个 Python 函数 | [第一个工具](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-custom-tool) |
| 它做任何事都要守的规矩 | 一个插件 | [第一个插件](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-plugin) |
| 换个东西叫醒它 | 一个触发器 | [第一个触发器](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-trigger) |
| 分工固定的团队 | 一个 `terrarium.yaml` | [第一支团队](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/first-terrarium) |
| 新的输入输出方式、子代理 | 各写一个类 | [自定义模块](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/custom-modules) |
| 接别的聊天软件或语音服务 | 扩展包里的一个类 | [聊天应用](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/custom-modules#聊天应用) |
| 网页上加标签页、面板、图表、按钮 | 扩展包里的一个 JavaScript 模块 | [UI 扩展](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/ui-extensions) |
| 把别的 Agent 程序当生物用 | 一个子类，实现一个方法 | [外部生物](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/external-creatures) |
| 网站背后放一只生物 | FastAPI 应用里的几行代码 | [放进你的服务](https://karyo.kohaku-lab.org/zh-CN/terrarium#serve) |
| 用别的语言调 KT | 请求它的 API | [HTTP 和 WebSocket](https://terrarium.kohaku-lab.org/zh-CN/docs/reference/http) |

## 在哪儿用，在哪儿跑

| 从哪里用 | 怎么用 |
|---|---|
| **浏览器** | `kt serve start` |
| **桌面** | Windows、macOS、Linux 的[应用](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/desktop-app)，带托盘、通知和一个呼出到前台的快捷键 |
| **终端** | `kt` 打开 [ktui](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/ktui)：聊天、关系图、工作、调试、设置 |
| **手机** | [扫二维码](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside)，在家在外都能连，通知上直接回答 |
| **只有一部 Android 手机** | [应用](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/use-from-outside#android-app)自己就能跑 KT，带 shell 和 Git |
| **VS Code** | [扩展](extensions/vscode/README.md)：选中几行就能问、修、解释 |
| **Discord、Telegram、QQ** | [和 Gems 聊](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/gems#在-discord-里) |

| 让它在哪干 | 怎么弄 |
|---|---|
| **服务器或容器上** | `kt run @kt-biome/creatures/swe --at me@server:/srv/app`：[命令和文件都在那边](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/work-elsewhere)，KT 和密钥留在本机 |
| **你的其他电脑上** | [实验室](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/laboratory)：每台粘贴一行命令 |
| **常驻，自己用** | `kt serve start`，再加 `kt serve at-login on` |
| **常驻，多人用** | [Docker](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-docker) 或 [systemd](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-systemd)，前面挂[你自己的域名](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/deployment-reverse-proxy) |

```bash
docker run -d -p 127.0.0.1:8001:8001 -v kt-home:/home/kt/.kohakuterrarium ghcr.io/kohaku-lab/kohakuterrarium
```

开启[账号](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/authentication)后，每个人有自己的对话、项目、文件夹和 Gems。账号可以限定只用指定的文件夹、不能执行命令。

## 接下来

- [快速开始](https://terrarium.kohaku-lab.org/zh-CN/docs/guides/getting-started)、[几堂短课](https://terrarium.kohaku-lab.org/zh-CN/docs/tutorials/start-here)、[现成可试的团队](https://terrarium.kohaku-lab.org/zh-CN/examples)
- [内部原理](https://terrarium.kohaku-lab.org/zh-CN/docs/concepts)，以及[按模块读源码](src/kohakuterrarium/README.md)
- [参与贡献](CONTRIBUTING.md)，或到 [Discord](https://discord.gg/xWYrkyvJ2s)、QQ 群 `1097666427` 找我们聊

[KohakuTerrarium License 1.0](LICENSE)，以 Apache-2.0 为基础：基于它做的作品，名称里要保留“Kohaku”或“Terrarium”，并在看得见的地方注明来源。[Kohaku Lab](https://kohaku-lab.org) 出品。

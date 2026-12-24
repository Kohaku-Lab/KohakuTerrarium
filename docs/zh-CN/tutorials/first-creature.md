---
title: 第一只生物
summary: 拿一只现成的生物来运行，再换上自己的提示词、加上工具，变成自己的。
tags:
  - tutorials
  - creature
  - getting-started
---

# 第一只生物

**问题：** 你已经安装好 KohakuTerrarium，现在想要一只自己的生物。最快的做法是拿一只现成的来改，这一页就这样做。

做完之后，你运行过一只现成的生物、恢复过会话，也有了自己的一只：放在你的文件夹、用你写的系统提示词、多了两个工具。

**先决条件：** 终端里能运行 `kt`（发布的版本，或在仓库里 `uv pip install -e .`），电脑能连到模型的 API。用 `pip` 安装时，`kt ui` 需要额外的 `ktui`：`pip install "kohakuterrarium[ktui]"`。

生物是一只能独立运行的 Agent：控制器、输入、输出、工具，还可以有触发器、子代理和插件。这一页走最短的路，每一样都会碰到。

## 第 1 步：安装默认套件

目标：把现成的生物（general、swe、researcher）装到电脑上，之后用 `@kt-biome/...` 就能叫出它们。

```bash
kt install https://github.com/Kohaku-Lab/kt-biome.git
```

`kt install` 后面接 git URL 或本机路径。装好的包在 `~/.kohakuterrarium/packages/kt-biome/`，任何配置文件都能用 `@kt-biome/...` 指到它。

确认一下：

```bash
kt list
```

列表里会有 `kt-biome` 和它带来的生物（`general`、`swe`、`researcher`）。

## 第 2 步：验证 LLM

目标：选一个供应商，登录或保存密钥。SWE 生物用的是默认模型，所以你需要能用那个模型的登录或密钥。

有 ChatGPT 订阅的话，直接登录：

```bash
kt login codex
```

用其他供应商（OpenAI、Anthropic、OpenRouter……）就保存密钥：

```bash
kt config key set openai
```

也可以选好默认模型，之后就不用每次都写 `--llm`：

```bash
kt model list
kt model default codex/gpt-6.2-sol
```

## 第 3 步：运行现成的生物

目标：改任何东西之前，先看一只完整的生物怎么工作。

```bash
kt ui @kt-biome/creatures/swe
```

问它一件简单的事：

```text
> 列出这个目录中的 python 文件
```

它会调用工具（`glob`、`read`），一边想一边把回答写出来。输入 `/exit`，或在它空闲时按两次 Ctrl+C 离开。离开时 `kt` 会写出恢复用的命令，像 `kt resume <session-name>`；会话自动存在 `~/.kohakuterrarium/sessions/*.kohakutr`。

## 第 4 步：恢复工作会话

目标：看看关掉之后能不能接着聊。

```bash
kt resume --last
```

这会打开最近一次的会话：同一段对话，记得的事、用过的工具和模型都还在。看过之后离开就好。

## 第 5 步：把生物 fork 到本地文件夹

目标：有一只自己的生物，它以 SWE 为底，只写你要改的部分。

```bash
mkdir -p creatures/my-swe/prompts
```

`creatures/my-swe/config.yaml`：

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md
```

`creatures/my-swe/prompts/system.md`：

```markdown
# My SWE

You are a careful repo-surgery agent.

House rules:
- read before editing, always
- keep diffs small and obvious
- when unsure, ask rather than guess
```

`base_config` 会带来 SWE 的一切：模型设置、工具、子代理和系统提示词。你的 `system.md` 接在继承来的提示词后面。没有写的，都跟 SWE 一样。

## 第 6 步：添加工具

目标：在继承来的工具之外再加几个。SWE 没有处理 Jupyter notebook 的工具，这里把两个都加上。

编辑 `creatures/my-swe/config.yaml`：

```yaml
name: my_swe
version: "1.0"
base_config: "@kt-biome/creatures/swe"

system_prompt_file: prompts/system.md

tools:
  - { name: notebook_read, type: builtin }
  - { name: notebook_edit, type: builtin }
```

`tools:` 和 `subagents:` 这类列表会**加在**继承来的列表后面，`name` 相同的只留一个；想从头来过，才写 `no_inherit:`。所以这里只要写这两个工具，SWE 原本的都还在。

## 第 7 步：运行你的生物

```bash
kt ui creatures/my-swe
```

请它做一件需要新工具的事：

```text
> 创建 demo.ipynb，放一个打印 1 到 5 的平方的单元格
```

它会照你写的规则做事，并调用新工具 `notebook_edit`。生物要改东西之前，KT 会先问你：按 `F2`，用方向键选**允许一次**，再按 Enter。哪些事会问、怎么关掉，见[改东西前先询问](../guides/asking-before-changes.md)。做完离开就好，会话会自动保存。

## 你学到了什么

- 生物是**一个有配置文件的文件夹**，不只是一段提示词。
- `kt install`、`kt login`、`kt ui`，三个命令就能用现成的生物。要在脚本里用同一只生物，写 `kt run creatures/my-swe --task "..."`：做完一件任务就结束。
- `kt resume` 把整个会话从磁盘接回来。
- `base_config: "@pkg/creatures/<name>"` 继承全部内容：单一的值会被你写的取代，`tools:` 和 `subagents:` 则是加在后面。
- 每一层的 `system_prompt_file` 依次接在一起。

## 接下来读什么

- [行为该放在哪里](thinking-in-modules.md)：让一只生物待在群里，每条消息都读，但不必每条都回。
- [从零做一只生物](creature-from-scratch.md)：想知道每个部分各管什么，从一个空文件开始。
- [生物](../guides/creatures.md)：生物的配置文件能写什么，以及为什么。
- [配置文件](../guides/configuration.md)：确切的字段与继承规则。
- [第一个自定义工具](first-custom-tool.md)：内置工具不够用的时候。
- [什么是 Agent](../concepts/foundations/what-is-an-agent.md)：配置文件为什么长这样。

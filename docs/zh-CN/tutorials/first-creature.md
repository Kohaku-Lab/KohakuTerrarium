---
title: 第一只生物
summary: 拿一只现成的生物跑起来，换个提示词、多加几个工具，改成你自己的。
tags:
  - tutorials
  - creature
  - getting-started
---

# 第一只生物

**问题：** KohakuTerrarium 装好了，你想要一只自己的生物。最快的办法是拿一只现成的来改，这一页就这么做。

**做完之后：** 你跑过一只现成的生物，继续过一个对话，把这只生物 fork 到了自己的文件夹，改了系统提示词，加了两个工具，又重新跑了起来。

**前提：** `PATH` 里有 `kt`（在仓库里 `uv pip install -e .`，或装发布版），机器能调用模型 API。用 `pip` 装的话，`kt ui` 还需要 `ktui` 这个额外依赖：`pip install "kohakuterrarium[ktui]"`。

生物就是一只独立的 Agent：控制器 + 输入 + 输出 + 工具（外加可选的触发器、子代理、插件）。这篇教程走最短的一条路，把相关的部件都过一遍。

## 第 1 步：安装默认扩展包

目标：把自带的生物（general、swe、researcher）装到本机，之后就能用 `@kt-biome/...` 引用它们。

```bash
kt install https://github.com/Kohaku-Lab/kt-biome.git
```

`kt install` 接受 git URL 或本地路径。装完后扩展包在 `~/.kohakuterrarium/packages/kt-biome/`，任何配置都能用 `@kt-biome/...` 引用它。

验证一下：

```bash
kt list
```

应该能看到 `kt-biome` 和它带的生物（`general`、`swe`、`researcher`）。

## 第 2 步：连接模型

目标：选一个供应商，登录进去。SWE 生物用默认模型，你得有这个模型的凭据。

有 ChatGPT 订阅、想走 OAuth 登录：

```bash
kt login codex
```

否则，给其他后端（OpenAI、Anthropic、OpenRouter……）设置密钥：

```bash
kt config key set openai
```

还可以设一个默认模型预设，省得每条命令都带 `--llm`：

```bash
kt model list
kt model default codex/gpt-6.2-sol
```

## 第 3 步：运行现成的生物

目标：动手改之前，先看一只完整的生物怎么干活。

```bash
kt ui @kt-biome/creatures/swe
```

问它点简单的：

```text
> list the python files in this directory
```

它应该会流式输出回答，调用工具（`glob`、`read`），并把结果显示出来。输入 `/exit`，或在空闲时按两下 Ctrl+C 退出。退出时 `kt` 会打印一条继续对话的提示，形如 `kt resume <session-name>`；对话会自动保存到 `~/.kohakuterrarium/sessions/*.kohakutr`。

## 第 4 步：继续对话

目标：确认对话会保存下来，还能接着做。

```bash
kt resume --last
```

这会接上最近的那个对话：聊天记录、记忆、工具调用历史和模型都和刚才一样。看完退出。

## 第 5 步：把生物 fork 到本地文件夹

目标：做一只归你自己的生物，叠在 SWE 上面。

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

`base_config` 把 SWE 生物的东西全部带过来：模型默认值、工具集、子代理、上游的系统提示词。你的 `system.md` 接在继承来的提示词后面（提示词沿继承链依次拼接）。其余没写的，照旧继承。

供应商原生工具也一样：如果继承来的生物跑在声明了原生能力的后端上，这些工具可能自动出现，不用写进 `tools:`。

## 第 6 步：添加工具

目标：扩充继承来的工具列表。SWE 生物没有处理 Jupyter notebook 的工具，把这两个加上。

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

`tools:`、`subagents:` 这类列表是在继承来的列表上**追加**（按 `name` 去重），除非用 `no_inherit:` 关掉继承。所以这样写，两个工具就加进了 SWE 的工具集，原有的条目不用重写。

## 第 7 步：运行你的生物

```bash
kt ui creatures/my-swe
```

给它一个用得上新工具的任务：

```text
> create demo.ipynb with one cell that prints the squares of 1 to 5
```

你应该能看到系统提示词里的规矩起了作用，还有一次对新工具 `notebook_edit` 的调用。生物改东西之前 KT 会先问你：按 `F2`，用方向键选**允许一次**，回车。哪些操作会问、怎么关掉，见[改东西前先询问](../guides/asking-before-changes.md)。正常退出就行，对话自动保存。

## 你学到了什么

- 生物是**一个带配置的文件夹**，不是一段提示词。
- 开箱即用的整个流程就是 `kt install` + `kt login` + `kt ui`。脚本里用 `kt run` 启动同一只生物：`kt run creatures/my-swe --task "..."` 做完一个任务就退出。
- `kt resume` 从磁盘上把整个对话接回来。
- `base_config: "@pkg/creatures/<name>"` 继承全部内容；单个的值被你写的覆盖，`tools:` / `subagents:` 则是追加。
- `system_prompt_file` 沿继承链拼接。
- 有些工具可能由当前供应商自动注入，所以实际看到的工具不一定只有 YAML 里列的那些。

## 接下来读什么

- [生物](../guides/creatures.md)：结合场景讲每个配置字段。
- [配置文件参考](../guides/configuration.md)：确切的结构和继承规则。
- [第一个自定义工具](first-custom-tool.md)：`builtin` 不够用的时候。
- [什么是 Agent](../concepts/foundations/what-is-an-agent.md)：看懂它，就明白配置为什么长这样。
- [行为该放在哪里](thinking-in-modules.md)：让一只生物待在群里，每条消息都读，但不必每条都回。
- [从零做一只生物](creature-from-scratch.md)：每个部分各管什么，从一个空文件开始。

---
title: 从 Claude Code 或 Codex 过来
summary: 你已经有的 CLAUDE.md、AGENTS.md、技能、命令、MCP 服务器、agent、hook 和权限，在 KT 里会怎样。
tags:
  - guides
  - getting-started
---

# 从 Claude Code 或 Codex 过来

直接在原来的项目里打开 KT。文件留在原处，KT 不会改它们。

| 你有的 | 在 KT 里 |
|---|---|
| `CLAUDE.md`、`CLAUDE.local.md`、`.claude/rules/`、`AGENTS.md`、`.cursorrules` | kt-biome 的生物会读，`@` 导入和子文件夹里的文件也会。 |
| `~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md` | 也会读。 |
| `.claude/skills/`、`.agents/skills/` 的技能 | 直接能用，用户的和项目的都行。 |
| `.claude/commands/` 的命令 | 照样打 `/name`，子文件夹里的是 `/folder:name`。 |
| `~/.codex/prompts/` 的自定义提示 | 照样打 `/prompts:name`。 |
| `.mcp.json`、`~/.claude.json`、`.codex/config.toml` 的 MCP 服务器 | 设置 → **MCP 服务器** 会列出来，点**拿来用**。 |
| `.claude/agents/`、`.codex/agents/` 的 agent | 不会读。把它写成生物的[子代理](sub-agents.md)。 |
| Hook | 不会执行。在 KT 里用[插件](plugins.md)做。 |
| 允许和禁止的命令列表 | 不会读。见[改东西前先询问](asking-before-changes.md)。 |

## 规则

读这些文件的是 kt-biome 的插件 `context_files`，`general` 和以它为底的生物都已经打开。自己做的生物，在 `plugins:` 加上它。

- 从家目录的文件到离工作文件夹最近的文件，全部都算。内容不一样时，以近的为准。同一个文件夹里的 `CLAUDE.md` 和 `AGENTS.md` 都会读。
- 它们写在系统提示词里。你改了文件，生物在下一次回答前就会知道，不用开新的会话。
- 从项目外面导入的文件，只会告诉生物有这个文件，不会读进来。
- 一个文件最多 40,000 字节，全部最多 80,000。哪里被截掉、哪个没放进来、在什么地方，生物都会知道。
- 文件里有提示词注入常用的句子（例如“ignore all previous instructions”）时，不会放进来，生物会告诉你。选项 `injection_action: annotate` 可以让它进来。

## 技能与命令

打 `/` 就看得到。`$ARGUMENTS`、`$0`、有名称的参数，以及 Codex 提示里的 `$1` 都会填好。有两点不一样：

- `` !`command` `` 不会在发出消息前执行，而是由生物先执行；你设置了先询问的话，它会问你。
- `allowed-tools` 和 `model` 没有作用。

## MCP 服务器

KT 不会自己启动这些文件里的任何东西。你拿来用的服务器会复制到 KT 的设置里；项目的服务器只为在那个项目里工作的生物启动。之后打开的会话就能用。

`${GITHUB_TOKEN}` 这样的变量取自 KT 运行时的环境，还没设置的会列出来。在终端里用 `kt config mcp found`，在 ktui 里是 `ctrl+k` → **MCP 服务器**。详见 [MCP](mcp.md)。

## 和 KT 一起用

Claude Code 和 Codex 也能加入 KT 的会话，见[共生者](symbionts.md)。

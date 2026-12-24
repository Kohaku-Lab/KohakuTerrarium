---
title: 模型与密钥
summary: 连接模型供应商、存放密钥或登录、选择默认模型，以及更换单一会话的模型。
tags:
  - guides
  - models
  - keys
---

# 模型与密钥

生物需要模型，而多数模型需要密钥或登录。这一页说明怎么连接供应商、选择新生物使用的模型，以及更换现有生物的模型。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 连接第一个模型 | 设置 → **设置与导览** | `/setup` | `kt setup` |
| 输入密钥 | 设置 → **供应商** | `ctrl+k` → **API keys** | `kt config key set <provider>` |
| 用订阅登录 | 设置 → **供应商** | `/login <provider>` | `kt login codex` |
| 加入供应商，或自己的模型服务器 | 设置 → **供应商** | `ctrl+k` → **Providers** | `kt config provider add` |
| 删除供应商；每个地方都会问要不要连它的 preset 一起删 | 设置 → **供应商** | `ctrl+k` → **Providers** | `kt config provider delete <name>` |
| 把模型存成 preset | 设置 → **自定义模型** | `ctrl+k` → **Your models** | `kt config llm add` |
| 选择默认模型 | 设置 → **自定义模型** → 那个 preset → **设为默认** | `ctrl+k` → **Default model** | `kt model default <name>` |
| 更换运行中生物的模型 | 聊天里的模型名称 | `/model` | |
| 只这一次用别的模型启动 | | | `kt-ui`、`kt run` 或 `kt resume` 加上 `--llm <name>` |
| 检查能不能用 | | | `kt doctor`；`kt doctor --ping` 会发送一次真正的请求 |

启用[账户](authentication.md)时，只有管理员看得到「供应商」与「自定义模型」。KT 有[多台机器](laboratory.md)时，「供应商」里的 **管理位置** 决定你改的是哪一台的密钥。

## 生物使用哪个模型

依序采用第一个有设置的：

1. 以 `--llm` 指定，或在会话里选的模型；
2. 生物[设置](configuration.md#怎么换-model)里的 `controller.llm`（或 `controller.model`）；
3. 默认模型。

在会话里选模型只改那一只生物；会话里的其他生物与新的会话都不变。

模型写成 `provider/name`，例如 `codex/gpt-6-sol`。`kt model list` 列出你有密钥可用的，`kt model list --all` 列出全部；推理强度这类变体接在 `@` 后面：`anthropic/claude-opus-4.7@reasoning=xhigh`。

## 密钥放在哪里

| 内容 | 位置 |
|---|---|
| 密钥 | `~/.kohakuterrarium/api_keys.yaml`，或[系统钥匙串](desktop-app.md#系统钥匙串中的-api-密钥) |
| Codex 登录 | `~/.kohakuterrarium/codex-auth.json` |
| preset、供应商、默认模型 | `~/.kohakuterrarium/llm_profiles.yaml` |

你存下的密钥优先于环境变量里的（例如 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`）。`kt config key list` 显示哪些供应商已有密钥。

## 模型没有回答时

- **没有设置模型。** 选一个默认模型，或以 `--llm` 启动。
- **供应商拒绝密钥。** 重新输入，再送一次消息：已打开的会话会使用新的密钥，并保留对话。
- **不确定哪里有问题。** `kt doctor` 检查密钥与登录；`kt doctor --ping` 发送一次真正的请求，供应商会计费。

## 延伸阅读

- [设置](configuration.md)：浏览供应商的模型、preset、通过 Codex 使用 GPT-6。
- [费用](cost.md)：一个会话花了多少，以及怎么少花一点。
- [设置参考](../reference/configuration.md)：供应商与 preset 的每个字段。

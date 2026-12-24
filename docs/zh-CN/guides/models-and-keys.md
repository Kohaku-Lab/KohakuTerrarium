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
| 连接第一个模型 | 设置 → **供应商** → **连接模型** | `/setup` | `kt setup` |
| 输入密钥 | 设置 → **供应商** | `ctrl+k` → **供应商** | `kt config key set <provider>` |
| 用订阅登录 | 设置 → **供应商** | `/login <provider>` | `kt login codex` |
| 加入供应商，或自己的模型服务器 | 设置 → **供应商** | `ctrl+k` → **供应商** | `kt config provider add` |
| 删除供应商；每个地方都会问要不要连它的模型一起删 | 设置 → **供应商** | `ctrl+k` → **供应商** | `kt config provider delete <name>` |
| 选择[服务没有响应时](#模型没有回答时)怎么做 | 设置 → **供应商** | `ctrl+k` → **供应商** → 那个供应商 | `kt config provider outage` |
| 新增模型 | 设置 → **模型** → **添加模型** | `ctrl+k` → **模型** | `kt config llm add` |
| 选择默认模型 | 设置 → **模型** → **默认模型** | `ctrl+k` → **默认模型** | `kt model default <name>` |
| 更换运行中生物的模型 | 聊天里的模型名称 | `/model` | |
| 只这一次用别的模型启动 | | | `kt-ui`、`kt run` 或 `kt resume` 加上 `--llm <name>` |
| 检查能不能用 | | | `kt doctor`；`kt doctor --ping` 会发送一次真正的请求 |

启用[账号](authentication.md)时，只有管理员看得到“供应商”与“模型”。KT 有[多台机器](laboratory.md)时，“供应商”里的 **管理位置** 决定你改的是哪一台的密钥。

## 你手上有的是哪一种

### 订阅

ChatGPT、Grok、Kimi Code、GLM Coding 与 OpenCode Go 都不用填地址。ChatGPT：`kt login codex`，或在“设置 → **供应商**”点**登录**。Grok：KT 使用 Grok CLI 的登录。其他几家在自己的页面给你密钥，填在它的名字旁边。Claude 与 Antigravity 通过包 `kt-claude-code` 与 `kt-agy` 使用。订阅还剩多少，在“设置 → **供应商**”。

### OpenRouter

一把密钥就能用许多公司的模型。在**连接模型**里到 OpenRouter 的页面登录，KT 会自己拿到密钥；也可以在 **OpenRouter** 那一行输入密钥。然后在“设置 → **模型** → **添加模型**”选模型。

### 有地址和密钥的其他供应商

DeepSeek 与 Qwen 已经在供应商列表里，直接输入密钥。其他的在“设置 → **供应商**”按**添加供应商**：

1. 取一个名字，填入供应商页面上的 *base URL*。Kimi：`https://api.moonshot.ai/v1`；GLM：`https://api.z.ai/api/paas/v4`；Mistral：`https://api.mistral.ai/v1`；SiliconFlow：`https://api.siliconflow.com/v1`。类型保持 `openai`，除非供应商说这个地址是给 Anthropic 客户端的。
2. 设置密钥。KT 接着读取模型列表，在供应商下面说明地址与密钥对不对；点**测试**会再检查一次。过程不会询问模型，所以不花钱。地址只少了结尾（例如 `/v1`）时会自动补上。
3. 在“设置 → **模型**”新增模型。供应商没有这个名称的模型时，KT 会说出来，并列出最接近的几个。

每家服务接受的内容不太一样。KT 从第一次被拒绝学会，然后自己接着做。

### 自己电脑上的模型

先启动服务器；**连接模型**会自己找到这台电脑上的 Ollama、LM Studio、vLLM 与 llama.cpp。在别的电脑上的，请在那里输入地址，例如 `http://192.168.1.5:8000/v1`。

- **空间。** KT 建议 32,000 个 Token 以上的上下文。Ollama：`OLLAMA_CONTEXT_LENGTH=32768`；llama.cpp：`-c 32768`；LM Studio：加载模型时的上下文长度；vLLM：`--max-model-len`。KT 会向服务器询问实际有多少（Ollama 给的常常远少于模型能用的），聊天里也会说明。少于 100,000 个 Token 时，工具结果和说明会变短；空间很小时只带最需要的工具，其余的生物知道名字，用 `info` 就能取来。不需要设置。
- **工具。** 服务器不让某个模型使用工具时，KT 让它用文字写出调用，效果会差一些，聊天里也会说明。llama.cpp：`--jinja`；vLLM：`--enable-auto-tool-choice`，加上模型的 `--tool-call-parser`；Ollama：选标有 *工具* 的模型。
- **图片、声音、视频。** llama.cpp 会说明模型收什么。其他的请在 设置 → **模型** → 那个模型 → **所有设置** → **除了文字还收** 里选，见[声音与视频](giving-files.md)。
- **加载。** 服务器还在加载模型时，生物会等待，聊天里也会说明。回答的第一个字最多等一小时。

## 生物使用哪个模型

依序采用第一个有设置的：

1. 以 `--llm` 指定，或在会话里选的模型；
2. 生物[设置](configuration.md#怎么换-model)里的 `controller.llm`（或 `controller.model`）；
3. 默认模型。

在会话里选模型只改那一只生物；会话里的其他生物与新的会话都不变。

模型写成 `provider/name`，例如 `codex/gpt-6.2-sol`。`kt model list` 列出你有密钥的供应商里 KT 推荐的几个，`kt model list --all` 列出全部。界面和 ktui 的列表也一样：其他的在“更多”后面，搜索能找到全部。已有后继的模型仍可使用，旁边写着较新的。推理强度这类变体接在 `@` 后面：`anthropic/claude-opus-5.6@reasoning=xhigh`。

## 密钥放在哪里

| 内容 | 位置 |
|---|---|
| 密钥 | `~/.kohakuterrarium/api_keys.yaml`，或[系统钥匙串](desktop-app.md#系统钥匙串中的-api-密钥) |
| Codex 登录 | `~/.kohakuterrarium/codex-auth.json` |
| 模型、供应商、默认模型 | `~/.kohakuterrarium/llm_profiles.yaml` |

你存下的密钥优先于环境变量里的（例如 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`）。`kt config key list` 显示哪些供应商已有密钥。运行中的生物会在下一轮采用改过的密钥。

## 模型没有回答时

- **没有设置模型。** 选一个默认模型，或以 `--llm` 启动。
- **供应商拒绝了。** 聊天里会说它拒绝什么、怎么处理，以及供应商的原话，旁边有带你过去的按钮：设置里的密钥、登录或地址；额度用完时是账号页面；换一个模型；对话太长时则是压缩。你的消息会留着。处理好之后按**继续**就会接着做（在终端里随便写一句），生物会立刻使用新的密钥或地址。
- **别的服务拒绝了。** 网页搜索、MCP 服务器、图片工具，或写压缩摘要的模型，各有自己的密钥与上限。那次调用的那一行会说哪里不对；打开就看得到怎么处理，也有按钮带你到设置里对的地方。生物会跳过它继续做：聊天里有一行说明哪个 MCP 服务器用不了，或供应商拒绝了生物或子代理的哪张图片。工具没有密钥也不会挡住启动，`kt run --task` 也一样：KT 会说是哪个工具，然后继续。
- **服务停摆、过载或连不上。** 生物会等待，然后自己接着做：30 秒后，再来是 1、2、5 分钟，之后每 10 分钟，最多 20 次。聊天最后有一行说明何时再试，旁边有**现在就试**、**更换模型**与**不再尝试**（ktui 里是 `alt+t`、`/model` 与 `alt+x`）。你发送的消息会立刻处理，换了模型也会立刻问新的模型。子代理也一样会等。放弃之后，按**继续**就从那里接着做。要不要等、等几次、多快开始，在“设置 → **供应商**”的**服务没有回应时**里按供应商设置，或用 `kt config provider outage`；只针对一只生物时写在[它的设置](../reference/configuration.md#服务没有响应时)里。`kt run --task` 与从管道读输入时会立刻以错误结束，除非设了其中一项。
- **额度或配额用完。** 不会重试，除非供应商说 6 小时内会恢复。更晚的时间，例如每周额度的，会写在错误里。
- **不确定哪里有问题。** `kt doctor` 检查密钥与登录；`kt doctor --ping` 发送一次真正的请求，供应商会计费。

## 延伸阅读

- [设置](configuration.md)：浏览供应商的模型、通过 Codex 使用 GPT-6。
- [费用](cost.md)：一个会话花了多少，以及怎么少花一点。
- [设置参考](../reference/configuration.md)：供应商与模型的每个字段。

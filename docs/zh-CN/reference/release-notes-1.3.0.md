---
title: v1.3.0 发布说明
summary: KohakuTerrarium v1.3.0 的最终发布说明。
tags:
  - reference
  - release
  - changelog
---

# KohakuTerrarium v1.3.0 发布说明

发布日期：2026-04-30

v1.3.0 是 KohakuTerrarium 到目前为止最大的一次发布。新的运行时层级进入公开 API，生态瓶之上新增了管理层 Studio，供应商和对话相关的行为更稳了，文档也按最终定下的 v1.3 配置写法更新了一遍。

完整对比：[`v1.2.0...v1.3.0`](https://github.com/Kohaku-Lab/KohakuTerrarium/compare/v1.2.0...v1.3.0)

## 重点

<a id="新的公开层级studio--terrarium--creature"></a>

### 新的公开层级：Studio → 生态瓶 → Creature

框架现在按清晰的三层来写文档、暴露接口：

- **生物**（Creature）：独立的 Agent 运行时，有自己的控制器、工具、子代理、触发器、记忆、插件和输入输出。
- **生态瓶**（Terrarium）：不含 LLM 的引擎，以图的拓扑承载生物。单独一只生物就是只有一只生物的图；团队则是用频道连起来的图。
- **Studio**：引擎之上的管理门面，负责目录、身份、活动中的对话、对话记录的持久化、连接的数据流和编辑器。

主要的导入现在包括：

```python
from kohakuterrarium import Studio, Terrarium, Creature, EngineEvent, EventFilter
```

讲在程序里嵌入 KT 的文档，现在先讲 `Studio`、`Terrarium` 和 `Creature.chat()`；需要自定义输出处理器、直接控制事件时，仍然可以用更底层的 `Agent`。

<a id="统一的-terrarium-引擎"></a>

### 统一的生态瓶引擎

单只生物和多只生物，现在由生态瓶运行时用同一套图引擎处理。

新增和扩展的能力有：

- `Terrarium.with_creature(...)`：只有一只生物的图。
- `Terrarium.from_recipe(...)`：多只生物的配方。
- `Terrarium.resume(...)` / `adopt_session(...)`：接手保存下来的对话记录。
- 运行时改拓扑：热插拔、连接、断开、图的合并与拆分。
- 引擎层面的频道和输出转发（output wiring）。
- 订阅引擎事件：生命周期、文本、活动、频道、拓扑、处理边界、对话分支和错误。

### Studio 管理门面

`kohakuterrarium.studio` 现在是 API、网页界面和嵌入代码共同使用的管理入口。

Studio 的命名空间有：

- `studio.catalog`：扩展包、内置内容、工作区里的生物和模块、模板、内省。
- `studio.identity`：API 密钥、Codex OAuth、LLM 模型配置/后端/默认值、原生工具设置、MCP、界面偏好。
- `studio.sessions`：活动对话的生命周期，每只生物的聊天、控制和状态，拓扑、输出转发、插件、换模型、记忆搜索。
- `studio.persistence`：保存下来的记录的列表、查找、继续、开分支、历史、查看器、产物和导出。
- `studio.attach`：实时聊天、频道观察、日志、轨迹、文件和 PTY 的连接策略。
- `studio.editors`：工作区生物和模块的增删改查、脚手架、校验器、模板、YAML 辅助函数。

### 对话查看器、实时轨迹和持久化的改进

对话记录这一层多了一个功能丰富得多的查看器，持久化也更可靠了：

- 对话概览：汇总轮数、Token、费用、工具调用、错误、压缩、分支和连接进来的 Agent。
- 聊天记录回放，以及事件和轨迹视图。
- 按轮汇总，旧的记录会推算出汇总。
- 导出 Markdown/HTML/JSONL。
- 比较视图和来历视图。
- 供应商生成的文件有了产物访问路由。
- 网页界面里可以实时看轨迹和事件流。
- 修正了子代理的 Token 和费用统计、被取消子代理的用量、子代理各次运行的 Token 分开记录、回放去重和压缩快照回放。
- 事件缓存加了写盘控制，每轮结束时也写盘，进程外的读取方能看到最新的日志。
- 长对话和 Studio 持久化路径上，KVault 扫描不再受默认 10k 个键的限制。

### 原生 Anthropic 供应商

v1.3.0 新增了原生 Anthropic Messages API 供应商，使用官方的 `anthropic` SDK。

值得注意的行为：

- `backend_type: anthropic` 现在是正式的后端类型。
- 内置的 Anthropic 模型配置走原生 Messages API，不再用 Anthropic 的 OpenAI 兼容端点。
- OpenAI 格式的内部消息在供应商这一层转换。
- Anthropic 原生的内容块和 tool-use 块，经 KT 的消息和工具调用记录往返不失真。
- 支持流式文本、思考增量、tool-use 的 JSON 增量、用量统计和提示缓存标记。
- `thinking`、`service_tier`、`top_k`、`top_p`、`stop_sequences`、`tool_choice`、`extra_headers` 等 Anthropic 额外字段可以透传。

### 供应商重试和恢复更可靠

LLM 层现在让各个供应商共用一套重试和恢复机制。

改进包括：

- 共用的 `RetryPolicy`：哪些类别重试、延迟、抖动和最大重试次数都可以配置。
- 错误分类：用户错误、超长、限流、服务端错误、临时传输故障和未知故障。
- OpenAI 兼容供应商、原生 Anthropic 和 Codex OAuth 流式请求都支持重试。
- 遇到不带状态码的 httpx 传输故障、429、全部 5xx，以及 Codex 流被截断（例如 `RemoteProtocolError`）时会重试。
- 某一轮工具输出过大时，紧急丢弃一部分上下文来恢复。
- 流式输出时清理供应商返回内容里的 surrogate 字符。
- 清理发给 OpenAI 的请求，KT 内部的图片元数据不会发出去。

### Notebook 工具

两个新的内置工具支持 Jupyter notebook：

- `notebook_read`
- `notebook_edit`

它们带保护地查看 notebook、按顺序改单元格，支持单元格偏移、指定 ID、几种输出渲染模式、替换/插入/删除、strict/partial/best-effort 策略、限长的 diff，改过的代码单元格默认清空输出。

### 运行时预算插件定型

运行时预算现在全部归一个内置插件 `budget` 管，需要时手动启用。文档和示例已改成 v1.3 的最终写法：

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

以前拆开的几个名字（`budget.ticker`、`budget.alarm`、`budget.gate`）、插件包名 `default-runtime`，以及子代理顶层的预算字段，都不属于 v1.3 的公开 API。插件名仍是 `compact.auto`，内置插件包仍是 `auto-compact`。

### 工具运行时和 MCP 的更新

- `bash` 和 `python` 支持按单次调用设置 `timeout`；`timeout: 0` 表示这一次不使用配置的超时。
- 工具输出的规整统一放在执行器出口处理。
- 文本输出按 UTF-8 字节数限量。
- 多模态工具输出可以安全地写进日志和上下文。
- 原始的图片 data URL 尽量保存成对话产物。
- 原生工具选项的保存和校验更严谨，尤其是私有选项和 `image_gen`。
- MCP 统一支持 stdio、SSE 和 streamable HTTP 传输，还支持连接超时和原生 MCP 工具 schema。

### 前端和网页界面的更新

Vue 网页界面里对话和 Studio 有不少大改进：

- 对话查看器工作区。
- 概览、聊天记录、费用、比较、搜索和轨迹几个标签页。
- 实时事件流的 store/composable。
- 轨迹时间线、筛选、事件行和事件详情。
- 由引擎支撑的对话 API。
- 编辑多模态消息后重新运行，画布按范围区分。
- 重新运行后，聊天分支重新同步。
- 校验原生工具选项。
- 界面文字的语言覆盖更全：英文、简体中文、繁体中文、日文、韩文和德文。

## 兼容性和迁移说明

### Python API

- 新写嵌入代码时，优先用 `Studio`、`Terrarium` 和 `Creature`。
- 需要更底层的控制时，`Agent.from_path(...)` 仍然可用。
- 对引擎里正在运行的生物，要流式拿文本，首选 `Creature.chat(...)`。
- 兼容用的 serving 包装层还在，但新的 API 和网页界面代码应当使用 Studio/Terrarium 的服务。

### Anthropic 模型配置

- `backend_type: anthropic` 选用原生 Anthropic 供应商。
- OpenAI 兼容的供应商继续用 `backend_type: openai`。
- 旧的内联 Anthropic/OpenAI 兼容配置为了兼容仍然照常处理，除非配置成走原生 Anthropic。

### 预算配置

- 运行时预算的行为归插件管。
- 轮数、运行时长和工具调用次数这几项，在 `budget` 插件的 `plugins[].options` 里明确写出。
- `max_iterations` 仍是另一个旧的迭代上限，不属于运行时的 `budget` 插件。

### API 和网页内部实现

- 现有前端客户端用到的公开和旧版 HTTP URL，在需要处保留。
- 路由内部已经改为走目录、身份、对话、持久化和连接这几类服务。
- 直接导入私有 API 路由模块的外部集成，应当改用文档里写明的 HTTP 端点，或 Python 的 `Studio`/`Terrarium` API。

### 对话记录

已有的 `.kohakutr` 记录会受益于改进后的回放、Token 和费用统计、查看器的数据推算、产物处理和长记录扫描。

## 主要修复

- 修复对话事件的写盘问题和长记录的 KVault 扫描。
- 修复子代理的插件 hook 串到父级和子代理共用的工具实例上。
- 修复子代理默认模型占位值的处理：`subagent-default`、`default`、`inherit`、`parent` 现在继承父级的 LLM，不再被当成模型 ID 原样发给供应商。
- 修复 Codex OAuth 流偶发失败：增加了供应商重试处理。
- 修复不带状态码的 httpx 供应商错误的重试分类。
- 修复流式输出遇到 Unicode surrogate 字符时崩溃。
- 修复 Codex 流里 surrogate 字符的清理。
- 修复 KT 内部图片元数据泄漏进 OpenAI 请求体。
- 修复对话查看器里子代理用量的合计。
- 修复回放重复，以及压缩快照没有保留的问题。
- 修复子代理各次运行和被取消运行的 Token 记录。
- 修复输出转发造成的自己触发自己的循环。
- 修复带 root 的生态瓶经引擎运行的问题。
- 修复 `kt serve` 守护进程上报的实际监听端口。
- 修复打包数据：内置子代理的提示词和 Studio 编辑器模板现在会打进 wheel。
- 修复前端分支和重新运行的同步，以及多模态画布的行为。

## 打包和发布流程

- Python 包的元数据版本是 `1.3.0`。
- 前端包的元数据版本是 `1.3.0`。
- 发布流程由 tag 触发：推送 `v1.3.0` 会让 GitHub Actions 构建前端资源、wheel、sdist 和桌面应用产物，发布到 PyPI，并创建 GitHub release。
- 本地 `dist/` 里的产物不作为发布依据。

## 发布前做过的验证

- `ruff check src/ tests/`：通过。
- `black --check src/ tests/`：通过；Black 给出了已知的 Python 3.13 与 3.14 安全检查警告。
- `pytest`：`4012 passed, 13 skipped, 1 warning`。
- `git diff --check`：没有问题。
- `npm run format:check --prefix src/kohakuterrarium-frontend`：通过。
- `npm run build --prefix src/kohakuterrarium-frontend`：通过，带着原有的 Vite chunk 大小和组件名警告。
- `python -m build --wheel`：成功，带着原有的 setuptools license 弃用警告。

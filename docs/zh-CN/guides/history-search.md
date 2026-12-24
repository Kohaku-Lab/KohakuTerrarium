---
title: 历史搜索
summary: 对会话历史做关键字与向量搜索、选择 embedding 供应商，以及常见检索模式。
tags:
 - guides
 - history
 - embedding
---

# 历史搜索

给想要搜索过去会话事件的读者：无论是从 CLI、从 Python，还是让 agent 在执行时自己查。

会话的事件日志，同时也是一个小型的本地知识库。替它建立搜索索引后，你会得到 FTS 关键字搜索（免费、快速）、语意搜索（需要 embedder），以及融合关键字和语义排名的混合搜索。Agent 可以通过内置的 `search_history` 工具查询当前会话的历史。

概念先读：[历史与压缩](../concepts/modules/history-and-compaction.md)、[会话](sessions.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 搜索已保存的会话 | **历史** → **查看** → **搜索** | | `kt search <session> <query>` |
| 创建按意思搜索用的索引 | **历史** → **查看** → **搜索** → **构建嵌入向量** | | `kt embedding <session>` |
| 选择生物用的嵌入模型 | **Studio** → 该生物 → **历史搜索 / 嵌入** | | 生物设置的 `history.embedding` |
| 让生物自己搜索 | 直接请它找；它的工具是 `search_history` | 相同 | |

## 哪些内容可搜索

索引将当前选中分支的用户输入、Trigger 内容、Assistant 文本、工具调用
及非空工具结果投影为可检索 Block。分支选择沿用 Resume 已保存的 Branch
View，未指定时使用主干默认选择。内容准入不依赖 Processing 生命周期，
因此迟到的后台结果和后续同步工具调用同样可以进入索引。非空 Error 与
Output 共同使用已有的索引长度预算。Round/Block 保留为兼容性分组标签，
Source Anchor 用于定位确切物理事件。

搜索会回传 `SearchResult` 记录，包含：

- `content`：命中的文字
- `agent`：由哪只生物产生
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`, `block_num`：兼容性分组标签，不是精确事件定位符
- `score`：命中品质
- `ts`：时间戳记

## Embedding 供应商

共有三种供应商，选一个符合你环境的：

| Provider | 需要什么 | 说明 |
|---|---|---|
| `model2vec` | 不需要 torch、纯 NumPy | 极快，安装最精简。对接近关键字的检索品质不错，但长文本语意搜索较弱。 |
| `sentence-transformer` | `torch` | 较慢，但语意品质强很多。也适合 GPU。 |
| `api` | 网路 + API key | 兼容 OpenAI 的远端 embedder。品质最好，但按次计费。 |
| `auto`（默认） | （无） | `model2vec`，它随 KT 一起安装；没有它就用 `sentence-transformer`，两者都没有就只用关键字。不会用到付费服务。 |

预设模型名称。每个名称属于一个 provider，provider 没有的名称会出错：

- `model2vec`：`@tiny`（约 2 MB）、`@base`（8 MB）、`@retrieval`（为搜索而做）、`@best`、
  `@multilingual`（101 种语言）、`@multilingual-best`（51 种语言，没有选择时用它）、`@science`（论文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（没有选择时用它）、`@nomic`、`@gemma`、
  `@multilingual`（70 多种语言）。
- `api`：服务自己的模型名称；没有选择时用 `text-embedding-3-small`。

你也可以直接传入 Hugging Face 路径。

## 建立索引

```bash
kt embedding "fix the login"
```

指定明确选项：

```bash
kt embedding "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

`--dimensions` 是 Matryoshka truncation：如果模型支持，可用它在执行时直接缩小向量维度。

增量建立：再次执行 `kt embedding` 时，只会索引新增事件。

向量写在会话文件里。旧格式的会话会先转换，旧文件保持原样。普通搜索已保存的会话时
不会写入会话文件，索引是会话旁边 `.kt-search` 里单独的文件。

## 重建 Session 的搜索索引

先关闭使用该 Session 的**全部读写进程**，包括外部进程。
对整个 Session 执行重建，不需要逐个指定 Agent：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

若存在旧向量，必须通过参数或交互提示明确选择：重新计算 Embedding
（可能下载模型或产生 API 费用），或者舍弃旧向量，直到重新建立向量索引
前禁用语义检索。没有向量时默认仅重建 FTS，并保留 Embedding 设置。

重建恢复物理事件定位信息，以及旧投影规则遗漏的内容。它沿用当前选中
分支，因此旧全分支索引的检索范围可能缩小。不会修改原始事件、ancestry
或外部 artifacts。缺失已索引来源、不可读事件及不支持的归档格式会在
替换索引前被拒绝。

命令先创建经过验证的 SQLite 逻辑备份，保留旧索引和已提交的 WAL 数据。
重建在原数据库内进行。若索引更新开始后维护失败，索引与 Embedding
配置可能处于不一致状态。**保持 Session 停止，直至重建成功或恢复备份。**
Resume 和普通搜索不保证检测或修复部分重建的索引。即使进程中断而未能
输出错误提示，也应遵守这一要求。保留备份，不要手动删除 WAL/SHM 文件。

普通搜索不需要这些步骤。旧版本的索引会在第一次搜索时自动替换：先从事件
建立新索引，再在后台移除旧索引。旧文字的空间会用于新数据，但文件不会自行
变小，旧向量的部分空间也仍被占用；重建会全部收回。切换分支不需要改动索引。

## 从 CLI 搜索

```bash
kt search "fix the login" "auth bug"                # auto 模式（若已有向量则 hybrid，否则 fts）
kt search "fix the login" "auth bug" --mode fts     # 仅关键字
kt search "fix the login" "auth bug" --mode semantic
kt search "fix the login" "auth bug" --mode hybrid
kt search "fix the login" "auth bug" --agent swe -k 5
kt search "fix the login" "auth bug" --type tool_result --tool bash
```

模式：

- **`fts`**：在 FTS5 上跑 BM25。不需要 embedding。最快。先列出包含所有词的区块，再列出包含部分词的区块；引号让词保持相连。中日韩句子的一部分也能命中。
- **`semantic`**：纯向量相似度。需要索引。适合同义改写。
- **`hybrid`**：融合关键字和向量检索的排名（Reciprocal Rank Fusion）。
- **`auto`**：自动选择该会话支持的最完整模式。

`-k` 用来限制结果数量。`--agent` 可把搜索范围限制在生态瓶会话中的单一生物，`--type`（可重复）限制事件类型，`--tool` 限制为某个工具的调用与结果。

## 从 agent 搜索

内置的 `search_history` 工具，把同一套搜索引擎暴露给 controller：

```yaml
# creatures/my-agent/config.yaml
tools:
  - read
  - write
  - search_history
history:
  embedding:
    provider: model2vec
    model: "@base"
```

当 LLM 调用 `search_history` 时，工具会对 *目前* 会话的索引执行搜索。Agent 不需要额外搭 RAG 架构，就能查出自己（或队友）在前几轮说过什么。

`search_memory` 是这个工具的旧名。使用旧名的配置、权限列表和已录制的会话都
继续有效；模型只会看到新名称。

搜索最多等待索引 30 秒，然后用已索引的部分回答并说明比例。索引在后台继续，
搜索被取消时也一样，重启后从中断处接着做。`fts` 从不加载模型。模型失败或太慢时，`auto` 和
`hybrid` 改用关键字并说明；明确指定 `semantic` 时则返回错误，网页上的搜索则改用关键字并附上
`warning`。还在运行的模型调用不会重复：在它结束之前，后面的搜索都用关键字。

工具参数（形状；实际语法取决于你的 `tool_format`，下面以 bracket 格式示范）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每个命中都显示在前后事件之间（`before` 和 `after`，默认各 1 个，最多 10 个）；`k` 默认 5，最多 50。工具调用或
结果只占一行：工具、主要参数、状态、长度和命中的文字；`full` 显示全部。
`types`、`tool` 和 `rounds`（`7`、`5-9`、`5-`、`-9`）缩小搜索范围，并先于排名生效。

### 从检索结果展开上下文

将返回的 Anchor 传给 `search_history(anchor=..., before=3, after=3)`。
使用相邻事件返回的 Anchor 继续导航；长事件则使用同一 Anchor、scope
和返回的 `next_offset` 分页读取。

- `scope="selected"`（默认）：沿 Anchor 保存的分支视图读取。跳过归属
  未知的相邻事件；中心事件归属未知时需使用 raw。
- `scope="raw"`：读取同一 Agent 的物理相邻事件，包括其他分支，并显示
  已记录的 Turn/Branch 坐标。普通检索仍只使用选中分支索引。

先前的搜索及其结果不会成为命中。只搜索了部分历史时会有提示。

如果你要对 *外部* 数据源做 RAG，请自己做一个 custom tool，或做一个会调用向量数据库的 [插件指南](plugins.md)。

## 在生物里设置历史搜索

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api、auto
    model: "@retrieval"      # preset 或 HF 路径
```

写在 `memory:` 下的 `embedding` 是这些设置的旧位置，读法相同。

实时搜索会按需刷新当前 Agent 的索引；FTS 不需要 Embedding Provider。

## 用程式检查

```python
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.source_events import sourced_events

store = SessionStore("~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr")
index = HistoryIndex(store.path, store=store)

index.index_events("swe", sourced_events(store, "swe"))
results = index.search("refactor", mode="fts", k=5)
for r in results:
    print(r.agent, r.source_ref, r.content[:120])

index.close()
store.close()
```

## 疑难排解

- **`No vectors in index`**。 你用了 `--mode semantic`，但还没先执行 `kt embedding`。请先建立索引，或改用 `--mode fts`。
- **`kt embedding` 很慢**。 `sentence-transformer` 默认是 CPU-bound。请安装支持 CUDA 的 torch，或改用 `model2vec`。
- **Provider 安装失败**。 `kt embedding --provider model2vec` 没有 native 依赖，在哪里都能跑。`sentence-transformer` 需要 `torch`；`api` 只需要兼容 OpenAI 的地址与密钥（`base_url`、`api_key_env`）。
- **Hybrid 模式结果噪声很多**。 把 `-k` 调低；如果查询很多改写语句，偏向用 `semantic` 而不是 `hybrid`；如果查的是精确片语，偏向用 `fts`。
- **缺少命中**。查看是否提示索引尚未完成，并检查选中的分支：不会搜索其他分支。工具结果只搜索前 50,000 个字符。

## 延伸阅读

- [生物的记忆](../concepts/modules/history-and-compaction.md#生物的记忆)：生物自己保存的笔记，不需要搜索。
- [会话](sessions.md)：历史搜索建立在 `.kohakutr` 格式之上。
- [插件指南](plugins.md)：seamless-memory 插件模式（`pre_llm_call` 检索）。
- [参考 / CLI](../reference/cli.md)：`kt embedding`、`kt search`、`kt history rebuild` 的旗标。
- [概念 / 历史与压缩](../concepts/modules/history-and-compaction.md)：背后的设计理由。

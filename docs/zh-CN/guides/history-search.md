---
title: 历史搜索
summary: 按词或按语义，找回任何对话里说过的话：在页面上、在命令行里，或者让生物自己找。
tags:
  - guides
  - history
  - embedding
---

# 历史搜索

“上周那个文件叫什么来着？”对话里说过的、做过的，都能搜。

- **所有对话**：**历史** 页上的搜索，或者 `Ctrl+K`。能搜标题、摘要，以及你和生物说过的话。
- **一个对话里**：**历史** → **查看** → [**搜索**](inspector.md#find)。工具返回的内容也能搜到，还能按语义搜。
- **让生物找**：直接问它。它的工具 `search_history` 能找回压缩之前说过的话，它自己的和队友的都行。

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="在历史里搜“3 a.m.”：按说过的话找到那个对话，旁边有查看和继续" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="在历史里搜“3 a.m.”：按说过的话找到那个对话，旁边有查看和继续" width="536">

按词搜马上就能用。按语义搜要用一个小模型建索引，KT 自带。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 搜索存下的对话 | **历史** → **查看** → **搜索** | | `kt history search <session> <query>` |
| 建按语义搜索用的索引 | **历史** → **查看** → **搜索** → **建立向量索引** | | `kt history index <session>` |
| 给生物选 embedding 模型 | **Studio** → 该生物 → **更多设置** → **找以前说过的话** | | 它配置里的 `history.embedding` |
| 让生物自己搜 | 直接让它找；它用的工具是 `search_history` | 相同 | |

<a id="从-cli-搜索"></a>

## 在命令行搜索

```bash
kt history search "fix the login" "auth bug"                # auto mode (hybrid if vectors exist, else fts)
kt history search "fix the login" "auth bug" --mode fts     # keyword only
kt history search "fix the login" "auth bug" --mode semantic
kt history search "fix the login" "auth bug" --mode hybrid
kt history search "fix the login" "auth bug" --agent swe -k 5
kt history search "fix the login" "auth bug" --type tool_result --tool bash
```

几种模式：

- **`fts`**：FTS5 上的 BM25，不需要向量，最快。包含全部词的区块排在前面，然后是只含部分词的；引号把几个词绑在一起。中文、日文、韩文句子里的一部分也能匹配。
- **`semantic`**：纯向量相似度，需要索引。适合找换了说法的内容。
- **`hybrid`**：用倒数排名融合把关键词排名和语义排名合起来。
- **`auto`**：自动选这个对话支持的最强模式。

`-k` 限制结果条数（默认 10）。`--agent` 在生态瓶对话里只看某一只生物，`--type`（可重复）限定事件类型，`--tool` 限定某个工具的调用和结果。

<a id="从-agent-搜索"></a>

## 让 Agent 自己搜

内置工具 `search_history` 把同一套引擎交给控制器：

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

LLM 调用 `search_history` 时，工具在**当前**对话的索引上搜。Agent 不用另搭 RAG，就能查到自己（或队友）前几轮说过什么。

`search_memory` 是这个工具以前的名字。还在用旧名字的配置、权限列表和记录下来的对话照常可用；给模型看的只有新名字。

实时搜索时，模型加载和编码不占对话的存储线程，所以 embedding 卡住也不妨碍读历史、写事件或关闭团队。`fts` 从不加载、也不调用 embedding 模型。模型操作失败或太慢时，`auto` 和 `hybrid` 改用关键词回答，工具结果里会说明；明确指定 `semantic` 的工具调用则返回错误。Studio 的实时搜索适配层会从 semantic 退回 FTS，并带一个 `warning` 字段，页面把它显示在结果上方：这次只按文字搜，以及原因。

一次搜索最多等索引 30 秒，然后用已经索引好的部分回答，并说明覆盖了多少。索引在后台继续建（搜索被取消时也一样），重启后从中断处接着做。还在跑的模型调用绝不重复发起：在它结束之前，后面的搜索都走关键词。关键词索引和向量索引各记各的进度。

工具参数（结构如此，具体写法取决于你的 `tool_format`，这里用 bracket）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每条命中都连同前后相邻的内容显示（`before` 和 `after`，默认各 1，最多 10）；`k` 默认 5，最多 50。一次工具调用或结果占一行：工具、主要参数、状态、大小和匹配到的文字；`full` 显示全部。`types`、`tool` 和 `rounds`（`7`、`5-9`、`5-`、`-9`）缩小搜索范围，在排名之前生效。

### 从一条结果往前后看

把返回的 anchor（一个不透明标识）传给 `search_history(anchor=..., before=3, after=3)`。顺着相邻的 anchor 可以一条条走过事件；很长的事件，用同一个 anchor 和同样的范围，配上返回的 `next_offset` 接着读。

- `scope="selected"`（默认）：沿着 anchor 固定的分支视图走。谱系未知的相邻事件会跳过；如果焦点事件本身谱系未知，必须用 raw。
- `scope="raw"`：读同一个 Agent 物理上相邻的事件，包括其他分支，并附上记录的轮次和分支坐标。按查询词搜索时仍然只搜选中的那条谱系。

以前做过的搜索和它们的结果从不算命中。搜索只覆盖了部分历史时会有提示。

要对**外部**资料做 RAG，就自己写一个工具或[插件](plugins.md)去调你的向量库。

<a id="embedding-供应商"></a>

## Embedding 供应商

三种供应商，按你的环境选：

| 供应商 | 需要什么 | 说明 |
|---|---|---|
| `model2vec` | 不用 torch，纯 NumPy | 极快，安装最小。用词相近的检索效果不错，长文本的语义匹配弱一些。 |
| `sentence-transformer` | `torch` | 慢一些，语义质量强得多。适合跑在 GPU 上。 |
| `api` | 网络 + API 密钥 | 远程 embedding 服务，用兼容 OpenAI 的接口地址。质量最好，按调用付费。 |
| `auto`（默认） | （无） | 用随 KT 一起安装的 `model2vec`；没有它就用 `sentence-transformer`，两个都没有就只按关键词搜。绝不会用付费服务。 |

预设的模型名如下。每个名字只属于一个供应商，写了供应商没有的名字会报错：

- `model2vec`：`@tiny`（约 2 MB）、`@base`（8 MB）、`@retrieval`（为搜索做的）、`@best`、`@multilingual`（101 种语言）、`@multilingual-best`（51 种语言，什么都没选时用它）、`@science`（论文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（什么都没选时用它）、`@nomic`、`@gemma`、`@multilingual`（70 多种语言）。
- `api`：服务那边给模型起的名字；什么都没选时用 `text-embedding-3-small`。

也可以直接写 Hugging Face 上的模型路径。

## 建索引

```bash
kt history index "fix the login"
```

带上参数：

```bash
kt history index "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

`--dimensions` 是 Matryoshka 截断；模型支持时，用它临时缩短向量。

索引是增量的：再运行一次 `kt history index`，只处理新事件。

建索引和搜索都不往对话的记录文件里写，对话正在运行时也一样：索引是对话文件旁边 `.kt-search` 里单独的文件。旧格式的对话不会为此转换；之后它在新文件里继续时，索引照样保留。旧版本写进对话文件的向量会接着用。

## 在生物里配置搜索

```yaml
history:
  embedding:
    provider: model2vec       # or sentence-transformer, api, auto
    model: "@retrieval"       # preset or HF path
```

这组设置以前写在 `memory:` 下的 `embedding` 里，那样写照样读得到。

实时搜索会按需更新当前 Agent 的索引；FTS 不需要 embedding 供应商。

<a id="哪些内容可搜索"></a>

## 能搜到什么

索引里是当前选中分支上的这些内容，每一项是一个可搜索的区块：用户输入、触发器内容、助手的文字、工具调用和非空的工具结果。它看到的持久化分支视图和继续对话时一样（或默认的历史选择）。内容进不进索引，和 Agent 是不是正在处理无关：迟到的后台结果、同步的后续调用也会索引。内容不同的错误和输出共用原有的索引文本额度。轮次和区块编号只是为兼容保留的分组信息；要定位到某个实际事件，靠 source anchor。

搜索返回 `SearchResult` 记录：

- `content`：匹配到的文本
- `agent`：哪只生物产生的
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`、`block_num`：兼容用的分组编号，不能精确定位事件
- `score`：匹配程度
- `ts`：时间戳

## 重建对话的搜索索引

先关掉这个对话的**所有**读取方和写入方，包括外部进程。重建的对象是整个对话，不是单只生物：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

已经有向量时，你必须明确选一个（或在交互提示里回答）：重新计算 embedding（可能要下载模型或产生 API 费用），或者丢掉旧向量，在重新建好之前不能做语义检索。没有向量时，默认只重建 FTS，embedding 偏好设置保持不变。

重建会恢复事件的实际来源引用，以及旧的投影规则跳过的内容。它按当前选中的分支视图来，所以原先覆盖所有分支的旧索引可能会变小。它不改原始事件、分支谱系和外部文件。如果来源命名空间缺失、有读不出来的事件，或归档格式不支持，会在替换索引之前就拒绝执行。

重建前会做一份经过校验的 SQLite 逻辑备份，里面包含原来的索引和已提交的 WAL 数据；对话旁边的索引会复制成紧挨着它的 `.search` 文件。重建直接在现有数据库上更新。旧格式的对话先做转换：原文件保持不变、当作备份，命令会给出新文件的名字。更新开始之后维护失败的话，索引和 embedding 配置可能对不上。**在重建成功或恢复备份之前，不要打开这个对话。** 继续对话和普通搜索不一定能发现或修好重建到一半的索引。命令被中断到来不及报错时也是如此。备份要留好，WAL/SHM 文件不要手动删。

日常搜索用不着这些。第一次搜索会自动在对话旁边建索引。早期版本写进对话文件的索引还留在里面占地方，重建能把空间收回来。切换分支不需要动索引。

<a id="用程式检查"></a>

## 在 Python 里搜索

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

## 故障排查

- **`No vectors in index`。** 没运行过 `kt history index` 就用了 `--mode semantic`。先建索引，或改用 `--mode fts`。
- **`kt history index` 很慢。** `sentence-transformer` 默认跑在 CPU 上。装带 CUDA 的 torch，或换成 `model2vec`。
- **供应商装不上。** `kt history index --provider model2vec` 没有原生依赖，哪里都能跑。`sentence-transformer` 需要 `torch`；`api` 只需要一个兼容 OpenAI 的接口地址和密钥（`base_url`、`api_key_env`）。
- **`hybrid` 模式结果很杂。** 调小 `-k`；查询里换说法多就用 `semantic` 代替 `hybrid`，找原话就用 `fts`。
- **该有的结果没有。** 看看有没有索引还没建完的提示，再检查当前选中的分支：别的分支不搜。工具结果只搜前 50,000 个字符。

## 延伸阅读

- [生物的记忆](../concepts/modules/history-and-compaction.md#生物的记忆)：生物自己记下的笔记，用它们不需要搜索。
- [对话与继续](sessions.md)：被搜索的 `.kohakutr` 记录文件。
- [插件](plugins.md)：无感记忆插件的写法（在 `pre_llm_call` 里检索）。
- [命令行参考](../reference/cli.md)：`kt history index`、`kt history search` 和 `kt history rebuild` 的参数。
- [概念：历史与压缩](../concepts/modules/history-and-compaction.md)：为什么这样设计。

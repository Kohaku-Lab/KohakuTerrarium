---
title: 历史搜索
summary: 用关键字或意思搜索以前的对话：在网页、命令行、Python，或让生物自己找。
tags:
 - guides
 - history
 - embedding
---

# 历史搜索

这一页说明怎么搜索以前的对话：在网页、命令行、Python 里，或让生物自己找。

会话里说过和做过的事都可以搜索。用关键字搜索不需要设置，又快又免费；用意思搜索要先创建嵌入向量；也可以两种一起用。生物用内置的 `search_history` 工具搜索它自己这个会话。

相关的概念：[历史与压缩](../concepts/modules/history-and-compaction.md)、[会话](sessions.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 搜索已保存的会话 | **历史** → **查看** → **搜索** | | `kt search <session> <query>` |
| 创建按意思搜索用的索引 | **历史** → **查看** → **搜索** → **建立向量索引** | | `kt embedding <session>` |
| 选择生物用的嵌入模型 | **Studio** → 该生物 → **记得什么** → **历史搜索 / 向量索引** | | 生物设置的 `history.embedding` |
| 让生物自己搜索 | 直接请它找；它的工具是 `search_history` | 相同 | |

<a id="哪些内容可搜索"></a>

## 搜索得到什么

目前这个分支里的这些内容：你说的话、AI 的回答、工具调用和结果、触发器的内容、子代理的任务和输出、频道里的话。每一项是一个“区块”，依轮次分组。

每个结果（`SearchResult`）有：

- `content`：找到的文字
- `agent`：哪只生物的
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`、`block_num`：在会话里的位置
- `score`：有多符合
- `ts`：时间

<a id="embedding-供应商"></a>

## 嵌入向量从哪里来

有三种，选适合你的：

| 供应商 | 需要什么 | 说明 |
|---|---|---|
| `model2vec` | 只要 NumPy | 非常快，也最容易安装。适合用词相近的搜索，很长的文字比较弱。 |
| `sentence-transformer` | `torch` | 比较慢，但更懂意思，也能用 GPU。 |
| `api` | 网络和密钥 | 用兼容 OpenAI 的在线服务。最准，但每次都要付费。 |
| `auto`（默认） |（无）| 用随 KT 安装的 `model2vec`；没有就用 `sentence-transformer`，都没有就只用关键字。不会用到付费服务。 |

可以用的简短模型名称如下。供应商没有的名称会出错：

- `model2vec`：`@tiny`（约 2 MB）、`@base`（8 MB）、`@retrieval`（为搜索而做）、`@best`、
  `@multilingual`（101 种语言）、`@multilingual-best`（51 种语言，没有选择时用它）、`@science`（论文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（没有选择时用它）、`@nomic`、`@gemma`、
  `@multilingual`（70 多种语言）。
- `api`：服务自己的模型名称；没有选择时用 `text-embedding-3-small`。

也可以写 Hugging Face 上的模型路径。

## 建立索引

```bash
kt embedding "fix the login"
```

自己选择：

```bash
kt embedding "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

有些模型可以用 `--dimensions` 把向量缩短，索引就会比较小。

再运行一次 `kt embedding` 时，只处理新的内容。

建立向量和搜索都不会写入会话文件，会话运行中也一样：索引是会话旁边 `.kt-search` 里
单独的文件。旧格式的会话不会因此转换，在新文件里继续后也沿用同一个索引。旧版写在会话
文件里的向量会被沿用。

## 重建 Session 的搜索索引

先关掉所有正在用这个会话的程序。重建的是整个会话，不能只重建一只生物：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

已经有向量时，它会问你（或用参数指定）：重新计算，可能要下载模型或付费；或丢掉旧的，重新创建之前不能用意思搜索。没有向量时，只重建关键字索引，嵌入的设置会留着。

重建之后，结果的位置会正确，以前漏掉的内容也找得到。它只包含目前的分支，所以可能比旧的索引小。对话、分支和文件都不会变。会话读不出来或格式不支持时，会在动到索引之前就停下。

它会先备份并检查，再重建。旧格式的会话会先转换：旧文件保持原样，就是备份，之后用新文件，命令会说出它的名字。如果中途失败，**在重建成功或还原备份之前，不要打开这个会话**：索引可能只做了一半，打开和搜索时不一定看得出来。程序中途被关掉时也一样。请留着备份，不要自己删除 WAL 和 SHM 文件。

平常不需要重建。第一次搜索会自动在会话旁边创建索引。旧版写在会话文件里的索引会留着，也会占空间；重建才会收回。切换分支不需要动索引。

<a id="从-cli-搜索"></a>

## 在命令行搜索

```bash
kt search "fix the login" "auth bug"                # 自动选择（有向量时两种一起用，否则用关键字）
kt search "fix the login" "auth bug" --mode fts     # 只用关键字
kt search "fix the login" "auth bug" --mode semantic
kt search "fix the login" "auth bug" --mode hybrid
kt search "fix the login" "auth bug" --agent swe -k 5
kt search "fix the login" "auth bug" --type tool_result --tool bash
```

搜索方式：

- **`fts`**：关键字，最快，不需要向量。每个词都有的排前面，只有一部分的排后面。用引号让几个词连在一起。中日韩文字可以只写句子的一部分。
- **`semantic`**：依意思搜索，需要先创建向量。适合换了说法的内容。
- **`hybrid`**：两种一起用，合并排名。
- **`auto`**：能用什么就用什么。

`-k` 设置最多几个结果。`--agent` 只搜索一只生物，`--type`（可以写好几次）只搜索某种事件，`--tool` 只搜索某个工具的调用和结果。

<a id="从-agent-搜索"></a>

## 让生物自己搜索

内置的工具 `search_history` 用的是同一套搜索：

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

生物用它搜索**现在这个**会话，找出自己或队友以前说过什么，不需要另外架设什么。

`search_memory` 是它的旧名称。用旧名称写的设置、权限和以前的会话都还能用；模型只看得到新的名称。

索引还没做完时，搜索最多等 30 秒，然后先用做好的部分回答，并说明做了多少。其余的在后台继续做，重新启动后从中断的地方接着做。`fts` 从来不用加载模型。模型失败或太慢时，`auto` 和 `hybrid` 改用关键字并说明；指定 `semantic` 时会返回错误，网页上则改用关键字，并附上 `warning`。

工具的参数（实际写法看 `tool_format`，这里用 bracket 格式）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每个结果会连同前后的事件一起显示（`before` 和 `after`，默认各 1 个，最多 10 个）；`k` 默认 5，最多 50。工具调用和结果只占一行：工具、主要参数、状态、长度和找到的文字；`full` 显示全部。`types`、`tool` 和 `rounds`（`7`、`5-9`、`5-`、`-9`）缩小搜索的范围。

### 从检索结果展开上下文

把结果里的 anchor 交给 `search_history(anchor=..., before=3, after=3)`，就能看前后的内容。再用旁边事件的 anchor 继续往前或往后；很长的事件用同一个 anchor 和返回的 `next_offset` 分段读。

- `scope="selected"`（默认）：沿着那个结果所在的分支。
- `scope="raw"`：依实际发生的顺序，其他分支也包括在内。

以前搜索的动作和结果不会出现在结果里。只搜索了一部分时会说明。

要搜索会话以外的数据，请自己写一个工具，或写一个会查数据库的[插件](plugins.md)。

## 在生物里设置历史搜索

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api、auto
    model: "@retrieval"      # 上面的简短名称，或 Hugging Face 路径
```

以前写在 `memory:` 下面的 `embedding` 也还能用。

搜索时会顺便更新这只生物的索引；用关键字搜索不需要嵌入模型。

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

## 疑难排解

- **`No vectors in index`。** 你用了 `--mode semantic`，但还没有创建向量。先运行 `kt embedding`，或改用 `--mode fts`。
- **`kt embedding` 很慢。** `sentence-transformer` 默认用 CPU。安装支持 CUDA 的 torch，或改用 `model2vec`。
- **装不起来。** `model2vec` 在哪里都能用。`sentence-transformer` 需要 `torch`；`api` 只需要服务的地址和密钥（`base_url`、`api_key_env`）。
- **`hybrid` 的结果太杂。** 把 `-k` 调小；要找换了说法的内容用 `semantic`，要找一字不差的用 `fts`。
- **该有的找不到。** 看看有没有提示索引还没做完，也确认是不是在别的分支：搜索只看目前的分支。工具结果只搜索前 50,000 个字。

## 延伸阅读

- [生物的记忆](../concepts/modules/history-and-compaction.md#生物的记忆)：生物自己记下的东西，不需要搜索。
- [会话](sessions.md)：对话存在哪里、怎么恢复。
- [插件](plugins.md)：在每次调用模型之前自动查数据（`pre_llm_call`）。
- [命令行参考](../reference/cli.md)：`kt embedding`、`kt search`、`kt history rebuild` 的选项。
- [概念：历史与压缩](../concepts/modules/history-and-compaction.md)：为什么这样设计。

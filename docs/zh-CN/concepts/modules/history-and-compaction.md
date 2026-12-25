---
title: 历史与压缩
summary: 会话保存如何同时成为可搜索的历史，以及非阻塞压缩如何把上下文维持在预算内。
tags:
  - concepts
  - history
  - compaction
---

# 历史与压缩

## 它是什么

这里其实是两个彼此相关的系统：

- **历史**。 `.kohakutr` 会话档同时扮演运行时持久化与可搜索知识库。
  每个事件都会建立索引，用于全文搜索（FTS5），也可选择建立向量搜索。
  Agent 可以通过 `search_history` 工具，从内部查询这些内容。
- **压缩**。 长时间执行的生物终究会撑爆上下文窗口。自动压缩会在背景
  摘要旧轮次，而且不会暂停控制器，因此 Agent 能一边继续工作，一边把
  过去内容压缩得更精简。

这其实是同一个问题的两面：*我们要怎么处理生物累积下来的历史？*

## 为什么它存在

### 历史

多数 Agent 框架把历史当成暂时性的东西：它只服务当前的 LLM 调用，
也许会为了“恢复”而持久化，其余情况下就消失了。这会丢掉大量信号。
同一份事件记录其实可以同时支持：

- `kt resume`（在工作中途重建 Agent）、
- `kt search`（让人类查看发生过什么）、
- Agent 对自己历史做 RAG（`search_history`）。

一个保存，三个消费者。

### 压缩

上下文窗口虽然持续变大，但永远追不上需求增长。没有压缩的话，跑了几小时
的生物最后一定会撞墙。天真的压缩方式会在摘要期间直接暂停 Agent：在
Agent 框架里，这等于“控制器卡住，等待 50k Token 被浓缩成 2k”。
对 ambient Agents 来说，这是不能接受的。

非阻塞压缩会在背景 task 里完成摘要，并在一轮与下一轮之间以原子方式把结果
接回去。控制器本身不会停下来。

## 我们怎么定义它

### 会话储存的形状

`.kohakutr` 是一个 SQLite 文件（通过 KohakuVault），里面有以下数据表：

- `meta`：会话中继数据、快照、配置
- `events`：append-only 事件日志
- `state`：记忆的笔记、计数器、每个 Agent 的状态
- `channels`：消息历史
- `messages`：供快速恢复使用的最新快照，切成共用的段
- `sub-agents`：子代理的对话快照
- `jobs`：工具 / 子代理执行记录

事件的搜索索引是会话旁边 `.kt-search` 里单独的文件：文字部分由第一次搜索建立，向量在
建立 embeddings 时才有。

### 压缩契约

生物有一个 `compact` 配置区块，包含：`enabled`、`max_tokens`
（或自动推导）、`threshold`（到达多少预算百分比时开始压缩）、
`target`（压缩后降到多少百分比）、`keep_recent_turns`
（永不摘要的活跃区），以及可选的 `compact_model`
（由谁摘要；没有写时用设置里的压缩模型，再没有就用生物自己的模型）。

每一轮结束时，如果 `prompt_tokens >= threshold * max_tokens`，
compact manager 就会启动一个背景 task。`at_most` 是一个 Token 数，可以让它
比窗口的这个比例更早开始。如果压缩后剩下的仍超过 `at_most` 的三分之二，
要等上下文再长一半才会有下一次。

每次请求之前，compact manager 还会检查上下文是否放得进 `max_tokens`。
编辑、重跑、切换分支、恢复或换用窗口更小的模型之后，重建的历史可能比
上次测得的提示词更大；这时会先压缩，请求等摘要完成后再发出。如果系统
提示词、固定内容和最新的用户消息本身就超过窗口，请求会原样发出，由
供应商的溢出恢复处理。`enabled: false` 也会关闭这项检查。

每次派出的压缩都有一个结束事件，还没开始就取消的也有。`compact_complete` 表示内存里已经
换上摘要；存档在它之后，可能还没写完。取消、重试与轮次编号见
[取消与结束事件](../impl-notes/non-blocking-compaction.md)。

### 生物的记忆

摘要会漏掉细节，所以必须一字不差的东西由生物自己写下来：`memory` 工具保存有名字的短笔记，每次压缩之后笔记原文跟在摘要后面。大约 2,000 Token 以内的笔记整份回来，新的在前；太长的一条只回开头，其余列出名字与第一行，用 `read` 取得全文。每条会标明是几轮前写的、几轮前改的，也会告诉生物：摘要或消息里有更晚的改变时，以更晚的为准。

同一份笔记你可以在网页的“记忆”面板、`ktui` 的工作页或用 `/memory` 查看、修改、删除。你改了什么，生物在下一次请求时会知道；它要改的笔记若已经被别人改过，会先看到新内容，再接受它的修改。

每次修改都是记录里的一个事件，带着轮次与分支：回到较早的分支，笔记也回到当时的样子。配置写 `memory: false` 就不带这个工具。

笔记出错，常常是改了一条、漏了另一条。每次修改之后，KT 会指出还有哪些笔记写着刚被换掉的内容（名字、带单位的数字、路径）：生物改的就告诉生物，你改的就告诉你。生物读一条笔记时，也会看到它有多旧。

笔记以前写的内容还找得到。“记忆”面板的“以前的内容”会显示它，并标出已经不在的行，也会列出已删除的笔记；`ktui` 在笔记菜单里，指令是 `/memory before <name>` 与 `/memory back <name>`。会话与团队笔记的旧内容来自事件记录；保留的笔记则在文件旁的隐藏文件夹 `.earlier` 留最近 20 份，可能含有密钥的内容不留。删掉这个文件夹就全部忘记。

笔记属于它的会话，除非被**保留**：保留的笔记以后的会话也有，适合手上的工作结束后仍然成立的事。生物用 `where: kept` 保留；你可以按“记忆”面板的书签、用 `ktui` 的笔记菜单，或输入 `/memory keep <name>`。保留的笔记是 KT 文件夹里的 Markdown 文件，默认每个项目一个文件夹（`~/.kohakuterrarium/memory/projects/`），开启账号时每个账号各有一份。`memory: {folder: creature}` 让它们改为跟着生物走遍所有项目；写路径则用你自己的文件夹。“记忆”面板会写出文件夹在哪里，这些文件可以自己打开、编辑、复制或删除。

- 保留的笔记在会话开始时与每次摘要之后出现，排在会话自己的笔记后面，最多占一半空间。你写的在前，其次是最新的，太长的让给短的；其余列出第一行与最后修改的日期，用 `read` 加上 `find` 可以在全部笔记里找字。
- 生物写下一条保留的笔记后，会被告知哪些笔记讲同一件事，好让它改掉或删掉过时的。
- 项目的文件夹改名后，笔记还在旧名字下面。新的还没有笔记时，“记忆”面板与 `/memory` 会提出来，`/memory from <project>` 就接过来用。
- 大于 1 MB 或不是文本的文件不会读，面板会写出是哪个。
- 另一个会话或你改了保留的笔记时，运行中的生物会在下一次请求得知。
- 没有人能盖掉自己没看过的内容：两个会话改同一条笔记时，后到的会先看到前一个写了什么，再决定怎么写。
- 保留的笔记不跟随分支。重新生成回答时，旧回答保留的笔记还在，新的回答会被告知。

同一个图里有其他生物时，生物也可以把笔记分享给**团队**：用 `where: team`、“记忆”面板的按钮、`ktui` 的笔记菜单，或 `/memory share <name>`。这个图里的每只生物都能读、能改，与是不是特权节点无关；没有分享的笔记只属于自己的生物。图里只有一只生物时，它看不到这个选项。

- 团队笔记存在这个图的会话里，不跟随分支。
- 有改动时，其他生物在下一次请求会读到一行“谁改了哪一条”，不附内容，也不会被唤醒。要它马上做事，请用频道发消息。
- 两只生物改同一条笔记时，后到的会先看到新的内容。
- 两个图合并时全部保留；同名但内容不同的，较晚写的改名，例如 `api` 变成 `api-2`，知道它的生物会被告知。分开时两边各有一份。
- 跨多台机器的图，每台都有相同的笔记。离线的机器回来时，两边会补上彼此的改动。

## 我们怎么实现它

- `session/store/`：以 KohakuVault 为后端的持久化保存。
- `session/output/output.py`：负责写入事件的 output consumer。
- `session/resume/resume.py`：把数据重播进新建好的 Agent。
- `session/search/index.py`：FTS5 查询与向量搜索。
- `session/search/embedding.py`：model2vec / sentence-transformer / API
  供应商的 embeddings。
- `core/memory/`：记忆的笔记、它们怎么回来，以及有改动时怎么告诉模型；`core/slips/` 与
  `core/conversation/slips.py` 放置只有模型读得到的文字。
- `core/compact/manager.py`：使用 atomic-splice 技巧的 `CompactManager`。
  见 [非阻塞压缩](../impl-notes/non-blocking-compaction.md)。

Embedding provider（`kt embedding`）：

- **model2vec**（默认，不需要 torch；预设包含 `@tiny`、
  `@best`、`@multilingual-best` 等）
- **sentence-transformer**（需要 torch）
- **api**（外部 embedding 端点，例如 jina-v5-nano）

## 因此你可以做什么

- **从任何地方恢复**。 `kt resume` / `kt resume --last` 可以接回数小时前
  被中断的会话。
- **搜索会话**。 `kt search <session> <query>` 支持 FTS、语义、
  hybrid 或自动检测模式。
- **Agent 端 RAG**。 Agent 在一轮中调用 `search_history`，取回相关过去事件，
  然后带着这些上下文继续。
- **长时间 ambient 执行**。 一只连跑数天的生物不会撞上上下文墙：压缩会让
  滚动摘要一直维持在最新 N 轮之上。
- **跨会话历史**。 更进阶的配置可以从 config 拉出会话存储路径，
  让相关生物共享同一份保存。

## 不要被它框住

会话持久化是 opt-out（`--no-session`）。embeddings 是 opt-in。
压缩则是每只生物各自 opt-out。生物完全可以不使用这些功能：历史搜索是方便性，
不是必要条件。

## 另见

- [会话持久化](../impl-notes/session-persistence.md)：双保存细节。
- [非阻塞压缩](../impl-notes/non-blocking-compaction.md)：atomic-splice 演算法。
- [reference/cli.md 的 kt embedding、kt search、kt resume 参考](../../reference/cli.md)：指令界面。
- [guides/history-search.md 指南](../../guides/history-search.md)：实现指南。

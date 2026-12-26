---
title: 用法模式
summary: 把现有模块组合起来就能做出的做法：群聊、智能守门员、自适应监视器、输出转发。
tags:
  - concepts
  - patterns
---

# 用法模式

这一页的模式没有一个需要框架加新功能，全是把现有模块组合出来的。每一种形状，用六个模块、频道、插件和 Python 原生这层底座，今天就能搭出来。

你可以把这一页当目录来查，也可以当作证据：这些抽象保持小巧是值得的。

## 1. 用工具加触发器做群聊

**结构。** 一个[团队](glossary.md#graph--团队)里的每只生物都收听同一个频道，能发言的在 `can_send` 里写上它。其中一只调用 `send_channel`，其他每个收听者就收到一个 `channel_message` 事件被唤醒。

**为什么行得通。** 频道是广播：每个收听者拿到每一条消息，谁也不会从别人手里抢走。工具负责发，每个收听者身上的 `ChannelTrigger` 负责收，两边互不知道对方。`listen:` 装上这个触发器，而引擎里的每只生物本来就有 `send_channel`。

**什么时候用。** 发不发言要看情况（通过还是打回、回答还是不吭声），或者同一条消息得让不止一只生物听到。

**最小配置。**

```yaml
# terrarium.yaml
terrarium:
  name: chat_room
  creatures:
    - name: writer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
    - name: reviewer
      base_config: "@kt-biome/creatures/general"
      channels:
        listen:   [chat]
        can_send: [chat]
  channels:
    chat: "Where everybody talks"
```

生物在自己回答里写的内容只留在它自己的聊天里。只有 `send_channel` 会把消息发进频道。

## 1b. 用输出转发搭确定性的流水线

**结构。** 一只生物在配置里声明 `output_wiring:`，写上一个或多个目标生物。每到一轮结束，框架往每个目标的事件队列发一个 `creature_output` `TriggerEvent`，带上这只生物最后一轮的 assistant 文字（`with_content: false` 时只发一个生命周期通知）。

**为什么行得通。** 转发是框架层做的：发送方不用调工具，接收方不用订阅触发器，中间也没有频道。目标生物走的就是处理用户输入、定时器和频道消息的那条 `agent._process_event` 路径。

**什么时候用。** 流水线的这一段是确定的：“A 每完成一轮，B 就拿到输出”。评审、领航这类角色，或者要看内容决定走哪条分支的分析者，还是用模式 1（频道），因为转发没法按条件触发。

**最小配置。**

```yaml
# terrarium.yaml creature block
- name: coder
  base_config: "@kt-biome/creatures/swe"
  output_wiring:
    - runner                              # shorthand
    - { to: root, with_content: false }   # lifecycle ping
```

**对比。** 用频道，得靠 LLM 记得发；转发则不管 LLM 干了什么都会触发。两种机制可以在同一个生态瓶里随意混用：[`auto_research`](../guides/examples.md) 用转发接那几段只进不退的边（ideator → coder → runner → analyzer），用频道处理 analyzer 保留还是丢弃的决定，以及团队聊天里的状态消息。

## 2. 插件里放 Agent：智能守门员

**结构。** 一个生命周期插件挂在 `pre_tool_execute` 上。它的实现里跑一个嵌套的小 `Agent`，审查即将执行的工具调用，返回 `allow` / `deny` / `rewrite`。插件据此返回改写后的参数，或抛出 `PluginBlockError`。

**为什么行得通。** 插件是 Python，Agent 也是 Python。插件调 Agent 和调任何 async 函数一样。

**什么时候用。** 需要按策略把关，而这个判断本身不简单：静态规则搞不定，又太偏某个领域，做不成通用方案。

## 3. 插件里放 Agent：无缝记忆

**结构。** 一个 `pre_llm_call` 插件跑一个很小的检索 Agent。它在对话记录（或外部向量库）里找和当前上下文相关的事件，把命中的内容总结一下，加在最新一条消息后面。外层生物一个工具都没调，提示词就悄悄变丰富了。

**为什么行得通。** 生物不用决定“现在要不要检索”，插件每次都做，LLM 每一轮都看得到结果。

**什么时候用。** RAG 式记忆有用，但你不想让主 Agent 在这上面花工具预算。

## 4. 触发器里放 Agent：自适应监视器

**结构。** 一个自定义触发器，在 `wait_for_trigger()` 里定时跑一个小的评判 Agent。它查看当前的状况，回答“触发”还是“不触发”。触发的话，就给外层生物发一个事件。

**为什么行得通。** 触发器无非是异步产生事件的生成器。生成器看什么由你决定，“内嵌一个迷你 Agent”完全合法。

**什么时候用。** 固定间隔太粗，固定规则太脆，而每个 tick 花一次完整的 LLM 轮次你负担得起。

## 5. 用工具当状态总线

**结构。** 生态瓶里两只协作的生物，都拿共享环境里的频道当碰头点：一只写一条 `tasks_done: 3` 记录，另一只轮询。或者不在生态瓶里，两者用同一个 `session_key`，于是共用同一份 `memory`。

**为什么行得通。** 对话和环境本来就有 KV 存储，工具把它开放给 LLM。

**什么时候用。** 需要粗粒度的协调，又不想定一套消息传递协议。

## 6. 两个方向混合的多 Agent

**结构。** 一个生态瓶，它的 root（或里面的生物）自己内部又用子代理。顶层是横向的，每只生物内部是纵向的。

**为什么行得通。** 子代理和生态瓶互不相干，框架没有禁止两个一起用。

**什么时候用。** 团队分角色，而某些角色内部适合再拆（规划 → 实现 → 审查），拆出来的部分又不需要作为单独的生物露面。

## 7. 用框架命令做行内控制

**结构。** 控制器在一轮里发出和框架对话的小型行内指令：`info` 命令按需加载某个工具的完整文档，`read_job` 读正在运行的后台工具的部分输出，`jobs` 列出待处理的工作，`wait` 阻塞等一个 stateful 子代理。回复直接放进消息里、紧跟在命令后面；如果消息到这里就结束了，模型在同一轮里接着往下写。

这是给 `tool_format` 的文本格式用的；在 bracket 形式下，命令调用长这样：`[/info]tool_name[info/]`。

**为什么行得通。** 框架命令是解析器层面的能力，不是工具，调用它几乎没有成本。

**什么时候用。** 想让 LLM 在一轮中途查看自己的状态，又不想为此占一个工具名额。

## 不止这些

这一页的重点不在这几个模式，而在于：小而可组合的模块，能长出有用的形状，不用硬编码。如果某个模式接近你的需要，改一改多半还在同一套积木里。如果你发明了新的模式，欢迎给这个文件提 PR。

## 延伸阅读

- [Agent 作为 Python 对象](python-native/agent-as-python-object.md)：模式 2–4 能成立，靠的就是这个性质。
- [工具](modules/tool.md)、[触发器](modules/trigger.md)、[频道](modules/channel.md)、[插件](modules/plugin.md)：这些模式用到的积木。
- [适用范围](boundaries.md)：抽象是默认值，不是铁律；有些模式就是故意越过默认值。

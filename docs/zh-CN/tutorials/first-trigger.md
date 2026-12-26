---
title: 第一个触发器
summary: 写一个触发器，有新文件时叫醒生物，并分清楚“没有事件”和“有事件但没有动作”。
tags:
  - tutorials
  - trigger
  - extending
---

<a id="第一个-trigger"></a>

# 第一个触发器

**问题：** 没有人打字，但有一件事发生了，你想让生物开始工作。这里的事是：有新文件放进一个文件夹。

**做完之后：** 你有一个自己写的触发器（trigger）。文件放进去却什么都没发生时，你知道该查触发器还是查生物。

**开始之前：** 先做完[从零做一只生物](creature-from-scratch.md)，并且读得懂简单的 Python 类。看不懂也可以照着粘贴，后面有说明；要改写才需要。这一页要有真的模型，用演示做不到：它要自己读文件。

**现在还不需要懂：**

- 怎么接 webhook 或聊天平台。先用你电脑上的一个文件夹，不需要任何账号。
- 自定义工具：这里用现成的 `read`。

如果你要的只是“每隔一段时间”，用现成的 `timer` 就好；要在一天里的某个时间，用 `schedule`。两个都不用写代码。

## 准备

创建文件夹 `inbox-keeper`，在里面放两个文件。

`inbox_trigger.py`：

```python
"""有新文件放进 inbox 文件夹时，叫醒生物。"""

import asyncio
from pathlib import Path

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger

INBOX = Path(__file__).parent / "inbox"


class InboxTrigger(BaseTrigger):
    """每个新文件发出一个事件。"""

    async def _on_start(self) -> None:
        INBOX.mkdir(exist_ok=True)
        self.seen = set(INBOX.iterdir())

    async def wait_for_trigger(self) -> TriggerEvent | None:
        while True:
            new = sorted(set(INBOX.iterdir()) - self.seen)
            if new:
                self.seen.add(new[0])
                return self._create_event("new_file", f"有新文件：inbox/{new[0].name}")
            await asyncio.sleep(1)
```

`config.yaml`：

```yaml
name: 茉莉
system_prompt: |
  你在图书馆帮忙，用一两句话回答。
  有新文件时，先读它。有人还书，就说是哪一本。
  其他的内容，说一句“不用处理”。
tools:
  - name: read
triggers:
  - name: inbox
    type: custom
    module: ./inbox_trigger.py
    class: InboxTrigger
```

`type: custom` 表示这是你自己写的，`module` 是哪个文件，`class` 是文件里的哪个名字。

## 触发器做了什么

一个触发器只决定两件事：**什么时候叫醒它，叫醒时对它说什么。**

- `_on_start` 在对话开始时运行一次。这里先创建文件夹，再记下里面已经有的文件。
- `wait_for_trigger` 一直等，有事才返回一个事件。返回之后，KohakuTerrarium 会再调用它，等下一件事。
- 新文件有好几个时，一次只发出一个，下一次调用再发下一个。
- 等待一定要用 `await`，例如 `asyncio.sleep`。用 `time.sleep` 会让所有生物一起卡住。
- `_create_event` 的第一个字符串是这种事件的名字，自己取就好；第二个是生物收到的话。这里只给文件的位置，要不要读、读完怎么做，是生物的事。

它不读文件，也不判断内容重不重要。那些写在 `system_prompt` 和 `tools` 里。

## 运行

用 `kt web` 开一个新对话：留在“一只生物”，然后“工作目录”和配置文件夹这两格都填 `inbox-keeper` 的完整路径。

两格要一样：触发器看的 `inbox` 在 `inbox_trigger.py` 旁边，生物读的 `inbox/a.txt` 从“工作目录”算起。

先看它是不是在等：打开上方的“设置”，选“触发器”，有一个 `inbox`，下面写着 `InboxTrigger`，后面是“运行中”。文件夹里也多了 `inbox`。

回到“聊天”，什么都不要打。在 `inbox-keeper` 里（不是 `inbox` 里）写好一个文件 `a.txt`，再把它移进 `inbox`（拖过去，或剪切再粘贴）。内容是：

```text
还书：《小王子》
```

为什么要移进去？文件一出现，触发器就看得到，不管写完了没有。直接在 `inbox` 里按“新建文本文档”，它会先被空的文件叫醒，改名之后又被叫醒一次。

一两秒后，聊天里出现一行“由 inbox 触发”，接着是 `read` 和 `inbox/a.txt`，最后是它说的话。

再移一个 `b.txt` 进去，内容是“今天天气很好。”。先猜：会不会有“由 inbox 触发”？

会。它会读，然后说不用处理。

**触发器决定它什么时候醒来，不决定它醒来之后做什么。**

如果你同时放进两个文件，会看到两行“由 inbox 触发”，但它可能两个一起看，只回答一次。这不是漏掉：看有几行“由 inbox 触发”、读了几个文件，不要数回答。

## 它没有反应

先看聊天里有没有“由 inbox 触发”：

| 你看到 | 问题在哪里 | 查什么 |
| --- | --- | --- |
| 没有“由 inbox 触发” | 事件没有发出 | “触发器”里有没有 `inbox`、是不是“运行中”；文件是不是放在 `inbox-keeper/inbox` 里；文件名是不是以前放过（放过的名字不会再触发） |
| 有，但没有 `read` | 它醒了，但没有读 | `system_prompt` 怎么写；“工具与插件”里有没有 `read` |
| 有 `read`，前面打叉 | 它想读，没读到 | 点开看原因；“工作目录”是不是 `inbox-keeper` |

## 停止以后

按右上角的方块停止对话，再放一个 `c.txt`。没有反应，因为触发器跟着停了。

先猜：到左边的“历史”里按“继续”，`c.txt` 会被处理吗？

不会。继续的时候，触发器重新开始，`_on_start` 又记了一次已经有的文件，`c.txt` 就在里面。之后再放的文件才会叫醒它。

这是这个触发器的写法造成的，不是一定要这样。停止期间放进来的文件要不要补处理，由你决定。要补的话，就让触发器把发出过的文件名存成一个文件，`_on_start` 时读回来，而不是把现有的文件都当成看过。

## 换一个情况

> 还书的记录改由另一个系统提供，不再是文件。那个系统会保留全部记录，每一条都有编号。停止期间多出来的记录也不能漏掉。

1. 哪个文件要改写？`read` 还需要吗？`system_prompt` 要改吗？
2. “不能漏掉”可以写在 `system_prompt` 里吗？
3. 改好之后，有新记录却什么都没发生，你先看哪里？

### 参考答案

1. 改写 `inbox_trigger.py`，让它等另一个系统。如果事件的文字里已经有记录的内容，就不需要 `read`，`system_prompt` 里“先读它”那句也要改。“还书就说是哪一本”不用动。
2. 不行。没有事件，它就不会醒，也就看不到 `system_prompt`。要由触发器把发到第几号存成一个文件，下次开始时从那里接着发。
3. 聊天里有没有“由 inbox 触发”。没有就查触发器，有就查生物。

## 可以停在这里

三题都答得出来，这一页就完成了。记得停止对话，文件夹可以删掉。

接下来看你想做什么：

- 想让它自己决定要不要对别人说：[行为该放在哪里](thinking-in-modules.md)。
- 想给它一个现成工具没有的能力：[第一个自定义工具](first-custom-tool.md)。
- 想知道触发器还能做什么：[触发器的概念](../concepts/modules/trigger.md)、[自定义模块](../guides/custom-modules.md)。
- 想要一只会自己醒来、住在聊天软件里的，而不是自己做：[Gems](../guides/gems.md)。

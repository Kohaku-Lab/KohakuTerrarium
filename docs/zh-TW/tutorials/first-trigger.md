---
title: 第一個 Trigger
summary: 寫一個觸發器，有新檔案時叫醒生物，並分清楚「沒有事件」和「有事件但沒有動作」。
tags:
  - tutorials
  - trigger
  - extending
---

# 第一個 Trigger

**問題：** 沒有人打字，但有一件事發生了，你想讓生物開始工作。這裡的事是：有新檔案放進一個資料夾。

**做完之後：** 你有一個自己寫的觸發器（trigger）。檔案放進去卻什麼都沒發生時，你知道該查觸發器還是查生物。

**需要先會：** [從零組一隻生物](creature-from-scratch.md)，並且讀得懂簡單的 Python 類別。看不懂也可以照貼，後面有說明；要改寫才需要。這一頁要有真的模型，用示範做不到：它要自己讀檔案。

**現在還不需要懂：**

- 怎麼接 webhook 或聊天平台。先用你電腦上的一個資料夾，不需要任何帳號。
- 自訂工具：這裡用現成的 `read`。

如果你要的只是「每隔一段時間」，用現成的 `timer` 就好；要在一天裡的某個時間，用 `schedule`。兩個都不用寫程式。

## 準備

建立資料夾 `inbox-keeper`，在裡面放兩個檔案。

`inbox_trigger.py`：

```python
"""有新檔案放進 inbox 資料夾時，叫醒生物。"""

import asyncio
from pathlib import Path

from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.modules.trigger.base import BaseTrigger

INBOX = Path(__file__).parent / "inbox"


class InboxTrigger(BaseTrigger):
    """每個新檔案送出一個事件。"""

    async def _on_start(self) -> None:
        INBOX.mkdir(exist_ok=True)
        self.seen = set(INBOX.iterdir())

    async def wait_for_trigger(self) -> TriggerEvent | None:
        while True:
            new = sorted(set(INBOX.iterdir()) - self.seen)
            if new:
                self.seen.add(new[0])
                return self._create_event("new_file", f"有新檔案：inbox/{new[0].name}")
            await asyncio.sleep(1)
```

`config.yaml`：

```yaml
name: 茉莉
system_prompt: |
  你在圖書館幫忙，用一兩句話回答。
  有新檔案時，先讀它。有人還書，就說是哪一本。
  其他的內容，說一句「不用處理」。
tools:
  - name: read
triggers:
  - name: inbox
    type: custom
    module: ./inbox_trigger.py
    class: InboxTrigger
```

`type: custom` 表示這是你自己寫的，`module` 是哪個檔案，`class` 是檔案裡的哪個名字。

## 觸發器做了什麼

一個觸發器只決定兩件事：**什麼時候叫醒它，叫醒時對它說什麼。**

- `_on_start` 在工作階段開始時執行一次。這裡先建立資料夾，再記下裡面已經有的檔案。
- `wait_for_trigger` 一直等，有事才回傳一個事件。回傳之後，KohakuTerrarium 會再呼叫它，等下一件事。
- 新檔案有好幾個時，一次只送出一個，下一次呼叫再送下一個。
- 等待一定要用 `await`，例如 `asyncio.sleep`。用 `time.sleep` 會讓所有生物一起停住。
- `_create_event` 的第一個字串是這種事件的名字，自己取就好；第二個是生物收到的話。這裡只給檔案的位置，要不要讀、讀完怎麼做，是生物的事。

它不讀檔案，也不判斷內容重不重要。那些寫在 `system_prompt` 和 `tools` 裡。

## 執行

用 `kt web` 開一個新的工作階段：留在「一隻生物」，然後「工作資料夾」和設定資料夾這兩格都填 `inbox-keeper` 的完整路徑。

兩格要一樣：觸發器看的 `inbox` 在 `inbox_trigger.py` 旁邊，生物讀的 `inbox/a.txt` 從「工作資料夾」算起。

先看它有沒有在等：打開對話上方的「設定」，選「觸發器」，有一個 `inbox`，下面寫著 `InboxTrigger`，後面寫著「執行中」。資料夾裡也多了 `inbox`。

回到「聊天」，什麼都不要打。在 `inbox-keeper` 裡（不是 `inbox` 裡）寫好一個檔案 `a.txt`，再把它搬進 `inbox`（用拖的，或剪下再貼上）。內容是：

```text
還書：《小王子》
```

為什麼要搬進去？檔案一出現，觸發器就看得到，不管寫完了沒有。直接在 `inbox` 裡按「新增文字文件」，它會先被空的檔案叫醒，改名之後又被叫醒一次。

一兩秒後，對話裡出現一行「由 inbox 觸發」，接著是 `read` 和 `inbox/a.txt`，最後是它說的話。

再搬一個 `b.txt` 進去，內容是「今天天氣很好。」。先猜：會不會有「由 inbox 觸發」？

會。它會讀，然後說不用處理。

**觸發器決定它什麼時候醒來，不決定它醒來之後做什麼。**

如果你同時放進兩個檔案，會看到兩行「由 inbox 觸發」，但它可能兩個一起看，只回答一次。這不是漏掉：看有幾行「由 inbox 觸發」、讀了幾個檔案，不要數回答。

## 它沒有反應

先看對話裡有沒有「由 inbox 觸發」：

| 你看到 | 問題在哪裡 | 查什麼 |
| --- | --- | --- |
| 沒有「由 inbox 觸發」 | 事件沒有送出 | 「觸發器」裡有沒有 `inbox`、是不是「執行中」；檔案是不是放在 `inbox-keeper/inbox` 裡；檔名是不是以前放過（放過的名字不會再觸發） |
| 有，但沒有 `read` | 它醒了，但沒有讀 | `system_prompt` 怎麼寫；「工具與外掛」裡有沒有 `read` |
| 有 `read`，前面打叉 | 它想讀，沒讀到 | 點開看原因；「工作資料夾」是不是 `inbox-keeper` |

## 停止以後

按右上角的方塊停止工作階段，再放一個 `c.txt`。沒有反應，因為觸發器跟著停了。

先猜：到左邊的「歷史」裡按「恢復」，`c.txt` 會被處理嗎？

不會。恢復的時候，觸發器重新開始，`_on_start` 又記了一次已經有的檔案，`c.txt` 就在裡面。之後再放的檔案才會叫醒它。

這是這個觸發器的寫法造成的，不是一定要這樣。停止期間放進來的檔案要不要補處理，由你決定。要補的話，就讓觸發器把送出過的檔名存成一個檔案，`_on_start` 時讀回來，而不是把現有的檔案都當成看過。

## 換一個情況

> 還書的紀錄改由另一個系統提供，不再是檔案。那個系統會留著全部的紀錄，每一筆有編號。停止期間多出來的紀錄也不能漏掉。

1. 哪個檔案要改寫？`read` 還需要嗎？`system_prompt` 要改嗎？
2. 「不能漏掉」可以寫在 `system_prompt` 裡嗎？
3. 改好之後，有新紀錄卻什麼都沒發生，你先看哪裡？

### 參考答案

1. 改寫 `inbox_trigger.py`，讓它等另一個系統。如果事件的文字裡已經有紀錄的內容，就不需要 `read`，`system_prompt` 裡「先讀它」那句也要改。「還書就說是哪一本」不用動。
2. 不行。沒有事件，它就不會醒，也就看不到 `system_prompt`。要由觸發器把送到第幾號存成一個檔案，下次開始時從那裡接著送。
3. 對話裡有沒有「由 inbox 觸發」。沒有就查觸發器，有就查生物。

## 可以停在這裡

三題都答得出來，這一頁就完成了。記得停止工作階段，資料夾可以刪掉。

接下來看你想做什麼：

- 想讓它自己決定要不要對別人說：[行為該放在哪裡](thinking-in-modules.md)。
- 想給它一個現成工具沒有的能力：[第一個自訂工具](first-custom-tool.md)。
- 想知道觸發器還能做什麼：[觸發器的概念](../concepts/modules/trigger.md)、[自訂模組](../guides/custom-modules.md)。
- 想要一隻會自己醒來、住在聊天軟體裡的，而不是自己做：[Gems](../guides/gems.md)。

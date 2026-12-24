---
title: 第一個套件
summary: 一個資料夾，裡面有一個工具、一個有設定的外掛，和一隻兩者都用的生物。安裝、修改、再試一次。
tags:
  - tutorials
  - package
  - extending
---

# 第一個套件

**問題：** 你的工具和外掛在一隻生物上能用了，現在想讓別的生物、別的專案或別人也能用。把檔案複製到每隻生物旁邊不是辦法。

**完成狀態：** 一個套件 `shopkit`，裡面有一個工具、一個看著這個工具的呼叫並且有設定的外掛，和一隻兩者都用的生物。它已經安裝好，你也知道改過之後要做什麼。

**先決條件：** 已經連接模型（`kt setup`），也看過[第一個自訂工具](first-custom-tool.md)和[第一個外掛](first-plugin.md)。

## 步驟 1：資料夾

```text
shopkit/
  kohaku.yaml
  shopkit/
    tools/reserve.py
    plugins/order_limit.py
  creatures/
    clerk/
      config.yaml
      prompts/system.md
```

裡層的 `shopkit/` 放 Python 程式碼。KT 直接從這裡匯入，不用以 pip 安裝，也不需要 `__init__.py`。名稱不要和其他 Python 函式庫相同。

## 步驟 2：寫明裡面有什麼

`shopkit/kohaku.yaml`：

```yaml
name: shopkit
version: "0.1.0"
description: "A clerk for a plant shop"

creatures:
  - name: clerk

tools:
  - name: reserve
    module: shopkit.tools.reserve
    class: ReserveTool

plugins:
  - name: order_limit
    module: shopkit.plugins.order_limit
    class: OrderLimit
```

`module` 是用點分開的 Python 名稱，不是路徑：`shopkit.tools.reserve` 就是檔案 `shopkit/tools/reserve.py`。每隻生物是 `creatures/` 底下的一個資料夾。

## 步驟 3：工具

`shopkit/shopkit/tools/reserve.py`：

```python
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult

STOCK = {"fern": 8, "moss": 12}


class ReserveTool(BaseTool):
    tool_name = "reserve"
    description = "Reserve plants for a customer."
    execution_mode = ExecutionMode.DIRECT
    parameters = {
        "type": "object",
        "properties": {
            "item": {"type": "string", "description": "fern or moss"},
            "quantity": {"type": "integer", "description": "How many"},
        },
        "required": ["item", "quantity"],
    }

    async def _execute(self, args: dict, **kwargs) -> ToolResult:
        item, quantity = args["item"], args["quantity"]
        if quantity > STOCK.get(item, 0):
            return ToolResult(error=f"Only {STOCK.get(item, 0)} x {item} in stock.")
        STOCK[item] -= quantity
        return ToolResult(output=f"Reserved {quantity} x {item}.")
```

要給模型讀的放進 `output`，出錯的原因放進 `error`。

`DIRECT` 表示模型會等到結果出來才繼續。少了這一行，工具會在背景執行：回合先結束，結果稍後才以另一則訊息送來，適合要跑好幾分鐘的工作。

## 步驟 4：外掛和它的設定

`shopkit/shopkit/plugins/order_limit.py`：

```python
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class OrderLimit(BasePlugin):
    name = "order_limit"

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "most": {
                "type": "int",
                "default": 5,
                "min": 1,
                "doc": "How many plants one call may reserve.",
            }
        }

    def __init__(self, most: int = 5):
        super().__init__()
        self.set_options({"most": most})

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "reserve":
            return None
        if args.get("quantity", 0) > self.options["most"]:
            raise PluginBlockError(f"At most {self.options['most']} in one call.")
        return None
```

- `option_schema()` 描述有哪些設定。KT 會依照它檢查每個值，網頁也會在工作階段的**設定** → **工具與外掛**裡連同 `doc` 一起顯示。
- 設定檔的 `options:` 會成為 `__init__` 的參數。`set_options` 檢查這些值，再放進 `self.options`。
- hook 每次呼叫時才讀 `self.options`，所以生物執行中改的值，下一次呼叫就生效。

## 步驟 5：生物

`shopkit/creatures/clerk/config.yaml`：

```yaml
name: clerk
version: "1.0"
system_prompt_file: prompts/system.md

tools:
  - name: reserve
    type: package

plugins:
  - name: order_limit
    type: package
    options:
      most: 2
```

`type: package` 的意思是：到已安裝套件的 manifest 裡找這個名稱。沒有寫的話，工具只會在內建工具裡找。

`shopkit/creatures/clerk/prompts/system.md`：

```markdown
You are the clerk of a plant shop. Reserve what the customer asks for, and say
plainly what could not be reserved.
```

## 步驟 6：安裝並試用

在放著 `shopkit/` 的資料夾裡：

```bash
kt install -e ./shopkit
kt doctor @shopkit/creatures/clerk
```

`-e` 直接使用這個資料夾，所以改了不用重新安裝。`kt doctor` 會建立這隻生物而不詢問模型，並說明哪裡有問題。

```bash
kt run @shopkit/creatures/clerk --task "Please reserve three ferns."
```

生物用 3 呼叫 `reserve`，外掛以 `At most 2 in one call.` 拒絕，模型會把這句話當成結果讀到。它多半會分兩次預訂：這就是模型照著你的規則做事。

要在瀏覽器裡對話：

```bash
kt ui @shopkit/creatures/clerk
```

## 步驟 7：修改再試

把設定檔改成 `most: 4`，再執行一次同樣的指令。要重新啟動什麼，看你改了什麼：

| 改了 | 從什麼時候生效 |
|---|---|
| `config.yaml`、prompt | 下一個使用這隻生物的工作階段 |
| Python 程式碼、`kohaku.yaml` | KT 的程序下次啟動：`kt run` 就是下一次指令；伺服器用 `kt serve restart`；在 app，以及生物有自己程序的伺服器，也可以用「設定」→**生物執行**→**重新啟動生物** |
| **工具與外掛**裡的設定 | 這個工作階段的下一次呼叫 |

沒有 `-e` 時，`kt install` 會複製一份：每次修改後都要重新安裝。

## 出問題的時候

| 你看到 | 原因 |
|---|---|
| `Unknown built-in tool: 'reserve'; the package 'shopkit' has one of that name …` | 少了 `type: package` |
| `No installed package has a tool 'reserv'; did you mean 'reserve'?` | 設定檔裡的名稱和 manifest 的不同 |
| `There is no Python module 'shopkit.tool' in …` | manifest 的 `module` 和資料夾對不上 |
| `shopkit.tools.reserve needs the Python module 'rapidfuzz', which is not installed …` | 少了一個函式庫，見下文 |
| `The plugin 'order_limit' has a method pre_tool_exec, which is no hook of KT …` | hook 的名稱打錯了 |
| `The plugin order_limit failed in pre_tool_execute, so it did nothing there: …` | hook 丟出了 `PluginBlockError` 以外的錯誤。那次呼叫照常執行，沒有經過它 |
| `ReserveTool._execute returned a coroutine as output; an await is missing` | 工具裡少了一個 `await` |

終端機和網頁會用你選的語言顯示這些句子。完整的 traceback 在 `~/.kohakuterrarium/logs/` 底下最新的檔案裡；設了 `KT_LOG_STDERR=1`，紀錄也會出現在終端機。

程式碼匯入的函式庫要寫在 `kohaku.yaml`，`kt install` 會連同套件一起安裝：

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## 接下來

- [套件](../guides/packages.md)：manifest 能列出的所有東西，以及如何發佈。
- [外掛](../guides/plugins.md#外掛的設定)：更多種設定，以及所有 hook。
- [以程式使用](../guides/programmatic-usage.md#放在你自己的網頁服務後面)：把同一隻生物放在你自己的網頁服務後面。

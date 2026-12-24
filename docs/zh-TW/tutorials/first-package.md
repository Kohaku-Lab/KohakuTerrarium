---
title: 第一個套件
summary: 一個資料夾，裡面有一個工具、一個有設定的外掛、一個技能，和一隻用上它們的生物。安裝、修改、再試一次。
tags:
  - tutorials
  - package
  - extending
---

# 第一個套件

**問題：** 你的工具和外掛在一隻生物上能用了，現在想讓別的生物、別的專案或別人也能用。把檔案複製到每隻生物旁邊不是辦法。

**完成狀態：** 一個套件 `shopkit`，裡面有一個工具、一個看著這個工具的呼叫並且有設定的外掛、一個技能，和一隻用上它們的生物。它已經安裝好，你也知道改過之後要做什麼。

**先決條件：** 已經連接模型（`kt setup`），也看過[第一個自訂工具](first-custom-tool.md)和[第一個外掛](first-plugin.md)。

## 步驟 1：資料夾

```text
shopkit/
  kohaku.yaml
  shopkit/
    tools/reserve.py
    plugins/order_limit.py
  skills/
    plant-care/SKILL.md
  creatures/
    clerk/
      config.yaml
      prompts/system.md
  tests/test_clerk.py
  .gitignore
```

`kt extension new shopkit` 會寫出這些檔案，內容和這裡一模一樣，並告訴你接下來怎麼做。換一個名稱，就用那個名稱寫出同樣的套件。繼續往下讀，看每個檔案做什麼，或者自己打一遍。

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

skills:
  - name: plant-care
    path: skills/plant-care
```

`module` 是用點分開的 Python 名稱，不是路徑：`shopkit.tools.reserve` 就是檔案 `shopkit/tools/reserve.py`。每隻生物是 `creatures/` 底下的一個資料夾。

## 步驟 3：工具

`shopkit/shopkit/tools/reserve.py`：

```python
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

STOCK = {"fern": 8, "moss": 12}


class ReserveTool(BaseTool):
    tool_name = "reserve"
    description = "Reserve plants for a customer."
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

模型會等到結果出來才繼續。要跑好幾分鐘的工具請設 `execution_mode = ExecutionMode.BACKGROUND`：回合不等它，結果稍後以另一則訊息送來。

沒有設定的工具可以寫成函式。參數取自型別註記，描述取自 docstring 第一行；manifest 裡的寫法和類別一樣，`class: reserve`：

```python
import kohakuterrarium as kt


@kt.tool
def reserve(item: str, quantity: int) -> str:
    """Put plants aside for the customer."""
    return f"Reserved {quantity} x {item}."
```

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

## 步驟 5：技能

工具負責做事，技能說明事情怎麼做。技能是一個放著 `SKILL.md` 的資料夾，這裡是 `shopkit/skills/plant-care/`：

`shopkit/skills/plant-care/SKILL.md`：

```markdown
---
name: plant-care
description: How our plants are kept alive. Use it when a customer asks about care.
---

- Fern: half shade; water it when the soil feels dry.
- Moss: shade; spray it every second day, with rain water if there is any.

End with the offer to put plants aside.
```

模型隨時看得到的只有技能的名稱和 `description`，所以什麼時候該用要寫在那裡。其餘內容需要時才會讀。資料夾裡的其他檔案，例如表格或腳本，可以在內文裡用相對於這個資料夾的路徑提到。

## 步驟 6：生物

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

skills:
  - plant-care
```

`type: package` 的意思是：到已安裝套件的 manifest 裡找這個名稱。沒有寫的話，工具只會在內建工具裡找。

套件的技能預設是關的，生物在 `skills:` 寫上名稱才會打開。

`shopkit/creatures/clerk/prompts/system.md`：

```markdown
You are the clerk of a plant shop. Reserve what the customer asks for, and say
plainly what could not be reserved.
```

## 步驟 7：安裝並試用

在放著 `shopkit/` 的資料夾裡：

```bash
kt validate ./shopkit
kt install -e ./shopkit
```

`kt validate` 會載入每個部分並建立生物，不需要模型，也不必先安裝。每個錯誤一行，寫出檔案和行號。`-e` 直接使用這個資料夾，所以改了不用重新安裝。

```bash
kt run @shopkit/creatures/clerk --task "Please reserve three ferns."
```

生物用 3 呼叫 `reserve`，外掛以 `At most 2 in one call.` 拒絕，模型會把這句話當成結果讀到。它多半會分兩次預訂：這就是模型照著你的規則做事。

要在瀏覽器裡對話：

```bash
kt ui @shopkit/creatures/clerk
```

## 步驟 8：不用模型就能測試

`shopkit/tests/test_clerk.py`：

```python
import asyncio

from kohakuterrarium import Agent
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


async def reserve(quantity: int) -> str:
    """What the model reads after it asked for so many ferns."""
    call = ("reserve", {"item": "fern", "quantity": quantity})
    model = ScriptedLLM([ScriptEntry(calls=[call]), "Done."])
    clerk = await Agent.build("@shopkit/creatures/clerk", llm=model, io="headless")
    async with clerk:
        await clerk.run("Ferns, please.")
    return next(m["content"] for m in model.last_messages if m["role"] == "tool")


def test_two_are_reserved_and_three_are_refused():
    assert "Reserved 2 x fern." in asyncio.run(reserve(2))
    assert "At most 2 in one call." in asyncio.run(reserve(3))
```

`ScriptedLLM` 代替模型：腳本寫什麼它就說什麼，`calls` 是它要呼叫的工具。其他都是真的：由設定檔建立的生物、外掛和工具。所以這個測試需要套件已經安裝；它不花錢，每次的結果也都一樣。用安裝 KT 的那個 Python 執行：

```bash
python -m pip install pytest
python -m pytest shopkit
```

最後一個檔案讓 Git 不收 Python 在程式碼旁邊寫出的東西：

`shopkit/.gitignore`：

```text
__pycache__/
*.pyc
```

## 步驟 9：修改再試

把設定檔改成 `most: 4`，再執行一次同樣的指令。要重新啟動什麼，看你改了什麼：

| 改了 | 從什麼時候生效 |
|---|---|
| `config.yaml`、prompt | 下一個使用這隻生物的工作階段 |
| Python 程式碼、`kohaku.yaml` | KT 的程序下次啟動：`kt run` 就是下一次指令；伺服器用 `kt serve restart`；在 app，以及生物有自己程序的伺服器，也可以用「設定」→**生物執行**→**重新啟動生物** |
| **工具與外掛**裡的設定 | 這個工作階段的下一次呼叫 |

沒有 `-e` 時，`kt install` 會複製一份：每次修改後都要重新安裝。

## 出問題的時候

`kt validate ./shopkit` 會指出問題，連同檔案和行號。

| 你看到 | 原因 |
|---|---|
| `Unknown built-in tool: 'reserve'; the package 'shopkit' has one of that name …` | 少了 `type: package` |
| `` `reserve` in … is no tool; `class` names … `` | manifest 的 `class` 寫到別的東西，例如沒有加 `@kohakuterrarium.tool` 的函式 |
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

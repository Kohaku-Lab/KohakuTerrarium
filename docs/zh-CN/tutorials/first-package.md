---
title: 第一个扩展包
summary: 一个文件夹，装着一个工具、一个带设置的插件、一个技能，还有一只用到它们的生物。装上，改一改，再试。
tags:
  - tutorials
  - package
  - extending
---

# 第一个扩展包

**问题：** 你的工具和插件在一只生物上跑通了，现在别的生物、别的项目、别人也要用。把文件往每只生物旁边复制一份，这办法撑不住。

**做完之后：** 有了一个扩展包 `shopkit`，里面是一个工具、一个盯着这个工具的调用并带一项设置的插件、一个技能，还有一只用到它们的生物。扩展包已经装好，你也知道改完之后该做什么。

**前提：** 已经连接了模型（`kt setup`），并且看过[第一个自定义工具](first-custom-tool.md)和[第一个插件](first-plugin.md)。

## 第 1 步：文件夹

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

`kt extension new shopkit` 会生成所有这些文件，内容和这里一字不差，并告诉你下一步怎么做。换个名字，生成的就是同样的扩展包，只是叫那个名字。往下读能看到每个文件是干什么的，你也可以自己手敲。

里层的 `shopkit/` 放 Python 代码。KT 直接从这里导入，不用 pip 安装，也不需要 `__init__.py`。给它起个别的 Python 库没用过的名字。

## 第 2 步：写清楚里面有什么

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

`module` 写的是点号分隔的 Python 名称，不是路径：`shopkit.tools.reserve` 指的是文件 `shopkit/tools/reserve.py`。`creatures/` 下每个文件夹是一只生物。

## 第 3 步：工具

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

要让模型读到的内容放进 `output`，出了什么错放进 `error`。

模型会等结果出来再往下走。要跑好几分钟的工具，改设 `execution_mode = ExecutionMode.BACKGROUND`：这一轮不等它，结果之后以另一条消息送到。

没有设置项的工具可以直接写成函数。参数从类型注解里取，描述取 docstring 的第一行；清单里填它的名字，写法和填类名一样：`class: reserve`。

```python
import kohakuterrarium as kt


@kt.tool
def reserve(item: str, quantity: int) -> str:
    """Put plants aside for the customer."""
    return f"Reserved {quantity} x {item}."
```

## 第 4 步：插件和它的设置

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

- `option_schema()` 描述有哪些设置。KT 按它检查每个值，网页端会在对话的**设置** → **工具与插件**里列出这些设置和各自的 `doc`。
- 配置里 `options:` 下的内容会作为 `__init__` 的参数传进来。`set_options` 检查它们，再放进 `self.options`。
- hook 每次调用时都现读 `self.options`，所以生物运行中改了值，下一次调用就按新值来。

## 第 5 步：技能

工具负责做事，技能说明一件事该怎么做。技能就是一个放着 `SKILL.md` 的文件夹，这里是 `shopkit/skills/plant-care/`：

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

模型一直能看到的只有技能的名称和 `description`，所以什么时候该用它，要写在那里。其余内容等用到时才读。文件夹里的其他文件，比如表格或脚本，可以在正文里用相对这个文件夹的路径提到。

## 第 6 步：生物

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

`type: package` 的意思是：到已安装的扩展包的清单里找这个名字。不写的话，工具只在内置工具里找。

扩展包里的技能默认是关着的，生物在 `skills:` 下写了它的名字才打开。

`shopkit/creatures/clerk/prompts/system.md`：

```markdown
You are the clerk of a plant shop. Reserve what the customer asks for, and say
plainly what could not be reserved.
```

## 第 7 步：安装并试一下

在放着 `shopkit/` 的那个文件夹里：

```bash
kt validate ./shopkit
kt install -e ./shopkit
```

`kt validate` 把每个部分都加载一遍，再把生物构建出来，不需要模型，也不需要先安装。每个错误占一行，带文件名和行号。`-e` 是原地使用这个文件夹，所以改完不用重装就生效。

```bash
kt run @shopkit/creatures/clerk --task "Please reserve three ferns."
```

生物用数量 3 调用 `reserve`，插件回一句 `At most 2 in one call.` 把它拒了，模型把这句话当成调用结果读到。它大概会分两次调用把三株订下来：模型就是这样在你给的规则里想办法。

想在终端里对话：

```bash
kt ui @shopkit/creatures/clerk
```

在终端里，KT 调用前会问“允许工具 reserve？”，选**允许一次**。在网页端，这只生物在**新对话**里。

## 第 8 步：不用模型也能测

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

`ScriptedLLM` 顶替模型：脚本写什么它就说什么，`calls` 也照做。其余都是真的：按配置构建的生物、插件、工具。所以这个测试要求扩展包已经装好；它不花钱，每次结果都一样。用装了 KT 的那个 Python 来跑：

```bash
python -m pip install pytest
python -m pytest shopkit
```

最后一个文件让 Git 忽略 Python 在代码旁边生成的东西：

`shopkit/.gitignore`：

```text
__pycache__/
*.pyc
```

## 第 9 步：改了再试

把配置里的值改成 `most: 4`，再跑一次那条命令。哪些东西需要重启，看你改了什么：

| 改了什么 | 从什么时候起生效 |
|---|---|
| `config.yaml`、提示词 | 用这只生物开的下一个对话 |
| Python 代码、`kohaku.yaml` | KT 进程下次启动：用 `kt run` 就是下一条命令；服务器要 `kt serve restart`；用应用或服务器的话，还可以点设置 → **行为** → **重启生物** |
| **工具与插件**里的设置 | 这个对话的下一次调用 |

不带 `-e` 时，`kt install` 装的是一份副本：每次改完都要重装。

## 出问题时

`kt validate ./shopkit` 会指出问题，连文件带行号。

| 你看到的 | 是怎么回事 |
|---|---|
| `没有“reserve”这个内置工具；扩展包 shopkit 中有同名工具 …` | 少写了 `type: package` |
| `` … 里的 `reserve` 不是工具；`class` 要写 … `` | 清单里的 `class` 指到了别的东西，比如一个没加 `@kohakuterrarium.tool` 的函数 |
| `已安装的扩展包中都没有“reserv”这个工具；你是不是要写 reserve？` | 配置里的名字和清单里的对不上 |
| `… 里没有 Python 模块 shopkit.tool` | 清单里的 `module` 和文件夹对不上 |
| `shopkit.tools.reserve 需要 Python 模块 rapidfuzz，但尚未安装 …` | 缺一个库，见下文 |
| `` 插件“order_limit”有个方法 `pre_tool_exec`，但 KT 没有这个 hook … `` | hook 的名字写错了 |
| `插件“order_limit”在 pre_tool_execute 出错，所以没有起作用：…` | 你的 hook 抛出了 `PluginBlockError` 以外的异常。那次调用照常执行，相当于没经过它 |
| `` ReserveTool._execute 的 `output` 是 coroutine；少了一个 `await` `` | 工具里漏了一个 `await` |

完整的 traceback 在 `~/.kohakuterrarium/logs/` 下最新的那个文件里；设置 `KT_LOG_STDERR=1` 后，日志也会打到终端。

代码里导入的第三方库要写进 `kohaku.yaml`，`kt install` 装包时会一起装上：

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## 接下来看什么

- [扩展包](../guides/packages.md)：清单里能列的所有东西，以及怎么发布。
- [插件](../guides/plugins.md#插件的设置)：更多类型的设置项，以及全部 hook。
- [从 Python 使用](../guides/programmatic-usage.md#放在你自己的网页服务后面)：把同一只生物放到你自己的 Web 服务后面。

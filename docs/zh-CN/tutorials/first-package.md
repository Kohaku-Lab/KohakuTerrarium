---
title: 第一个包
summary: 一个文件夹，里面有一个工具、一个有设置的插件、一个技能，和一只用上它们的生物。安装、修改、再试一次。
tags:
  - tutorials
  - package
  - extending
---

# 第一个包

**问题：** 你的工具和插件在一只生物上能用了，现在想让别的生物、别的项目或别人也能用。把文件复制到每只生物旁边不是办法。

**完成状态：** 一个包 `shopkit`，里面有一个工具、一个看着这个工具的调用并且有设置的插件、一个技能，和一只用上它们的生物。它已经安装好，你也知道改过之后要做什么。

**前置条件：** 已经连接模型（`kt setup`），也看过[第一个自定义工具](first-custom-tool.md)和[第一个插件](first-plugin.md)。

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

`kt extension new shopkit` 会写出这些文件，内容和这里一模一样，并告诉你接下来怎么做。换一个名称，就用那个名称写出同样的包。继续往下读，看每个文件做什么，或者自己打一遍。

里层的 `shopkit/` 放 Python 代码。KT 直接从这里导入，不用以 pip 安装，也不需要 `__init__.py`。名称不要和其他 Python 库相同。

## 第 2 步：写明里面有什么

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

`module` 是用点分开的 Python 名称，不是路径：`shopkit.tools.reserve` 就是文件 `shopkit/tools/reserve.py`。每只生物是 `creatures/` 下的一个文件夹。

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

要给模型读的放进 `output`，出错的原因放进 `error`。

模型会等到结果出来才继续。要跑好几分钟的工具请设 `execution_mode = ExecutionMode.BACKGROUND`：回合不等它，结果稍后以另一条消息送来。

没有设置的工具可以写成函数。参数取自类型注解，描述取自 docstring 首行；清单里的写法和类一样，`class: reserve`：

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

- `option_schema()` 描述有哪些设置。KT 会依照它检查每个值，网页也会在会话的**设置** → **工具与插件**里连同 `doc` 一起显示。
- 配置里的 `options:` 会成为 `__init__` 的参数。`set_options` 检查这些值，再放进 `self.options`。
- hook 每次调用时才读 `self.options`，所以生物运行中改的值，下一次调用就生效。

## 第 5 步：技能

工具负责做事，技能说明事情怎么做。技能是一个放着 `SKILL.md` 的文件夹，这里是 `shopkit/skills/plant-care/`：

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

模型随时看得到的只有技能的名称和 `description`，所以什么时候该用要写在那里。其余内容需要时才会读。文件夹里的其他文件，例如表格或脚本，可以在正文里用相对于这个文件夹的路径提到。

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

`type: package` 的意思是：到已安装包的清单里找这个名称。没有写的话，工具只会在内置工具里找。

包的技能默认是关的，生物在 `skills:` 写上名称才会打开。

`shopkit/creatures/clerk/prompts/system.md`：

```markdown
You are the clerk of a plant shop. Reserve what the customer asks for, and say
plainly what could not be reserved.
```

## 第 7 步：安装并试用

在放着 `shopkit/` 的文件夹里：

```bash
kt validate ./shopkit
kt install -e ./shopkit
```

`kt validate` 会加载每个部分并构建生物，不需要模型，也不必先安装。每个错误一行，写出文件和行号。`-e` 直接使用这个文件夹，所以改了不用重新安装。

```bash
kt run @shopkit/creatures/clerk --task "Please reserve three ferns."
```

生物用 3 调用 `reserve`，插件以 `At most 2 in one call.` 拒绝，模型会把这句话当成结果读到。它多半会分两次预订：这就是模型按照你的规则做事。

要在浏览器里对话：

```bash
kt ui @shopkit/creatures/clerk
```

## 第 8 步：不用模型就能测试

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

`ScriptedLLM` 代替模型：脚本写什么它就说什么，`calls` 是它要调用的工具。其他都是真的：由配置文件构建的生物、插件和工具。所以这个测试需要包已经安装；它不花钱，每次的结果也都一样。用安装 KT 的那个 Python 执行：

```bash
python -m pip install pytest
python -m pytest shopkit
```

最后一个文件让 Git 不收 Python 在代码旁边写出的东西：

`shopkit/.gitignore`：

```text
__pycache__/
*.pyc
```

## 第 9 步：修改再试

把配置改成 `most: 4`，再运行一次同样的命令。要重新启动什么，看你改了什么：

| 改了 | 从什么时候生效 |
|---|---|
| `config.yaml`、prompt | 下一个使用这只生物的会话 |
| Python 代码、`kohaku.yaml` | KT 的进程下次启动：`kt run` 就是下一次命令；服务器用 `kt serve restart`；在 app，以及生物有自己进程的服务器，也可以用“设置”→**生物运行**→**重新启动生物** |
| **工具与插件**里的设置 | 这个会话的下一次调用 |

没有 `-e` 时，`kt install` 会复制一份：每次修改后都要重新安装。

## 出问题的时候

`kt validate ./shopkit` 会指出问题，连同文件和行号。

| 你看到 | 原因 |
|---|---|
| `Unknown built-in tool: 'reserve'; the package 'shopkit' has one of that name …` | 少了 `type: package` |
| `` `reserve` in … is no tool; `class` names … `` | 清单的 `class` 写到别的东西，例如没有加 `@kohakuterrarium.tool` 的函数 |
| `No installed package has a tool 'reserv'; did you mean 'reserve'?` | 配置里的名称和清单的不同 |
| `There is no Python module 'shopkit.tool' in …` | 清单的 `module` 和文件夹对不上 |
| `shopkit.tools.reserve needs the Python module 'rapidfuzz', which is not installed …` | 少了一个库，见下文 |
| `The plugin 'order_limit' has a method pre_tool_exec, which is no hook of KT …` | hook 的名称写错了 |
| `The plugin order_limit failed in pre_tool_execute, so it did nothing there: …` | hook 抛出了 `PluginBlockError` 以外的错误。那次调用照常运行，没有经过它 |
| `ReserveTool._execute returned a coroutine as output; an await is missing` | 工具里少了一个 `await` |

终端和网页会用你选的语言显示这些句子。完整的 traceback 在 `~/.kohakuterrarium/logs/` 下最新的文件里；设了 `KT_LOG_STDERR=1`，日志也会出现在终端。

代码导入的库要写在 `kohaku.yaml`，`kt install` 会连同包一起安装：

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## 接下来

- [包](../guides/packages.md)：清单能列出的所有东西，以及如何发布。
- [插件](../guides/plugins.md#插件的设置)：更多种设置，以及所有 hook。
- [以程序使用](../guides/programmatic-usage.md#放在你自己的网页服务后面)：把同一只生物放在你自己的网页服务后面。

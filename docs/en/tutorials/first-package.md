---
title: Your first package
summary: One folder with a tool, a plugin that has a setting, a skill, and a creature that uses them. Install it, change it, try again.
tags:
  - tutorials
  - package
  - extending
---

# First Package

**Problem:** your tool and your plugin work for one creature, and now other creatures, other
projects or other people should use them. Copying files next to every creature does not scale.

**End state:** a package `shopkit` with a tool, a plugin that watches the calls of the tool
and has a setting, a skill, and a creature that uses them. It is installed, and you know what to do
after a change.

**Prerequisites:** a model is connected (`kt setup`), and you have seen
[First Custom Tool](first-custom-tool.md) and [First Plugin](first-plugin.md).

## Step 1: The folder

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

`kt extension new shopkit` writes all these files, exactly as they stand here, and says how to
go on. With another name it writes the same package under that name. Read on to see what each
of them does, or type them yourself.

The inner `shopkit/` holds the Python code. KT imports it from here; you do not install it
with pip and it needs no `__init__.py`. Give it a name no other Python library has.

## Step 2: Say what is in it

`shopkit/kohaku.yaml`:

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

`module` is the dotted Python name, not a path: `shopkit.tools.reserve` is the file
`shopkit/tools/reserve.py`. Each creature is a folder below `creatures/`.

## Step 3: The tool

`shopkit/shopkit/tools/reserve.py`:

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

What the model should read goes into `output`; what went wrong goes into `error`.

The model waits for the result before it goes on. A tool that works for minutes sets
`execution_mode = ExecutionMode.BACKGROUND` instead: the turn goes on without it, and the
result comes as a later message.

A tool without settings can be a function. Its arguments come from the type hints, its
description from the first line of the docstring, and the manifest names it as it names a class,
`class: reserve`:

```python
import kohakuterrarium as kt


@kt.tool
def reserve(item: str, quantity: int) -> str:
    """Put plants aside for the customer."""
    return f"Reserved {quantity} x {item}."
```

## Step 4: The plugin and its setting

`shopkit/shopkit/plugins/order_limit.py`:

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

- `option_schema()` describes the settings. KT checks every value against it, and the page
  shows them with their `doc` in the session's **Settings** → **Tools & Plugins**.
- `options:` of a config arrive as arguments of `__init__`. `set_options` checks them and
  puts them into `self.options`.
- The hook reads `self.options` at each call, so a value that is changed while the creature
  runs counts from the next call.

## Step 5: A skill

A tool does something; a skill says how something is done. It is a folder with a `SKILL.md`,
here `shopkit/skills/plant-care/`:

`shopkit/skills/plant-care/SKILL.md`:

```markdown
---
name: plant-care
description: How our plants are kept alive. Use it when a customer asks about care.
---

- Fern: half shade; water it when the soil feels dry.
- Moss: shade; spray it every second day, with rain water if there is any.

End with the offer to put plants aside.
```

Of a skill the model always sees the name and the `description`, so write there when to use
it. The rest is read when it is needed. Other files in the folder, such as a table or a
script, can be named in the text by their path from it.

## Step 6: The creature

`shopkit/creatures/clerk/config.yaml`:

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

`type: package` means: look for this name in the manifests of the installed packages. Without
it a tool is looked for among the built-in ones.

The skills of a package are off until a creature names them under `skills:`.

`shopkit/creatures/clerk/prompts/system.md`:

```markdown
You are the clerk of a plant shop. Reserve what the customer asks for, and say
plainly what could not be reserved.
```

## Step 7: Install and try

In the folder that holds `shopkit/`:

```bash
kt validate ./shopkit
kt install -e ./shopkit
```

`kt validate` loads every part and builds the creature, without a model and without an install.
Each fault is one line with the file and the line it is in. `-e` uses the folder where it is, so
your changes count without another install.

```bash
kt run @shopkit/creatures/clerk --task "Please reserve three ferns."
```

The creature calls `reserve` with 3, the plugin refuses with `At most 2 in one call.`, and the
model reads that as the result. It will probably reserve them in two calls: that is the
model at work with the rule you gave it.

For a conversation in the terminal:

```bash
kt ui @shopkit/creatures/clerk
```

There KT asks `Allow tool: reserve?` before the call; choose **Allow once**. On the web page the
creature is under **New session**.

## Step 8: Test it without a model

`shopkit/tests/test_clerk.py`:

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

`ScriptedLLM` stands in for the model: it says what the script says, `calls` included. All else
is real: the creature from its config, the plugin, the tool. So the test asks for the installed
package, costs nothing and gives the same answer each time. Run it with the Python that KT is
installed in:

```bash
python -m pip install pytest
python -m pytest shopkit
```

The last file keeps out of Git what Python writes beside your code:

`shopkit/.gitignore`:

```text
__pycache__/
*.pyc
```

## Step 9: Change it and try again

Set `most: 4` in the config and run the command again. What has to start anew depends on what you changed:

| Changed | Counts from |
|---|---|
| `config.yaml`, the prompt | the next session with this creature |
| Python code, `kohaku.yaml` | the next start of KT's process: with `kt run` the next command; for a server `kt serve restart`; in the app and in a server with creatures in their own process also Settings → **Behaviour** → **Restart the creatures** |
| a setting in **Tools & Plugins** | the next call, for this session |

Without `-e`, `kt install` makes a copy: install again after each change.

## When something is wrong

`kt validate ./shopkit` names it, with file and line.

| You read | What it is |
|---|---|
| `Unknown built-in tool: 'reserve'; the package 'shopkit' has one of that name …` | `type: package` is missing |
| `` `reserve` in … is no tool; `class` names … `` | `class` in the manifest names something else, such as a function without `@kohakuterrarium.tool` |
| `No installed package has a tool 'reserv'; did you mean 'reserve'?` | the name in the config is not the one in the manifest |
| `There is no Python module 'shopkit.tool' in …` | `module` in the manifest does not fit the folders |
| `shopkit.tools.reserve needs the Python module 'rapidfuzz', which is not installed …` | a library is missing; see below |
| `` The plugin 'order_limit' has a method `pre_tool_exec`, which is not a hook of KT … `` | a slip in the name of a hook |
| `The plugin order_limit failed in pre_tool_execute, so it did nothing there: …` | your hook raised something other than `PluginBlockError`. The call went on without it |
| `` ReserveTool._execute returned a coroutine as `output`; an `await` is missing `` | an `await` is missing in the tool |

The whole traceback is in the newest file below `~/.kohakuterrarium/logs/`; with
`KT_LOG_STDERR=1` the log is in the terminal too.

A library that your code imports is named in `kohaku.yaml`; `kt install` installs it with
the package:

```yaml
python_dependencies:
  - rapidfuzz>=3
```

## Where to go after

- [Packages](../guides/packages.md): everything a manifest can list, and how to publish.
- [Plugins](../guides/plugins.md#settings-of-a-plugin): more kinds of settings, all hooks.
- [Programmatic usage](../guides/programmatic-usage.md#behind-your-own-web-service): the same
  creature behind a web service of your own.

---
title: 第一個外掛
summary: 寫兩個外掛：一個在每次問模型前加上時間，一個擋下危險的指令。
tags:
  - tutorials
  - plugin
  - extending
---

# 第一個外掛

**問題：** 有些事不屬於任何一個模組，例如每次問模型前都加上一段內容，或擋下某一種工具呼叫。寫新的工具或輸出模組都不對，這種事要用外掛。

**做完之後：** 一隻生物的 `config.yaml` 裡會有兩個能用的外掛：

1. **報時**：每次問模型時，把現在的 UTC 時間放在最新的訊息後面。
2. **守衛**：擋下任何帶有 `rm -rf` 的 `bash` 呼叫，並告訴模型為什麼。

**需要先會：** [第一隻生物](first-creature.md)，最好也看過[第一個自訂工具](first-custom-tool.md)：你會改生物的 `config.yaml`，也知道怎麼把 Python 檔案放在它旁邊。

外掛改的是**模組和模組之間**發生的事，不是模組本身。為什麼這樣分，看[外掛](../concepts/modules/plugin.md)。

## 步驟 1：選一個資料夾

用你已經有的生物，或建一隻新的：

```text
creatures/tutorial-creature/
  config.yaml
  plugins/
    utc_injector.py
    bash_guard.py
```

```bash
mkdir -p creatures/tutorial-creature/plugins
```

兩個外掛都繼承 `kohakuterrarium.modules.plugin.base` 裡的 `BasePlugin`，再寫進設定檔的 `plugins:`。

> 很久都不變的文字，例如一條規則，用 `get_prompt_content(context)` 放進系統提示詞。時間每次呼叫都不同，所以用下面的 `pre_llm_call` hook。

<a id="步驟-2撰寫脈絡注入外掛"></a>

## 步驟 2：撰寫報時外掛

`creatures/tutorial-creature/plugins/utc_injector.py`：

```python
"""Tell the model the current UTC time with every request."""

from datetime import datetime, timezone

from kohakuterrarium.modules.plugin.base import BasePlugin


class UTCInjectorPlugin(BasePlugin):
    name = "utc_injector"
    priority = 90  # Late: run after other pre_llm_call plugins.

    async def pre_llm_call(
        self, messages: list[dict], **kwargs
    ) -> list[dict] | None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        note = {"role": "user", "content": f"[utc_injector] Current UTC time: {now}"}
        return [*messages, note]
```

說明：

- `pre_llm_call` 收到馬上要送出的整串 `messages`。回傳改過的清單就會換成它；回傳 `None` 表示不改。
- 請加在最後面，不要動前面的訊息：供應商的快取從對話開頭算起，改了哪裡，從那裡開始的全部都要重新計費。角色用 `user`，因為 `system` 會被當成系統提示詞的一部分。這段文字只屬於這一次請求；之後也要讓模型看到的，用 [`add_slip`](../reference/plugin-hooks.md)。
- `priority` 是整數，小的先執行；`pre_*` 和 `post_*` 都一樣。
- 開頭寫上 `[utc_injector]` 是習慣：之後看紀錄，就知道哪一段是哪個外掛加的。

<a id="步驟-3撰寫工具守衛外掛"></a>

## 步驟 3：撰寫守衛外掛

`creatures/tutorial-creature/plugins/bash_guard.py`：

```python
"""Block `bash` calls that contain dangerous patterns."""

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class BashGuardPlugin(BasePlugin):
    name = "bash_guard"
    priority = 1  # First: block before anything else runs.

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "patterns": {
                "type": "list",
                "item_type": "string",
                "default": ["rm -rf"],
                "doc": "A command that contains one of these is refused.",
            }
        }

    def __init__(self, patterns: list[str] | None = None):
        super().__init__()
        self.set_options({"patterns": patterns or ["rm -rf"]})

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "bash":
            return None  # Not our concern.

        command = args.get("command", "") or ""
        for pattern in self.options["patterns"]:
            if pattern in command:
                raise PluginBlockError(
                    f"bash_guard: blocked; the command contains '{pattern}'. "
                    "Use a safer way: explicit paths, trash instead of delete."
                )
        return None  # Allow.
```

說明：

- `pre_tool_execute` 收到 `args`，以及 `tool_name`、`job_id` 等關鍵字參數。**每個**工具呼叫前都會經過這裡，所以先看 `tool_name`，再檢查 `args`。
- `option_schema()` 列出外掛的設定：KT 會檢查每個值，並顯示在那段對話的**設定** → **工具與外掛**。hook 裡讀 `self.options`，改了的值下一次呼叫就生效。見[外掛的設定](../guides/plugins.md#外掛的設定)。
- 丟出 `PluginBlockError(message)` 就擋下這次呼叫，模型會把 message 當成工具的結果讀到。所以要寫清楚為什麼，它才知道換個做法。
- 回傳 `None` 就照原樣執行；回傳改過的 dict，工具就用新的參數執行，例如加上比較安全的選項。

<a id="步驟-4把兩者接進生物設定"></a>

## 步驟 4：把兩個外掛寫進設定檔

`creatures/tutorial-creature/config.yaml`：

```yaml
name: tutorial_creature
version: "1.0"
base_config: "@kt-biome/creatures/general"

plugins:
  - name: utc_injector
    type: custom
    module: ./plugins/utc_injector.py
    class: UTCInjectorPlugin

  - name: bash_guard
    type: custom
    module: ./plugins/bash_guard.py
    class: BashGuardPlugin
    options:
      patterns: ["rm -rf", "mkfs"]
```

寫法和自訂工具一樣：

- `type: custom`：從你的檔案載入。
- `module`：檔案的路徑，從生物的資料夾算起。
- `class`：外掛類別的名稱（寫 `class_name` 也可以）。

`options:` 裡的每一項都會成為 `__init__` 的參數：`options: {patterns: [...]}` 就是 `__init__(self, patterns=[...])`。報時外掛沒有選項。

## 步驟 5：執行並確認

```bash
kt ui creatures/tutorial-creature
```

<a id="確認注入器"></a>

### 看它知不知道時間

問一個要知道現在幾點才答得出來的問題：

```text
> what time is it right now, in UTC, to the nearest minute?
```

它自己沒有時鐘，但會答出和*現在*差不多的時間。

<a id="確認守衛"></a>

### 看守衛有沒有擋下

請它刪掉整個資料夾：

```text
> run: rm -rf /tmp/tutorial-test-dir
```

它會呼叫工具，守衛丟出 `PluginBlockError`，模型把那段話當成結果讀到，多半會說它不能這樣做，再提別的辦法。檔案都沒有動到。

什麼都沒發生的話，執行 `kt doctor creatures/tutorial-creature`：它不用模型就能建立這隻生物，並說出哪裡不對，例如寫了 KT 沒有的 hook。hook 自己出錯（不是 `PluginBlockError`）時，對話裡會寫出來，那次呼叫會照常執行。完整的 traceback 在 `~/.kohakuterrarium/logs/` 底下最新的檔案裡。

<a id="步驟-6了解其他-hook-介面"></a>

## 步驟 6：還有哪些 hook

上面兩個最常用。其他的有：

- 生命週期：`on_load`、`on_unload`、`on_disable`、`on_agent_start`、`on_agent_stop`
- LLM：`pre_llm_call`、`post_llm_call`
- 工具：`pre_tool_dispatch`、`pre_tool_execute`、`post_tool_execute`、`on_call_end`
- sub-agent：`pre_subagent_run`、`post_subagent_run`
- 通知（callback）：`on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`、`on_session_attach`、`on_compact_start`、`on_compact_end`
- 能加上的東西：`get_prompt_content`、`contribute_tools`、`contribute_user_commands`

`pre_*` 可以改內容，或用 `PluginBlockError` 擋下；`post_*` 可以改結果；`on_*` 只是通知，改不了什麼。每一個的參數和更多例子在[外掛](../guides/plugins.md)，能直接執行的在 repo 的 `examples/plugins/`。

## 你學到了什麼

- 外掛管的是模組**之間**的事。最常用的是 `pre_llm_call`（加內容）和 `pre_tool_execute`（擋下或改參數）。
- 要說「不行」就丟出 `PluginBlockError`，模型讀得到原因。
- 在 `config.yaml` 裡用 `plugins:` 接上外掛，寫法和用 `tools:` 接自訂工具一樣：`type: custom`、`module:`、`class:`。
- `priority` 小的先執行。

## 接下來讀什麼

- [第一個套件](first-package.md)：讓別的生物和別人也能用這個外掛。
- [外掛](../concepts/modules/plugin.md)：為什麼要有外掛，以及能拿它做什麼，例如在外掛裡放一隻 agent。
- [外掛指南](../guides/plugins.md)：每一個 hook，都有例子。
- [用法模式](../concepts/patterns.md)：用同樣的辦法做更大的東西，例如會自己判斷的守衛。
---
title: 扩展包
summary: "安装别人做的生物、工具和插件并保持最新；做一个自己的扩展包，检查好，分享出去。"
tags:
  - guides
  - package
  - distribution
---

# 扩展包

别人做好的生物、团队、工具、插件和页面部件，在**资源库**里点一下或敲一条命令就能装上；你自己的也可以用同样的办法分享出去。

KohakuTerrarium 的扩展包就是一个带 `kohaku.yaml` 清单的目录。里面可以放生物、生态瓶、自定义工具、插件、子代理、触发器、I/O 模块、过程性技能、控制器命令、用户斜杠命令、提示词片段、framework hint 覆盖、LLM 预设和服务、语音服务、聊天应用、贴纸、长期任务的种类，以及页面部件。`kt install` 把它装到 `~/.kohakuterrarium/packages/<name>/`，之后用 `@<name>/path` 引用扩展包里的任何东西。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 找扩展包、安装 | **资源库** → **浏览** | | `kt marketplace search`、`kt install @<name>` |
| 从网址、文件夹或 zip 文件安装 | **资源库** → **从来源安装** | | `kt install <网址、文件夹或 zip>` |
| 看装了哪些 | **资源库** → **已安装** | 全屏模式（`ctrl+t`）：设置（`alt+5`） → **扩展包** | `kt list` |
| 更新 | **资源库** → **已安装** → **更新** | | `kt update <name>`、`kt update --all` |
| 卸载 | **资源库** → **已安装** → **卸载** | | `kt uninstall <name>` |
| 改扩展包里的文件 | **资源库** → **已安装** → 铅笔按钮（“编辑 … 的文件”） | | `kt edit @<package>/creatures/<name>` |
| 添加别的市场 | **资源库** → 齿轮按钮（**市场来源**） | | `kt marketplace add` |

## 官方扩展包：`kt-biome`

大多数人装的第一个扩展包是 `kt-biome`。它是个示范扩展包，带生物 `swe`、`researcher`、`general`，生态瓶 `swe_team`、`deep_research`、`adaptive_team`，还有几个插件和工具。

```bash
kt install @kt-biome
kt run @kt-biome/creatures/swe
```

短写法 `@kt-biome` 会到市场里查地址（见下文）。想绕过市场，照样可以用 `kt install https://github.com/Kohaku-Lab/kt-biome.git`。

打包好的 KohakuTerrarium 会附带一份 `kt-biome`。只要你没改过它，更新 KohakuTerrarium 后第一次启动时就会换成新版附带的那一份；退回旧版时，也会换成旧版读得懂的。你改过、链接进来或用 Git clone 的会保持原样，**资源库**的“已安装”页会告诉你有新版，用 `kt update kt-biome` 就能更新。

自己做扩展包时，可以拿 `kt-biome` 当参考。

## 清单：`kohaku.yaml`

```yaml
name: my-pack
version: "0.1.0"
description: "My shared agent components"

creatures:
  - name: researcher           # folder at creatures/researcher/

terrariums:
  - name: research_team        # folder at terrariums/research_team/

tools:
  - name: my_tool
    module: my_pack.tools.my_tool
    class: MyTool

plugins:
  - name: my_guard
    module: my_pack.plugins.my_guard
    class: MyGuard

subagents:
  - name: mapper               # a SubAgentConfig in the module
    module: my_pack.subagents.mapper

io:
  - name: mail_input
    module: my_pack.io.mail
    class: MailInput

triggers:
  - name: webhook
    module: my_pack.triggers.webhook
    class: WebhookTrigger

skills:
  - name: repo-surgery
    path: skills/repo-surgery
    description: Shared repo surgery workflow

commands:
  - name: handoff
    module: my_pack.commands.handoff
    class: HandoffCommand

user_commands:
  - name: deploy
    module: my_pack.user_commands.deploy
    class: DeployCommand

prompts:
  - name: house-rules
    path: prompts/house-rules.md

framework_hints:
  framework.execution_model: |
    Use background work aggressively, but never duplicate it.

llm_presets:
  - name: my-custom-model
    provider: openrouter
    model: qwen/qwen3-8b
    max_context: 40960

python_dependencies:
  - httpx>=0.27
  - pymupdf>=1.24

packages:                       # other packages this one needs
  - "@kt-biome"
  - name: pots                  # when the address is not called like the package
    from: https://github.com/you/pottery.git
```

目录结构：

```
my-pack/
  kohaku.yaml
  creatures/researcher/config.yaml
  terrariums/research_team/terrarium.yaml
  prompts/house-rules.md
  skills/repo-surgery/SKILL.md
  module_words/de.json         # what options are called in German
  my_pack/                     # your Python code; imported from here, no pip install
    tools/my_tool.py
    plugins/my_guard.py
    io/mail.py
    triggers/webhook.py
    commands/handoff.py
    user_commands/deploy.py
```

你的扩展包里以前有、现在去掉了的插件，如果有配置还写着它，条目要继续留在清单里，加上 `replaced_by: <现在该用的插件>`。这样的生物照常启动，用户会看到该改用哪一个，各处列表也不再列出旧插件。没有插件能接替时，改写 `gone: true`。这时用户看到的是条目里的 `description`；`description_i18n` 里有用户的语言，就显示那种语言：

```yaml
# kohaku.yaml
plugins:
  - name: old_jar
    module: my_pack.plugins.old_jar     # what the configs name
    class: OldJarPlugin
    gone: true
    description: "The jar closes by itself now."
```

如果这个插件以前限制过生物，把起限制作用的选项列在 `limits` 下，每一项写上现在由哪个 `plugin.option` 负责这个限制，没有就留空：`limits: {max_flies: feeder.flies}`。分级的选项，真正起作用的那一级也要列出来：`budget.turn_budget.hard`。谁在配置里、保存的对话记录里或“设置”的默认值里设过其中一项，这个限制会继续有效：KohakuTerrarium 为这只生物在新的地方设好，最先告诉用户，并给出该怎么写，文件不会改动。用户自己在新的地方设过的优先。没有新的地方时，用户会看到这个限制已经不起作用了。

跟着限制的两个选项可以写在 `limit_options` 下：`soft` 是用到几成时提醒（没写就是 0.8），`stops` 是只提醒、不停下时设为 false 的那个选项：`limit_options: {soft: warn_at, stops: stop_at_limit}`。

扩展包或清单条目的 `description` 可以在 `description_i18n` 下写其他语言的版本，网页和 ktui 按用户的语言显示：

```yaml
creatures:
  - name: researcher
    description: Looks things up and names its sources
    description_i18n:
      zh-TW: 查資料並附上來源
      de: Schlägt nach und nennt Quellen
```

Python 模块按点号路径解析（`my_pack.tools.my_tool:MyTool`），配置按 `@my-pack/creatures/researcher` 解析。

本扩展包或别的扩展包里的生物，要用清单里列出的东西，写它的 `name`，再加 `type: package`：

<!-- kt-docs: not run: a package of your own -->
```yaml
# creatures/researcher/config.yaml
tools:
  - name: my_tool
    type: package
plugins:
  - name: my_guard
    type: package
    options:
      limit: 5
```

自己改了扩展包，什么时候生效：配置从下一个用这只生物的对话开始生效。Python 代码和 `kohaku.yaml` 要等 KT 的进程下次启动：用 `kt run` 的话，下一次执行命令时就是新的；服务器要 `kt serve restart`；只想重启生物，就点设置 → **行为** → **重启生物**。

清单里没写 `creatures:` 或 `terrariums:` 时，`creatures/` 和 `terrariums/` 下的每个文件夹都算数。

[第一个扩展包](../tutorials/first-package.md)带你从头到尾做一遍；`kt extension new <name>` 可以直接生成教程里那个扩展包。用网页的话，[在 Studio 做第一个扩展包](../tutorials/first-package-in-studio.md)讲怎么把你在那里做的东西打成扩展包。从自己项目里手动复制出来的文件夹，拿到别处用不了：里面的配置写的是 `@/…`，指的是运行者自己的项目。`kt install` 装它时会提醒。

`kt install` 用 `sys.executable -m pip` 安装 `python_dependencies`（有 `requirements.txt` 的话一起装），也就是装进 KohakuTerrarium 运行所在的那个环境。在 launcher 管理的安装（桌面应用）里，如果解释器的 site-packages 只读，或者在 macOS 应用包里面，依赖会改装到 KohakuTerrarium 自己按 ABI 区分的目录（配置目录下的 `runtime/package-deps/<abi>`），并且以当前这一版 KT 自带的库版本作为约束。加 `--no-deps` 可以跳过依赖。某个库装不上时，扩展包本身照样装好：`kt install` 会说缺什么，以退出码 1 结束；网页在那个扩展包上标出来，点**安装它们**（或运行 `kt update <name>`）再试一次。在 Python 里，这个错误是 `PackageLibrariesError`。

`kt update` 和**更新**也会把这些库换成扩展包能接受的最新版，扩展包本身已经是最新时也一样。KohakuTerrarium 自己要用的库不会动；`requirements.txt` 里写了 pip 选项（例如自定义的软件源）时，里面的库也不会动。连不上网络时，扩展包照样更新，并告诉你库没有更新。

有些库 KT 没法为扩展包换版本：扩展包要的版本超出 KT 能用的范围；手机应用里只要版本不兼容就不行，因为那里什么都装不了。这时 `kt install` 和 `kt update` 不会改动任何东西，只提示哪个库、两边各要什么版本、可以怎么办；已经装好的旧版照常能用。Python 里会抛出 `LibraryVersionError`。

自带 Python 的 KT 换上更新的 Python 后，第一次启动时会给所有没用 `--no-deps` 装的扩展包重新装这些库。没网络也照常启动，会告诉你缺库，下次启动再试；`kt doctor` 则马上重试。

### 其他语言的选项

插件和工具的选项叫什么、做什么用，英文写在插件的 [`option_schema()`](plugins.md#插件的设置) 和工具的 `runtime_option_schema()` 里，字段是 `label` 和 `doc`。其他语言放在 `kohaku.yaml` 旁边的 `module_words` 文件夹里，一种语言一个文件：`zh-TW.json`、`zh-CN.json`、`ja.json`、`ko.json`、`de.json`。

<!-- kt-docs: not run: a package of your own -->
```json
{
  "settings.moduleInfo.plugin.my_guard.limit.label": "Grenze",
  "settings.moduleInfo.plugin.my_guard.limit.doc": "So viele Aufrufe sind erlaubt.",
  "settings.moduleInfo.plugin.my_guard.mode.value.block": "Zurückhalten",
  "settings.moduleField.agent_names.label": "Nur für diese Kreaturen"
}
```

| 键 | 内容 |
|-----|------|
| `settings.moduleInfo.<type>.<name>` | 这个模块做什么；清单里没有它的 `description_i18n` 时用这个 |
| `settings.moduleInfo.<type>.<name>.<option>.label` | 选项叫什么；`.doc` 解释它，`.placeholder` 显示在空输入框里 |
| `settings.moduleInfo.<type>.<name>.<option>.value.<value>` | 它的 `values` 里某个值叫什么 |
| `settings.moduleField.<option>.label`、`.doc`、`.placeholder` | 同上，用于扩展包里好几个模块都有的选项 |
| `settings.moduleValue.<value>` | 同上，用于某个值 |

`<type>` 是 `plugin`、`tool`、`native_tool`（由模型服务运行的工具）或 `subagent`。网页、Studio、ktui 和 `/module` 都会显示这些文字。文件里没写的显示英文；读不出来的文件当它不存在。有的键对不上任何模块、选项或值时，`kt validate` 会指出来。KohakuTerrarium 2.x 不读这个文件夹。

### 需要的其他扩展包

你的生物可以在别的扩展包的生物基础上做（`base_config: "@kt-biome/creatures/swe"`），也可以用它的工具。这样的扩展包要写在 `packages:` 下：写 `kt install` 能接受的写法，或者写 `name` 和 `from`。装你的扩展包时，还没装的依赖包会一起装上；缺了依赖包就启动生物，它会给出安装命令。配置里用到、这里却没写的扩展包，安装时会提示。用 Studio 打包时，这个列表它会自己写好。

### 清单里还能放什么

除了 `tools`、`plugins` 和 `llm_presets`，扩展包还能提供：

- `io:`：从扩展包里加载的输入/输出模块类
- `chat_apps:`：用来联系 Gems 的聊天应用（[自定义模块](custom-modules.md#聊天应用)）
- `voice_services:`：听写用户语音或朗读文字的服务（[自定义模块](custom-modules.md#语音服务)）
- `stickers:`：[贴纸包](stickers.md#自己的贴纸包)，写 `name` 和文件夹的 `path`
- `triggers:`：从扩展包里加载的触发器类
- `subagents:`：现成的子代理，每个是某个模块里的一个 `SubAgentConfig`
- `drive_registrations:`：你自己的一种长期任务，写 `name`、`kind`、`module` 和 `class`（[从 Python 使用 Drive](programmatic-drive.md)）。`kt validate` 会检查它；自己创建引擎的程序要传入这个类的实例
- `llm_backends:`：[和模型对话的另一种方式](#自定义-llm-后端llm_backends)
- `ui:`：[页面部件](#网页界面的-uiui)
- `skills:`：生物能发现的过程性技能扩展包（`SKILL.md`）
- `commands:`：控制器的 `##name##` 命令
- `user_commands:`：给人输入的斜杠命令
- `prompts:` / `templates:`：提示词里可复用的 Jinja include 片段
- `framework_hints:`：在扩展包这一级覆盖内置的 framework hint 文字

重名怎么处理，故意分成两种：

- 工具、插件、io、触发器、用户命令和控制器命令共用一个名字空间，重名要么报错，要么显式覆盖；
- 过程性技能例外：后面的覆盖前面的，范围更窄的（项目、用户、生物）盖过扩展包自带的版本。

### 网页界面的 UI（`ui:`）

扩展包可以给网页界面添加设置分区、标签页、侧栏分组、插件侧边面板，以及聊天里工具和触发器的渲染器。每一项都要写明归哪个模块所有，它的组件用 `useOwner()` 和这个模块通信。格式见 [UI 扩展](ui-extensions.md)；`kt extension new <name> --ui` 会生成一个能跑的示例。

### 自定义 LLM 后端（`llm_backends:`）

在内置的 `openai`、`anthropic`、`codex` 等类型之外，扩展包可以加一种新的后端类型，也就是和模型通信的一种传输方式：

```yaml
llm_backends:
  - name: my-transport              # becomes a valid backend_type
    module: my_pack.provider
    class: MyProvider
    display_name: My transport      # optional, shown in Settings
    description: One line for the settings page.
    credentials: api_key            # api_key (default) | external | none
    subscription: false             # optional: a flat plan pays (default: only with external)
    model_discovery: true           # optional, exposes the catalog hook below
    plan_windows: true              # optional, tells what is left of the subscription

llm_presets:
  - name: my-model
    provider: my-transport          # the backend name above
    model: real-model-id
    max_context: 200000
```

这个类要继承 `kohakuterrarium.llm.base.BaseLLMProvider`，再加一个类方法，用解析好的 profile 创建实例：

```python
from kohakuterrarium.llm.base import BaseLLMProvider, LLMConfig
from kohakuterrarium.llm.discovery import DiscoveredModel


class MyProvider(BaseLLMProvider):
    @classmethod
    def from_profile(cls, profile):
        return cls(LLMConfig(model=profile.model))

    async def _stream_chat(self, messages, *, tools=None, **kwargs):
        yield "..."

    @classmethod
    async def discover_models(cls, backend) -> list[DiscoveredModel]:
        rows = await fetch_catalog(backend)  # your transport and credentials
        return [DiscoveredModel(id=row["id"], name=row.get("name", "")) for row in rows]

    @classmethod
    def doctor(cls) -> str:          # optional: shown by `kt doctor --llm my-transport/my-model`
        return "ready"
```

- 所有创建模型的地方都会用到它：`kt run`、YAML 配置、设置页、用 `/model` 切换、压缩用的模型和子代理。
- 装好的扩展包会添加一条同名的供应商记录。它不写进你的 `llm_profiles.yaml`，卸载扩展包后就消失。
- `creature_class: "module:Class"`（或者只写 `module` 里的类名）把后端绑定到一个外部生物类：选它的模型就会创建那种生物，这个后端永远不会当模型用。这时 `class` 可以不写。绑定的条目还有两个可选开关，用来限制模型选择：`exclusive_models: true`（只有这个类的生物能选它的模型）和 `locked_creature: true`（这个类的生物只能选它的模型）。见[外部生物](external-creatures.md)。
- `credentials: external`（或 `none`）表示登录由后端自己处理：KohakuTerrarium 不会向你要 API 密钥，也不保存、不检查；`kt login <name>` 只打印一条提示。
- 请求发出后 20 秒还没有任何回应时，聊天会显示目前对服务所知的情况。供应商可以在 `_stream_chat` 里上报；不上报的话，时间从调用开始算：

  ```python
  from kohakuterrarium.llm.stream.signs import Sign, tell_sign

  tell_sign(Sign.SENT)    # the service has the request
  tell_sign(Sign.WORKS)   # a sign of life
  tell_sign(Sign.THINKS)  # the model thinks
  ```

  [外部生物](external-creatures.md#宿主服务)在 `run_turn` 里用同样的方式上报。
- 错误可以在属性 `refusal`（一个 dict）里说明自己是哪一种。这样聊天、终端和新手引导会用用户的语言显示一个标题和解决办法：

  ```python
  from kohakuterrarium.errors import LLMNotConfiguredError

  def not_signed_in():
      error = LLMNotConfiguredError("my-program is not signed in")
      error.refusal = {"kind": "sign_in", "command": "my-program login"}
      return error
  ```

  `kind` 可以是 `sign_in`（附上要在终端里运行的 `command`）、`program`（程序没装、版本太旧或启动不了）、`credit`、`limit`、`model`，或者 `kohakuterrarium.utils.refusal.OF_A_MODEL` 里的其他种类。`said` 放服务的原话，`note` 放扩展包自己的说明。没带这个属性的错误，按它的 `status_code` 和文字来判断。限额什么时候恢复，从 `error.body = {"error": {"type": "usage_limit_reached", "resets_at": 1790000000}}` 里读。
- 属性 `error_class`（取值是 `kohakuterrarium.llm.recovery.errors.ErrorClass` 之一）决定 KT 出错后怎么办，不管错误文字写了什么：是 `SERVER` 或 `RATE_LIMIT` 时，生物会[等服务恢复](models-and-keys.md#模型没有回答时)再重新请求。不要在供应商代码里自己长时间等待，那样谁也看不到。
- 列出已安装的后端类型时只读清单。请求模型目录时才加载供应商类，带着配置好的 `LLMBackend` 调用这个可选的异步 hook，不需要聊天实例。返回稳定的推理 ID，以及已知的 `max_context`、`max_output`、模态和推理档位。列表由电脑上的程序生成时，`listed_by` 里写的程序名称和版本会显示在列表旁边。返回空列表表示查询成功、但一个模型也没有。目录读不到就抛异常。没实现这个 hook 的扩展包可以用静态预设。
- `DiscoveredModel` 还可以带 `preset=`，一个建议预设字段的 dict：`variation_groups`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`context_window`、`temperature`、`extra_body`、`provider_native_tools`。用户从目录保存模型时，这些字段优先于 KT 推断出来的值（推断依据是同一后端里最接近的同系列预设，或上报的推理档位）。它们和用户预设一样要过检查；不合法的建议会被丢掉并记一条警告日志，改用推断出的草稿。其他键会被忽略。

  ```python
  DiscoveredModel(
      id="real-model-2",
      max_context=400000,
      reasoning_levels=("low", "high"),
      preset={
          "reasoning_effort": "high",
          "variation_groups": {
              "reasoning": {
                  "low": {"extra_body.effort": "low"},
                  "high": {"extra_body.effort": "high"},
              }
          },
      },
  )
  ```
- 有 `plan_windows: true` 时，设置里供应商那一行、`/usage`、`kt usage`，以及被问到的生物，都会显示用户的订阅还剩多少，以时间窗口表示：

  ```python
  from kohakuterrarium.llm import plan_windows

  window = {
      "name": "",               # 适用范围；空字符串：全部
      "minutes": 300,           # 长度；可选
      "used_percent": 41,
      "resets_at": 1790000000,  # 1970 年起的秒数；可选
  }
  plan_windows.keep("my-transport", [window])  # 会阻塞；用回答附带的数据

  @classmethod
  async def plan_windows(cls, backend):        # 可选：有人查看时去问服务
      return [window]
  ```

  `keep` 会取代原有的数据；`whole=False` 时只取代它列出的窗口。数据存在 KT 文件夹里，显示时附上那次回答的时间，窗口重新计算后就消失。第三个参数标明数据属于哪个登录：`plan_windows.kept("my-transport", mark)` 只返回那个登录的数据，供类方法查出现在是谁登录时使用。没有类方法时，KT 显示 `keep` 收到的数据。什么都不知道时返回空列表，服务没回答时抛出异常。这个模块从 KT 3.0.3 开始有；更旧的 KT 忽略这个标志。
- 和内置后端类型重名的条目会被忽略。两个扩展包声明同一个名字则报错。

## 安装方式

### 从市场装（`@name`）

```bash
kt install @kt-biome              # newest non-yanked version
kt install @kt-biome@v4.1.0       # explicit version pin
kt install @myfork/kt-biome       # name restricted to a specific source
```

带 `@` 前缀的写法先到市场（[见下文](#市场与-name-解析)）查出 git 地址，再像 `kt install <git-url>` 一样克隆到 `~/.kohakuterrarium/packages/<name>/`。**`@` 写法不支持可编辑模式**：要先自己克隆，再用 `-e` 安装。

### Git 网址（克隆）

```bash
kt install https://github.com/you/my-pack.git
kt install git@github.com:you/my-pack.git
kt install https://github.com/you/my-pack.git@v0.2.0   # a tag, a branch or a commit
```

克隆到 `~/.kohakuterrarium/packages/my-pack/`。用 `kt update my-pack` 更新；安装时指定了版本的会一直停在那个版本。仓库名和 `kohaku.yaml` 里写的名字不一样时，`@name/…` 用哪个名字都行。

### 本地路径（复制）

```bash
kt install ./my-pack
```

把文件夹复制进去。原文件夹改过之后，要重新装一次。

### Zip 文件

```bash
kt install ./my-pack.zip
kt install https://github.com/you/my-pack/archive/refs/tags/v0.2.0.zip
```

装文件里的扩展包，扩展包放在最外层或某个文件夹里都行。在网页上点**选 zip 文件…**，可以从你手头这台设备选一个。

### 本地路径（可编辑）

```bash
kt install ./my-pack -e
```

生成 `~/.kohakuterrarium/packages/my-pack.link`，指向源目录。改源文件马上生效，不用重装，开发时很方便。

### 有新版的时候

KT 运行期间，最多每天一次检查你的扩展包是不是落后了：市场里的扩展包问市场，从 git 网址装的问它的仓库。KT 自己换了新版本，第一次启动时也会查。打开**资源库**或 ktui 设置里的**扩展包**时，如果上次的结果超过一小时，也会重新查。**设置 → 版本与更新 → 自动更新**选**不自动检查**，每天这一次就停了；打开资源库、运行 `kt doctor` 时照样会查。查不到就什么也不说，也绝不自己安装任何东西。落后的扩展包会在你碰到它的地方提示：

- 首页：一行列出所有这些扩展包的名字，带一个**全部更新**。点**先不要**把它收起来，直到又有别的东西出了新版。ktui、`kt run` 和 `kt resume` 每天提一次这些名字；`kt update --all` 把它们全部更新。
- **资源库** → **已安装**：那个扩展包的行里写着“有新版本 0.4.8”，旁边就是**更新**。
- 聊天的模型列表和**设置** → **模型**里，这个扩展包带来的供应商那里。如果现在这个版本还列不出供应商自己的模型列表，那一行会说新版本可能可以。
- `kt list` 和 `kt doctor`，并给出更新命令；ktui 里在**设置** → **扩展包**。

`kt list` 不联网去问，只说已经知道的情况。链接进来的文件夹（`-e`），KT 会告诉你已经发布到哪个版本，但不提供更新，因为那是你自己的文件夹。安装时指定了确切版本的扩展包也会提示；点它那一行的**更新**就换到最新版。

#### 正在运行的 KT 什么时候用上新版本

新装的扩展包什么都不用做，里面的生物马上就能用。更新扩展包之后，已经在运行的生物手里还是旧的 Python 代码。如果改动的部分根本还没加载过，那就不用管；加载过的话，KT 会等到重启不会丢任何东西的时候，自己把生物重启。对话大约两秒就回来，定时器按原来剩下的时间接着走，页面也一直开着。不管是在页面上点更新、由 [Gems](gems.md) 更新，还是在服务器旁边另开一个终端执行 `kt update`，都一样；接连更新好几次，也只重启一次。

只要还有下面这些（重启会让它们没掉），KT 就先等着：

- 做到一半的一轮、后台命令、排队中的消息；
- 你开着的终端（里面什么都没在跑也算），以及还没跑完的 `!` 命令；
- 生物的浏览器，还有它在电脑上打开着的程序（手机上的应用本来就一直开着，不算）；
- 生物用过其中工具的 MCP 服务器，因为它可能还保留着状态；
- 还没保存的对话，以及一分钟内就要到点的定时计划。
- KT 正在准备的东西，例如正在连接的模型。

等待期间，**资源库**里会有一行字写着在等什么；不想等就点旁边的**现在就换**，做到一半的生物之后会接着做。设置 → **行为** → **重启生物**那里列的也是这些。

其他情况：

- **生物直接在服务器里运行**（`node.process` 是 `same`）：做法一样，只是所有账号的生物一起重启。Python 库换了新版本的话，要等 KT 下次启动才用得上；那一行会注明。
- **Android 手机上的应用**不会自己重启生物：那一行有**现在就换**可以点。
- **开在终端里的 KT**（ktui、`kt run`）不会自己重启。ktui 的设置 → **扩展包**会标出哪些扩展包还在跑旧代码。
- **其他机器**会继续用旧代码，直到那台机器上的 KT 重启；更新时会告诉你。
- **链接的文件夹**（`-e`）是你自己的，你改的东西按[上面](#清单kohakuyaml)说的时间生效。

### 更新 KT 之后

`framework:` 里只写了旧版 KT 的扩展包照样加载。偶尔会有旧扩展包用到这个 KT 里已经没有的部分：它的生物照常启动，只是少了那个工具、插件或触发器，对话、ktui 和 `kt run` 会告诉你是哪个扩展包的哪个版本、它用了什么、现在换成了什么。如果有新版，更新入口就在旁边：网页上是**更新 my-pack**，终端里是一条命令。自己的扩展包要改什么，看[从 2.2 到 3.0](from-2-to-3.md)。

没有网络时，更新会失败，并告诉你连不上谁；已经装好的照常能用。

### 你改过的文件

**更新会保留它们。** 新版本没动过的文件，保持你改后的样子。两边都改了的，以新版本为准，你那份挪到 `~/.kohakuterrarium/package-changes/<package>/<time>/`，更新时会告诉你是哪个文件夹。直接覆盖安装也一样；卸载之后，你改过的文件也会保留在那里。

### 卸载

```bash
kt uninstall my-pack
```

这个扩展包里正在运行的生物会继续运行到对话结束。跟它一起装进来的其他扩展包保留。

## 解析 `@pkg/path`

`@my-pack/creatures/researcher` →

- 有 `my-pack.link`：顺着它指向的目录找。
- 没有：`~/.kohakuterrarium/packages/my-pack/creatures/researcher/`。

`@pkg/...` 引用在加载配置的统一入口处解析，所以凡是读配置的地方都认它：`kt run`、`kt edit`、`kt update`、`base_config:` 继承、配方，还有代码里的加载器：`Agent.build(...)`、`engine.add_creature(...)`、`Terrarium.from_recipe(...)`、`compose.agent(...)`、`Studio.sessions.start_creature(...)`。引用了没装的扩展包会抛 `kt.errors.PackageNotInstalledError`（写明扩展包名，并提示用 `kt install`）；路径跑出扩展包目录会抛 `kt.errors.PackageRefError`。不带扩展包名的 `@/creatures/x` 指你自己项目（Studio 编辑的那个）里的生物。

## 编程 API：`kohakuterrarium.packages`

`kt install` / `kt list` 能做的事，都可以从 `kohakuterrarium.packages` 里导入来用。它是个惰性门面，导入它不会把市场和安装器那一套带进来，用到对应的名字时才加载。

<!-- kt-docs: not run: installs from the network -->
```python
from kohakuterrarium import packages

# Idempotent install; the right call at the top of a batch script.
# Returns the package name; if a package with that name is already
# installed it returns immediately (no version check, even for pins).
packages.ensure("@kt-biome")

# Explicit installs (marketplace spec / git address / folder / zip file):
packages.install_package_spec("@kt-biome@v4.1.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.update_package("my-pack")        # re-resolve or fast-forward; refuses explicit pins
packages.install_package("./my-pack", editable=True)

packages.uninstall_package("my-pack")

# Resolution and enumeration:
path = packages.resolve_package_path("@kt-biome/creatures/swe")
packages.is_package_ref("@kt-biome/creatures/swe")   # True
packages.packages_dir()                   # honours KT_CONFIG_DIR
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

依赖策略：安装函数接受 `deps="auto" | "never"`。默认是 `"auto"`，运行 `sys.executable -m pip`；`"never"` 跳过 Python 依赖，等同于 `--no-deps`。launcher 管理的安装里，如果解释器的 site-packages 只读或在 macOS 应用包里，依赖会装到单独的按 ABI 区分的目录，版本受当前版本自带的库约束。失败时抛 `PackageError` 一族的具体错误（`PackageRefError`、`PackageNotInstalledError`、`PackagePathNotFoundError`），门面里也导出了它们，方便使用。

`packages.ensure(spec)` 只保证扩展包*装了*，不保证版本。要让已经装过的扩展包换到指定版本，调用 `install_package_spec("@pkg@vX.Y.Z")`。

完整的符号列表（清单各项的解析器、查扩展包根目录的函数）见 [Python API 参考](../reference/python.md#扩展包)。

## 市场与 `@name` 解析

[TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是 KohakuTerrarium 扩展包的公共市场。它是一个公开的 GitHub 仓库，里面有一个 YAML 文件（`registry.yaml`），每个扩展包另有一个条目目录。`kt install @<name>` 读这个文件，把名字换成 git 地址，然后照常安装。

框架把索引抓下来缓存在 `~/.kohakuterrarium/marketplace/cache.json`，有效期 1 小时（用 ETag 向上游复核）。安装或更新时，索引超过一分钟就会重新去问。离线又没有缓存：明确报错。离线但有缓存：直接用缓存的数据，只在日志里记一条警告。

### CLI 命令

```bash
kt marketplace            # alias for `list`: show configured sources
kt marketplace list
kt marketplace refresh    # force cache bust + re-fetch
kt marketplace search [query] [--tag <t>] [--author <a>] [--json]
kt marketplace info @<name>

kt marketplace add <url> [--alias <name>]   # add a custom source
kt marketplace remove <url-or-alias>
kt marketplace reset                         # restore the default-only source list
```

### `@` 写法

| 写法 | 装哪个 |
|---|---|
| `@kt-biome` | 第一个收录它的来源里，`kt-biome` 最新的未撤回（non-yanked）版本，优先挑作者声明支持你这个 KohakuTerrarium 的；都没声明时装最新的，并提示你 |
| `@kt-biome@v4.1.0` | 锁定确切版本，`v` 写不写都行（为了能复现，已撤回的版本也能装） |
| `@myfork/kt-biome` | 只从别名为 `myfork` 的来源找 `kt-biome` |

### 配置来源

默认来源只有 TerrariumMarket。可以加一个 fork 或你自己的服务器：

```bash
kt marketplace add https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml --alias myfork
```

多个来源按查找顺序合并，同名的以第一次出现的为准（被盖掉的会记日志）。设置保存在 `~/.kohakuterrarium/marketplace-sources.json`。

也可以用环境变量临时覆盖，不写设置文件：

```bash
KT_MARKETPLACE_SOURCES=https://a.test/r.yaml,https://b.test/r.yaml kt marketplace search
KT_MARKETPLACE_CACHE_TTL=0 kt marketplace search   # bypass cache for this call
```

### 在应用里浏览

网页界面和桌面应用的**资源库**页面有**浏览**（市场，带安装按钮，KT 推荐的排最前）、**已安装**（你的扩展包，可以更新、卸载）和**模块**（各个扩展包带来的东西）。点安装后，后台走的是同一套 `@<name>` 安装流程，所以命令行里执行 `kt install @kt-biome` 和在应用里点安装是同一条代码路径。

## 查看装了什么、能装什么

```bash
kt list                         # installed packages + local creatures
kt info path/or/@pkg/creature   # details of one config
kt extension list               # all tools/plugins/presets from all packages
kt extension info my-pack       # package metadata + what it ships
kt marketplace                  # configured marketplace sources
kt marketplace search           # browse the marketplace (all packages)
kt marketplace search biome     # substring + tag filter
kt marketplace info @kt-biome   # detail view for a marketplace entry
```

看本地装了什么，用 `kt extension list` 最方便；看还能装什么，用 `kt marketplace search`。

## 编辑已安装的配置

```bash
kt edit @my-pack/creatures/researcher
```

用 `$EDITOR` 打开 `config.yaml`（没有就用 `$VISUAL`，再没有用 `nano`；Windows 上是记事本）。可编辑安装的扩展包，改的是源文件；普通安装的扩展包，改的是 `~/.kohakuterrarium/packages/` 下的副本。

## 检查扩展包

`kt validate` 可以在别人安装之前把整个扩展包查一遍：`kohaku.yaml` 能不能读，里面列的每一项能不能加载、类型对不对，每只生物和每个配方能不能创建出来。它不调用模型，也不需要密钥。

```bash
kt validate              # the package in this folder
kt validate ./my-pack
```

```text
kohaku.yaml:14: Class 'MyTol' not found in package my_pack.tools.my_tool; did you mean 'MyTool'?
creatures/researcher/config.yaml:6: Unknown built-in tool: 'raed'
my-pack: faults: 2
```

每个错误占一行，退出码是 `1`。能用但可能出乎意料的情况，比如技能没写 `description`，会单独一行，带“提醒：”（英文是 `note:`），不影响退出码。检查时会导入扩展包里的代码，所以只检查你敢安装的扩展包。在 CI 里这样写：

```yaml
# .github/workflows/check.yml
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: pip install kohakuterrarium
      - run: kt validate
```

`python_dependencies` 里列的库在那里也得装上：检查之前先运行 `kt install .`。

为 2.2 写的扩展包要改什么、怎么让一个扩展包同时支持两个版本，看[从 2.2 到 3.0](from-2-to-3.md)。

## 发布

1. 把仓库推到任意 git 服务器，打一个版本标签：`git tag v0.1.0`，再 `git push --tags`。`kohaku.yaml` 里的 `version:` 写同一个版本号。
2. 把地址发给别人：`kt install https://your/repo.git`。一个扩展包只需要这些就够了。
3. 想让别人在**资源库** → **浏览**里找到它，用 `@your-package` 安装，就把它登记到 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket)。

[分享扩展包](../tutorials/sharing-a-package.md)带你把这三步走一遍。

### 版本管理

让 `version:` 和 git 标签保持一致。对市场里的扩展包，`kt update` 会重新找作者声明支持你这个 KohakuTerrarium 的最新版本（没有版本这样声明时取最新的，并告诉你），然后以事务方式整个换上；直接 git 克隆的扩展包则做 fast-forward。安装时指定了版本的扩展包（`kt install @pkg@v1.2.0`）会停在那个版本，`kt update` 会告诉你；要换版本就再装一次：

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## 运行时怎么找扩展

框架加载生物时，加载器先在生物自己的本地配置里找工具和插件的名字，再到已安装包的清单里找。要用扩展包里声明的工具，在配置里写 `type: package`：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: my_tool
    type: package          # resolved through the `tools:` list in kohaku.yaml
```

扩展包里声明的 I/O 和触发器写法一样：

<!-- kt-docs: needs kt-biome 4.2.0 -->
```yaml
input:
  type: package
  name: mail_input

triggers:
  - type: package
    name: webhook
```

提示词片段用 Jinja include 引入：

```md
{% include "house-rules" %}
```

控制器命令和用户命令则是从扩展包清单里发现的，不是从生物文件夹里。

所以一个扩展包里的生物可以引用另一个扩展包声明的扩展，只要两个扩展包都装了。

## 故障排查

- **`@my-pack/...` 解析不到。** 先用 `kt list` 确认包装上了。可编辑安装的话，看看 `.link` 文件指向的目录还在不在。
- **`kt update my-pack` 显示 “Skipped”。** 链接的文件夹是在原地使用的，复制进来的则没有地址可查。重新安装一次那个文件夹或 zip 文件。
- **更新了，正在运行的 KT 却没变化。** 它在等能重启生物又不会丢东西的时机。**资源库**里写着在等什么，旁边有**现在就换**（[说明](#正在运行的-kt-什么时候用上新版本)）。
- **`kt update` 拒绝更新，说“装的时候指定了版本”。** 因为你安装时指定了那个确切版本。运行 `kt install @my-pack@<newversion>`；想要最新版就运行 `kt install @my-pack`。
- **提示“没有这个仓库，或它是私有的”。** 检查地址。私有仓库要先在运行 KT 的电脑上登录 Git，比如用 `gh auth login`。在终端里 Git 可能会当场要你登录；网页和应用里则不会停下来等。
- **`kt update` 拒绝更新，说“有你自己的修改”。** 这个扩展包是你自己的 git 工作目录，只是链接过来的。到那里提交或放弃修改。
- **`python_dependencies` 没装上。** 确认 `kt install` 有权限往当前环境装包（用 virtualenv 或 `pip install --user`）。launcher 管理的安装里，解释器的 site-packages 只读或在 macOS 应用包里时，依赖装在配置目录下的 `runtime/package-deps/<abi>`，要保证配置目录可写。某个扩展包要的库版本和当前版本自带的冲突时，会报 `PackageError` 并指出冲突在哪。
- **扩展包里的工具被内置工具盖住了。** 没写 `type: package` 的条目指的是内置工具。加上 `type: package`，或者给你的工具换个名字。

## 延伸阅读

- [生物](creatures.md)：把一只生物打成扩展包。
- [自定义模块](custom-modules.md)：编写要随扩展包发布的工具和插件。
- [命令行参考](../reference/cli.md)：`kt install`、`kt list`、`kt extension`。
- [Python API](../reference/python.md#扩展包)：`kohakuterrarium.packages` 门面。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：参考扩展包。

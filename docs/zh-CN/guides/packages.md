---
title: 包
summary: 用 kt install 安装包、kohaku.yaml 清单、@pkg/ 引用，以及发布你自己的包。
tags:
  - guides
  - package
  - distribution
---

# 包

这一页说明怎么安装别人做的生物、工具与插件，以及怎么做自己的包。

KohakuTerrarium 的包就是一个带 `kohaku.yaml` 清单的目录。它可以包含
生物、生态瓶、自定义工具、插件、触发器、I/O 模块、过程性技能、
控制器命令、用户斜杠命令、提示词片段、framework-hint 覆盖和 LLM
preset。`kt install` 把它放到 `~/.kohakuterrarium/packages/<name>/`，
之后用 `@<name>/path` 语法引用包里的任何东西。

概念入门：[边界](../concepts/boundaries.md)。包是框架把“共享可复用
组件”这件事做便宜的方式。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 寻找并安装 | **资源库** → **浏览** | | `kt marketplace search`、`kt install @<name>` |
| 从网址、文件夹或 zip 文件安装 | **资源库** → **从来源安装** | | `kt install <网址、文件夹或 zip 文件>` |
| 看装了什么 | **资源库** → **已安装** | 全屏（`ctrl+t`）的设置（`alt+5`） → **包** | `kt list` |
| 更新 | **资源库** → **已安装** → **更新** | | `kt update <name>`、`kt update --all` |
| 卸载 | **资源库** → **已安装** → **卸载** | | `kt uninstall <name>` |
| 修改包的文件 | **资源库** → **已安装** → **编辑文件** | | `kt edit @<package>/creatures/<name>` |
| 加入另一个市场 | **资源库** → 齿轮 **市场来源** | | `kt marketplace add` |

## 官方包：`kt-biome`

大多数人安装的第一个包是 `kt-biome`，一个示范包，内含生物 `swe`、
`researcher`、`general`，生态瓶 `swe_team`、`deep_research`、`adaptive_team`，
外加若干插件和工具。

```bash
kt install @kt-biome
kt run @kt-biome/creatures/swe
```

`@kt-biome` 这个短写法经市场解析（见下文）；想绕开市场的话，
`kt install https://github.com/Kohaku-Lab/kt-biome.git` 照样可用。

自己造包的时候，把 `kt-biome` 当参考来研究。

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

packages:                       # 这个包需要的其他包
  - "@kt-biome"
  - name: pots                  # 网址的名称和包不同时
    from: https://github.com/you/pottery.git
```

目录布局：

```
my-pack/
  kohaku.yaml
  creatures/researcher/config.yaml
  terrariums/research_team/terrarium.yaml
  prompts/house-rules.md
  skills/repo-surgery/SKILL.md
  module_words/de.json         # 选项的德文名称
  my_pack/                     # 你的 Python 代码；KT 从这里导入，不用 pip 安装
    tools/my_tool.py
    plugins/my_guard.py
    io/mail.py
    triggers/webhook.py
    commands/handoff.py
    user_commands/deploy.py
```

你的包以前有、现在没有的插件，把它的条目留在清单里，写上 `replaced_by: <现在该用的插件>`。设置里还写着它的生物照样启动，用户会读到该换成哪一个，各处的列表不再列出旧的。没有别的插件接替时改写 `gone: true`，用户读到的就是这个条目的 `description`，`description_i18n` 里有的话用他的语言：

```yaml
# kohaku.yaml
plugins:
  - name: old_jar
    module: my_pack.plugins.old_jar     # 设置里写的
    class: OldJarPlugin
    gone: true
    description: "The jar closes by itself now."
```

如果这个插件曾经限制生物，就把起限制作用的选项写在 `limits` 下，并写上现在由哪个 `插件.选项` 负责，没有就留空：`limits: {max_flies: feeder.flies}`。选项分几级时，也写上真正起作用的那一级：`budget.turn_budget.hard`。在设置文件、保存的会话或“设置”的默认值里设过它的人，会最先读到这个上限已经无效，直到在新的地方设好为止。

包或其中一项的 `description`，可以用 `description_i18n` 写成其他语言；网页和 `kt-ui` 显示用户的那一种：

```yaml
creatures:
  - name: researcher
    description: Looks things up and names its sources
    description_i18n:
      zh-TW: 查資料並附上來源
      de: Schlägt nach und nennt Quellen
```

Python 模块按点路径解析（`my_pack.tools.my_tool:MyTool`）。配置经
`@my-pack/creatures/researcher` 解析。

这个包或别的包里的生物，用 `name` 加上 `type: package` 使用清单列出的东西：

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

改了之后：配置从下一个使用那只生物的会话生效。Python 代码和 `kohaku.yaml` 从 KT 的进程下次启动时生效：`kt run` 就是下一次命令；服务器用 `kt serve restart`；生物有自己的进程时，也可以用设置 → **行为** → **重新启动生物**。

清单没有写 `creatures:` 或 `terrariums:` 时，`creatures/` 和 `terrariums/` 下的每个文件夹都算。

[第一个包](../tutorials/first-package.md)会带你完整走一遍；`kt extension new <name>` 会替你写出那个包。在网页上，[Studio 能把你做的东西做成包](../tutorials/first-package-in-studio.md)。从自己的项目手动复制出来的文件夹在别处不能用：它的配置文件写的是 `@/…`，指的是运行的人自己的项目。`kt install` 会提醒这件事。

`python_dependencies`（加上 `requirements.txt`，如果有）由
`kt install` 通过 `sys.executable -m pip` 安装，也就是装进
KohakuTerrarium 自己运行的环境。在 launcher 管理的安装（桌面应用）
里，如果解释器的 site-packages 不可写或属于 macOS 应用，会改装进 KohakuTerrarium
私有的按 ABI 分的目录（配置目录下的 `runtime/package-deps/<abi>`），
并用当前 release 自带的库版本作为约束。传 `--no-deps` 可以跳过。有库装不上时，包本身还是会放好：`kt install`
会说缺了什么并以代码 1 结束，网页会标在那个包上，按**安装它们**（或运行
`kt update <name>`）就会再试一次。在 Python 里，这个错误是 `PackageLibrariesError`。

自带 Python 的 KT 换了新的 Python 时，会在第一次启动时重新安装这些库，用 `--no-deps` 装的包除外。没有网络时照常启动，并说明缺了哪些包的库，下次启动再试；`kt doctor` 会立即再试一次。

### 其他语言的选项

插件和工具的选项叫什么、是什么意思，用英文写在插件的 [`option_schema()`](plugins.md) 和工具的 `runtime_option_schema()` 里：`label` 和 `doc`。其他语言写在 `kohaku.yaml` 旁边的文件夹 `module_words` 里，每种语言一个文件：`zh-TW.json`、`zh-CN.json`、`ja.json`、`ko.json`、`de.json`。

<!-- kt-docs: not run: a package of your own -->
```json
{
  "settings.moduleInfo.plugin.my_guard.limit.label": "上限",
  "settings.moduleInfo.plugin.my_guard.limit.doc": "最多允许几次调用。",
  "settings.moduleInfo.plugin.my_guard.mode.value.block": "拦下",
  "settings.moduleField.agent_names.label": "只给这些生物"
}
```

| 键 | 说的是 |
|-----|------|
| `settings.moduleInfo.<type>.<name>` | 模块做什么；清单里有它的 `description_i18n` 时以那个为准 |
| `settings.moduleInfo.<type>.<name>.<option>.label` | 选项的名称；`.doc` 是说明，`.placeholder` 显示在空的输入框里 |
| `settings.moduleInfo.<type>.<name>.<option>.value.<value>` | `values` 里一个值的名称 |
| `settings.moduleField.<option>.label`、`.doc`、`.placeholder` | 同上，用于包里几个模块都有的选项 |
| `settings.moduleValue.<value>` | 同上，用于一个值 |

`<type>` 是 `plugin`、`tool`、`native_tool`（由模型的服务运行的工具）或 `subagent`。网页、Studio、`kt-ui` 和 `/module` 都会显示这些文字。文件没写到的显示英文；读不了的文件当作不存在。`kt validate` 会指出对不上任何模块、选项或值的键。KohakuTerrarium 2.x 不读这个文件夹。

### 需要的其他包

生物可以建立在别的包的生物上（`base_config: "@kt-biome/creatures/swe"`），也可以用它的工具。把那个包写在 `packages:` 下面：写 `kt install` 收的东西，或写 `name` 和 `from`。安装你的包时，还没有的会一起装好；缺了它就启动生物时，错误里会有安装它的命令。配置文件用到、这里却没写的包，安装时会提醒。Studio 做包时会自己写好这个清单。

### 其他清单槽位

除了 `tools`、`plugins` 和 `llm_presets`，包还可以提供：

- `io:`：经包解析的输入/输出模块类
- `chat_apps:`：用来联系 Gems 的聊天应用（[自定义模块](custom-modules.md#聊天应用)）
- `stickers:`：[贴纸包](stickers.md#自己的贴纸包)，写 `name` 和文件夹的 `path`
- `triggers:`：经包解析的触发器类
- `skills:`：可被生物发现的过程性技能包（`SKILL.md`）
- `commands:`：控制器的 `##name##` 命令
- `user_commands:`：人可以敲的斜杠命令
- `prompts:` / `templates:`：可复用的 Jinja include 提示词片段
- `framework_hints:`：包级别的内置 framework-hint 文案覆盖

冲突策略是刻意分两套的：

- 工具/插件/io/触发器/用户命令/控制器命令共用一个名字命名空间，
  冲突按错误处理或要求显式覆盖；
- 过程性技能是例外：后到者赢，作用域更窄的
  （项目/用户/生物）覆盖包里自带的副本。

### 网页界面的 UI（`ui:`）

包可以为网页界面加入设置分区、标签页、侧栏分组、插件侧边面板，以及聊天中的工具 / 触发器渲染器。每一项贡献都指明它的所有者模块，它的组件用 `useOwner()` 与那个所有者通讯。schema 见 [UI 扩展](ui-extensions.md)；`kt extension new <name> --ui` 会生成一个可以运行的示例。

### 自定义 LLM 后端（`llm_backends:`）

包可以在内置的 `openai`、`anthropic`、`codex` 等类型之外，新增一种后端类型
（与模型通信的传输层）：

```yaml
llm_backends:
  - name: my-transport              # 成为一个合法的 backend_type
    module: my_pack.provider
    class: MyProvider
    display_name: My transport      # 可选，在设置页显示
    description: 设置页上的一行说明。
    credentials: api_key            # api_key（默认）| external | none
    subscription: false             # 可选：由固定方案支付（默认：只有 external）
    model_discovery: true           # 可选，让下面的模型目录可以列出

llm_presets:
  - name: my-model
    provider: my-transport          # 上面的后端名
    model: real-model-id
    max_context: 200000
```

该类继承 `kohakuterrarium.llm.base.BaseLLMProvider`，并提供一个从已解析
profile 构建实例的类方法：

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
        rows = await fetch_catalog(backend)  # 你自己的连接和凭证
        return [DiscoveredModel(id=row["id"], name=row.get("name", "")) for row in rows]

    @classmethod
    def doctor(cls) -> str:          # 可选：由 `kt doctor --llm my-transport/my-model` 显示
        return "ready"
```

- `creature_class: "module:Class"`（或 `module` 中的类名）把后端绑定到外部生物类：选择它的模型会构建该生物，后端从不被当作模型使用；此时 `class` 可省略。已绑定条目的两个可选标志限制模型选择：`exclusive_models: true`（只有该类的生物可以选择它的模型）与 `locked_creature: true`（该类的生物只能选择它的模型）。参见[外部生物](external-creatures.md)。
- 所有构建模型的路径都会使用它：`kt run`、YAML 配置、设置页、`/model`
  切换、压缩模型以及子代理。
- 已安装的包会提供一个同名的供应商记录。它不会写入你的
  `llm_profiles.yaml`，卸载包后即消失。
- `credentials: external`（或 `none`）表示后端自行处理登录：
  KohakuTerrarium 不会为它索取、保存或检查 API 密钥，`kt login <name>`
  只打印一条提示。
- 20 秒都没有回答时，聊天会说明对服务所知的情况。供应商可以在 `_stream_chat` 里告知；没有告知时，时间从调用开始算：

  ```python
  from kohakuterrarium.llm.stream.signs import Sign, tell_sign

  tell_sign(Sign.SENT)    # 服务收到了请求
  tell_sign(Sign.WORKS)   # 有动静
  tell_sign(Sign.THINKS)  # 模型在思考
  ```

  [外部生物](external-creatures.md)在 `run_turn` 里用同样的方式告知。
- 错误可以用属性 `refusal`（一个字典）说明自己是什么。聊天、终端和首次设置就会用用户的语言显示标题和处理办法：

  ```python
  from kohakuterrarium.errors import LLMNotConfiguredError

  def not_signed_in():
      error = LLMNotConfiguredError("my-program is not signed in")
      error.refusal = {"kind": "sign_in", "command": "my-program login"}
      return error
  ```

  `kind` 是 `sign_in`（附上在终端里执行的 `command`）、`program`（没有安装、版本太旧或无法启动）、`credit`、`limit`、`model`，或 `kohakuterrarium.utils.refusal.OF_A_MODEL` 里的其他种类。`said` 是服务的原话，`note` 是包自己的话。没有这个属性的错误，按 `status_code` 和文字判断。额度什么时候恢复，从 `error.body = {"error": {"type": "usage_limit_reached", "resets_at": 1790000000}}` 读取。
- 属性 `error_class`（`kohakuterrarium.llm.recovery.errors.ErrorClass` 的其中一个）决定 KT 在错误之后怎么做，不看文字：`SERVER` 或 `RATE_LIMIT` 会让生物[等服务恢复](models-and-keys.md#模型没有回答时)再问一次。不要在供应商里自己等很久，用户看不到。
- 发现阶段只读取清单；模块在第一次构建该后端的 profile 时才导入。
- 在后端条目里写 `model_discovery: true`，并在类上提供异步类方法
  `discover_models(cls, backend) -> list[DiscoveredModel]`
  (`kohakuterrarium.llm.discovery.discovery.DiscoveredModel`)，设置页和 CLI 就能列出该后端的模型。
  `DiscoveredModel` 可以带 `preset=`，即建议的 preset 字段字典：`variation_groups`、
  `reasoning_effort`、`service_tier`、`max_context`、`max_output`、`context_window`、
  `temperature`、`extra_body`、`provider_native_tools`。用户从目录保存模型时，这些字段
  优先于 KT 推断的值（同一后端上最接近的同系列 preset，或上报的推理档位）。它们和用户
  preset 经过同样的检查；无效的建议会被丢弃并记录警告，改用推断出的草稿。其他键会被忽略。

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
- 与内置后端类型同名的条目会被忽略。两个包声明同一个名字会报错。

## 安装方式

### 市场 spec（`@name`）

```bash
kt install @kt-biome              # newest non-yanked version
kt install @kt-biome@v4.1.0       # explicit version pin
kt install @myfork/kt-biome       # name restricted to a specific source
```

`@` 前缀形式经市场（[见下文](#市场与-name-解析)）解析成 git URL，
然后像 `kt install <git-url>` 一样克隆到
`~/.kohakuterrarium/packages/<name>/`。**`@` spec 不支持可编辑模式**：
先克隆，再用 `-e` 安装。

### Git 网址（克隆）

```bash
kt install https://github.com/you/my-pack.git
kt install git@github.com:you/my-pack.git
kt install https://github.com/you/my-pack.git@v0.2.0   # tag、分支或 commit
```

克隆到 `~/.kohakuterrarium/packages/my-pack/`。用 `kt update my-pack` 更新；指名版本安装的会留在那个版本。仓库的名称和 `kohaku.yaml` 写的不一样时，`@name/…` 两个名称都能用。

### 本地路径（复制）

```bash
kt install ./my-pack
```

把文件夹复制进去。原来的文件夹有改动时，再安装一次。

### Zip 文件

```bash
kt install ./my-pack.zip
kt install https://github.com/you/my-pack/archive/refs/tags/v0.2.0.zip
```

安装文件里的包，放在最上层或某个文件夹里都可以。在网页上，**选 zip 文件…**会从你手边这台设备上传。

### 本地路径（可编辑）

```bash
kt install ./my-pack -e
```

写一个指向源目录的 `~/.kohakuterrarium/packages/my-pack.link`。源里的
修改立即可见，不需要重装。开发迭代时非常好用。

### 有新版的时候

KT 运行时，最多一天一次会查你的包是不是落后了：市场的包问市场，从 git 网址装的问它的仓库。
KT 换成新版后，第一次启动就会去问。问不到就什么都不说，也不会自己安装。落后的包会在你用到它的地方说出来：

- 第一页：一行列出所有落后的包，旁边是**全部更新**。按**先不要**就收起来，直到又有别的新版。
  ktui、`kt run` 和 `kt resume` 一天说一次；`kt update --all` 会全部更新。
- **资源库** → **已安装**：那一行写着“已经有 0.4.8”，旁边就是**更新**。
- 聊天的模型列表与 **设置** → **模型**，在这个包带来的供应商那里。如果现在的版本还不能列出供应商自己的模型列表，
  那一行会说新版可能会带来。
- `kt list` 与 `kt doctor`，附上取得新版的命令；ktui 在 **设置** → **软件包**。

`kt list` 不会去问任何人，只说已经知道的。链接的文件夹（`-e`）只说出已发布的版本，不提供更新，因为那是你自己的文件夹。
指定版本安装的包也会说；这时按那一行的 **更新** 就会换成最新版。

运行中的 KT 会继续用已经加载的 Python 代码。更新之后，页面会说哪些包的新代码要等 KT 下次启动才会用到。

### 更新 KT 之后

`framework:` 只写了旧版 KT 的包还是会加载。偶尔有旧包用到这个 KT 已经没有的部分：它的生物照样启动，
只是少了那个工具、插件或触发器。会话、ktui 和 `kt run` 会说出是哪个包、哪个版本、用到什么、现在改用什么。
有新版时，更新就在旁边：页面上是 **更新 my-pack**，终端里是命令。你自己的包要改什么，见
[从 2.2 到 3.0](from-2-to-3.md)。

没有网络时，更新会失败并说出连不上哪里；已经安装的照常运作。

### 你改过的文件

**更新会保留它们。** 新版本没动到的文件，维持你改过的样子。两边都改了的，用新版本的，你的那份放到 `~/.kohakuterrarium/package-changes/<包>/<时间>/`，更新时会告诉你文件夹在哪里。盖过去重新安装也一样；卸载后，你改过的文件也留在那里。

### 卸载

```bash
kt uninstall my-pack
```

正在运行的生物会继续到会话结束。它带进来的其他包会留着。

## 解析 `@pkg/path`

`@my-pack/creatures/researcher` →

- 若存在 `my-pack.link`：跟随指针。
- 否则：`~/.kohakuterrarium/packages/my-pack/creatures/researcher/`。

`@pkg/...` 引用在配置加载的咽喉处解析，所以所有消费者都统一接受
它们：`kt run`、`kt edit`、`kt update`、`base_config:` 继承、配方，
以及编程式加载器：`Agent.build(...)`、`engine.add_creature(...)`、
`Terrarium.from_recipe(...)`、`compose.agent(...)`、
`Studio.sessions.start_creature(...)`。引用未安装的包抛
`kt.errors.PackageNotInstalledError`（会点名包名并提示 `kt install`）；
离开包目录的路径抛 `kt.errors.PackageRefError`。
`@/creatures/x` 没有包名，指的是你自己项目（Studio 编辑的那个）里的生物。

## 编程 API：`kohakuterrarium.packages`

`kt install` / `kt list` 能做的事都可以从
`kohakuterrarium.packages` 导入。这是个惰性门面，导入它不会拖进
市场 / 安装器那一摞东西，碰到那些名字时才加载。

<!-- kt-docs: not run: installs from the network -->
```python
from kohakuterrarium import packages

# Idempotent install: the right call at the top of a batch script.
# Returns the package name; if a package with that name is already
# installed it returns immediately (no version check, even for pins).
packages.ensure("@kt-biome")

# Explicit installs (marketplace spec / git URL / local dir):
packages.install_package_spec("@kt-biome@v4.1.0")
packages.install_package("https://github.com/you/my-pack.git")
packages.update_package("my-pack")        # git pull --ff-only; refuses pins
packages.install_package("./my-pack", editable=True)

packages.uninstall_package("my-pack")

# Resolution and enumeration:
path = packages.resolve_package_path("@kt-biome/creatures/swe")
packages.is_package_ref("@kt-biome/creatures/swe")   # True
packages.packages_dir()                   # honours KT_CONFIG_DIR
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

依赖策略：安装函数接受 `deps="auto" | "never"`
（默认 `"auto"`，运行 `sys.executable -m pip`；`"never"` 跳过 Python
依赖，相当于 `--no-deps`）。launcher 管理的安装里，如果解释器的
site-packages 不可写或属于 macOS 应用，则会装进私有的按 ABI 分的目录，并约束到
release 自带的版本。失败抛 `PackageError` 家族的类型化错误
（`PackageRefError`、`PackageNotInstalledError`、
`PackagePathNotFoundError`），门面里有重导出，用起来方便。

`packages.ensure(spec)` 只保证*存在*，不保证版本：要把特定版本压到
已有安装上，调用 `install_package_spec("@pkg@vX.Y.Z")`。

完整符号列表（清单槽位解析器、包根查询）见
[Python API 参考](../reference/python.md#包)。

## 市场与 `@name` 解析

[TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) 是
KohakuTerrarium 包的公共市场。它就是一个公开的 GitHub 仓库，内含一个
YAML 文件（`registry.yaml`）和每个包一个的条目目录。`kt install
@<name>` 读这个文件把名字解析成 git URL，然后照常安装。

框架抓取索引并缓存在 `~/.kohakuterrarium/marketplace/cache.json`，
TTL 一小时（用 ETag 对上游再验证）。冷缓存 + 离线 = 明确报错。
热缓存 + 离线 = 静默回退到缓存数据，并记一条警告日志。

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

### Spec 语法

| 形式 | 解析为 |
|---|---|
| `@kt-biome` | 第一个列出它的源里最新的未撤回 (non-yanked) 版本，优先选作者标明支持你的 KohakuTerrarium 的版本；都没标明时安装最新的并提示 |
| `@kt-biome@v4.1.0` | 精确版本锁定，`v` 写不写都可以（为了可复现，允许已撤回的版本） |
| `@myfork/kt-biome` | 限定从别名为 `myfork` 的源解析 `kt-biome` |

### 配置源

默认源列表只有 TerrariumMarket。要加一个 fork 或你自己的服务器：

```bash
kt marketplace add https://raw.githubusercontent.com/<owner>/<repo>/main/registry.yaml --alias myfork
```

源按查找顺序合并；同名包第一次出现者胜（遮蔽会记日志）。设置持久化
在 `~/.kohakuterrarium/marketplace-sources.json`。

环境变量覆盖（一次性，不写设置文件）：

```bash
KT_MARKETPLACE_SOURCES=https://a.test/r.yaml,https://b.test/r.yaml kt marketplace search
KT_MARKETPLACE_CACHE_TTL=0 kt marketplace search   # bypass cache for this call
```

### 从应用里浏览

网页界面与桌面应用的 **资源库** 页面有 **浏览**（市场，可以直接安装，KT 推荐的排在最前面）、
**已安装**（你的包，可以更新与卸载）与 **模块**（包带来的内容）。背后跑的是同一套 `@<name>` 安装流程，所以 CLI 里的
`kt install @kt-biome` 和应用里点安装 走的是同一条代码路径。

## 发现类命令

```bash
kt list                         # 已安装的包 + 本地生物
kt info path/or/@pkg/creature   # details of one config
kt extension list               # all tools/plugins/presets from all packages
kt extension info my-pack       # package metadata + what it ships
kt marketplace                  # configured marketplace sources
kt marketplace search           # browse the marketplace (all packages)
kt marketplace search biome     # substring + tag filter
kt marketplace info @kt-biome   # detail view for a marketplace entry
```

`kt extension list` 是查看本地装了什么最省事的方式；
`kt marketplace search` 则是查看有什么可装的对应物。

## 编辑已安装的配置

```bash
kt edit @my-pack/creatures/researcher
```

用 `$EDITOR` 打开 `config.yaml`（回退到 `$VISUAL`，再到 `nano`；Windows 上是记事本）。
可编辑安装改的是源；普通安装改的是
`~/.kohakuterrarium/packages/` 下的副本。

## 检查包

`kt validate` 在别人安装之前检查整个包：`kohaku.yaml` 能不能读、列出的每个部分能不能加载而且种类正确、每只生物和每份配方能不能组装。它不调用模型，也不需要密钥。

```bash
kt validate              # 当前文件夹里的包
kt validate ./my-pack
```

```text
kohaku.yaml:14: my_pack.tools.my_tool 里没有 MyTol；你是不是要写 MyTool？
creatures/researcher/config.yaml:6: 没有“raed”这个内置工具
my-pack：2 个错误
```

每个错误一行，退出码是 `1`。能用但可能出乎意料的事，例如技能没有 `description`，会以“提醒：”列出，不影响退出码。包的代码会被导入，所以只检查你也愿意安装的包。在 CI 里：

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

`python_dependencies` 列出的库在那里也要装好：检查之前先执行 `kt install .`。

为 2.2 写的包：[从 2.2 到 3.0](from-2-to-3.md) 说明要改什么，以及怎么用一个包同时支持两个版本。

## 发布

1. 把仓库推到任何 git 服务器，并打上版本：`git tag v0.1.0`，再 `git push --tags`。`kohaku.yaml` 里的 `version:` 写同一个号码。
2. 分享网址：`kt install https://your/repo.git`。包要的就只有这样。
3. 想让别人在**资源库** → **浏览**找到，并用 `@your-package` 安装，就上架到 [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket)。

[分享包](../tutorials/sharing-a-package.md)会带你走完这三步。

### 版本管理

让 `kohaku.yaml` 的 `version:` 和 git 标签保持同步。`kt update` 会把
市场包换成上述规则选出的版本；普通 git 克隆则做 `git pull`。指名版本安装的包（`kt install @pkg@v1.2.0`）会留在
那个版本，`kt update` 会这样告诉你；要换版本就再安装一次：

```bash
kt install @my-pack@v0.2.0   # exactly this version, and stay on it
kt install @my-pack          # the newest one, and `kt update` works again
```

## 运行时的扩展发现

框架加载生物时，加载器先在生物自己的本地配置里查工具/插件名，再查
已安装包的清单。包声明的工具在配置里通过 `type: package` 引出：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: my_tool
    type: package          # resolved through the `tools:` list in kohaku.yaml
```

包声明的 I/O 和触发器也是同一套写法：

```yaml
input:
  type: package
  name: mail_input

triggers:
  - type: package
    name: webhook
```

提示词片段从 Jinja include 解析：

```md
{% include "house-rules" %}
```

控制器/用户命令则从包清单里发现，而不是生物文件夹。

这样一个包里的生物就能引用另一个包声明的扩展，只要两个包都装了。

## 故障排查

- **`@my-pack/...` 解析失败。** 先 `kt list` 确认包装了。可编辑安装
  要检查 `.link` 文件指向的目录还在。
- **`kt update my-pack` 显示 “skipped”。** 链接的文件夹直接在原处使用，复制进来的没有网址可以问。请再安装一次那个文件夹或 zip 文件。
- **更新了，但运行中的 KT 没有变。** 包新的 Python 代码要等 KT 下次启动才会用到；更新时会说明。
- **`kt update` 说 "installed at pinned version"。** 你安装时指名了那个版本。执行
  `kt install @my-pack@<新版本>`，要最新的就用 `kt install @my-pack`。
- **“没有这个仓库，或它是私有的”。** 检查地址。私有的要先在运行 KT 的电脑上登录 Git，例如用 `gh auth login`。在终端里 Git 可以问你账号；从网页或 app 安装时不会停下来等你输入。
- **`kt update` 说 "local modifications"。** 这个包是链接到你自己的 git 文件夹。请在那里提交或丢弃修改。
- **`python_dependencies` 没装上。** 确认 `kt install` 在当前环境有
  安装包的权限（用 virtualenv 或 `pip install --user`）。在 launcher
  管理的安装里，如果解释器的 site-packages 不可写或属于 macOS 应用，依赖会装进配置
  目录下的 `runtime/package-deps/<abi>`，确认该配置目录可写。包要求
  的版本和 release 自带的库版本冲突时，会抛带冲突说明的 `PackageError`。
- **包工具被内置工具遮住了。** 没有 `type: package` 的条目是内置工具。加上
  `type: package`，或给你的工具改名。

## 另请参阅

- [生物](creatures.md)：打包一只生物。
- [自定义模块](custom-modules.md)：编写要发布的工具/插件。
- [命令行参考](../reference/cli.md)：`kt install`、`kt list`、`kt extension`。
- [参考 / Python API](../reference/python.md#包)：`kohakuterrarium.packages` 门面。
- [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)：参考包。

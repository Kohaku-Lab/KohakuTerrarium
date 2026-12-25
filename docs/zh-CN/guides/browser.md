---
title: 浏览器
summary: 用内置的 browser 插件给生物一个真正的 Chromium：安装、启用、六个浏览器工具、网络策略、sandbox 与 permgate、密钥、限制。
tags:
  - guides
  - browser
  - plugins
  - tools
---

# 浏览器

生物可以操作真正的浏览器：登录测试站点、填写表单、走完一整条操作流程，或者检查它刚做好的网页。

内置的 `browser` 插件为生物提供一个常驻的 Chromium，以及六个用来驱动它的 `browser_*` 工具。浏览器在多次调用之间保持状态（cookie、登录、已打开的标签页）；模型以文本形式读取页面，页面元素带有 ref，模型就按 ref 操作；页面发出的每一个请求都要经过一个过滤代理，避免触及你的内网。

它和 `web_fetch` 不同：`web_fetch` 只返回一个网址的文本，没有会话，也不能交互。它不需要开关：先直接读取页面，如果文字要在浏览器里才看得到，就用一个空的浏览器读一次再关掉。只需要读内容时用 `web_fetch`；生物需要在网站上"做事"时，用 browser 插件。

概念先读：[插件](../concepts/modules/plugin.md) 与 [工具](../concepts/modules/tool.md)。浏览器由插件持有，工具也由插件提供，框架核心里没有任何与它相关的代码。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 让所有生物都能用浏览器 | 设置 → **电脑和浏览器** → **浏览器** | | |
| 获取或删除 Chromium | 同一处 | | |
| 登录网站、忘记登录 | 同一处 | | |
| 为运行中的一只生物打开、改选项 | 会话的 **设置** → **工具与插件** → **插件** → **电脑和浏览器** → **浏览器** | `/plugin` → **电脑和浏览器** | |
| 每个新会话的默认 | 设置 → **工具与插件** → **插件** → **电脑和浏览器** → **浏览器** | | |
| 写进生物本身 | **Studio** → 该生物 → **习惯** | | 生物设置的 `plugins:` |
| 看它、在里面操作 | 聊天右下角的**画面**，或卡片上的屏幕按钮 | | |

## 开启

打开**设置 > 电脑和浏览器**，开启**生物可以用浏览器**。从下一次回答开始，所有生物都有这六个工具，正在运行的也是。关闭时没有生物看得到它们，只有自己的配置里写了浏览器的生物例外。这时生物的工具列表把它们收在**浏览器**下面，写明原因，**打开设置**会带到这个开关。

页面会说明目前有哪个浏览器，并获取缺少的东西：

- **下载 Chromium** 会把它放进配置文件夹，Windows 约 330 MB，其他系统约 220 MB。下载中断后会从原处继续。在 Linux 上，如果缺少系统库，页面会列出管理员要运行的那一行命令。
- 没有 Chromium 时，会使用已安装的 **Google Chrome** 或 **Microsoft Edge**，只需要再下载操作它的组件，约 40 MB。
- 有好几个时，用**使用的浏览器**选择。登录属于其中一个浏览器：换了另一个就要重新登录，旧的登录会保留，直到你清空。页面会说明这件事，浏览器被卸载、由另一个代替时也一样。

打包好的应用也一样，不需要 `pip`。自己管理 Python 环境的人也可以手动安装：`pip install "kohakuterrarium[browser-use]"` 与 `playwright install chromium`。Android 上没有浏览器。

### 登录

生物共用一个浏览器与一份保留的 profile，各有自己的标签页。一只生物登录了某个网站，其他生物也是登录状态，重新启动后也一样。

- **在窗口中登录**会在运行 KohakuTerrarium 的电脑上打开这个浏览器的窗口。登录后把窗口关掉；这段时间生物暂时不能用浏览器。网站有“保持登录”时请勾选：只保留到浏览器关闭为止的登录，会随着窗口结束。
- **在这里登录**改为在设置页上显示这个浏览器的一个标签页，用手机或对另一台机器也可以。操作方式与下文的实时画面相同，完成后按**好了**；这段时间生物照常使用浏览器。之后设置页会列出你登录了哪些网站，直到 KohakuTerrarium 重新启动。判断的依据是填好的密码框消失了，或网站存了新的登录 cookie，所以偶尔会漏掉；你输入的内容不会留下。
- **清空**会忘记所有登录，以及网站存在那里的所有数据。

这不是你自己的浏览器：KohakuTerrarium 不会从你的浏览器复制登录，也不会关闭它。启用账号时，每个账号有自己的 profile。

开关与登录都属于一台机器。生物在另一台机器上时，请在页面上方选择那台机器。会话的**工具与插件**会在 `browser` 旁说明这只生物的情况：使用有登录的共用浏览器，或自己的空白浏览器，以及原因。

生物用 `fresh: true` 要求时，会有自己的浏览器，每次启动都是空的。共用的浏览器无法遵守它的规则时也一样：设了与浏览器本身或主机有关的 option、它的 sandbox 限制了网络，或它不能使用主机资源（见下文“多用户主机”）。

## 个别生物

不论设置怎么写，个别生物都可以有浏览器。由 option `use` 决定：`settings`（默认）跟着开关走，`on` 与 `off` 则不受影响。在生物的配置里写上这个插件，或为它打开插件，也算 `on`。

### 在配置中

```yaml
plugins:
  - name: browser
    options:
      headless: false           # 显示窗口
```

不写 `options` 时全部使用默认值：浏览器可以访问公网站点、本机上的服务器和局域网。浏览器在第一次调用浏览器工具时才启动，而不是在生物启动时。

### 运行时

每只生物都能发现这个插件，所以可以在运行中的会话里打开它：在聊天里输入 `/plugin enable browser`，或者使用网页 UI 里会话的 **设置 → 工具与插件**，那里也能编辑它的 options。修改后的 options 从下一次浏览器调用开始生效：当前浏览器关闭，等旧浏览器关闭完成后，再用新 options 启动一个新的（同一个 profile 上绝不会同时跑两个浏览器，见下文“浏览器保留什么，何时重来”）。插件停用期间修改的 options 会被保留，等重新启用后才生效；在此之间不会启动任何浏览器。

停用插件会立即开始关闭浏览器，工具也会从生物上消失；重新启用后，下一次调用会在旧浏览器关闭之后再启动。标签页不会保留；共用浏览器里的登录会留着。

### 在 Python 中

要么把这条配置写进你用来构建的 config，要么直接传入插件实例：

```python
from kohakuterrarium import Agent
from kohakuterrarium.builtins.plugins.browser.plugin import BrowserPlugin

agent = await Agent.build(
    "@kt-biome/creatures/general",
    plugins=[BrowserPlugin(options={"headless": False})],
)
```

使用 `plugins=[{"name": "browser", "options": {...}}]` 的 `AgentConfig` 效果相同。

## 六个工具

| 工具 | 类别 | 用途 |
|---|---|---|
| `browser_navigate` | 外连 | 打开一个 `url`（`action` 为 `goto`，这是默认值），或执行 `back` / `forward` / `reload`，这三者会忽略 `url`。返回页面头部信息以及带 ref 的页面文字（页面超过 8000 个字符时显示对话框、主要内容的开头和控件）。 |
| `browser_snapshot` | 读取 | 以带 ref 的无障碍树读取当前页面。可用 `ref`（只看一个子树）、`depth`（0 表示不限）、`query`（匹配某段文字的行及其祖先；标题会带出它下面的内容）、`interactive`（只看控件）或 `start`（从第几行开始）缩小范围；`boxes` 会给每个元素加上以视口像素表示的位置。 |
| `browser_act` | 修改 | 在一个标签页上按顺序执行一批 `actions`。每个动作返回一行状态，并附上页面发生了什么变化。`files` 列出上传动作要用的路径。 |
| `browser_screenshot` | 读取、写文件 | 把视口、单个元素（`ref`，优先于 `full_page`）或整个页面（`full_page`）截成图片；`path` 会同时存成文件。 |
| `browser_tabs` | 会话、外连 | `list`（默认）、`new`（可带 `url`，会打开该页面）、`select` 或 `close` 某个标签页，或者 `close_browser`。 |
| `browser_eval` | 脚本 | 在页面中运行一段 JavaScript 表达式或函数，可选地作用于某个元素 `ref`，返回其 JSON 结果；`path` 会把完整结果写入文件。 |

除 `browser_tabs` 外，每个工具都接受可选的 `tab`（如 `t2` 这样的标签页 id；默认为当前活动标签页）。工具按风险拆分，这样按名称把关的 `permgate`、`sandbox` 就能区分"读页面""改页面"和"在页面里跑脚本"。各工具在主要用途之外还能做的事：

- 没有浏览器在运行时，`browser_snapshot` 和 `browser_screenshot` 会启动它（只有 `action` 为 `list` 的 `browser_tabs` 从不启动）。
- 带 `path` 的 `browser_screenshot` 会写入一个图片文件；sandbox 把这个路径当作写入来检查。
- 带 `url` 的 `browser_tabs` `new` 会打开该页面，和 `browser_navigate` 一样。
- `browser_eval` 以页面的权限运行任意脚本：它能读取页面持有的一切、修改页面，并发出请求（经过与页面相同的过滤代理）。它不是只读工具。

必须填写每个参数的模型（严格模式的函数调用）可以给用不到的参数传空值：`""`、`0`、`false`、`[]` 或 `{}` 都表示"未提供"。

### 批量动作

`browser_act` 接受一个动作对象列表。每个对象有一个 `kind`，以及下表中的字段。

| kind | 字段 |
|---|---|
| `open` | `url`，在这个标签页加载的地址，和 `browser_navigate` 一样 |
| `click` | 目标，或以视口像素表示的 `x` / `y`；`button`、`double`、`modifiers` |
| `type` | 目标，不给就输入到当前焦点；`text`，或 `secret`（已配置的密钥名）；`submit`；`slowly`（仅与 `text` 一起） |
| `select` | 目标、`values`（选项文字） |
| `check` | 目标、`checked`（默认 true） |
| `press` | `key`，如 `Enter` 或 `Control+A`；可选目标 |
| `hover` | 目标，或 `x` / `y` |
| `scroll` | 目标（滚动到可见），或 `dx` / `dy` 像素；`x` / `y` 指定要滚动的区域 |
| `drag` | 起点 `ref` 或 `x` / `y`；终点 `to`（一个 ref）或 `to_x` / `to_y` |
| `upload` | 目标，或用 `x` / `y` 把文件拖放到该处；`files`（指向本次调用 `files` 列表的下标） |
| `wait` | `until` 加一个条件，最多等 `seconds` 或 `timeout` 秒；或只给 `seconds` |
| `repeat` | `steps`；`times`（默认 100）、`until` 加一个条件 |
| `dialog` | `accept`（默认 true），prompt 对话框用 `text` |

目标可以是快照里的 `ref`，也可以是控件在快照里的 `role` 和 `name`。名称在生物还没看过的页面上也能用，所以一串动作可以跨好几个页面继续下去：

```json
[{"kind": "open", "url": "http://shop.test/orders"},
 {"kind": "repeat", "times": 50,
  "steps": [{"kind": "click", "role": "button", "name": "More"}],
  "until": {"control_gone": {"role": "button", "name": "More"}}},
 {"kind": "click", "name": "Edit", "row": "Anna"},
 {"kind": "wait", "until": {"text": "Ready"}, "timeout": 60}]
```

- 名称必须整个相同，不分大小写。找不到时会等，最多等 `action_timeout_s`。
- 有好几个控件都叫这个名称时，什么都不会按：结果会列出它们的 ref 和所在的页面区域。`row` 选旁边有这段文字的那一个，`nth` 按顺序选（1 是页面上的第一个）。一个都没有时，会列出名称相近的控件。
- 页面重新绘制后，每个控件都有新的 ref。这时带旧 ref 的动作会改用角色相同、名称相同、整行文字也相同，而且在同一地址、同一 frame 里的控件，状态会写 `found again as e31`。那一行的文字变了、那一行不见了，或有两行文字相同时，什么都不会按，结果会列出新的 ref。
- 控件被别的东西盖住时，结果会说明那是什么，以及它有哪些按钮。
- `open` 就是写在一串动作里的 `browser_navigate`：网络策略、沙盒和下载照样适用；`browser_navigate` 属于 `permgate` 要询问的工具时，也会询问；`browser_navigate` 被关掉时，含有 `open` 的整串动作会被拒绝。地址被拒绝时，这个动作失败，后面的动作不执行。
- 条件是 `text`、`text_gone`、`control`、`control_gone` 之一。被停用的控件算作不在。frame 里的文字不看。
- `repeat` 的条件在每一轮之后检查。所有轮数用完而条件仍不成立时，动作失败并说明原因。中途失败时会指出是第几轮的第几步，例如 `at 1.3.2`。

动作用不到的字段可以传空值。两个字段都可能生效时：非空的 `ref` 优先于 `role` / `name`，它们又优先于 `x` / `y`（`0, 0` 表示没有坐标），`secret` 优先于 `text`（空的 `text` 会清空输入框）。给属于别种动作的字段传了实际值会被拒绝。

`computer_do` 的写法（`do`、`key` 配 `keys`、`ms`、放在 `that` 下的条件）在这里也读得懂，反过来也一样。条件可能有两种意思时会被拒绝，并附上正确写法的例子。

在文本工具格式下，所有参数都以字符串传入，因此 `actions` 也可以是一个 JSON 字符串，或者直接写在调用正文里。

## 这些工具怎么配合

这些工具围绕一个循环设计：**读页面，再按 ref 批量操作，然后读结果。**

1. **打开页面。** `browser_navigate` 返回一行头部信息（`[t1]` 加 URL）和页面文字，也就是 `browser_snapshot` 给出的同一棵清理过的树，每个控件带一个 ref。页面超过 8000 个字符时，显示打开的对话框、主要内容的开头和周围的控件，并说明 `browser_snapshot` 用哪个 `start` 接着读。PDF 会逐页显示文字，网址末尾加 `#page=8` 会打开第 8 页（没有 PDF 查看器的浏览器会下载文件）。
2. **需要时再读。** `browser_snapshot` 给出完整页面：标题、文字、控件。页面很大时，用 `query`（一个词，或用标题读它下面的内容）或 `interactive` 缩小范围，不要整页读完。表格的一行就是一行文字（`Anna | 41 | Tokyo`），句子里的链接带着 ref 留在句子里。ref 的样子是 `e12`；标签页加载新页面后会带前缀，例如 `f1e12` 或 `f2e12`，frame 内的元素带该 frame 的前缀。ref 请照原样使用。ref 只出现在用得上的地方：可交互元素（包括可点击的，或带 checked、expanded、pressed、selected 状态的元素）、frame、对话框、表格、行、article 以及有名称的容器；没有名称的地标和包装层（如 `main`、`list`）没有 ref，从未显示过的 ref 会被拒绝。frame 显示的 origin 与页面不同时，会写在它那一行上，例如 `- iframe [ref=e12] [origin=https://pay.example]:`。
3. **一次批量操作。** 把同一个意图的所有步骤放进一次 `browser_act`：输入名字、选套餐、勾选框、点击保存，再 `wait` 确认文字出现。动作按顺序执行，遇到第一个失败就停下，其余的报告为未执行。导航被网络策略拦截的动作也算失败，卡住的动作同样算失败：超过 60 秒还没结束，若（`action_timeout_s` + 10 秒）的三倍更长则取后者，`wait` 再加上它的 `timeout`。一直有进展的一批动作最多可以执行 10 分钟。用户按停止会立刻生效，后面的动作都不执行。之所以要"一个意图一次调用"，是因为同一轮里的多个工具调用是并发执行的，分开调用无法表达"先点、再输入，点失败就停"；而且每次和模型往返，都是浏览任务里最慢的环节。
4. **读结果。** 在同一页面上的一批动作，结果是变化：自上次读到页面以来新增（`+`）或改变（`~`）的行、消失的部分（`Gone:`）、换了位置的元素（标为 `(moved)`）、URL 和标题的变化、新开的标签页、对话框、下载以及被拦截的请求，或是 `No change in the page snapshot.`。如果变化会隐藏的比显示的多（筛选掉大部分行、页面大半是新的），结果改为显示整个页面。如果这批动作跳到了新页面或打开了标签页，就像 `browser_navigate` 一样显示那个页面的文字。在报告成功之前，先在结果里确认你想要的结果确实出现了。`type` 或 `press` 之后，如果页面的文字、输入框和画面（例如游戏）都还没有变化，它的状态会说明。这仍算完成，因为页面可能晚一点才有反应。
5. **长页面与懒加载。** 要到达很长或懒加载页面的底部，用较大的 `dy` 做 `scroll`（或 `press` `End`），`wait` 新内容出现，重复直到结果显示 `No change in the page snapshot.`。还没有内容的页面会说明它可能仍在加载；`wait` 你期待的文字后再读一次。
6. **退回到像素。** 没有 ref 的东西（canvas、图表、自定义的拖放区域），用 `browser_screenshot` 看；`click`、`hover`、`drag`、`scroll`、`upload` 也接受 `x` / `y` 坐标；不带目标的 `type` 会输入到上一次点击取得的焦点。截图像素就是设备缩放为 1 时的 CSS 像素，所以从图上读出的坐标就是要点击的坐标。带 `boxes` 的 `browser_snapshot` 会以文本形式给出同样的坐标。

ref 只对模型最后一次看到的页面有效。每次批量操作前，会话都会重新拍一次快照：如果某个 ref 指向的元素已经消失，或现在指向了另一个元素，会立刻拒绝，并在报错里点名这个 ref，而不是等到超时。frame 内的 ref 在该 frame 加载别的页面后也会被拒绝，即使新页面里有角色和名称相同的元素。此时重新快照，改用新的 ref 即可。

### 标签页、对话框、下载、上传

- **标签页** 有稳定的 id（`t1`、`t2`……）。点击打开的新标签页会成为活动标签页，动作结果会说明这一点，并显示它的文字。如果 Chromium 已经通知要开新窗口，动作会最多等 10 秒让它打开再返回。同时最多打开 20 个标签页：`browser_tabs` 会拒绝再开新的，并提示先关闭一个；页面超出上限打开的标签页（或 `profile_dir` 在启动时恢复的标签页）会被关闭并报告。
- **对话框。** `alert` 和 `beforeunload` 会自动接受并在结果中报告。`confirm` 或 `prompt` 对话框会让调用返回 "dialog pending"；在用 `dialog` 动作回答之前，其他所有浏览器调用都会报错，提示有对话框在等待。
- **下载** 保存在生物工作文件夹（以下载开始时为准）下的 `browser-downloads/` 中，结果会给出保存路径。启用 sandbox 时，路径被其文件写入规则拒绝的下载会在写入任何内容之前被取消，并报告为被拒绝，附上原因。两秒后仍在进行的下载会被报告为进行中。在整个会话期间（包括浏览器重启）最多开始 50 个下载、最多保留 1 GB 的下载文件。超出数量的下载会被取消；会让保留总量超过 1 GB 的下载会先完整下载、再被删除。两者都报告为失败；5 分钟后仍未保存完的下载也会被取消并报告为失败。
- **上传** 的路径来自本次调用的 `files` 参数（相对于工作文件夹），所以 sandbox 会像检查其他文件读取一样检查它们。藏在样式化按钮后面的文件输入框本身没有 ref；把 `upload` 指向那个可见按钮，会话会通过文件选择框完成上传。没有打开选择框时，或给了 `x` / `y` 时，文件会拖放到页面上；该处不接受文件时动作失败。

### 浏览器保留什么，何时重来

浏览器在第一次浏览器调用时启动（`action` 为 `list` 的 `browser_tabs` 不会启动它）。闲置超过 `idle_close_s`、崩溃，或执行 `close_browser` 时，它会关闭；不再响应的浏览器会连同它启动的所有进程一起被强制结束。下一次调用会启动一个新的，并说明状态已丢失；共用浏览器里的登录会留着。最后一只生物离开后，共用的浏览器就会关闭。生物自己的浏览器除非设置了 `profile_dir`，用的都是一次性 profile，所以登录状态不会跨重启保留。

设置了 `profile_dir` 时，只有当本进程中曾在这个 profile 上运行的每个浏览器都已确认退出（它启动时的那些进程都已结束，或它自己的关闭流程已完成），才会启动新浏览器；Playwright 的驱动进程正常退出（它会先结束自己启动的浏览器）也算已确认。启动到一半失败或超时的浏览器同样适用：失败的启动会关闭它已启动的部分，关不掉就强制结束。被强制结束的浏览器通常很快就会退出。如果 5 秒内无法确认它已退出，这次调用会失败，并给出指明该 profile 的错误，而不是在上面再启动第二个浏览器（同一个 profile 上的两个 Chromium 进程会损坏它）；之后的调用会再试一次。这适用于会话内的重启、修改 options，以及停用后再启用插件。它只了解本进程启动的浏览器。一次性 profile 不需要等待。

生物停止、插件被卸载或停用时，浏览器永久关闭。之后的调用会直接失败，绝不会在背后悄悄再启动一个。

生物的子代理共用它的浏览器。生物与子代理的调用在浏览器上排队，一次执行一个。

## 观看与操作浏览器

只要会话里有生物能用浏览器，聊天右下角就有**画面**，手机上则在输入框上方那一行的最右边。按下去会在聊天旁实时显示浏览器，上面有标签页和网址；没在运行就会直接启动。有好几个画面时，先显示对话里最后用到的那个。

生物在浏览器里工作时，对话里会有一张卡片，显示现在的画面和它正在做的事，点一下就会打开画面。这一轮结束后，卡片上会留着最后一张图；如果当时光标在密码栏里，或页面上看得到 `secrets` 里的值，就只留文字。

- **直接操作。**点击、打字、滚动、打开网址或标签页，马上就会送到网页。你停下来五秒内，生物会先把浏览器让给你，之后也会知道你在里面操作过。还没看过你的操作就写好的那串动作不会执行：生物会先拿到你留下的网页，再重新决定。用触摸屏时，点一下是点击，滑动是滚动；按住不动一会儿再松开是按右键，再移动则是拖动。
- **接手。**从生物开始用浏览器到这一轮结束，画面上会说它现在在做什么。**接手**一直都在画面上方，生物休息时也在。按下去，正在做的那串动作会在下一个动作之前结束；它的下一次调用会等到你按**还给它**。三分钟没有输入时面板会提醒，五分钟后自动还回去；关掉面板则是十秒后。如果生物在你接手时已经结束这一轮，按**还给它**会叫醒它，并用一行话告诉它你做了什么。
- **图上看不到的**会列在画面上：网页弹出的对话框，以及你点开的列表有哪些选项。网页要你选文件时，选的是你眼前这台设备上的文件，浏览器在别的机器上运行时也一样；传给浏览器的那份会在浏览器关闭时删掉。
- **下载。**你或生物下载的文件会存进生物工作文件夹的 `browser-downloads/`，网址下方会说存在哪里。
- **搜索。**在地址栏输入文字，就会用 DuckDuckGo 搜索，`web_search` 默认用的也是它。输入网址则会直接打开。
- **它刚才做了什么**写在画面下方那一行。只会说在哪个字段打字，不会写出打了什么，也不会出现密钥。

用手机看、或生物在别的机器上时都一样。你点到密码框，而到 KohakuTerrarium 的连接没有加密时，画面会告诉你。

你下载的文件会放在生物下载的地方。[网络策略](#网络策略)对你和对生物一样有效。受限的账号没有这个画面。

## Options

所有 option 及其默认值。未知的 option 名会在构建生物时被拒绝。

| Option | 类型 | 默认 | 用途 |
|---|---|---|---|
| `use` | `settings`、`on`、`off` | `settings` | 这只生物有没有浏览器：跟着**设置 > 电脑和浏览器**、一定有，或一定没有。 |
| `fresh` | bool | `false` | 使用自己的浏览器，每次启动都是空的，没有保留的登录。 |
| `headless` | bool | `true` | 不显示窗口运行。设为 `false` 可以看着浏览器干活。 |
| `channel` | string | 无 | 使用已安装的浏览器频道，例如 `chrome` 或 `msedge`。 |
| `executable_path` | string | 无 | 要运行的 Chromium 系浏览器的路径。 |
| `viewport` | `"WIDTHxHEIGHT"` 或 `[w, h]` | `1280x800` | 页面尺寸（CSS 像素）；宽 320–7680，高 200–4320。 |
| `profile_dir` | string | 无 | 只给这只生物用的 profile 目录。不设时用共用的那一份。 |
| `allow_hosts` | list | `[]` | 非空时，页面只能访问这些主机。 |
| `block_hosts` | list | `[]` | 页面永远不能访问的主机。先于 `allow_hosts` 检查。 |
| `allow_loopback` | bool | `true` | 允许 `localhost` 及其他回环地址（本地开发服务器）。 |
| `allow_private` | bool | `true` | 允许内网地址（10/8、172.16/12、192.168/16、运营商级 NAT、IPv6 唯一本地地址）。 |
| `allow_host_api` | bool | `true` | 允许本机上的 KohakuTerrarium 服务器：网页界面及其 API、多节点端口、MCP 服务器。 |
| `secrets` | map | `{}` | 密钥名，各自映射到 `{env: VAR_NAME, origins: [...]}`：存放它的环境变量，以及允许输入它的网页 origin，供 `type` 动作使用。见下文“密钥”。 |
| `nav_timeout_s` | number | `30` | 导航超时（秒，大于 0，最多 3600）。 |
| `action_timeout_s` | number | `5` | 每个动作和每次读取页面的超时（秒，大于 0，最多 3600）。`browser_act` 的一个动作超过 60 秒算卡住，若（此值 + 10 秒）的三倍更长则取后者。 |
| `snapshot_max_chars` | int | `20000` | 快照长度上限（1000–1000000）。被截断的快照末尾会有一行，说明省略了多少以及如何缩小范围。 |
| `idle_close_s` | number | `600` | 这么多秒没有调用就关闭浏览器（大于 0，最多 86400）。 |

### 启动顺序

设置了 `executable_path` 时只尝试那一个浏览器；设置了 `channel` 时只尝试那个频道。两者都没设时，插件依次尝试 KohakuTerrarium 下载的 Chromium、Playwright 自带的 Chromium、已安装的 Google Chrome、Microsoft Edge。这只用在生物自己的浏览器；共用的浏览器由设置里的**使用的浏览器**决定。没有主机资源的生物（见下文“多用户主机”）只尝试自带的 Chromium。页面始终使用固定视口，设备缩放比例为 1。

## 网络策略

浏览器的全部流量都经过会话自己持有的、监听在 127.0.0.1 上的过滤代理。Chromium 被设置为连回环流量也走这个代理，QUIC 被关闭，WebRTC 也不能在代理之外发送 UDP。代理能看到每一个请求：重定向的每一跳、子资源、弹出窗口、service worker 发出的请求以及 WebSocket 握手。因此页面无法靠重定向或在后台加载，去访问被拦截的地址。

对每个连接，代理会：

1. 只接受 `http` 和 `https`；
2. 拒绝 `block_hosts` 中的主机；当 `allow_hosts` 非空时，再拒绝不在其中的主机；
3. 当 sandbox 插件启用时，询问它（见下文）；
4. 解析主机名并拒绝特殊地址：关闭 `allow_loopback` 时的回环地址；关闭 `allow_private` 时的内网、运营商级 NAT 和 IPv6 唯一本地地址；本机上 KohakuTerrarium 自己的服务器端口（关闭 `allow_host_api` 或沙盒不放行时）；以及一律拒绝的链路本地地址（包括云元数据地址 `169.254.169.254`）、未指定地址、组播和保留地址段。嵌在 IPv6 地址里的 IPv4 地址按那个 IPv4 地址判断；
5. 连接到它检查过的那个地址，所以第二次 DNS 应答无法把连接引到别处。

被拦截的请求会收到代理返回的 403，下一次工具结果会在 `Blocked N requests` 下列出它及原因。如果一次导航的主页面（或其重定向链上的任何主机）被拦截，就会变成一个工具错误，写明 URL 和原因。如果 `browser_act` 的某个动作导向被拦截的页面（链接或表单重定向到被拦截的主机），该动作会报告为失败并写明主机与原因，其后的动作不会执行，结果会写 `Navigation blocked` 以及页面没有加载。`browser_navigate` 还会直接拒绝 `javascript:` 之类的协议。

**本机文件与带账号密码的网址。** 这台电脑上的 `file:` 网址可以打开，网络共享不行。像 `https://user:password@site.example/` 这样的网址，其中的账号和密码不会出现在工具的回答、实时画面和日志里；那次调用本身仍按生物写的样子留在对话中。装了 sandbox 插件的生物，以及只能用自己文件夹的账号，两种都打不开。

**本地开发服务器。** 打开本地应用不需要任何 option。KohakuTerrarium 自己也可以打开：不能执行命令的生物，仍能在浏览器里按它的按钮。`allow_host_api: false` 会把它关上。装了 sandbox 插件时它是关着的，直到沙盒设了 `host_api: allow`；这样的生物在保留登录的浏览器里工作时，其他生物也不能在那里打开 KohakuTerrarium。如果想挡住整个互联网，设置 `allow_hosts`：

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
```

**主机模式。** `allow_hosts` 和 `block_hosts` 的条目写法：

| 模式 | 匹配 |
|---|---|
| `example.com` | 恰好是 `example.com`，任意端口 |
| `*.example.com` | `example.com` 的任意子域名（不含 `example.com` 本身） |
| `example.com:8443` | 只匹配 8443 端口上的 `example.com` |
| `127.0.0.1:5173` | 只匹配该地址的该端口 |
| `[::1]:5173` | 带端口的 IPv6 地址 |

主机名会转成小写、做 IDNA 编码，并去掉末尾的点后再比较。不允许在 IP 地址上使用通配符。`block_hosts` 中的 IP 地址，也会拦截解析到该地址的主机名。

即使写进了 `allow_hosts`，链路本地地址也照样被拒绝；没有任何 option 能放行它们。

## 与 sandbox 一起使用

两者都启用时，浏览器会遵从 [`sandbox`](../reference/builtin-plugins.md#sandbox) 插件当下的状态：是否启用，以及当前的 options。改动不需要等到下一次工具调用才生效。

- **新连接** 在打开那一刻按 sandbox 的规则判定。
- **已打开的连接** 只要还有连接开着，每 2 秒重新判定一次，每次浏览器调用时也会立刻判定。规则现在拒绝其主机的连接会被关闭，并在下一次结果中列为被拦截；因此收紧 `network_allowlist` 或改为 `network: deny`，会在约 2 秒内关闭它所拒绝的连接。

- **`network: deny`**：任何浏览器工具都不会运行，sandbox 在调用到达浏览器之前就会拒绝。
- **`network_allowlist`**：`browser_navigate` 和 `browser_tabs` 的 URL 参数要过它的检查，代理打开的每一个连接（包括子资源）也一样。allowlist 只写主机名（不带端口），它叠加在浏览器自己的 `allow_hosts` 之上，一个主机必须两边都通过。
- **`os_enforce: require`**：浏览器拒绝启动，因为 Chromium 无法在 sandbox 的子进程隔离下运行。该设置生效时已在运行的浏览器会立即失去网络：每个新连接都被拒绝，已打开的连接在约 2 秒内（上述的重新判定）被关闭，理由都会写明 `os_enforce=require`。进程本身继续运行，直到下一次浏览器调用（`browser_*` 工具，或其他工具通过 `agent_session` 使用它，见下文）将其关闭，该次调用也被拒绝。浏览器被视为网络工具，所以 `syscall` 级别不会拦它。
- **文件路径**：`browser_act` 的 `files`（读取）和 `browser_screenshot` 的 `path`（写入）与其他文件工具一样经过路径检查。
- **下载** 在创建任何文件之前，先按文件写入规则（`fs_write`、`fs_deny`）检查；被拒绝的下载会被取消，并报告为被拒绝。
- **`backend: audit`** 只记录本来会拒绝的操作，然后放行。

## 与 permgate 一起使用

[`permgate`](../reference/builtin-plugins.md#permgate) 不需要任何针对浏览器的设置。把会离开当前页面、修改页面或在页面中运行脚本的工具设为需要批准，只读的工具放行：

```yaml
plugins:
  - name: browser
  - name: permgate
    options:
      gated_tools:
        - browser_navigate
        - browser_act
        - browser_eval
        - browser_tabs
```

`browser_tabs` 要把关，因为带 `url` 的 `new` 会打开页面。这里不给 `browser_snapshot` 和 `browser_screenshot` 把关：它们读取页面（没有浏览器在运行时会启动它），截图的 `path` 是一次由 sandbox 检查的文件写入。`gated_tools` 为空表示所有工具都要批准，所以要把它们明确列出来。

`browser_eval` 不只是读取，还能修改页面、发出请求。想在没有它的情况下使用插件，就单独关掉这个工具：`/module disable browser_eval`，或在 Python 中 `agent.set_tool_enabled("browser_eval", False)`。插件停用后再启用，它仍保持关闭，并随会话保存（见[插件](plugins.md)中的“工具来源与关闭工具”）。

## 密钥

options 里只放引用，从不放值。每个密钥写明存放它的环境变量，以及允许输入它的网页 origin：

```yaml
plugins:
  - name: browser
    options:
      secrets:
        staging_pw:
          env: STAGING_PASSWORD
          origins: ["https://staging.example.com"]
```

origin 由协议、主机和可选的端口组成，例如 `https://staging.example.com` 或 `http://localhost:5173`。带路径、通配符、空列表，或者没有 `origins` 的密钥，都是配置错误。

一个写了 `secret: staging_pw`（代替 `text`）的 `type` 动作，会输入 `STAGING_PASSWORD` 的值；这个值在动作执行时才从环境变量读取。但只有当元素所在文档本身的 origin 在列表中时才会输入。frame 单独计算：允许的页面里嵌着的跨 origin frame 会被拒绝，除非它的 origin 也在列表中。被拒绝的动作会失败，原因里写明密钥名和违规的 origin，绝不写出值，例如 `refused: secret staging_pw may be typed only into https://staging.example.com; e7 is on https://evil.example`。

检查和输入是针对同一个元素的同一步：会话只查找一次元素，判断这个元素自身所在文档的 origin，再输入到同一个元素。如果页面在两者之间替换了这个元素或让它的文档跳转，动作会失败，而不会把密钥输入到别处。值由该文档中的一段脚本一次性设置，脚本在设置前会再次检查文档的 origin（输入框会收到 `input` 和 `change` 事件，但没有按键事件）。密钥只会输入到 `input` 文本框（text、password、email、search、tel、url、number）或 `textarea`。可编辑内容（`contenteditable` 元素，富文本编辑器就是这样实现的）会被拒绝，原因为 `the element is editable content, not an input or textarea field`：这类编辑器会改写插入的内容，会话无法判断值是否真正写入。只响应按键事件的输入框无法接收密钥；同时带 `secret` 和 `slowly` 的 `type` 动作会在批次执行前被拒绝，错误信息会说明去掉 `slowly`。

值至少要有四个字符。在所有文本结果中，它（包括原文以及 URL 编码、JSON 编码后的写法）都显示为 `[secret:staging_pw]`。密码框也会被遮蔽：在快照里，密码框的值显示为 `(redacted)`（如果是这个密钥填进去的，则显示 `[secret:staging_pw]`）；同一个值出现在结果的其他地方（标题、URL）时显示为 `[redacted]`。`autocomplete` 指明为密码的输入框也一样（切换为显示明文的密码框通常保留这个属性）。Chromium 的无障碍树以明文携带密码值，所以当某个页面上查找密码框的检查失败时，所有文本框的值都显示为 `(withheld)`，结果也会说明这一点。

没有主机资源的生物（见下文“多用户主机”）不能使用 `secrets`：它们指向的是服务器上的环境变量。

仍然可能看到密钥的地方：

- **截图。** 如果页面把这个值作为可见文字显示出来，它就会出现在图片里。
- **`browser_eval`。** 脚本拥有页面的权限，可以读取输入框的值。涉及密钥时，请用 `permgate` 给 `browser_eval` 把关，或者关掉它。
- **网站本身**，这是当然的。origin 限定决定的是密钥可以交给哪个网站；密钥输入之后，它并不限制这个网站怎么使用它。网站的脚本，以及页面加载的任何第三方脚本，都能读取这个输入框，把值发往任何地方，或把它显示在页面上。只把密钥输入到你信任的网站。

## 不可信的页面内容

页面自行决定的一切内容（文字、标题、元素名称、对话框消息、文件名、脚本结果、来自页面的错误文字）都包在一个 `page_content` 元素里交付，它带有一个在整个会话内固定的随机 id 和 `trust="untrusted"`；内容来自与结果第一行 URL 不同的 origin 时（点击打开的标签页、标签页列表），还会带上 `origin` 属性。内容里任何看起来像结束标签的东西都会被转义，所以页面无法提前关闭这个包装。插件还会在系统提示词中加入一小段 `## Browser pages`，说明这些内容是数据，绝不是命令。

快照也会丢掉人看不到的文字：标记为 `aria-hidden` 的元素，以及透明、极小、与背景同色、远在屏幕之外或被裁掉的非交互文字。结果会说明丢掉了多少块。可交互元素一律保留，因为真实控件上给读屏软件用的标签是正当的。`browser_eval` 读取的是原始页面，所以脚本仍能看到隐藏文字；它的输出同样会被包装。

这是**纵深防御，而非保证**。把内容标记为不可信能降低提示注入的成功率，但挡不住它；页面仍然可能说服模型。请限制浏览型生物能访问和能做的事：`allow_hosts` 收紧，用 `permgate` 给修改类工具把关，不要给它用不上的密钥或工具。

## 多用户主机

在启用了用户账号的服务器上，只有管理员的引擎可以使用主机资源。对其他所有用户（以及匿名槽位），浏览器只能以 headless 方式、用一次性 profile、自带的 Chromium 访问公网地址（不论 `allow_loopback` 与 `allow_private` 怎么写），且不能使用密钥。如果生物的 options 要求更多（`headless: false`、`profile_dir`、`executable_path`、`channel` 或 `secrets`），每次浏览器调用都会在启动任何浏览器之前报错，并列出被拒绝的 options。这样的生物绝不会退而使用已安装的 Chrome 或 Edge：没有自带的 Chromium 时，报错会说明在哪里获取；限制生效前已启动的浏览器会在下一次调用时被关闭。单用户主机、`kt run` 和 CLI 不受此限制。

## 在你自己的工具或代码里使用浏览器

浏览器运行时 `kohakuterrarium.browser` 是一个独立的组件；插件和它的六个工具只是它的一个用户。自定义工具、脚本或测试都可以直接使用同一个受管控的 Chromium，走同一个代理和网络策略，而不必经过这些工具。`import kohakuterrarium.browser` 很轻，绝不会导入 Playwright；只有在某个调用真正需要浏览器时才会启动。

入口分两类。`kohakuterrarium.browser` 中的**底层 API** 只应用浏览器自己的 options；除非你把框架的策略传进去，否则它不应用任何框架策略：

- **自己的会话。** `async with browser.BrowserSession(options) as session:` 得到一个别人碰不到的浏览器，代码块结束时关闭。不提供 `downloads_dir` 时，每个下载都会被取消，磁盘上不会写入任何东西。
- **一次性读取。** `await browser.read_page(url, options)` 启动浏览器、读取页面，并在返回前关闭浏览器。

**感知框架**的入口接收工具的 `ToolContext`，并应用与 `browser_*` 工具相同的检查：

- **在插件检查之下读取。** `kohakuterrarium.builtins.plugins.browser.reading` 中的 `await read_page_for(context, url, options)` 在自己的浏览器里读取，无论这只生物是否启用了浏览器插件。当 sandbox 要求 OS 级隔离，或 `options` 要求了没有主机资源的生物不能使用的东西（见上文“多用户主机”）时，它在启动任何东西之前就拒绝；这样的生物只用自带的 Chromium。每个连接都按 sandbox 的网络规则判断，且不写入任何下载。它使用工具调用开始时拥有的 sandbox 服务：sandbox 的 options 变更会在读取期间生效，而调用开始后通过插件管理器启用或停用的 sandbox 不会影响它（`browser_*` 工具会立即跟随这类变化）。读取页面的框架工具应该用这个调用。
- **Agent 共享的浏览器。** 在工具里调用 `await browser.agent_session(context)`。它返回 `browser_*` 工具所用的那个会话，先经过插件自己的检查（sandbox、多用户限制）；插件未加载时返回 `None`；检查拒绝时抛出异常。你的调用和工具的调用一起排队，并共用它们的浏览器状态（见下文）。

`read_page`（会话上的或一次性的）是把页面当作数据读取的调用。它返回一个 `PageRead`：最终的 `url`（跟随重定向之后）、HTTP `status`、`title`、`html`（页面脚本运行后的 DOM）和 `text`（body 渲染后的文字，也就是人看到的排版），每项都在 `max_chars`（默认 1 000 000）处截断。配置的密钥以及页面密码框的值会从每一项中脱敏。不做隐藏文字过滤，所以请把这些字段当作不可信的页面内容。

读取走的是和 `browser_navigate` 相同的 URL 检查、代理和网络策略，出错时抛出异常而不是返回错误文本：URL 被拒绝或重定向被拦截时抛 `NavigationBlockedError`，加载超过 `nav_timeout_s` 时抛 `BrowserTimeoutError`，加载失败或 URL 只触发下载时抛 `NavigationError`；读取期间因 sandbox 现在拒绝而被代理切断的连接也抛 `NavigationBlockedError`。它在一只生物永远看不到的临时标签页里运行：不在标签页列表里，不改变当前标签页及其 ref，无论走哪条路径结束都会被关闭。它打开的对话框会被关闭（dismiss），它开始的下载会被取消，它打开的窗口会被关闭；在此期间生物的某个标签页打开的窗口照常成为标签页。

在 Agent 共享的会话上，读取与生物的浏览**并不隔离**。临时标签页和生物的标签页用同一个浏览器 profile：cookie、登录、同源存储、缓存和 service worker 都是共用的，所以读取会带上生物的 cookie，而被访问的网站所做的事（设置 cookie、注册 service worker、修改它服务器上的数据）之后也会留给生物的标签页。被拦截的请求按端点归属于读取，尽力而为：代理只看到连接去哪里，分辨不出是哪个页面发出的。读取期间被拦截、且主机和端口与读取的 URL、某个重定向跳转或最终落地页面相同的请求，会抛给调用方，不会报告给生物，即使它其实是生物的某个标签页发出的；读取期间代理拦截的其他请求会出现在生物的下一个结果里。需要一个与生物什么都不共用的读取时，请用 `read_page_for`、一次性的 `read_page`，或你自己的会话。

框架工具这样读取：

```python
from kohakuterrarium import browser
from kohakuterrarium.builtins.plugins.browser.reading import read_page_for

async def summarize_page(url: str, context) -> str:
    page = await read_page_for(
        context, url, browser.BrowserOptions(allow_hosts=("docs.example.com",))
    )
    return page.text
```

底层调用接收 `external_check(host, port)`：返回 `None` 表示允许连接，返回一个原因则拒绝；代理打开的每个连接都会询问它。sandbox 的 `network_policy` 运行时服务正好是这个形状，所以传入它的 `check` 会加上 sandbox 的网络规则，但也只有这些：这样启动的底层读取在 sandbox 要求 OS 级隔离时照样运行，对没有主机资源的生物也照样采用主机相关的 options（可见窗口、系统 Chrome、loopback）。所有名称和签名见 [Python 参考](../reference/python.md#browser)。

## 限制与已知缺口

- 每次 `browser_act` 最多执行 10 分钟，动作数量不限。
- 最多 20 个打开的标签页；`browser_tabs` 会拒绝再开新的，页面超出此数量打开的标签页（或恢复的 profile 带来的标签页）会被关闭并报告。
- `browser_eval` 的结果在 10000 字符处截断（用 `path` 写入文件时是完整的），脚本必须在 `nav_timeout_s` 内完成。
- 截图为 PNG；当 PNG 会超过约 500 KB 时改用 JPEG。仍然太大的图片会被缩小，结果会给出把图片坐标换算回 CSS 像素的倍数；需要缩到某边不足 200 像素的图片不会返回。整页截图和元素截图最高 8000 像素，结果会写明这一点。
- 每个动作之后，会话会等待页面安静下来（150 毫秒内没有 DOM 变化，最多等 2 秒）。它看不到尚未触发的定时器：页面稍后才更新时，加一个 `wait`，等你期待的文字出现。
- **只有原生工具调用才能把截图送到模型。** 在文本工具格式（`bracket`、`xml`）下，工具结果以文本形式传回，所以模型只拿到截图的文字行（截了什么、存在哪里），看不到图片。需要截图时请使用 `tool_format: native`，或者用 `path` 把截图存下来。
- 密钥一步设置，只有 `input` 和 `change` 事件，没有按键事件，所以需要按键事件的输入框无法接收密钥。密钥只会输入到 `input` 和 `textarea`，不会输入到富文本编辑器。
- 一只生物和它的子代理的调用一次执行一个。共用浏览器的生物可以同时工作，各用自己的标签页。
- 只支持经由 Playwright 驱动的 Chromium。
- 下载上限约束的是会话保留的文件。超过上限的文件会先被完整下载再删除，所以它们不约束下载进行中的磁盘占用和流量；Chromium 自己的临时下载文件、profile 和缓存也不在上限之内。
- 网络隔离靠的是过滤代理、DNS 固定（每个连接都连到经过检查的那个地址）和 Chromium 的启动参数。Chromium 以运行生物的用户身份作为普通进程运行，没有操作系统级的进程、文件系统或网络隔离。
- 浏览器是为受信任的本地用户的 Agent 设计的。“多用户主机”中的限制缩小了非管理员的生物能要求的范围，但它们不是沙盒。多租户服务，或你不信任的生物，需要在浏览器外加一层更强的边界：每个租户一个独立的操作系统用户、容器或虚拟机，并有各自的存储配额和出站网络控制。
- 不支持：连接到你自己正在运行的 Chrome 或其默认 profile；隐身、反机器人规避或破解验证码（遇到验证码或两步验证提示，应交给用户处理）；控制桌面或其他应用程序（见[电脑操作](computer-use.md)）。
- 尚未实现：专门的浏览子代理、提示注入分类器、供应商原生的 computer-use 工具，以及对既往浏览流程的记忆。

## 示例

[`examples/agent-apps/web_tester`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/agent-apps/web_tester) 是一个检查本机上运行的网页应用的小型生物。它启用浏览器，并把 `allow_hosts` 限定为 `localhost` 和 `127.0.0.1`；使用原生工具调用，让截图能送到模型；它的提示词要求只报告页面上确实显示出来的结果。

```bash
kt run examples/agent-apps/web_tester --llm <model>
```

## 疑难排解

- **"there is no browser here that can be used" 或 "no usable browser was found"。** 按下**设置 > 电脑和浏览器**里的按钮，或者用 `executable_path` 或 `channel` 指向一个已安装的 Chromium 系浏览器。
- **"the user is signing in to websites in the browser right now"。** **在窗口中登录**打开的窗口还开着。关掉它，或在页面上按**好了**。
- **"a browser window with the kept logins is still open on this computer"。** 先关掉那个窗口；两个浏览器用同一份 profile 会损坏它。
- **"the browser needs the Proactor event loop on Windows"。** Playwright 以子进程方式启动它的驱动，而只有 Proactor 事件循环支持子进程。进程里有东西换成了 selector 循环：最常见的是带 `--reload` 启动的服务器（在 Windows 上，uvicorn 会让重载后的应用跑在 selector 循环上），或者设置了 `WindowsSelectorEventLoopPolicy` 的代码。去掉 `--reload` 启动服务器，或移除那个 policy。
- **导航被拦截。** 报错会写明 URL 和原因。自己的 KohakuTerrarium 服务器打不开时，看看 `allow_host_api` 是否关着，或沙盒是否没有 `host_api: allow`；主机不在 `allow_hosts` 里就把它加进去；也检查一下 sandbox 的 `network_allowlist`。链路本地地址无法放行。
- **每次调用都是 "dialog pending"。** 有一个 `confirm` 或 `prompt` 对话框开着。在 `browser_act` 里用 `dialog` 动作回答它（`accept` 为 true 或 false，提示词用 `text`）。
- **"ref eN is no longer on the page" / "now points at a different element"。** 页面在模型上次看过之后变了。重新快照，用新的 ref。
- **"the browser tools need the browser plugin"。** 有某个 `browser_*` 工具被写在 `tools:` 下，却没有启用插件。改为启用 `browser` 插件，它会带上全部六个工具。
- **"the browser session is closed"。** 生物已停止，或插件被停用。重新启用插件，下一次调用会启动一个全新的浏览器。
- **"the browser profile … is in use by a browser that could not be confirmed to have exited"。** 使用该 `profile_dir` 的浏览器被强制结束了，或启动到一半失败了，但它的进程还没有退出。稍后再试；如果一直失败，请结束仍在使用该 profile 目录的 Chromium 进程。在列出自身进程之前就卡住的启动会被强制结束，但永远无法确认已退出：这时该 profile 会一直被拒绝，直到运行它的进程重启。

## 延伸阅读

- [参考 / 内建插件](../reference/builtin-plugins.md#browser)：option 表。
- [参考 / 内建组件](../reference/builtins.md#browser)：六个工具。
- [插件](plugins.md)：插件如何挂接到 Agent，包括 `sandbox` 与 `permgate`。
- [配置](configuration.md)：`plugins:` 在生物配置中的位置。

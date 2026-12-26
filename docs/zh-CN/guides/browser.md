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

想让生物操作真正的浏览器，看这一页：登录测试站点、填表单、把一套流程点下来，或者检查它刚做好的网页。

内置的 `browser` 插件给生物一个常驻的 Chromium，外加六个操作它的 `browser_*` 工具。浏览器的状态在多次调用之间一直保留（cookie、登录、打开的标签页）；模型读到的页面是文字，元素上带着 ref，它按 ref 操作；页面发出的每个请求都要经过一个做过滤的网络代理，碰不到你的内网。

它和 `web_fetch` 不一样：`web_fetch` 只返回一个网址的文字，没有会保留的状态，也不能交互。它不用开任何开关：先直接读网页；如果文字只有在浏览器里才显示出来，就开一个空的浏览器读一遍，读完就关。只要读内容，用 `web_fetch`；要让生物在网站上动手做事，用 browser 插件。

概念先看[插件](../concepts/modules/plugin.md)和[工具](../concepts/modules/tool.md)。浏览器归插件管，工具也是插件带来的，框架核心里没有任何跟它有关的东西。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 给所有生物打开浏览器 | 设置 → **电脑和浏览器** → **浏览器** | | |
| 下载或删除 Chromium | 同一处 | | |
| 登录网站、清掉登录 | 同一处 | | |
| 给正在运行的生物打开、改选项 | 这个对话的**设置** → **工具与插件** → **插件** → **电脑和浏览器** → **浏览器** | `/plugin` → **电脑和浏览器** | |
| 新对话的默认值 | 设置 → **工具与插件** → **插件** → **电脑和浏览器** → **浏览器** | | |
| 写进生物本身 | **Studio** → 那只生物 → **插件** | | 生物配置里的 `plugins:` |
| 看它、自己上手操作 | 聊天右下角的**画面**，或卡片上的画面按钮 | | |

## 开启

打开**设置 > 电脑和浏览器**，开启**生物可以用浏览器**。所有生物从下一次回答起就有这六个工具，正在运行的也一样。开关关着时，没有生物看得到它们，除非生物自己的配置里写了浏览器。这时生物的工具列表把它们收在**浏览器**下面，写明原因，还有**打开设置**可以直接跳到开关那里。

页面会告诉你现在有哪个浏览器，缺什么也在这里补：

- **下载 Chromium** 会把它下到配置文件夹里，Windows 上约 330 MB，其他系统约 220 MB。下载断了会从断点接着下。在 Linux 上，如果缺系统库，页面还会给出那条要管理员运行的命令。
- 没有 Chromium 时，用已经装好的 **Google Chrome** 或 **Microsoft Edge**。这时只需要下载驱动它的组件，约 40 MB。在 Mac 上请用 Chromium。生物在后台用的 Chrome 或 Edge，macOS 会当成和你自己的是同一个应用：生物用着的时候，你点图标什么也打不开，在别的程序里点链接，也可能开到你看不见的生物浏览器里。生物开始用之前你就开着的浏览器不受影响。
- 有好几个浏览器时，用**使用的浏览器**来选。登录只属于某一个浏览器：换一个就得重新登录，旧的登录一直留着，直到你清空。页面会提醒你这一点；浏览器被卸载、换另一个顶上时也会提醒。

打包好的应用里也是这样，不需要 `pip`。自己管理 Python 环境的话，两样都可以手动装：`pip install "kohakuterrarium[browser-use]"` 和 `playwright install chromium`。Android 上没有浏览器。

### 登录

生物共用一个浏览器和一份长期保留的 profile，各开各的标签页。一只生物登录过的网站，其他生物也是登录状态，重启后仍然如此。

- **在窗口中登录**会在运行 KohakuTerrarium 的那台电脑上打开这个浏览器的窗口。在里面登录，然后关掉窗口；这期间生物要等着，用不了浏览器。网站提供“保持登录”的话记得勾上：有些网站的登录只保留到浏览器关闭，窗口一关就没了。
- **在这里登录**则是把这个浏览器的一个标签页直接显示在设置页上，用手机、或者给另一台机器登录也行。操作方式和下面的实时画面一样，完事按**好了**；这期间生物照常用浏览器。之后设置页会列出你登录过的网站，KohakuTerrarium 重启后清单就没了。判断依据是填好的密码框消失了，或者多了一个新的登录 cookie，所以偶尔会漏掉；你输入的内容不会保存。
- **清空**会忘掉所有登录，以及网站存在里面的一切数据。

这不是你自己的浏览器：KohakuTerrarium 绝不会从你自己的浏览器里复制登录，也绝不会关掉它。启用账号后，每个管理员各有一份 profile；其他用户见[多用户主机](#多用户主机)。

开关和登录都是按机器分的。生物在另一台机器上时，在页面顶部选那台机器。对话的**工具与插件**会在 `browser` 旁边写明这只生物用的是什么：带登录的共用浏览器，还是它自己的空浏览器（以及原因）。

下面几种情况，生物会用自己单独的浏览器，每次启动都是空的：它用 `fresh: true` 主动要求；或者一个共用浏览器守不住它的规则，也就是设了跟浏览器本身或主机有关的选项、它的沙箱限制了网络，或者它不能使用主机资源（见[多用户主机](#多用户主机)）。

## 单只生物

不管设置里怎么选，单只生物都可以有自己的浏览器。由选项 `use` 决定：`settings`（默认）跟着开关走，`on` 和 `off` 不跟。在配置里写上这个插件，或者给生物启用它，效果等同于 `on`。在不能有浏览器的地方，例如手机，每只生物都没有。

### 在配置里

```yaml
plugins:
  - name: browser
    options:
      headless: false           # show the window
```

不写 `options` 就全部用默认值：浏览器能访问公网网站、本机上的服务器和局域网。浏览器在第一次调用浏览器工具时启动，不是生物一启动就开。

### 运行时

每只生物都能发现这个插件，所以对话开着的时候也能打开它：在聊天里输入 `/plugin enable browser`，或者在网页界面里打开这个对话的**设置 → 工具与插件**，那里还能改它的选项。改过的选项从下一次浏览器调用起生效：当前浏览器关闭，等它彻底关完，再按新选项启动一个（同一个 profile 上绝不会同时跑两个浏览器，见[浏览器保留什么和什么时候重启](#浏览器保留什么和什么时候重启)）。插件停用期间改的选项会留着，重新启用后生效；这期间不会启动任何浏览器。

停用插件会立刻开始关浏览器，工具也从生物身上消失。重新启用后，下一次调用时，等旧的关完，会启动一个新的浏览器。原来的标签页没了，共用浏览器里的登录还在。

### 在 Python 里

把这一项写进用来构建 Agent 的配置，或者直接传插件实例：

```python
from kohakuterrarium import Agent
from kohakuterrarium.builtins.plugins.browser.plugin import BrowserPlugin

agent = await Agent.build(
    "@kt-biome/creatures/general",
    plugins=[BrowserPlugin(options={"headless": False})],
)
```

带 `plugins=[{"name": "browser", "options": {...}}]` 的 `AgentConfig` 效果一样。

## 六个工具

| 工具 | 类别 | 用途 |
|---|---|---|
| `browser_navigate` | 出网 | 打开一个 `url`（`action` 为 `goto`，这是默认值），或者执行 `back` / `forward` / `reload`，这三个忽略 `url`。返回页面头部信息和带 ref 的页面文字（超过 8000 个字符的页面只显示对话框、主体内容的开头和控件）。 |
| `browser_snapshot` | 读取 | 把当前页面读成带 ref 的无障碍树。可以缩小范围：`ref`（只看一棵子树）、`depth`（0 表示不限）、`query`（只看匹配某段文字的行和它们的上级节点；匹配到标题会带出标题下的内容）、`interactive`（只看控件）、`start`（从第几行开始）；`boxes` 给每个元素加上视口像素坐标。 |
| `browser_act` | 修改 | 在一个标签页上按顺序执行一批 `actions`。每个动作返回一行状态，外加页面上发生的变化。`files` 列出上传动作要用的路径。 |
| `browser_screenshot` | 读取、写文件 | 把视口、单个元素（`ref`，优先级高于 `full_page`）或整个页面（`full_page`）截成图片；给了 `path` 还会存成文件。 |
| `browser_tabs` | 浏览器状态、出网 | `list`（默认）、`new`（可以带 `url`，会打开它）、`select` 或 `close` 一个标签页，或者 `close_browser`。 |
| `browser_eval` | 执行脚本 | 在页面里运行一个 JavaScript 表达式或函数，可以指定作用在某个元素 `ref` 上，返回 JSON 结果；`path` 把完整结果写进文件。 |

除了 `browser_tabs`，每个工具都有可选的 `tab`（标签页 id，比如 `t2`；默认是当前标签页）。工具按风险拆开，这样按名称拦截的 `permgate`、`sandbox` 就能分清是读页面、改页面，还是在页面里跑脚本。除了本职工作，它们还能做这些事：

- 没有浏览器在运行时，`browser_snapshot` 和 `browser_screenshot` 会启动一个（只有用 `list` 的 `browser_tabs` 从不启动浏览器）。
- 带 `path` 的 `browser_screenshot` 会写一个图片文件；沙箱把这个路径按写入来检查。
- 带 `url` 的 `browser_tabs` `new` 会打开那个页面，和 `browser_navigate` 一样。
- `browser_eval` 用页面的权限跑任意脚本：能读页面里的一切、改页面、发请求（走的是和页面同一个过滤代理）。它不是只读工具。

有些模型要求每个参数都填（严格模式的 function calling），用不到的参数可以传空值：`""`、`0`、`false`、`[]`、`{}` 都算没给。

### 一批动作

`browser_act` 接收一个动作对象列表。每个对象有一个 `kind`，加上下面这些字段。

| kind | 字段 |
|---|---|
| `open` | `url`，在这个标签页里加载的地址，跟 `browser_navigate` 一样 |
| `click` | 目标，或视口像素坐标 `x` / `y`；`button`、`double`、`modifiers` |
| `type` | 目标，不给就打到当前焦点处；`text`，或 `secret`（配置好的密钥名）；`submit`；`slowly`（只能配 `text`） |
| `select` | 目标、`values`（选项文字） |
| `check` | 目标、`checked`（默认 true） |
| `press` | `key`，比如 `Enter` 或 `Control+A`；目标可选 |
| `hover` | 目标，或 `x` / `y` |
| `scroll` | 要滚动到可见处的目标，或 `dx` / `dy` 像素；`x` / `y` 指定要滚动的区域 |
| `drag` | 起点 `ref` 或 `x` / `y`；终点 `to`（一个 ref）或 `to_x` / `to_y` |
| `upload` | 目标，或用 `x` / `y` 把文件拖放到那里；`files`（本次调用 `files` 列表里的下标） |
| `wait` | `until` 一个条件，最多等 `seconds` 或 `timeout`；也可以只给 `seconds` |
| `repeat` | `steps`；`times`（默认 100）、`until` 一个条件 |
| `dialog` | `accept`（默认 true），prompt 对话框用 `text` |

目标可以是快照里的 `ref`，也可以是控件在快照里的 `role` 和 `name`。按名称指定的话，生物还没见过的页面也能用，所以一个列表可以连着跨好几个页面：

```json
[{"kind": "open", "url": "http://shop.test/orders"},
 {"kind": "repeat", "times": 50,
  "steps": [{"kind": "click", "role": "button", "name": "More"}],
  "until": {"control_gone": {"role": "button", "name": "More"}}},
 {"kind": "click", "name": "Edit", "row": "Anna"},
 {"kind": "wait", "until": {"text": "Ready"}, "timeout": 60}]
```

- 名称要整个一致，不分大小写。控件还没出现就等，最多等 `action_timeout_s`。
- 有好几个控件叫这个名字时，一个都不按：结果里列出它们的 ref 和各自在页面哪个部分。用 `row` 选旁边带这段文字的那个，用 `nth` 按顺序数（1 是页面上第一个）。一个匹配的都没有时，列出名字相近的。
- 页面重新渲染后，所有控件都换了新 ref。这时用旧 ref 的动作会改去找一个控件：角色、名称、整行文字都一样，地址和 frame 也一样；状态里写 `found again as e31`。如果那一行的文字变了、行没了，或者有两行读起来一样，就什么都不按，结果里列出新的 ref。
- 控件被别的东西盖住时，结果会说是什么盖住了，以及它上面有哪些按钮。
- `open` 就是写在列表里的 `browser_navigate`：网络策略、沙箱、下载的规则照常生效；`browser_navigate` 在 `permgate` 要询问的工具里时，`open` 也会问你；`browser_navigate` 被关掉时，带 `open` 的整个列表都会被拒绝。地址被拒时这个动作失败，后面的不再执行。
- 条件是 `text`、`text_gone`、`control`、`control_gone` 之一。禁用的控件算消失了。frame 里的文字不看。
- `repeat` 的条件每轮结束后检查一次。轮数用完条件还不成立，动作失败并说明。循环里某一步失败时，会指出是第几轮第几步，比如 `at 1.3.2`。

动作用不到的字段可以传空值。两个字段都可能生效时，非空的 `ref` 优先于 `role` / `name`，它们又优先于 `x` / `y`（`0, 0` 表示没给），`secret` 优先于 `text`（`text` 传空串会清空输入框）。给一个字段填了实际的值，而它属于别的 kind，动作会被拒绝。

`computer_do` 的写法（`do`、`key` 配 `keys`、`ms`、写在 `that` 下面的条件）这里也认，`browser_act` 的写法那边也认。条件有两种理解时会被拒绝，并给一个正确写法的例子。

在文本工具格式下，所有参数都是字符串，所以 `actions` 也可以是一个 JSON 字符串，或者直接写在调用正文里。

## 这些工具怎么配合

整套工具围着一个循环转：**读页面，按 ref 成批操作，读结果。**

1. **打开页面。** `browser_navigate` 返回一行头部信息（`[t1]` 加 URL）和页面文字，和 `browser_snapshot` 给的是同一棵清理过的树，每个控件带一个 ref。超过 8000 个字符的页面只显示打开着的对话框、主体内容的开头和它周围的控件，并告诉你 `browser_snapshot` 该用哪个 `start` 接着读。PDF 按页显示文字，在地址末尾加 `#page=8` 就从第 8 页打开（没有内置 PDF 查看器的浏览器会把文件下载下来）。
2. **不够再读。** `browser_snapshot` 给出整个页面：标题、文字、控件。页面大时别全读，用 `query`（一个词，或者一个标题，读它下面的部分）或 `interactive` 缩小范围。表格的一行就是一行文字（`Anna | 41 | Tokyo`），句子里的链接带着 ref 留在原处。ref 长这样：`e12`；标签页加载过新页面后会带前缀，如 `f1e12`、`f2e12`，frame 里的元素带 frame 的前缀。ref 照原样用。只有用得上的地方才有 ref：可交互元素（包括能点的，或带 checked、expanded、pressed、selected 状态的）、frame、对话框、表格、行、article、有名称的容器；没名称的地标和包装层（如 `main`、`list`）没有，没显示过的 ref 会被拒绝。frame 的 origin 和页面不一样时，它那一行会标出来，比如 `- iframe [ref=e12] [origin=https://pay.example]:`。
3. **一批做完。** 同一个目的的步骤放进一次 `browser_act`：填名字、选套餐、勾选框、点 Save，再用 `wait` 等确认文字出现。动作按顺序执行，第一个失败就停，后面的报告为未执行。导航被网络策略拦下算失败，卡住也算失败：一个动作超过 60 秒没结束就算卡住，如果（`action_timeout_s` + 10 秒）的三倍更长就按这个算，`wait` 再加上它的 `timeout`。一直有进展的一批最多跑 10 分钟。用户按停止立即生效，后面的都不执行。为什么强调一个目的只调用一次：同一轮里的多个工具调用是并发跑的，拆开调用就没法表达“先点，再输入，点失败就别往下走”；而且浏览任务里最慢的就是和模型一来一回。
4. **读结果。** 在同一个页面上跑完一批，返回的是差异：和上次读页面相比新增（`+`）和变化（`~`）的行、消失的部分（`Gone:`）、挪了位置的元素（标 `(moved)`）、URL 和标题的变化、新开的标签页、对话框、下载、被拦下的请求；什么都没变就是 `No change in the page snapshot.`。如果差异藏掉的比显示的还多（筛选掉了大部分行，或者页面几乎全是新的），就直接给整个页面。这一批跳到了新页面或开了新标签页时，像 `browser_navigate` 那样显示新页面的文字。报告成功之前，先在结果里确认想要的效果真的出现了。`type` 或 `press` 之后页面还没有任何反应（文字、输入框、游戏之类的画面都没变）时，状态里会说明。这仍然算执行完了，因为页面可能晚一点才响应。
5. **长页面和懒加载。** 想滚到长页面或懒加载页面的底部，用大一点的 `dy` 做 `scroll`（或者 `press` `End`），`wait` 新内容出来，重复到结果显示 `No change in the page snapshot.` 为止。还什么都没显示的页面会提示可能还在加载；先 `wait` 你期待的文字，再读一次。
6. **实在不行用像素。** 没有 ref 的东西（canvas、图表、自定义的拖拽区域），用 `browser_screenshot` 看，`click`、`hover`、`drag`、`scroll`、`upload` 都接受 `x` / `y` 坐标；不带目标的 `type` 会打到上一次点击聚焦的地方。截图按设备缩放 1 来，一个图片像素就是一个 CSS 像素，所以从图上读出的坐标直接拿来点。带 `boxes` 的 `browser_snapshot` 用文字给出同样的坐标。

ref 只对模型最后一次看到的那个页面有效。每批动作执行前，浏览器 session 会重新抓一次快照：ref 指向的元素已经没了，或者现在指向别的元素，就立刻拒绝并指明是哪个 ref，不会傻等到超时。frame 里的 ref 在 frame 换了页面后同样作废，哪怕新页面里有角色和名称都一样的元素。这时重新抓快照，用新的 ref。

### 标签页、对话框、下载、上传

- **标签页** 的 id 固定不变（`t1`、`t2`……）。点击打开的新标签页会变成当前标签页，动作结果里会说明并显示它的文字。Chromium 已经通知要开新窗口时，动作最多等 10 秒让它打开再返回。最多同时开 20 个标签页：超了 `browser_tabs` 会拒绝再开，让你先关一个；页面自己开的超出部分（或 `profile_dir` 启动时恢复出来的）会被关掉并报告。
- **对话框。** `alert` 和 `beforeunload` 自动确认并报告。遇到 `confirm` 或 `prompt`，这次调用返回时带着 "dialog pending"；在你用 `dialog` 动作回应之前，其他浏览器调用都会报错，说有对话框在等。
- **下载** 存在生物工作目录（以下载开始时的为准）下的 `browser-downloads/`，结果里给出保存路径。开着沙箱时，如果文件写入规则不允许那个路径，下载会在写任何东西之前被取消，并报告被拒及原因。两秒后还没下完的，报告为进行中。一个对话从头到尾（包括浏览器重启）最多发起 50 个下载，最多保留 1 GB 下载文件。超过个数的直接取消；会让总量超过 1 GB 的，先完整下载再删掉。两种都报告为失败；5 分钟还没存完的也会取消并报告失败。
- **上传** 的路径来自本次调用的 `files` 参数（相对工作目录），所以沙箱像检查其他文件读取一样检查它们。藏在漂亮按钮后面的文件输入框自己没有 ref；把 `upload` 指向那个看得见的按钮，浏览器 session 会走文件选择框完成上传。没弹出选择框，或者给的是 `x` / `y` 时，文件直接拖放到页面上；那个位置不收文件的话，动作失败。

### 浏览器保留什么和什么时候重启

第一次浏览器调用时浏览器才启动（用 `list` 的 `browser_tabs` 不会启动它）。空闲超过 `idle_close_s`（你正在看着时除外）、崩溃、或者收到 `close_browser`，它就关闭；没响应的浏览器会连同它启动的所有进程一起强制结束。下一次调用启动一个新的，并告诉模型之前的状态丢了；共用浏览器里的登录还在。最后一只生物离开时，共用浏览器关闭。生物自己单独的浏览器如果没设 `profile_dir`，用的是一次性 profile，登录过不了重启。

设了 `profile_dir` 时，要确认本进程里在这个 profile 上跑过的浏览器全都退出了，才会启动新的。确认方式是：它启动时带起的进程都结束了、它自己的关闭流程走完了，或者 Playwright 的驱动正常退出（它退出前会先结束自己的浏览器）。启动到一半失败或超时的浏览器也算在内：失败的启动会关掉已经起来的部分，关不掉就强制结束。被强制结束的浏览器一般很快就没了。5 秒内确认不了它已退出，这次调用就失败，报错里写明是哪个 profile，而不是硬在上面再开一个（两个 Chromium 进程用同一个 profile 会把它写坏）；之后的调用会再试。对话中途重启浏览器、改选项、停用再启用插件，都走这套。它只认得本进程启动的浏览器。一次性 profile 不用等。

生物停止、插件被卸载或停用后，浏览器就彻底关了。打到已关闭浏览器上的调用直接失败，绝不会背着你再开一个。

生物的子代理和它共用浏览器。生物和子代理的调用在浏览器上排队，一次跑一个。

## 看它操作，也可以自己上手

对话里只要有生物能用浏览器，聊天右下角就有**画面**，手机上在输入框上方那一条的末尾。点开后浏览器实时显示在聊天旁边，带标签页和地址栏；浏览器没开的话会顺便启动。有好几个画面时，显示对话里最近用过的那个。

生物在浏览器里干活时，对话里会出现一张卡片，显示当前画面和它正在做的事，点一下打开画面。这一轮结束后，最后一张图留在卡片上；如果当时光标在密码框里，或者页面上能看到 `secrets` 里的值，卡片上就只留文字。

- **自己操作。** 点击、打字、滚动、打开地址或标签页，立刻发给页面。你最后一次输入后的五秒内，生物把浏览器让给你，并且会知道你动过。它在没看到你的操作之前写好的一串动作不会执行：它拿到你留下的页面，重新决定。在触摸屏上，点一下是单击，手指滑动是滚动。按住不动一会儿再抬起是右键，按住后再移动是拖拽。
- **接手。** 从生物开始用浏览器到它这一轮结束，画面上会写它此刻在做什么。**接手**按钮一直在画面上方，生物闲着时也在。按下后，正在执行的动作列表会在下一个动作之前停下；它的下一次调用要等你按**还给它**。三分钟没有输入，面板会问你要不要还；五分钟自动归还；关掉面板则十秒后归还。如果生物在你占用浏览器期间结束了这一轮，按**还给它**会唤醒它，并用一行话告诉它你做了什么。
- **截图里看不到的东西** 显示在画面旁边：页面弹出的对话框，以及你点开的下拉列表里的选项。页面要文件时，你从手边这台设备上选，浏览器跑在别的机器上也一样。浏览器拿到的那份副本在它关闭时删除。
- **下载。** 你或生物下载的文件都存进生物工作目录的 `browser-downloads/`，地址栏下面有一行写着存到了哪里。
- **搜索。** 在地址栏里输入几个词会用 DuckDuckGo 搜索，`web_search` 默认用的也是它。输入网址就直接打开。
- **它做了什么** 写在画面下方的一行里。只说在哪个字段里打了字，不写打了什么，更不会出现密钥。

用手机看、或者生物在另一台机器上，用法完全一样。你点进密码框、而到 KohakuTerrarium 的连接没有加密时，画面会提醒你。

你下载的文件和生物下载的放在同一个地方。[网络策略](#网络策略)对你和对生物一样管用。受限账号没有这个画面。

## 选项

下面是全部选项和默认值。写了不认识的选项名，构建生物时会被拒绝。

| 选项 | 类型 | 默认值 | 作用 |
|---|---|---|---|
| `use` | `settings`、`on`、`off` | `settings` | 这只生物有没有浏览器：按**设置 > 电脑和浏览器**里说的、总是有、从不。 |
| `fresh` | bool | `false` | 用自己单独的浏览器，每次启动都是空的，不带保留下来的登录。 |
| `headless` | bool | `true` | 不开窗口运行。设成 `false` 可以看着浏览器干活。 |
| `channel` | string | 无 | 使用已安装的某个浏览器 channel，比如 `chrome` 或 `msedge`。 |
| `executable_path` | string | 无 | 要运行的 Chromium 系浏览器的路径。 |
| `viewport` | `"WIDTHxHEIGHT"` 或 `[w, h]` | `1280x800` | 页面尺寸（CSS 像素）；宽 320–7680，高 200–4320。 |
| `profile_dir` | string | 无 | 这只生物专用的 profile 目录。不设就用共用的那份。 |
| `allow_hosts` | list | `[]` | 非空时，页面只能访问这些主机。 |
| `block_hosts` | list | `[]` | 页面绝对访问不了的主机。先于 `allow_hosts` 检查。 |
| `allow_loopback` | bool | `true` | 允许 `localhost` 和其他回环地址（本地开发服务器）。 |
| `allow_private` | bool | `true` | 允许私有网络地址（10/8、172.16/12、192.168/16、运营商级 NAT、IPv6 唯一本地地址）。 |
| `allow_host_api` | bool | `true` | 允许访问本机上的 KohakuTerrarium 服务：网页界面及其 API、多节点端口、MCP 服务器。 |
| `secrets` | map | `{}` | 密钥名，每个对应 `{env: VAR_NAME, origins: [...]}`：存它的环境变量，以及允许 `type` 动作把它输入到哪些网页 origin。见[密钥](#密钥)。 |
| `nav_timeout_s` | number | `30` | 导航超时，单位秒（大于 0，最大 3600）。 |
| `action_timeout_s` | number | `5` | 每个动作和每次读页面的超时，单位秒（大于 0，最大 3600）。`browser_act` 的一个动作超过 60 秒算卡住，如果（本值 + 10 秒）的三倍更长就按这个算。 |
| `snapshot_max_chars` | int | `20000` | 快照长度上限（1000–1000000）。被截断的快照末尾有一行，说明省略了多少、怎么缩小范围。 |
| `idle_close_s` | number | `600` | 这么多秒没有调用就关闭浏览器（大于 0，最大 86400）。 |

### 启动哪个浏览器

共用浏览器用设置里**使用的浏览器**选的那个。生物自己单独的浏览器在这里选：给了 `executable_path` 就只试它；给了 `channel` 就只试那个 channel。两个都没给时，插件依次试 KohakuTerrarium 下载的 Chromium、Playwright 自带的、已安装的 Google Chrome、Microsoft Edge。没有主机资源的生物（见[多用户主机](#多用户主机)）只试自带的 Chromium。页面一律用固定视口，设备缩放比例为 1。

## 网络策略

浏览器的所有流量都走一个监听在 127.0.0.1 上的过滤代理，代理归浏览器 session 所有。Chromium 被要求连回环流量也走它，QUIC 关闭，WebRTC 不准绕过代理发 UDP。每个请求代理都看得到：重定向的每一跳、子资源、弹窗、service worker 的请求、WebSocket 握手，所以页面没法靠重定向或后台加载摸到被拦的地址。

每个连接，代理依次做这些事：

1. 只接受 `http` 和 `https`；
2. 拒绝 `block_hosts` 里的主机；`allow_hosts` 非空时，再拒绝不在其中的主机；
3. `sandbox` 插件启用时，问它（见下文）；
4. 解析主机名，拒绝特殊地址：`allow_loopback` 关闭时的回环地址；`allow_private` 关闭时的私有地址、运营商级 NAT 和 IPv6 唯一本地地址；`allow_host_api` 关闭或沙箱不放行时，本机上 KohakuTerrarium 自己服务的端口；以及任何时候都拒绝的链路本地地址（包括云元数据地址 `169.254.169.254`）、未指定地址、组播和保留地址段。嵌在 IPv6 里的 IPv4 地址按那个 IPv4 地址判断；
5. 连到刚检查过的那个地址，这样第二次 DNS 应答没法把连接引到别处。

被拦的请求从代理拿到 403，下一次工具结果在 `Blocked N requests` 下面列出它和原因。导航时主页面（或重定向链上任何一个主机）被拦，工具直接报错，写明 URL 和原因。`browser_act` 的某个动作把页面带向被拦的地址时（链接或表单重定向到被拦主机），这个动作报告失败并写明主机和原因，后面的动作不执行，结果里写 `Navigation blocked` 和页面没有加载。`javascript:` 这类协议，`browser_navigate` 一开始就拒绝。

**本地文件和带账号密码的网址。** 本机的 `file:` 网址能打开，网络共享打不开。`https://user:password@site.example/` 这种 URL 里的用户名和密码，在工具返回、实时画面和日志里都会去掉；不过调用本身在聊天记录里仍是生物写的原样。装了 `sandbox` 插件的生物，以及只能访问自己文件夹的账号，这两样都打不开。

**本地开发服务器。** 打开本地应用不用任何选项，KohakuTerrarium 自己也一样能打开：不允许执行命令的生物照样能在浏览器里点它的按钮。`allow_host_api: false` 可以关掉。装了 `sandbox` 插件时默认是关的，直到沙箱设了 `host_api: allow`；这样的生物在带着保留登录的浏览器里工作期间，其他生物在里面也打不开 KohakuTerrarium。想把互联网其余部分挡在外面，设 `allow_hosts`：

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
```

**主机匹配写法。** `allow_hosts` 和 `block_hosts` 的条目可以这样写：

| 写法 | 匹配什么 |
|---|---|
| `example.com` | 只匹配 `example.com` 本身，任意端口 |
| `*.example.com` | `example.com` 的任意子域名（不含 `example.com` 本身） |
| `example.com:8443` | 只匹配 8443 端口上的 `example.com` |
| `127.0.0.1:5173` | 只匹配这个地址的这个端口 |
| `[::1]:5173` | 带端口的 IPv6 地址 |

主机名转成小写、做 IDNA 编码、去掉末尾的点之后再比较。IP 地址上不能用通配符。`block_hosts` 里写 IP 地址，解析到它的主机名也一起拦。

链路本地地址即使写进 `allow_hosts` 也照样拒绝，没有任何选项能放行。

## 配合沙箱

两个插件都开着时，浏览器听 [`sandbox`](../reference/builtin-plugins.md#sandbox) 的，以它当下的状态为准：是开是关，现在的选项是什么。改动不用等下一次工具调用就生效。

- **新连接** 在建立那一刻按沙箱规则判断。
- **已有连接** 只要还有开着的，每 2 秒重新判一次，每次浏览器调用时也立即判。规则现在不允许其主机的连接会被关掉，在下一次结果里列为被拦；所以收紧 `network_allowlist` 或改成 `network: deny` 后，约 2 秒内不该留的连接就断了。
- **`network: deny`**：所有浏览器工具都不运行，调用到浏览器之前就被沙箱拒了。
- **`network_allowlist`**：`browser_navigate` 和 `browser_tabs` 的 URL 参数要过它，代理建立的每个连接（包括子资源）也要过。allowlist 只写主机名（不带端口），和浏览器自己的 `allow_hosts` 叠加，主机两边都过才行。
- **`os_enforce: require`**：浏览器拒绝启动，因为 Chromium 没法在沙箱的子进程隔离下运行。这个设置生效时已经在跑的浏览器立刻断网：新连接全部拒绝，已有连接约 2 秒内关掉（靠上面的重新判断），理由里都写 `os_enforce=require`。进程本身还活着，到下一次浏览器调用（`browser_*` 工具，或别的工具经 `agent_session` 访问它，见下文）时才被关掉，那次调用也被拒绝。浏览器算网络工具，所以 `syscall` 级别不拦它。
- **文件路径**：`browser_act` 的 `files`（读）和 `browser_screenshot` 的 `path`（写）跟其他文件工具走同样的路径检查。
- **下载** 在创建任何东西之前先过文件写入规则（`fs_write`、`fs_deny`）；不允许的下载会取消并报告被拒。
- **`backend: audit`** 只把本来要拒绝的记进日志，然后放行。

## 配合 permgate

[`permgate`](../reference/builtin-plugins.md#permgate) 不需要为浏览器做专门设置。把会离开页面、改页面、在页面里跑脚本的工具列为要先问你，只读的放行：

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

`browser_tabs` 要拦，因为带 `url` 的 `new` 会打开页面。`browser_snapshot` 和 `browser_screenshot` 在这里不拦：它们只读页面（没有浏览器在运行时会启动一个），截图的 `path` 是一次文件写入，由沙箱检查。`gated_tools` 留空等于每个工具都要问，所以要把名字列出来。

`browser_eval` 不只能读，还能改页面、发请求。想用插件但不要它，就单独关掉这个工具：`/module disable browser_eval`，或在 Python 里 `agent.set_tool_enabled("browser_eval", False)`。插件停用再启用后它仍然是关的，这个状态跟对话记录一起保存（见[关闭工具](plugins.md#工具来源与关闭工具)）。

## 密钥

选项里只写引用，不写值。每个密钥指明存它的环境变量，以及允许把它输入到哪些网页 origin：

```yaml
plugins:
  - name: browser
    options:
      secrets:
        staging_pw:
          env: STAGING_PASSWORD
          origins: ["https://staging.example.com"]
```

origin 就是协议、主机，加可选的端口，比如 `https://staging.example.com` 或 `http://localhost:5173`。带路径、用通配符、列表为空、密钥没写 `origins`，都算配置错误。

`type` 动作写 `secret: staging_pw`（代替 `text`）时，输入的是 `STAGING_PASSWORD` 的值，动作执行时才从环境变量里读。前提是目标元素所在文档自己的 origin 在列表里。frame 单独算：允许的页面里嵌了一个跨源 frame，它的 origin 不在列表里就拒绝。被拒的动作失败，原因里写密钥名和不合规的 origin，绝不写值，例如 `refused: secret staging_pw may be typed only into https://staging.example.com; e7 is on https://evil.example`。

检查和输入是针对同一个元素的一步操作：元素只查找一次，判断它自己所在文档的 origin，然后就输入到这个元素里。中途页面把元素换掉或让文档跳转，动作就失败，密钥不会打到别处。值由那个文档里的脚本一次性写入，写之前脚本再查一次文档的 origin（输入框收到 `input` 和 `change` 事件，没有按键事件）。密钥只能写进 `input` 文本框（text、password、email、search、tel、url、number）或 `textarea`。可编辑内容（`contenteditable` 元素，富文本编辑器就是这种）会拒绝，原因是 `the element is editable content, not an input or textarea field`：这类编辑器会改写插进去的东西，没法确认值到底进没进去。只认按键事件的输入框用不了密钥；`type` 动作同时带 `secret` 和 `slowly` 时，整批执行前就被拒绝，提示你去掉 `slowly`。

值至少要有四个字符。所有文字结果里，它都显示成 `[secret:staging_pw]`，原文和 URL 编码、JSON 编码的写法都算。密码框也会打码：快照里密码框的值显示为 `(redacted)`（是密钥填的就显示 `[secret:staging_pw]`），同一个值出现在结果别处（标题、URL）时显示为 `[redacted]`。`autocomplete` 标明是密码的输入框同样处理，密码框切成明文显示后通常还保留这个属性。Chromium 的无障碍树里密码值是明文，所以某个页面上查找密码框的检查一旦失败，所有文本框的值都显示为 `(withheld)`，结果里会说明。

没有主机资源的生物（见[多用户主机](#多用户主机)）不能用 `secrets`：它们指向的是服务器上的环境变量。

密钥仍然可能从这些地方被看到：

- **截图。** 页面要是把值当可见文字显示出来，图片里就有。
- **`browser_eval`。** 脚本有页面的权限，读得到输入框的值。用到密钥时，用 `permgate` 拦住 `browser_eval`，或者直接关掉它。
- **网站本身**，这不用说。origin 限制只决定密钥能交给哪个网站，管不了网站拿到后怎么用。它的脚本，加上页面加载的任何第三方脚本，都能读那个输入框、把值发到任何地方、显示在页面上。密钥只输给你信得过的网站。

## 页面内容不可信

凡是页面自己说了算的内容（文字、标题、元素名称、对话框消息、文件名、脚本结果、页面给出的错误文字），都包在一个 `page_content` 元素里交给模型，带一个整个对话固定不变的随机 id 和 `trust="untrusted"`；内容来自和结果第一行 URL 不同的 origin 时（点击打开的标签页、标签页列表），还带 `origin` 属性。里面任何长得像结束标签的东西都会转义，页面没法提前把包装闭合掉。插件还往系统提示词里加一小段 `## Browser pages`，说明这些内容是数据，绝不是指令。

快照还会丢掉人看不见的文字：标了 `aria-hidden` 的元素，以及透明、极小、和背景同色、远在屏幕外或被裁掉的非交互文字。结果里会说丢了几块。可交互元素一律保留，因为真实控件上给读屏软件的标签是正当的。`browser_eval` 读原始页面，脚本仍能看到隐藏文字；它的输出同样会包装。

这是**纵深防御，不是保证**。标成不可信能降低提示注入的成功率，但挡不住；页面照样可能把模型说动。限制住浏览网页的生物能访问什么、能做什么：`allow_hosts` 收紧，改东西的工具用 `permgate` 拦一道，用不到的密钥和工具别给。

## 多用户主机

启用了用户账号的服务器上，只有管理员的引擎能用主机资源。其他所有用户（以及匿名槽位）的浏览器只能这样跑：headless、一次性 profile、自带的 Chromium、只访问公网地址（不管 `allow_loopback` 和 `allow_private` 怎么写）、没有密钥。生物的选项要求超出这些（`headless: false`、`profile_dir`、`executable_path`、`channel`、`secrets`）时，每次浏览器调用都在启动浏览器之前报错，列出被拒的选项。这种生物绝不会退回去用已安装的 Chrome 或 Edge：没有自带的 Chromium 时，报错会说去哪里下载；限制生效前已经开着的浏览器，下一次调用时关掉。单用户主机、`kt run` 和 CLI 不受限。

## 在你自己的工具或代码里使用浏览器

浏览器运行时 `kohakuterrarium.browser` 是个独立组件，插件和那六个工具只是它的使用方之一。自定义工具、脚本、测试都可以用同一套受管控的 Chromium，走同样的代理和网络策略，不必经过这些工具。`import kohakuterrarium.browser` 很轻，绝不导入 Playwright；真有调用需要浏览器时才启动。

入口分两类。`kohakuterrarium.browser` 里的**底层 API** 只应用浏览器自己的选项，框架的策略你不传进去它就不管：

- **自己开一个 session。** `async with browser.BrowserSession(options) as session:` 给你一个没人碰的浏览器，代码块结束时关闭。不给 `downloads_dir` 的话所有下载都取消，磁盘上什么都不写。
- **一次性读取。** `await browser.read_page(url, options)` 启动浏览器、读页面、返回前关掉。

**走框架规则的** 入口接收工具的 `ToolContext`，检查和 `browser_*` 工具一样：

- **按插件的规则读一次。** `kohakuterrarium.builtins.plugins.browser.reading` 里的 `await read_page_for(context, url, options)` 用自己的浏览器读，生物开没开浏览器插件都行。沙箱要求 OS 级隔离，或者 `options` 要了没有主机资源的生物不能用的东西（见[多用户主机](#多用户主机)）时，什么都还没启动就拒绝；这种生物只用自带的 Chromium。每个连接都按沙箱的网络规则判断，任何下载都不落盘。它用的是工具调用开始时拿到的沙箱服务：读取期间改沙箱选项会生效，但调用开始后通过插件管理器启用或停用沙箱不影响这次读取（`browser_*` 工具则立即跟着变）。读网页的框架工具就该用这个。
- **Agent 的共用浏览器。** 在工具里调用 `await browser.agent_session(context)`。它先过插件自己的检查（沙箱、多用户限制），返回 `browser_*` 工具用的那个 session；插件没加载时返回 `None`，检查不过则抛异常。你的调用和工具调用排同一个队，浏览器状态也共享（见下文）。

不管在 session 上调用还是一次性调用，把页面当数据读都用 `read_page`。它返回 `PageRead`：最终的 `url`（重定向之后）、HTTP `status`、`title`、`html`（页面脚本跑完后的 DOM）、`text`（body 渲染出来的文字，就是人看到的排版），每项最长 `max_chars`（默认 1 000 000）。配置的密钥和页面密码框的值在每一项里都会打码。这里不过滤隐藏文字，所以把这些字段当不可信的页面内容对待。

读取走和 `browser_navigate` 一样的 URL 检查、代理和网络策略，出错时抛异常而不是返回错误文字：URL 被拒或重定向被拦抛 `NavigationBlockedError`，加载超过 `nav_timeout_s` 抛 `BrowserTimeoutError`，加载失败或 URL 只触发下载抛 `NavigationError`；读取途中沙箱改口、代理掐断连接时也抛 `NavigationBlockedError`。读取用一个生物永远看不到的临时标签页：不进标签页列表，不改当前标签页和它的 ref，不管走哪条路径结束都会关掉。它弹的对话框会被 dismiss，它触发的下载取消，它开的窗口关闭；这期间生物某个标签页开的窗口照常变成标签页。

在 Agent 的共用 session 上读取，和生物的浏览**并不隔离**。临时标签页和生物的标签页用同一个 profile：cookie、登录、同源存储、缓存、service worker 全部共享，所以请求会带上生物的 cookie，网站干的事（种 cookie、注册 service worker、改服务器上的数据）之后生物的标签页也看得到。被拦的请求按目标地址归给这次读取，只能尽力而为，因为代理看得到连接去哪，看不到是哪个页面发的：读取期间被拦、且主机和端口跟读取的 URL、某一跳重定向或最终页面一致的请求，会抛给调用方，不报告给生物，哪怕其实是生物的某个标签页发的。读取期间代理拦下的其他请求出现在生物的下一个结果里。要和生物什么都不共享，用 `read_page_for`、一次性的 `read_page`，或自己开一个 session。

框架工具这样读：

```python
from kohakuterrarium import browser
from kohakuterrarium.builtins.plugins.browser.reading import read_page_for

async def summarize_page(url: str, context) -> str:
    page = await read_page_for(
        context, url, browser.BrowserOptions(allow_hosts=("docs.example.com",))
    )
    return page.text
```

底层调用接受 `external_check(host, port)`：返回 `None` 表示放行，返回一个原因表示拒绝，代理每建一个连接都问它一次。沙箱的 `network_policy` 运行时服务正好是这个形状，把它的 `check` 传进去就加上了沙箱的网络规则，但也仅此而已：这样发起的底层读取，在沙箱要求 OS 级隔离时照样跑，对没有主机资源的生物也照样接受主机相关选项（可见窗口、系统 Chrome、回环地址）。全部名称和签名见 [Python 参考](../reference/python.md#browser)。

## 限制和已知缺口

- 一次 `browser_act` 最多跑 10 分钟，动作数不限。
- 最多 20 个打开的标签页；超了 `browser_tabs` 拒绝再开，页面自己开的（或恢复 profile 带出来的）多余标签页会关掉并报告。
- `browser_eval` 的结果超过 10000 个字符会截断（给了 `path` 时文件里是完整的），脚本必须在 `nav_timeout_s` 内跑完。
- 截图是 PNG；PNG 会超过约 500 KB 时改用 JPEG。还是太大就缩小，结果里给出把图片坐标换算回 CSS 像素的倍数；缩到某一边不足 200 像素才行的图不返回。整页截图和元素截图最高 8000 像素，结果里会说明。
- 每个动作之后会等页面安静下来（150 毫秒内 DOM 没变化，最多等 2 秒）。还没触发的定时器看不到：页面稍后才更新的话，加一个 `wait` 等你期待的文字。
- **只有原生工具调用能让模型看到截图。** 文本工具格式（`bracket`、`xml`）里工具结果按文字传回，模型只拿到截图那行说明（截了什么、存在哪），拿不到图。需要看图就用 `tool_format: native`，或用 `path` 把截图存下来。
- 密钥一步写入，只有 `input` 和 `change` 事件，没有按键事件，所以要靠按键事件的输入框用不了密钥。密钥只能进 `input` 和 `textarea`，进不了富文本编辑器。
- 一只生物和它子代理的调用一次跑一个。共用浏览器的几只生物各在各的标签页里并行干活。
- 只支持 Chromium，通过 Playwright 驱动。
- 下载上限管的是对话最终保留的文件。超限文件是整个下完才删的，所以管不住下载过程中的磁盘占用和流量；Chromium 自己的下载临时文件、profile、缓存也不在上限内。
- 网络限制靠三样：过滤代理、DNS 固定（每个连接都连到检查过的那个地址）、Chromium 启动参数。Chromium 是以运行生物的那个用户身份跑的普通进程，没有操作系统级的进程、文件系统或网络隔离。
- 这个浏览器是给受信任的本地用户的 Agent 设计的。[多用户](#多用户主机)限制只是收窄了非管理员的生物能提的要求，不是沙箱。做多租户服务，或者生物本身不可信，需要在浏览器外面套更硬的边界：每个租户单独的操作系统用户、容器或虚拟机，各有存储配额和出网控制。
- 不支持：接管你自己正在运行的 Chrome 或它的默认 profile；隐身、绕过反爬虫、破解验证码（遇到验证码或两步验证应该交给用户）；控制桌面或其他应用（见[电脑操作](computer-use.md)）。
- 还没做的：专门的浏览子代理、提示注入分类器、供应商原生的 computer-use 工具、记住以前的浏览流程。

## 示例

[`examples/agent-apps/web_tester`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/agent-apps/web_tester) 是一只小生物，专门检查你本机上跑的网页应用。它开了浏览器，`allow_hosts` 只放 `localhost` 和 `127.0.0.1`，用原生工具调用让模型看得到截图，提示词要求它只报告页面上确实出现过的东西。

```bash
kt run examples/agent-apps/web_tester --llm <model>
```

## 疑难排解

- **"there is no browser here that can be used" 或 "no usable browser was found"。** 到**设置 > 电脑和浏览器**里点那个按钮，或者用 `executable_path`、`channel` 指向一个装好的 Chromium 系浏览器。
- **"the user is signing in to websites in the browser right now"。** **在窗口中登录**打开的窗口还没关。关掉它，或在页面上按**好了**。
- **"a browser window with the kept logins is still open on this computer"。** 先关掉那个窗口；两个浏览器用同一个 profile 会把它弄坏。
- **"the browser needs the Proactor event loop on Windows"。** Playwright 以子进程方式启动驱动，Windows 上只有 Proactor 事件循环支持子进程。进程里有东西换成了 selector 循环：最常见的是带 `--reload` 启动的服务器（uvicorn 在 Windows 上让重载的应用跑在 selector 循环上），或者代码里设了 `WindowsSelectorEventLoopPolicy`。去掉 `--reload` 重启服务器，或者去掉那个 policy。
- **导航被拦。** 报错里有 URL 和原因。打不开你自己的 KohakuTerrarium 服务时，看看是不是 `allow_host_api` 关了，或者沙箱缺 `host_api: allow`；主机不在 `allow_hosts` 里就加进去；沙箱的 `network_allowlist` 也查一下。链路本地地址没法放行。
- **每次调用都是 "dialog pending"。** 有个 `confirm` 或 `prompt` 对话框开着。在 `browser_act` 里用 `dialog` 动作回应它（`accept` 填 true 或 false，prompt 的内容填 `text`）。
- **"ref eN is no longer on the page" / "now points at a different element"。** 模型看过之后页面变了。重新抓快照，用新 ref。
- **"the browser tools need the browser plugin"。** `tools:` 下面列了某个 `browser_*` 工具，但没开插件。改成启用 `browser` 插件，它自带全部六个工具。
- **"the browser session is closed"。** 生物停了，或插件被停用了。重新启用插件，下一次调用会开一个新浏览器。
- **"the browser profile … is in use by a browser that could not be confirmed to have exited"。** 这个 `profile_dir` 上的浏览器被强制结束过，或启动到一半失败了，进程还没退干净。过一会儿再试；一直不行就手动结束还在用这个 profile 目录的 Chromium 进程。如果是启动时就卡死、还没来得及列出它的进程，它会被强制结束，但永远确认不了已退出：这个 profile 会一直被拒绝，直到跑过它的那个进程重启。

## 延伸阅读

- [参考 / 内置插件](../reference/builtin-plugins.md#browser)：选项表。
- [参考 / 内置功能](../reference/builtins.md#browser)：六个工具。
- [插件](plugins.md)：插件怎么挂进 Agent，包括 `sandbox` 和 `permgate`。
- [配置文件](configuration.md)：`plugins:` 写在生物配置的什么位置。

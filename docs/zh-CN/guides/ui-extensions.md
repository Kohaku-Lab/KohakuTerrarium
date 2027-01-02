---
title: UI 扩展
summary: 给扩展包、插件、工具或触发器在网页界面里加上自己的 UI。
tags:
  - guides
  - extending
  - frontend
---

# UI 扩展

任何模块都可以在网页界面里有自己的 UI：**扩展包**、**插件**、**工具**或**触发器**。UI 插在固定的挂载点上，每个组件都通过同一个 SDK 调用 `useOwner()` 和**自己的所有者**通信。所有者是哪一种，组件代码写法都一样。

本文内容：

1. [挂载点与所有者](#挂载点与所有者)
2. [`ui:` manifest 字段](#ui-manifest-字段)
3. [编写前端部分](#编写前端部分)
4. [编写所有者端](#编写所有者端)
5. [所有者的 RPC 与推送协议](#所有者的-rpc-与推送协议)
6. [加载、资源与安全](#加载资源与安全)
7. [开发流程](#开发流程)
8. [示例：能感知对话状态的虚拟宠物](#示例能感知对话状态的虚拟宠物)
9. [内置的贡献项](#内置的贡献项)

## 挂载点与所有者

| 挂载类型（`kind:`） | 显示在哪里 | 所有者类型 | 范围 |
|---|---|---|---|
| `settings` | 设置里的一节 | `package` | 整个主机 |
| `tab` | 工作区标签页（新建标签页菜单） | `package` | 整个主机 |
| `rail` | 左侧栏里的一组 | `package` | 整个主机 |
| `panel` | 对话页浮动面板里的一项：在它的**更多**菜单里，或者有自己的按钮（`dock: true`） | `plugin` | 一只生物 |
| `tool-renderer` | 替换聊天里该工具调用／结果块的内容 | `tool` | 一只生物 |
| `trigger-renderer` | 替换聊天里该触发器事件块的内容 | `trigger` | 一只生物 |
| `widget` | 渲染所有 renderer id 等于本贡献项 `renderer` 的聊天小组件 | 任意 | 小组件打开的地方 |
| `command` | 搜索（Ctrl+K）里的一条命令，可以带组合键 | `package` | 整个主机 |
| `overlay` | 浮在整个应用之上的窗口，每个页面都在，浏览器和桌面应用里都有 | `package` | 整个主机 |
| `status-item` | 对话顶栏里的一段 | `package` | 整个主机 |
| `message-renderer` | 把助手回复里以其 `renderer` id 命名的已闭合代码块换成自己的显示 | 任意 | 显示回复的任何地方 |
| `message-decorator` | 在消息上方或下方加显示内容，不进正文 | `package` | 整个主机 |
| `file-view` | 工作区文件的只读视图，按文件名模式匹配，和代码编辑器并存 | `package` | 整个主机 |
| `graph-badge` | 关系图节点（生物、频道或分组）上的小组件 | `package` | 整个主机 |
| `graph-panel` | 关系图节点详情里的一节 | `package` | 整个主机 |
| `tray-item` | 桌面应用托盘菜单里的一项 | `package` | 整个主机 |
| `notification-channel` | 有事需要用户处理时被调用的处理函数 | `package` | 整个主机 |
| `voice-recognizer` | 在浏览器里运行的语音识别器，在语音设置里提供 | `package` | 整个主机 |
| `action` | 消息、输入框、标签页、侧栏项目、文件、关系图节点或连线上的按钮或菜单项 | `package` | 整个主机 |

`panel` 只在**当前聚焦的生物加载并启用了那个插件**时显示，否则什么也不渲染。工具和触发器的渲染器对历史的块和正在生成的块都生效。如果两个扩展包给同一个工具提供渲染器，先注册的生效，另一个会记在浏览器控制台里。

`widget` 贡献项在 `renderer:` 里写它提供的 renderer id（带点号，如 `board.grid`；`kt.` 和 `mcp.` 前缀是保留的）。所有声明过的小组件渲染器都会在客户端的 `client_hello` 里报给后端，依赖它们的工具才会变得可见。

所有者引用写成 `<kind>:<name>`：

- `package:<pkg>`（或只写 `package`）：扩展包本身。一个扩展包不能冒充另一个扩展包。
- `plugin:<plugin name>`、`tool:<tool name>`、`trigger:<trigger id>`：运行在某只生物上的模块。触发器也可以按它的类属性 `ui_name` 匹配。

## `ui:` manifest 字段

```yaml
# kohaku.yaml
ui:
  sdk: ">=1,<2"                 # required SDK range (default ">=1,<2")
  root: ui                      # folder that is served (default "ui")
  entry: ui/index.js            # ESM module; default export register(kt)
  frame: ui/frame.html          # page of `isolation: frame` contributions
  styles: [ui/style.css]        # optional stylesheets
  i18n:                         # optional message bundles (JSON)
    en: ui/i18n/en.json
  handler: my_pkg.ui:PackageUI  # optional package owner class
  api: my_pkg.api:router        # optional raw-route fallback (APIRouter / FastAPI)
  node: my_pkg.node             # optional module whose functions run beside the creatures
  contributes:
    - kind: settings            # settings | tab | rail | panel | tool-renderer | trigger-renderer | widget | overlay | command | status-item | action | message-renderer | message-decorator | file-view | graph-badge | graph-panel | tray-item | notification-channel | voice-recognizer
      id: login                 # [a-z0-9][a-z0-9._-]*, unique in the package
      label: "QQ Bot"
      owner: package            # default for settings / tab / rail
      icon: i-carbon-chat       # optional UnoCSS icon class
      description: ""           # optional
      order: 100                # optional sort order
      minDensity: compact       # compact | regular (tabs)
      isolation: inline         # inline | frame (see "Frame isolation")
    - kind: panel
      id: chats
      label: "QQ chats"
      owner: plugin:qq_feed     # required for panel / renderers
```

规则（检查时不会导入扩展包里的代码）：

- `root` 解析符号链接后必须位于扩展包内；`entry`、`styles` 和 `i18n` 的路径必须位于 `root` 内。对外提供的文件会按这两条检查。
- 只要有 `inline` 贡献项就必须写 `entry`；只要有 `isolation: frame` 贡献项就必须写 `frame`（而且要在 `root` 内）。
- `plugin:` / `tool:` / `trigger:` 所有者必须是本扩展包自己的 manifest 在 `plugins:` / `tools:` / `triggers:` 字段里声明的模块。（随网页界面一起发布的内置贡献项不受此限。）
- `sdk` 是逗号分隔的一组 `>= <= > < = ^ ~` 比较条件。
- 这段配置无效时，只有这个扩展包会被标为损坏：资源库里显示错误，该扩展包的 UI 不加载。

`isolation: frame` 表示把这个贡献项当作一个网页，放在沙箱 iframe 里运行，见 [iframe 隔离](#iframe-隔离)。

## 编写前端部分

入口模块是普通的 ESM。直接 import 的 `vue`、`element-plus` 和 `@kohakuterrarium/ui-sdk` 会经页面的 import map 解析到网页界面自己的 Vue 实例和 SDK，所以不需要打包工具，`template:` 字符串也能用（模板编译器在第一次用到时加载）。

```js
import { defineExtension, useOwner } from "@kohakuterrarium/ui-sdk"

const Panel = {
  setup() {
    const owner = useOwner()
    return { owner, reset: () => owner.call("reset") }
  },
  template: `<div>Turns: {{ owner.state.value?.turns ?? 0 }}
    <button @click="reset">Reset</button></div>`,
}

export default defineExtension((kt) => {
  kt.registerPanel("chats", Panel)
})
```

下面以 `kt.` 开头的代码片段都写在这个函数里。

### `kt` 对象（传给 `register(kt)`）

| 成员 | 用途 |
|---|---|
| `kt.package`、`kt.sdkVersion` | 身份信息 |
| `kt.signal` | 扩展被释放时触发取消的 AbortSignal，用于异步初始化。之后才注册的贡献项会被忽略。 |
| `kt.onDispose(callback)` | 注册同步清理函数，在扩展包卸载、重新加载、切换主机或注册失败时执行。返回一个用来注销它的函数。释放之后才注册的回调会立即执行。 |
| `registerTab / registerPanel / registerRailGroup / registerSettingsSection / registerToolRenderer / registerTriggerRenderer / registerWidgetRenderer (id, component, options?)` | 为声明过的贡献项提供组件。没声明过的 id 会当场添加；这时属于运行时模块的类型需要 `options.owner`，未声明的小组件需要 `options.renderer`。`registerWidgetRenderer` 还接受 `version` 和 `surfaces`（`chat`、`canvas`、`side-panel`、`modal`）。 |
| `kt.t(key, params)` | 从扩展包的 i18n 文件里取文案（支持 `{name}` 插值） |
| `kt.assetUrl(path)` | UI 根目录下某个文件的 URL，带当前有效的 Token（Token 会在过期前续签） |
| `await kt.freshAssetUrl(path)` | 签发一个新的资源 Token 并返回 URL；用于 iframe 导航，或长时间闲置后加载资源。续签失败、扩展或主机发生变化时 reject。导航时不要复用 iframe 里带旧 Token 的 URL。 |
| `kt.api.get/post/put/patch/delete/request` | 原始路由兜底：当前主机上的 `/api/ext/<pkg>/<path>`。resolve 为 `{data, status, headers}`；被拒绝时 reject，`error.response` 结构相同。最后一个参数接受 `params`、`headers`、`timeout`（毫秒）、`signal`、`responseType`（`text`、`blob`、`arraybuffer`）和 `onUploadProgress({loaded, total, progress})`；其他选项会被丢掉，控制台会提示 |
| `kt.ws(path)` | 连到 `/api/ext/<pkg>/<path>` 的 WebSocket（原始路由兜底） |
| `kt.openTab(id)` | 按字符串 id 打开本扩展包贡献的某个标签页；设置这类核心标签页用 SDK 的具名导出 `openTab` |
| `kt.registerCommand(id, handler, options?)`、`kt.storage` | 提供[命令](#命令与快捷键)的处理函数；每个扩展包独立的[存储](#主机服务) |
| `kt.registerStatusItem(id, component, options?)` | 提供[状态栏项](#状态栏项) |
| `kt.registerMessageRenderer(id, component, options?)` | 提供[消息渲染器](#消息渲染器)的组件；未声明的需要 `options.renderer` |
| `kt.registerTrayItem(id, handler)`、`kt.registerNotificationChannel(id, handler)` | 提供[托盘菜单项](#托盘菜单项)或[通知渠道](#通知渠道)的处理函数 |
| `kt.registerFileView(id, component, options?)` | 提供[文件视图](#文件视图)；未声明的需要 `options.patterns` |
| `kt.registerGraphBadge(id, component, options?)`、`kt.registerGraphPanel(id, component, options?)` | 提供[关系图的徽标或面板](#关系图的徽标与面板) |
| `kt.registerMessageDecorator(id, component, options?)` | 提供[消息装饰](#消息装饰) |
| `kt.registerAction(id, handler, options?)` | 提供[动作](#动作)的处理函数；未声明的动作需要 `options.targets` |
| `kt.registerVoiceRecognizer(id, recognize, options?)` | 提供在浏览器里运行的[语音识别器](#浏览器听写)；id 必须在清单里声明；`options.live`（SDK 1.4）支持实时听写预览 |
| `kt.registerOverlay(id, component, options?)`、`kt.showOverlay / hideOverlay / toggleOverlay(id)` | 提供并控制[悬浮窗](#悬浮窗) |

### SDK 导出（`@kohakuterrarium/ui-sdk` v1）

SDK 1.4 给 `kt.registerVoiceRecognizer(id, recognize, { live })` 增加了可选的 `live` 回调，用于普通听写时的实时预览（见[浏览器听写](#浏览器听写)）。依赖 `live` 的包声明 `ui.sdk: ">=1.4,<2"`；保留 `ui.sdk: ">=1.3,<2"` 的包在 SDK 1.3 上也能加载，只是 SDK 1.3 会忽略第三个参数，仍用整段 `recognize`。

SDK 1.3 新增了 `kt.registerVoiceRecognizer`；用到它的包必须声明 `ui.sdk: ">=1.3,<2"`。

SDK 1.2 新增了 `kt.signal` 和显式的 `useWorkContext({ target, enabled })` 观察。用到这些 API 的扩展包要声明 `ui.sdk: ">=1.2,<2"`。

SDK 1.1 新增了 `NewSessionDialog` 和 `openChat`；用到它们的扩展包必须声明 `ui.sdk: ">=1.1,<2"`。

`NewSessionDialog` 就是主机平时用的新建对话框。只在用户做了某个操作之后才挂载，最好用 Vue 的 `Teleport` 放到 `body` 下。可选的 props `initialConfig`、`initialName`、`initialPwd` 和 `initialAttachMode`（默认 `chat`，也可以是 `both` 或 `none`）用来预填表单，它们本身从不启动对话。处理 `close` 事件来卸载它。启动成功后 `started` 事件带着 `{id, opened}`。

`await openChat({sessionId, creatureId?}, {signal?})` 打开一个正在运行的对话，并聚焦指定的生物（ID、来源名称或 `root`）。它会通过主机校验目标、复用聊天标签页，绝不创建生物或发送消息。目标不可用时 reject；导航被取消，或查找过程中主机／账号变了，返回 `false`。

`SDK_VERSION`、`satisfiesRange`、`defineExtension`、`useExtension`、`useOwner`、`useOverlay`、`useWidget`、`useMessageBlock`、`useMessage`、`useFileView`、`useGraphNode`、`OwnerCallError`、`notifyDesktop`、`openExternal`、`hostInfo`、`useHost`、`useSession`、`useCreature`、`useSessionEvents`、`useWorkContext`、`useLocale`、`useTheme`、`THEME_TOKENS`、`notify`、`ActionButton`、`SettingsGroup`、`SettingsRow`、`confirm`、`openTab`、`FRAME_PROTOCOL`、`FRAME_MESSAGES`、`FRAME_SUPPORTED`、`FrameIsolationUnsupportedError`、`createFrameBridge`（iframe 协议里网页界面这一端；iframe 里的页面改用 `window.kt`）。

### 观察对话里的工作状态

`useWorkContext()` 返回一个只读的 Vue computed ref，反映**网页界面当前对话标签页**的整体活动情况。

`useSession()` 取的是调用它的组件所在的那个对话；`useWorkContext()` 则跟着聚焦的标签页走，当该标签页不是某个运行中对话的实时视图时（比如设置、资源库，或离线查看已保存对话的标签页）返回 `null`。它汇总那个对话里被观察生物的聊天状态和待处理事项（不含频道标签页），不会另起一套监控。切换网页界面所连的主机后，在聚焦的对话绑定到所选主机之前返回 `null`；旧绑定上的事件不会被算成新主机上的工作。

陪伴类组件可以用 `useWorkContext({ retainLast: true })`，这样用户去看预览或设置时，它继续观察上一个聚焦过的运行中对话标签页。跟踪从扩展宿主启动时就开始，早于组件挂载。聚焦另一个运行中的对话会换绑；关掉它的标签页或切换主机则清空。它观察的是已有的聊天连接，不会打开后台监控。

显式的 `target`（ref 或 getter）内容是 `{sessionId, creatureId?, label?}`。观察方会持有一个限定范围的聊天连接，不打开也不聚焦任何标签页；可见聊天里切到另一个 Agent 时，它选定的发言者不变。`enabled` 可以是布尔值、ref 或 getter。停用它，或销毁 effect scope，就释放这个连接。这样可以在对应标签页关着时读取对话，但绝不会启动生物或发起一轮模型调用。目标是否有效由调用方负责，关系图变化后必须更新对话 ID。解析失败时返回 null。

在支持的桌面壳上，这种持续观察也接受来自聚焦中的聊天弹出窗口的显式选择。后台事件、设置或悬浮窗获得焦点，都不会改变选中的对话。在悬浮窗里调用 `openTab` 和 `openChat`，导航发生在主窗口。

`includeSpeech: true` 会额外提供 `speech`：所选生物正在输出的回复的一个临时快照 `{ stream, sequence, text, active, at }`。`text` 只是最新一个分片的末尾 256 个 UTF-16 码元；`at` 是本地收到它的时间（毫秒）。`stream` 变了表示重新开始计算基准，`sequence` 用来去掉重复快照。非 active 的快照里文本是空的。使用方必须让过期的分片失效，并在断线、选择改变或 `active: false` 时停下。开启这个选项不会暴露对话记录、历史回放、推理内容、工具或其他生物的输出，也不会产生 LLM 调用。

| 字段 | 含义 |
|---|---|
| `hostId` | 对话绑定的主机 ID（和网页界面当前所选主机一致）；同源主机为 `null`。 |
| `sessionId` | 当前实时标签页指向的对话 ID 或关系图 ID。 |
| `label` | 标签页显示名，没有时用目标 ID。 |
| `creatureId` | 该对话里选中的生物；频道标签页上为空。 |
| `connected` | 绑定的聊天 WebSocket 是否处于连接状态。断线时的快照不代表新结果。 |
| `status` | 当前工作状态：`'idle'`、`'running'`、`'waiting'`、`'ready'` 或 `'failed'`。 |
| `busy` | 是否有被观察的生物正在处理或等待后台任务，与是否在等用户输入无关。 |
| `started` | 实时观察到的“空闲变忙碌”次数，只保存在内存里。 |
| `completed` | 实时工作结束且没有待回答输入的次数，只保存在内存里。关闭提问、回放历史和恢复快照都不会让它增加。 |

#### 状态优先级

1. **`waiting`**：有输入提示在等用户回应。只要需要输入就优先显示，它可以和 `busy: true` 同时出现，也可以和 `busy: false` 同时出现。
2. **`running`**：被观察的生物正在干活，或有后台任务在跑（`busy: true`）。
3. **`ready` / `failed`**：最近一段结束的工作的结果。`ready` 只表示观察到工作结束了；它不是待处理事项那一级的完成计数，也不保证最后那一轮回复已经完成（比如后台任务可能先结束，自动唤醒的汇报轮之后才开始）。
4. **`idle`**：没有正在跑的工作，也没有待回答的输入。

工作结束后，结果（`ready`/`failed`）会一直留在快照里；显示多久由使用它的组件决定。

#### `started` 计数

只有实时的 `processing_start` 事件让对话从空闲变忙碌时，`started` 才加一。历史回放、重连后的对话快照和输入框的乐观状态都不会让它增加。

要触发“有新结果”的提示，看 `completed` 是否增加；单是从 `waiting` 变回之前保留的 `ready`，并不是新结果。两个计数的重置和绑定规则相同。

使用方在以下时机应重新取基准值：挂载时、切换主机或对话时、scope 销毁时，以及计数变小时。不要把计数当任务 ID 持久化，也不要据此重放过去的提示。只覆盖主机实际观察到的对话。

做自动化测试时，`createMockHost({ work: snapshot })` 接受初始的工作快照，直接更新 `host.state.work` 就能驱动使用方。

### 设置界面与本地化

扩展包的设置节自动套用主机的设置页布局（外层标题、说明、宽度和内边距）。自定义内容直接渲染在这个容器里，不要再重复页面标题。

从 `@kohakuterrarium/ui-sdk` 导入共享的 Vue 控件：

- `SettingsGroup`：把相关的设置行归到一张带标题的卡片里，和内置设置一致。Props：`title`、`description`。Slots：默认（内容行）、`action`（卡片级操作按钮）。
- `SettingsRow`：单个设置行。Props：`title`（必填）、`hint`（可选字符串）、`status`（可选的状态文字）、`tone`（`'muted' | 'ok' | 'warn' | 'error'`，决定状态文字颜色）、`inline`（布尔值；窄屏下保持横向布局）。Slots：默认（交互控件）、`detail`（补充说明，渲染在文字列里 hint 下方）。注意 `status` 是你自己写的文字，不是枚举值。
- `ActionButton`：统一样式的按钮。Props：`variant`（`'primary' | 'secondary' | 'ghost' | 'danger'`）、`size`（`'sm' | 'md'`）、`disabled`、`type`、`icon`。Slots：默认（按钮文字）。事件：`click`。

测试用的 mock 导出了这些控件的语义替身。自定义样式用公开的 `THEME_TOKENS`，不要依赖主机内部的 CSS 类；布局要在浅色、深色、键盘操作和窄屏下都验证过。

`useLocale()` 给出当前语言。翻译字典由扩展包自己提供。你写的界面文字，比如标签、提示气泡、确认框和错误提示，都应该做本地化；用户导入的名称和后端的原始诊断信息则保持原样。语言切换时，界面文字应当响应式更新，不打断正在播放的动画，也不重置临时提示的计时器。

应用设置和对话设置是两回事。要打开或聚焦某个扩展的设置节，用 SDK 的**具名导出**：

```js
import { openTab } from "@kohakuterrarium/ui-sdk"

const openPetSettings = () => openTab({
  kind: "settings",
  id: "settings",
  section: "ext:virtual-pet/pets",
})
```

section 键的格式是 `ext:<installed-package-name>/<section-id>`。在贡献项组件里拼它时，用 `useExtension().package` 动态取安装后的扩展包名，这样即使安装时改了名，深层链接照样有效。设置标签页已经开着时，再次调用也会聚焦到那一节。

*（注意：`kt.openTab("tab-id")` 只用来打开本扩展包声明的自定义标签页贡献项，参数是一个字符串 ID，不是选项对象。）*

### 悬浮窗

`overlay` 画在整个应用之上的一层，用户切页面、切标签页它都在。在 manifest 里声明：

```yaml
contributes:
  - kind: overlay
    id: pet
    label: "Desk pet"
    anchor: bottom-right     # top-left | top-right | bottom-left | bottom-right | center
    width: 160               # pixels, default 320
    height: 160              # default 240
    draggable: true          # default true
    resizable: false         # default false
    clickThrough: false      # default false
    defaultVisible: true     # default true
    surface: app             # app | window (window: a native desktop window, see below)
    alwaysOnTop: true        # window surface only, default true
    windowReady: false       # opt in to ready() presentation handshake
    contentPlacement: false  # preserve transparent margins and content-sized geometry
```

```js
const Pet = { template: `<img src="${kt.assetUrl("pet.png")}" alt="Pet">` }
kt.registerOverlay("pet", Pet, { anchor: "top-left" })   // options override the manifest
kt.showOverlay("pet"); kt.hideOverlay("pet"); kt.toggleOverlay("pet")
kt.isOverlayVisible("pet")  // reactive visibility, including a native window still loading
```

在组件内部，`useOverlay()` 返回 `visible` 和 `bounds`（ref）、`show()`、`hide()`、`toggle()`、`move(left, top)`、`resize(width, height)`、`startDrag(event)`、`mode`（`app` 或 `window`）和 `setHitRegions(regions)`。regions 是最多 16 个 `[x, y, width, height]` 矩形，单位是悬浮窗本地的 CSS 像素；`[]` 让所有输入穿透过去，`null` 恢复主机的默认行为。当 canvas 或 iframe 内容是透明的、DOM 盒子比实际可见内容大时，就用它。应用内拖动时按内容来限位，透明边距可以超出视口。原生窗口用同一组区域做鼠标穿透。

`await getViewport(x, y)` 以悬浮窗本地 CSS 像素返回可见区域 `[left, top, width, height]`。用它让菜单不超出主机视口；原生窗口则是不超出 `(x, y)` 处显示器的工作区。透明的悬浮窗可能伸到这个区域之外。较旧的桌面壳返回 `null`，这时退回用悬浮窗自身尺寸。

`registerOverlay` 的选项里可以带一个 `controller` 组件：扩展包加载期间，它在主窗口里挂载一次，悬浮窗隐藏或画在独立窗口时也一样。它能用 `useExtension()`，但没有 `useOverlay()` 上下文。用它做轻量的工作状态／命令转发和清理，不要拿来当第二个渲染器。

- 默认由主机画一个标题栏和隐藏按钮，`resizable` 时再加缩放手柄。`clickThrough: true` 时主机不画任何边框，悬浮窗也不拦截鼠标，只有带 `kt-overlay-hit` 类的元素会拦截。在这种元素的 `pointerdown` 处理函数里调用 `startDrag(event)`，用户就能拖动它。
- 悬浮窗第一次显示时才加载。位置、大小和可见性按主机记在浏览器里；设置 → 悬浮窗列出所有悬浮窗，每个带一个开关和“重置位置”。
- 如果同一个扩展包恰好声明了一个设置贡献项，设置 → 悬浮窗里还会提供一个可展开的配置区。展开时才加载，悬浮窗从没显示过也行。如果扩展包有多个设置节，注册时用 `kt.registerOverlay("pet", Pet, { settingsSection: "preferences" })` 指定一个本扩展包的 ID。这个显式关联要等入口加载后才可用；跨扩展包的 ID 会被拒绝。
- `startupGroup: pet` 表示参与主机的单宠物选择。**设置 → 悬浮窗 → 宠物**管理选中哪种类型，另有一个单独的显示开关。显示另一只宠物会替换当前这只；隐藏状态下换类型，仍然保持隐藏。关掉宠物这件事在刷新和重启后依然有效。外观和行为在各个扩展包自己的设置里配，那里可以用 `openTab({ kind: "settings", id: "settings", section: "overlays" })` 链到主机设置。替换时会等上一个原生窗口关闭，把同一只宠物切回应用内也一样；关闭失败时出现“重试”，而不是同时显示两只。
- 迁移旧偏好时，先选被明确设为显示的宠物，其次选默认显示且没有被明确隐藏的宠物。所以只隐藏了 Live2D 时，仍在显示的 sprite 宠物会保留。原来没有任何宠物显示时，明确的隐藏选择保持隐藏；只有全新的偏好才使用 `startupFallback: true`。原来有多只在显示的，按确定的规则归并为一只。选中项和可见性按主机／用户分别记录，存在带防抖写入的 UI 偏好存储里。迁移和应用默认值之前会先恢复后端偏好，即使只启用了经主机校验的虚拟宠物也是如此：它实际所属的 `pet` 组来自主机的共享贡献策略。被禁用的扩展包不渲染；选中的扩展包缺失时，不会悄悄换选另一只宠物。inline 入口可以用 `kt.consumeStartupFallback(id)` 用掉它那一次性的后备机会来初始化外观。其他启动分组仍然是每次运行后备一次。
- 悬浮窗以 inline 方式跑在网页界面的源里，信任级别和其他贡献项一样。

#### 桌面窗口悬浮窗

当网页界面由安装版应用（Tauri 壳）承载时，`surface: window` 的悬浮窗会画在桌面上一个单独的无边框透明窗口里。其他情况（浏览器、`kt app`）下，它和 `surface: app` 一样画在应用层，所以同一个组件在任何宿主上都能用。

- 第三方扩展包需要用户同意：用户必须为该悬浮窗打开**设置 → 悬浮窗 → 在桌面显示（独立于此窗口之外）**。在此之前它留在应用层。经主机审核的内置虚拟宠物可以默认显示在桌面上，主机会核对它的 manifest 和 UI 摘要是否完全一致。下面两个选项都不会授予这个权限。
- `windowReady: true` 时，应用内渲染器会一直保留，直到它调用 `ready()`；随后创建一个隐藏的原生渲染器，等它也调用了 `ready()` 才显示出来。应用内容变得不可用时调用 `ready(false)`。失败或超时会保留应用内的显示，并给出明确的重试入口。
- `contentPlacement: true` 时，按内容定尺寸的窗口只要还有一部分够得着，就保留它原生的位置和大小：不会定期收缩它，也不会把透明边距拉回屏幕内。用 `getViewport()` 让菜单保持可见。不开这个选项时，壳会把整个窗口放进某个显示器的工作区。缺少所需能力的壳使用应用层。
- `alwaysOnTop` 让它置于其他应用之上；`anchor`、`width`、`height` 决定它在主显示器上的初始位置，用户挪过之后的位置由壳记住。
- `clickThrough: true` 时，窗口只在带 `kt-overlay-hit` 类的元素上接收鼠标，其余部分的点击穿透到下面。要移动窗口，在这种元素的 `pointerdown` 处理函数里调用 `startDrag(event)`。拿不到可靠全局指针坐标的壳（包括 Wayland）会把这类悬浮窗留在应用层。
- 没有 `clickThrough` 时，主机画一个标题栏，可以拖动窗口和隐藏悬浮窗。
- 在窗口悬浮窗里，`move(left, top)` 和 `resize(width, height)` 用逻辑像素，`hide()` 关闭窗口。缩放时保持原生的底部居中锚点；定位用壳提供的几何信息，而不是 WebView 的 `screenX/Y`。“重置位置”会让按内容定尺寸的悬浮窗重新居中，其他的恢复声明的尺寸和锚点。尚未执行的重置在下次打开原生窗口时生效。
- 这个窗口加载的网页界面和主窗口同源、用同一个 session cookie。壳只允许悬浮窗移动、缩放和关闭它自己；它不能打开别的窗口，也不能调用应用的其他原生命令。

### 命令与快捷键

`command` 贡献项往搜索（Ctrl+K）里加一条命令，还可以带一个应用内组合键：

```yaml
contributes:
  - kind: command
    id: toggle-pet
    label: "Toggle desk pet"
    icon: i-carbon-paw
    keywords: "cat overlay"          # extra search words
    shortcut: "Ctrl+Alt+P"           # needs Ctrl, Alt or Meta; one key (A-Z, 0-9, F1-F12)
```

```js
kt.registerCommand("toggle-pet", () => kt.toggleOverlay("pet"))
```

扩展包还没加载时就能搜到这条命令；执行命令（或按它的快捷键）会先加载扩展包，再调用处理函数。处理函数出错时弹出错误 toast。在 macOS 上，`Ctrl` 同时匹配 `Cmd`。应用自己占用的快捷键（`Ctrl+K`、`Ctrl+Shift+0`、`Ctrl+1`…`Ctrl+6`）或先注册的命令已经占用的快捷键会被忽略，控制台给出警告。这些快捷键在应用窗口有焦点时生效；系统全局快捷键是桌面壳的功能。

### 浮动面板

每个 `panel` 都在对话页浮动面板的**更多**菜单里（在手机菜单里是一行）；写了 `dock: true` 则改为单独给它一个按钮。它以浮动小组件的形式打开，标题是面板的 `label`，也可以像内置小组件一样固定到侧边栏。只有当前打开的对话里那只生物加载了对应插件时，面板才显示内容，否则会说明原因。

```yaml
- kind: panel
  id: queue
  label: Queue
  icon: i-carbon-task
  owner: plugin:job_queue
  dock: true
```

### 状态栏项

`status-item` 是对话顶栏里的一小段。位置、排序和宽度上限由主机决定；组件负责画内容、处理自己的点击（要弹出内容就用 `el-popover`）。

```yaml
- kind: status-item
  id: branch
  label: Git branch
  side: left          # left | right (default right)
  maxWidth: 120       # 24..320 px (default 160); overflow is clipped
  order: 10           # lower first within a side
```

```js
kt.registerStatusItem("branch", {
  setup() {
    const owner = useOwner()
    return { owner }
  },
  template: `<span>{{ owner.state.value?.branch ?? "—" }}</span>`,
})
```

状态栏项只展示它的所有者（扩展包后端）保存的状态，不读取也不修改对话内容。

### 动作

`action` 在它指定的那些位置加一个按钮或菜单项。主机调用处理函数时传入被操作对象的只读描述。动作从不修改已保存的内容，实际工作由所有者（扩展包后端）完成。

```yaml
- kind: action
  id: translate
  label: Translate
  icon: i-carbon-translate
  targets: [message, tab]   # message | composer | tab | rail-item | file | graph-node | graph-edge
  roles: [assistant]        # message only: assistant | user | tool | system (default assistant)
```

```js
kt.registerAction("translate", async (ctx) => {
  if (ctx.target === "message") await kt.api.post("translate", { text: ctx.text })
})
```

| 目标 | 呈现方式 | 传给处理函数的 context |
|---|---|---|
| `message` | 角色匹配的消息悬停工具条上的按钮 | `id`、`role`、`text`、`turn`、`tab` |
| `composer` | 输入框工具栏上的按钮 | `tab`、`draft`、`setDraft(text)`、`insertText(text)` |
| `tab` | 标签页右键菜单里的一行 | `id`、`kind`、`label` |
| `rail-item` | 侧栏项目右键菜单里的一行 | `id`、`name` |
| `file` | 工作区文件树右键菜单里的一行 | `path`、`name`、`isDirectory`、`node`（文件所在的机器，`_host` 表示本服务器） |
| `graph-node` / `graph-edge` | 关系图右键菜单里的一行 | `kind`、`id`、`name`、`sessionId` |

composer 的 context 只能往用户正在输入的草稿里填内容，用户自己点发送之前什么都不会发出去。如果内容必须进到 Agent 或保存下来的对话记录里，要走后端插件 hook。

### 消息渲染器

`message-renderer` 把助手回复里的某种代码块渲染成组件。它是一种新回答格式的显示端：后端插件教模型这种格式，模型把它当普通文本写出来，渲染器负责画。保存下来的回复保留代码块原文，所以 CLI 和对话记录里看到的是原始文本。

```yaml
- kind: message-renderer
  id: poll
  renderer: demo.poll   # dotted id; the fence info string is exactly this
```

````
```demo.poll
{"question": "Which database?", "options": ["SQLite", "Postgres"]}
```
````

```js
import { defineExtension, useMessageBlock } from "@kohakuterrarium/ui-sdk"

kt.registerMessageRenderer("poll", {
  setup() {
    const block = useMessageBlock() // { id, source: Ref<string>, say(text) }
    return { block }
  },
  template: `<button @click="block.say('SQLite')">{{ block.source.value }}</button>`,
})
```

主机遵循这些规则：

- **只处理已闭合的代码块。** 还在流式输出中的代码块保持原文显示，等结束行到了才渲染，所以组件不会拿到半截内容。
- **降级显示。** 渲染器没注册时，它就显示为普通代码块。组件解析不了 `source` 时应当显示原文。
- **内容不可信。** `source` 是模型写的文本。当数据解析，绝不要当 HTML 插入。任何需要后端的事都走 `useOwner()`。
- **回发消息。** `say(text)` 把 `text` 当作普通用户消息发出去，Agent 和对话记录都看得到。以 `/` 开头的文本会被拒绝。
- **配对。** renderer id 在 `client_hello` 里上报。插件把它列进 `prompt_renderers`，并且只在这个 id 处于挂载状态时才从 `presentation_contribution` 返回提示词，这样只有能渲染出来时模型才知道有这种格式。`examples/ui-extensions/poll-block` 是一个完整的扩展包。

### 消息装饰

`message-decorator` 在消息上方（`header`）或下方（`footer`）加显示内容：一行费用、一个徽标、一个翻译开关。它放在消息旁边，从不进正文，也不能改消息或已保存的内容。需要持久化的状态由所有者（扩展包后端）或插件 hook 保存。

```yaml
- kind: message-decorator
  id: cost
  position: footer      # header | footer (default footer)
  roles: [assistant]    # assistant | user | tool | system (default assistant)
  maxHeight: 60         # 16..400 px (default 120); taller content scrolls
```

```js
import { useMessage, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerMessageDecorator("cost", {
  setup() {
    const message = useMessage() // read-only ref: { id, role, text, turn, tab }
    const owner = useOwner()
    return { message, owner }
  },
  template: `<small>{{ owner.state.value?.costs?.[message.id] ?? "" }}</small>`,
})
```

一条消息上，每个扩展包最多显示三个装饰。

### 文件视图

`file-view` 用你的组件代替代码编辑器来显示工作区文件。它只是对已打开缓冲区的只读呈现：编辑、保存和磁盘上的文件仍归代码编辑器管。

```yaml
- kind: file-view
  id: table
  label: Table
  icon: i-carbon-table
  patterns: ["*.csv", "*.tsv"]   # "*.ext" matches the end of the base name; others match exactly; case-insensitive
  defaultView: false             # true opens matching files in this view first
```

```js
import { useFileView } from "@kohakuterrarium/ui-sdk"

kt.registerFileView("table", {
  setup() {
    const file = useFileView() // read-only ref: { path, name, content, language }
    return { file }
  },
  template: `<pre>{{ file.content }}</pre>`,
})
```

编辑器工具栏上，每个匹配的视图对应一个按钮；再点一次当前显示的视图，就回到代码编辑器。内容跟着缓冲区走，所以 Agent 的修改或用户的输入都会反映到视图上。

### 关系图的徽标与面板

`graph-badge` 是关系图节点上的小组件；`graph-panel` 是打开某只生物或某个频道后**详情**下面的一节，分组则显示在它的卡片里。两者都用 `useGraphNode()` 读节点信息，并声明自己适用哪些节点类型。

```yaml
- kind: graph-badge
  id: health
  nodes: [creature]            # creature | channel | group (default: all three)
- kind: graph-panel
  id: history
  label: History
  nodes: [creature, channel]
```

```js
import { useGraphNode, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerGraphBadge("health", {
  setup() {
    const node = useGraphNode() // read-only ref: { kind, id, name, sessionId }
    const owner = useOwner()
    return { node, owner }
  },
  template: `<span>{{ owner.state.value?.health?.[node.id] ?? "" }}</span>`,
})
```

画布缩得很小时不画徽标。关系图动作（`graph-node`、`graph-edge`）收到的同样是 `{ kind, id, name, sessionId }`。

### 托盘菜单项

`tray-item` 在桌面应用的托盘图标菜单里加一项，位置在“显示 KohakuTerrarium”和“退出”之间，选中它就执行处理函数。它只在桌面应用里生效，其他环境忽略。壳最多显示 12 项，标签最长 60 个字符。页面必须开着（窗口可以藏在托盘里），因为处理函数是在页面里跑的。

```yaml
- kind: tray-item
  id: pause
  label: Pause the bot
```

```js
kt.registerTrayItem("pause", async () => {
  await kt.api.post("pause", {})
})
```

### 通知渠道

网页界面每次发出需要关注的事件（生物在等用户，或一轮结束），都会调用 `notification-channel` 的处理函数。用它把事件转发到聊天软件或 webhook。它遵从用户的“生物在等你时通知”／“回答完成时通知”设置，并且跑在打开着的网页界面里，所以只有页面开着时才能收到事件。不能依赖浏览器的投递，应该放到后端插件里做（`on_event`）。

```yaml
- kind: notification-channel
  id: webhook
```

```js
kt.registerNotificationChannel("webhook", async (event) => {
  // event: { kind: "waiting-input" | "completed", title, body, target }
  await kt.api.post("notify", event)
})
```

处理函数失败只记一次日志，不影响其他渠道。

### 浏览器听写

在 `ui.contributes` 里加一个 `voice-recognizer`，就能使用现有的麦克风和输入框。每一项是用户在本浏览器的**设置 → 语音**里可选的一个识别器。它的入口按需加载：第一次需要这个识别器时才加载，而不是在某个贡献项渲染时加载。

```yaml
- kind: voice-recognizer
  id: dictation
  label: Browser dictation
```

在包的入口里注册清单里声明的同一个 id；未声明的 id 不能注册。这里 `transcribe` 是你自己的端上解码器：

```js
const recognize = async ({ samples, language, words = [], signal }) => {
  return transcribe(samples, { language, words, signal })
}
kt.registerVoiceRecognizer("dictation", recognize)
```

`samples` 是一段刚录完的录音的副本（单声道 16 kHz `Int16Array`）。`language` 是语言提示，可能为空。返回最终文本；`signal` 中止时停止工作；失败就抛错。用户取消或包卸载时 `signal` 会中止；即使识别器不理会 `signal`，尚未完成的调用也会被拒绝。回填和重试由 KT 处理。用 `kt.onDispose` 释放 worker 和模型。识别器只能 inline 运行（`isolation: frame` 会被拒绝），并且只在它包的 UI 已启用并加载时存在。

`words` 是可选的拼写提示，来自用户自定义词汇和当前输入框相关的名称。不支持时可忽略。只返回听到的内容，不要复述提示列表：语音对话会在停顿后自动发送。KT 负责检测停顿并传入完整音频片段，不要求流式识别。静音返回空字符串，失败则抛错。

#### 实时预览（SDK 1.4）

`recognize` 始终必填。要在普通听写时把临时文字显示在输入框上方，把 `live` 函数作为第三个参数传给同一个注册调用即可（`kt.registerVoiceRecognizer("dictation", recognize, { live })`）。每个识别器 id 只注册一次，首个注册生效：

```js
const live = async ({ audio, language, words = [], signal, preview }) => {
  const chunks = []
  let length = 0
  for await (const chunk of audio) { // Int16Array，16 kHz 单声道；录音结束时读到 EOF
    chunks.push(chunk)
    length += chunk.length
    // 在这里喂给你自己的流式会话；可选调用 preview(text)，传当前完整预览文字
  }
  signal.throwIfAborted()
  const all = new Int16Array(length)
  for (let i = 0, at = 0; i < chunks.length; i++) {
    all.set(chunks[i], at)
    at += chunks[i].length
  }
  return transcribe(all, { language, words, signal }) // 读完 EOF 后返回整段录音的完整终稿
}
```

- `live({ audio, language, words, signal, preview })` 返回 `Promise<string>`，结果是整段录音的完整终稿。`audio` 是单声道 16 kHz `Int16Array` 块的 `AsyncIterable`。必须先把 `audio` 读到 EOF（录音结束时结束）再 resolve；没读到 EOF 就结束会让本次调用失败。`language`、`words`、`signal` 的含义与 `recognize` 相同；只返回听到的内容（静音返回空字符串），不要返回提示词列表。
- `preview(text)` 可选。传当前**完整**预览文本，不是增量；传 `""` 可清空当前预览。KT 只在录音中或写入中、且预览非空时把它显示在输入框上方；它绝不写进草稿，也不会被单独发送。取消或卸载后的预览会被忽略。不提供预览时完全可以不调 `preview`。
- KT 只在普通听写且使用浏览器识别器时调用 `live`，录音达到 0.4 秒（16 kHz 下 6,400 个样本）就开始，不等下一块；之后的音频块和收尾音频继续从 `audio` 传入。短于 0.4 秒的录音仍按误触丢弃。语音对话（Talking）从不调用 `live`，仍把完整片段交给 `recognize`。`live` 可能和 `recognize` 或另一次 `live` 并发运行，请自行串行化共享的模型状态，不要让重叠调用在请求中途交叉切换模型。
- 没注册 `live` 的识别器（包括 SDK 1.3 的包）仍在录音结束时由 `recognize` 一次拿到完整录音。重试失败或丢弃的录音（无论是用原识别来源还是临时改用的去向）始终对整段录音做完整转写（浏览器识别器走 `recognize`），绝不走 `live`。
- `live` 提前失败时，KT 会让录音继续、不自动重试，等用户停止录音时再报错并保留录音，供手动整段重试。失败请抛错；`signal` 中止时停止处理——和 `recognize` 一样，即使不理会 `signal`，取消或包卸载时未完成的调用也会 reject。取消不能收回已经交给 `audio` 的音频块（引擎可能已处理过）：请停止消费 `audio`、释放会话并丢弃迟到结果。

扩展会收到录音和词汇提示，请只选择可信的包。若转发给其他服务，请告知用户。浏览器识别失败时 KT 不会自动上传录音，用户可以明确选择把这条录音交给主机重试。

### iframe 隔离

`isolation: frame` 的贡献项是一个网页（`ui:` 段里的 `frame:`），运行在带 `sandbox="allow-scripts"` 的 iframe 里。这个页面的源是不透明的（opaque origin）：它读不到网页界面的 DOM、cookie、local storage 和 Token，不能导航或打开窗口，自己也发不了网络请求。它只能通过 `window.kt` 和网页界面通信，这个对象由主机在页面自己的脚本运行之前注入。不完全信任的代码（比如来自市场的扩展包）就用这种方式。

```yaml
ui:
  frame: ui/frame.html
  contributes:
    - kind: tab
      id: board
      label: Board
      isolation: frame
```

```html
<!-- ui/frame.html -->
<link rel="stylesheet" href="style.css">
<div id="app"></div>
<script src="app.js"></script>
```

```js
// ui/app.js (a classic script)
async function start() {
  const ctx = await kt.ready // { package, id, locale, dark, tokens, subject }
  const data = await kt.api.get("items") // /api/ext/<package>/items
  const result = await kt.owner.call("reset", {}) // the contribution's owner
  const show = (state) => (document.querySelector("#app").textContent = JSON.stringify(state))
  kt.owner.onState(show)
  kt.notify("saved", "success")
}
start()
```

| `window.kt` | 用途 |
|---|---|
| `ready`、`context`、`onContext(fn)` | 扩展包名、语言、`dark`、主题 `tokens`，以及 `subject`：本贡献项正在为哪个消息块、消息、文件或关系图节点渲染 |
| `api.get/post/put/patch/delete(path, data?)`、`api.request({method, path, data})` | 只能访问扩展包自己的 API；超出范围的路径一律拒绝 |
| `owner.call(action, args)`、`owner.state`、`owner.onState(fn)`、`owner.on(event, fn)` | 所有者的 RPC 和推送 |
| `notify(message, kind?)`、`openTab(id)`、`say(text)`、`resize(height)` | 弹 toast、打开本扩展包自己的标签页、发送一条用户消息（消息渲染器用）、设置内嵌 iframe 的高度 |

主机强制执行这些限制：

- **内容安全策略（CSP）。** 脚本、样式、图片和字体只能从扩展包的资源目录加载（相对 URL 按它解析）；`connect-src`、`frame-src`、`object-src` 都是 `'none'`，`eval` 被禁。页面自带的 `<base>` 和 CSP 标签会被丢弃。
- **只支持经典脚本。** ES module 脚本需要跨源访问权限，而不透明源没有；请把页面打包成经典脚本，或写成内联脚本。
- **唯一的消息协议**（`kt-ui-frame/1`），消息结构会校验：大小、路径和消息长度都有上限，只读取来自本 iframe 窗口的消息，同时在途的请求最多 32 个。
- **桌面窗口悬浮窗**同样是 iframe，所以 iframe 隔离的悬浮窗不会和页面同源；要开自己的原生窗口，仍然需要用户同意。

frame 贡献项不经 `entry` 加载；一个扩展包可以同时有 inline 贡献项（来自 `entry`）和 frame 贡献项（来自 `frame`）。

### 主机服务

这些调用在有桌面壳时用壳的能力，没有时走合理的浏览器替代方案：

| 调用 | 行为 |
|---|---|
| `notifyDesktop(title, body?)` | 桌面应用里发系统通知，其他环境弹应用内 toast。resolve 为 `"native"` 或 `"toast"`。 |
| `openExternal(url)` | 在应用外打开 `http(s):` 和 `mailto:` 链接。其他协议 resolve 为 `false`。 |
| `hostInfo()` | `{ kind: "tauri" \| "pywebview" \| "browser" }` |
| `kt.storage.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 当前浏览器／用户配置里的 JSON 值，各扩展包独立；存储被禁用时只留在内存里。 |
| `await kt.preferences.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 仅限 inline 扩展：用于不常改动的 JSON 设置，按扩展包隔离，走 KT 的混合 UI 偏好机制。读取优先用本地值，并会 await 后端的兜底；写入在本地立即生效，经防抖写到当前主机的 UI 偏好存储。 |

`useOwner()` 返回：

| 成员 | 含义 |
|---|---|
| `state` | ref：所有者的 `ui_state()`，每次 `"state"` 推送都会整个替换 |
| `status` | ref：`idle` / `loading` / `ready` / `absent`（所有者未加载）/ `error` |
| `error` | ref：最近一次错误信息 |
| `call(action, args)` | 执行 `ui_call`；失败时以 `OwnerCallError`（`code`、`status`）reject |
| `on(event, fn)` | 其他推送；`"*"` 收到 `(event, data)`；组件卸载时自动移除 |
| `refresh()` | 重新读取 `ui_state()` |

对运行时所有者来说，作用范围是组件挂载所在的对话和其中聚焦的生物；用户换了焦点，它也跟着换。

渲染器通过 prop 拿到自己的块：工具渲染器拿到 `call`（工具调用记录：`name`、`args`、`status`、`result`……），触发器渲染器拿到 `event`（`triggerName`、`triggerUiName`、`content`、`triggerContent`、`channel`、`sender`）。触发器渲染器按触发器 id 或触发器类的 `ui_name` 匹配，所以运行时添加、id 自动生成的触发器也能找到它的渲染器。

小组件渲染器拿到 `widget`（`id`、`renderer`、`version`、`title`、`spec`、`state`、`surface`、`interactive`、`awaiting`、`closed`、`fallback`）和 `host`（`send(name, data)` 发送小组件消息，`setState(patch)` 防抖保存状态）。嵌套组件用 `useWidget()` 拿到同样这两个对象。

颜色和尺寸来自 CSS 变量（`THEME_TOKENS`，如 `--color-surface`、`--color-text`、`--kt-fs-body`），会跟随深色模式。

## 编写所有者端

每种所有者实现的都是同一套可选接口：

```python
from kohakuterrarium.modules.ui_owner import (
    OwnerArgumentError, OwnerForbiddenError, UIOwnerMixin,
)

class PackageUI(UIOwnerMixin):                     # referenced by ui.handler
    def ui_state(self, context=None) -> dict:       # sync or async
        return {"bound": self.bound}

    def ui_call(self, action, args, context=None):  # sync or async
        if action == "bind":
            if context.multi_user and not context.is_admin:
                raise OwnerForbiddenError("admins only")
            ...
            self.ui_emit("state", self.ui_state())   # push to subscribers
            return {"ok": True}
        raise OwnerArgumentError(f"unknown action {action}")

    def close(self):          # optional; or `async def aclose(self)`
        ...                   # release resources when the handler is replaced
```

- **扩展包**：`ui.handler` 指向一个类；每个主机进程在首次使用时创建一个实例。只有**这个扩展包自己的** manifest 变了才会重建（装别的扩展包不会动它）；被换下的实例如果有 `aclose()` / `close()`，会被调用。
- **插件、工具、触发器**：直接在类上实现这些方法。调用由目标生物上正在运行的实例处理。`BasePlugin`、`BaseTool` 和 `BaseTrigger` 已经提供了 `ui_emit`。触发器可以设置类属性 `ui_name`，这样不管运行时 id 是什么，都能用 `trigger:<ui_name>` 找到它。
- 方法签名接受 `context` 时，`ui_state` 和 `ui_call` 才会收到它。它是一个 `UICallContext`（从 `kohakuterrarium.api.ext` 导出）：`user_id`、`role`、`owner`、`creature_id`、`multi_user`（主机是否以多用户模式运行）和 `is_admin`（多用户模式下看是否管理员角色，否则看管理员 Token，规则和 `require_admin` 一致）。它的 `data_dir` 是调用者名下存放所有者文件的目录，不存在时会创建；插件可以从 `PluginContext.data_dir()` 拿到同一个。WS 订阅时会先跑一次 `ui_state(context)`，让所有者有机会拒绝。
- **错误**：动作或参数不对时抛 `OwnerArgumentError`（400 `bad_request`）；调用者无权执行时抛 `OwnerForbiddenError`（403 `owner_forbidden`，在 socket 上是一个 `error` 帧；不按故障记日志）。其他任何异常都是 500 `owner_failed`，并记录 traceback。
- `ui_emit(event, data, user_id=None)` 在没有 UI 订阅时什么也不做；可以从任意线程调用。

### 多用户主机（扩展包所有者）

扩展包所有者由主机上的所有用户共用，所以在多用户主机上：

- `ui_state` 和 `ui_call` **必须接受 `context`**，否则每个请求、调用和订阅都会以 403 `owner_not_multi_user` 拒绝。
- 推送只发给 `ui_emit(..., user_id=)` 指定的用户。不指定用户的推送只在单用户主机上能到达订阅者。

运行时所有者（插件／工具／触发器）位于某个用户自己的引擎里，所以它们的推送会发给那只生物的所有订阅者。

### 在生物身边运行的代码（`ui.node`）

生物可能跑在服务器进程里，也可能跑在[独立进程](../reference/configuration.md#节点进程-nodejson)里。`ui.handler` 总是在服务器里运行，`ui.api` 只要不用 `current_engine` 也是。所以，凡是要查看运行中的生物，或者查看插件、工具放在内存里的东西，都写进 `ui.node` 指定的模块。两种部署下写法一样：

```python
# my_pkg/node.py                       (ui.node: my_pkg.node)
from kohakuterrarium.errors import NotFoundError

def bots(engine):
    return [c.name for c in engine.list_creatures()]

async def status(engine, *, creature):         # sync or async
    if creature not in engine:
        raise NotFoundError("That creature does not run")
    return engine.get_creature(creature).get_status()
```

```python
# my_pkg/api.py                        (ui.api: my_pkg.api:router)
from fastapi import APIRouter, Depends
from kohakuterrarium.api.ext import package_node

router = APIRouter()

@router.get("/bots")
async def bots(node=Depends(package_node)):
    return await node.call("bots")

# my_pkg/ui.py                         (ui.handler: my_pkg.ui:PackageUI)
class PackageUI:
    async def ui_state(self, context):
        return {"bots": await context.node.call("bots")}
```

如果 `kohaku.yaml` 里的 `framework` 没有包含当前运行的 KohakuTerrarium 版本，这个扩展包的页面顶部会有一行提示，并说明怎么更新。页面照常可用。

- 函数的第一个参数是引擎，后面是关键字参数。参数和返回值都是 JSON 数据。只能调用模块自己定义的公开函数；名字不存在是 `NotFoundError`。
- 30 秒没有返回就抛异常。`kohakuterrarium.errors` 里的类型化错误会原样传回（在路由里 `NotFoundError` 是 404，`InvalidRequestError` 是 400，`ConflictError` 是 409）。
- `node.call(...)` 查的是调用者自己的生物。在开了用户账号的主机上，`node.call_all(...)` 查所有账号的生物并返回列表，其中任何一个没应答就抛异常。用它时要放在 `require_admin` 之后。
- 删除生物可能正在用的文件之前，先问一遍；只有拿到了答复、且答复是没有生物在用时，才能删。
- `examples/packages/live2d_pet` 是一个完整的扩展包。

### 主机级资源

有些扩展包资源属于整个主机，而不是某个用户（比如绑定在主机上的聊天机器人、硬件设备）。生物内部的代码这样询问自己能不能用：

```python
from kohakuterrarium.terrarium import host_resources_allowed

def use_the_device(context):  # ToolContext / PluginContext / bound trigger / Agent
    if not host_resources_allowed(context):
        raise PermissionError("Only an administrator may use the device.")
```

答案来自引擎的 `host_resources` 标志（`Terrarium(host_resources=...)`，默认 `True`）。单独运行的 Agent，或不属于任何引擎的调用来源，视为允许。在多用户主机上，API 层按用户引擎设置这个标志：管理员为 `True`，其他用户和匿名槽位为 `False`；每次请求都会刷新，所以角色变更会作用到运行中的引擎。单用户主机、`kt run` 和 CLI 保持 `True`。

内置的 `budget` 插件就是一个可运行的例子（实现了 `ui_state()`，并在每一轮和每次工具调用后推送 `"state"`）。

## 所有者的 RPC 与推送协议

HTTP（走正常的认证层；强制开启多用户模式时，匿名调用者得到 401）：

```
POST /api/extensions/owner/state
  {"owner": "plugin:budget", "session_id": "<graph id>", "creature_id": "<id or name>"}
  → {"owner": "plugin:budget", "state": {...}}

POST /api/extensions/owner/call
  {"owner": ..., "session_id": ..., "creature_id": ..., "action": "reset", "args": {}}
  → {"owner": ..., "result": ...}
```

运行时所有者必须带 `session_id` / `creature_id`，`package:` 所有者会忽略它们。生物必须属于调用者自己引擎上（多用户模式下每个用户一个引擎）的那个对话，所以跨对话、跨用户访问不到运行时所有者。如果声明它的扩展包的 UI 被停用，运行时所有者同样会被拒绝。失败时返回 `{"detail": {"error": <code>, "message": ...}}`：

| 错误码 | 状态 | 含义 |
|---|---|---|
| `owner_not_loaded` | 404 | 当前范围内没有这个所有者（在别的对话或别的用户名下也算） |
| `owner_disabled` | 404 | 声明它的扩展包 UI 已停用 |
| `owner_has_no_ui` | 404 | 所有者两个方法都没实现 |
| `owner_forbidden` | 403 | 所有者抛出了 `OwnerForbiddenError` |
| `owner_not_multi_user` | 403 | 多用户主机上，扩展包所有者不接受 `context` |
| `bad_request` | 400 | `OwnerArgumentError`，或请求格式错误 |
| `owner_unsupported` | 501 | 生物所在节点运行的 KT 版本不支持插件页面 |
| `owner_failed` | 500 | 所有者抛出的其他异常 |

推送走每个主机一条专用的多路复用 WebSocket `/ws/extensions/owner`：

```
client → {"op": "subscribe", "id": "s1", "owner": ..., "session_id": ..., "creature_id": ...}
client → {"op": "unsubscribe", "id": "s1"}
client → {"op": "ping"}
server → {"type": "subscribed", "id": "s1", "owner": ...}
server → {"type": "event", "id": "s1", "event": "state", "data": {...}}
server → {"type": "error", "id": "s1", "error": "owner_not_loaded", "message": ...}
server → {"type": "pong"}
server → {"type": "overflow", "dropped": 12}
```

单开一条 socket、而不复用对话的聊天 socket，原因是扩展包所有者没有对话，而且这样一条 socket 就能用自己的小协议承载页面上所有所有者。客户端重连后会重新订阅。

每条 socket 最多排队 256 个待发帧。慢客户端跟不上时，**最旧**的排队帧会被丢掉，下一帧是 `overflow`；网页界面收到后会重新读取这条 socket 上每个所有者的状态。如果服务器完全发不出去，这条 socket 连接就此结束，它的订阅被移除。

## 加载、资源与安全

- `GET /api/extensions/ui` 列出所有带 UI 的扩展包及其贡献项、`enabled`、`choice`、`error` 和 `dev_url`。
- 列表一返回就注册贡献项，所以各个入口按钮立刻出现；入口模块、样式和语言文件在某个贡献项第一次渲染时才加载。
- 资源从 `/api/ext/<pkg>/ui/<token>/<path>` 提供。Token 是短期的（6 小时），由各进程**按扩展包**签名，通过 `POST /api/extensions/ui/asset-token` `{"package": "<pkg>"}` 签发，只能对该扩展包的资源路径做 GET/HEAD（拿一个扩展包的 Token 访问另一个扩展包，返回 403 `asset_token_invalid`）。Token 放在路径里，这样相对 import 会带上它。网页界面在 Token 过期前续签；入口加载失败时，会换一个新 Token 重新 import 一次。
- 已安装包的扫描结果和启用选择大约缓存 2 秒：安装、卸载和启用开关立即生效，manifest 的其他修改在这个时间窗口内生效。
- 每个贡献项都渲染在错误边界里：崩溃时显示带“重试”的错误卡片，绝不会拖垮整个网页界面。
- 扩展的 JS 运行在网页界面的源里，权限完整，信任级别和扩展包里的 Python 代码相同。
- **启用／停用**：资源库 → 已安装里会显示“提供界面”和一个开关（`PUT /api/extensions/ui/<pkg>` `{"enabled": true|false|null}`，需要管理员）。不管有没有开用户账号，已安装的扩展包在被关掉之前都是启用状态。
- 切换到另一个主机（或用户）时，卸掉原主机的扩展，加载新主机的。
- 原始的 `ui.api` router 只是**兜底**，给所有者 RPC 表达不了的场景用（文件下载、流式传输）。它挂在 `/api/ext/<pkg>/` 下，沿用主机的认证和状态；主机要求用户账号时，匿名请求在到达扩展包之前就返回 401。用 `kohakuterrarium.api.ext` 里的辅助函数（`current_service`、`package_node`、`current_engine`、`studio`、`current_user`、`require_user`、`require_admin`、`caller_is_admin`、`package_name`），不要导入 `api.auth`。
- 访问生物要经过 `current_service` 或 [`ui.node`](#在生物身边运行的代码uinode)。如果 router 里有路由依赖 `current_engine`，或它所在模块导入了 `LocalTerrariumService`，也能用：当生物跑在独立进程里时，它的全部路由（包括 WebSocket 和流）都在那个进程里执行。但这样一来，它和 `ui.handler`、服务器（`request.app.state`）不共享内存，也看不到已连接机器上的生物和其他账号的生物（主机开了账号时，`call_all` 在那里返回 501）。
- 提供给扩展的那份 Element Plus 在构建时去掉了 `:root`／深色模式的主题变量，所以以网页界面的主题为准。

## 开发流程

```bash
kt extension new my-ext --ui      # settings section + plugin side panel, both with useOwner()
kt install ./my-ext -e
kt serve
```

- 改 `ui/index.js` 后刷新页面即可。Python 的改动要等 `kohaku.yaml` 变化（或重启）才会生效。
- 用打包工具时：在扩展包目录里运行 `npx vite`，再用 `KT_UI_DEV=my-ext=http://localhost:5174/ui/index.js` 启动网页界面。生成的 `vite.config.js` 会把共享模块保留为 external。
- 测试：`npm install && npm test`。`ui/test/kt-sdk/sdk-mock.js` 是 SDK 的测试替身（`createMockHost({ owner: { state, actions } })`、`host.emit(event, data)`、`host.registered`、`host.ownerCalls`）。

## 示例：能感知对话状态的虚拟宠物

[`examples/packages/virtual_pet/`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) 扩展包是一个完整的参考实现，把自定义设置和应用悬浮窗结合在一起：

- **设置节：** 用 `SettingsGroup`、`SettingsRow` 和 `ActionButton` 导入、预览和管理 Codex V1/V2 sprite sheet，不需要有任何对话在运行。
- **陪伴悬浮窗：** 用 `useWorkContext()` 跟踪当前对话的工作状态（忙碌、等待输入、就绪、失败），用 sprite 动画反馈出来。
- **深层链接：** 演示如何在悬浮窗里用代码打开扩展设置。

API 约定和设计细节见[观察对话里的工作状态](#观察对话里的工作状态)和[设置界面与本地化](#设置界面与本地化)。完整的安装步骤、交互手势和 sprite 格式要求见[扩展包的 README](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md)。

## 内置的贡献项

核心模块提供 UI 用的是同一套记录和 `register(kt)` 入口；它们的入口是网页界面自身的一个懒加载 chunk（`src/ext/builtin/`）。内置的**额度**面板（`plugin:budget`）显示 budget 插件的轮次、工具调用次数和运行时长用量。

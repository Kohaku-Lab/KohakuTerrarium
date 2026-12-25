---
title: UI 扩展
summary: 让包、插件、工具或触发器在网页界面里有自己的 UI。
tags:
  - guides
  - extending
  - frontend
---

# UI 扩展

任何模块都能有自己的网页界面：**包**、**插件**、**工具**或**触发器**。界面插入固定的挂载点，每个组件都用同一个 SDK 调用 `useOwner()` 和**自己的所有者**沟通。不论所有者是哪一种，组件的代码都一样。

本指南包括：

1. [挂载点与所有者](#挂载点与所有者)
2. [`ui:` manifest 字段](#ui-manifest-字段)
3. [撰写前端部分](#撰写前端部分)
4. [撰写所有者这一侧](#撰写所有者这一侧)
5. [所有者的 RPC 与推送协议](#所有者的-rpc-与推送协议)
6. [加载、资源与安全](#加载资源与安全)
7. [开发流程](#开发流程)
8. [示例：会看会话状态的虚拟宠物](#示例会看会话状态的虚拟宠物)
9. [内置的贡献](#内置的贡献)

## 挂载点与所有者

| 挂载类型（`kind:`） | 显示在哪里 | 所有者类型 | 范围 |
|---|---|---|---|
| `settings` | 设置里的一个区段 | `package` | 整个主机 |
| `tab` | 工作区标签页（新标签页菜单） | `package` | 整个主机 |
| `rail` | 左侧栏里的一组 | `package` | 整个主机 |
| `panel` | 会话 dock 里的面板：放在它的 **More** 菜单，或有自己的按钮（`dock: true`） | `plugin` | 一只生物 |
| `tool-renderer` | 取代聊天里那个工具的调用／结果块内容 | `tool` | 一只生物 |
| `trigger-renderer` | 取代聊天里那个触发器的事件块内容 | `trigger` | 一只生物 |
| `widget` | 绘制 renderer id 等于这项贡献 `renderer` 的每个聊天小工具 | 任何 | 小工具打开的地方 |
| `command` | 搜索（Ctrl+K）里的一个命令，可附组合键 | `package` | 整个主机 |
| `overlay` | 浮在整个应用上方的窗口，每一页都在，浏览器与桌面应用都一样 | `package` | 整个主机 |
| `status-item` | 会话顶栏的一段 | `package` | 整个主机 |
| `message-renderer` | 取代助手回答里以它的 `renderer` id 命名、已结束的代码围栏 | 任何 | 画出回答的地方 |
| `message-decorator` | 消息上方或下方的额外显示，在文字之外 | `package` | 整个主机 |
| `file-view` | 工作区文件的只读视图，依文件名样式选用，和代码编辑器并存 | `package` | 整个主机 |
| `graph-badge` | 图节点（生物、频道或分组）上的小组件 | `package` | 整个主机 |
| `graph-panel` | 图节点详细信息的一段 | `package` | 整个主机 |
| `tray-item` | 桌面应用系统托盘菜单的一项 | `package` | 整个主机 |
| `notification-channel` | 有事需要用户时收到通知的处理函数 | `package` | 整个主机 |
| `action` | 消息、输入框、标签页、侧栏项目、文件、图节点或连接上的按钮或菜单项 | `package` | 整个主机 |

`panel` 只在**聚焦的生物加载并启用那个插件**时显示，否则什么都不画。工具与触发器的渲染器会画出先前与进行中的块。两个包为同一个工具提供渲染器时，先注册的那个生效，另一个会写在浏览器 console。

`widget` 贡献在 `renderer:` 写出它提供的 renderer id（带点的 id，例如 `board.grid`；`kt.` 与 `mcp.` 前缀保留）。每个声明过的小工具渲染器都会在客户端的 `client_hello` 告诉后端，所以需要它的工具会变成可见。

所有者写成 `<kind>:<name>`：

- `package:<pkg>`（或只写 `package`）：包自己。包不能声称是另一个包。
- `plugin:<plugin name>`、`tool:<tool name>`、`trigger:<trigger id>`：在生物上运行的模块。触发器也可以用类属性 `ui_name` 对应。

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
    - kind: settings            # settings | tab | rail | panel | tool-renderer | trigger-renderer | widget | overlay | command | status-item | action | message-renderer | message-decorator | file-view | graph-badge | graph-panel | tray-item | notification-channel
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

规则（检查时不导入包的代码）：

- `root` 解析符号链接之后必须在包里面；`entry`、`styles` 与 `i18n` 的路径必须在 `root` 里面。发送的文件会对两者都检查。
- 只要有 `inline` 的贡献就必须有 `entry`；只要有 `isolation: frame` 的贡献就必须有 `frame`（而且在 `root` 里面）。
- `plugin:` / `tool:` / `trigger:` 所有者必须是这个包自己的 manifest 在 `plugins:` / `tools:` / `triggers:` 字段声明的模块。（随网页界面附带的内置贡献例外。）
- `sdk` 是以逗号分隔的 `>= <= > < = ^ ~` 比较式列表。
- 无效的块只让那个包标为损坏；错误显示在资源库，那个包的界面不会加载。

`isolation: frame` 把贡献当成网页，在沙盒 iframe 里运行；见[框架隔离](#框架隔离)。

## 撰写前端部分

入口模块是普通的 ESM。`vue`、`element-plus` 与 `@kohakuterrarium/ui-sdk` 的裸导入会通过页面的 import map 指到网页界面自己的 Vue 实例与 SDK，所以不需要打包工具，`template:` 字符串也能用（模板编译器在第一次使用时加载）。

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

下面以 `kt.` 开头的片段，都写在这个函数里面。

### `kt` 对象（传给 `register(kt)`）

| 成员 | 用途 |
|---|---|
| `kt.package`、`kt.sdkVersion` | 身份 |
| `kt.signal` | 释放时取消的 AbortSignal；用于异步的初始化。太晚注册的贡献会被忽略。 |
| `kt.onDispose(callback)` | 注册同步的清理工作，在包卸载、重新加载、切换主机或注册失败时运行。返回取消注册的函数。释放之后才注册的 callback 会立刻运行。 |
| `registerTab / registerPanel / registerRailGroup / registerSettingsSection / registerToolRenderer / registerTriggerRenderer / registerWidgetRenderer (id, component, options?)` | 为声明过的贡献提供组件。没声明的 id 会当场加入；这时属于运行时模块的类型需要 `options.owner`，没声明的小工具需要 `options.renderer`。`registerWidgetRenderer` 还接受 `version` 与 `surfaces`（`chat`、`canvas`、`side-panel`、`modal`）。 |
| `kt.t(key, params)` | 包 i18n 文件里的消息（`{name}` 插值） |
| `kt.assetUrl(path)` | UI 根目录下某个文件的 URL，带当前有效的令牌（令牌在过期前更新） |
| `await kt.freshAssetUrl(path)` | 取得新的资源令牌并返回 URL；用于 iframe 导航，或长时间闲置后加载资源。更新失败或扩展／主机改变时会 reject。导航时不要重用 iframe 旧的、带令牌的 URL。 |
| `kt.api.get/post/put/patch/delete/request` | 原始路由的备用方式，当前主机上的 `/api/ext/<pkg>/<path>`。得到 `{data, status, headers}`；被拒绝时抛出错误，`error.response` 的格式相同。最后一个参数可以带 `params`、`headers`、`timeout`（毫秒）、`signal`、`responseType`（`text`、`blob`、`arraybuffer`）和 `onUploadProgress({loaded, total, progress})`；其他选项不起作用，控制台会提示 |
| `kt.ws(path)` | 连到 `/api/ext/<pkg>/<path>` 的 WebSocket（原始路由的备用方式） |
| `kt.openTab(id)` | 用字符串 id 打开包自己的标签页贡献；设置这类核心标签页请用 SDK 具名导出的 `openTab` |
| `kt.registerCommand(id, handler, options?)`、`kt.storage` | 提供[命令](#命令与快捷键)的处理函数；每个包自己的[存储](#主机服务) |
| `kt.registerStatusItem(id, component, options?)` | 提供[状态栏的一段](#状态项目) |
| `kt.registerMessageRenderer(id, component, options?)` | 提供[消息渲染器](#消息渲染器)的组件；没声明的需要 `options.renderer` |
| `kt.registerTrayItem(id, handler)`、`kt.registerNotificationChannel(id, handler)` | 提供[系统托盘项目](#系统托盘项目)或[通知管道](#通知管道)的处理函数 |
| `kt.registerFileView(id, component, options?)` | 提供[文件视图](#文件视图)；没声明的需要 `options.patterns` |
| `kt.registerGraphBadge(id, component, options?)`、`kt.registerGraphPanel(id, component, options?)` | 提供[图的标记或面板](#图的标记与面板) |
| `kt.registerMessageDecorator(id, component, options?)` | 提供[消息装饰](#消息装饰) |
| `kt.registerAction(id, handler, options?)` | 提供[动作](#动作)的处理函数；没声明的动作需要 `options.targets` |
| `kt.registerOverlay(id, component, options?)`、`kt.showOverlay / hideOverlay / toggleOverlay(id)` | 提供并控制[悬浮窗](#悬浮窗) |

### SDK 导出（`@kohakuterrarium/ui-sdk` v1）

SDK 1.2 有 `kt.signal` 与明确的 `useWorkContext({ target, enabled })` 观察；需要它们的包声明 `ui.sdk: ">=1.2,<2"`。

SDK 1.1 有 `NewSessionDialog` 与 `openChat`；使用它们的包必须声明 `ui.sdk: ">=1.1,<2"`。

`NewSessionDialog` 是主机平常的创建对话框。只在用户操作之后挂上它，最好放在 Vue 的 `Teleport`、目标为 `body`。选用的 props `initialConfig`、`initialName`、`initialPwd` 与 `initialAttachMode`（默认 `chat`，或 `both`、`none`）预先填好表单；它们自己不会启动会话。处理 `close` 来卸下它。`started` 在成功启动后带着 `{id, opened}`。

`await openChat({sessionId, creatureId?}, {signal?})` 打开运行中的会话，并聚焦指定的生物（ID、来源名称或 `root`）。它通过主机验证目标、重用聊天标签页，绝不创建生物或发送消息。目标无法使用时 reject；导航被取消，或查询期间主机／账号改变时返回 `false`。

`SDK_VERSION`、`satisfiesRange`、`defineExtension`、`useExtension`、`useOwner`、`useOverlay`、`useWidget`、`useMessageBlock`、`useMessage`、`useFileView`、`useGraphNode`、`OwnerCallError`、`notifyDesktop`、`openExternal`、`hostInfo`、`useHost`、`useSession`、`useCreature`、`useSessionEvents`、`useWorkContext`、`useLocale`、`useTheme`、`THEME_TOKENS`、`notify`、`ActionButton`、`SettingsGroup`、`SettingsRow`、`confirm`、`openTab`、`FRAME_PROTOCOL`、`FRAME_MESSAGES`、`FRAME_SUPPORTED`、`FrameIsolationUnsupportedError`、`createFrameBridge`（框架协议在网页界面这一侧的部分；框架页面改用 `window.kt`）。

### 观察会话的工作

`useWorkContext()` 返回只读的 Vue computed ref，反映 **网页界面当前会话标签页**的整体活动。

`useSession()` 取得调用它的组件所在的会话；`useWorkContext()` 则跟随聚焦的标签页，那个标签页不是运行中会话的视图时（例如设置、资源库或离线的已保存会话）返回 `null`。它汇整那个会话里被观察的生物已有的聊天与注意事项（不含频道标签页），不会另开一个监控。切换网页界面主机后，在聚焦的会话绑定到所选主机之前返回 `null`；旧绑定的事件不会被当成新主机的工作。

陪伴类的组件可以用 `useWorkContext({ retainLast: true })`，在用户看预览或设置时继续观察上一个聚焦的运行中会话标签页。追踪从扩展主机启动时就开始，早于组件挂上。聚焦另一个运行中的会话会改变绑定；关闭它的标签页或切换主机会清除。这观察的是已有的聊天连接，不会打开后台监控。

明确的 `target` ref／getter 包含 `{sessionId, creatureId?, label?}`。观察者保有一条有范围的聊天连接，不打开也不聚焦标签页；可见的聊天选了另一个 Agent 时，它选定的发话者不变。`enabled` 可以是布尔值、ref 或 getter。停用或释放 effect scope 会放开连接。这能在标签页关闭时读取对话，但绝不启动生物或模型的一轮。目标是否有效由调用端负责，图改变后必须更新会话 ID。无法解析时返回 null。

在支持的桌面外壳上，保留的观察也接受从聚焦的聊天弹出窗口明确选择。后台事件与设置／悬浮窗的聚焦不会改变所选对话。从悬浮窗调用的 `openTab` 与 `openChat` 会导航主窗口。

`includeSpeech: true` 另外提供 `speech`：所选生物进行中回答的短暂快照 `{ stream, sequence, text, active, at }`。`text` 只是最新一块的最后 256 个 UTF-16 code unit；`at` 是本机收到的时间（毫秒）。`stream` 改变表示新的基准，`sequence` 用来去除重复的快照。非 active 的快照会清空文字。使用快照的代码必须让旧的块过期，并在断线、选择改变或 `active: false` 时停止。这个选项不会给出完整对话、重放历史、推理、工具或其他生物的输出，也不会生成 LLM 调用。

| 字段 | 意义 |
|---|---|
| `hostId` | 会话绑定的主机 ID（与所选网页界面主机相同），同源主机为 `null`。 |
| `sessionId` | 当前标签页的目标会话或图 ID。 |
| `label` | 标签页显示的名称，没有时用目标 ID。 |
| `creatureId` | 那个会话里所选的生物；频道标签页为空。 |
| `connected` | 绑定的聊天 WebSocket 是否打开。断线的快照不是新的结果。 |
| `status` | 当前的工作状态：`'idle'`、`'running'`、`'waiting'`、`'ready'` 或 `'failed'`。 |
| `busy` | 是否有被观察的生物正在处理或等待后台工作，与待回答的输入无关。 |
| `started` | 观察到从闲置变成忙碌的次数，存在内存里。 |
| `completed` | 工作结束且没有待回答输入的次数，存在内存里。关闭问题、重放历史与还原的快照不会使它增加。 |

#### 状态的优先顺序

1. **`waiting`**：有输入提示在等用户回答。只要需要输入就优先，可以与 `busy: true` 或 `busy: false` 并存。
2. **`running`**：被观察的生物正在工作，或后台工作进行中（`busy: true`）。
3. **`ready` / `failed`**：最近结束的工作的结果。`ready` 表示观察到的工作已结束，不是注意事项的完成计数，也不保证最后的回答已经说完（例如后台工作可能在自动唤醒的报告轮次开始之前就完成）。
4. **`idle`**：没有进行中的工作，也没有待回答的输入。

工作结束后，结果（`ready`/`failed`）留在快照里；要显示多久由组件决定。

#### `started` 计数

`started` 只在实时的 `processing_start` 事件让会话从闲置变成忙碌时增加。重放历史、重新连接的快照与输入框的预先状态都不会使它增加。

用 `completed` 的增加来触发新的结果提示；只是从 `waiting` 回到保留的 `ready` 不是新的结果。两个计数有相同的重设与绑定规则。

组件挂上、切换主机或会话、释放 scope，或计数变小时，应重新取得基准。不要把计数当成任务 ID 存起来，也不要用它重放过去的提示。只涵盖主机观察到的会话。

自动测试时，`createMockHost({ work: snapshot })` 接受初始的工作快照，更新 `host.state.work` 会直接驱动组件。

### 设置界面与本地化

包的设置区段自动沿用主机设置的布局（外层标题、说明、宽度与内距）。自己的贡献直接画在这个容器里，不要重复页面标题。

从 `@kohakuterrarium/ui-sdk` 导入共享的 Vue 控件：

- `SettingsGroup`：把相关的设置行放进有标题的卡片，和内置设置一致。Props：`title`、`description`。Slots：默认（内容行）、`action`（卡片层的按钮）。
- `SettingsRow`：一行设置。Props：`title`（必填）、`hint`（选用字符串）、`status`（选用的状态文字）、`tone`（`'muted' | 'ok' | 'warn' | 'error'`，决定状态文字的颜色）、`inline`（布尔值；在窄屏幕保持横向布局）。Slots：默认（交互控件）、`detail`（提示下方文字栏里的补充）。注意 `status` 是自己写的文字，不是枚举值。
- `ActionButton`：标准按钮。Props：`variant`（`'primary' | 'secondary' | 'ghost' | 'danger'`）、`size`（`'sm' | 'md'`）、`disabled`、`type`、`icon`。Slots：默认（标签）。事件：`click`。

测试用的 mock 导出这些控件的语义替身。自定义样式请用公开的 `THEME_TOKENS`，不要用主机内部的 CSS 类；并在浅色、深色、键盘操作与窄屏幕下检查布局。

`useLocale()` 提供当前语言。翻译字典由包自己提供。自己写的界面文字（标签、提示、确认与错误说明）都应本地化；用户导入的名称与后端原始诊断消息保持原样。语言改变时应实时更新文字，不中断进行中的动画，也不重设暂时消息的计时。

应用的设置和会话的设置是两回事。要打开或聚焦某个扩展的设置区段，用 SDK 的**具名导出**：

```js
import { openTab } from "@kohakuterrarium/ui-sdk"

const openPetSettings = () => openTab({
  kind: "settings",
  id: "settings",
  section: "ext:virtual-pet/pets",
})
```

区段 key 的格式是 `ext:<installed-package-name>/<section-id>`。在贡献组件里组合它时，用 `useExtension().package` 取得安装后的名称，这样包在安装时改名，链接仍然有效。设置标签页已经打开时，重复调用会聚焦那个区段。

`kt.openTab("tab-id")` 只用来打开包自己声明的标签页贡献，接受字符串 ID，不接受选项对象。

### 悬浮窗

`overlay` 画在整个应用上方的一层，用户换页或换标签页时仍然留着。在 manifest 声明：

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

在组件里，`useOverlay()` 返回 `visible` 与 `bounds`（ref）、`show()`、`hide()`、`toggle()`、`move(left, top)`、`resize(width, height)`、`startDrag(event)`、`mode`（`app` 或 `window`）与 `setHitRegions(regions)`。区域最多 16 个 `[x, y, width, height]` 矩形，以悬浮窗自己的 CSS 像素为准；`[]` 让所有输入穿过，`null` 恢复主机平常的行为。DOM 外框大于可见内容的透明 canvas／iframe 用它们。应用内移动时会以内容为界，允许透明边缘超出可视范围。原生窗口用同样的区域决定鼠标穿透。

`await getViewport(x, y)` 以悬浮窗自己的 CSS 像素返回可见的 `[left, top, width, height]`。用它让菜单留在主机的可视范围内；原生窗口则是 `(x, y)` 所在屏幕的工作区。透明的悬浮窗可以超出那个范围。较旧的桌面外壳返回 `null`，这时改用悬浮窗自己的尺寸。

`registerOverlay` 选项里可以有一个 `controller` 组件，包加载期间在主窗口挂上一次，悬浮窗隐藏或在自己的窗口里时也一样。它取得 `useExtension()`，但没有 `useOverlay()` 的 context。用它做轻量的工作／命令转送与清理，不要用来做第二个渲染器。

- 默认由主机画标题栏与隐藏按钮，`resizable` 时加上缩放手柄。`clickThrough: true` 时主机不画任何外框，悬浮窗也不拦截鼠标；只有带 `kt-overlay-hit` 类的元素会拦截。在这种元素的 `pointerdown` 处理函数里调用 `startDrag(event)`，用户就能移动它。
- 悬浮窗在第一次显示时加载。位置、大小与是否显示依主机记在浏览器里；设置 → 悬浮窗列出每一个，附开关与“重设位置”。
- 同一个包恰好声明一项设置贡献时，设置 → 悬浮窗还会有可展开的设置区段。它在展开时才加载，悬浮窗还没显示过也可以。包有多个设置区段时，在注册时用 `kt.registerOverlay("pet", Pet, { settingsSection: "preferences" })` 选一个自己的 ID。入口加载后这个链接才可用；别的包的 ID 会被拒绝。
- `startupGroup: pet` 加入主机的单一宠物选择。**设置 → 悬浮窗 → 宠物**决定所选类型，另有显示开关。显示另一只宠物会取代当前的；隐藏时改类型仍保持隐藏。关闭宠物的选择在重新加载与重启之后仍有效。各包自己的设置决定外观与行为，可以用 `openTab({ kind: "settings", id: "settings", section: "overlays" })` 连到主机的设置。取代时会等前一个原生窗口关闭，包括把同一只宠物换响应用内；关闭失败时显示“重试”，不会同时出现两只宠物。
- 较早的偏好先选明确显示的宠物，再选没有明确隐藏、默认就显示的宠物；所以只隐藏 Live2D 时，仍显示中的 sprite 宠物会保留。没有任何宠物显示时，明确的隐藏保持隐藏；只有全新的偏好才使用 `startupFallback: true`。多只显示中的宠物会以固定的规则变成一只。选择与是否显示依主机／用户分开，存在延迟写入的 UI 偏好里。后端的偏好在转换与默认值之前还原，只启用了经主机验证的虚拟宠物时也一样：它有效的 `pet` 分组来自主机共享的贡献规则。停用的包不会画出来；所选包不见时，不会默默改选另一只。inline 入口可以用 `kt.consumeStartupFallback(id)` 使用一次性的后备来初始化外观。其他启动分组每次运行各使用一次后备。
- 悬浮窗在网页界面的来源里 inline 运行，信任程度与其他贡献相同。

#### 桌面窗口

`surface: window` 的悬浮窗，在由已安装的应用（Tauri 外壳）承载网页界面时，画在自己的无边框透明桌面窗口里。其他地方（浏览器、`kt app`）则和 `surface: app` 一样画在应用层，所以同一个组件在每种主机上都能用。

- 第三方包需要同意：用户必须在**设置 → 悬浮窗 → 在桌面显示**打开那一个。在那之前它留在应用层。经主机审查的内置虚拟宠物可以默认在桌面显示；主机会检查它完整的 manifest 与 UI 摘要。下面两个选项都不会给予这项许可。
- `windowReady: true` 保留应用内的渲染器，直到它调用 `ready()`；接着创建隐藏的原生渲染器，等它也调用 `ready()` 才显示。应用内容无法使用时调用 `ready(false)`。失败与超时会保留应用内的显示，并提供明确的重试。
- `contentPlacement: true` 让依内容决定大小的窗口，只要还有一部分碰得到，就保持原生位置与大小；它不会定期缩小，也不会把透明边缘拉回屏幕内。用 `getViewport()` 让菜单保持可见。没有这个选项时，外壳会把整个窗口放进某个屏幕的工作区。缺少所需能力的外壳使用应用层。
- `alwaysOnTop` 让它在其他应用之上；`anchor`、`width` 与 `height` 决定它在主屏幕上的初始位置，用户移到哪里由外壳记住。
- `clickThrough: true` 时，窗口只在带 `kt-overlay-hit` 类的元素上拦截鼠标，其余部分让点击穿到底下的东西。在这种元素的 `pointerdown` 处理函数里调用 `startDrag(event)` 来移动窗口。没有可靠全局指标座标的外壳（包括 Wayland）会把这种悬浮窗留在应用层。
- 没有 `clickThrough` 时，主机画一个可以拖动窗口并隐藏悬浮窗的标题栏。
- 在桌面窗口里，`move(left, top)` 与 `resize(width, height)` 使用逻辑像素，`hide()` 关闭窗口。缩放时保持原生的底部中央锚点；位置使用外壳的几何，不用 WebView 的 `screenX/Y`。重设位置会把依内容决定大小的悬浮窗移到中央，其他的回到声明的大小与锚点；待处理的重设在下次以原生方式打开时应用。
- 窗口加载与主窗口相同的网页界面来源与会话 cookie。外壳只让悬浮窗移动、缩放与关闭自己；它不能打开其他窗口，也不能用应用的其他原生命令。

### 命令与快捷键

`command` 贡献在搜索（Ctrl+K）里加一个命令，并可附一个应用内的组合键：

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

包加载之前就找得到这个命令；运行命令（或按下快捷键）会加载包，再调用处理函数。处理函数失败时显示错误 toast。在 macOS 上 `Ctrl` 也对应 `Cmd`。应用（`Ctrl+K`、`Ctrl+Shift+0`、`Ctrl+1`…`Ctrl+6`）或较早的命令已使用的快捷键会被忽略，并在 console 警告。这些快捷键在应用窗口有焦点时有效；全系统的快捷键是桌面外壳的功能。

### Dock 面板

每个 `panel` 都在会话 dock 的 **More** 菜单里（在手机菜单里是一项）；`dock: true` 改给它一个 dock 按钮。它以浮动小工具打开，标题是面板的 `label`，也能像内置小工具一样钉到侧边视图。只有当前对话的生物加载了它的插件时才显示内容，否则会说明。

```yaml
- kind: panel
  id: queue
  label: Queue
  icon: i-carbon-task
  owner: plugin:job_queue
  dock: true
```

### 状态项目

`status-item` 是会话列里的一小段。主机决定位置、顺序与最大宽度；组件画出内容并处理自己的点击（弹出内容用 `el-popover`）。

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

状态项目显示它的所有者（包后端）保存的状态；它不读取也不修改会话的内容。

### 动作

`action` 在它写明的地方加上按钮或菜单项。主机以只读的描述告诉处理函数操作的对象。动作绝不修改存下的内容：工作由所有者（包后端）完成。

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

| 目标 | 显示成 | 传给处理函数的 context |
|---|---|---|
| `message` | 角色相符的消息，鼠标移上时的按钮 | `id`、`role`、`text`、`turn`、`tab` |
| `composer` | 输入框工具栏的按钮 | `tab`、`draft`、`setDraft(text)`、`insertText(text)` |
| `tab` | 标签页右键菜单的一项 | `id`、`kind`、`label` |
| `rail-item` | 侧栏项目右键菜单的一项 | `id`、`name` |
| `file` | 工作区文件树右键菜单的一项 | `path`、`name`、`isDirectory`、`node`（文件所在的机器，`_host` 是这台服务器） |
| `graph-node` / `graph-edge` | 图右键菜单的一项 | `kind`、`id`、`name`、`sessionId` |

输入框的 context 只填入用户正在写的草稿；用户发送之前什么都不会发送。必须到达 Agent 或存下的会话的内容，改走后端的插件 hook。

### 消息渲染器

`message-renderer` 把助手回答里的代码围栏画成组件。它是一种回答格式的显示部分：后端插件教模型这种格式，模型把它当普通文字写出，渲染器把它画出来。存下的回答保留原本的围栏，所以 CLI 与会话保存显示原文。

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

主机应用的规则：

- **只有已结束的围栏。** 还在流式传输的围栏保持原文，直到结尾行到达，所以组件不会看到一半的内容。
- **后备。** 渲染器没有注册时，围栏显示成普通的代码块。组件无法解析 `source` 时，应画出原文。
- **不可信任的内容。** `source` 是模型写的文字。把它当数据解析，绝不要当 HTML 插入。需要后端的事都通过 `useOwner()`。
- **回复。** `say(text)` 把 `text` 当成一般用户消息发送，所以 Agent 与存下的会话都看得到。以 `/` 开头的文字会被拒绝。
- **配对。** renderer id 在 `client_hello` 里通知。插件把它列在 `prompt_renderers`，并且只在 id 连着时从 `presentation_contribution` 返回提示词，所以只有画得出来时模型才知道这种格式。`examples/ui-extensions/poll-block` 是完整的包。

### 消息装饰

`message-decorator` 在消息上方（`header`）或下方（`footer`）加上显示：一行费用、一个标记、一个翻译开关。它在消息旁边，不在文字里，也不能改变消息或存下的内容。必须保留的状态由所有者（包后端）或插件 hook 保存。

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

主机在一条消息上最多显示同一包的三个装饰。

### 文件视图

`file-view` 用你的组件显示工作区文件，取代代码编辑器。它是当前缓冲区的只读呈现：编辑、保存与文件本身都留在代码编辑器。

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

编辑器工具栏为每个符合的视图显示一个按钮；再按一次正在显示的视图就回到代码编辑器。内容跟随缓冲区，所以 Agent 的修改或用户的输入会更新视图。

### 图的标记与面板

`graph-badge` 是图节点上的小组件；`graph-panel` 是打开的生物或频道的**详情**里的一段，群组则在它的卡片里。两者都通过 `useGraphNode()` 读取节点，并写明适用的节点类型。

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

画布缩得很小时不画标记。图的动作（`graph-node`、`graph-edge`）收到同样的 `{ kind, id, name, sessionId }`。

### 系统托盘项目

`tray-item` 在桌面应用的系统托盘菜单、Show 与 Quit 之间加一项。选择它会运行处理函数。它只在桌面应用里有效，其他地方会忽略。外壳最多显示 12 项，标签最长 60 个字符；页面必须开着（窗口可以藏在系统托盘里），因为处理函数在页面里运行。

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

### 通知管道

网页界面发出需要注意的事件时，会调用 `notification-channel` 的处理函数：生物在等用户，或一轮已完成。用它把事件转到聊天应用或 webhook。它遵守用户“等待时通知／完成时通知”的设置，并在打开的网页界面里运行，所以只有页面开着时才看得到事件。不能依赖浏览器的传送应放在后端插件（`on_event`）。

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

失败的处理函数只记录一次，绝不影响其他管道。

### 框架隔离

`isolation: frame` 的贡献是一个网页（`ui:` 块的 `frame:`），在 `sandbox="allow-scripts"` 的 iframe 里运行。页面的来源是不透明的：它不能读取网页界面的 DOM、cookie、本机保存或令牌，不能导航或打开窗口，也不能自己发出网络请求。它只通过 `window.kt` 与网页界面沟通，主机在页面自己的脚本之前注入它。不完全信任的代码用这种方式，例如市场上的包。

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
| `ready`、`context`、`onContext(fn)` | 包、语言、`dark`、主题 `tokens` 与 `subject`：这项贡献所属的消息块、消息、文件或图节点 |
| `api.get/post/put/patch/delete(path, data?)`、`api.request({method, path, data})` | 只能用包自己的 API；其他路径都会被拒绝 |
| `owner.call(action, args)`、`owner.state`、`owner.onState(fn)`、`owner.on(event, fn)` | 所有者的 RPC 与推送 |
| `notify(message, kind?)`、`openTab(id)`、`say(text)`、`resize(height)` | toast、打开包自己的标签页、发送用户消息（消息渲染器）、设置行内框架的高度 |

主机强制的事：

- **内容安全政策。** 脚本、样式、图片与字体只能从包的资源目录加载（相对 URL 以它为准）；`connect-src`、`frame-src` 与 `object-src` 是 `'none'`，`eval` 被挡下。页面自己的 `<base>` 与 CSP 标签会去掉。
- **只有传统脚本。** ES module 脚本需要跨来源访问，而不透明的来源没有；请把页面打包成传统脚本或行内脚本。
- **一种消息协议**（`kt-ui-frame/1`），格式都会检查：大小、路径与消息长度有上限，只读取来自这个 iframe 窗口的消息，同时最多 32 个进行中的请求。
- **桌面窗口**也是框架，所以用框架的悬浮窗绝不和页面共享来源；打开自己的原生窗口仍需用户同意。

框架贡献不通过 `entry` 加载；一个包可以同时有 inline 贡献（来自 `entry`）与框架贡献（来自 `frame`）。

### 主机服务

有桌面外壳时使用它，否则使用合理的浏览器替代：

| 调用 | 行为 |
|---|---|
| `notifyDesktop(title, body?)` | 桌面应用里是系统通知，其他地方是应用内 toast。解析为 `"native"` 或 `"toast"`。 |
| `openExternal(url)` | 在应用之外打开 `http(s):` 与 `mailto:` 链接。其他 scheme 解析为 `false`。 |
| `hostInfo()` | `{ kind: "tauri" \| "pywebview" \| "browser" }` |
| `kt.storage.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 这个浏览器／配置文件里的 JSON 值，每个包分开；存储被挡下时留在内存。 |
| `await kt.preferences.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 只给 inline 扩展：不常改动的 JSON 设置，每个包分开，使用 KT 的混合 UI 偏好。读取先用本机的值，再等后端的后备值；写入在本机立刻生效，并延迟写到当前主机的 UI 偏好。 |

`useOwner()` 返回：

| 成员 | 意义 |
|---|---|
| `state` | ref：所有者的 `ui_state()`，每次 `"state"` 推送时取代 |
| `status` | ref：`idle` / `loading` / `ready` / `absent`（所有者没有加载）/ `error` |
| `error` | ref：最近的错误消息 |
| `call(action, args)` | 运行 `ui_call`；失败时以 `OwnerCallError` reject（`code`、`status`） |
| `on(event, fn)` | 其他推送；`"*"` 收到 `(event, data)`；随组件删除 |
| `refresh()` | 重新读取 `ui_state()` |

对运行时的所有者，范围是组件所在的会话与其中聚焦的生物；用户改变聚焦时会跟着改变。

渲染器以 prop 收到自己的块：工具渲染器得到 `call`（工具调用记录：`name`、`args`、`status`、`result`……），触发器渲染器得到 `event`（`triggerName`、`triggerUiName`、`content`、`triggerContent`、`channel`、`sender`）。触发器渲染器以触发器 id 或触发器类的 `ui_name` 对应，所以运行中加入、id 由系统生成的触发器也找得到渲染器。

小工具渲染器得到 `widget`（`id`、`renderer`、`version`、`title`、`spec`、`state`、`surface`、`interactive`、`awaiting`、`closed`、`fallback`）与 `host`（`send(name, data)` 发送小工具消息，`setState(patch)` 延迟保存状态）。内层组件用 `useWidget()` 取得同一对对象。

颜色与大小来自 CSS 变量（`THEME_TOKENS`，例如 `--color-surface`、`--color-text`、`--kt-fs-body`）；它们跟随深色模式。

## 撰写所有者这一侧

每种所有者都实现同一个可选的接口：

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

- **包**：`ui.handler` 指定一个类；每个主机进程在第一次使用时创建一个实例。只有**这个包自己的** manifest 改变时才重建（安装别的包不会影响它）；被取代的实例若有 `aclose()` / `close()` 会被调用。
- **插件、工具、触发器**：在类上实现这些方法。由指定生物上运行中的实例处理调用。`BasePlugin`、`BaseTool` 与 `BaseTrigger` 已经有 `ui_emit`。触发器可以设置类属性 `ui_name`，不论运行时 id 是什么，都能用 `trigger:<ui_name>` 指定。
- 方法接受 `context` 时，`ui_state` 与 `ui_call` 会收到它。它是 `UICallContext`（由 `kohakuterrarium.api.ext` 导出）：`user_id`、`role`、`owner`、`creature_id`、`multi_user`（主机是否以多用户模式运行）与 `is_admin`（多用户模式下是管理员角色，否则看管理令牌，和 `require_admin` 的规则相同）。它的 `data_dir` 是调用者放所有者文件的目录，没有时会创建；插件用 `PluginContext.data_dir()` 得到同一个。WS 订阅时会先运行一次 `ui_state(context)`，让所有者可以拒绝。
- **错误**：动作或参数不对时抛出 `OwnerArgumentError`（400 `bad_request`）；调用者不能做这件事时抛出 `OwnerForbiddenError`（403 `owner_forbidden`，在 socket 上是 `error` frame；不记为失败）。其他异常是 500 `owner_failed`，连同 traceback 记录。
- 没有界面订阅时，`ui_emit(event, data, user_id=None)` 不做任何事；可以从任何线程调用。

### 多用户主机（包所有者）

包所有者由主机的所有用户共享，所以在多用户主机上：

- `ui_state` 与 `ui_call` **必须接受 `context`**；否则每个请求、调用与订阅都以 403 `owner_not_multi_user` 拒绝。
- 推送只交给 `ui_emit(..., user_id=)` 指定的用户。没有指定对象的推送只在单一用户的主机上到达订阅者。

运行时的所有者（插件／工具／触发器）活在某一个用户的引擎里，所以它们的推送会到达那只生物的每个订阅者。

### 在生物身边运行的代码（`ui.node`）

生物运行在服务器里，或在[自己的进程](../reference/configuration.md#节点进程-nodejson)里。`ui.handler` 一定在服务器里运行，`ui.api` 只要不使用 `current_engine` 也是，所以要查看运行中的生物，或查看插件、工具留在内存里的东西，请把代码放进 `ui.node` 指定的模块。两种情况下写法相同：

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

如果 `kohaku.yaml` 的 `framework` 没有包含正在运行的 KohakuTerrarium 版本，包的页面上方会有一行说明，并带你去更新。页面照常可用。

- 函数的第一个参数是引擎，其余是关键字参数。参数与返回值都是 JSON 数据。只能调用这个模块自己定义的公开函数；没有的名字是 `NotFoundError`。
- 30 秒没有回答就会抛出错误。`kohakuterrarium.errors` 的错误会原样到达（在路由里 `NotFoundError` 是 404、`InvalidRequestError` 是 400、`ConflictError` 是 409）。
- `node.call(...)` 问的是调用者的生物。在有用户账号的主机上，`node.call_all(...)` 问每个账号的生物并返回列表，有一个没有回答就抛出错误。请放在 `require_admin` 之后。
- 删除生物可能在用的文件之前先问，得到回答而且回答说没有生物在用时才删除。
- `examples/packages/live2d_pet` 是完整的包。

### 整个主机的资源

有些包资源属于整个主机，不属于某个用户（绑在主机上的聊天机器人、硬件设备）。生物里的代码这样询问能不能使用：

```python
from kohakuterrarium.terrarium import host_resources_allowed

def use_the_device(context):  # ToolContext / PluginContext / bound trigger / Agent
    if not host_resources_allowed(context):
        raise PermissionError("Only an administrator may use the device.")
```

答案来自引擎的 `host_resources` 标志（`Terrarium(host_resources=...)`，默认 `True`）。独立的 Agent，或不在任何引擎里的来源，视为允许。在多用户主机上，API 层为每个用户的引擎设置它：管理员是 `True`，其他人与匿名者是 `False`；每次请求都会更新，所以改变角色会应用到运行中的引擎。单一用户的主机、`kt run` 与 CLI 保持 `True`。

内置的 `budget` 插件是可以运行的例子（`ui_state()`，加上每轮与每次工具调用之后的 `"state"` 推送）。

## 所有者的 RPC 与推送协议

HTTP（经过一般的认证层；必须登录的多用户模式下，匿名调用得到 401）：

```
POST /api/extensions/owner/state
  {"owner": "plugin:budget", "session_id": "<graph id>", "creature_id": "<id or name>"}
  → {"owner": "plugin:budget", "state": {...}}

POST /api/extensions/owner/call
  {"owner": ..., "session_id": ..., "creature_id": ..., "action": "reset", "args": {}}
  → {"owner": ..., "result": ...}
```

运行时所有者必须有 `session_id` / `creature_id`，`package:` 所有者会忽略它们。生物必须属于调用者自己引擎上的那个会话（多用户模式下每个用户各一个），所以无法跨会话或用户接触到运行时所有者。声明它的包界面停用时，运行时所有者也会被拒绝。失败返回 `{"detail": {"error": <code>, "message": ...}}`：

| 代码 | 状态 | 意义 |
|---|---|---|
| `owner_not_loaded` | 404 | 这个范围里没有这个所有者（也包括：另一个会话或用户） |
| `owner_disabled` | 404 | 声明它的包，界面已停用 |
| `owner_has_no_ui` | 404 | 所有者两个方法都没有实现 |
| `owner_forbidden` | 403 | 所有者抛出 `OwnerForbiddenError` |
| `owner_not_multi_user` | 403 | 多用户主机上，包所有者没有 `context` |
| `bad_request` | 400 | `OwnerArgumentError`，或格式不对的请求 |
| `owner_unsupported` | 501 | 生物所在的节点运行的 KT 版本没有插件页面 |
| `owner_failed` | 500 | 所有者的其他异常 |

推送使用每个主机一条专用、多路复用的 WebSocket `/ws/extensions/owner`：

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

使用专用的 socket 而不用会话的聊天 socket，是因为包所有者没有会话，而且一条 socket 就能以自己的小协议承载页面上所有的所有者。客户端重新连接后会重新订阅。

每条 socket 最多排 256 个待送的 frame。慢的客户端落后时，丢掉**最旧**的 frame，下一个 frame 是 `overflow`；网页界面接着重新读取那条 socket 上每个所有者的状态。服务器完全无法发送时，socket 结束，它的订阅会移除。

## 加载、资源与安全

- `GET /api/extensions/ui` 列出每个有界面的包与它的贡献、`enabled`、`choice`、`error` 与 `dev_url`。
- 列表一到达就注册贡献，所以入口立刻出现；贡献第一次画出时才加载入口模块、样式与语言文件。
- 资源由 `/api/ext/<pkg>/ui/<token>/<path>` 发送。令牌是短期的（6 小时），每个进程**为一个包**签发，由 `POST /api/extensions/ui/asset-token` `{"package": "<pkg>"}` 取得，只能对那个包的资源路径做 GET/HEAD（一个包的令牌用在另一个包会以 403 `asset_token_invalid` 拒绝）。它放在路径里，所以相对导入会保留它。网页界面在令牌过期前更新它；加载失败时以新的令牌重新导入入口一次。
- 已安装包的扫描与启用的选择缓存约 2 秒；安装、卸载与启用开关立刻生效，manifest 的其他修改在这段时间内生效。
- 每项贡献都画在错误边界里：崩溃时显示带“重试”的错误卡片，绝不弄坏网页界面。
- 扩展的 JS 在网页界面的来源里运行，有完整的访问权，信任程度和包的 Python 代码相同。
- **启用／停用**：资源库 → 已安装 会显示包有界面，并附开关（`PUT /api/extensions/ui/<pkg>` `{"enabled": true|false|null}`，需要管理权限）。已安装的包在关掉之前都是启用的，有没有用户账号都一样。
- 切换到另一个主机（或用户）会放下那个主机的扩展，加载新主机的。
- 原始的 `ui.api` router 是所有者 RPC 表达不了时的**备用**（文件下载、流式传输）。它在 `/api/ext/<pkg>/` 下提供，使用主机的认证与状态；主机要求用户账号时，匿名请求在到达包之前就得到 401。请用 `kohakuterrarium.api.ext` 的辅助函数（`current_service`、`package_node`、`current_engine`、`studio`、`current_user`、`require_user`、`require_admin`、`caller_is_admin`、`package_name`），不要导入 `api.auth`。
- 请通过 `current_service` 或 [`ui.node`](#在生物身边运行的代码uinode) 接触生物。router 里有路由使用 `current_engine`，或它的模块导入 `LocalTerrariumService`，也可以：生物有自己的进程时，整个 router 都在那个进程里运行，WebSocket 与流式传输也一样。这时它与 `ui.handler` 和服务器（`request.app.state`）不共享内存，也看不到已连接机器上的生物和其他账号的生物（主机有账号时，`call_all` 在那里回答 501）。
- 给扩展的 Element Plus 在构建时去掉了 `:root`／深色模式的主题变量，所以以网页界面的主题为准。

## 开发流程

```bash
kt extension new my-ext --ui      # settings section + plugin side panel, both with useOwner()
kt install ./my-ext -e
kt serve
```

- 修改 `ui/index.js` 后重新加载页面。Python 的修改在 `kohaku.yaml` 改变（或重启）时生效。
- 用打包工具时：在包里运行 `npx vite`，并以 `KT_UI_DEV=my-ext=http://localhost:5174/ui/index.js` 运行网页界面。生成的 `vite.config.js` 把共享模块留在外部。
- 测试：`npm install && npm test`。`ui/test/kt-sdk/sdk-mock.js` 是 SDK 的测试替身（`createMockHost({ owner: { state, actions } })`、`host.emit(event, data)`、`host.registered`、`host.ownerCalls`）。

## 示例：会看会话状态的虚拟宠物

[`examples/packages/virtual_pet/`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) 包是完整的参考实现，结合自己的设置与悬浮窗：

- **设置区段**：用 `SettingsGroup`、`SettingsRow` 与 `ActionButton` 导入、预览并管理 Codex V1/V2 sprite sheet，不需要有会话在运行。
- **陪伴用的悬浮窗**：用 `useWorkContext()` 以 sprite 动画反映当前会话的状态（忙碌、等待输入、完成、失败）。
- **深层链接**：示范从悬浮窗里以程序打开扩展的设置。

API 与设计细节见[观察会话的工作](#观察会话的工作)与[设置界面与本地化](#设置界面与本地化)。完整的安装、操作手势与 sprite 格式见[包的 README](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md)。

## 内置的贡献

核心模块用同样的记录与 `register(kt)` 入口提供界面；它们的入口是网页界面自己延迟加载的一块（`src/ext/builtin/`）。内置的 **Budget** 面板（`plugin:budget`）显示 budget 插件的轮次／工具调用／时间用量。

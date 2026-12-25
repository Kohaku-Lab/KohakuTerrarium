/**
 * Which component renders each v2 widget, side view and session tab.
 * Components load on first use, so a session pays only for what it opens.
 */

import { lazyView } from "@/platform/pageVersion/lazyView"

const lazy = (loader) => lazyView(loader, { prefetch: false })

/** Floating widgets the dock opens; each also renders full height when pinned to the side view. */
export const WIDGETS = {
  agents: lazy(() => import("@/features/session/dock/widgets/AgentsWidget.vue")),
  channels: lazy(() => import("@/features/session/dock/widgets/ChannelsWidget.vue")),
  drives: lazy(() => import("@/features/session/dock/widgets/DrivesWidget.vue")),
  jobs: lazy(() => import("@/features/session/dock/widgets/JobsWidget.vue")),
  canvas: lazy(() => import("@/features/session/dock/widgets/CanvasMiniWidget.vue")),
  scratchpad: lazy(() => import("@/features/session/dock/widgets/MemoryWidget.vue")),
  plugins: lazy(() => import("@/features/session/dock/widgets/PluginsWidget.vue")),
  search: lazy(() => import("@/features/session/dock/widgets/SearchWidget.vue")),
  usage: lazy(() => import("@/features/session/dock/widgets/UsageWidget.vue")),
}

/** Side view contents beside the chat column. `widget` hosts a pinned widget. */
export const SIDES = {
  canvas: lazy(() => import("@/features/session/side/CanvasSide.vue")),
  file: lazy(() => import("@/features/session/side/FileSide.vue")),
  subagent: lazy(() => import("@/features/session/side/SubagentSide.vue")),
  peek: lazy(() => import("@/features/session/side/ConversationPeekSide.vue")),
  drive: lazy(() => import("@/features/session/side/DriveDetailSide.vue")),
  terminal: lazy(() => import("@/features/session/side/TerminalSide.vue")),
  screen: lazy(() => import("@/features/session/side/ScreenSide.vue")),
  graph: lazy(() => import("@/features/session/side/GraphSide.vue")),
  widgets: lazy(() => import("@/features/session/side/WidgetsSide.vue")),
  question: lazy(() => import("@/features/session/side/QuestionSide.vue")),
}

/** Whole-page session tabs other than Chat. */
export const TABS = {
  graph: lazy(() => import("@/features/session/graph/GraphTab.vue")),
  status: lazy(() => import("@/features/session/status/StatusTab.vue")),
  workspace: lazy(() => import("@/features/session/workspace/WorkspaceTab.vue")),
  debug: lazy(() => import("@/features/session/debug/DebugTab.vue")),
  settings: lazy(() => import("@/features/session/settings/SettingsTab.vue")),
}

export const WIDGET_IDS = Object.keys(WIDGETS)
export const SIDE_KINDS = Object.keys(SIDES)
export const TAB_IDS = Object.keys(TABS)

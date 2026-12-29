/**
 * The session page as a view a creature may change: its tab, what stands beside the chat,
 * the small window over it, and the whole record of the session beside the page. Nothing of
 * it is remembered for the next time, and nothing here starts or changes anything else.
 */

import { nextTick, onBeforeUnmount } from "vue"

import { findView, registerView, until } from "@/features/chat/widgets/view/views"
import { ERRORS_ONLY } from "@/features/history/viewer/trace/traceView"
import { DEBUG_VIEWS, SESSION_TOOLS, sessionTabs } from "@/features/session/model/sessionModel"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { useAccessStore } from "@/platform/hosts/access"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { scopeOfStoreId } from "@/platform/scope/useScope"
import { screensOf } from "@/state/sessions/members/creatures"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useTabsStore } from "@/state/tabs/tabs"

const NONE = "none"
const CLOSED = "closed"
const RECORD_TABS = ["overview", "trace", "cost"]
// The room for the page and the record side by side, in px.
const TWO_PAGES = 800
// What a creature calls a tool, where the page has an older name for it.
const CALLED = { scratchpad: "memory" }
const calledBy = (id) => CALLED[id] || id
// The mounted page of each session: opening or closing the record puts a new one in its place.
const pages = new Map()

/** Register the page of `ctx`; `width()` is its width. The entry is for `ViewChangeLine`. */
export function useSessionView(ctx, { width }) {
  const v2t = useV2T()
  const { t } = useI18n()
  const access = useAccessStore()
  const record = useRecord(ctx, width)
  const onChat = () => ctx.tab.value === "chat"

  const debugViews = () => DEBUG_VIEWS.map(({ id }) => id).filter(access.isOpen)
  const tools = (target) =>
    SESSION_TOOLS.filter((tool) => tool.target === target && access.isOpen(tool.id))

  function tab() {
    const debug = debugViews()
    const shown = debug.includes(ctx.debugView.value) ? ctx.debugView.value : debug[0]
    return {
      values: sessionTabs(ctx.phone.value).flatMap(({ id }) => (id === "debug" ? debug : [id])),
      now: ctx.tab.value === "debug" ? shown : ctx.tab.value,
      set(id) {
        if (!debug.includes(id)) return ctx.setTab(id)
        ctx.debugView.value = id
        ctx.setTab("debug")
      },
      said: (id) => ({
        key: "viewChange.open",
        what: v2t(`${debug.includes(id) ? "debug" : "tab"}.${id}`),
      }),
    }
  }

  function besideChat() {
    // A terminal would start a shell, and a screen is only there when somebody works at one.
    const there = ({ id }) =>
      id !== "terminal" && (id !== "screen" || screensOf(ctx.instance.value).length > 0)
    const side = onChat() ? ctx.side.value : null
    return {
      values: [
        NONE,
        ...tools("side")
          .filter(there)
          .map(({ id }) => id),
      ],
      now: !side || side.kind === "widget" ? NONE : side.kind,
      set: (id) => (id === NONE ? ctx.closeSide() : ctx.openSide(id)),
      said: (id) =>
        id === NONE
          ? { key: "viewChange.besideNone" }
          : { key: "viewChange.beside", what: v2t(`side.${id}.title`) },
    }
  }

  function panel() {
    const ids = tools("widget").map(({ id }) => id)
    const idOf = (called) => ids.find((id) => calledBy(id) === called)
    const shown = onChat() || ctx.phone.value ? ctx.widget.value : null
    return {
      values: [NONE, ...ids.map(calledBy)],
      now: shown ? calledBy(shown) : NONE,
      set(called) {
        if (called === NONE) return ctx.phone.value ? ctx.closeSheet() : ctx.closeWidget()
        if (!onChat()) ctx.setTab("chat")
        if (ctx.widget.value !== idOf(called)) ctx.openWidget(idOf(called))
      },
      said: (called) =>
        called === NONE
          ? { key: "viewChange.panelNone" }
          : { key: "viewChange.open", what: v2t(`widget.${idOf(called)}.title`) },
    }
  }

  const once = (setting) => ({ ...setting, set: (to) => ctx.showOnce(() => setting.set(to)) })

  const owner = scopeOfStoreId(ctx.chat.$id)
  const id = `session:${owner}`
  const registration = registerView({
    id,
    owner,
    settings: () => ({
      tab: once(tab()),
      ...(ctx.phone.value ? {} : { beside_chat: once(besideChat()) }),
      panel: once(panel()),
      ...(record.isOffered()
        ? {
            record: {
              values: [CLOSED, ...RECORD_TABS],
              now: record.now(),
              set: record.show,
              brings: { trace: ERRORS_ONLY },
              said: (id) =>
                id === CLOSED
                  ? { key: "viewChange.recordClosed" }
                  : { key: "viewChange.record", what: t(`sessionViewer.tabs.${id}`) },
            },
          }
        : {}),
    }),
    mark() {
      const { kind, payload = {} } = ctx.side.value || {}
      return JSON.stringify([
        [ctx.tab.value, ctx.debugView.value, ctx.widget.value, ctx.layers.value.length],
        [kind, payload.id, payload.path, payload.key],
        record.now(),
      ])
    },
    keep() {
      const [shown, recordBack] = [ctx.arrangement(), record.keep()]
      return async () => {
        recordBack()
        await nextTick()
        await until(() => findView(id))
        pages.get(owner)?.arrange(shown)
      }
    },
  })
  pages.set(owner, ctx)
  onBeforeUnmount(() => {
    registration?.unregister()
    if (pages.get(owner) === ctx) pages.delete(owner)
  })
  return registration?.entry || null
}

/** The whole record of the session, in a part of the window of its own beside the chat. */
function useRecord(ctx, width) {
  const tabs = useTabsStore()
  const target = () => ctx.sessionId.value
  const groupOf = (id) =>
    Object.keys(tabs.tabGroups).find((group) => tabs.tabGroups[group].tabIds.includes(id))
  const recordId = () => `inspect:${target()}`
  const detail = () => useSessionDetailStore(ctx.instance.value?.session_id || target())
  const isFront = () => tabs.tabGroups[groupOf(recordId())]?.activeId === recordId()
  const now = () => (isFront() ? detail().activeTab : CLOSED)

  function show(part) {
    if (part === CLOSED) return void tabs.closeSurface(target(), "inspector")
    const focused = tabs.focusedGroupId
    detail().setTab(part)
    tabs.openInspectorBeside(target())
    // The person goes on in the chat.
    tabs.setFocusedGroup(focused)
  }

  return {
    now,
    show,
    isOffered() {
      const chat = groupOf(`attach:${target()}`)
      if (ctx.phone.value || inEditor() || !chat) return false
      const its = groupOf(recordId())
      if (its) return its !== chat
      return tabs.groupCount > 1 || width() >= TWO_PAGES
    },
    keep() {
      const group = groupOf(recordId())
      if (!group) return () => groupOf(recordId()) && show(CLOSED)
      const [part, front, focused] = [
        detail().activeTab,
        tabs.tabGroups[group].activeId,
        tabs.focusedGroupId,
      ]
      return () => {
        show(part)
        if (groupOf(front)) tabs.setGroupActiveTab(groupOf(front), front)
        tabs.setFocusedGroup(focused)
      }
    },
  }
}

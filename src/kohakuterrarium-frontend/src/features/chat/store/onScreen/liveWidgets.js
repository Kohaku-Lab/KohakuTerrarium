/**
 * Live widgets of one chat store, for the renderer hooks.
 *
 * Keyed by widget id and independent of chat message rows: a widget is
 * live from its open frame on the store's socket until its close frame,
 * or until the store gives the connection up. Only widgets whose renderer
 * has a hook are kept. A few recently closed widgets are remembered so a
 * late ``widget_ack`` still reaches ``onAck``. Replayed frames never count.
 */

import { markRaw } from "vue"

import { findWidgetRenderer, runWidgetHook } from "@/ext/kinds/chat/widgets"

const CLOSED_MAX = 32

function tables(store) {
  if (!store._liveWidgets) {
    store._liveWidgets = markRaw(new Map())
    store._closedWidgets = markRaw(new Map())
  }
  return { live: store._liveWidgets, closed: store._closedWidgets }
}

function isLive(data) {
  return !data.replay && !data.history
}

function hooked(renderer) {
  const entry = findWidgetRenderer(renderer)
  return !!(entry && (entry.onOpen || entry.onClose || entry.onAck))
}

/** An open frame (``widget`` without ``update_target``): run ``onOpen`` once per widget id. */
export function openLiveWidget(store, tab, data, widget) {
  if (!isLive(data) || !widget?.id || !hooked(widget.renderer)) return
  const { live, closed } = tables(store)
  if (live.has(widget.id) || closed.has(widget.id)) return
  live.set(widget.id, { widget, tab })
  runWidgetHook("onOpen", { widget, store, tab })
}

function retire(store, id, reason) {
  const { live, closed } = tables(store)
  const entry = live.get(id)
  if (!entry) return
  live.delete(id)
  const widget = { ...entry.widget, closed: true, awaiting: false }
  closed.set(id, { widget, tab: entry.tab })
  if (closed.size > CLOSED_MAX) closed.delete(closed.keys().next().value)
  runWidgetHook("onClose", { widget, store, tab: entry.tab, reason })
}

/** A ``widget_close`` frame: run ``onClose`` once for a widget that opened live. */
export function closeLiveWidget(store, data) {
  if (!isLive(data)) return
  retire(store, data.event_id, data.payload?.reason || data.reason || "")
}

/** A ``widget_ack`` frame: run ``onAck`` for a live or recently closed widget. */
export function ackLiveWidget(store, data) {
  if (!isLive(data) || !store._liveWidgets) return
  const entry = store._liveWidgets.get(data.event_id) || store._closedWidgets.get(data.event_id)
  if (!entry) return
  runWidgetHook("onAck", {
    widget: entry.widget,
    store,
    tab: entry.tab,
    status: data.status || "",
    kind: data.kind || "message",
  })
}

/** The store gave its connection up: close every live widget with ``reason``. */
export function closeAllLiveWidgets(store, reason = "disconnected") {
  if (!store._liveWidgets) return
  for (const id of [...store._liveWidgets.keys()]) retire(store, id, reason)
}

/**
 * The ``host`` object a widget renderer receives: messages and state go to
 * the creature that opened the widget through the chat store, ``theme`` is
 * the dashboard's live tokens, and ``openInCanvas`` moves the widget to the
 * canvas of the same scope, where there is one. ``awayAt`` is the machine of that creature while it is
 * away and gets no message, else "".
 */

import { widgetTheme } from "./widgetTheme.js"

export function findWidgetMessage(store, eventId, tab = "") {
  const tabs = tab ? [tab] : Object.keys(store?.messagesByTab || {})
  for (const name of tabs) {
    const found = (store?.messagesByTab?.[name] || []).find(
      (m) => m.role === "widget" && m.eventId === eventId,
    )
    if (found) return { message: found, tab: name }
  }
  return null
}

export function makeWidgetHost({ store, tab, eventId, canvas = null, extra = {} }) {
  const resolveTab = () => (typeof tab === "function" ? tab() : tab)
  return {
    // ``origin: "app"`` marks a message from model-written app code; the agent sees it as untrusted.
    send: (name, data, origin = "renderer") =>
      store.submitWidgetMessage(resolveTab(), eventId, name, data || {}, origin),
    setState: (patch) => store.setWidgetState(resolveTab(), eventId, patch),
    close: () => {},
    openInCanvas:
      canvas &&
      (() => {
        const found = findWidgetMessage(store, eventId, resolveTab())
        if (!found) return
        found.message.surfaceOverride = "canvas"
        canvas.pinWidget(found.message)
      }),
    get awayAt() {
      return store.machineAwayAt?.(resolveTab()) || ""
    },
    theme: widgetTheme(),
    ...extra,
  }
}

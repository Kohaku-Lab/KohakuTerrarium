/**
 * State a widget sets on this page, for the chat store.
 *
 * It is shown at once and sent debounced as a ``widget_state`` frame. Until the
 * history can hold it, it is laid over the messages a history read brings.
 */

import { markRaw } from "vue"

export const WIDGET_STATE_DEBOUNCE_MS = 500
/** How long after sending a history read may still lack the state. */
export const WIDGET_STATE_SETTLE_MS = 5000

const keyOf = (tab, eventId) => `${tab}|${eventId}`

/** Store actions; spread into the chat store's ``actions``. */
export const widgetStateActions = {
  /** Merge ``patch`` into a widget's state now and send it, debounced per widget. */
  setWidgetState(tab, eventId, patch) {
    if (!patch || typeof patch !== "object") return
    const target = this._findWidgetMessage(tab, eventId)
    if (target?.role === "widget") target.state = { ...target.state, ...patch }
    if (!this._ownWidgetStates) this._ownWidgetStates = markRaw(new Map())
    const own = this._ownWidgetStates
    const key = keyOf(tab, eventId)
    const known = own.get(key)
    clearTimeout(known?.timer)
    const entry = { tab, eventId, state: { ...known?.state, ...patch }, sent: false }
    entry.timer = setTimeout(() => {
      this._sendWidgetFrame({
        type: "widget_state",
        target: tab,
        event_id: eventId,
        state: entry.state,
      })
      entry.sent = true
      entry.timer = setTimeout(() => own.delete(key), WIDGET_STATE_SETTLE_MS)
    }, WIDGET_STATE_DEBOUNCE_MS)
    own.set(key, entry)
  },

  /** Lay what this page set over the messages a history read brought. */
  _keepOwnWidgetStates(tab) {
    for (const own of this._ownWidgetStates?.values() || []) {
      if (own.tab !== tab) continue
      const message = this._findWidgetMessage(tab, own.eventId)
      if (message?.role === "widget") message.state = { ...message.state, ...own.state }
    }
  },

  /** The server has a newer state than the one sent, or refused it. */
  _forgetOwnWidgetState(tab, eventId) {
    const key = keyOf(tab, eventId)
    const own = this._ownWidgetStates?.get(key)
    if (!own?.sent) return
    clearTimeout(own.timer)
    this._ownWidgetStates.delete(key)
  },

  _clearOwnWidgetStates() {
    for (const { timer } of this._ownWidgetStates?.values() || []) clearTimeout(timer)
    this._ownWidgetStates?.clear()
  },
}

/**
 * State a widget sets on this page, for the chat store.
 *
 * It is shown at once and sent debounced as a ``widget_state`` frame. Until the
 * history can hold it, it is laid over the messages a history read brings.
 */

import { markRaw } from "vue"

import { OwnStates } from "./ownStates"

export const WIDGET_STATE_DEBOUNCE_MS = 500

/** Store actions; spread into the chat store's ``actions``. */
export const widgetStateActions = {
  /** Merge ``patch`` into a widget's state now and send it, debounced per widget. */
  setWidgetState(tab, eventId, patch) {
    if (!patch || typeof patch !== "object") return
    const target = this._findWidgetMessage(tab, eventId)
    if (target?.role === "widget") target.state = { ...target.state, ...patch }
    this._ownWidgetStates ??= markRaw(new OwnStates(WIDGET_STATE_DEBOUNCE_MS))
    this._ownWidgetStates.change(tab, eventId, patch, (state, confirm) => {
      const about = { target: tab, event_id: eventId }
      this._sendWidgetFrame({ type: "widget_state", ...about, state, confirm })
    })
  },

  /** Lay what this page set over the messages a history read brought. */
  _keepOwnWidgetStates(tab) {
    for (const [eventId, state] of this._ownWidgetStates?.of(tab) || []) {
      const message = this._findWidgetMessage(tab, eventId)
      if (message?.role === "widget") message.state = { ...message.state, ...state }
    }
  },

  /** The server has a newer state than the one sent, or refused it. */
  _forgetOwnWidgetState(tab, eventId) {
    this._ownWidgetStates?.settle(tab, eventId)
  },

  /** Over a new connection: what widgets and blocks show that the server did not confirm. */
  _sendStatesAgain() {
    this._ownWidgetStates?.sendAgain()
    this._ownInlineUiStates?.sendAgain()
  },

  _clearOwnWidgetStates() {
    this._ownWidgetStates?.flush()
    this._ownWidgetStates?.clear()
  },
}

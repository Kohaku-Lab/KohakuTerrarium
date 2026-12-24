/**
 * Messages that were given to a chat connection and that the server has not
 * answered yet. A connection that ends may take them along, so they are sent
 * again over the next one; the server takes a message in once, by its
 * `event_id`. One that never gets through stands in the queue as not sent.
 * What is said before a session's first connection is open waits here for it.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

// A server that starts again needs a while until its sessions are back.
const MOST_TRIES = 20
// The close code of a connection whose message was too large for the server.
const TOO_LARGE = 1009

export const unansweredActions = {
  /** Send an input frame, after the older ones that are still to be sent again. */
  _sendInput(tab, payload) {
    this._unanswered ??= markRaw(new Map())
    const entry = { tab, payload, socket: null, tries: 0 }
    const waits = [...this._unanswered.values()].some(
      (one) => !one.unsent && one.socket !== this._ws,
    )
    this._unanswered.set(payload.event_id, entry)
    if (!waits && this._ws?.readyState === WebSocket.OPEN) this._try(entry)
  },

  _try(entry) {
    entry.socket = this._ws
    entry.tries += 1
    this._ws.send(JSON.stringify(entry.payload))
  },

  /** The server said something about a message: it has it. */
  _noteAnswer(data) {
    this._unanswered?.delete(this._inputEchoIdentity(data))
  },

  /** Over a new connection whose history is loaded: send what no server answered. */
  _sendUnanswered() {
    if (this._ws?.readyState !== WebSocket.OPEN) return
    for (const [eventId, entry] of [...(this._unanswered || [])]) {
      if (entry.unsent || entry.socket === this._ws) continue
      const arrived = (row) => row.eventId === eventId && !row._inputEchoPending
      if ((this.messagesByTab[entry.tab] || []).some(arrived)) this._unanswered.delete(eventId)
      else if (entry.tries < MOST_TRIES) this._try(entry)
      else this._leaveUnsent(eventId, entry)
    }
  },

  /** A connection ended with `code`: what was too large is not tried again. */
  _noteClosed(code) {
    if (code !== TOO_LARGE) return
    for (const [eventId, entry] of this._unanswered || [])
      if (entry.socket === this._ws) this._leaveUnsent(eventId, entry)
  },

  /** Show a message as not sent; the user sends it again or takes it back. */
  _leaveUnsent(eventId, entry) {
    entry.unsent = true
    const own = (row) => row.eventId === eventId
    const queue = this.queuedMessagesByTab[entry.tab] || []
    const row = queue.find(own) || (this.messagesByTab[entry.tab] || []).find(own)
    this._removeUnacceptedInput(entry.tab, eventId)
    const typed = { typed_at: Date.now() / 1000, content: entry.payload.content }
    const shown = row || this._waitingRow(entry.tab, { ...typed, event_id: eventId })
    this.queuedMessagesByTab[entry.tab] = [
      ...queue.filter((one) => !own(one)),
      { ...shown, queued: true, queuedTab: entry.tab, unsent: true },
    ]
  },

  /** Send a message this page kept as not sent; false when it kept none with this id. */
  _sendKept(eventId) {
    const entry = this._unanswered?.get(eventId)
    if (!entry?.unsent) return false
    entry.unsent = false
    entry.tries = 0
    this._try(entry)
    return true
  },

  /** Give a message another content; true when it is kept as not sent. */
  _changeKept(eventId, content) {
    const entry = this._unanswered?.get(eventId)
    if (entry) entry.payload.content = content
    return !!entry?.unsent
  },

  /** Send a message no more; true when it was kept as not sent. */
  _dropKept(eventId) {
    const entry = this._unanswered?.get(eventId)
    this._unanswered?.delete(eventId)
    return !!entry?.unsent
  },

  _forgetSentInputs() {
    this._sentInputIds?.clear()
    this._unanswered?.clear()
  },
}

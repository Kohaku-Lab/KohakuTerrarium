/**
 * What the user does with a queued message: change it, take it back, send one
 * that was left unsent. The server answers each; what a connection that ended
 * may have taken along is asked again over the next one, unless the queue and
 * the conversation there already tell what became of it.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

// A stop waits no longer than this for what is on its way.
const STOP_WAITS_MS = 1000

const inTime = (answers) =>
  Promise.race([Promise.all(answers), new Promise((done) => setTimeout(done, STOP_WAITS_MS))])

export const queueChangeActions = {
  /**
   * Edit a queued message by id. The row shows the new content at once; a string
   * changes the text and leaves the attachments. Resolves false when the message
   * was on its way already, without the change.
   */
  editQueuedMessage(tab, eventId, newContent) {
    const row = this._queuedRow(tab, eventId)
    if (!row) return Promise.resolve(false)
    const empty = typeof newContent === "string" ? !newContent.trim() : !newContent?.length
    if (empty) return Promise.resolve(true)
    const kept = Array.isArray(row.rawContent)
      ? row.rawContent.filter((part) => part.type !== "text")
      : []
    const content =
      typeof newContent === "string" ? [{ type: "text", text: newContent }, ...kept] : newContent
    Object.assign(row, this._contentFields(content))
    if (this._changeKept(eventId, content)) return Promise.resolve(true)
    return this._askQueue(tab, { type: "input_edit", target: tab, event_id: eventId, content })
  },

  /** Send a message that a restart left unsent. */
  sendUnsentMessage(tab, eventId) {
    if (!this._sendKept(eventId))
      void this._askQueue(tab, { type: "input_send", target: tab, event_id: eventId })
    // Shown as asked for until there is a connection.
    const row = this._queuedRow(tab, eventId)
    if (row && this._ws?.readyState !== WebSocket.OPEN) row.cancelling = true
  },

  /**
   * Take a queued message back by id. The row stays, marked, until the server has
   * answered; it then holds the whole content, also of a message this page only
   * knew by its preview. Resolves true when the message was not sent, false when
   * it was, or when no queued message has that id.
   */
  cancelQueuedMessage(tab, eventId) {
    const row = this._queuedRow(tab, eventId)
    if (!row) return Promise.resolve(false)
    if (row.waitsFor) return this._takeWaitingBack(tab, eventId)
    if (this._dropKept(eventId)) {
      this._dropQueued(tab, eventId)
      return Promise.resolve(true)
    }
    row.cancelling = true
    const frame = { type: "input_cancel", target: tab, event_id: eventId }
    return this._askQueue(tab, row.fromBackend ? { ...frame, give_back: true } : frame)
  },

  _queuedRow(tab, eventId) {
    return (this.queuedMessagesByTab[tab] || []).find((row) => row.eventId === eventId)
  },

  /** Ask the server for one change; resolves with whether it was made, null when given up. */
  _askQueue(tab, frame) {
    this._queueChanges ??= markRaw(new Map())
    // A newer wish takes the place of the one before, which nobody waits for then.
    this._settleChange(frame.event_id, null)
    const entry = { tab, frame, socket: null, tries: 0 }
    entry.answer = new Promise((done) => (entry.done = done))
    this._queueChanges.set(frame.event_id, entry)
    this._askNow(entry)
    return entry.answer
  },

  /**
   * What to wait for before the turn of `tab` is stopped, as that goes another way to
   * the server than answers and the changes of what waits: null for nothing. With
   * `sendNow`, the id of the message that goes next, it gives false when a turn had that
   * one unchanged.
   */
  _arrivesFirst(tab, sendNow) {
    const answers = this._answersUnderWay(tab)
    if (sendNow) {
      const change = this._changeUnderWay(sendNow)
      if (!answers.length) return change
      return inTime(answers).then(() => change)
    }
    const changes = [...(this._queueChanges?.values() || [])].filter((one) => one.tab === tab)
    const all = [...answers, ...changes.map((one) => one.answer)]
    return all.length ? inTime(all) : null
  },

  /** Whether the change of a queued message was made, once that is known; null without one. */
  _changeUnderWay(eventId) {
    const entry = this._queueChanges?.get(eventId)
    // Another change may take the place of this one meanwhile.
    return entry
      ? entry.answer.then((made) => this._changeUnderWay(eventId) ?? made !== false)
      : null
  },

  _askNow(entry) {
    if (this._ws?.readyState !== WebSocket.OPEN) return
    entry.socket = this._ws
    entry.tries += 1
    this._ws.send(JSON.stringify(entry.frame))
    // The queue itself shows what became of it.
    if (entry.frame.type === "input_send") this._settleChange(entry.frame.event_id, true)
  },

  _settleChange(eventId, made) {
    const entry = this._queueChanges?.get(eventId)
    if (!entry) return
    this._queueChanges.delete(eventId)
    entry.done(made)
  },

  /** Whether the conversation tells that a change was made before its message was sent. */
  _changeShows({ tab, frame }) {
    const own = (row) => row.eventId === frame.event_id && !row._inputEchoPending
    const said = (this.messagesByTab[tab] || []).find(own)
    if (frame.type !== "input_edit") return !said
    if (said) return said.content === this._contentFields(frame.content).content
    // One the server never had goes there as it is now.
    return !!this._unanswered?.has(frame.event_id)
  },

  /** Over a new connection whose history is loaded: settle or repeat what was not answered. */
  _askQueueAgain() {
    for (const [eventId, entry] of [...(this._queueChanges || [])]) {
      if (entry.socket && entry.socket === this._ws) continue
      const { tab, frame } = entry
      const item = (this.waitingByTab[tab] || []).find((one) => one.id === eventId)
      const row = this._queuedRow(tab, eventId)
      if (row && frame.type === "input_send") row.cancelling = false
      if (item) this._askNow(entry)
      else {
        if (frame.type === "input_cancel") this._dropQueued(tab, eventId)
        this._settleChange(eventId, this._changeShows(entry))
      }
    }
  },

  /** Give up what was asked: the session is not shown here any more. */
  _forgetQueueChanges() {
    for (const eventId of [...(this._queueChanges?.keys() || [])]) this._settleChange(eventId, null)
  },

  /**
   * The server's answer: `queued` confirms the slot of a message, `edit` and `cancel`
   * say whether the change was made (`edited`, `cancelled`) or came too late
   * (`already_sent`). An edited row stays until a turn takes it.
   */
  _handlePendingAck(source, data, kind) {
    const { event_id: eventId, status } = data
    const row = this._queuedRow(source || "", eventId)
    if (kind === "queued") {
      if (!row) return
      row.backendQueued = true
      delete row.waitsFor
      delete row.awaitsLink
      return
    }
    const entry = this._queueChanges?.get(eventId)
    if (row && data.content != null) Object.assign(row, this._contentFields(data.content))
    if (entry?.frame.type === `input_${kind}`) {
      // Asked twice, the first time may have been the one that did it.
      const made = status !== "already_sent" || (entry.tries > 1 && this._changeShows(entry))
      this._settleChange(eventId, made)
    }
    if (row && status !== "edited") this._dropQueued(source, eventId)
  },
}

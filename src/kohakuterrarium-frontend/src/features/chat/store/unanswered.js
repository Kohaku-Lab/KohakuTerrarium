/**
 * Messages that were given to a chat connection and that the server has not
 * answered yet. A connection that ends may take them along, so they are sent
 * again over the next one; the server takes a message in once, by its
 * `event_id`. One that never gets through stands in the queue as not sent.
 * What is said while there is no connection waits here for the next one.
 * This device keeps each until it is answered: one whose page was closed
 * before that stands as not sent when the session is opened again.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

import { keepWork, readKept } from "@/platform/prefs/keptWork"
import { serverSilent } from "@/platform/ws/serverSilent"

// A server that starts again needs a while until its sessions are back.
const MOST_TRIES = 20
// The close code of a connection whose message was too large for the server.
const TOO_LARGE = 1009

/** Where this device keeps the messages of a session that are not answered yet, by id. */
export const unsentKeyFor = (instanceId) => (instanceId ? `kt.chat.drafts.${instanceId}` : "")

const isMessage = (kept) => !!kept?.tab && Array.isArray(kept.content) && kept.content.length > 0

/** Keep a message on this device; without its pictures and files when they find no room. */
function keep(key, { tab, at, payload }) {
  const { content, language, event_id: eventId } = payload
  const entry = { tab, at, content, ...(language ? { language } : {}) }
  if (!key || keepWork(key, eventId, entry)) return
  const text = content.filter((part) => part.type === "text")
  if (!text.length || !keepWork(key, eventId, { ...entry, content: text }))
    console.warn("No room on this device to keep a message that is not sent yet")
}

export const unansweredActions = {
  /** Send an input frame, after the older ones that are still to be sent again. */
  _sendInput(tab, payload) {
    this._unanswered ??= markRaw(new Map())
    const entry = { tab, payload, at: Date.now(), socket: null, tries: 0 }
    const waits = [...this._unanswered.values()].some(
      (one) => !one.unsent && !one.held && one.socket !== this._ws,
    )
    this._unanswered.set(payload.event_id, entry)
    keep(unsentKeyFor(this._instanceId), entry)
    if (!waits && !serverSilent.value && this._ws?.readyState === WebSocket.OPEN) this._try(entry)
  },

  _try(entry) {
    entry.socket = this._ws
    entry.tries += 1
    const frame = JSON.stringify(entry.payload)
    this._ws.send(frame)
    this._socketWatch?.sent(frame.length)
  },

  /** Forget a message: the server has it, or the user took it back. */
  _settle(eventId) {
    const entry = this._unanswered?.get(eventId)
    if (!entry) return undefined
    this._unanswered.delete(eventId)
    keepWork(unsentKeyFor(this._instanceId), eventId, null)
    return entry
  },

  /** The server said something about a message: it has it. */
  _noteAnswer(data) {
    this._settle(this._inputEchoIdentity(data))
  },

  /** Forget the messages to `tab` that its history or its queue at the server has. */
  _settleArrived(tab) {
    const queue = this.queuedMessagesByTab[tab] || []
    if (!this._unanswered?.size && !queue.some((row) => row.awaitsLink)) return
    const shown = (this.messagesByTab[tab] || []).filter((row) => !row._inputEchoPending)
    const arrived = new Set([
      ...shown.flatMap((row) => [row.eventId, row.saidAs]),
      ...(this.waitingByTab[tab] || []).map((item) => item.id),
    ])
    for (const [eventId, entry] of [...(this._unanswered || [])])
      if (entry.tab === tab && arrived.has(eventId)) this._settle(eventId)
    // Also what an ended connection had answered already.
    for (const { awaitsLink, eventId } of queue)
      if (awaitsLink && arrived.has(eventId)) this._dropQueued(tab, eventId)
  },

  /** Over a new connection whose history is loaded: send what no server answered. */
  _sendUnanswered() {
    if (this._ws?.readyState !== WebSocket.OPEN) return
    const tabs = [...(this._unanswered?.values() || [])].map((one) => one.tab)
    for (const tab of new Set([...tabs, ...Object.keys(this.queuedMessagesByTab)]))
      this._settleArrived(tab)
    for (const [eventId, entry] of [...(this._unanswered || [])]) {
      if (entry.unsent) this._leaveUnsent(eventId, entry)
      else if (entry.held || entry.socket === this._ws) continue
      else if (entry.tries < MOST_TRIES) this._try(entry)
      else this._leaveUnsent(eventId, entry)
    }
  },

  /** Take in the messages this device keeps for the session; they stand as not sent. */
  takeKeptMessages() {
    if (!this._instanceId) return
    this._unanswered ??= markRaw(new Map())
    for (const [eventId, kept] of Object.entries(
      readKept(unsentKeyFor(this._instanceId), isMessage),
    )) {
      if (this._unanswered.has(eventId)) continue
      const { tab, at, ...said } = kept
      const payload = { type: "input", target: tab, event_id: eventId, ...said }
      this._unanswered.set(eventId, { tab, payload, at, socket: null, tries: 0, unsent: true })
    }
    if (this._historyLoaded) this._sendUnanswered()
  },

  /** A connection ended with `code`: what was too large is not tried again. */
  _noteClosed(code) {
    if (code !== TOO_LARGE) return
    for (const [eventId, entry] of this._unanswered || [])
      if (entry.socket === this._ws) this._leaveUnsent(eventId, entry)
  },

  /** The server is silent: what it did not answer shows that it waits for the connection. */
  _holdUnanswered() {
    for (const [eventId, entry] of this._unanswered || []) {
      if (entry.unsent) continue
      const row = this._queuedRow(entry.tab, eventId)
      if (row) row.awaitsLink = true
      else if (this._moveToQueue(eventId, entry, { awaitsLink: true }))
        this.processingByTab[entry.tab] = false
    }
  },

  /** Show a message as not sent; the user sends it again or takes it back. */
  _leaveUnsent(eventId, entry) {
    entry.unsent = true
    const own = (row) => row.eventId === eventId
    const queue = this.queuedMessagesByTab[entry.tab] || []
    const left = queue.find((one) => own(one) && one.unsent)
    if (left) {
      left.cancelling = false
      return
    }
    this._moveToQueue(eventId, entry, { unsent: true, awaitsLink: false })
  },

  /** Put the message above the composer, marked with `mark`; true when it stood in the conversation. */
  _moveToQueue(eventId, entry, mark) {
    const own = (row) => row.eventId === eventId
    const queue = this.queuedMessagesByTab[entry.tab] || []
    const row = queue.find(own) || (this.messagesByTab[entry.tab] || []).find(own)
    const stood = this._removeUnacceptedInput(entry.tab, eventId)
    const typed = { typed_at: entry.at / 1000, content: entry.payload.content }
    const shown = row || this._waitingRow(entry.tab, { ...typed, event_id: eventId })
    this.queuedMessagesByTab[entry.tab] = [
      ...queue.filter((one) => !own(one)),
      { ...shown, queued: true, queuedTab: entry.tab, ...mark },
    ]
    return stood
  },

  /** Send a message this page kept as not sent; false when it kept none with this id. */
  _sendKept(eventId) {
    const entry = this._unanswered?.get(eventId)
    if (!entry?.unsent) return false
    entry.unsent = false
    entry.tries = 0
    entry.socket = null
    if (this._ws?.readyState === WebSocket.OPEN) this._try(entry)
    return true
  },

  /** Keep a message from being sent while the user changes it. */
  holdUnsent(eventId, held) {
    const entry = this._unanswered?.get(eventId)
    if (!entry) return
    entry.held = held
    if (!held && this._historyLoaded && !serverSilent.value) this._sendUnanswered()
  },

  /** Give a message another content; true when it is kept as not sent. */
  _changeKept(eventId, content) {
    const entry = this._unanswered?.get(eventId)
    if (entry) {
      entry.payload.content = content
      keep(unsentKeyFor(this._instanceId), entry)
    }
    return !!entry && (entry.unsent || !entry.tries)
  },

  /** Send a message no more; true when no server can have it. */
  _dropKept(eventId) {
    const entry = this._settle(eventId)
    return !!entry && (entry.unsent || !entry.tries)
  },

  /** Let go of what was sent from this page; what the device keeps stays. */
  _forgetSentInputs() {
    this._sentInputIds?.clear()
    this._unanswered?.clear()
    this._answers?.clear()
    this.answersOut = {}
    this._forgetQueueChanges()
  },
}

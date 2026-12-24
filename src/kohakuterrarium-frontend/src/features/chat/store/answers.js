/**
 * Answers of the user to questions, until the server has them. One given without a
 * connection, or on one that ended, is sent over the next one, unless the question has
 * ended meanwhile; until then `answersOut` names it, and it can be taken back.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { serverSilent } from "@/platform/ws/serverSilent"

function showAnswer(message, { actionId, values, isOut = true }) {
  message.replied = isOut
  message.repliedActionId = actionId
  message.repliedValues = values
  message.answerOut = isOut
}

export const answerActions = {
  /** Whether a connection is there or will be made again. */
  keepsTrying() {
    return !!this._ws && this._autoReconnect && this.wsStatus !== "closed"
  },

  /**
   * Answer the question `eventId` of `tab`; the page shows it as answered at once. False
   * when the answer cannot reach its creature, now or over the next connection.
   */
  submitUIReply(tab, eventId, actionId, values) {
    const reaches = this._ws?.readyState === WebSocket.OPEN || this.keepsTrying()
    if (this.machineAwayAt(tab) || !reaches) return false
    const message = this._findWidgetMessage(tab, eventId)
    const said = { target: tab, event_id: eventId }
    // The creature that asked is named, as this connection may be another one's.
    const frame = message?.viaWidget
      ? { type: "widget_msg", ...said, name: actionId, data: values || {}, origin: "renderer" }
      : { type: "ui_reply", ...said, action_id: actionId, values: values || {} }
    const entry = { tab, frame, actionId, values: values || null, socket: null }
    this._answers ??= markRaw(new Map())
    this._answers.set(eventId, entry)
    if (message) showAnswer(message, entry)
    this._sendAnswer(eventId, entry)
    return true
  },

  _sendAnswer(eventId, entry) {
    if (this._ws?.readyState !== WebSocket.OPEN || serverSilent.value) {
      this.answersOut[eventId] = entry.tab
      return
    }
    entry.socket = this._ws
    delete this.answersOut[eventId]
    this._ws.send(JSON.stringify({ ...entry.frame, ts: Date.now() / 1000 }))
    this._socketWatch?.sent()
  },

  /** The server has the answer, or it is not to be sent any more. */
  _settleAnswer(eventId) {
    this._answers?.delete(eventId)
    delete this.answersOut[eventId]
  },

  /** The connection ended: it may have taken along what was not acknowledged. */
  _keepAnswers() {
    for (const [eventId, { tab }] of this._answers || []) this.answersOut[eventId] = tab
  },

  /** Over a new connection whose history is loaded: send what is not acknowledged. */
  _sendAnswersAgain() {
    for (const [eventId, entry] of [...(this._answers || [])]) {
      if (entry.socket === this._ws) continue
      const message = this._findWidgetMessage(entry.tab, eventId)
      if (message && !message.answerOut && !isOpenQuestion(message)) {
        this._settleAnswer(eventId)
        continue
      }
      if (message) showAnswer(message, entry)
      this._sendAnswer(eventId, entry)
    }
  },

  /** Take an answer back that is not sent yet: the question is open again. */
  takeAnswerBack(eventId) {
    const entry = this._answers?.get(eventId)
    if (!entry) return
    this._settleAnswer(eventId)
    const message = this._findWidgetMessage(entry.tab, eventId)
    if (message?.answerOut) showAnswer(message, { actionId: "", values: null, isOut: false })
  },
}

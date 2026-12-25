/**
 * Answers of the user to questions, until the server has them. One given without a
 * connection, or on one that ended, is sent over the next one, also when the page was
 * closed meanwhile: this device keeps it beside the messages that are not answered yet.
 * `answersOut` names those that wait; each can be taken back. One whose question ended
 * first is not sent, and stays there as `ended` until the user closes it.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

import { useNotificationsStore } from "@/features/attention/store/notifications"
import { unsentKeyFor } from "@/features/chat/store/unanswered"
import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { answerGiven } from "@/features/questions/answerGiven"
import { keepRemarks } from "@/features/questions/remarks"
import { promptSummary } from "@/features/shell/waiting/approval"
import { terrariumAPI } from "@/platform/api/api"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { keepWork, readKept } from "@/platform/prefs/keptWork"
import { serverSilent } from "@/platform/ws/serverSilent"

const newId = () => `a_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`

/** What the server gets for the answer to `eventId`; one with an id is taken once. */
function frameOf(eventId, { tab, answer }) {
  // The creature that asked is named, as this connection may be another one's.
  const said = { target: tab, event_id: eventId, ts: Date.now() / 1000 }
  const { repliedActionId: action, repliedValues } = answer
  const values = repliedValues || {}
  if (!answer.viaWidget) return { type: "ui_reply", ...said, action_id: action, values }
  const confirm = answer.sentAs ? { confirm: answer.sentAs } : {}
  return { type: "widget_msg", ...said, name: action, data: values, origin: "renderer", ...confirm }
}

const isAnswer = (kept) => !!kept?.tab && typeof kept.answer?.repliedActionId === "string"

/** What names the answers of a question, without the things it shows. */
function specOf({ payload = {} }) {
  const { tool, always, subagent, question_id, options = [] } = payload
  return {
    tool,
    always,
    subagent,
    question_id,
    options: options.map(({ id, label }) => ({ id, label })),
  }
}

function showAnswer(message, { repliedActionId, repliedValues }, { given, waits }) {
  message.replied = given
  message.repliedActionId = given ? repliedActionId : ""
  message.repliedValues = given ? repliedValues : null
  message.answerOut = given
  message.answerWaits = waits
}

/** Whether the question `message` has just this answer: it arrived before the connection ended. */
function hasAnswer(message, { repliedActionId, repliedValues }) {
  const text = (values) => JSON.stringify(values || {})
  return (
    message.repliedActionId === repliedActionId &&
    text(message.repliedValues) === text(repliedValues)
  )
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
    const answer = {
      repliedActionId: actionId,
      repliedValues: values || null,
      viaWidget: !!message?.viaWidget,
      spec: message ? specOf(message) : {},
      about: message ? promptSummary(message) : "",
      ended: false,
      sentAs: newId(),
    }
    const entry = { tab, answer, socket: null, waited: false }
    this._answers ??= markRaw(new Map())
    this._answers.set(eventId, entry)
    this._keepAnswer(eventId, entry)
    if (message) showAnswer(message, answer, { given: true, waits: false })
    keepRemarks(eventId, [])
    this._sendAnswer(eventId, entry)
    return true
  },

  _keepAnswer(eventId, { tab, answer }) {
    const key = unsentKeyFor(this._instanceId)
    if (key && !keepWork(key, eventId, { tab, at: Date.now(), answer }))
      console.warn("No room on this device to keep an answer that is not sent yet")
  },

  /** Take in the answers this device keeps for the session; they are sent like any that waits. */
  takeKeptAnswers() {
    this._answers ??= markRaw(new Map())
    const kept = readKept(unsentKeyFor(this._instanceId), isAnswer)
    for (const [eventId, { tab, answer }] of Object.entries(kept)) {
      if (this._answers.has(eventId)) continue
      const entry = { tab, answer, socket: null, waited: false }
      this._answers.set(eventId, entry)
      this._letAnswerWait(eventId, entry)
    }
    if (this._historyLoaded) this._sendAnswersAgain()
  },

  _sendAnswer(eventId, entry) {
    const { tab, answer } = entry
    const linked = this._ws?.readyState === WebSocket.OPEN && !serverSilent.value
    if (!linked || this.machineAwayAt(tab) || this._isOffSocket(tab))
      return this._letAnswerWait(eventId, entry)
    entry.socket = this._ws
    delete this.answersOut[eventId]
    const message = this._findWidgetMessage(tab, eventId)
    if (message) message.answerWaits = false
    this._ws.send(JSON.stringify(frameOf(eventId, entry)))
    this._socketWatch?.sent()
  },

  /** The answers to the creature of `tab` that wait: a message said after them carries them. */
  _answersBefore(tab) {
    return [...(this._answers || [])]
      .filter(([, entry]) => entry.tab === tab && !entry.answer.ended)
      .map(([eventId, entry]) => frameOf(eventId, entry))
  },

  _letAnswerWait(eventId, entry) {
    entry.waited = true
    this.answersOut[eventId] = { tab: entry.tab, ...entry.answer }
    const message = this._findWidgetMessage(entry.tab, eventId)
    if (message?.answerOut) message.answerWaits = !entry.answer.ended
  },

  /** The server has the answer, or it is not to be sent any more. */
  _settleAnswer(eventId) {
    if (!this._answers?.delete(eventId)) return
    delete this.answersOut[eventId]
    keepWork(unsentKeyFor(this._instanceId), eventId, null)
  },

  /** Nobody waits any more for an answer that did not get through: say so, once. */
  _endAnswer(eventId, entry) {
    entry.answer.ended = true
    this._keepAnswer(eventId, entry)
    this._letAnswerWait(eventId, entry)
    const lang = useLocaleStore().current || "en"
    const said = answerGiven(entry.answer.spec, entry.answer, (key, params) =>
      translate(lang, key, params),
    )
    useNotificationsStore().push({
      level: "warn",
      title: translate(lang, "chat.answerEnded"),
      body: [said, entry.answer.about].filter(Boolean).join(" · "),
      timeoutMs: 8000,
    })
  },

  /** The server told what became of an answer. */
  _noteAnswerAck(eventId, status) {
    const entry = this._answers?.get(eventId)
    if (!entry || entry.answer.ended) return
    const counted = this._findWidgetMessage(entry.tab, eventId)?.answerCounted
    const late = !counted && ["superseded", "unknown"].includes(status)
    // One that never waited is told by its card alone.
    if (late && entry.waited) this._endAnswer(eventId, entry)
    else this._settleAnswer(eventId)
  },

  /** The connection ended: it may have taken along what was not acknowledged. */
  _keepAnswers() {
    for (const [eventId, entry] of this._answers || []) this._letAnswerWait(eventId, entry)
  },

  /** Over a new connection whose history is loaded: send what is not acknowledged. */
  _sendAnswersAgain() {
    for (const [eventId, entry] of [...(this._answers || [])]) {
      if (entry.answer.ended || entry.socket === this._ws) continue
      const message = this._findWidgetMessage(entry.tab, eventId)
      if (message && !message.answerOut && !isOpenQuestion(message)) {
        if (hasAnswer(message, entry.answer)) this._settleAnswer(eventId)
        else this._endAnswer(eventId, entry)
        continue
      }
      if (message) showAnswer(message, entry.answer, { given: true, waits: false })
      this._sendAnswer(eventId, entry)
    }
  },

  /** Take an answer back that is not sent yet: the question is open again, unless it ended. */
  async takeAnswerBack(eventId) {
    const entry = this._answers?.get(eventId)
    if (!entry) return
    // A message that waits at the server may carry it.
    if (!entry.answer.ended && this.queuedMessagesByTab[entry.tab]?.some((row) => row.waitsFor)) {
      try {
        await terrariumAPI.withdrawAnswer(this._instanceGraphId, entry.tab, eventId)
      } catch (err) {
        console.warn("Answer not taken back:", err)
        return
      }
      if (this._answers?.get(eventId) !== entry) return
    }
    this._settleAnswer(eventId)
    const message = this._findWidgetMessage(entry.tab, eventId)
    if (entry.answer.ended) return
    keepRemarks(eventId, entry.answer.repliedValues?.remarks || [])
    if (message?.answerOut) showAnswer(message, entry.answer, { given: false, waits: false })
  },
}

/**
 * Answers of the user to questions, until the server has them. One given without a
 * connection, or on one that ended, is sent over the next one, also when the page was
 * closed meanwhile: this device keeps it beside the messages that are not answered yet.
 * One for a creature whose machine is away goes to the server, which holds it until the
 * machine is back; from then on this device keeps it no more.
 * `answersOut` names those that wait, with the `machine` for one the server holds; each can
 * be taken back. One whose question ended first is not sent, and stays there as `ended`
 * until the user closes it. A screen reader is told of each that waits, and for what.
 *
 * These actions are mixed into the chat store.
 */

import { markRaw } from "vue"

import { useNotificationsStore } from "@/state/attention/notifications"
import { unsentKeyFor } from "@/features/chat/store/sending/unanswered"
import { isOpenQuestion } from "@/state/message/widgetModel"
import { answerAwaits, answerGiven } from "@/features/questions/answerGiven"
import { keepRemarks } from "@/features/questions/remarks"
import { promptSummary } from "@/state/waiting/approval"
import { terrariumAPI } from "@/platform/api/api"
import { say } from "@/platform/device/say"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { keepWork, readKept } from "@/platform/prefs/keptWork"
import { serverSilent } from "@/platform/ws/serverSilent"

/** An answer that is sent within this time is not said to wait, in ms. */
const WAITS_MS = 600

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

/** The texts of the app in the language it has now. */
function wordsNow() {
  const lang = useLocaleStore().current || "en"
  return (key, params) => translate(lang, key, params)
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

/** What an answer keeps of its question, which can be missing here. */
const askedBy = (message) => ({
  viaWidget: !!message?.viaWidget,
  spec: message ? specOf(message) : {},
  about: message ? promptSummary(message) : "",
})

function showAnswer(message, { repliedActionId, repliedValues }, { given, waits, machine = "" }) {
  message.replied = given
  message.repliedActionId = given ? repliedActionId : ""
  message.repliedValues = given ? repliedValues : null
  message.answerOut = given
  message.answerWaits = waits
  message.answerWaitsFor = machine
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
   * when the answer cannot reach its creature, now, over the next connection or once its
   * machine is back.
   */
  submitUIReply(tab, eventId, actionId, values) {
    const linked = this._ws?.readyState === WebSocket.OPEN || this.keepsTrying()
    if (!linked && !this.machineAwayAt(tab)) return false
    const message = this._findWidgetMessage(tab, eventId)
    const answer = {
      repliedActionId: actionId,
      repliedValues: values || null,
      ...askedBy(message),
      ended: false,
      sentAs: newId(),
    }
    const entry = { tab, answer, socket: null, waited: false }
    entry.arrived = new Promise((done) => (entry.arrives = done))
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
    if (this.machineAwayAt(tab) || this._isOffSocket(tab)) {
      entry.handing ??= this._handOver(eventId, entry).finally(() => {
        entry.handing = null
        this._tellWaiting(eventId, entry)
      })
      this._letAnswerWait(eventId, entry)
      return
    }
    const linked = this._ws?.readyState === WebSocket.OPEN && !serverSilent.value
    if (!linked) return this._letAnswerWait(eventId, entry)
    entry.socket = this._ws
    delete this.answersOut[eventId]
    const message = this._findWidgetMessage(tab, eventId)
    if (message) message.answerWaits = false
    this._ws.send(JSON.stringify(frameOf(eventId, entry)))
    this._socketWatch?.sent()
  },

  /**
   * Give the server an answer for a creature that no connection of this page reaches; it holds
   * one for a machine that is away. What fails is tried again.
   */
  async _handOver(eventId, entry) {
    try {
      const frames = [frameOf(eventId, entry)]
      const { waiting } = await terrariumAPI.sendAnswers(this._instanceGraphId, entry.tab, frames)
      if (this._answers?.get(eventId) !== entry) return
      if (waiting.length) return this._noteHeld(eventId, entry, waiting[0].machine)
      const message = this._findWidgetMessage(entry.tab, eventId)
      if (message) message.answerWaits = false
      this._settleAnswer(eventId)
    } catch (err) {
      console.warn("Answer not handed over:", err)
      this._planReview()
    }
  },

  /** The server holds an answer for `machine`: this device sends it no more. */
  _noteHeld(eventId, entry, machine) {
    entry.held = this.machineAwayAt(entry.tab) || machine
    entry.socket = null
    keepWork(unsentKeyFor(this._instanceId), eventId, null)
    this._letAnswerWait(eventId, entry)
  },

  /** Take in the answers to the creature of `tab` that the server holds, also of other devices. */
  _adoptHeld(tab, answers) {
    this._answers ??= markRaw(new Map())
    for (const { event_id: eventId, action_id: action, values, machine } of answers) {
      let entry = this._answers.get(eventId)
      // One that is on its way there takes the place of this one.
      const said = { repliedActionId: action, repliedValues: values }
      if (entry && (!entry.held || hasAnswer(entry.answer, said))) continue
      const message = this._findWidgetMessage(tab, eventId)
      const answer = { ...said, ...askedBy(message), ended: false, sentAs: "" }
      entry = { tab, answer, socket: null, waited: true }
      this._answers.set(eventId, entry)
      if (message && isOpenQuestion(message))
        showAnswer(message, answer, { given: true, waits: true })
      this._noteHeld(eventId, entry, machine)
    }
  },

  /**
   * The server holds the answers `eventIds` no more: the creature of `tab` got them, which its
   * history shows, or another device took them back.
   */
  async _settleHeld(tab, eventIds, generation) {
    if (!this.machineAwayAt(tab)) {
      const read = await this._resyncHistory(tab, { generation, suppressErrors: true })
      if (!read || generation !== this._instanceGeneration) return
    }
    for (const eventId of eventIds) {
      const entry = this._answers?.get(eventId)
      if (!entry?.held) continue
      const message = this._findWidgetMessage(tab, eventId)
      const stands = message?.answerOut && !message.answerCounted
      if (message && !stands && !isOpenQuestion(message)) this._closeAnswer(eventId, entry, message)
      else this._reopen(eventId, entry)
    }
  },

  /** The question of an answer that waited has ended, by this answer or without it. */
  _closeAnswer(eventId, entry, message) {
    if (hasAnswer(message, entry.answer)) this._settleAnswer(eventId)
    else this._endAnswer(eventId, entry)
  },

  /** Forget an answer that nobody got; its question is open again. */
  _reopen(eventId, entry) {
    this._settleAnswer(eventId)
    keepRemarks(eventId, entry.answer.repliedValues?.remarks || [])
    const message = this._findWidgetMessage(entry.tab, eventId)
    if (message?.answerOut) showAnswer(message, entry.answer, { given: false, waits: false })
  },

  /** The answers to the creature of `tab` that this device keeps: a message said after them carries them. */
  _answersBefore(tab) {
    return [...(this._answers || [])]
      .filter(([, entry]) => entry.tab === tab && !entry.answer.ended && !entry.held)
      .map(([eventId, entry]) => frameOf(eventId, entry))
  },

  /** For each answer given here that the server of `tab` is being sent now: when it has it. */
  _answersUnderWay(tab) {
    return [...(this._answers?.values() || [])]
      .filter((one) => one.tab === tab && one.arrived && one.socket && one.socket === this._ws)
      .filter((one) => !one.answer.ended && !one.held)
      .map((one) => one.arrived)
  },

  _letAnswerWait(eventId, entry) {
    entry.waited = true
    const { ended } = entry.answer
    const machine = (!ended && entry.held) || ""
    this.answersOut[eventId] = { tab: entry.tab, ...entry.answer, machine }
    this._tellWaiting(eventId, entry)
    const message = this._findWidgetMessage(entry.tab, eventId)
    if (!message?.answerOut) return
    message.answerWaits = !ended
    message.answerWaitsFor = machine
  },

  /** Tell a screen reader what an answer waits for, once that is known and each time it is another. */
  _tellWaiting(eventId, entry) {
    entry.telling ??= setTimeout(() => {
      entry.telling = null
      const out = this._answers?.get(eventId) === entry && this.answersOut[eventId]
      if (!out || out.ended || entry.handing || entry.told === out.machine) return
      entry.told = out.machine
      const t = wordsNow()
      const said = [answerGiven(out.spec, out, t), out.about, answerAwaits(out.machine, t)]
      say(said.filter(Boolean).join(" · "))
    }, WAITS_MS)
  },

  /** The server has the answer, or it is not to be sent any more. */
  _settleAnswer(eventId) {
    this._answers?.get(eventId)?.arrives?.()
    if (!this._answers?.delete(eventId)) return
    delete this.answersOut[eventId]
    keepWork(unsentKeyFor(this._instanceId), eventId, null)
  },

  /** Nobody waits any more for an answer that did not get through: say so, once. */
  _endAnswer(eventId, entry) {
    entry.arrives?.()
    entry.answer.ended = true
    entry.held = ""
    this._keepAnswer(eventId, entry)
    this._letAnswerWait(eventId, entry)
    const t = wordsNow()
    const said = answerGiven(entry.answer.spec, entry.answer, t)
    useNotificationsStore().push({
      level: "warn",
      title: t("chat.answerEnded"),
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

  /** Lay the answers given here, which the server does not have yet, over the questions of a history. */
  _keepOwnAnswers(tab) {
    for (const [eventId, entry] of this._answers || []) {
      if (entry.tab !== tab || entry.answer.ended) continue
      const message = this._findWidgetMessage(tab, eventId)
      if (!message || !isOpenQuestion(message)) continue
      const out = this.answersOut[eventId]
      showAnswer(message, entry.answer, { given: true, waits: !!out, machine: out?.machine })
    }
  },

  /** The connection ended: it may have taken along what was not acknowledged. */
  _keepAnswers() {
    for (const [eventId, entry] of this._answers || []) this._letAnswerWait(eventId, entry)
  },

  /** Over a new connection whose history is loaded: send what is not acknowledged. */
  _sendAnswersAgain() {
    for (const [eventId, entry] of [...(this._answers || [])]) {
      if (entry.answer.ended || (entry.socket && entry.socket === this._ws)) continue
      const message = this._findWidgetMessage(entry.tab, eventId)
      if (message && !message.answerOut && !isOpenQuestion(message)) {
        this._closeAnswer(eventId, entry, message)
        continue
      }
      if (message) showAnswer(message, entry.answer, { given: true, waits: false })
      if (message && !entry.answer.about) Object.assign(entry.answer, askedBy(message))
      if (entry.held) this._letAnswerWait(eventId, entry)
      else this._sendAnswer(eventId, entry)
    }
  },

  /** Take an answer back that is not sent yet: the question is open again, unless it ended. */
  async takeAnswerBack(eventId) {
    const entry = this._answers?.get(eventId)
    if (!entry) return
    if (entry.handing) {
      await entry.handing
      if (this._answers?.get(eventId) !== entry) return
    }
    // The server may hold it for a machine, by itself or with a message that waits.
    const elsewhere = entry.held || (entry.waited && !!this.machineOfTab(entry.tab))
    const carried = this.queuedMessagesByTab[entry.tab]?.some((row) => row.waitsFor)
    if (!entry.answer.ended && (elsewhere || carried)) {
      try {
        await terrariumAPI.withdrawAnswer(this._instanceGraphId, entry.tab, eventId)
      } catch (err) {
        console.warn("Answer not taken back:", err)
        return
      }
      if (this._answers?.get(eventId) !== entry) return
    }
    if (entry.answer.ended) this._settleAnswer(eventId)
    else this._reopen(eventId, entry)
  },
}

/**
 * The chat of a session whose machine is away: nothing in it is shown as
 * running, and what the user types waits at the server until the machine is
 * back. A waiting message is a row of the queue with `waitsFor`, the machine;
 * `undelivered` says that the server gave it up.
 *
 * These actions are mixed into the chat store.
 */

import { terrariumAPI } from "@/utils/api"

// Asked this long after the server gives a message up.
const LATE_MS = 2000
const ASK_AGAIN_MS = 30_000
const MAX_TIMER_MS = 2 ** 31 - 1

/** Take in what the server says of a message that waits. */
function noteWaiting(row, waiting) {
  row.waitsFor = waiting.machine
  row.waitsUntil = Date.now() + waiting.seconds_left * 1000
}

export const awayActions = {
  /** End every sign of work; the next history read tells what really runs. */
  _restWhileAway() {
    for (const [tab, rows] of Object.entries(this.messagesByTab)) {
      this._closeStreamingAssistant(tab)
      for (const row of rows) {
        if (row.role === "compact" && row.status === "running") row.status = "away"
      }
    }
    const tabs = Object.keys(this.processingByTab)
    this.processingByTab = {}
    this.runningJobs = {}
    this._checkJobTimer()
    for (const tab of tabs) this._publishWorkSnapshot(tab)
    void this._reviewWaiting()
  },

  /** Send `message` to the creature of `tab` without its chat connection. */
  async _sendWithoutChat(tab, message, frame) {
    const { waiting } = await terrariumAPI.sendInput(this._instanceGraphId, tab, {
      content: frame.content,
      event_id: message.eventId,
      ...(frame.branch_view ? { branch_view: frame.branch_view } : {}),
    })
    if (!waiting) {
      this._addMsg(tab, message)
      return
    }
    noteWaiting(message, waiting)
    this.queuedMessagesByTab[tab] = [
      ...(this.queuedMessagesByTab[tab] || []),
      { ...message, queued: true, queuedTab: tab },
    ]
    this._planReview()
  },

  /** Take a waiting message back; resolves false when it is on its way. */
  async _takeWaitingBack(tab, eventId) {
    const find = () => (this.queuedMessagesByTab[tab] || []).find((m) => m.eventId === eventId)
    const row = find()
    if (!row.undelivered) {
      row.cancelling = true
      try {
        const { withdrawn } = await terrariumAPI.withdrawInput(this._instanceGraphId, tab, eventId)
        if (!withdrawn) return false
      } catch (err) {
        console.warn("Message not taken back:", err)
        return false
      } finally {
        row.cancelling = false
      }
    }
    this._dropQueued(tab, eventId)
    return true
  },

  _dropQueued(tab, eventId) {
    const rows = this.queuedMessagesByTab[tab] || []
    this.queuedMessagesByTab[tab] = rows.filter((row) => row.eventId !== eventId)
  },

  /** Ask which queued messages still wait, and settle those that do not. */
  async _reviewWaiting() {
    if ((this.sessionInfo?.homeNode || "_host") === "_host") return
    const generation = this._instanceGeneration
    for (const tab of Object.keys(this.queuedMessagesByTab)) {
      if (!this.queuedMessagesByTab[tab]?.length) continue
      let inputs
      try {
        ;({ inputs } = await terrariumAPI.waitingInput(this._instanceGraphId, tab))
      } catch (err) {
        console.debug("Waiting messages not read:", err)
        continue
      }
      if (generation !== this._instanceGeneration) return
      const held = new Map(inputs.map((one) => [one.event_id, one]))
      const gone = []
      for (const row of this.queuedMessagesByTab[tab]) {
        if (held.has(row.eventId)) noteWaiting(row, held.get(row.eventId))
        else if (row.waitsFor && !row.undelivered) gone.push(row.eventId)
      }
      if (gone.length) await this._settleGone(tab, gone, generation)
      if (generation !== this._instanceGeneration) return
    }
    this._planReview()
  },

  /** Messages that wait no more either arrived, which the history shows, or were given up. */
  async _settleGone(tab, eventIds, generation) {
    if (!this.awayMachine) await this._resyncHistory(tab, { generation, suppressErrors: true })
    if (generation !== this._instanceGeneration) return
    for (const eventId of eventIds) {
      const row = (this.queuedMessagesByTab[tab] || []).find((m) => m.eventId === eventId)
      if (!row?.waitsFor) continue
      const arrived = (this.messagesByTab[tab] || []).some((m) => m.eventId === eventId)
      if (arrived) this._dropQueued(tab, eventId)
      else row.undelivered = true
    }
  },

  /** Look again when the server gives up the first message that waits. */
  _planReview() {
    clearTimeout(this._reviewTimer)
    this._reviewTimer = null
    const waiting = Object.values(this.queuedMessagesByTab)
      .flat()
      .filter((row) => row.waitsFor && !row.undelivered)
    if (!waiting.length) return
    const wait = Math.min(...waiting.map((row) => row.waitsUntil)) - Date.now() + LATE_MS
    const delay = Math.min(Math.max(wait, ASK_AGAIN_MS), MAX_TIMER_MS)
    this._reviewTimer = setTimeout(() => void this._reviewWaiting(), delay)
  },
}

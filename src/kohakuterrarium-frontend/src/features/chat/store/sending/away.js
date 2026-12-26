/**
 * The chat of a session whose machine is away: nothing in it is shown as
 * running, and what the user types waits at the server until the machine is
 * back, however long that takes. The same holds for single creatures of a
 * session that goes on without their machine: `awayByTab` names it for each,
 * or the creature itself when only that did not come back.
 * A waiting message is a row of the queue with `waitsFor`, the machine, and
 * `waitsSince`; `undelivered` says that the machine is back and did not take it.
 * An answer to a question waits there too (`answers.js`).
 *
 * These actions are mixed into the chat store.
 */

import { isUnreadHere } from "@/state/machines/absent"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { terrariumAPI } from "@/platform/api/api"

// How often the server is asked for the messages a machine that is back has yet to get.
const ASK_AGAIN_MS = 10_000

/** Take in what the server says of a message that waits, for `whom` when that is known. */
function noteWaiting(row, waiting, whom) {
  row.waitsFor = whom || waiting.machine
  row.waitsSince = waiting.typed_at * 1000
}

export const awayActions = {
  /** Whom the chat of `tab` waits for: a machine, a creature that did not come back, or "". */
  machineAwayAt(tab) {
    return this.awayMachine || this.awayByTab[tab] || ""
  },

  /** Whether nothing reaches the creature of `tab`: no machine keeps a message for it. */
  isUnreadAt(tab) {
    return this.unreadTabs.includes(tab)
  },

  /** The machine the creature of `tab` runs on, when that is another one than the server; else "". */
  machineOfTab(tab) {
    const machine = this.awayByTab[tab] || this._machineByTab[tab] || ""
    return machine === "_host" ? "" : machine
  },

  /**
   * Keep what `chat` shows, of the same session under the id it had: the copy of a machine
   * that left in the middle of an answer does not have the end of it.
   */
  takeSeen(chat) {
    for (const [tab, rows] of Object.entries(chat.messagesByTab))
      if (rows?.length) this.seenByName[creatureNameFor(tab, chat._rootSourceName)] = rows
  },

  /** What the page shows in `tab`, before `next` takes its place. */
  _seenIn(tab, next) {
    const shown = this.messagesByTab[tab]
    const name = creatureNameFor(tab, this._rootSourceName)
    if (!next?.length || !this.seenByName[name]) return shown
    const seen = this.seenByName[name]
    delete this.seenByName[name]
    return shown?.length || !this.machineAwayAt(tab) ? shown : seen
  },

  /** Note which creatures of the session, as last read, are away or left; rest them, or ask what they got. */
  _noteAway(instance) {
    const away = {}
    const present = {}
    const unread = []
    for (const c of instance.creatures || []) {
      const tab = c.name === this._rootSourceName ? "root" : c.name
      if (c.status === "away") away[tab] = c.notBack ? c.name : c.home_node
      else present[tab] = c.home_node || "_host"
      if (isUnreadHere(c)) unread.push(tab)
    }
    const before = this.awayByTab
    if (instance.creatures?.length) {
      const known = [...this.tabsLeft, ...Object.keys({ ...before, ...this._machineByTab })]
      this.tabsLeft = [...new Set(known)].filter((tab) => !away[tab] && !present[tab])
    }
    this.awayByTab = away
    this.unreadTabs = unread
    this._machineByTab = present
    // A machine that comes back is not on a connection from before.
    const there = Object.values(present)
    if (this._machinesOnSocket)
      this._machinesOnSocket = this._machinesOnSocket.filter((one) => there.includes(one))
    const left = Object.keys(away).filter((tab) => before[tab] !== away[tab])
    if (left.length) this._restTabs(left)
    const back = Object.keys(before).filter((tab) => !away[tab])
    if (left.length || back.length) void this._reviewWaiting()
    if (back.length) this._sendStatesAgain()
    for (const tab of back) if (present[tab]) this._readAgain(tab)
  },

  /** Note the machines that a connection opened now reaches; null: all of them. */
  _noteSocketOpen() {
    const machines = Object.values(this._machineByTab)
    this._machinesOnSocket = machines.length ? machines : null
  },

  /** Whether the creature of `tab` is there and the socket was opened without its machine. */
  _isOffSocket(tab) {
    const machine = this._machineByTab[tab]
    return !!(machine && this._machinesOnSocket && !this._machinesOnSocket.includes(machine))
  },

  /** Read the history of a creature that is back; one that nobody looks at when it is opened. */
  _readAgain(tab) {
    const page = this.historyPageByTab[tab]
    if (!page) return
    this.historyPageByTab[tab] = { ...page, stale: true, loadFailed: false, loadError: "" }
    if (this.visibleTabs.includes(tab)) void this.ensureVisibleHistory(tab)
  },

  _restTabs(tabs) {
    for (const tab of tabs) {
      if (this.messagesByTab[tab]) this._closeStreamingAssistant(tab)
      delete this.processingByTab[tab]
    }
    const goesOn = ([, job]) => !tabs.includes(job.tab)
    this.runningJobs = Object.fromEntries(Object.entries(this.runningJobs).filter(goesOn))
    this._checkJobTimer()
    for (const tab of tabs) this._publishWorkSnapshot(tab)
  },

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

  /**
   * After a gap in the connection: read the creatures that were at work again,
   * but for the tabs in `read`. One that cannot be read is not shown as working.
   */
  async _readWorkAgain(read, generation) {
    const jobs = Object.values(this.runningJobs).map((job) => job.tab)
    const working = Object.keys(this.processingByTab).filter((tab) => this.processingByTab[tab])
    const tabs = [...new Set([...working, ...jobs])].filter((tab) => tab && !read.has(tab))
    await Promise.all(
      tabs.map(async (tab) => {
        if (await this._loadHistory(tab, generation)) return
        if (generation !== this._instanceGeneration) return
        for (const [id, job] of Object.entries(this.runningJobs)) {
          if (job.tab === tab) delete this.runningJobs[id]
        }
        delete this.processingByTab[tab]
        this._publishWorkSnapshot(tab, false)
      }),
    )
    this._checkJobTimer()
  },

  /** Send `message` to the creature of `tab` without its chat connection. */
  async _sendWithoutChat(tab, message, frame) {
    const mine = [...(this._answers?.values() || [])].filter((entry) => entry.tab === tab)
    await Promise.all(mine.map((entry) => entry.handing))
    const answers = this._answersBefore(tab)
    const { waiting } = await terrariumAPI.sendInput(this._instanceGraphId, tab, {
      ...(answers.length ? { answers } : {}),
      content: frame.content,
      event_id: message.eventId,
      ...(frame.branch_view ? { branch_view: frame.branch_view } : {}),
    })
    // The page may have learned of it from the server meanwhile.
    if (this._isShown(tab, message.eventId)) return
    if (!waiting) {
      this._addMsg(tab, message)
      return
    }
    noteWaiting(message, waiting, this.machineAwayAt(tab))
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

  /** Ask which messages and answers wait, show those the page lacks, and settle those that wait no more. */
  async _reviewWaiting() {
    const here = (this.sessionInfo?.homeNode || "_host") === "_host"
    const waits = (rows) => rows.some((row) => row.waitsFor)
    const known = Object.values(this.queuedMessagesByTab).some(waits)
    const given = () => [...(this._answers || [])].filter(([, one]) => !one.answer.ended)
    const holds = (tab) => given().some(([, one]) => one.tab === tab && one.held)
    if (here && !known && !Object.keys(this.awayByTab).length && !given().length) return
    const generation = this._instanceGeneration
    const creatures = this.tabs.filter((tab) => !tab.startsWith("ch:"))
    const answered = given().map(([, one]) => one.tab)
    const tabs = [...Object.keys(this.queuedMessagesByTab), ...creatures, ...answered]
    for (const tab of new Set(tabs)) {
      if (!this.machineAwayAt(tab) && !this.queuedMessagesByTab[tab]?.length && !holds(tab))
        continue
      const before = given().filter(([, one]) => one.tab === tab && one.held)
      let inputs, answers
      try {
        ;({ inputs, answers = [] } = await terrariumAPI.waitingInput(this._instanceGraphId, tab))
      } catch (err) {
        console.debug("Waiting messages not read:", err)
        continue
      }
      if (generation !== this._instanceGeneration) return
      this._adoptHeld(tab, answers)
      const waiting = new Set(answers.map((one) => one.event_id))
      const over = before.map(([eventId]) => eventId).filter((eventId) => !waiting.has(eventId))
      if (over.length) await this._settleHeld(tab, over, generation)
      if (generation !== this._instanceGeneration) return
      const held = new Map(inputs.map((one) => [one.event_id, one]))
      const gone = []
      const rows = this.queuedMessagesByTab[tab] || []
      for (const row of rows) {
        if (held.has(row.eventId)) noteWaiting(row, held.get(row.eventId), this.machineAwayAt(tab))
        else if (row.waitsFor && !row.undelivered) gone.push(row.eventId)
      }
      const known = new Set([...rows, ...(this.messagesByTab[tab] || [])].map((m) => m.eventId))
      const others = inputs.filter((one) => !known.has(one.event_id))
      if (others.length) {
        const added = others.map((one) => this._waitingRow(tab, one))
        added.forEach((row, i) => noteWaiting(row, others[i], this.machineAwayAt(tab)))
        this.queuedMessagesByTab[tab] = [...rows, ...added]
      }
      if (gone.length) await this._settleGone(tab, gone, generation)
      if (generation !== this._instanceGeneration) return
    }
    // The server takes an answer for a machine that is away without a connection to it.
    const away = this.awayMachine || Object.keys(this.awayByTab).length
    if (this._historyLoaded || away) this._sendAnswersAgain()
    this._planReview()
  },

  /** Messages that wait no more either arrived, which the history shows, or were given up. */
  async _settleGone(tab, eventIds, generation) {
    if (!this.machineAwayAt(tab))
      await this._resyncHistory(tab, { generation, suppressErrors: true })
    if (generation !== this._instanceGeneration) return
    for (const eventId of eventIds) {
      const row = (this.queuedMessagesByTab[tab] || []).find((m) => m.eventId === eventId)
      if (!row?.waitsFor) continue
      const arrived = (this.messagesByTab[tab] || []).some((m) => m.eventId === eventId)
      if (arrived) this._dropQueued(tab, eventId)
      else row.undelivered = true
    }
  },

  /** Look again while a machine that is back has not taken everything, or the server has not. */
  _planReview() {
    clearTimeout(this._reviewTimer)
    this._reviewTimer = null
    const rests = Object.entries(this.queuedMessagesByTab).some(
      ([tab, rows]) =>
        !this.machineAwayAt(tab) && rows.some((row) => row.waitsFor && !row.undelivered),
    )
    const due = [...(this._answers?.values() || [])].some(
      ({ tab, held, answer }) =>
        !answer.ended &&
        (!!held !== !!this.machineAwayAt(tab) || (!held && this._isOffSocket(tab))),
    )
    if (!rests && !due) return
    this._reviewTimer = setTimeout(() => void this._reviewWaiting(), ASK_AGAIN_MS)
  },
}

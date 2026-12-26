/**
 * What waits for a decision of the user, over every running session. A session
 * this window follows gives the question itself; of the others the server only
 * tells who waits and the start of the question. Pure functions.
 */

import { withQuestionsBeside } from "@/features/chat/store/questions"
import { isPatient } from "@/features/questions/model"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { otherMachine } from "@/state/sessions/members/creatures"
import { isOpenPrompt } from "@/features/questions/open"

/** When `item` was asked, or null when nobody says. */
export function askedAt({ message, asked }) {
  const seconds = message ? message.payload?.asked_at : asked?.asked_at
  return seconds ? new Date(seconds * 1000) : message?.timestamp || null
}

const machineOf = (row, who) => otherMachine(row.creatures?.find((one) => one.name === who))

/** The key of a drive that stopped, among all that waits. */
export const driveKey = (id) => `drive:${id}`

export const waiterKey = (sessionId, who) => `${sessionId}\0${who}`

/**
 * The open questions of one conversation: `[{ key, sessionId, scope, tab, who, machine, awayAt,
 * message }]`, `machine` "" for the server's and `awayAt` the one that gets the answer later.
 */
export function promptsOf(chat, scope, tab) {
  const sessionId = chat?._instanceGraphId || scope
  const who = creatureNameFor(tab, chat?._rootSourceName)
  const machine = chat?.machineOfTab?.(tab) || ""
  const awayAt = chat?.machineAwayAt?.(tab) || ""
  return withQuestionsBeside(chat, tab)
    .filter(isOpenPrompt)
    .map((message) => ({
      key: message.eventId,
      sessionId,
      scope,
      tab,
      who,
      machine,
      awayAt,
      message,
    }))
}

/** How many questions wait in all: an item known only from the server can stand for several. */
export const openCount = (items) =>
  items.reduce((sum, item) => sum + ((!item.message && item.asked?.count) || 1), 0)

/**
 * Everything that waits: the questions of `targets` (`[{scope, tab}]`, read
 * from `chatOf(scope)`), then who waits in the other sessions of `rows`.
 * An item without its `message` has what the server says of it as `asked`; one whose creature
 * is on a machine that is away has that as `awayAt`, which gets the answer later.
 * A row read before `settledAt(waiterKey)` is out of date for that creature, `readAt` being
 * when the server confirmed all rows last; an item that is
 * `answered(item)` has an answer of this page on its way.
 * Questions whose creature goes on come last, the newest first, also those of sessions
 * that do not run: such an item has its `row`. After them the drives that stopped and
 * need the user. What a restart cut off comes before those: one item for each session, with
 * its creatures as `cutOff`, `crashed` when only their process ended and `unexpected` when nobody had told KT to. One whose row has another name for who asks has that as `called`,
 * and one of a comparison in Studio the `generation` that asks.
 */
export function waitingItems({
  targets,
  rows,
  chatOf,
  settledAt = () => 0,
  answered = () => false,
  readAt = 0,
}) {
  const items = []
  const isOld = (row, key) => Math.max(row._receivedAt, readAt) <= settledAt(key)
  const askedBy = (sessionId, who) =>
    rows.find((row) => row.runtime_id === sessionId)?.asks?.find((ask) => ask.creature === who) ||
    null
  for (const { scope, tab, pending } of targets) {
    const chat = chatOf(scope)
    const prompts = promptsOf(chat, scope, tab)
    if (prompts.length) items.push(...prompts)
    else if (pending !== 0 && !chat?.machineAwayAt?.(tab)) {
      const sessionId = chat?._instanceGraphId || scope
      const who = creatureNameFor(tab, chat?._rootSourceName)
      const key = waiterKey(sessionId, who)
      const asked = askedBy(sessionId, who)
      const machine = chat?.machineOfTab?.(tab) || ""
      items.push({ key, sessionId, scope, tab, who, machine, message: null, asked })
    }
  }
  const known = new Set(items.map((item) => waiterKey(item.sessionId, item.who)))
  const shown = new Set(items.map((item) => item.key))
  for (const row of rows) {
    for (const who of row.waiting || []) {
      const key = waiterKey(row.runtime_id, who)
      if (known.has(key) || isOld(row, key)) continue
      const sessionId = row.runtime_id
      const asked = askedBy(sessionId, who)
      const machine = machineOf(row, who)
      items.push({ key, sessionId, scope: null, tab: null, who, machine, message: null, asked })
    }
    // Those a turn waits with are counted above.
    for (const { creature: who, ...asked } of row.questions || []) {
      if ((asked.wait && row.waiting?.includes(who)) || shown.has(asked.id)) continue
      const sessionId = row.runtime_id || row.saved_name
      const key = waiterKey(sessionId, who)
      if (known.has(key) || isOld(row, key)) continue
      const awayAt = asked.away_at || ""
      const question = { ...asked, wait: !!((row.is_live || awayAt) && asked.wait) }
      const machine = machineOf(row, who) || awayAt
      items.push({
        key: asked.id,
        sessionId,
        scope: null,
        tab: null,
        who,
        machine,
        awayAt,
        message: null,
        asked: question,
        row,
      })
    }
  }
  const open = items.filter((item) => item.message || !answered(item))
  const stopped = rows.flatMap((row) => stoppedDrives(row, isOld))
  const cut = rows.flatMap((row) => cutOffs(row, isOld))
  const time = (item) => askedAt(item)?.valueOf() || 0
  const patient = open.filter(isPatient).sort((a, b) => time(b) - time(a))
  const held = open.filter((item) => !isPatient(item))
  const kept = new Map(rows.map((row) => [row.runtime_id || row.saved_name, row]))
  return [...held, ...cut, ...patient, ...stopped].map((item) => {
    const { called, generation } = kept.get(item.sessionId) || {}
    if (item.cutOff) return withNames(item, called)
    const name = called?.[item.who]
    if (!name && !generation) return item
    return { ...item, ...(name && { called: name }), ...(generation && { generation }) }
  })
}

function withNames(item, called) {
  const names = item.cutOff.creatures.map((who) => called?.[who] || who)
  return { ...item, cutOff: { ...item.cutOff, names } }
}

/** What waits in `row` since a restart cut it off: one item for each restart. */
function cutOffs(row, isOld) {
  const sessionId = row.runtime_id || row.saved_name
  return (row.cut_off || [])
    .map(({ id, creatures, at, crashed = false, unexpected = false }) => ({
      key: `${id}@${sessionId}`,
      sessionId,
      scope: null,
      tab: null,
      who: creatures[0],
      machine: creatures.length === 1 ? machineOf(row, creatures[0]) : "",
      message: null,
      asked: { id, wait: true, text: "", asked_at: at },
      cutOff: { creatures, crashed, unexpected },
      row,
    }))
    .filter(({ key }) => !isOld(row, key))
}

/** The drives of `row` that stopped and need the user, each an item with its `drive`. */
function stoppedDrives(row, isOld) {
  return (row.stopped_drives || [])
    .map(({ creature: who, ...drive }) => ({
      key: driveKey(drive.drive_id),
      sessionId: row.runtime_id || row.saved_name,
      scope: null,
      tab: null,
      who,
      machine: machineOf(row, who),
      message: null,
      asked: {
        id: `${driveKey(drive.drive_id)}@${drive.at}`,
        wait: false,
        text: drive.title,
        asked_at: Date.parse(drive.at) / 1000,
      },
      drive,
      row,
    }))
    .filter(({ key }) => !isOld(row, key))
}

/** The id of what `item` asks, the same on this page, in the server's list and in a notification; "" while it is not known. */
export const askedId = (item) => (item.message ? item.key : item.asked?.id) || ""

/** `items` by session, each `{id, items}`, in the order of its first item. */
export function bySession(items) {
  const groups = new Map()
  for (const item of items) {
    if (!groups.has(item.sessionId)) groups.set(item.sessionId, { id: item.sessionId, items: [] })
    groups.get(item.sessionId).items.push(item)
  }
  return [...groups.values()]
}

/**
 * What waits for a decision of the user, over every running session. A session
 * this window follows gives the question itself; of the others the server only
 * tells who waits and the start of the question. Pure functions.
 */

import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { otherMachine } from "@/features/session/model/sessionModel"

const PROMPTS = new Set(["confirm", "ask_text", "selection", "card"])

/** Whether `message` is a question that still waits for its answer. */
export function isOpenPrompt(message) {
  return !!message && PROMPTS.has(message.uiEventType) && isOpenQuestion(message)
}

/** Whether the turn stands still until `message` is answered; a card only offers something. */
export const holdsTurn = (message) => isOpenPrompt(message) && message.uiEventType !== "card"

export const waiterKey = (sessionId, who) => `${sessionId}\0${who}`

/** The open questions of one conversation: `[{ key, sessionId, scope, tab, who, machine, message }]`, `machine` "" for the server's. */
export function promptsOf(chat, scope, tab) {
  const sessionId = chat?._instanceGraphId || scope
  const who = creatureNameFor(tab, chat?._rootSourceName)
  const machine = chat?.machineOfTab?.(tab) || ""
  return (chat?.messagesByTab?.[tab] || [])
    .filter(isOpenPrompt)
    .map((message) => ({ key: message.eventId, sessionId, scope, tab, who, machine, message }))
}

/** How many questions wait in all: an item known only from the server can stand for several. */
export const openCount = (items) =>
  items.reduce((sum, item) => sum + ((!item.message && item.asked?.count) || 1), 0)

/**
 * Everything that waits: the questions of `targets` (`[{scope, tab}]`, read
 * from `chatOf(scope)`), then who waits in the other sessions of `rows`.
 * What a creature asks whose machine is away can be answered only later, and is left out.
 * An item without its `message` has what the server says of it as `asked`.
 * A row read before `settledAt(waiterKey)` is out of date for that creature.
 */
export function waitingItems({ targets, rows, chatOf, settledAt = () => 0 }) {
  const items = []
  const later = []
  const askedBy = (sessionId, who) =>
    rows.find((row) => row.runtime_id === sessionId)?.asks?.find((ask) => ask.creature === who) ||
    null
  for (const { scope, tab } of targets) {
    const chat = chatOf(scope)
    if (chat?.machineAwayAt?.(tab)) {
      const who = creatureNameFor(tab, chat._rootSourceName)
      later.push(waiterKey(chat._instanceGraphId || scope, who))
      continue
    }
    const prompts = promptsOf(chat, scope, tab)
    if (prompts.length) items.push(...prompts)
    else {
      const sessionId = chat?._instanceGraphId || scope
      const who = creatureNameFor(tab, chat?._rootSourceName)
      const key = waiterKey(sessionId, who)
      const asked = askedBy(sessionId, who)
      const machine = chat?.machineOfTab?.(tab) || ""
      items.push({ key, sessionId, scope, tab, who, machine, message: null, asked })
    }
  }
  const known = new Set([...later, ...items.map((item) => waiterKey(item.sessionId, item.who))])
  for (const row of rows) {
    for (const who of row.waiting || []) {
      const key = waiterKey(row.runtime_id, who)
      if (known.has(key) || row._receivedAt <= settledAt(key)) continue
      const sessionId = row.runtime_id
      const asked = askedBy(sessionId, who)
      const machine = otherMachine(row.creatures?.find((one) => one.name === who))
      items.push({ key, sessionId, scope: null, tab: null, who, machine, message: null, asked })
    }
  }
  return items
}

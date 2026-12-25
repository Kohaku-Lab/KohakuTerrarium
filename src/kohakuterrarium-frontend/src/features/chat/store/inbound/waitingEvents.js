/**
 * What waits for a creature: its queued messages and the other events its
 * backend reports (messages of other creatures, channel messages, triggers,
 * finished background work), in the order in which they will be taken.
 */

import { inboundRuns, waitingInboundOf } from "./inboundGroups.js"

/** One waiting event as a row; a queued message of the user keeps its own shape. */
function eventRow(item) {
  return {
    id: item.id,
    waitingEvent: true,
    kind: item.kind,
    from: item.from || "",
    channel: item.channel || "",
    preview: item.preview || "",
    replyTo: item.reply_to || "",
    quote: item.quote || null,
    later: !!item.later,
  }
}

/**
 * Messages of other creatures that follow each other as one row with all of them; those
 * that are read later in a row of their own.
 */
function grouped(rows) {
  const inbound = (row) => (row.waitingEvent ? waitingInboundOf(row) : null)
  const [now, later] = [rows.filter((row) => !row.later), rows.filter((row) => row.later)]
  return [now, later].flatMap((some) =>
    inboundRuns(some, inbound).map(([start, end]) => {
      if (end - start === 1) return some[start]
      const messages = some.slice(start, end).map(inbound)
      return { id: messages[0].id, waitingEvent: true, messages, later: some[start].later }
    }),
  )
}

/** How many messages and events stand in `rows`. */
export function waitingCount(rows) {
  return rows.reduce((count, row) => count + (row.messages?.length || 1), 0)
}

/** Merge the queued user messages of a tab with the waiting events of its backend. */
export function waitingRows(queued = [], waiting = []) {
  const byId = new Map(queued.map((message) => [message.eventId, message]))
  const rows = []
  for (const item of waiting) {
    if (item.kind !== "user") rows.push(eventRow(item))
    else if (byId.has(item.id)) {
      rows.push(byId.get(item.id))
      byId.delete(item.id)
    }
  }
  const placed = new Set(rows)
  return grouped([...rows, ...queued.filter((message) => !placed.has(message))])
}

/** The words of a waiting message of the user; `files` names what it carries beside them. */
const wordsOf = (item) => (item.files ? item.text : item.preview) || ""

/**
 * Bring ``queue`` in line with the user messages the backend still holds: add
 * those sent from elsewhere or before a reload, drop the added ones it took and
 * those the conversation shows. ``known`` tells whether it shows a message.
 */
export function syncQueuedMessages(queue, waiting, known) {
  const held = new Map(waiting.filter((w) => w.kind === "user").map((w) => [w.id, w]))
  const kept = queue.filter(
    ({ eventId, fromBackend }) => !known(eventId) && (!fromBackend || held.has(eventId)),
  )
  for (const message of kept) {
    const item = held.get(message.eventId)
    if (message.fromBackend && wordsOf(item) !== message.content) message.content = wordsOf(item)
    if (message.fromBackend) message.files = item.files || []
    if (message.fromBackend) message.quote = item.quote || null
    if (item && message.unsent && !item.unsent) message.unsent = false
    held.delete(message.eventId)
  }
  for (const item of held.values()) {
    if (known(item.id)) continue
    kept.push({
      id: `u_wait_${item.id}`,
      role: "user",
      content: wordsOf(item),
      files: item.files || [],
      quote: item.quote || null,
      eventId: item.id,
      queued: true,
      backendQueued: true,
      fromBackend: true,
      locked: !item.editable,
      unsent: !!item.unsent,
      timestamp: new Date().toISOString(),
    })
  }
  return kept
}

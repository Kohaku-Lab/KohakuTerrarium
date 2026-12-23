/**
 * What waits for a creature: its queued messages and the other events its
 * backend reports (messages of other creatures, channel messages, triggers,
 * finished background work), in the order in which they will be taken.
 */

import { inboundRuns, waitingInboundOf } from "./inboundGroups.js"

const ICONS = {
  message: "i-carbon-email",
  wire: "i-carbon-connect",
  channel: "i-carbon-chat",
  job: "i-carbon-checkmark-outline",
  drive: "i-carbon-flag",
  trigger: "i-carbon-flash",
}

/** One waiting event as a row; a queued message of the user keeps its own shape. */
function eventRow(item) {
  return {
    id: item.id,
    waitingEvent: true,
    kind: item.kind,
    icon: ICONS[item.kind] || ICONS.trigger,
    from: item.from || "",
    channel: item.channel || "",
    preview: item.preview || "",
  }
}

/** Messages of other creatures that follow each other as one row with all of them. */
function grouped(rows) {
  const inbound = (row) => (row.waitingEvent ? waitingInboundOf(row) : null)
  return inboundRuns(rows, inbound).map(([start, end]) => {
    if (end - start === 1) return rows[start]
    const messages = rows.slice(start, end).map(inbound)
    return { id: messages[0].id, waitingEvent: true, messages }
  })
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

/**
 * Bring ``queue`` in line with the user messages the backend still holds: add
 * those sent from elsewhere or before a reload, drop the added ones it took.
 * ``known`` tells whether the conversation already shows a message.
 */
export function syncQueuedMessages(queue, waiting, known) {
  const held = new Map(waiting.filter((w) => w.kind === "user").map((w) => [w.id, w]))
  const kept = queue.filter((message) => !message.fromBackend || held.has(message.eventId))
  for (const message of kept) {
    const item = held.get(message.eventId)
    if (message.fromBackend && item.preview !== message.content) message.content = item.preview
    held.delete(message.eventId)
  }
  for (const item of held.values()) {
    if (known(item.id)) continue
    kept.push({
      id: `u_wait_${item.id}`,
      role: "user",
      content: item.preview || "",
      eventId: item.id,
      queued: true,
      backendQueued: true,
      fromBackend: true,
      locked: !item.editable,
      timestamp: new Date().toISOString(),
    })
  }
  return kept
}

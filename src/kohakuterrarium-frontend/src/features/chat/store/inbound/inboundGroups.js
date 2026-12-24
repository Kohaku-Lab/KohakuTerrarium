/**
 * Messages of other creatures, in a conversation and in the list of what waits.
 * Those that follow each other were taken (or will be) at one step: one row shows them.
 */

import { extractTextPreview } from "@/features/chat/message/multimodal"

/** The name the user has in a channel. */
const USER = "human"
const WAITING_KINDS = new Set(["message", "wire", "channel"])

/** A row of the conversation as the message another creature sent; null for any other row. */
export function inboundOf(message) {
  if (message?.role === "wire_inbound") {
    return {
      id: message.id,
      from: message.from || "",
      channel: "",
      text: message.preview || "",
      crossNode: !!message.crossNode,
      ping: message.withContent === false,
    }
  }
  if (message?.role === "trigger" && message.channel) {
    return {
      id: message.id,
      from: message.sender || "",
      channel: message.channel,
      text: extractTextPreview(message.triggerContent, Infinity),
      replyTo: message.replyTo || "",
      quote: message.quote || null,
    }
  }
  return null
}

/** The same for an event that waits (`{id, kind, from, channel, preview, replyTo, quote}`). */
export function waitingInboundOf(event) {
  if (!WAITING_KINDS.has(event?.kind)) return null
  return {
    id: event.id,
    from: event.from || "",
    channel: event.channel || "",
    text: event.preview || "",
    replyTo: event.replyTo || "",
    quote: event.quote || null,
  }
}

/** `rows` cut into `[start, end)` runs: neighbours that `isInbound` accepts share one. */
export function inboundRuns(rows, isInbound) {
  const runs = []
  let open = false
  rows.forEach((row, index) => {
    const inbound = !!isInbound(row)
    if (inbound && open) runs[runs.length - 1][1] = index + 1
    else runs.push([index, index + 1])
    open = inbound
  })
  return runs
}

/** What stands for a sender: `you` for the user, its name, or the channel without one. */
export function senderOf(message, you = USER) {
  if (message.from === USER && message.channel) return you
  return message.from || (message.channel ? `#${message.channel}` : "")
}

/** `[{ name, count }]` in the order in which the senders first wrote. */
export function sendersOf(messages, you = USER) {
  const counts = new Map()
  for (const message of messages) {
    const name = senderOf(message, you)
    counts.set(name, (counts.get(name) || 0) + 1)
  }
  return [...counts].map(([name, count]) => ({ name, count }))
}

/** The row for several messages of the conversation; the same object while they are the same. */
export function inboundGrouper() {
  const known = new WeakMap()
  return (messages) => {
    const before = known.get(messages[0])
    if (
      before?.messages.length === messages.length &&
      before.messages.every((message, index) => message === messages[index])
    )
      return before
    const group = {
      id: messages[0].id,
      role: "inbound_group",
      messages,
      get _historyDetails() {
        return messages.flatMap((message) => message._historyDetails || [])
      },
    }
    known.set(messages[0], group)
    return group
  }
}

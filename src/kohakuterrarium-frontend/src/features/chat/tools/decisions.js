import { computed, inject, provide } from "vue"

import { decisionLine } from "@/features/chat/widgets/legacy/legacyShared"
import { widgetFromMessage } from "@/features/chat/widgets/widgetModel"

const KEY = Symbol("tool-decisions")
const NONE = new Map()

/** Job id → the closed approval of that tool call, where the call has a row of its own in `messages`. */
export function decisionsOf(messages) {
  const closed = messages.filter(
    (one) =>
      one?.role === "ui_event" &&
      one.payload?.job_id &&
      !one.payload.question_id &&
      (one.replied || one.superseded || one.timedOut || one.cancelled),
  )
  if (!closed.length) return NONE
  const rows = new Set()
  for (const { parts, tool_calls: calls } of messages)
    for (const part of [...(parts || []), ...(calls || [])]) if (part?.jobId) rows.add(part.jobId)
  return new Map(
    closed.filter((one) => rows.has(one.payload.job_id)).map((one) => [one.payload.job_id, one]),
  )
}

/** Gives the tool rows below what was decided about them; `isDecision` tells which messages need no row. */
export function provideDecisions(messages) {
  const decisions = computed(() => decisionsOf(messages()))
  provide(KEY, decisions)
  return {
    isDecision: (message) =>
      decisions.value.size > 0 && decisions.value.get(message?.payload?.job_id) === message,
  }
}

/** The answer to the approval of a tool call in words, "" without one. */
export function useDecision(jobId, t) {
  const decisions = inject(KEY, null)
  return computed(() => {
    const message = decisions?.value.get(jobId())
    if (!message) return ""
    const widget = widgetFromMessage(message)
    const { repliedActionId, repliedBy } = widget.resolution || {}
    // The row names the tool already.
    return repliedActionId === "allow_session"
      ? [t("chat.call.alwaysAllowed"), repliedBy].filter(Boolean).join(" · ")
      : decisionLine(widget, t)
  })
}

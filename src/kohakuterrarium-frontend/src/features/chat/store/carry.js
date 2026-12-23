/** Events that add a message to a turn that is already open. */
const JOINED = new Set(["inbound_message", "user_input_injected"])

/** What an answer consists of and what the page shows beside it. */
const ANSWER = new Set([
  "processing_start",
  "processing_end",
  "processing_error",
  "assistant_reasoning",
  "text",
  "text_chunk",
  "tool_call",
  "tool_result",
  "subagent_call",
  "subagent_result",
  "subagent_tool",
  "background_result",
  "activity:drive_turn",
  "activity:wire_inbound",
  "activity:page_message",
  "trigger_fired",
  "pearl_version",
  "widget",
  "widget_update",
  "widget_state",
  "widget_message",
  "widget_close",
])

/** Position of the last answer in the rows of one branch of a turn. */
function lastAnswerStart(rows) {
  const begun = rows.findLastIndex((evt) => evt.type === "processing_start" && !evt.carried)
  if (begun >= 0) return begun
  return rows.findLastIndex((evt) => evt.carried || evt.type === "user_message") + 1
}

/**
 * The events of a branch that a new answer to its turn keeps: the earlier
 * answers of the turn and every message that joined it. The server records
 * them again for the new branch (``core/agent/history/carry.py``).
 */
export function carriedEvents(events, turnIndex, branchId) {
  const rows = events.filter((evt) => evt?.turn_index === turnIndex && evt.branch_id === branchId)
  const start = lastAnswerStart(rows)
  return rows.filter(
    (evt, index) => JOINED.has(evt.type) || (index < start && ANSWER.has(evt.type)),
  )
}
